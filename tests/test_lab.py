"""The public replay and the source download must use the same groupings."""

import html
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from urllib.parse import urljoin, urlsplit
from zipfile import ZipFile

from brief_runner.brief_lab import write_lab
from brief_runner.site_config import inject_page_services


BASE = "https://example.test/brief/"
HUBS = {"zh-CN": "lab/dedup/", "en": "en/lab/dedup/"}
COUNTS = {"revenue": (14, 1, 14), "models": (11, 4, 3), "markets": (9, 1, 7), "merger": (7, 1, 1)}
HAN = re.compile(r"[\u3400-\u9fff]")


class LabPage(HTMLParser):
    """Read the static page as served, without running the language switcher."""

    def __init__(self, source):
        super().__init__()
        self.tags = {}
        self.headings = []
        self.text = []
        self.in_heading = False
        self.feed(source)
        self.close()

    def handle_starttag(self, tag, attrs):
        self.tags.setdefault(tag, []).append(dict(attrs))
        if tag == "h1":
            self.headings.append("")
            self.in_heading = True

    def handle_endtag(self, tag):
        if tag == "h1":
            self.in_heading = False

    def handle_data(self, data):
        self.text.append(data)
        if self.in_heading:
            self.headings[-1] += data


class DedupLabTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.urls = write_lab(self.root, BASE)
        self.lab = self.root / "lab" / "dedup"
        self.download = self.lab / "signal-brief-dedup.zip"

    def run_cli(self, *args):
        # Isolated mode excludes the checkout and user-installed modules.
        return subprocess.run(
            [sys.executable, "-I", "-X", "utf8", str(self.download), *args],
            cwd=self.root, check=True, capture_output=True, encoding="utf-8",
        ).stdout

    def test_sitemap_urls_and_assets_under_project_path(self):
        paths = list(HUBS.values()) + [f"{hub}{key}/" for hub in HUBS.values() for key in COUNTS]
        self.assertCountEqual(self.urls, [BASE + path for path in paths + ["en/tour/"]])
        inject_page_services(self.root, {"PULSE_URL": "https://stats.test/pulse"})
        for path in paths:
            with self.subTest(path=path):
                page = LabPage((self.root / path / "index.html").read_text(encoding="utf-8"))
                links = page.tags["link"]
                self.assertEqual([a["href"] for a in links if a.get("rel") == "canonical"], [BASE + path])
                resources = [a["href"] for a in links if a.get("rel") == "stylesheet"]
                resources.extend(a["href"] for a in page.tags["a"] if "href" in a)
                resources.extend(s["src"] for s in page.tags["script"] if "src" in s)
                # Root-relative links can work on the public host and still break on GitHub Pages.
                resolved = [urljoin(BASE + path, urlsplit(ref).path) for ref in resources
                            if not urlsplit(ref).scheme and not ref.startswith("/")]
                for name in ("lab.css", "lab.js", self.download.name, "news_dedup_engine.py"):
                    self.assertIn(BASE + HUBS["zh-CN"] + name, resolved)
                    self.assertTrue((self.lab / name).is_file())
                self.assertEqual(resolved.count(BASE + "pulse.js"), 1)

    def test_english_tour_compares_both_replays_and_supports_subpaths(self):
        inject_page_services(self.root, {"PULSE_URL": "https://stats.test/pulse"})
        path = "en/tour/"
        page = LabPage((self.root / path / "index.html").read_text(encoding="utf-8"))
        self.assertEqual(page.tags["html"][0]["lang"], "en")
        self.assertEqual([a["href"] for a in page.tags["link"] if a.get("rel") == "canonical"], [BASE + path])
        self.assertEqual([a["data-example"] for a in page.tags["article"]], ["revenue", "merger"])
        self.assertEqual([a["data-view"] for a in page.tags["figure"]], ["archive", "replay"] * 2)
        self.assertEqual(len(page.tags["path"]), (14 + 7) * 2)
        self.assertEqual(len(page.tags["rect"]), 1 + 14 + 1 + 1)
        self.assertEqual([s["src"] for s in page.tags["script"] if "src" in s], ["../../pulse.js"])
        links = {urljoin(BASE + path, a["href"]) for a in page.tags["a"]}
        for ref in ("en/lab/dedup/merger/", "en/lab/dedup/revenue/", "lab/dedup/signal-brief-dedup.zip",
                    "?lang=en", "en/stories/", "builder/?lang=en"):
            self.assertIn(BASE + ref, links)
        self.assertIn("https://github.com/ChengTang1205/signal-brief", links)
        text = " ".join(page.text)
        self.assertNotRegex(text, HAN)
        for term in ("Replay · 14 groups", "Replay · 1 group", "Acer", "GlobalWafers", "SpaceX"):
            self.assertIn(term, text)

    def test_localized_case_pages_and_share_cards(self):
        with ZipFile(self.download) as archive:
            examples = json.loads(archive.read("examples.json"))
        translations = Path(__file__).resolve().parents[1] / "brief_runner/lab/title_translations.json"
        translated = json.loads(translations.read_text(encoding="utf-8"))
        self.assertCountEqual(translated, [title for group in examples.values() for title in group])
        for lang, hub in HUBS.items():
            cards = set()
            for key in COUNTS:
                with self.subTest(lang=lang, case=key):
                    path = f"{hub}{key}/"
                    page = LabPage((self.root / path / "index.html").read_text(encoding="utf-8"))
                    self.assertEqual(page.tags["html"][0]["lang"].split("-")[0], lang.split("-")[0])
                    play = next(a["href"] for a in page.tags["a"] if a.get("id") == "playCase")
                    prefix = "en/" if lang == "en" else ""
                    self.assertEqual(urljoin(BASE + path, play), BASE + prefix + "lab/play/?sample=" + key)
                    self.assertEqual(len(page.tags["article"]), 1)
                    self.assertEqual(len(page.headings), 1)
                    self.assertTrue(page.headings[0].strip())
                    self.assertEqual(bool(HAN.search(page.headings[0])), lang == "zh-CN")
                    text = " ".join(" ".join(page.text).split())
                    self.assertIn(f"signal-brief-dedup.zip --example {key}", text)
                    for title in examples[key]:
                        local = title if bool(HAN.search(title)) == (lang == "zh-CN") else translated[title]
                        self.assertIn(" ".join(local.split()), text)

                    alternates = {a["hreflang"]: a["href"] for a in page.tags["link"]
                                  if a.get("rel") == "alternate" and "hreflang" in a}
                    for locale, prefix in HUBS.items():
                        self.assertEqual(alternates.get(locale), f"{BASE}{prefix}{key}/")
                    targets = {urljoin(BASE + path, a["href"]).split("#")[0].split("?")[0]
                               for a in page.tags["a"] if "href" in a}
                    other_lang = "zh-CN" if lang == "en" else "en"
                    self.assertIn(alternates[other_lang], targets)
                    for other in COUNTS.keys() - {key}:
                        self.assertIn(f"{BASE}{hub}{other}/", targets)

                    metadata = {m.get("property") or m.get("name"): m.get("content") for m in page.tags["meta"]}
                    self.assertEqual(metadata.get("og:url"), BASE + path)
                    self.assertEqual(metadata.get("twitter:card"), "summary_large_image")
                    image = metadata["og:image"]
                    self.assertEqual(metadata.get("twitter:image"), image)
                    self.assertTrue(image.startswith(BASE), image)
                    name = urlsplit(image.removeprefix(BASE)).path
                    self.assertNotIn(name, cards)
                    cards.add(name)
                    png = (self.root / name).read_bytes()
                    self.assertTrue(png.startswith(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"))
                    self.assertEqual(struct.unpack_from(">II", png, 16), (1200, 630))

    def test_static_assets_and_download(self):
        page = (self.lab / "index.html").read_text(encoding="utf-8")
        with ZipFile(self.download) as archive:
            self.assertIn(b"MIT License", archive.read("LICENSE"))
            self.assertEqual(archive.read("news_dedup_engine.py"), (self.lab / "news_dedup_engine.py").read_bytes())
            examples = json.loads(archive.read("examples.json"))
        self.assertEqual(examples.keys(), COUNTS.keys())
        for key, (titles, original, replay) in COUNTS.items():
            with self.subTest(case=key):
                panel = page.split(f'<article id="{key}"', 1)[1].split("</article>", 1)[0]
                before, after = panel.split('<div data-result="replay">')
                self.assertEqual(before.count('class="group"'), original)
                self.assertEqual(after.count('class="group"'), replay)
                output = self.run_cli("--example", key)
                self.assertEqual(output.splitlines()[0], f"{titles} headlines / {replay} events")
                self.assertEqual(len(examples[key]), titles)
                for title in examples[key]:
                    self.assertIn(title, html.unescape(after))
                    self.assertIn(title, output)

    def test_local_titles_with_blank_lines_and_utf8_bom(self):
        path = self.root / "headlines.txt"
        path.write_text("甲方公司11月营收上升\n\n乙方公司11月营收上升\n", encoding="utf-8-sig")
        result = self.run_cli("--file", str(path))
        self.assertIn("2 headlines / 2 events", result)
        self.assertNotIn("\ufeff", result)


if __name__ == "__main__":
    unittest.main()
