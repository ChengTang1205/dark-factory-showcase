"""Validate a generated edition before publishing and check its public endpoints afterwards."""

from __future__ import annotations

import argparse
import hashlib
from http.client import HTTPException
import json
import os
from pathlib import Path
import re
import time
import urllib.request
from xml.etree import ElementTree as ET


def summary(line: str) -> None:
    print(line)
    if path := os.getenv("GITHUB_STEP_SUMMARY"):
        with open(path, "a", encoding="utf-8") as out:
            out.write(line + "\n\n")


def check_home(content: bytes) -> None:
    if b"data/latest.json" not in content or b"</html>" not in content.lower():
        raise ValueError("The home page is missing the Signal Brief reader.")


def feed_hash(content: bytes) -> str:
    try:
        root = ET.fromstring(content)
    except ET.ParseError:
        raise ValueError("rss.xml must be valid XML.") from None
    if root.tag != "rss" or not root.findtext("channel/title") or not root.findtext("channel/item/title"):
        raise ValueError("rss.xml must include a channel and at least one headline.")
    return hashlib.sha256(content).hexdigest()


def preflight(folder: Path) -> None:
    data = json.loads((folder / "data/latest.json").read_text(encoding="utf-8"))
    events, stats = data["events"], data["english_edition"]
    missing = stats["missing_headlines"]
    limit = max(2, len(events) // 50)
    summary(f"### English edition · {missing} missing headlines out of {len(events)} (limit {limit})")
    if missing:
        # Report only machine identifiers. Feed text, URLs and model responses
        # must never become Markdown or workflow commands.
        for detail in stats.get("missing_details", [])[:25]:
            index = int(detail["index"])
            eid = str(events[index].get("id", ""))
            reason = detail["reason"]
            if reason not in ("model-unavailable", "untranslated", "fact-or-quality-check", "no-output"):
                reason = "unknown"
            label = eid if re.fullmatch(r"ev_art_[0-9a-f]{12}", eid) else "unlisted ID"
            summary(f"- `events[{index}]` · `{label}` · {reason}")
        summary("Check the affected feeds and the local model installation, then rerun the build. "
                "For a quality failure compare the original amounts, percentages and wording.")
    if missing > limit:
        raise ValueError("Too many missing English headlines. Keeping the previous deployment.")
    check_home((folder / "index.html").read_bytes())
    digest = feed_hash((folder / "rss.xml").read_bytes())
    if path := os.getenv("GITHUB_OUTPUT"):
        with open(path, "a", encoding="utf-8") as out:
            out.write(f"rss_sha={digest}\n")
    summary("Local reader and RSS checks passed. Publication is checked separately.")


def read_url(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"Cache-Control": "no-cache"})
    with urllib.request.urlopen(request, timeout=10) as response:
        if response.status != 200:
            raise ValueError("Unexpected HTTP status.")
        return response.read(2_000_000)


def verify(base: str, digest: str) -> None:
    base = base.rstrip("/")
    if not re.fullmatch(r"https://[a-zA-Z0-9.-]+(?:/[a-zA-Z0-9._~-]+)*", base):
        raise ValueError("Set a public HTTPS deployment URL without credentials, query strings or fragments.")
    if not re.fullmatch(r"[0-9a-f]{64}", digest):
        raise ValueError("Missing RSS hash from the build job.")
    # A CDN may briefly return the previous deployment or an HTML fallback for RSS.
    for attempt in range(5):
        stage = "home page"
        try:
            check_home(read_url(f"{base}/?check={digest[:12]}"))
            stage = "RSS"
            if feed_hash(read_url(f"{base}/rss.xml?check={digest[:12]}")) != digest:
                raise ValueError("A different edition was returned.")
        except (OSError, ValueError, HTTPException):
            if attempt == 4:
                raise ValueError(f"Deployment completed but {stage} verification failed. "
                                 "Check the published path and CDN cache.") from None
            time.sleep(4 * (attempt + 1))
        else:
            summary(f"### Verified publication\n\n[Home page]({base}/) · [RSS for this build]({base}/rss.xml)")
            return


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path, nargs="?")
    args = parser.parse_args()
    try:
        if args.folder:
            preflight(args.folder)
        else:
            verify(os.getenv("PUBLISHED_URL", ""), os.getenv("EXPECTED_RSS_SHA", ""))
    except (ValueError, FileNotFoundError) as exc:
        summary(f"**Verification failed** · {exc}")
        raise SystemExit(1) from None
