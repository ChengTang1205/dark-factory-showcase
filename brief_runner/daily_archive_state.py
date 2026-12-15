"""Carry public, dated editions across clean builds using the Git archive branch."""

from __future__ import annotations

import argparse
import json
import re
import shutil
import xml.etree.ElementTree as ET
from datetime import date
from pathlib import Path

from brief_seo import get_site_base_url


INDEX = "daily/_index.json"
DATE_PATTERN = re.compile(r"\d{4}-\d{2}-\d{2}")
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


def read_index(root: Path) -> dict[str, dict]:
    entries = json.loads((root / INDEX).read_bytes())
    if not isinstance(entries, dict):
        raise ValueError("Daily archive index must be an object")
    for stamp, row in entries.items():
        if not DATE_PATTERN.fullmatch(stamp) or date.fromisoformat(stamp).isoformat() != stamp:
            raise ValueError(f"Invalid archive date: {stamp!r}")
        if not isinstance(row, dict) or row.get("date") != stamp:
            raise ValueError(f"Invalid archive metadata for {stamp}")
    return entries


def edition_paths(stamp: str) -> tuple[str, str, str]:
    return f"daily/{stamp}.html", f"en/daily/{stamp}.html", f"og/daily/{stamp}.png"


def validate_editions(root: Path, entries: dict[str, dict]) -> None:
    for stamp in entries:
        for name in edition_paths(stamp):
            path = root / name
            if any(p.is_symlink() for p in (path, *path.parents) if p != root and p.is_relative_to(root)):
                raise ValueError(f"Unexpected archive symlink: {name}")
            with path.open("rb") as file:
                prefix = file.read(64)
            if name.endswith(".png") and not prefix.startswith(PNG_MAGIC):
                raise ValueError(f"{name} is not a PNG")
            if name.endswith(".html") and not prefix.lstrip().lower().startswith(b"<!doctype html"):
                raise ValueError(f"{name} is not an edition HTML document")


def restore(state: Path, app: Path) -> None:
    """Restore only indexed public assets, without touching the rolling JSON cache."""
    entries = read_index(state)
    validate_editions(state, entries)
    files = [INDEX] + [name for stamp in sorted(entries) for name in edition_paths(stamp)]
    for name in files:
        target = app / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(state / name, target)


def save(state: Path, app: Path) -> None:
    """Check the deploy output and add only new editions to the archive branch."""
    previous = read_index(state)
    entries = read_index(app)
    if not entries or not all(entries.get(stamp) == row for stamp, row in previous.items()):
        raise ValueError("Build dropped or changed previously archived metadata")
    recent = json.loads((app / "data" / "dates.json").read_bytes())
    if not isinstance(recent, list) or not recent or not all(isinstance(d, str) and d in entries for d in recent):
        raise ValueError("Build did not generate all recent daily editions")
    validate_editions(app, entries)
    sitemap = ET.parse(app / "sitemap.xml")
    tag = "{http://www.sitemaps.org/schemas/sitemap/0.9}loc"
    links = {el.text for el in sitemap.iter(tag)}
    base = get_site_base_url()
    if any(f"{base}/{name}" not in links for stamp in entries for name in edition_paths(stamp)[:2]):
        raise ValueError("Sitemap dropped archived edition URLs")
    new_dates = sorted(set(entries) - set(previous))
    for stamp in new_dates:
        for name in edition_paths(stamp):
            target = state / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(app / name, target)
    if new_dates:
        (state / INDEX).write_text(json.dumps(entries, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("restore", "save"))
    parser.add_argument("--state-dir", type=Path, required=True)
    parser.add_argument("--app-dir", type=Path, default=Path("dist"))
    args = parser.parse_args()
    (restore if args.action == "restore" else save)(args.state_dir, args.app_dir)


if __name__ == "__main__":
    main()
