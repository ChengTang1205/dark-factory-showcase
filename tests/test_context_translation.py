"""Offline regressions for the EN→ZH headlines surfaced in the Dec 21 review."""

import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import time
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "brief_runner"))
import brief_enhancers as enhancers
from translation_guard import facts_preserved, guard_report, guard_translation, shared_figures


NESTLE = "Nestlé data breach exposed information of 1 million accounts"
ZEEKR = "2027 Zeekr 001 to launch on January 8 to oppose the next-gen Nio ET5 Touring"
CAT = "Million pound monster: Cat’s new 2,682 hp mining machine can move mountains"


class ContextTranslationTests(unittest.TestCase):
    def localize(self, title, original, **fields):
        row = dict(lang="en", title=title, title_zh=original, **fields)
        guard_translation(row)
        self.assertEqual(row["title"], title)
        checked = row.copy()
        guard_report(row)
        self.assertEqual(row, checked, "publishing twice must be stable")
        return row

    def test_reviewed_titles_and_original_updated_facts(self):
        for title, bad, expected in [
            (NESTLE, "巢穴数据被泄露信息100万账户", ["雀巢", "100 万"]),
            (CAT, "百万英镑巨兽", ["百万磅", "2,682 马力"]),
            (ZEEKR, "极氪将发射", ["极氪", "上市", "蔚来 ET5 旅行版"]),
            (NESTLE.replace("1 million", "2 million"), "巢穴披露 200 万账户泄露", ["雀巢", "200 万"]),
        ]:
            with self.subTest(title=title):
                row = self.localize(title, bad)
                self.assertTrue(all(term in row["title_zh"] for term in expected))
                self.assertNotIn("translation_review", row)
        row = self.localize(NESTLE, "巢穴", snippet="Updated after a week.", snippet_zh="一周后更新。")
        self.assertEqual(row["snippet_zh"], "一周后更新。")

    def test_source_context_and_fallback_with_no_editorial_override(self):
        original = "Million-pound giant joins the fleet"
        row = self.localize(original, "百万英镑巨兽加入车队",
                            snippet="It weighs nearly 1.3 million lbs.", snippet_zh="它重近130万英镑。")
        self.assertEqual(row["title_zh"], "百万磅巨兽加入车队")
        self.assertEqual(row["snippet_zh"], "它重近130万磅。")
        self.assertTrue(facts_preserved("It weighs 1.3 million pounds", "它重130万磅"))
        self.assertTrue(facts_preserved(
            "It weighs 1.3 million lbs with nearly half a million pounds of crowd force",
            "重达130万磅，拥有近50万磅的推力",
        ))
        self.assertFalse(facts_preserved("It weighs 1.3 million lbs", "它重130万英镑"))
        self.assertFalse(facts_preserved("It weighs 1.3 million lbs", "它重13万磅"))
        self.assertFalse(shared_figures("Truck weighs 7000 pounds", "Budget £7000", False))
        row = self.localize(original, "百万英镑巨兽加入车队")
        self.assertTrue(row["translation_review"])
        self.assertEqual(row["title_zh"], "")
        row["title_zh"] = "庞然大物加入车队"
        guard_translation(row)
        self.assertNotIn("translation_review", row)

    def test_vehicle_or_software_release_and_summary(self):
        row = self.localize("Zeekr 001 to launch this month", "Zeekr 001 将于本月发射",
                            snippet="Nio ET5 Touring will launch in March.",
                            snippet_zh="尼欧ET5巡回赛将于3月发射。")
        self.assertEqual(row["title_zh"], "极氪 001 将于本月上市")
        self.assertEqual(row["snippet_zh"], "蔚来 ET5 旅行版将于3月上市。")
        row = self.localize("Lab launches new AI model", "实验室发射新模型")
        self.assertEqual(row["title_zh"], "实验室发布新模型")
        row = self.localize("Nio to launch a new EV", "蔚来将发射一款新电动车")
        self.assertEqual(row["title_zh"], "蔚来将推出一款新电动车")

    def test_untranslated_source_stays_native_and_pending_summary_can_be_filled(self):
        self.assertEqual(self.localize(CAT, "")["title_zh"], "")
        title = "Zeekr launches new EV"
        row = self.localize(title, "极氪推出新车", snippet="The price is £20,000.", snippet_zh="售价2万美元。")
        self.assertEqual(row["title_zh"], "极氪推出新车")
        self.assertEqual(row["snippet_zh"], "")

    def test_no_blind_replacement_of_currency_or_spaceflight(self):
        for source, correct in [
            ("A million-pound deal for a battery", "价值百万英镑的电池交易"),
            ("A million-pound investment in a new truck", "新卡车项目获得百万英镑投资"),
            ("Sales rose to 5 million pounds", "销售额升至500万英镑"),
            ("A 200-pound satellite costs £10m", "一颗200磅重的卫星耗资1000万英镑"),
            ("The pound falls against the dollar", "英镑兑美元汇率下跌"),
            ("SpaceX launches EV company's satellite", "SpaceX发射电动车公司的卫星"),
            ("NASA to launch AI model into orbit", "NASA 将把 AI 模型发射入轨"),
            ("Squirrels nestle together", "松鼠依偎在巢穴里"),
            ("Nestlé protects birds' nests", "雀巢保护鸟类的巢穴"),
        ]:
            with self.subTest(source=source):
                row = self.localize(source, correct)
                self.assertEqual(row["title_zh"], correct)
                self.assertNotIn("translation_review", row)

    def test_cache_hits_secondary_titles_and_monetary_conflict_before_digest(self):
        second = dict(title="Nestlé reports growth", lang="en", title_zh="")
        lead = dict(title=ZEEKR, lang="en", others=[second])
        conflict = dict(title="UK facility raises £5m", lang="en")
        with TemporaryDirectory() as directory:
            path = Path(directory) / "cache.json"
            cached = {
                enhancers._cache_key(row["title"]): dict(t=t, b=[], i="", ts=time.time())
                for row, t in [(lead, "极氪发射"), (second, "巢穴公布业绩增长"), (conflict, "英国工厂融资500万美元")]
            }
            path.write_text(json.dumps(cached), encoding="utf-8")
            with (
                patch.object(enhancers, "_deepseek_translate_batch", side_effect=AssertionError("cache miss")),
                patch.object(enhancers, "_deepseek_cn_impacts_and_digest", return_value={}),
                patch.object(enhancers, "_enrich_angles_and_calendar", return_value=[]),
            ):
                enhancers.translate_events_incremental_deepseek([lead, conflict], path, api_key="fixture")
            saved = json.loads(path.read_text(encoding="utf-8"))
        self.assertIn("上市", saved[enhancers._cache_key(ZEEKR)]["t"])
        self.assertIn("雀巢", saved[enhancers._cache_key(second["title"])]["t"])
        self.assertNotIn(enhancers._cache_key(conflict["title"]), saved)
        self.assertTrue(conflict["translation_review"])
        self.assertEqual(conflict["title_zh"], "")


if __name__ == "__main__":
    unittest.main()
