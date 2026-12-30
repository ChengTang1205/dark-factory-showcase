"""Check the finished static site before deployment and optionally verify its live sitemap."""
from __future__ import annotations

import argparse
from html.parser import HTMLParser
from pathlib import Path
import time
from urllib.parse import urlsplit
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from urllib.robotparser import RobotFileParser
import xml.etree.ElementTree as ET

if __package__:
    from .brief_seo import get_indexnow_key, get_site_base_url
    from .ping_indexnow import SITEMAP_NS, extract_sitemap_urls
else:
    from brief_seo import get_indexnow_key, get_site_base_url
    from ping_indexnow import SITEMAP_NS, extract_sitemap_urls


class PageHead(HTMLParser):
    def __init__(self):
        super().__init__()
        self.canonicals = []
        self.noindex = False

    def handle_starttag(self, tag, attrs):
        fields = dict(attrs)
        if tag == "link" and fields.get("rel") == "canonical":
            self.canonicals.append(fields.get("href"))
        if tag == "meta" and fields.get("name") in {"robots", "googlebot"}:
            flags = (fields.get("content") or "").lower().replace(",", " ").split()
            if "noindex" in flags or "none" in flags:
                self.noindex = True


def validate(app: Path, base: str) -> int:
    site = urlsplit(base)
    if site.scheme not in ("http", "https") or not site.hostname or site.username or site.query or site.fragment:
        raise ValueError("Invalid public site URL")
    robots = RobotFileParser()
    robots.parse((app / "robots.txt").read_text(encoding="utf-8").splitlines())
    if base + "/sitemap.xml" not in (robots.site_maps() or []) or not robots.can_fetch("Googlebot", base + "/sitemap.xml"):
        raise ValueError("Missing or blocked sitemap in robots.txt")
    path = app / "sitemap.xml"
    tree = ET.parse(path).getroot()
    urls = extract_sitemap_urls(str(path), base)
    if tree.tag != SITEMAP_NS + "urlset" or len(tree) != len(urls):
        raise ValueError("Invalid sitemap namespace, duplicate or out-of-scope URL")
    if len(urls) > 50000 or path.stat().st_size > 50 * 1024 * 1024:
        raise ValueError("Split sitemap before publishing")
    if base + "/" not in urls:
        raise ValueError("Missing site root")
    for url in urls:
        rel = url[len(base) + 1:]
        if url.endswith("/"):
            rel += "index.html"
        if not rel.endswith(".html") or not robots.can_fetch("Googlebot", url):
            raise ValueError(f"Blocked or non-HTML URL: {url}")
        page = app / rel
        if not page.resolve().is_relative_to(app.resolve()):
            raise ValueError(f"Path outside site: {url}")
        head = PageHead()
        head.feed(page.read_text(encoding="utf-8").split("</head>", 1)[0])
        if head.canonicals != [url] or head.noindex:
            raise ValueError(f"Missing, conflicting or unindexable canonical: {url}")
    return len(urls)


def verify_live(app: Path, base: str) -> None:
    key = get_indexnow_key()
    for name in ("sitemap.xml", f"{key}.txt"):
        expected = (app / name).read_bytes()
        if name.endswith(".txt") and expected.strip() != key.encode():
            raise ValueError("Unexpected IndexNow verification file")
        # A cached sitemap from the previous deployment must not authorize this batch.
        url = f"{base}/{name}"
        # Identify our own checker. Some hosts reject Python's generic user agent.
        req = Request(url, headers={"User-Agent": "SignalBrief-IndexNow/1.0"})
        label = "sitemap.xml" if name == "sitemap.xml" else "IndexNow verification file"
        # Allow one full edge cache lifetime (120 seconds) plus propagation.
        delays = (5, 10, 15, 30, 30, 45, None)
        for delay in delays:
            try:
                with urlopen(req, timeout=10) as response:
                    if response.geturl() != url:
                        reason = "redirected"
                    elif response.read(len(expected) + 1) != expected:
                        reason = "content does not match this build"
                    else:
                        break
            except HTTPError as error:
                reason = f"HTTP {error.code}"
                error.close()
            except OSError as error:
                reason = type(error).__name__
            if delay is None:
                raise ValueError(f"Public {label}: {reason}")
            print(f"[sitemap] {label}: {reason}, retrying in {delay}s")
            time.sleep(delay)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("app", type=Path)
    parser.add_argument("--site-url")
    parser.add_argument("--live", action="store_true")
    args = parser.parse_args()
    base = get_site_base_url(args.site_url)
    if args.live:
        verify_live(args.app, base)
        print("[sitemap] published XML and IndexNow verification file match the build")
    else:
        print(f"[sitemap] verified {validate(args.app, base)} canonical pages and robots.txt")
