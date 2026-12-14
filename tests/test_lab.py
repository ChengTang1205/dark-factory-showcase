"""The public replay and the source download must use the same groupings."""

import html
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

from brief_runner.brief_lab import write_lab


class DedupLabTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.urls = write_lab(self.root, "https://example.test/brief/")
        self.lab = self.root / "lab" / "dedup"
        self.download = self.lab / "signal-brief-dedup.zip"

    def run_cli(self, *args):
        # Isolated mode excludes the checkout and user-installed modules.
        return subprocess.run(
            [sys.executable, "-I", "-X", "utf8", str(self.download), *args],
            cwd=self.root, check=True, capture_output=True, encoding="utf-8",
        ).stdout

    def test_static_assets_and_download(self):
        self.assertEqual(self.urls, ["https://example.test/brief/lab/dedup/"])
        page = (self.lab / "index.html").read_text(encoding="utf-8")
        self.assertIn(f'rel="canonical" href="{self.urls[0]}"', page)
        for filename in ("lab.js", "lab.css", "news_dedup_engine.py", self.download.name):
            self.assertIn(f'"./{filename}"', page)
            self.assertTrue((self.lab / filename).is_file())
        with ZipFile(self.download) as archive:
            self.assertIn(b"MIT License", archive.read("LICENSE"))
            self.assertEqual(archive.read("news_dedup_engine.py"), (self.lab / "news_dedup_engine.py").read_bytes())
            examples = json.loads(archive.read("examples.json"))
        expected = {"revenue": (14, 1, 14), "models": (11, 4, 3), "markets": (9, 1, 7), "merger": (7, 1, 1)}
        self.assertEqual(examples.keys(), expected.keys())
        for key, (titles, original, replay) in expected.items():
            with self.subTest(case=key):
                panel = page.split(f'<article id="{key}"', 1)[1].split("</article>", 1)[0]
                before, after = panel.split('<div data-result="replay">')
                self.assertEqual(before.count('class="group"'), original)
                self.assertEqual(after.count('class="group"'), replay)
                output = self.run_cli("--example", key)
                self.assertEqual(output.splitlines()[0], f"{titles} headlines / {replay} events")
                self.assertEqual(len(examples[key]), titles)
                for title in examples[key]:
                    self.assertIn(html.escape(title), after)
                    self.assertIn(title, output)

    def test_local_titles_with_blank_lines_and_utf8_bom(self):
        path = self.root / "headlines.txt"
        path.write_text("甲方公司11月营收上升\n\n乙方公司11月营收上升\n", encoding="utf-8-sig")
        result = self.run_cli("--file", str(path))
        self.assertIn("2 headlines / 2 events", result)
        self.assertNotIn("\ufeff", result)


if __name__ == "__main__":
    unittest.main()
