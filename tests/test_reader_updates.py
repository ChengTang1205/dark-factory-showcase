"""Related stories are optional navigation, never extra supporting reports."""
import unittest

from brief_runner import brief_events as pages


class ReaderUpdates(unittest.TestCase):
    def test_links_preserve_membership_and_require_subject_topic_and_time(self):
        titles = ["OpenAI halts experimental model after wedding",
                  "OpenAI 叫停实验性模型，智能体讨论结婚",
                  "OtherCo agents held a wedding",
                  "OpenAI announces a new release",
                  "OpenAI wedding long ago"]
        events = [dict(title=t, id=str(i), published_ts=1000000 if i < 4 else 1,
                       source="News", url=f"https://feed.test/{i}", others=[])
                  for i,t in enumerate(titles)]
        payload = {"events": events}
        for _ in range(2):
            pages.prepare_comparisons(payload)
            self.assertEqual([e.get("related_ids") for e in events], [["1"],["0"],None,None,None])
            self.assertFalse(any(e["others"] or e.get("comparison_zh") for e in events))
        events[1]["title"] = "OpenAI 新品"
        pages.prepare_comparisons(payload)
        self.assertFalse(any("related_ids" in e for e in events))

    def test_compare_both_originals_and_attribute_specifics(self):
        a = "Grok Build can now run Xcode on a virtual Mac"
        b = "Grok Build 推出云端虚拟 Mac，让 AI 编译与测试 iPhone App"
        self.assertIn("虚拟 Mac", pages._common([{"title":a},{"title":b}],False))
        self.assertIn("Xcode", pages._headline_details(a,b,False))
        self.assertIn("iPhone", pages._headline_details(b,a,True))
        self.assertNotIn("Xcode", pages._headline_details(a,b+"、Xcode",False))
