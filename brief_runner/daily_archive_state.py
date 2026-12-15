"""Carry public daily editions and individual stories across clean builds."""

from __future__ import annotations

import argparse
import json
import re
import shutil
import xml.etree.ElementTree as ET
from datetime import date
from pathlib import Path

if __package__:
    from .brief_events import STORY_INDEX, read_story_index, story_assets
    from .brief_seo import get_site_base_url
else:
    from brief_events import STORY_INDEX, read_story_index, story_assets
    from brief_seo import get_site_base_url


INDEX = "daily/_index.json"
DATE_PATTERN = re.compile(r"\d{4}-\d{2}-\d{2}")
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


def _public_path(root: Path, name: str) -> Path:
    path = root / name
    if any(p.is_symlink() for p in (path, *path.parents) if p != root and p.is_relative_to(root)):
        raise ValueError(f"Unexpected archive symlink: {name}")
    return path


def read_index(root: Path) -> dict[str, dict]:
    entries = json.loads(_public_path(root, INDEX).read_bytes())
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


def _stories(root: Path) -> dict[str, dict]:
    manifest = _public_path(root, STORY_INDEX)
    if not manifest.exists() and any(_public_path(root, name).exists() for name in ("stories", "en/stories")):
        raise ValueError("Missing story archive index")
    return read_story_index(root)


def _validate_assets(root: Path, files: list[str]) -> None:
    for name in files:
        with _public_path(root, name).open("rb") as file:
            prefix = file.read(64)
        if name.endswith(".png") and not prefix.startswith(PNG_MAGIC):
            raise ValueError(f"{name} is not a PNG")
        if name.endswith(".html") and not prefix.lstrip().lower().startswith(b"<!doctype html"):
            raise ValueError(f"{name} is not an edition HTML document")


def _copy_files(source: Path, destination: Path, files: list[str]) -> None:
    targets = [_public_path(destination, name) for name in files]
    for name, target in zip(files, targets):
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source / name, target)


def restore(state: Path, app: Path) -> None:
    """Restore only indexed public assets, without touching the rolling JSON cache."""
    entries = read_index(state)
    stories = _stories(state)
    files = [name for stamp in sorted(entries) for name in edition_paths(stamp)]
    files.extend(name for path in stories for name in story_assets(path))
    _validate_assets(state, files)
    _copy_files(state, app, files + [INDEX] + ([STORY_INDEX] if stories else []))


def save(state: Path, app: Path) -> None:
    """Freeze daily editions while allowing edits behind stable story URLs."""
    previous = read_index(state)
    entries = read_index(app)
    if not entries or not all(entries.get(stamp) == row for stamp, row in previous.items()):
        raise ValueError("Build dropped or changed previously archived metadata")
    recent = json.loads((app / "data" / "dates.json").read_bytes())
    if not isinstance(recent, list) or not recent or not all(isinstance(d, str) and d in entries for d in recent):
        raise ValueError("Build did not generate all recent daily editions")
    archived = _stories(state)
    stories = _stories(app)
    if not archived.keys() <= stories.keys():
        raise ValueError("Build dropped previously archived stories")
    daily_files = [name for stamp in entries for name in edition_paths(stamp)]
    story_files = [name for path in stories for name in story_assets(path)]
    _validate_assets(app, daily_files + story_files)
    sitemap = ET.parse(app / "sitemap.xml")
    tag = "{http://www.sitemaps.org/schemas/sitemap/0.9}loc"
    links = {el.text for el in sitemap.iter(tag)}
    base = get_site_base_url()
    if any(f"{base}/{name}" not in links for stamp in entries for name in edition_paths(stamp)[:2]):
        raise ValueError("Sitemap dropped archived edition URLs")
    if stories:
        for prefix in ("", "en/"):
            if any(f"{base}/{prefix}{path}" not in links for path in ("stories/", *stories)):
                raise ValueError("Sitemap dropped archived story URLs")
        _validate_assets(app, ["stories/index.html", "en/stories/index.html"])
    new_dates = sorted(set(entries) - set(previous))
    files = [name for stamp in new_dates for name in edition_paths(stamp)]
    if new_dates:
        files.append(INDEX)
    if stories:
        files.extend(story_files)
        files.append(STORY_INDEX)
    _copy_files(app, state, files)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("restore", "save"))
    parser.add_argument("--state-dir", type=Path, required=True)
    parser.add_argument("--app-dir", type=Path, default=Path("dist"))
    args = parser.parse_args()
    (restore if args.action == "restore" else save)(args.state_dir, args.app_dir)


if __name__ == "__main__":
    main()
