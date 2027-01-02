"""Evidence in original titles only, including bilingual archive restores."""
import unittest

from brief_runner import brief_events as pages
from brief_runner.headline_evidence import reporting_window, window_comparison
from brief_runner.language_links import index_language_links


def report(name, title, translation):
    return dict(source=name, source_en=name, title=title, title_zh=translation, title_en=translation,
                url=f"https://example.org/{name}")


RAISE = [
    report("BlockTempo", "纽约州 RAISE 法案生效，AI 重大事故须三天内通报", "NY RAISE Act takes effect"),
    report("CNBC", "OpenAI, Anthropic, Google and Meta will be regulated under New York’s RAISE Act",
           "多家企业受纽约州监管"),
    report("CNA", "美纽约州AI管控新法生效 重大安全事件须在72小时内通报", "New York regulates AI"),
]


class StoryFocus(unittest.TestCase):
    def test_corresponding_windows_in_three_headlines_and_only_the_displayed_pair(self):
        for en in (False, True):
            data = pages._comparison(RAISE, RAISE[:2], en)
            self.assertIn("3 days" if en else "3 天", data["contrast"])
            self.assertIn("72 hours" if en else "72 小时", data["contrast"])
            self.assertIn("companies covered" if en else "受监管企业", data["contrast"])
            self.assertIn("OpenAI", data["contrast"])
            self.assertNotIn("72", data["pair_contrast"])
            self.assertEqual(data["pair_contrast"], pages._daily_contrast(RAISE[:2], en))

    def test_no_assumed_deadline_or_unqualified_rounded_ranges(self):
        self.assertEqual(reporting_window("須三天內通報", False), (72, "3 天"))
        self.assertEqual(reporting_window("Report incidents within 72 hours", True), (72, "72 hours"))
        for title in ["Reports say storms will strike within 72 hours", "3天内完成", "无需3天内通报", "须约三天内通报", "須3個工作天內通報",
                      "2至3天内通报", "7天内登记 3天内通报", "13.3天内通报", "3天内通报？",
                      "Respond in one day and report within three days", "Report within three business days", "May report within 72 hours"]:
            with self.subTest(title=title):
                self.assertIsNone(reporting_window(title, False))
        self.assertFalse(window_comparison([RAISE[0], dict(RAISE[2], title="24小时内通报")], False))
        self.assertFalse(window_comparison([RAISE[0], dict(RAISE[2], title="通报要求", title_zh="72小时内通报")], False))

    def test_archive_uses_original_cards_with_matching_fingerprints(self):
        row = {"links": [pages._fingerprint(r["url"]) for r in RAISE]}
        html = []
        for en in (False, True):
            cards = []
            for i, r in enumerate(RAISE):
                label = (("原文", "Original") if (i == 1) == en else ("译文", "Translated"))[en]
                cards.append(f'<a href="{r["url"]}"><small>{r["source"]} · {label}</small>'
                             f'<strong>{pages._title(r, en)}</strong></a>')
            html.append("".join(cards))
        for en in (False, True):
            self.assertIn("CNBC", pages._archive_deadline_note(html, row, en))
        row["links"].pop()
        self.assertFalse(pages._archive_deadline_note(html, row, False))

    def test_regional_links_require_an_unambiguous_incident_in_both_languages(self):
        en = dict(id="en", title="Avalanche hits Kashmir", lang="en", published_ts=100000)
        zh = dict(id="zh", title="克什米尔发生雪崩", lang="zh", published_ts=101000)
        index_language_links([en, zh])
        self.assertEqual(en["cross_language_ids"], ["zh"])
        for title in ("尼泊爾雪崩", "克什米尔雪崩预报", "去年克什米爾雪崩", "克什米尔地震", "尼泊尔与克什米尔雪崩"):
            index_language_links([en, dict(zh, title=title)])
            self.assertNotIn("cross_language_ids", en)
        index_language_links([en, zh, dict(zh, id="other")])
        self.assertNotIn("cross_language_ids", en)
        law = [dict(en, title=RAISE[1]["title"]), dict(zh, title=RAISE[2]["title"])]
        index_language_links(law)
        self.assertEqual(law[0]["cross_language_ids"], ["zh"])
