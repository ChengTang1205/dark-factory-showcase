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
from daily_archive_state import INDEX, edition_paths, restore, save


SITE = "https://example.test/signal-brief"
START = datetime(2026, 12, 11)
FIRST = START.date().isoformat()
FIRST_ASSETS = edition_paths(FIRST)


def git(*args: str, cwd: Path | None = None) -> str:
    return subprocess.run(["git", *args], cwd=cwd, check=True, text=True, capture_output=True).stdout.strip()


@patch.dict(os.environ, {
    "SITE_BASE_URL": SITE, "SIGNAL_BRIEF_FREEZE_DAILY_ARCHIVE": "1",
    "SIGNAL_PULSE_URL": "", "CF_WEB_ANALYTICS_TOKEN": "",
})
class DailyArchiveStateTests(unittest.TestCase):
    def _build(self, app: Path, day: datetime, headline: str | None = None) -> list[str]:
        stamp = day.date().isoformat()
        payload = {
            "date": stamp, "generated_at": f"{stamp} 08:30",
            "daily_digest": {"headline": headline or f"Archived headline {stamp}", "summary": "Fixture"},
            "events": [],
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
