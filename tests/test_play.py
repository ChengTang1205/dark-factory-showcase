"""Build both language routes for the browser-only grouping tool."""

import subprocess
import sys
import unittest
from html import unescape
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urljoin

from brief_runner.brief_play import write_play
from brief_runner.brief_lab import write_lab
from brief_runner.news_dedup_engine import NewsDeduplicator, NewsItem


class GroupingPlayground(unittest.TestCase):
    def test_live_replay_is_safe_reproducible_and_requires_distinct_publishers(self):
        a = {"title": "Launch <a> on Monday", "source": "BBC World", "others": [
            {"title": "skip same publisher", "source": "BBC Sport"},
            {"title": "Launch on Monday", "source": "AP"}]}
        b = {"title": "Sale & acquisition", "source": "CNBC", "others": [
            {"title": "Sale & acquisition", "source": "Mirror"},
            {"title": "Acquisition\nannounced", "source": "Reuters", "url": "private-feed"}]}
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            site = "https://example.test/project/"
            write_lab(root, site)
            write_play(root, site, {"events": [a, b], "generated_at": "2026-12-29 15:02"})
            rows = [a["title"], b["title"], "Launch on Monday", "Acquisition announced"]
            for prefix in ("", "en/"):
                html = (root / prefix / "lab/play/index.html").read_text(encoding="utf-8")
                self.assertNotIn("private-feed", html)
                self.assertNotIn("skip same publisher", html)
                self.assertNotIn("Launch <a>", html)
                raw = html.split('<template id="data-edition">')[1].split('</template>')[0]
                self.assertEqual(unescape(raw).splitlines(), rows)
                self.assertIn('2026-12-29 15:02', html)
            input_file = root / "headlines.txt"
            input_file.write_text("\n".join(rows), encoding="utf-8")
            report = subprocess.check_output(
                [sys.executable, str(root / "lab/dedup/signal-brief-dedup.zip"), "--file", str(input_file)],
                encoding="utf-8")
            for row in rows:
                self.assertIn(row, report)
            write_play(root, site, {"events": [a, a]})
            self.assertNotIn('id="data-edition"', (root / "lab/play/index.html").read_text(encoding="utf-8"))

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
                self.assertEqual(page.count("data-sample="), 7)
                for ref in ("lab/play/play.js", "lab/play/play.css", "lab/dedup/signal-brief-dedup.zip",
                            prefix + "open-source/", prefix + "lab/dedup/"):
                    link = ("../../../" if prefix else "../../") + ref
                    self.assertIn(f'"{link}"', page)
                    self.assertEqual(urljoin(site + path, link), site + ref)
                sample = page.split("<textarea", 1)[1].split(">", 1)[1].split("</textarea>", 1)[0]
                self.assertIn("Tesla" if prefix else "黄金", sample)
                self.assertIn("Group headlines" if prefix else "开始分组", page)

    def test_fictional_contrast_uses_the_current_download_in_both_languages(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            site = "https://example.test/my-brief/"
            write_lab(root, site)
            write_play(root, site)
            for prefix in ("", "en/"):
                page = (root / prefix / "lab/play/index.html").read_text(encoding="utf-8")
                self.assertIn("Fictional Chinese headlines" if prefix else "虚构标题实验", page)
                self.assertIn('data-sample="contrast"', page)
                titles = unescape(page.split('<template id="data-contrast">')[1].split("</template>")[0])
                self.assertEqual(titles.splitlines(), ["星屿科技本周没有发布新一代激光雷达", "星屿科技本周发布新一代激光雷达"])
            for text, groups in ((titles, 2), (titles.replace("没有", ""), 1)):
                inputs = root / "headlines.txt"
                inputs.write_text(text, encoding="utf-8")
                result = subprocess.check_output([sys.executable, str(root / "lab/dedup/signal-brief-dedup.zip"),
                                                  "--file", str(inputs)], encoding="utf-8")
                self.assertEqual(result.splitlines()[0], f"2 headlines / {groups} events")

    def test_quick_preview_uses_real_archived_inputs_and_matches_python(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            write_play(root, "https://example.test/")
            for prefix in ("", "en/"):
                page = (root / prefix / "lab/play/index.html").read_text(encoding="utf-8")
                self.assertIn('data-sample="quick"', page)
                self.assertIn('id="quick-edit"', page)

                def sample(name):
                    text = page.split(f'<template id="data-{name}">')[1].split('</template>')[0]
                    return unescape(text).splitlines()

                quick = sample("quick")
                models = sample("models")
                self.assertEqual(quick, [models[n-1] for n in (2, 6, 1, 7, 4, 8)])
                items = [NewsItem(str(i), title, title) for i, title in enumerate(quick, 1)]
                groups = NewsDeduplicator().cluster(items)
                self.assertCountEqual([sorted(c.member_ids) for c in groups],
                                      [["1", "3", "5"], ["2", "4", "6"]])

    def test_results_lead_to_installable_python_and_zip_fallback(self):
        github = "https://github.com/ChengTang1205/signal-brief"
        command = (f"python -m pip install {github}/releases/download/v1.5.0/"
                   "signal_brief_dedup-0.1.2-py3-none-any.whl\nsignal-brief-dedup headlines.txt")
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
