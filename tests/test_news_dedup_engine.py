"""Regression cases from the three dated archives in docs/audits/2026-12-dedup.md."""

import json
import unittest
from pathlib import Path

from brief_runner.news_dedup_engine import NewsDeduplicator, NewsItem


FIXTURE = Path(__file__).parent / "fixtures" / "dedup_top10_2026_12.json"


def memberships(items):
    clusters = NewsDeduplicator().cluster(items)
    return {item: cluster.cluster_id for cluster in clusters for item in cluster.member_ids}


class ArchivedHeadlines(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.snapshots = json.loads(FIXTURE.read_text(encoding="utf-8"))
        cls.members = {}
        for date, snapshot in cls.snapshots.items():
            items = [
                NewsItem(f"{rank}.{index}", title, title)
                for rank, event in snapshot["ranks"].items()
                for index, title in enumerate(event["titles"])
            ]
            cls.members[date] = memberships(items)

    def ids(self, day, rank):
        titles = self.snapshots[day]["ranks"][str(rank)]["titles"]
        return [f"{rank}.{i}" for i in range(len(titles))]

    def test_distinct_monthly_revenue_issuers(self):
        day = "2026-12-08"
        issuers = [self.members[day][key] for key in self.ids(day, 3)]
        self.assertEqual(len(set(issuers)), 14)

    def test_financial_headlines(self):
        pairs = json.loads(FIXTURE.with_name("financial_headlines.json").read_text(encoding="utf-8"))
        self.assertEqual(len(pairs), 8)
        for case in pairs:
            with self.subTest(case=case["name"]):
                for titles in (case["titles"], case["titles"][::-1]):
                    items = [NewsItem(str(i), title, title) for i, title in enumerate(titles)]
                    clusters = NewsDeduplicator().cluster(items)
                    self.assertCountEqual([i for c in clusters for i in c.member_ids], ["0", "1"])
                    self.assertEqual(len(clusters), case["expected_groups"])

    def test_financial_period_spelling(self):
        for first, second, expected in [
            ("远海科技（1234）2026年第一季度净利润增长20%", "远海科技2026年第1季度净利润增长20%", 1),
            ("远海科技2026年前三季度营业收入增长20%", "远海科技2026年第三季度营业收入增长20%", 2),
        ]:
            with self.subTest(first=first):
                items = [NewsItem(str(i), title, title) for i, title in enumerate((first, second))]
                self.assertEqual(len(set(memberships(items).values())), expected)

    def test_same_price_crossing_on_different_feeds(self):
        day = "2026-12-09"
        quotes = [self.members[day][key] for key in self.ids(day, 8)]
        self.assertEqual(quotes[3], quotes[4])  # ETH at $1,500
        self.assertEqual(quotes[5], quotes[6])  # BTC at $50,000
        self.assertEqual(len(set(quotes)), 7)

    def test_products_across_languages_and_ranks(self):
        for day, images, agents in [
            ("2026-12-09", 6, self.ids("2026-12-09", 7) + ["110.0"]),
            # The fourth article only says "Gemini AI agent for work".
            ("2026-12-10", 33, ["6.0", "6.1", "24.0"]),
        ]:
            with self.subTest(day=day):
                members = self.members[day]
                minis = {members[k] for k in agents}
                banana = {members[k] for k in self.ids(day, images)}
                self.assertEqual(len(minis), 1)
                self.assertEqual(len(banana), 1)
                self.assertTrue(minis.isdisjoint(banana))
        self.assertNotEqual(self.members["2026-12-09"]["6.0"], self.members["2026-12-09"]["240.0"])

    def test_vendor_names_do_not_identify_the_same_product(self):
        examples = [
            ("Google DeepMind 发布项目 Astra AI 助手，能看懂手机镜头所见",
             "Google DeepMind unveils Mariner AI agent to navigate the browser"),
            ("Google Research 推出 Imagen 图像生成模型，支持中文水墨风格",
             "Google Research releases a new Aurora image editing workflow for illustrators"),
            ("谷歌推出 Nano Banana 2 图像生成模型",
             "Google launches Nano Banana 3 image generator"),
            ("谷歌推出 Nano Banana 3 Pro 图像生成模型",
             "Google launches Nano Banana 3 image generator"),
        ]
        for left, right in examples:
            with self.subTest(left=left):
                found = memberships([NewsItem("left", left, left), NewsItem("right", right, right)])
                self.assertNotEqual(found["left"], found["right"])

    def test_google_models_and_apple_products_with_shared_leads(self):
        samples = [
            ["Google’s Nano Banana 3 editing tools", "Google MedGemma 2 for health",
             "Gemini Transcribe 1 & Live 1 from Google"],
            ["AirPods 5 charging case deal", "Apple discounts AirPods Pro 3 and MacBook",
             "Apple Watch Series 12 weekend discount"],
            ["Google unveils Pixel 10", "Google unveils Pixel 11"],
        ]
        for titles in samples:
            with self.subTest(titles=titles):
                lead = "Highlights from the same company event this week. " * 4
                found = memberships([NewsItem(str(i), title, lead) for i, title in enumerate(titles)])
                self.assertEqual(len(set(found.values())), len(titles))

    def test_apple_pay_installments_distinct_from_promotions(self):
        lead = "Apple Pay adds new benefits and options when paying for purchases. " * 3
        articles = [
            NewsItem("first", "Apple Pay gets another way to buy now and pay later", lead),
            NewsItem("second", "Apple Pay now lets you pay later with PayPal", lead),
            NewsItem("deal", "Apple Pay gets you 35% off pizza this weekend", lead),
        ]
        found = memberships(articles)
        self.assertEqual(found["first"], found["second"])
        self.assertNotEqual(found["first"], found["deal"])

    def test_independent_coverage_of_terminated_spacex_merger(self):
        day = "2026-12-08"
        self.assertEqual(len({self.members[day][k] for k in self.ids(day, 2)}), 1)

    def test_shared_body_cannot_bridge_two_product_announcements(self):
        # Stress the 14:31 reported pair with a deliberately identical lead.
        # The public archive omits secondary leads. This lead is synthetic.
        snapshot = self.snapshots["2026-12-09"]["ranks"]
        common = "Google has announced changes to Gemini at its AI product event. " * 5
        items = [
            NewsItem(key, snapshot[rank]["titles"][index], common)
            for key, rank, index in [
                ("minis_en", "7", 0), ("minis_zh", "7", 1),
                ("banana_en", "6", 4), ("banana_zh", "6", 1),
            ]
        ]
        items.append(NewsItem("roundup", "Google announces Gemini features", common))
        for order in [items, list(reversed(items))]:
            found = memberships(order)
            self.assertEqual(found["minis_en"], found["minis_zh"])
            self.assertEqual(found["banana_en"], found["banana_zh"])
            self.assertNotEqual(found["minis_en"], found["banana_en"])


if __name__ == "__main__":
    unittest.main()
