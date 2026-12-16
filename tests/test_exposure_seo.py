"""Check the bilingual link graph and previews before browser scripts run."""
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import struct
from tempfile import TemporaryDirectory
import unittest
from urllib.parse import urljoin

from brief_runner.brief_events import write_event_pages
from brief_runner.brief_guides import write_guides
from brief_runner.brief_lab import write_lab
from brief_runner.brief_play import write_play


BASE = "https://example.test/reader/app/"


class Page(HTMLParser):
    def __init__(self, root, path):
        super().__init__()
        self.url = BASE + path
        self.meta, self.languages, self.destinations = {}, {}, set()
        self.html = (root / path / "index.html").read_text(encoding="utf-8")
        self.feed(self.html)
        self.schema = json.loads(re.search(r'application/ld\+json">(.*?)</script>', self.html).group(1))

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "meta":
            self.meta[attrs.get("property") or attrs.get("name")] = attrs.get("content")
        if tag == "link" and attrs.get("rel") == "canonical":
            self.canonical = attrs["href"]
        if tag == "link" and attrs.get("hreflang"):
            self.languages[attrs["hreflang"]] = attrs["href"]
        if tag == "a":
            self.destinations.add(urljoin(self.url, attrs["href"]))


class ExposureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.root = Path(folder.name)
        write_lab(cls.root, BASE)
        write_play(cls.root, BASE)
        write_guides(cls.root, BASE)
        event = {"id": "example", "title": 'A & B "launch" a product', "title_zh": "新品发布",
                 "url": "https://source.test/en", "source": "Daily",
                 "others": [{"title": "新产品的功能", "source": "科技日报", "url": "https://source.test/zh"}]}
        write_event_pages(cls.root, {"date": "2026-12-12", "events": [event]}, BASE)
        cls.story = event["event_path"]

    def test_stories_and_tool_have_share_images_and_canonical_links(self):
        for trail in ("stories/", self.story, "lab/play/"):
            for prefix in ("", "en/"):
                with self.subTest(path=prefix + trail):
                    page = Page(self.root, prefix + trail)
                    self.assertEqual(page.languages, {
                        "en": BASE + "en/" + trail, "zh-CN": BASE + trail, "x-default": BASE + trail})
                    self.assertEqual(page.url, page.canonical)
                    self.assertEqual(page.meta["og:url"], page.url)
                    self.assertEqual(page.schema["url"], page.url)
                    self.assertEqual(page.schema["inLanguage"], "en" if prefix else "zh-CN")
                    self.assertEqual(page.meta["twitter:card"], "summary_large_image")
                    self.assertEqual(page.meta["description"], page.schema["description"])
                    self.assertIn(BASE + prefix + "lab/quiz/", page.destinations)
                    for key in ("title", "description", "image", "image:alt"):
                        self.assertTrue(page.meta["og:" + key])
                        self.assertEqual(page.meta["twitter:" + key], page.meta["og:" + key])
                    image = page.meta["og:image"]
                    self.assertEqual(page.schema["image"], image)
                    self.assertTrue(image.startswith(BASE))
                    png = (self.root / image.removeprefix(BASE)).read_bytes()
                    self.assertEqual(struct.unpack_from(">II", png, 16), (1200, 630))

    def test_guide_tool_and_story_paths_stay_in_language(self):
        for prefix in ("", "en/"):
            local = BASE + prefix
            tool = Page(self.root, prefix + "lab/play/")
            self.assertEqual(tool.schema["@type"], "WebApplication")
            self.assertTrue(tool.schema["isAccessibleForFree"])
            self.assertIn(local + "guides/dedup/", tool.destinations)
            self.assertTrue(tool.meta["og:image"].endswith("merger-en.png" if prefix else "markets-zh.png"))
            guide = Page(self.root, prefix + "guides/dedup/")
            self.assertIn(local + "lab/quiz/", guide.destinations)
            for slug in ("actions", "research"):
                page = Page(self.root, prefix + "guides/" + slug + "/")
                self.assertIn(local + "n8n/", page.destinations)
            article = Page(self.root, prefix + self.story)
            self.assertEqual(article.schema["isPartOf"]["url"], local + "stories/")
            self.assertIn(local + "stories/", article.destinations)
            self.assertIn(local + self.story, Page(self.root, prefix + "stories/").destinations)
        self.assertIn(BASE + "en/live/", Page(self.root, "en/stories/").destinations)
