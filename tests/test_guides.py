"""Check the bilingual guides on a project site with a GitHub Pages path prefix."""

from html.parser import HTMLParser
import json
from pathlib import Path
import re
import struct
import unittest
from tempfile import TemporaryDirectory
from urllib.parse import urljoin

from brief_runner.brief_guides import write_guides
from brief_runner.site_config import inject_page_services


BASE = "https://reader.example.org/my-brief/"
GUIDES = ("", "dedup/", "research/", "actions/")


class Page(HTMLParser):
    def __init__(self, source, url):
        super().__init__()
        self.url = url
        self.meta = {}
        self.anchors = []
        self.hreflang = {}
        self.stars = []
        self.pulse = []
        self.feed(source)
        self.schema = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', source).group(1))

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "meta":
            self.meta[attrs.get("name") or attrs.get("property")] = attrs.get("content", "")
        elif tag == "html":
            self.language = attrs["lang"]
        elif tag == "link" and attrs.get("rel") == "canonical":
            self.canonical = attrs["href"]
        elif tag == "link" and attrs.get("rel") == "alternate":
            self.hreflang[attrs["hreflang"]] = attrs["href"]
        elif tag == "a":
            self.anchors.append(urljoin(self.url, attrs["href"]))
            if attrs.get("data-star-context"):
                self.stars.append((attrs["data-star-context"], attrs["data-github-target"]))
        elif tag == "script" and "src" in attrs:
            self.pulse.append(urljoin(self.url, attrs["src"]))


class GuideTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.root = Path(tmp.name)
        cls.paths = write_guides(cls.root, BASE)
        inject_page_services(cls.root, {"PULSE_URL": "https://stats.example.org/pulse"})

    def source(self, path):
        return (self.root / path / "index.html").read_text(encoding="utf-8")

    def test_sitemap_and_metadata(self):
        self.assertCountEqual(self.paths, [p + "guides/" + k for p in ("", "en/") for k in GUIDES])
        images, headings = set(), set()
        for path in self.paths:
            with self.subTest(path=path):
                page = Page(self.source(path), BASE + path)
                self.assertEqual(page.canonical, page.url)
                self.assertEqual(page.meta["og:url"], page.url)
                self.assertEqual(page.meta["twitter:image"], page.meta["og:image"])
                self.assertEqual(page.meta["twitter:card"], "summary_large_image")
                self.assertEqual(page.meta["description"], page.schema["description"])
                self.assertEqual(page.schema["url"], page.url)
                self.assertEqual(page.schema["inLanguage"], page.language)
                self.assertEqual(page.schema["@type"], "CollectionPage" if path.endswith("guides/") else "TechArticle")
                self.assertEqual(page.schema["image"], page.meta["og:image"])
                image = page.meta["og:image"]
                self.assertTrue(image.startswith(BASE))
                png = (self.root / image.removeprefix(BASE)).read_bytes()
                self.assertEqual(png[:8], b"\x89PNG\r\n\x1a\n")
                self.assertEqual(struct.unpack_from(">II", png, 16), (1200, 630))
                self.assertEqual(self.source(path).count("<h1>"), 1)
                headings.add(page.schema["headline"])
                images.add(image)
        self.assertEqual(len(headings), 8)
        self.assertEqual(len(images), 4)

    def test_alternates_navigation_and_analytics(self):
        for path in self.paths:
            with self.subTest(path=path):
                page = Page(self.source(path), BASE + path)
                suffix = path.removeprefix("en/")
                en = path.startswith("en/")
                local = BASE + ("en/" if en else "")
                self.assertEqual(page.language, "en" if en else "zh-CN")
                self.assertEqual(page.hreflang, {
                    "zh-CN": BASE + suffix, "x-default": BASE + suffix, "en": BASE + "en/" + suffix})
                self.assertIn(page.hreflang["zh-CN" if en else "en"], page.anchors)
                for key in GUIDES:
                    dest = local + "guides/" + key
                    if dest != page.url:
                        self.assertIn(dest, page.anchors)
                self.assertIn(local + "open-source/", page.anchors)
                self.assertEqual(page.stars, [("guide_star", "github_guide_star")])
                self.assertEqual(page.pulse, [BASE + "pulse.js"])
                if en:
                    self.assertNotRegex(page.schema["headline"] + page.meta["description"], r"[\u3400-\u9fff]")
                if suffix == "guides/dedup/":
                    self.assertIn(local + "lab/play/", page.anchors)
                    self.assertIn(BASE + "lab/dedup/signal-brief-dedup.zip", page.anchors)
                if suffix == "guides/research/":
                    self.assertIn(BASE + "builder/?preset=research&lang=" + ("en" if en else "zh"), page.anchors)

    def test_tutorials_link_working_examples(self):
        for prefix in ("guides/", "en/guides/"):
            dedup = self.source(prefix + "dedup/")
            for arg in ("--example revenue", "--example merger", "--file headlines.txt"):
                self.assertIn("python3 signal-brief-dedup.zip " + arg, dedup)
            for term in ("signal-brief-dedup headlines.txt", "/releases/download/dedup-v0.1.0/",
                         "match_titles", "verify_groups.py", "github_guide_package"):
                self.assertIn(term, dedup)
            research = self.source(prefix + "research/")
            for term in ("arXiv cs.AI", "HuggingFace Daily Papers", "boost_keywords", "python3 -m json.tool feeds.json"):
                self.assertIn(term, research)
            actions = self.source(prefix + "actions/")
            for term in ("Build &amp; Deploy Signal Brief", "brief_runner/feeds.json", "Run workflow",
                         "my-brief/rss.xml", "github.com/ChengTang1205/signal-brief/generate"):
                self.assertIn(term, actions)
