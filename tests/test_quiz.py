"""Test the two public quiz routes and the standalone, untracked export."""

import json
import struct
import re
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urljoin

from brief_runner.brief_quiz import write_quiz
from brief_runner.site_config import inject_page_services


class QuizPages(unittest.TestCase):
    def setUp(self):
        work = TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name) / "site"
        self.space = Path(work.name) / "space"
        self.site = "https://example.test/subpath/"
        self.urls = write_quiz(self.root, self.site, space_dir=self.space)
        inject_page_services(self.root, {"PULSE_URL": "https://stats.test/pulse"})

    def test_localized_paths_assets_and_share_previews(self):
        self.assertEqual(self.urls, [self.site + "lab/quiz/", self.site + "en/lab/quiz/"])
        for prefix, lang in (("", "zh"), ("en/", "en")):
            path = prefix + "lab/quiz/"
            html = (self.root / path / "index.html").read_text(encoding="utf-8")
            url = self.site + path
            self.assertIn(f'<link rel="canonical" href="{url}"', html)
            self.assertIn(f'<meta property="og:url" content="{url}"', html)
            for other in self.urls:
                self.assertIn(f'href="{other}"', html)
            self.assertEqual(html.count('data-endpoint="https://stats.test/pulse"'), 1)
            refs = [urljoin(url, ref) for ref in re.findall(r'(?:src|href)="(.*?)"', html)]
            for asset in ("lab/quiz/quiz.css", "lab/quiz/quiz.js", "pulse.js",
                          prefix + "lab/play/", prefix + "lab/dedup/"):
                self.assertIn(self.site + asset, refs)
            name = f"lab/quiz/quiz-{lang}.png"
            self.assertIn(f'property="og:image" content="{self.site}{name}"', html)
            self.assertIn(f'name="twitter:image" content="{self.site}{name}"', html)
            self.assertEqual(struct.unpack_from(">II", (self.root / name).read_bytes(), 16), (1200, 630))
            first = html.split('id="first">')[1].split("</h2>")[0]
            self.assertIn("on the day" if prefix else "日内", first)
            self.assertNotIn("hf_quiz", html)

    def test_both_editions_replay_original_full_samples(self):
        page = (self.space / "index.html").read_text(encoding="utf-8")
        self.assertIn('data-space="true"', page)
        self.assertNotIn('src="', page)
        self.assertNotIn("data-endpoint=", page)
        self.assertIn(self.site + "en/lab/play/?utm_source=hf_quiz", page)
        data = json.loads(page.split('id="data">')[1].split("</script>")[0])
        cases = data["questions"]
        self.assertEqual([(q["key"], q["same"]) for q in cases],
                         [("markets", True), ("revenue", False), ("merger", True), ("models", False)])
        for q in cases:
            for lang in ("en", "zh"):
                for text, term in zip(q[lang]["titles"], q[lang]["highlights"]):
                    self.assertIn(term, text)
                    self.assertEqual(bool(re.search(r"[\u3400-\u9fff]", text)), lang == "zh")
