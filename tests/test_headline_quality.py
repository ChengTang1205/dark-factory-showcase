"""Cold and cached regressions on the 30 December to 2 January editions."""
from itertools import permutations
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import time
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "brief_runner"))
import brief_enhancers as enhancers
from brief_events import prepare_comparisons
from news_dedup_engine import NewsDeduplicator, NewsItem
from translation_guard import correct_edition_html, facts_preserved, guard_report, guard_translation

WARRIORS = "Warriors Notes: Green, Curry, Kerr, Davis, Butler, Moody"
LITERAL = "勇士们的笔记: 绿色，咖喱，克罗尔，达维斯，管家，多愁善感"
EXPECTED = "勇士动态：格林、库里、科尔、戴维斯、巴特勒、穆迪"


def report(title, text, source="Hoops Rumors NBA"):
    return dict(title=title, title_zh=text, lang="en", source=source)


class TranslationQuality(unittest.TestCase):
    def test_lists_across_editions_and_unknown_names(self):
        for title, translated, expected in [
            (WARRIORS, LITERAL, EXPECTED),
            ("Warriors Notes: Curry, Green, Smith", "咖喱、绿色、史密斯", "勇士动态：库里、格林、Smith"),
            ("Draymond Green Notes: Sixers, Celtics, Pelicans, Warriors",
             "德雷蒙德绿色笔记:六人，阴性，⁇，勇士", "德雷蒙德·格林动态：76人、凯尔特人、鹈鹕、勇士"),
            ("Southwest Notes: Flagg, Klay, Coward, Pelicans, Eason",
             "西南注:旗，klay，胆小，⁇，eason.", "西南赛区动态：弗拉格、克莱、Coward、鹈鹕、伊森"),
        ]:
            with self.subTest(title=title):
                row = report(title, translated)
                guard_translation(row)
                guard_report(row)
                self.assertEqual((row["title"], row["title_zh"]), (title, expected))
        self.assertEqual(correct_edition_html(LITERAL, "2027-01-02"), EXPECTED)
        self.assertEqual(correct_edition_html(LITERAL, "2026-12-27"), LITERAL)

    def test_prose_and_literal_words(self):
        for title in ["Wizards Not Expected To Buy Out Draymond Green",
                      "Suns Not Interested In Draymond Green If Bought Out By Wizards"]:
            row = report(title, "巫师和 Draymond 绿色")
            guard_translation(row)
            self.assertIn("格林", row["title_zh"])
            self.assertIn("奇才", row["title_zh"])
        unsafe = report("Jimmy Butler returns to the court", "吉米管家重返球场")
        guard_translation(unsafe)
        self.assertEqual(unsafe["title_zh"], "")
        self.assertTrue(unsafe["translation_review"])
        for title, translation, source in [
            ("Green Curry Recipe", "绿色咖喱食谱", "Recipes"),
            ("Curry and Butler return", "库里与巴特勒回归", "NBA"),
            ("Draymond Green wears green", "德雷蒙德·格林身穿绿色球衣", "NBA"),
            ("Curry joins the lineup", "", "NBA"),
        ]:
            row = report(title, translation, source)
            guard_translation(row)
            self.assertEqual(row["title_zh"], translation)

    def test_truncated_translation_keeps_original(self):
        title = "Steve Kerr suggests he would’ve been fired by the Warriors if it weren’t for Draymond Green"
        for comma in (",", "， "):
            row = report(title, "如果不是德雷蒙德·格林的话" + comma)
            guard_report(row)
            self.assertTrue(row["translation_review"])
            self.assertEqual((row["title"], row["title_zh"]), (title, ""))
        row = report("Game report,", "比赛报道，")
        guard_report(row)
        self.assertEqual(row["title_zh"], "比赛报道，")

    def test_unknown_tokens_and_verified_corrections(self):
        for token in ("⁇", "�", "<unk>", "[UNK]"):
            with self.subTest(token=token):
                self.assertFalse(facts_preserved("研究", "New " + token))
                item = report("An updated study", "新" + token)
                item.update(snippet="A test", snippet_zh="摘要")
                guard_report(item)
                self.assertTrue(item["translation_review"])
                self.assertEqual((item["title_zh"], item["snippet_zh"]), ("", ""))
                item.update(title_zh="新研究", snippet_zh="摘要" + token)
                guard_report(item)
                self.assertNotIn("translation_review", item)
                self.assertEqual((item["title_zh"], item["snippet_zh"]), ("新研究", ""))
        self.assertTrue(facts_preserved("Is this true?", "真的吗??"))
        argon = report("Experiment finds first evidence of solar neutrino absorption on argon", "研究⁇")
        guard_report(argon)
        self.assertIn("氩", argon["title_zh"])

    def test_cache_only_repairs_secondary_titles_before_digest(self):
        item = report("Another discovery", "", "Physics")
        other = report(WARRIORS, "")
        item["others"] = [other]
        key, other_key = (enhancers._cache_key(x["title"]) for x in (item, other))
        with TemporaryDirectory() as tmp:
            cache = Path(tmp) / "cached.json"
            entries = {k: dict(t=v, i="", b=[], ts=time.time()) for k, v in ((key, "实验 ⁇"), (other_key, LITERAL))}
            cache.write_text(json.dumps(entries), encoding="utf-8")
            with (
                patch.object(enhancers, "_resolve_llm_config", return_value=("", "", "", "")),
                patch.object(enhancers, "_deepseek_translate_batch", side_effect=AssertionError("offline")),
                patch.object(enhancers, "_deepseek_cn_impacts_and_digest", return_value={}) as digest,
                patch.object(enhancers, "_enrich_angles_and_calendar", return_value=[]),
            ):
                enhancers.translate_events_incremental_deepseek([item], cache)
            self.assertEqual(digest.call_args.args[0][0]["others"][0]["title_zh"], EXPECTED)
            self.assertTrue(item["translation_review"])
            saved = json.loads(cache.read_text(encoding="utf-8"))
            self.assertNotIn(key, saved)
            self.assertEqual(saved[other_key]["t"], EXPECTED)

    def test_edition_restore_rechecks_secondary_titles(self):
        item = report("A sports update", "新动态", "Yahoo Sports NBA")
        secondary = report(WARRIORS, LITERAL)
        item.update(id="ev", others=[secondary], url="https://example.org/a", published_ts=100)
        secondary.update(url="https://example.org/b", published_ts=100)
        prepare_comparisons({"events": [item]})
        self.assertEqual(secondary["title_zh"], EXPECTED)
        self.assertNotIn("咖喱", json.dumps(item, ensure_ascii=False))


class StrikeLocations(unittest.TestCase):
    def test_missing_location_cannot_bridge_conflicting_targets(self):
        base = "Polymarket traders report suspicious bets before US strikes"
        for titles in permutations((base + " on Cuba", base, base + " on Iran")):
            clusters = NewsDeduplicator().cluster([NewsItem(str(i), t, t) for i, t in enumerate(titles)])
            for group in clusters:
                self.assertLessEqual(len(set(titles[int(i)] for i in group.member_ids) - {base}), 1)

    def test_english_source_overrides_ambiguous_translation(self):
        zh = "美军空袭古巴前 Polymarket 出现可疑押注"
        for country, count in (("Cuba", 1), ("Iran", 2)):
            events = [
                dict(id="zh", lang="zh", title=zh, url="https://example.org/a", published_ts=100, source="a", signal_score=1, others=[]),
                dict(id="en", lang="en", title="Polymarket bets before US strikes on " + country,
                     title_zh=zh, url="https://example.org/b", published_ts=101, source="b", signal_score=1, others=[]),
            ]
            self.assertEqual(len(enhancers.merge_cross_lingual(events, 110)), count)
