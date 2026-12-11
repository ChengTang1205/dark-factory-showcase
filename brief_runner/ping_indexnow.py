#!/usr/bin/env python3
"""Submit updated sitemap URLs to IndexNow (Bing, DuckDuckGo, Yandex, Naver, Seznam).

Best-effort post-deploy ping that never fails a CI workflow on transient network issues.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.parse import urlparse

from brief_seo import get_indexnow_key, get_site_base_url

INDEXNOW_ENDPOINT = "https://api.indexnow.org/indexnow"


def extract_sitemap_urls(sitemap_src: str, site_base: str, limit: int = 300) -> list[str]:
    host = urlparse(site_base).netloc
    urls: list[str] = []
    xml_bytes = b""
    if sitemap_src.startswith(("http://", "https://")):
        try:
            req = urllib.request.Request(sitemap_src, headers={"User-Agent": "SignalBrief-IndexNow/1.0"})
            with urllib.request.urlopen(req, timeout=15) as resp:
                xml_bytes = resp.read()
        except Exception as exc:
            print(f"[indexnow] Failed to fetch {sitemap_src}: {exc}", file=sys.stderr)
    else:
        p = Path(sitemap_src)
        if p.exists():
            xml_bytes = p.read_bytes()
    if xml_bytes:
        try:
            root = ET.fromstring(xml_bytes)
            for elem in root.iter():
                if elem.tag.endswith("loc") and elem.text:
                    u = elem.text.strip()
                    if u and urlparse(u).netloc == host and not u.endswith(".xml"):
                        urls.append(u)
        except Exception as exc:
            print(f"[indexnow] Failed to parse {sitemap_src}: {exc}", file=sys.stderr)
    if not urls:
        urls = [f"{site_base}/", f"{site_base}/asset/", f"{site_base}/daily/", f"{site_base}/weekly/"]
    deduped = list(dict.fromkeys(urls))
    return deduped[:limit]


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


def main() -> int:
    ap = argparse.ArgumentParser(description="Ping IndexNow with updated Signal Brief URLs.")
    ap.add_argument("--sitemap", default="brief_app/sitemap.xml", help="Path to generated sitemap.xml")
    ap.add_argument("--site-url", default="", help="Override SITE_BASE_URL")
    ap.add_argument("--key", default="", help="Override INDEXNOW_KEY")
    ap.add_argument("--limit", type=int, default=300, help="Max URLs per batch")
    ap.add_argument("--dry-run", action="store_true", help="Print payload summary without sending HTTP request")
    ap.add_argument("--strict", action="store_true", help="Return non-zero exit code on HTTP failure")
    args = ap.parse_args()

    site_base = get_site_base_url(args.site_url or os.environ.get("SITE_BASE_URL"))
    key = get_indexnow_key(args.key or os.environ.get("INDEXNOW_KEY"))
    urls = extract_sitemap_urls(args.sitemap, site_base, limit=args.limit)
    status, msg = submit_indexnow(site_base, key, urls, dry_run=args.dry_run)
    print(f"[indexnow] POST {INDEXNOW_ENDPOINT} -> HTTP {status} | {len(urls)} URLs | {msg[:160]}")
    if args.strict and status not in (200, 202):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
