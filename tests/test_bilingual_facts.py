"""Regression checks for December's published bilingual comparisons."""
import json
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from brief_runner import english_edition as en
from brief_runner.brief_events import STORY_INDEX, read_story_index, write_event_pages
from brief_runner.translation_guard import facts_preserved, guard_report

TIKTOK = "TikTok被欧盟罚款137亿元，回应将上诉"
BAD = "TikTok was fined $13.7 billion by the European Union in response to an appeal."
CLAUDE = "Anthropic 推“Claude Conjectures”：公开数百个 AI 生物学猜想，启动最高 1 亿美元补助实验室验证！"
BAD_CLAUDE = ('Anthropic pushes "Claude Projects": Opens hundreds of AI bioconceptions '
              'and activates up to $100 subsidized lab validation!')


class FactChecks(unittest.TestCase):
    def test_preserve_valid_units_and_variants(self):
        for left, right in [
            ("Stocks Gain To Close out the Week", "美股收高为本周行情收官，美光科技下跌但消费者信心改善"),
            ("上涨137亿元", "Up 13.7 billion yuan"),
            ("營收增長 25 億港元", "Sales rise HK$2.5 billion"),
            ("1.9 billion euros", "19亿欧元"),
            ("1 万亿美元", "US$1 trillion"),
            ("$23 Million in BTC", "2300万美元BTC"),
            ("2.5 million dollars", "250万美元"),
            ("利润增长12.5％", "Profit grew 12.50 per cent"),
            ("增长 5 个百分点", "Up 5 percentage points"),
            ("47,500至48,000美元", "$47,500 to $48,000"),
            ("Gemini 和 Gemma 都有升级", "Gemma and Gemini both updated"),
            ("股价下跌，赔偿最高 1 亿美元", "Shares drop, compensation up to $100 million"),
            ("台股涨50点", "Taiwan stocks rose 50 points"),
            ("Revenue rose 10%, profit fell 2%", "利润下跌2%，营收增长10%"),
        ]:
            with self.subTest(left=left):
                self.assertTrue(facts_preserved(left, right))
                self.assertTrue(facts_preserved(right, left))

    def test_conflicting_currency_scale_percentage_direction_and_name(self):
        for left, right in [
            (TIKTOK, BAD), ("1 亿美元", "$100"), ("137亿元", "$13.7 billion"),
            ("1亿港元", "$100 million"), ("100万欧元", "€1 billion"),
            ("同比增长50%", "up 5 percent"), ("毛利率提高2个百分点", "Margin rises 2%"),
            ("营收同比增长12%", "Revenue fell 12%"),
            ("Shares fell", "股价上涨"),
            ("Profit +2%", "利润 -2%"),
            ("Google 推出 Gemini", "Google launches Gemma"),
            ("Shares drop 3.1%", "股价上涨3.1%"),
            ("Claude Conjectures 推出", "Claude Projects is now available"),
            ("公司表示将上诉", "The company has appealed"),
        ]:
            with self.subTest(left=left):
                self.assertFalse(facts_preserved(left, right))
        report = {"title": "Earnings fell 12%", "title_zh": "利润增长12%"}
        guard_report(report)
        self.assertEqual("", report["title_zh"])

    def test_known_corrections_preserve_attribution_and_updated_numbers(self):
        for title, phrase in [
            (TIKTOK, "will appeal"), ("TikTok 被歐盟罰款 137 億元，回應將上訴！", "13.7 billion yuan"),
            (CLAUDE, "up to $100 million"),
            ("Anthropic推出“Claude Conjectures”：公开数百个AI生物学猜想，设1亿美元巨资邀实验室验证", "$100 million"),
        ]:
            report = {"title": title, "source": "Source", "title_en": "stale title"}
            guard_report(report)
            self.assertIn(phrase, report["title_en"])
            self.assertEqual(report["title"], title)
            self.assertEqual(report["source"], "Source")
        updated = {"title": TIKTOK.replace("137", "138"), "title_en": BAD}
        guard_report(updated)
        self.assertNotIn("title_en", updated)

    def test_local_and_gemini_cache_are_revalidated_before_use(self):
        source = "投资1亿美元"
        good = "Investing $100 million"
        with TemporaryDirectory() as folder:
            cache = Path(folder) / "translations.json"
            for llm in (False, True):
                def run(answer):
                    if llm:
                        with patch.object(en, "_translate_gemini_batch_zh_en", return_value={"0": answer}):
                            return en._translate_cached_gemini([source], cache, "test", "test", "test")
                    return en._translate_cached([source], cache, lambda texts: [answer])
                self.assertEqual(run(good), ({source: good}, 0))
                cache.write_text(cache.read_text().replace(good, "$100"))
                self.assertEqual(run("$100"), ({}, 0))
                self.assertEqual(run(good), ({source: good}, 0))
                self.assertEqual(run("$100"), ({source: good}, 1))

    def test_unsafe_translation_keeps_original_link_in_english_edition(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            event = {"title": "EU fines TikTok", "title_zh": "欧盟处罚 TikTok", "source": "B",
                     "id": "evt", "url": "https://b.test/2", "others": [
                         {"title": "TikTok被罚138亿元", "title_en": BAD,
                          "source": "A", "url": "https://a.test/1"}]}
            write_event_pages(root, {"date": "2026-12-20", "events": [event]}, "https://example.test")
            story = (root / "en" / event["event_path"] / "index.html").read_text()
            feed = ET.parse(root / "en/stories/daily.xml").findtext("channel/item/description")
            for text in (story, feed):
                self.assertIn("https://a.test/1", text)
                self.assertNotIn(BAD, text)
                self.assertNotIn("被罚", text)
            self.assertIn("Read the original in Chinese", feed)

    def test_archive_repair_and_feedback_preserve_originals_links_and_guid(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            base = "https://example.test/reader"
            article = {"title": TIKTOK, "title_en": BAD, "source": "A", "url": "https://a.test/1"}
            event = {"title": "EU fines TikTok", "title_zh": "欧盟处罚 TikTok", "source": "B",
                     "id": "evt", "url": "https://b.test/2", "others": [article]}
            write_event_pages(root, {"date": "2026-12-18", "events": [event]}, base)
            path = event["event_path"]
            en_file = root / "en" / path / "index.html"
            feed = root / "en/stories/daily.xml"
            guid = ET.parse(feed).findtext("channel/item/guid")
            manifest = root / STORY_INDEX
            approved = article["title_en"]
            en_file.write_text(en_file.read_text().replace(approved, BAD))
            manifest.write_text(manifest.read_text().replace(approved, BAD))
            archive = root / "data/archive/2026-12-18.json"
            archive.parent.mkdir(parents=True)
            archive.write_text(json.dumps({"events": [{"title": CLAUDE, "title_en": BAD_CLAUDE}]}))
            for _ in range(2):
                write_event_pages(root, {"date": "2026-12-20", "events": []}, base)
                self.assertIn(approved, en_file.read_text())
                self.assertIn(approved, feed.read_text())
                self.assertNotIn(BAD, feed.read_text())
                self.assertEqual(ET.parse(feed).findtext("channel/item/guid"), guid)
                self.assertEqual(read_story_index(root)[path]["daily"][0]["title"], TIKTOK)
                self.assertIn("up to $100 million", archive.read_text())
                self.assertEqual(en_file.read_text().count("template=dedup.yml"), 1)
                self.assertIn("version=https%3A%2F%2Fexample.test%2Freader%2Fen%2Fstories", en_file.read_text())
                self.assertIn("反馈归组问题", (root / path / "index.html").read_text())
