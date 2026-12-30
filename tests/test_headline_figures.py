"""Ensure side-by-side comparisons attribute numbers to the actual titles."""

import unittest

from brief_runner import brief_events as pages


def example():
    return {
        "id": "paired", "source": "Wire CN", "lang": "zh", "url": "https://cn.test/1",
        "title": "甲公司借款157亿美元采购芯片",
        "title_en": "Alpha borrows $15.7 billion for chips",
        "others": [{
            "source": "Wire EN", "lang": "en", "url": "https://en.test/2",
            "title": "Alpha borrowing up to $16 billion to buy chips",
            "title_zh": "甲公司拟借款高达160亿美元采购芯片",
        }],
    }


class HeadlineFigures(unittest.TestCase):
    def test_headline_highlights_preserve_original_and_localized_limits(self):
        event = example()
        pages.prepare_comparisons({"events": [event]})
        zh, en = event["comparison_zh"], event["comparison_en"]
        self.assertEqual([r["detail"] for r in zh["reports"]], ["157亿美元", "最高160亿美元"])
        self.assertEqual(zh["reports"][1]["highlights"], ["高达160亿美元"])
        self.assertEqual(zh["reports"][1]["original_highlights"], ["up to $16 billion"])
        self.assertEqual(en["reports"][1]["highlights"], ["$15.7 billion"])
        self.assertEqual(en["reports"][1]["original_highlights"], ["157亿美元"])
        self.assertIn("up to USD 16 billion", en["contrast"])
        self.assertNotIn("acquisition", en["contrast"])
        self.assertNotIn("收购", zh["contrast"])
        self.assertNotIn("16,000,000,000", zh["contrast"])
        for view in (zh, en):
            for row in view["reports"]:
                self.assertIn(row["source"], view["contrast"])
                self.assertTrue(all(part in row["title"] for part in row["highlights"]))

    def test_same_value_with_distinct_qualifiers_stays_distinct(self):
        zh, en = "甲公司贷款160亿美元", "Alpha loan of up to $16 billion"
        self.assertEqual(pages._headline_details(en, zh, False), "最高160亿美元")
        self.assertEqual(pages._headline_details(zh, en, False), "160亿美元")
        self.assertNotIn("USD", pages._common([{"title": zh}, {"title": en}], True))
        self.assertEqual(pages._headline_details("甲公司贷款最高160亿美元", en, False), "")
        self.assertIn("up to USD", pages._common([{"title": "甲公司贷款最高160亿美元"},
                                                {"title": en}], True))

    def test_unqualified_translation_is_not_highlighted_as_equivalent(self):
        event = example()
        event["others"][0]["title_zh"] = "甲公司借款160亿美元采购芯片"
        pages.prepare_comparisons({"events": [event]})
        row = event["comparison_zh"]["reports"][1]
        self.assertEqual(row["highlights"], [])
        self.assertEqual(row["original_highlights"], ["up to $16 billion"])
        self.assertEqual(row["detail"], "最高160亿美元")

    def test_preserve_currency_rate_and_literal_span(self):
        for title, span, detail in [
                ("Debt of up to $16 bln", "up to $16 bln", "最高160亿美元"),
                ("at least HK$1.3 million", "at least HK$1.3 million", "至少130万港元"),
                ("超 1 万美元", "超 1 万美元", "超过1万美元"),
                ("支出不超過 2 億美元", "不超過 2 億美元", "最高2亿美元"),
                ("About €2m", "About €2m", "约200万欧元"),
                ("at most 3 percentage points", "at most 3 percentage points", "最高3 个百分点")]:
            with self.subTest(title=title):
                self.assertEqual(list(pages._mentions(title, False).values()), [span])
                self.assertEqual(pages._headline_details(title, "", False), detail)
        self.assertFalse(pages._mentions("A machine weighs 20,000 pounds", False))

    def test_purchase_or_sports_trade_requires_explicit_business_context(self):
        for title in ("Alpha to buy Beta’s chips", "Funds to buy 500 servers",
                      "Alpha to buy a company’s chips", "Alpha to buy Chips From Beta Corp",
                      "Team Acquire A Player From Another Team For Draft Picks",
                      "Warriors Acquire Anthony Davis From Wizards", "Data acquisition costs fall"):
            with self.subTest(title=title):
                self.assertNotIn("收购", pages._headline_details(title, "", False))
                self.assertNotIn("acquisition", pages._headline_details(title, "", True))
        for title in ("甲方收购乙公司", "Alpha acquires Beta Corp", "Alpha to buy a tech startup",
                      "Proposed takeover bid", "Alpha acquires a 30% stake in Beta"):
            with self.subTest(title=title):
                self.assertIn("收购", pages._headline_details(title, "", False))


if __name__ == "__main__":
    unittest.main()
