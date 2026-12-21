"""Regression boundaries shared by offline, browser and post-translation grouping."""

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "brief_runner"))
from brief_enhancers import merge_cross_lingual
from news_dedup_engine import NewsDeduplicator, NewsItem


def event(key, lang, title, translation="", stamp=200):
    return dict(
        id=key, lang=lang, title=title, title_zh=translation,
        snippet=f"Source {key}", source=key, url=f"https://example.org/{key}",
        others=[], count=1, signal_score=1, avg_weight=1, published_ts=stamp,
    )


def pair(zh, en, translation):
    return [event("a", "zh", zh), event("b", "en", en, translation)]


Q3 = "海川科技2026年第三季度净利润同比增长12%"
Q4 = Q3.replace("三", "四")
EN = "SeaCloud Tech reports Q3 2026 net profit up 12% YoY"


class EventBoundaryTests(unittest.TestCase):
    def test_shared_fixtures(self):
        fixture = Path(__file__).parent / "fixtures" / "event_boundaries.json"
        for case in json.loads(fixture.read_text(encoding="utf-8")):
            with self.subTest(case=case["name"]):
                for titles in (case["titles"], case["titles"][::-1]):
                    items = [NewsItem(str(i), t, t) for i, t in enumerate(titles)]
                    self.assertEqual(len(NewsDeduplicator().cluster(items)), case["groups"])

    def test_same_feed_template_cannot_override_the_subject(self):
        common = "今日重点报道 本期完整新闻与最新发布资料 " * 6
        for titles in [
            ["类风湿性关节炎初期症状有哪些？晨僵超过多久要检查", "青光眼症状有哪些？眼痛虹视快急诊，谁该定期检查"],
            ["“HONDA新8人座休旅”开卖！台湾有望以美制进口导入、空间比CR-V更大",
             "Mazda主力休旅北美新年式开卖“新台币90万有找”！台湾也想要涡轮"],
        ]:
            with self.subTest(titles=titles):
                items = [NewsItem(str(i), title, common, source="daily") for i, title in enumerate(titles)]
                self.assertEqual(len(NewsDeduplicator().cluster(items)), 2)

    def test_vehicle_conflict_survives_identical_translation(self):
        zh = "蔚来 ET5 新车上市，开放预售"
        for en, expected in [("Nio ET5 starts presales", 1), ("Zeekr 001 starts presales", 2),
                             ("Nio ET7 starts presales", 2)]:
            with self.subTest(title=en):
                self.assertEqual(len(merge_cross_lingual(pair(zh, en, zh), 200)), expected)

    def test_shared_intro_never_suffices(self):
        intro = "Read all the latest updates in our daily edition " * 5
        items = [NewsItem(str(i), title, intro) for i, title in enumerate([
            "Running shoes are booming. Wall Street isn't sold",
            "Is Wall Street too bullish for 2027?",
            "Anthropic wants to pace AI development. Wall Street is betting on acceleration.",
        ])]
        self.assertEqual(len(NewsDeduplicator().cluster(items)), 3)

    def test_reject_ambiguous_or_conflicting_translations_in_both_orders(self):
        for case in [
            ("2026年12月20日韩国历史上的今天", "Today in White Sox History: December 19", "白袜历史上的今天:12月19日"),
            ("[AI Agent 智能体] 如何让 Muse 按要求在 GitHub 自动更新我的一个 private repository",
             "Botato: Bring your AI agent (Instinct, Hermes etc) to the meeting",
             "Botato：将你的AI智能体（如Instinct、Hermes等）带入会议"),
            (Q3, EN.replace("Q3", "Q4"), Q4), (Q3, EN.replace("Q3", "Q4"), Q3),
            (Q3, EN, Q3.replace("海川", "星云")), (Q3, EN, ""),
            ("谷歌推出 Nano Banana 3 图像生成模型", "Google launches Nano Banana 2 image model",
             "谷歌推出 Nano Banana 2 图像生成模型"),
        ]:
            with self.subTest(case=case):
                for direction in (1, -1):
                    self.assertEqual(len(merge_cross_lingual(pair(*case)[::direction], 200)), 2)

    def test_members_and_later_merges_can_veto(self):
        for direction in (1, -1):
            rows = pair(Q3, EN, Q3)
            rows[1]["others"] = [event("c", "en", EN.replace("Q3", "Q4"))]
            self.assertEqual(len(merge_cross_lingual(rows[::direction], 200)), 2)
        base = "厂商推出全新智能手机支持卫星通信功能"
        rows = [event("a", "zh", base)]
        for version in [18, 19]:
            rows.append(event(str(version), "en", f"Company launches iPhone {version}", f"iPhone {version} {base}"))
        self.assertEqual(len(merge_cross_lingual(rows, 200)), 2)

    def test_keep_bilingual_positive_and_deduplicate_urls(self):
        for direction in (1, -1):
            rows = pair(Q3, EN, Q3)[::direction]
            rows[1]["others"] = [dict(rows[0])]
            result = merge_cross_lingual(rows, 200)
            self.assertEqual(len(result), 1)
            self.assertEqual(result[0]["count"], 2)
            self.assertEqual(result[0]["others"][0]["snippet"], rows[1]["snippet"])
            self.assertEqual(result[0]["others"][0]["lang"], rows[1]["lang"])
        rows = pair("伊朗以暴力和裸露为由禁售 GTA 6", "Iran bans sale of GTA 6 over violence and nudity",
                    "因包含暴力与裸露画面，伊朗宣布禁售《GTA 6》")
        self.assertEqual(len(merge_cross_lingual(rows, 200)), 1)

    def test_topic_mentioned_as_context_is_not_the_action(self):
        rows = pair("美参议院确认4名SEC及CFTC委员，两机构恢复两党格局",
                    "Senate confirms SEC and CFTC commissioners as crypto, prediction markets oversight looms",
                    "美国参议院确认美SEC和CFTC新任委员，加密货币与预测市场监管面临新变局")
        self.assertEqual(len(merge_cross_lingual(rows, 200)), 1)

    def test_entire_group_stays_within_one_day(self):
        rows = pair(Q3, EN, Q3)
        rows[1]["published_ts"] = 200 + 86401
        self.assertEqual(len(merge_cross_lingual(rows, 100000)), 2)


if __name__ == "__main__":
    unittest.main()
