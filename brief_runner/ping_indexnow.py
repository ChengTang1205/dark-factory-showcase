#!/usr/bin/env python3
"""Notify IndexNow after deployment. With --state, compare local rendered pages
against the last accepted fingerprint of each URL, outside the published tree.
"""

from __future__ import annotations

import argparse
import hashlib
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import urllib.error
import urllib.request
from urllib.parse import unquote, urlparse
import xml.etree.ElementTree as ET

if __package__:
    from .brief_seo import get_indexnow_key, get_site_base_url
else:
    from brief_seo import get_indexnow_key, get_site_base_url

INDEXNOW_ENDPOINT = "https://api.indexnow.org/indexnow"
SITEMAP_NS = "{http://www.sitemaps.org/schemas/sitemap/0.9}"


def _relative(url: str, site_base: str) -> str | None:
    # Respect project subdirectories on shared hosts such as GitHub Pages.
    prefix = site_base.rstrip("/") + "/"
    if not url.startswith(prefix) or "?" in url or "#" in url:
        return None
    path = unquote(url[len(prefix):])
    if (path.startswith("/") or "\\" in path or "\x00" in path or
            any(part in {".", ".."} for part in path.split("/"))):
        return None
    return path


def extract_sitemap_urls(sitemap_src: str, site_base: str) -> list[str]:
    if sitemap_src.startswith(("http://", "https://")):
        req = urllib.request.Request(sitemap_src, headers={"User-Agent": "SignalBrief-IndexNow/1.0"})
        with urllib.request.urlopen(req, timeout=15) as resp:
            root = ET.fromstring(resp.read())
    else:
        root = ET.parse(sitemap_src).getroot()
    ns = SITEMAP_NS if root.tag == SITEMAP_NS + "urlset" else ""
    if root.tag != ns + "urlset":
        raise ValueError("expected a sitemap urlset")
    urls = {}
    for entry in root:
        loc = (entry.findtext(ns + "loc") or "").strip()
        if entry.tag != ns + "url" or not loc or len(entry.findall(ns + "loc")) != 1:
            raise ValueError("malformed sitemap entry")
        path = _relative(loc, site_base)
        if path is not None and not path.lower().endswith(".xml"):
            urls[loc] = None
    if not urls:
        raise ValueError("no local page URLs in sitemap")
    return list(urls)


class _PageText(HTMLParser):
    """Use visible copy, links and search metadata. Ignore styles and build scripts."""

    def __init__(self):
        super().__init__()
        self.parts = []
        self.skip = False

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag in {"script", "style"}:
            self.skip = True
        elif tag == "a" or (tag == "link" and attrs.get("rel") == "canonical"):
            self.parts.append(attrs.get("href") or "")
        elif tag == "meta" and attrs.get("name") in {"description", "robots"}:
            self.parts.append(attrs.get("content") or "")

    def handle_endtag(self, tag):
        if tag in {"script", "style"}:
            self.skip = False

    def handle_data(self, data):
        if not self.skip:
            self.parts.append(data)


# Leave dates and times inside headlines alone. These labels belong to the renderer.
_BUILD_TIME = re.compile(
    r"(更新于|行情快照生成于|更新时间|最近更新|(?:Last )?Updated|原始标题分组对照 ·|Original headline replay ·)"
    r"[:： ]*\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}(?::\d{2})?", re.I
)


def _page_file(root: Path, path: str) -> Path:
    if not path or path.endswith("/"):
        path += "index.html"
    page = root / path
    if not page.is_file() and not path.endswith(".html"):
        # Cloudflare Pages serves /topic/finance.html at /topic/finance.
        page = root / (path + ".html")
        if not page.is_file():
            page = root / path / "index.html"
    if not page.resolve().is_relative_to(root.resolve()):
        raise ValueError("page escapes site directory")
    return page


def _fingerprint(root: Path, path: str) -> str:
    page = _page_file(root, path)
    content = page.read_text(encoding="utf-8")
    if not content.strip():
        raise ValueError(f"empty page: {path}")
    if page.suffix == ".html":
        parser = _PageText()
        parser.feed(content)
        parser.close()
        content = " ".join(parser.parts)
    content = _BUILD_TIME.sub(r"\1", " ".join(content.split()))
    # The two JS readers render their headlines from a separate payload.
    top = root / "data/latest-top.json"
    if page in {root / "index.html", root / "en/live/index.html"} and top.is_file():
        events = json.loads(top.read_text(encoding="utf-8"))["events"]
        fields = ("title", "title_zh", "title_en", "url", "source", "count")
        content += json.dumps([[event.get(k) for k in fields] for event in events])
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def _read_state(state: Path, site_base: str) -> dict[str, str]:
    if not state.exists():
        return {}
    saved = json.loads(state.read_text(encoding="utf-8"))
    if not isinstance(saved, dict) or saved.get("site") != site_base or not isinstance(saved.get("pages"), dict):
        raise ValueError("invalid state or site mismatch")
    for url, digest in saved["pages"].items():
        if _relative(url, site_base) is None or not isinstance(digest, str):
            raise ValueError("invalid URL or fingerprint in state")
    return saved["pages"]


def _write_state(state: Path, site_base: str, accepted: dict[str, str]) -> None:
    state.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=state.parent, mode="w", encoding="utf-8", delete=False) as out:
        # Keep insertion order so each successful batch moves to the back.
        json.dump({"site": site_base, "pages": accepted}, out, ensure_ascii=False)
    os.replace(out.name, state)


def submit_indexnow(site_base: str, key: str, url_list: list[str], *, timeout: int = 15, dry_run: bool = False) -> tuple[int, str]:
    host = urlparse(site_base).netloc
    payload = {
        "host": host,
        "key": key,
        "keyLocation": f"{site_base}/{key}.txt",
        "urlList": url_list,
    }
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    if dry_run:
        return 200, f"dry-run ({len(url_list)} URLs for {host})"
    req = urllib.request.Request(
        INDEXNOW_ENDPOINT,
        data=body,
        headers={
            "Content-Type": "application/json; charset=utf-8",
            "User-Agent": "SignalBrief-IndexNow/1.0",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return int(resp.status), resp.read().decode("utf-8", errors="replace").strip()
    except urllib.error.HTTPError as err:
        detail = err.read().decode("utf-8", errors="replace").strip()
        return int(err.code), detail
    except Exception as exc:
        return 0, str(exc)


def _run(args, site_base: str, key: str) -> bool:
    remote = args.sitemap.startswith(("http://", "https://"))
    if args.state and remote:
        raise ValueError("--state requires a local deployed build")
    urls = extract_sitemap_urls(args.sitemap, site_base)
    if args.state:
        root = Path(args.sitemap).parent
        if args.state.resolve().is_relative_to(root.resolve()):
            raise ValueError("keep --state outside the published directory")
        accepted = _read_state(args.state, site_base)
        # Read the entire build before sending anything. A missing page must not
        # be treated as a deletion or overwrite a previously good checkpoint.
        current = {u: _fingerprint(root, _relative(u, site_base)) for u in urls}
        added = [u for u in urls if u not in accepted]
        # The home page and early items can change on every build. Send new
        # pages first, then rotate changes in oldest-acknowledged order so a
        # repeatedly throttled second request cannot starve the sitemap tail.
        changed = [u for u in accepted if u in current and current[u] != accepted[u]]
        removed = [u for u in accepted if u not in current
                   and not _page_file(root, _relative(u, site_base)).is_file()]
        urls = added + removed + changed
        print(f"[indexnow] {len(current)} pages | {len(added)} new, {len(changed)} changed, {len(removed)} removed")
    for offset in range(0, len(urls), args.limit):
        batch = urls[offset:offset + args.limit]
        if args.dry_run:
            print(f"[indexnow] dry-run batch {offset // args.limit + 1} | {len(batch)} URLs")
            continue
        status, msg = submit_indexnow(site_base, key, batch)
        print(f"[indexnow] batch {offset // args.limit + 1} | HTTP {status} | {len(batch)} URLs | {msg[:160]}")
        if status not in (200, 202):
            print(f"[indexnow] stopping with {len(urls) - offset} unconfirmed URLs", file=sys.stderr)
            return False
        if args.state:
            for url in batch:
                accepted.pop(url, None)
                if url in current:
                    accepted[url] = current[url]
            _write_state(args.state, site_base, accepted)
    return True


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Ping IndexNow with updated Signal Brief URLs.")
    ap.add_argument("--sitemap", default="brief_app/sitemap.xml", help="Path to generated sitemap.xml")
    ap.add_argument("--state", type=Path, help="Persist accepted URL fingerprints outside the published directory")
    ap.add_argument("--site-url", default="", help="Override SITE_BASE_URL")
    ap.add_argument("--key", default="", help="Override INDEXNOW_KEY")
    ap.add_argument("--limit", type=int, default=300, help="URLs per batch, 1 through 10000")
    ap.add_argument("--dry-run", action="store_true", help="Preview batches without writing state or sending requests")
    ap.add_argument("--strict", action="store_true", help="Return non-zero on invalid input or HTTP failure")
    args = ap.parse_args(argv)
    if not 1 <= args.limit <= 10000:
        ap.error("--limit must be between 1 and 10000")
    site_base = get_site_base_url(args.site_url)
    key = get_indexnow_key(args.key)
    try:
        success = _run(args, site_base, key)
    except (OSError, ValueError, ET.ParseError, KeyError, TypeError) as exc:
        print(f"[indexnow] skipped: {exc}", file=sys.stderr)
        success = False
    return int(args.strict and not success)


if __name__ == "__main__":
    raise SystemExit(main())
