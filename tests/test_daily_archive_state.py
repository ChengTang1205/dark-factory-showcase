import json
import os
import shutil
import subprocess
import sys
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "brief_runner"))
import brief_enhancers as bundle
from daily_archive_state import INDEX, STORY_INDEX, edition_paths, restore, save, story_assets


SITE = "https://example.test/signal-brief"
START = datetime(2026, 12, 11)
FIRST = START.date().isoformat()
FIRST_ASSETS = edition_paths(FIRST)
STORY = f"stories/{FIRST}/ev_map/"


def story() -> dict:
    return {
        "id": "ev_map", "title": "New map", "title_zh": "新地图", "source": "Wire",
        "url": "https://wire.test/map", "category": "tech", "score": 4.2, "published_ts": 1796952000,
        "others": [{"source": "路网", "title": "路线图", "url": "https://route.test/map"}],
    }


def git(*args: str, cwd: Path | None = None) -> str:
    return subprocess.run(["git", *args], cwd=cwd, check=True, text=True, capture_output=True).stdout.strip()


@patch.dict(os.environ, {
    "SITE_BASE_URL": SITE, "SIGNAL_BRIEF_FREEZE_DAILY_ARCHIVE": "1",
    "SIGNAL_PULSE_URL": "", "CF_WEB_ANALYTICS_TOKEN": "",
})
class DailyArchiveStateTests(unittest.TestCase):
    def _build(self, app: Path, day: datetime, headline: str | None = None,
               events: list[dict] | None = None) -> list[str]:
        stamp = day.date().isoformat()
        payload = {
            "date": stamp, "generated_at": f"{stamp} 08:30",
            "daily_digest": {"headline": headline or f"Archived headline {stamp}", "summary": "Fixture"},
            "events": events or [],
        }
        with (
            patch.object(bundle, "datetime", wraps=datetime) as clock,
            patch.object(bundle, "_make_og_cover_png"),
            patch.object(bundle, "_make_podcast_cover_png"),
            patch.object(bundle, "write_podcast_xml"),
        ):
            clock.now.return_value = day
            return bundle.write_pwa_app_bundle(app, payload, "<html></html>", keep_days=7)

    def _empty(self, state: Path) -> None:
        (state / INDEX).parent.mkdir(parents=True)
        (state / INDEX).write_text("{}\n")

    def _commit(self, state: Path) -> None:
        git("add", "--", "daily", "en/daily", "og/daily", cwd=state)
        git("-c", "user.name=Test", "-c", "user.email=test@example.test",
            "commit", "-m", "Archive public daily editions", cwd=state)
        git("push", "origin", "HEAD:refs/heads/daily-archive", cwd=state)

    def test_clean_git_checkouts_keep_editions_after_rotation_and_cache_miss(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            remote, initial = root / "remote.git", root / "seed"
            git("init", "--bare", str(remote))
            git("init", str(initial))
            git("remote", "add", "origin", str(remote), cwd=initial)
            self._empty(initial)
            previous = None

            for offset in range(9):
                app = root / f"app-{offset}"
                state = root / f"state-{offset}"
                if offset == 0:
                    state = initial
                else:
                    git("clone", "--branch", "daily-archive", "--depth", "1",
                        remote.as_uri(), str(state))
                restore(state, app)
                if previous and offset != 8:
                    shutil.copytree(previous / "data" / "archive", app / "data" / "archive")
                dates = self._build(app, START + timedelta(days=offset))
                self.assertEqual(len(dates), 1 if offset == 8 else min(offset + 1, 7))
                if offset == 0:
                    baseline = [(app / name).read_bytes() for name in FIRST_ASSETS]
                self.assertEqual([(app / name).read_bytes() for name in FIRST_ASSETS], baseline)
                if offset in (7, 8):
                    self.assertFalse((app / "data" / "archive" / f"{FIRST}.json").exists())
                    for indexed in ("daily/index.html", "en/daily/index.html", "sitemap.xml"):
                        self.assertIn(FIRST, (app / indexed).read_text())
                    cn, en = (baseline[i].decode() for i in range(2))
                    self.assertIn(f'rel="canonical" href="{SITE}/{FIRST_ASSETS[0]}"', cn)
                    self.assertIn(f'rel="canonical" href="{SITE}/{FIRST_ASSETS[1]}"', en)
                    self.assertIn(f'hreflang="en" href="{SITE}/{FIRST_ASSETS[1]}"', cn)
                    self.assertIn(f'hreflang="zh-CN" href="{SITE}/{FIRST_ASSETS[0]}"', en)
                    self.assertTrue(baseline[2].startswith(b"\x89PNG\r\n\x1a\n"))

                save(state, app)
                self._commit(state)
                self.assertEqual(len(git("ls-files", cwd=state).splitlines()), 1 + 3 * (offset + 1))
                self.assertFalse((state / "data").exists())

                if offset == 0:
                    self._build(app, START, "Updated only in live data")
                    self.assertEqual([(app / name).read_bytes() for name in FIRST_ASSETS], baseline)
                    self.assertEqual(json.loads((app / "data/latest.json").read_bytes())
                                     ["daily_digest"]["headline"], "Updated only in live data")
                    save(state, app)
                    self.assertEqual(git("status", "--porcelain", cwd=state), "")
                previous = app

    def test_story_archive_restores_only_indexed_assets_and_keeps_edited_pages(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            state, first, second, last = (root / name for name in ("state", "first", "second", "last"))
            self._empty(state)
            restore(state, first)
            self._build(first, START, events=[story()])
            (first / STORY / "exclude.txt").write_text("ignored")
            save(state, first)
            saved = {str(file.relative_to(state)) for file in state.rglob("*") if file.is_file()}
            self.assertEqual(saved, {INDEX, *FIRST_ASSETS, STORY_INDEX, *story_assets(STORY)})
            (state / STORY / "unlisted.js").write_text("ignored")
            restore(state, second)
            self.assertFalse((second / STORY / "unlisted.js").exists())
            self.assertFalse((second / "data").exists())
            self._build(second, START, events=[dict(story(), impact_en="New details")])
            save(state, second)
            restore(state, last)
            self._build(last, START + timedelta(days=9))
            self.assertIn("New details", (last / f"en/{STORY}index.html").read_text())
            for prefix in ("", "en/"):
                self.assertIn(f"{SITE}/{prefix}{STORY}", (last / "sitemap.xml").read_text())
                self.assertIn("ev_map", (last / prefix / "stories/index.html").read_text())
            save(state, last)

    def test_story_archive_rejects_lost_links_or_assets(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            app, state = root / "app", root / "state"
            self._empty(state)
            restore(state, app)
            self._build(app, START, events=[story()])
            save(state, app)
            manifest = (state / STORY_INDEX).read_bytes()
            (app / STORY_INDEX).write_text("{}")
            with self.assertRaisesRegex(ValueError, "dropped previously archived stories"):
                save(state, app)
            (app / STORY_INDEX).write_bytes(manifest)
            sitemap = app / "sitemap.xml"
            original = sitemap.read_text()
            sitemap.write_text(original.replace(f"{SITE}/en/{STORY}", f"{SITE}/missing/"))
            with self.assertRaisesRegex(ValueError, "Sitemap dropped archived story"):
                save(state, app)
            sitemap.write_text(original)
            (app / STORY / "card.png").write_text("broken")
            with self.assertRaisesRegex(ValueError, "not a PNG"):
                save(state, app)
            for name in story_assets(STORY):
                with self.subTest(name=name):
                    file = state / name
                    valid = file.read_bytes()
                    file.unlink()
                    with self.assertRaises(FileNotFoundError):
                        restore(state, root / "broken")
                    self.assertFalse((root / "broken").exists())
                    file.write_bytes(valid)
            (state / STORY_INDEX).unlink()
            with self.assertRaisesRegex(ValueError, "Missing story"):
                restore(state, root / "broken")

    def test_story_archive_rejects_traversal_and_symlinks(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            state = root / "state"
            self._empty(state)
            manifest = state / STORY_INDEX
            manifest.parent.mkdir()
            row = {"zh": "地图", "en": "Map", "count": 2}
            for path in ("../data/", "stories/2026-12-11/../", "stories/2026-12-11/ev_map/data/",
                         "stories/2026-13-11/ev_map/", "stories/2026-12-11/ev_map%2f..%2f/"):
                with self.subTest(path=path):
                    manifest.write_text(json.dumps({path: row}))
                    with self.assertRaises(ValueError):
                        restore(state, root / "unsafe")
            manifest.write_text(json.dumps({STORY: row}))
            (state / "stories" / FIRST).symlink_to(root, target_is_directory=True)
            with self.assertRaisesRegex(ValueError, "symlink"):
                restore(state, root / "unsafe")
            self.assertFalse((root / "unsafe").exists())

    def test_restore_or_save_fails_closed_on_incomplete_archive(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            app, state = root / "app", root / "state"
            self._empty(state)
            restore(state, app)
            self._build(app, START)
            save(state, app)
            valid = (state / INDEX).read_bytes()
            # A truncated build cannot publish (or advance the archive branch).
            (app / INDEX).write_text("{}")
            with self.assertRaisesRegex(ValueError, "previously archived metadata"):
                save(state, app)
            self.assertEqual((state / INDEX).read_bytes(), valid)
            (app / INDEX).write_bytes(valid)
            sitemap = app / "sitemap.xml"
            sitemap.write_text(sitemap.read_text().replace(f"{SITE}/{FIRST_ASSETS[1]}", f"{SITE}/missing.html"))
            with self.assertRaisesRegex(ValueError, "Sitemap dropped"):
                save(state, app)
            # Missing state media stops a clean build instead of silently recreating the archive.
            (state / FIRST_ASSETS[2]).unlink()
            with self.assertRaises(FileNotFoundError):
                restore(state, root / "new")
            self.assertFalse((root / "new").exists())


if __name__ == "__main__":
    unittest.main()
