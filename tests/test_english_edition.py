import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from brief_runner.english_edition import (
    _prepare, add_english_edition, install_model,
)


class EnglishEditionTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.chinese = dict(id="test", title="苹果发布新款 Apple Pencil 和 iPad",
                            snippet="两款产品", lang="zh", source="IT之家",
                            url="https://example.test/zh", others=[])
        self.native = dict(title="Apple launches new iPad and Apple Pencil",
                           source="MacRumors", url="https://example.test/en",
                           snippet="The new lineup", lang="en")

    def test_original_reporting_and_chinese_attribution_stay_together(self):
        self.chinese["others"] = [self.native]
        data = {"events": [self.chinese]}
        stats = add_english_edition(data, self.root, lambda texts: ["Translated"] * len(texts))
        story = data["events"][0]
        self.assertEqual(stats["english_reports"], 1)
        self.assertEqual(story["preferred_en"]["url"], self.native["url"])
        self.assertEqual(story["preferred_en"]["snippet"], self.native["snippet"])
        self.assertEqual(story["preferred_en"]["source"], "MacRumors")
        self.assertEqual(story["title_en"], "Translated")
        self.assertEqual(story["source_en"], "IT Home")
        self.assertEqual(story["url"], "https://example.test/zh")
        self.assertEqual(story["title"], "苹果发布新款 Apple Pencil 和 iPad")
        self.assertEqual(story["id"], "test")

    def test_weak_match_cannot_replace_chinese_story_and_cache_survives(self):
        self.chinese["title"] = "快手 Vision 设计 Agent 的多智能体实践"
        self.chinese["others"] = [dict(title="Agent development tools", url="https://example.test/agent")]
        self.chinese["impact_zh"] = "两款产品"
        data = {"events": [self.chinese, self.native]}
        def translate(texts):
            self.assertEqual(texts, [self.chinese["title"], "两款产品"])
            return ["Kuaishou Vision design agents", "Two products"]
        stats = add_english_edition(data, self.root, translate)
        self.assertEqual(stats["missing_headlines"], 0)
        self.assertEqual(stats["english_reports"], 0)
        self.assertEqual(self.chinese["impact_en"], "Two products")
        self.assertEqual(self.chinese["snippet_en"], "Two products")
        self.assertNotIn("preferred_en", self.chinese)
        self.assertNotIn("title_en", self.native)
        self.chinese.pop("title_en")
        stats = add_english_edition(data, self.root, None)
        self.assertEqual(stats["cache_hits"], 2)
        self.assertEqual(self.chinese["title_en"], "Kuaishou Vision design agents")

    def test_incomplete_output_and_missing_model_do_not_leak_chinese(self):
        data = {"events": [self.chinese, self.native]}
        stats = add_english_edition(data, self.root, lambda texts: ["中文 mixed", "OK"])
        self.assertEqual(stats["missing_headlines"], 1)
        self.assertNotIn("title_en", self.chinese)
        def unavailable(texts):
            raise ImportError("translator not installed")
        stats = add_english_edition(data, self.root, unavailable)
        self.assertEqual(stats["cache_hits"], 1)
        self.assertEqual(len(data["events"]), 2)

    def test_token_counts_and_share_counts_preserve_scale(self):
        self.assertIn("1,159,000", _prepare("半个月转入115.9万枚SOL"))
        self.assertIn("250,000,000", _prepare("增发2.5亿股"))
        self.assertIn("20,000,000,000,000", _prepare("20万亿枚"))
        self.assertEqual(_prepare("12.5%"), "12.5%")

    def test_robotics_is_a_business_pivot_not_a_person_changing_form(self):
        prepared = _prepare("贾跃亭放弃造车、转战机器人！法拉第未来宣布调整")
        self.assertIn("Jia Yueting", prepared)
        self.assertIn("Faraday Future", prepared)
        self.assertIn("将业务重心转向机器人行业", prepared)
        self.assertEqual(_prepare("如何转型机器人公司"), "如何转型机器人公司")
        article = {"title": "贾跃亭放弃造车、转战机器人！法拉第未来宣布业务大转向，12年已烧掉40亿美元"}
        add_english_edition({"events": [article]}, self.root, lambda texts: [])
        self.assertIn("from cars to robotics", article["title_en"])

    def test_model_archive_integrity_checked_before_install(self):
        bad = self.root / "download"
        bad.write_bytes(b"not a translation model")
        with self.assertRaises(ValueError):
            install_model(bad, self.root / "model")
        self.assertFalse((self.root / "model").exists())
