"""Offline contracts for permanent event links and multilingual press reviews."""

import json
import re
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urljoin

from brief_runner.brief_events import write_event_pages
from brief_runner.site_config import inject_page_services


BASE = "https://example.test/news/app/"
DAY = "2026-12-15"


def sample(key="ev_a"):
    return {
        "id": key, "source": "Wire", "title": "New map released", "title_zh": "新版地图发布",
        "url": "https://wire.test/post?ref=1&s=2", "published_ts": 1797320100,
        "impact_zh": "新地图可离线使用", "impact_en": "Available offline",
        "angles_zh": "一篇谈发布，另一篇谈路线。", "angles_en": "Release and routing coverage.",
        "others": [{"source": "路网", "source_en": "Route News", "url": "https://route.test/one",
                    "title": "新增线路图", "title_en": "More routes", "published_ts": 1797310000}],
    }


class EventPageTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def build(self, *events, day=DAY):
        return write_event_pages(self.root, {"date": day, "events": list(events)}, BASE)

    def page(self, path):
        return (self.root / path / "index.html").read_text(encoding="utf-8")

    def test_story_is_static_and_shareable_in_both_languages(self):
        event = sample()
        paths = self.build(event)
        zh_path, en_path = event["event_path"], event["event_path_en"]
        self.assertEqual(zh_path, f"stories/{DAY}/ev_a/")
        self.assertEqual(en_path, "en/" + zh_path)
        self.assertCountEqual(paths, ["stories/", "en/stories/", zh_path, en_path])
        inject_page_services(self.root, {"PULSE_URL": "https://stats.test/pulse"})
        zh, en = self.page(zh_path), self.page(en_path)
        self.assertIn("新地图可离线使用", zh)
        self.assertIn("新增线路图", zh)
        self.assertIn("不代表独立核实", zh)
        self.assertNotIn("New map released", zh)
        self.assertIn("New map released", en)
        self.assertIn("Release and routing coverage.", en)
        self.assertNotIn("新增线路图", en)
        self.assertIn("Route News", en)
        for path, page in [(zh_path, zh), (en_path, en)]:
            self.assertIn(f'<link rel="canonical" href="{BASE + path}">', page)
            self.assertIn(f'hreflang="en" href="{BASE + en_path}"', page)
            self.assertIn(f'hreflang="zh-CN" href="{BASE + zh_path}"', page)
            self.assertIn('href="https://wire.test/post?ref=1&amp;s=2"', page)
            self.assertIn('href="https://route.test/one"', page)
            self.assertIn("story_share", page)
            self.assertIn('data-github-target="github_story"', page)
            self.assertIn("cat=following", page)
            self.assertIn("#subCard", page)
            self.assertIn('../' * path.count("/") + 'pulse.js', page)
            ld = json.loads(re.search(r'application/ld\+json">(.*?)</script>', page).group(1))
            self.assertEqual(ld["url"], BASE + path)
            self.assertEqual(ld["image"], BASE + zh_path + "card.png")
            self.assertEqual(len(ld["citation"]), 2)
            for href in re.findall(r'<a href="([^"]+)"', page):
                if not href.startswith("https:"):
                    self.assertTrue(urljoin(BASE + path, href).startswith(BASE))
            timeline = page.split('id="timeline"')[1]
            self.assertLess(timeline.index("route.test"), timeline.index("wire.test"))
        self.assertTrue((self.root / zh_path / "card.png").read_bytes().startswith(b"\x89PNG\r\n\x1a\n"))
        self.assertIn("./" + DAY + "/ev_a/", self.page("stories/"))
        self.assertIn("./" + DAY + "/ev_a/", self.page("en/stories/"))

    def test_only_five_prioritizing_cross_language_coverage(self):
        events = [sample(str(n)) for n in range(7)]
        for event in events:
            event["url"] += "&id=" + event["id"]
        for event in events[:-1]:
            event["others"][0].update(title="New version", title_zh="推出新版本")
        paths = self.build(*events)
        self.assertEqual(len(paths), 12)
        self.assertEqual([e["id"] for e in events if "event_path" in e], ["0", "1", "2", "3", "6"])
        self.assertEqual(self.build(*events), paths)

    def test_distinct_articles_and_usable_links_are_required(self):
        for fields in ({"url": "javascript:alert(1)"}, {"url": "https://wire.test/post?ref=1&s=2#alt"},
                       {"source": "Wire"}, {"url": "https://p@wire.test/"}, {"url": "//wire.test/post"},
                       {"url": "https://wire.test/\"onclick=\"alert(1)"}):
            with self.subTest(fields=fields):
                event = sample()
                event["others"][0].update(fields)
                self.assertCountEqual(self.build(event), ["en/stories/", "stories/"])
                self.assertNotIn("event_path", event)

    def test_daily_limit_keeps_old_links_and_resets_next_day(self):
        events = [sample(str(n)) for n in range(11)]
        for event in events:
            event["url"] += "&id=" + event["id"]
        self.build(*events[:5])
        self.build(*events[5:10])
        events[0]["impact_en"] = "New details"
        paths = self.build(events[10], events[0])
        self.assertEqual(len(paths), 22)
        self.assertNotIn("event_path", events[10])
        self.assertIn("New details", self.page(events[0]["event_path_en"]))
        self.assertEqual(len(list(self.root.rglob("card.png"))), 10)
        self.assertEqual(len(self.build(events[10], day="2026-12-16")), 24)
        self.assertIn("event_path", events[10])

    def test_malformed_id_html_and_missing_translations(self):
        event = sample("../../escaped")
        event.update(title="Headline </script><script>alert(1)</script>", title_zh="", impact_en="未翻译")
        event["others"][0].pop("title_en")
        self.build(event)
        self.assertRegex(event["event_path"], r"^stories/2026-12-15/story-[a-z0-9]+/$")
        self.assertIn("新增线路图", self.page(event["event_path"]))
        en = self.page(event["event_path_en"])
        self.assertNotIn("新增线路图", en)
        self.assertNotIn("未翻译", en)
        self.assertNotIn("<script>alert", en)
        self.assertIn("&lt;/script&gt;", en)
        self.assertNotIn("workers.dev", en)
        self.assertIn('href="https://route.test/one"', en)

    def test_new_lead_preserves_url_with_two_shared_articles(self):
        first = sample("original")
        self.build(first)
        newer = sample("new-lead")
        newer["others"].append({"source": "Gazette", "title": "A wider network",
                                "url": "https://gazette.test/map"})
        self.build(newer)
        self.assertEqual(first["event_path"], newer["event_path"])
        self.assertIn("3 sources", self.page(first["event_path_en"]))
        self.assertIn("Gazette", self.page(first["event_path_en"]))
        self.build(newer, day="2026-12-16")
        self.assertNotEqual(first["event_path"], newer["event_path"])

    def test_prior_links_survive_edition_and_rank_changes(self):
        first = sample("original")
        self.build(first)
        saved_path = first["event_path"]
        saved_page = self.page(saved_path)
        different = sample("newer")
        different["url"] = "https://wire.test/unrelated"
        self.build(different)
        self.assertNotEqual(saved_path, different["event_path"])
        next_day = self.build(sample("next"), day="2026-12-16")
        self.assertIn(saved_path, next_day)
        self.assertIn("en/" + saved_path, next_day)
        self.assertIn("/original/", self.page("stories/"))
        self.assertEqual(saved_page, self.page(saved_path))
        self.assertIn(saved_path, self.build(day="2026-12-17"))
