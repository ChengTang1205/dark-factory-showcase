import json
import sys
import time
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "brief_runner"))
import brief_enhancers as enhancers
from translation_guard import guard_translation


WSJ_TITLE = "Value Stocks Are Outperforming High-Growth Firms by Widest Margin Since 2000"
WSJ_SNIPPET = "As the artificial-intelligence trade unravels, investors are piling into old-economy stalwarts."
OTHER_TITLE = "Value stocks outperform growth by widest margin since 2000 - WSJ"


class TranslationGuardTests(unittest.TestCase):
    def test_exact_corrections_preserve_source_and_updated_copy(self):
        article = {"title": WSJ_TITLE, "snippet": WSJ_SNIPPET, "title_zh": "高增长公司业绩最优"}
        guard_translation(article)
        self.assertEqual(article["title"], WSJ_TITLE)
        self.assertEqual(article["snippet"], WSJ_SNIPPET)
        self.assertIn("价值股跑赢高成长股", article["title_zh"])
        self.assertIn("传统经济", article["snippet_zh"])

        article.update(snippet="An updated lead", snippet_zh="更新后的导语")
        guard_translation(article)
        self.assertEqual(article["snippet_zh"], "更新后的导语")

    def test_reverse_direction_and_dropped_subject_fall_back_to_english(self):
        for source, wrong in [
            ("Value stocks outperform growth stocks this week", "成长股跑赢价值股"),
            ("Growth stocks have outperformed value stocks", "价值股的表现优于成长股"),
            ("Value stocks underperform growth shares", "成长股落后于价值股"),
            ("Value stocks are outperforming growth firms", "高增长公司的业绩最优"),
        ]:
            with self.subTest(source=source):
                article = {"title": source, "title_zh": wrong, "snippet_zh": "待核实"}
                guard_translation(article)
                self.assertEqual(article, {"title": source, "title_zh": "", "snippet_zh": ""})

    def test_equivalent_comparisons_and_unrelated_titles_remain_intact(self):
        for source, correct in [
            ("Growth stocks underperform value stocks", "价值股跑赢成长股"),
            ("Value stocks outperform growth stocks", "成长股落后于价值股"),
            ("Value stocks may outperform growth stocks", "价值股或占上风"),
            ("High-growth companies hired more engineers", "高增长公司增聘工程师"),
        ]:
            article = {"title": source, "title_zh": correct}
            guard_translation(article)
            self.assertEqual(article["title_zh"], correct)

    def test_cached_and_new_translations_checked_before_digest(self):
        affected = {"title": WSJ_TITLE, "snippet": WSJ_SNIPPET, "lang": "en", "others": [{"title": OTHER_TITLE}]}
        rejected = {"title": "Value shares underperform growth stocks", "lang": "en"}
        old_key = enhancers._cache_key(WSJ_TITLE, WSJ_SNIPPET)
        other_key = enhancers._cache_key(OTHER_TITLE)
        bad_key = enhancers._cache_key(rejected["title"])
        with TemporaryDirectory() as folder:
            cache = Path(folder) / "translations.json"
            entry = {"t": "高增长公司的业绩最优", "i": "", "b": [], "ts": time.time()}
            cache.write_text(json.dumps({old_key: entry, other_key: entry}), encoding="utf-8")
            with (
                patch.object(enhancers, "_deepseek_translate_batch", return_value={bad_key: {"t": "价值股跑赢成长股"}}),
                patch.object(enhancers, "_deepseek_cn_impacts_and_digest", return_value={}) as digest,
                patch.object(enhancers, "_enrich_angles_and_calendar", return_value=[]),
            ):
                enhancers.translate_events_incremental_deepseek([affected, rejected], cache, api_key="test")
            self.assertIn("价值股跑赢高成长股", digest.call_args.args[0][0]["title_zh"])
            self.assertEqual(rejected["title_zh"], "")
            saved = json.loads(cache.read_text(encoding="utf-8"))
            self.assertNotIn(bad_key, saved)
            self.assertEqual(saved[old_key]["t"], affected["title_zh"])
            self.assertIn("价值股跑赢成长股", saved[other_key]["t"])

    def test_earnings_beat_inversion_rejected_while_misses_preserved(self):
        inverted = {
            "title": "Oracle beats on revenue and guidance as cloud revenue surges 80%",
            "title_zh": "甲骨文在收入和指导上被打败，因为云收入猛增了80%",
            "snippet_zh": "摘要",
        }
        guard_translation(inverted)
        self.assertEqual(inverted["title_zh"], "")
        self.assertEqual(inverted["snippet_zh"], "")

        valid_miss = {
            "title": "Acme misses revenue estimates as demand slows",
            "title_zh": "Acme 营收不及预期，需求放缓",
        }
        guard_translation(valid_miss)
        self.assertEqual(valid_miss["title_zh"], "Acme 营收不及预期，需求放缓")

        valid_rival = {
            "title": "Startup beaten by rival in cloud contract bid",
            "title_zh": "初创公司在云合同竞标中被竞争对手打败",
        }
        guard_translation(valid_rival)
        self.assertEqual(valid_rival["title_zh"], "初创公司在云合同竞标中被竞争对手打败")

    def test_ct2_post_polish_fixes_meta_ios_and_black_friday(self):
        self.assertEqual(enhancers.post_polish_ct2_zh("元断电干扰了Instagram"), "Meta 宕机干扰了Instagram")
        self.assertEqual(enhancers.post_polish_ct2_zh("苹果手表SE 3 黑色的星期五定价"), "苹果手表SE 3 黑色星期五定价")
        self.assertEqual(
            enhancers.post_polish_ct2_zh("iOS 27.3 地物:iOS中的新事物 27.3"),
            "iOS 27.3 新特性：iOS 更新亮点 27.3",
        )

    def test_llm_provider_prefers_free_gemini_and_parses_fenced_json(self):
        with patch.dict("os.environ", {"GEMINI_API_KEY": "gem_test_key", "DEEPSEEK_API_KEY": "ds_key"}, clear=False):
            key, base_url, model, provider = enhancers._resolve_llm_config(None)
        self.assertEqual(provider, "gemini")
        self.assertEqual(key, "gem_test_key")
        self.assertIn("generativelanguage.googleapis.com", base_url)
        self.assertEqual(model, "gemini-3.5-flash-lite")
        self.assertEqual(enhancers._parse_llm_json('```json\n{"t": "测试"}\n```'), {"t": "测试"})


if __name__ == "__main__":
    unittest.main()
