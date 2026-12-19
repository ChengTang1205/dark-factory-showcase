"""Build both language routes for the browser-only grouping tool."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urljoin

from brief_runner.brief_play import write_play


class GroupingPlayground(unittest.TestCase):
    def test_nested_site_and_language_links(self):
        site = "https://example.test/subpath/"
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            urls = write_play(root, site)
            self.assertEqual(urls, [site + "lab/play/", site + "en/lab/play/"])
            for name in ("play.css", "play.js"):
                self.assertGreater((root / "lab/play" / name).stat().st_size, 100)
            for prefix in ("", "en/"):
                path = prefix + "lab/play/"
                page = (root / path / "index.html").read_text(encoding="utf-8")
                self.assertIn(f'<link rel="canonical" href="{site}{path}"', page)
                for href in urls:
                    self.assertIn(f'href="{href}"', page)
                self.assertIn('id="titles"', page)
                self.assertIn("RSS", page.split("<h1>", 1)[1].split("</h1>", 1)[0])
                self.assertIn("Use my headlines" if prefix else "粘贴自己的标题", page)
                self.assertIn("stay in your browser" if prefix else "不会上传", page)
                self.assertIn('data-star-context="play_star"', page)
                self.assertIn('data-github-target="github_play_star"', page)
                self.assertIn('id="results" hidden', page)
                self.assertIn('spellcheck="false"', page)
                self.assertNotIn("<form", page)
                self.assertEqual(page.count("data-sample="), 4)
                for ref in ("lab/play/play.js", "lab/play/play.css", "lab/dedup/signal-brief-dedup.zip",
                            prefix + "open-source/", prefix + "lab/dedup/"):
                    link = ("../../../" if prefix else "../../") + ref
                    self.assertIn(f'"{link}"', page)
                    self.assertEqual(urljoin(site + path, link), site + ref)
                sample = page.split("<textarea", 1)[1].split(">", 1)[1].split("</textarea>", 1)[0]
                self.assertIn("Tesla" if prefix else "黄金", sample)
                self.assertIn("Group headlines" if prefix else "开始分组", page)

    def test_results_lead_to_installable_python_and_zip_fallback(self):
        github = "https://github.com/ChengTang1205/signal-brief"
        command = (f"python -m pip install {github}/releases/download/dedup-v0.1.1/"
                   "signal_brief_dedup-0.1.1-py3-none-any.whl\nsignal-brief-dedup headlines.txt")
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            write_play(root, "https://example.test/")
            for prefix in ("", "en/"):
                page = (root / prefix / "lab/play/index.html").read_text(encoding="utf-8")
                results = page.split('<section id="results" hidden>', 1)[1].split("</section>", 1)[0]
                self.assertIn('href="#python"', results)
                self.assertIn(f'href="{github}/issues/new?template=dedup.yml" data-github-target="github_play_feedback"', results)
                self.assertIn("redacted example" if prefix else "脱敏示例", results)
                panel = page.split('<aside id="python"', 1)[1].split("</aside>", 1)[0]
                self.assertIn('id="txt"', panel)
                self.assertIn(f'>{command}</code>', panel)
                self.assertIn("python3 signal-brief-dedup.zip --file headlines.txt", panel)
                self.assertIn(f'href="{github}/blob/main/docs/dedup-python.md" data-github-target="github_play_package"', panel)
                self.assertIn('data-github-target="github_play_engine"', panel)
                self.assertIn('data-github-target="github_play_code"', panel)
