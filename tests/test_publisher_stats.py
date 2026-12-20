import unittest

from brief_runner.publisher_stats import coverage_stats, publisher_labels, rank_coverage, story_order


def story(*labels):
    entry = {"title": "Rates", "source": labels[0], "published_ts": 91, "avg_weight": 1.2,
             "others": [{"source": label} for label in labels[1:]]}
    rank_coverage(entry, 100)
    return entry


class PublisherStats(unittest.TestCase):
    def test_publisher_and_channel_counts_and_rank(self):
        a = story("CNBC Markets")
        b = story("CNBC Markets", "CNBC Top News", "CNBC Tech", "CNBC Tech")
        c = story("CNBC Markets", "BBC World")
        self.assertEqual(b["count"], 4)
        self.assertEqual(len(b["sources"]), 3)
        self.assertEqual(b["publishers"], ["CNBC Markets"])
        self.assertEqual(a["signal_score"], b["signal_score"])
        self.assertLess(story_order(c), story_order(b))
        self.assertEqual(publisher_labels(["BBC中文", "BBC Sport", "NYT Health", "纽约时报中文",
                                          "Hacker News Frontpage", "The Hacker News Sec"]),
                         ["BBC中文", "NYT Health", "Hacker News Frontpage", "The Hacker News Sec"])
        self.assertEqual(publisher_labels(["CNBC Research Lab", "CNBC Markets"]),
                         ["CNBC Research Lab", "CNBC Markets"])

    def test_skipped_groups_are_not_collapsed_reports(self):
        metrics = coverage_stats([story("A", "A"), story("B", "C"), story("D")],
                                 raw=14, clean=8, candidates=6, selected=4, ads=2, stale=3)
        self.assertEqual(metrics["repeated_urls"], 1)
        self.assertEqual(metrics["unpublished_reports"], 3)
        self.assertEqual(metrics["post_translation_merges"], 1)
        self.assertEqual(metrics["published_reports"], 5)
        self.assertEqual(metrics["duplicates_collapsed"], 2)
        self.assertEqual(metrics["multi_report_events"], 2)
        self.assertEqual(metrics["multi_source_events"], 1)
        self.assertEqual(metrics["reduction_pct"], 40)
        self.assertEqual(coverage_stats([], raw=0, clean=0, candidates=0, selected=0, ads=0, stale=0)["reduction_pct"], 0)

    def test_bootstrap_keeps_best_pair_in_signal_order(self):
        import sys
        from pathlib import Path
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "brief_runner"))
        from brief_enhancers import build_bootstrap_payload
        events = [{"title": str(i), "category": "news"} for i in range(8)]
        events[7]["category"] = "markets"
        for i in (2, 6):
            events[i]["comparison_zh"] = {"bilingual": True, "reports": [
                {"title": "一", "cites": i == 6}, {"title": "二"}]}
        boot = build_bootstrap_payload({"events": events}, top_n=1, per_cat=1)
        self.assertEqual([e["title"] for e in boot["events"]], ["0", "6", "7"])
