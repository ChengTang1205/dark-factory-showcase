"""Publications, direct quotes and archive corrections should not drift between builds."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import xml.etree.ElementTree as ET

from brief_runner import brief_events as pages
from brief_runner.english_edition import _translate_cached
from brief_runner.translation_guard import facts_preserved, guard_report


def budget():
    return {
        "id": "budget", "title": "法国议会通过2027年国家预算案，未纳入三项加密税收措施",
        "title_en": "French Parliament passes 2027 budget without three crypto measures",
        "snippet": "据Cointelegraph报道，法国议会通过预算。",
        "source": "PANews 中文", "url": "https://news.test/zh", "lang": "zh",
        "angles_zh": "错误的媒体归因", "angles_en": "Stale attribution",
        "others": [{
            "title": "French Parliament passes 2027 budget without stablecoin swap tax",
            "title_zh": "法国议会通过2027年预算案，未纳入稳定币兑换税",
            "source": "Cointelegraph", "lang": "en", "url": "https://coin.test/story",
        }],
    }


class ComparisonEvidence(unittest.TestCase):
    def test_rebuild_after_source_rotation_with_unchanged_count(self):
        event = budget()
        payload = {"events": [event]}
        pages.prepare_comparisons(payload)
        zh, en = event["comparison_zh"], event["comparison_en"]
        self.assertTrue(zh["bilingual"] and en["bilingual"])
        self.assertIn("2027", zh["common"])
        self.assertIn("2027", en["common"])
        self.assertEqual(zh["reports"][0]["cites"], "Cointelegraph")
        self.assertEqual(en["reports"][1]["cites"], "Cointelegraph")
        self.assertTrue(en["reports"][1]["translated"])
        self.assertFalse(en["reports"][0]["translated"])
        self.assertEqual(en["reports"][0]["detail"], "stablecoin")
        self.assertEqual(zh["reports"][1]["detail"], "稳定币")
        self.assertNotIn("错误的媒体归因", event["angles_zh"])
        self.assertNotIn("Stale attribution", event["angles_en"])
        event["others"][0].update(title="French Parliament passes 2028 budget",
                                  source="New Wire", url="https://other.test/latest")
        pages.prepare_comparisons(payload)
        self.assertNotIn("2027", event["comparison_en"]["common"])
        self.assertEqual(event["comparison_en"]["reports"][0]["source"], "New Wire")
        self.assertNotIn("Cointelegraph", event["angles_en"])
        self.assertNotIn("coin.test", json.dumps(event["comparison_en"]))
        event["others"].clear()
        pages.prepare_comparisons(payload)
        self.assertNotIn("comparison_zh", event)
        self.assertNotIn("angles_en", event)

    def test_common_figures_require_same_currency_and_unit(self):
        reports = [{"title": "英伟达营收达1.5亿美元，增长12%"},
                   {"title": "NVIDIA revenue reaches $150 million, up 12%"}]
        self.assertIn("USD 150,000,000", pages._common(reports, True))
        self.assertIn("12%", pages._common(reports, False))
        reports[1]["title"] = "NVIDIA revenue HK$150 million, margin rises 12 percentage points"
        self.assertNotIn("USD", pages._common(reports, True))
        self.assertNotIn("12%", pages._common(reports, False))

    def test_citations_are_explicit_in_originals(self):
        article = budget()
        for text, expected in [
            ("Cointelegraph、Reuters 等媒体", ""),
            ("并非据路透社报道", ""),
            ("据《路透社》报道，", "Reuters"),
            ("According to Bloomberg, France…", "Bloomberg"),
            ("According to PANews, France…", ""),
            ("据未知媒体报道", ""),
        ]:
            article.update(snippet=text, snippet_en="According to Reuters, …")
            self.assertEqual(pages._upstream(article, True), expected)

    def test_single_publisher_cannot_be_a_comparison(self):
        event = budget()
        event["source"] = "CNBC Markets"
        event["others"][0]["source"] = "CNBC Tech"
        pages.prepare_comparisons({"events": [event]})
        self.assertNotIn("comparison_en", event)
        self.assertNotIn("angles_zh", event)

    def test_story_cards_agree_with_links_and_citations(self):
        event = budget()
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            pages.write_event_pages(root, {"date": "2026-12-20", "events": [event]}, "https://example.test")
            for locale, expected in [("", "PANews 中文 引用 Cointelegraph"), ("en", "PANews cites Cointelegraph")]:
                page = (root / locale / event["event_path"] / "index.html").read_text()
                self.assertIn(expected, page)
                self.assertNotIn("Stale attribution", page)
                self.assertIn(event["others"][0]["url"], page)
                self.assertIn(event["url"], page)

    def test_reject_generated_or_cached_corruption(self):
        native = {"lang": "zh", "title": "Bitcoin 价格", "title_zh": "旧译"}
        guard_report(native)
        self.assertEqual(native["title_zh"], "")  # Stable Markdown field for native leads.
        for src, wrong in [
            ("日本利率创 31 年新高", "The O-I-I-I-I-I-I-I-I-I-I-I... Japan's interest rate is high at 31."),
            ("比特币内核开发者", "Bitcoin nuclear developers"),
            ("季报第三季度", "Quarterly results for Q4"),
            ("More companies", "公司公司公司公司公司公司"),
        ]:
            self.assertFalse(facts_preserved(src, wrong))
        self.assertTrue(facts_preserved("公司第三季度", "Company Q3 results"))
        event = {"title": "比特币内核开发者公布更新", "title_en": "Bitcoin nuclear developers",
                 "snippet": "发布最新消息", "snippet_en": "The O-I-I-I-I-I-I-I-I"}
        guard_report(event)
        self.assertNotIn("title_en", event)
        self.assertNotIn("snippet_en", event)
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "cached.json"
            text = "比特币内核开发者"
            _translate_cached([text], path, lambda batch: ["Bitcoin Core developers"])
            path.write_text(path.read_text().replace("Bitcoin Core", "Bitcoin nuclear"))
            self.assertEqual(_translate_cached([text], path, lambda batch: ["I-I-I-I-I-I"]), ({}, 0))

    def test_archive_metadata_and_visible_headline_corrected_together(self):
        day = "2026-12-21"
        old, corrected = next(iter(pages.EDITION_ERRATA[day].items()))
        text = json.dumps({"headline": old}) + "<h1>" + pages.esc(old) + "</h1>"
        repaired = pages.correct_edition_html(text, day)
        self.assertEqual(repaired.count(corrected), 2)
        self.assertNotIn("Touhou Mystia", repaired)

    def test_reviewed_corrections_preserve_links_and_daily_guid(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            day = "2026-12-20"
            old = next(iter(pages.EDITION_ERRATA[day]))
            event = budget()
            event.update(id="ev_art_6ed9efef6aa7", title="比特币内核开发者发文回应争议：后量子升级目标并非淘汰secp256k1，而是提供迁移选项",
                         title_en=old)
            event["others"][0].update(title="Bitcoin Core upgrade", title_zh="比特币内核升级")
            pages.write_event_pages(root, {"date": day, "events": [event]}, "https://example.test")
            approved = event["title_en"]
            self.assertIn("Bitcoin Core developers", approved)
            file = root / event["event_path_en"] / "index.html"
            original = file.read_text().replace(approved, old).replace(
                "</h1>", "</h1><p><strong>Different angles</strong>Wrong attribution</p>")
            file.write_text(original)
            manifest = root / pages.STORY_INDEX
            manifest.write_text(manifest.read_text().replace(approved, old))
            feed = root / "en/stories/daily.xml"
            guid = ET.parse(feed).findtext("channel/item/guid")
            for _ in range(2):
                pages.write_event_pages(root, {"date": "2026-12-21", "events": []}, "https://example.test")
                self.assertEqual(file.read_text().count("data-archive-note"), 1)
                self.assertNotIn("Wrong attribution", file.read_text())
                self.assertNotIn("nuclear", file.read_text())
                self.assertIn(approved, feed.read_text())
                self.assertIn(event["url"], feed.read_text())
                self.assertEqual(guid, ET.parse(feed).findtext("channel/item/guid"))
