"""Offline contracts for permanent event links and multilingual press reviews."""

import html
import json
import re
import unittest
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from urllib.parse import parse_qs, urljoin, urlsplit

from brief_runner.brief_events import STORY_INDEX, read_story_index, write_event_pages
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

    def feed(self, prefix=""):
        return ET.parse(self.root / prefix / "stories/daily.xml").find("channel")

    def test_daily_pair_and_feed_are_localized_and_link_to_both_reports(self):
        event = sample()
        self.build(event)
        for prefix, lang, native, translated, hidden in [
            ("", "zh-CN", "新增线路图", "新版地图发布", "New map released"),
            ("en/", "en", "New map released", "More routes", "新增线路图"),
        ]:
            url = BASE + prefix + "stories/"
            listing = self.page(prefix + "stories/")
            feature = listing.split('<section id="daily">')[1].split("</section>")[0]
            story = prefix + event["event_path"]
            self.assertIn(f'href="./{DAY}/ev_a/"', feature)
            self.assertIn('href="./daily.xml"', listing)
            self.assertIn('href="../lab/play/"', listing)
            self.assertIn(hidden, feature.split("<details>")[1])
            for page in (listing, self.page(story)):
                self.assertIn('rel="alternate" type="application/rss+xml"', page)
                self.assertIn(f'href="{url}daily.xml"', page)
            channel = self.feed(prefix)
            self.assertEqual(channel.findtext("language"), lang)
            self.assertEqual(channel.findtext("link"), url)
            self.assertEqual(channel.find("{http://www.w3.org/2005/Atom}link").get("href"), url + "daily.xml")
            item, = channel.findall("item")
            self.assertIn(native, item.findtext("title"))
            self.assertEqual(item.findtext("link"), BASE + story + "?utm_source=daily_comparison_rss")
            self.assertEqual(parsedate_to_datetime(item.findtext("pubDate")).date().isoformat(), DAY)
            for content in (feature.split("<details>")[0], item.findtext("description")):
                self.assertIn(native, content)
                self.assertIn(translated, content)
                self.assertIn("Route News" if prefix else "路网", content)
                self.assertIn("Wire", content)
                self.assertIn('href="https://wire.test/post?ref=1&amp;s=2"', content)
                self.assertIn('href="https://route.test/one"', content)
                self.assertNotIn(hidden, content)

    def test_daily_pair_requires_genuine_originals(self):
        event = sample()
        for changes in ({"title": "More routes", "title_zh": "新增线路图"}, {"lang": "ja"},
                        {"title": "日本の交通管理"}, {"url": "javascript:void(0)"}):
            event["others"] = [{**sample()["others"][0], **changes}]
            self.build(event)
            self.assertNotIn('<section id="daily">', self.page("stories/"))
            self.assertEqual([], self.feed().findall("item"))
        write_event_pages(self.root, {"date": DAY, "events": [sample()],
                                      "feed_status": [{"name": "Wire", "lang": "fr"}]}, BASE)
        self.assertFalse(self.feed("en/").findall("item"))

    def test_daily_pick_survives_rank_changes_and_rotation_without_phantom_links(self):
        first, second = sample("first"), sample("second")
        second["url"] += "&second=1"
        self.build(first, second)
        path = first["event_path"]
        guid = self.feed().findtext("item/guid")
        self.build(second, first)
        first["others"][0].update(title="Only English now")
        self.build(first)
        self.assertIn("新增线路图", self.page(path))
        self.build()
        item, = self.feed().findall("item")
        self.assertEqual(item.findtext("guid"), guid)
        self.assertEqual(item.findtext("link"), BASE + path + "?utm_source=daily_comparison_rss")
        self.build(sample("repeat"), second, day="2026-12-16")
        self.build(day="2026-12-17")
        self.assertNotIn('<section id="daily">', self.page("stories/"))
        latest, old = self.feed().findall("item")
        self.assertEqual(latest.findtext("link"), BASE + second["event_path"] + "?utm_source=daily_comparison_rss")
        self.assertEqual(old.findtext("guid"), guid)
        self.assertNotEqual(latest.findtext("guid"), guid)
        (self.root / path / "card.png").unlink()
        self.build(day="2026-12-17")
        self.assertEqual(len(self.feed().findall("item")), 1)

    def test_daily_rss_does_not_resend_identical_links_on_quiet_days(self):
        self.build(sample())
        old = self.feed().findtext("item/guid")
        same = sample("new-id")
        same["url"] += "#ref"
        self.build(same, day="2026-12-16")
        self.assertEqual([old], [item.findtext("guid") for item in self.feed().findall("item")])
        self.assertNotIn('<section id="daily">', self.page("en/stories/"))
        fresh = sample("new-source")
        fresh["others"][0]["url"] += "/updated"
        self.build(fresh, day="2026-12-16")
        self.assertEqual(2, len(self.feed("en/").findall("item")))

    def test_daily_archive_checks_source_fingerprints_and_rejects_duplicate_dates(self):
        self.build(sample())
        path, = read_story_index(self.root)
        manifest = self.root / STORY_INDEX
        saved = manifest.read_text()
        for bad in ({"url": "https://elsewhere.test/"}, {"url": "javascript:void(0)"}, {"title": "English only"}):
            data = json.loads(saved)
            data[path]["daily"][0].update(bad)
            manifest.write_text(json.dumps(data))
            with self.assertRaisesRegex(ValueError, "daily comparison"):
                read_story_index(self.root)
        data = json.loads(saved)
        data[f"stories/{DAY}/second/"] = data[path]
        manifest.write_text(json.dumps(data))
        with self.assertRaisesRegex(ValueError, "daily comparison"):
            read_story_index(self.root)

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
        self.assertNotIn("Release and routing coverage.", en)
        self.assertNotIn("一篇谈发布，另一篇谈路线。", zh)
        self.assertIn("Available offline", en)
        self.assertIn("More routes", en)
        self.assertEqual(
            [("Wire", "New map released"), ("Route News", "More routes")],
            [(r["source"], r["title"]) for r in event["comparison_en"]["reports"]],
        )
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

    def test_early_edition_reserves_room_and_prioritizes_cross_language_coverage(self):
        events = [sample(str(n)) for n in range(7)]
        for event in events:
            event["url"] += "&id=" + event["id"]
        for event in events[:-1]:
            event["others"][0].update(title="New version", title_zh="推出新版本")
        payload = {"date": DAY, "generated_at": DAY + " 01:00", "events": events}
        paths = write_event_pages(self.root, payload, BASE)
        self.assertEqual(len(paths), 12)
        self.assertEqual([e["id"] for e in events if "event_path" in e], ["0", "1", "2", "3", "6"])
        self.assertEqual(write_event_pages(self.root, payload, BASE), paths)

    def test_new_slots_spread_across_the_day_and_categories(self):
        events = [sample(str(n)) for n in range(12)]
        for event in events:
            event["url"] += "&id=" + event["id"]
            event["category"] = "finance"
        events[-1]["category"] = "ai_tech"
        for stamp, size in [("00:12", 5), ("08:30", 7), ("12:00", 9), ("18:15", 10)]:
            payload = {"date": DAY, "generated_at": DAY + " " + stamp, "events": events}
            write_event_pages(self.root, payload, BASE)
            self.assertEqual(len(read_story_index(self.root)), size)
            self.assertIn("event_path", events[-1])
            self.assertEqual(sum("event_path" in e for e in events), size)
            self.assertEqual(self.feed().findtext("item/link"), BASE + events[0]["event_path"] + "?utm_source=daily_comparison_rss")
        events.reverse()
        events[0]["impact_en"] = "Last evening update"
        self.build(*events)
        self.assertIn("Last evening update", self.page(events[0]["event_path_en"]))

    def test_follow_uses_rotated_id_and_local_rss_uses_actual_subpath(self):
        self.build(sample("old"))
        new = sample("new")
        self.build(new)
        for prefix, lang in [("", "zh"), ("en/", "en")]:
            story = prefix + new["event_path"]
            page = self.page(story)
            href = html.unescape(re.search(r'id="followStory" href="([^"]+)"', page)[1])
            url = urlsplit(urljoin(BASE + story, href))
            self.assertEqual(url.path, urlsplit(BASE).path)
            self.assertEqual(parse_qs(url.query), dict(event=["new"], story=["old"], edition=[DAY],
                                                       lang=[lang], follow=["1"]))
            self.assertIn("story_follow_entry", page)
            for content in (page, self.page(prefix + "stories/")):
                self.assertEqual(content.count('id="copyDailyRss"'), 1)
                self.assertIn(f'data-url="{BASE}{prefix}stories/daily.xml"', content)
                self.assertIn('role="status"', content)
                self.assertIn("daily_rss_copy", content)
        bad = sample("../bad")
        self.build(bad, day="2026-12-16")
        self.assertNotIn('id="followStory"', self.page(bad["event_path"]))

    def test_preview_distinguishes_original_headline_figures(self):
        event = sample()
        event.update(title="NVIDIA revenue rises 12%", title_zh="英伟达营收增长 12%")
        event["others"][0].update(title="英伟达营收增长 12%，利润率增加 3 个百分点",
                                  title_en="NVIDIA revenue up 12%, margin up 3 percentage points")
        self.build(event)
        for en, value in [(False, "3 个百分点"), (True, "3 percentage points")]:
            view = event["comparison_en" if en else "comparison_zh"]
            self.assertIn("12%", view["common"])
            self.assertEqual(view["reports"][int(en)]["detail"], value)
            page = self.page(event["event_path_en" if en else "event_path"])
            desc = re.search(r'property="og:description" content="([^"]+)"', page)[1]
            self.assertIn(value, desc)
            self.assertIn(f'name="twitter:description" content="{desc}"', page)

    def test_first_screen_uses_originals_and_escapes_the_source(self):
        event = sample()
        event.update(title="First country to charge Alpha over chips",
                     title_zh="首个起诉 Alpha 的国家", source="Wire & <Co>")
        event["others"][0].update(title="涉及转运芯片，Alpha 遭起诉",
                                   title_en="Alpha charged over chips", source="甲报")
        self.build(event)
        for en, terms in [(False, ("芯片转运", "起诉先后")),
                          (True, ("chip transshipment", "who brought charges first"))]:
            prefix = "en/" if en else ""
            for path in (event["event_path"], "stories/"):
                page = self.page(prefix + path)
                self.assertEqual(page.count("data-headline-contrast"), 1)
                lead = page.split("data-headline-contrast>")[1].split("</div>")[0]
                for term in terms:
                    self.assertIn(term, lead)
                self.assertNotIn("<Co>", lead)
                self.assertIn(event["others"][0]["url"], page)
        event.update(title="New map released", title_zh="首个起诉 Alpha 的国家")
        event["others"][0].update(title="地图上线")
        self.build(event)
        self.assertFalse(event["comparison_zh"]["contrast"])
        self.assertNotIn("data-headline-contrast", self.page(event["event_path"]))

    def test_old_conflicting_dates_are_flagged_once_and_links_survive(self):
        event = sample()
        event.update(title="FictionalCo delivers 200 Q9 units on December 7",
                     title_zh="示例公司 12 月 7 日交付 200 台 Q9")
        event["others"][0].update(title="FictionalCo delivers 200 Q9 units on December 28",
                                   title_zh="示例公司 12 月 28 日交付 200 台 Q9")
        with patch("brief_runner.brief_events.action_conflict", return_value=False):
            self.build(event)
        for _ in range(2):
            self.build(day="2026-12-16")
        for path, phrase in ((event["event_path"], "请对照原文核实"),
                             (event["event_path_en"], "Check the original reports")):
            page = self.page(path)
            self.assertEqual(page.count("data-archive-note"), 1)
            self.assertIn(phrase, page)
            self.assertNotIn("同一事件，不同报道", page)
            self.assertIn(html.escape(event["url"]), page)
            self.assertIn(event["others"][0]["url"], page)

    def test_archived_daily_pair_uses_verified_original_headlines_once(self):
        event = sample()
        event.update(title="Alpha revenue rises 5%", title_zh="Alpha 营收增长 5%")
        event["others"][0].update(title="Alpha 营收全年增长 12%", title_en="Alpha revenue up 12%")
        with patch("brief_runner.brief_events._contrast_note", return_value=""):
            self.build(event)
        for _ in range(2):
            self.build(day="2026-12-16")
        for key in ("event_path", "event_path_en"):
            page = self.page(event[key])
            self.assertEqual(page.count("data-headline-contrast"), 1)
            note = page.split("data-headline-contrast>")[1].split("</div>")[0]
            self.assertIn("5%", note)
            self.assertIn("12%", note)

    def test_archived_actions_require_matching_originals_and_survive_rebuilds(self):
        event = sample("old")
        self.build(event)
        archive = self.root / "data/archive" / (DAY + ".json")
        archive.parent.mkdir(parents=True)
        file = self.root / event["event_path"] / "index.html"
        original = file.read_text()
        # Simulate a pre-feature story. Keep its editorial text and source links.
        old = re.sub(r'<a id="followStory".*?</a>', "", original)
        file.write_text(old)
        wrong = dict(event, id="unrelated", url="https://other.test/story")
        archive.write_text(json.dumps({"date": DAY, "events": [wrong]}))
        self.build(day="2026-12-17")
        self.assertNotIn('id="followStory"', file.read_text())
        archive.write_text(json.dumps({"date": DAY, "events": [dict(event, id="rotated")]}))
        for _ in range(2):
            self.build(day="2026-12-17")
            self.assertEqual(file.read_text(), original.replace("?event=old", "?event=rotated"))

    def test_story_saves_inline_and_lab_receives_only_two_public_originals(self):
        from urllib.parse import unquote
        event = sample()
        event["title"] = 'New "map" released & updated'
        self.build(event)
        for prefix in ("", "en/"):
            path = prefix + event["event_path"]
            page = self.page(path)
            self.assertEqual(page.count("<script data-story-follow>"), 1)
            self.assertEqual(page.count("data-next-reading"), 1)
            self.assertIn('story_save_failed', page)
            link = re.search(r'href="([^"]+#pair=[^"]+)"', page)[1]
            url = urlsplit(urljoin(BASE + path, link))
            self.assertEqual(url.path, "/news/app/" + prefix + "lab/play/")
            self.assertEqual(url.query, "mode=own")
            self.assertCountEqual(json.loads(unquote(url.fragment[5:])), [event["title"], "新增线路图"])
        self.build(day="2026-12-16")
        self.assertEqual(self.page(path).count("<script data-story-follow>"), 1)
        self.assertEqual(self.page(path).count("data-next-reading"), 1)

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
        # A pre-feature archive may already have all ten slots filled.
        legacy = read_story_index(self.root)
        legacy[events[0]["event_path"]].pop("daily")
        (self.root / STORY_INDEX).write_text(json.dumps(legacy))
        events[0]["impact_en"] = "New details"
        paths = self.build(events[10], events[0])
        self.assertEqual(len(paths), 22)
        self.assertNotIn("event_path", events[10])
        self.assertEqual(self.feed().findtext("item/link"), BASE + events[0]["event_path"] + "?utm_source=daily_comparison_rss")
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
        self.assertIn("Read the original in Chinese", self.page("en/stories/"))
        self.assertIn("阅读英文原文", self.page("stories/"))
        description = self.feed("en/").findtext("item/description")
        self.assertIn("&lt;/script&gt;", description)
        self.assertNotIn("<script>", description)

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
