import json
import re
import sys
import unittest
from pathlib import Path

RUNNER = Path(__file__).resolve().parents[1] / "brief_runner"
sys.path.insert(0, str(RUNNER))
from brief_enhancers import _ENTITY_RULES
from brief_seo import ENTITY_SEO_META
from en_labels import ENTITIES, english_source


class EnglishLabelTests(unittest.TestCase):
    def test_every_chinese_feed_has_a_display_name(self):
        feeds = json.loads((RUNNER / "feeds.json").read_text(encoding="utf-8"))["feeds"]
        for feed in feeds:
            name = feed["name"]
            with self.subTest(name=name):
                display = english_source(name, feed["url"])
                self.assertTrue(display)
                self.assertNotRegex(display, r"[\u3400-\u9fff]")
        self.assertEqual(english_source("IT之家"), "IT Home")
        self.assertEqual(english_source("共同社中文"), "Kyodo News Chinese Edition")

    def test_topic_labels_cover_the_reader_and_match_the_seo_pages(self):
        for name, _ in _ENTITY_RULES:
            if re.search(r"[\u3400-\u9fff]", name):
                self.assertIn(name, ENTITIES)
                self.assertTrue(ENTITIES[name])
                self.assertNotRegex(ENTITIES[name], r"[\u3400-\u9fff]")
        for item in ENTITY_SEO_META:
            if re.search(r"[\u3400-\u9fff]", item["name"]):
                self.assertEqual(ENTITIES[item["name"]], item["en"])

    def test_custom_feeds_keep_english_names_or_show_only_the_host(self):
        url = "https://www.example.org:8080/posts/?ref=news"
        self.assertEqual(english_source("Other News", url), "Other News")
        self.assertEqual(english_source("其他报社", url), "example.org")
        self.assertEqual(english_source("", "https://news.example.org/"), "news.example.org")
        self.assertEqual(english_source("媒体", "https://例子.example/"), "xn--fsqu00a.example")
        self.assertEqual(english_source("媒体", "https://[bad"), "Original source")
        self.assertEqual(english_source("媒体"), "Original source")


if __name__ == "__main__":
    unittest.main()
