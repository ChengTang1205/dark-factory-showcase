"""Shared browser and Python tests for conflicting claims in synthetic headlines."""
import itertools
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "brief_runner"))
from brief_enhancers import merge_cross_lingual
from news_dedup_engine import NewsDeduplicator, NewsItem, action_conflict


def cluster(titles):
    items = [NewsItem(str(i), t, t) for i, t in enumerate(titles)]
    return NewsDeduplicator().cluster(items)


class ActionBoundaries(unittest.TestCase):
    def test_direction_and_date(self):
        path = Path(__file__).parent / "fixtures" / "action_boundaries.json"
        for case in json.loads(path.read_text(encoding="utf-8")):
            for titles in itertools.permutations(case["titles"]):
                with self.subTest(case=case["name"], titles=titles):
                    self.assertEqual(action_conflict(*titles), case.get("conflict", case.get("groups") == 2))
                    if "groups" in case:
                        self.assertEqual(len(cluster(titles)), case["groups"])

    def test_undated_headline_cannot_bridge_different_dates(self):
        base = "FictionalCo delivers 200 Q9 units to Paris"
        for titles in itertools.permutations([base + " on December 7", base, base + " on December 28"]):
            groups = cluster(titles)
            self.assertEqual(len(groups), 2)
            for group in groups:
                self.assertLessEqual(sum("December" in titles[int(i)] for i in group.member_ids), 1)

    def test_translation_cannot_erase_negation(self):
        title = "星屿科技发布全新系列智能传感器"
        for reverse in (False, True):
            for negation, expected in [("did not launch", 2), ("launched", 1)]:
                en = f"FictionalCo {negation} a new series of smart sensors"
                events = [dict(id=lang, lang=lang, title=t, title_zh=title, source=lang,
                               url=f"https://example.org/{lang}", others=[], count=1, avg_weight=1,
                               published_ts=100, signal_score=1)
                          for lang, t in [("zh", title), ("en", en)]]
                if reverse:
                    events.reverse()
                self.assertEqual(len(merge_cross_lingual(events, 100)), expected)


if __name__ == "__main__":
    unittest.main()
