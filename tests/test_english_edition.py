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

    def test_fresh_and_cached_editorials_share_english_channel_translations(self):
        translated = {"全球焦点": "Global highlights", "今日导读": "Daily briefing",
                      "财报周": "Earnings week", "芯片新闻": "Chip news"}
        for source in ("deepseek", "deepseek-cached", "gemini", "gemini-cached"):
            with self.subTest(source=source):
                digest = {"source": source, "headline": "全球焦点", "summary": "今日导读",
                          "channels": {"finance": "财报周", "ai_tech": "芯片新闻", "sports": ""}}
                stats = add_english_edition({"daily_digest": digest}, self.root,
                                            lambda texts: [translated[text] for text in texts])
                self.assertEqual(digest["headline_en"], "Global highlights")
                self.assertEqual(digest["summary_en"], "Daily briefing")
                self.assertEqual(digest["channels_en"], {"finance": "Earnings week", "ai_tech": "Chip news"})
                self.assertEqual(digest["channels"]["finance"], "财报周")
                self.assertEqual(stats["cache_hits"], 0 if source == "deepseek" else 4)

    def test_rule_digest_is_not_translated_and_failed_channels_are_omitted(self):
        digest = {"source": "rule-fallback", "headline": "每日聚焦", "summary": "今日摘要",
                  "channels": {"world": "国际新闻", "science": "Science round-up"}}
        stats = add_english_edition({"daily_digest": digest}, self.root,
                                    lambda texts: ["Unexpected translation"] * len(texts))
        self.assertEqual(stats["translated_fields"], 0)
        self.assertNotIn("channels_en", digest)
        self.assertNotIn("summary_en", digest)
        self.assertNotIn("headline_en", digest)
        digest["source"] = "deepseek-cached"
        add_english_edition({"daily_digest": digest}, self.root,
                            lambda texts: ["Daily focus", "Summary", "未完成 translation"])
        self.assertEqual(digest["channels_en"], {"science": "Science round-up"})
        self.assertEqual(digest["summary_en"], "Summary")

    def test_token_counts_and_share_counts_preserve_scale(self):
        self.assertIn("1,159,000", _prepare("半个月转入115.9万枚SOL"))
        self.assertIn("250,000,000", _prepare("增发2.5亿股"))
        self.assertIn("20,000,000,000,000", _prepare("20万亿枚"))
        self.assertEqual(_prepare("12.5%"), "12.5%")

    def test_currency_scales_and_finance_terms_are_preserved(self):
        self.assertIn("$232 billion", _prepare("全球AI芯片抵押融资达2320亿美元"))
        self.assertIn("$680 million", _prepare("新一轮融资6.8亿美元"))
        self.assertIn("$1.5 trillion", _prepare("市值突破1.5万亿美元"))
        self.assertIn("HK$2.5 billion", _prepare("回购25亿港元"))
        prepared_call = _prepare("甲骨文电话会：提前交付超级数据中心")
        self.assertIn("Oracle", prepared_call)
        self.assertIn("earnings call", prepared_call)
        prepared_agent = _prepare("豆包手机官宣下线智能体服务")
        self.assertIn("Doubao phone", prepared_agent)
        self.assertIn("AI agent", prepared_agent)
        self.assertIn("NVIDIA", _prepare("传辉达对中销售策略急转弯，出货喊卡"))

    def test_gemini_editorial_zh_en_translates_digest_and_falls_back_for_tail(self):
        from unittest.mock import patch
        import os
        from brief_runner import english_edition as ee

        data = {
            "daily_digest": {
                "source": "gemini",
                "headline": "AI系统级代操作爆发与巨头基建博弈",
                "summary": "全球科技与资本市场深度联动。",
                "channels": {"finance": "甲骨文澄清基建资金落实。"},
            },
            "events": [
                {"id": "1", "title": "传辉达对中销售策略急转弯", "lang": "zh", "source": "FT中文网热门深度", "url": "https://example.test/1", "others": []},
            ],
        }
        fake_map = {
            "AI系统级代操作爆发与巨头基建博弈": "AI System-Level Agents Surge Amid Big Tech Infrastructure Race",
            "全球科技与资本市场深度联动。": "Global tech and capital markets move in lockstep.",
            "甲骨文澄清基建资金落实。": "Oracle says its AI infrastructure funding is secured.",
            "传辉达对中销售策略急转弯": "NVIDIA reportedly pivots its China sales strategy",
        }
        def fake_batch(batch, api_key, base_url, model, timeout=40):
            return {iid: fake_map[txt] for iid, txt in batch if txt in fake_map}

        with (
            patch.dict(os.environ, {"GEMINI_API_KEY": "test_gem_key"}),
            patch.object(ee, "_translate_gemini_batch_zh_en", side_effect=fake_batch) as mock_gem,
            patch.object(ee, "translate_local", side_effect=AssertionError("local fallback should not run when Gemini covers all priority items")),
        ):
            stats1 = add_english_edition(data, self.root)
            self.assertEqual(data["daily_digest"]["headline_en"], "AI System-Level Agents Surge Amid Big Tech Infrastructure Race")
            self.assertEqual(data["events"][0]["title_en"], "NVIDIA reportedly pivots its China sales strategy")
            self.assertEqual(data["events"][0]["source_en"], "FT Chinese Top Stories")
            self.assertEqual(stats1["llm_en_fields"], 4)
            self.assertEqual(stats1["llm_en_cache_hits"], 0)
            self.assertEqual(mock_gem.call_count, 1)

            # Second run should hit cache 100% with 0 Gemini calls!
            stats2 = add_english_edition(data, self.root)
            self.assertEqual(stats2["llm_en_cache_hits"], 4)
            self.assertEqual(mock_gem.call_count, 1)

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
