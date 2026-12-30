"""Language links are navigation only, never evidence for merging two groups."""
import unittest
from copy import deepcopy

from brief_runner.language_links import index_language_links


def story(eid, lang, title, ts=200_000, others=None):
    return {"id": eid, "lang": lang, "source": eid, "title": title, "published_ts": ts,
            "others": others or [], "count": 1 + len(others or []), "signal_score": 5}


class LanguageLinks(unittest.TestCase):
    def test_original_secondary_headline_is_evidence_but_not_extra_coverage(self):
        en = story("en", "en", "Google says AI code stolen in Christmas hack", others=[
            story("other", "en", "Google confirms hackers stole Gemini 4 AI model code")])
        zh = story("zh", "zh", "谷歌披露两款 Gemini 4 模型的代码被盗")
        en["related_ids"] = ["previous"]
        events = [en, zh]
        before = deepcopy(events)
        for _ in range(2):
            index_language_links(events)
            self.assertEqual(en.get("cross_language_ids"), ["zh"])
            self.assertEqual(zh.get("cross_language_ids"), ["en"])
        self.assertEqual([{k: v for k, v in e.items() if k != "cross_language_ids"}
                          for e in events], before)
        zh["title"] = "谷歌推出了 Gemini 4 新功能"
        index_language_links(events)
        self.assertFalse(any("cross_language_ids" in e for e in events))

    def test_originals_only_no_mixed_stale_or_ambiguous_evidence(self):
        en = story("en", "en", "Google Gemini 4 AI model code stolen")
        zh = story("zh", "zh", "谷歌 Gemini 4 模型代码被盗")
        for patch in [
            {"title": "谷歌 Gemini 4 数据泄露", "title_en": en["title"]},
            {"title": "谷歌 Gemini 3 模型代码被盗"},
            {"title": "新闻汇总", "snippet": zh["title"]},
            {"title": "微软模型代码被盗"}, {"title": "谷歌发布 Gemini 4"},
            {"lang": "en"}, {"lang": ""}, {"published_ts": 0},
            {"published_ts": 200_000 - 86401}, {"others": [en]},
        ]:
            with self.subTest(patch=patch):
                events = [deepcopy(en), {**zh, **patch}]
                index_language_links(events)
                self.assertFalse(any("cross_language_ids" in e for e in events))

    def test_recent_first_bounded_and_order_independent(self):
        en = story("en", "en", "NVIDIA chip export restrictions")
        peers = [story(str(i), "zh", "輝達晶片出口限制", 200_000 + i) for i in range(6)]
        for events in ([en, *peers[:4]], [*reversed(peers[:4]), en]):
            index_language_links(events)
            self.assertEqual(en.get("cross_language_ids"), ["3", "2"])
        index_language_links([en, *peers])
        self.assertNotIn("cross_language_ids", en)
