"""Simplified 么 must survive Taiwan phrase conversion and cache replays."""
import json
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "brief_runner"))
import brief_enhancers as zh
import daily_brief as daily


class TaiwanVariants:
    """Mirror the relevant tw2sp stages even on runners without OpenCC."""
    def convert(self, text):
        return text.replace("么", "幺").replace("麼", "么").replace("長", "长")


class ChineseNormalizationTests(unittest.TestCase):
    def setUp(self):
        for field, value in [("_OPENCC_INIT", True), ("_OPENCC_CONVERTER", TaiwanVariants())]:
            p = patch.object(zh, field, value)
            p.start()
            self.addCleanup(p.stop)

    def test_mixed_scripts_repeat_and_legitimate_yao(self):
        expected = '“要么增长，要么出售” 什么、怎么、这么、那么、么么哒，幺妹、幺鸡、幺蛾子、幺幺零'
        converted = zh.trad_to_simp('「要么增長，要麼出售」 什麼、怎么、这么、那麼、么么哒，幺妹、幺鸡、幺蛾子、幺幺零')
        self.assertEqual(converted, expected)
        self.assertEqual(zh.trad_to_simp(converted), expected)
        self.assertEqual(zh.trad_to_simp("我想要幺妹帮忙"), "我想要幺妹帮忙")

    def test_built_in_fallback(self):
        with patch.object(zh, "_OPENCC_CONVERTER", None):
            self.assertEqual(zh.trad_to_simp("要么、要麼、幺妹"), "要么、要么、幺妹")

    def test_feed_preserves_published_identity_but_matches_on_correct_copy(self):
        feed = {"name": "华尔街见闻", "url": "https://example.org/rss"}
        title = "“要么收入增长，要么出售算力”！OpenAI贷款方要求收紧融资条件"
        link = "https://wallstreetcn.com/articles/3788540"
        xml = (f"<rss><channel><item><title>{title}</title><link>{link}</link>"
               "<description>为什么这么做？要么增长，要么出售。</description></item></channel></rss>")
        with patch.object(daily.subprocess, "check_output", return_value=xml.encode()):
            _, _, rows, err, _ = daily._fetch_one_feed(feed, 1)
        self.assertFalse(err)
        item, = rows
        self.assertEqual(item["id"], "art_7c2aa4c8b8a4")
        self.assertEqual(item["url"], link)
        self.assertEqual(item["title"], title)
        self.assertIn("为什么这么做", item["snippet"])
        self.assertNotIn("幺", item["text"])

    def test_old_caches_repair_only_prose_and_keep_valid_yao(self):
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder) / "cache.json"
            row = {"title": "要幺增长，要幺出售", "snippet": "怎幺做？",
                   "text": "为什幺？幺鸡与幺妹", "url": "https://example.org/怎幺", "id": "old"}
            p.write_text(json.dumps({"news": {"ts": time.time(), "items": [row]}}))
            saved = zh.load_feed_cache(p)["news"]["items"][0]
            self.assertEqual(saved, dict(row, title="要么增长，要么出售", snippet="怎么做？",
                                         text="为什么？幺鸡与幺妹"))
            p.write_text(json.dumps({"k": {"ts": time.time(), "t": "那幺远", "b": ["多幺好"],
                                           "channels": {"cn": "这幺做，不要幺蛾子"}}}))
            entry = zh.load_trans_cache(p)["k"]
            self.assertEqual(entry["t"], "那么远")
            self.assertEqual(entry["b"], ["多么好"])
            self.assertEqual(entry["channels"]["cn"], "这么做，不要幺蛾子")
            entry["t"] = "想要幺字的笔顺"
            zh.save_trans_cache(p, {"k": entry})
            self.assertEqual(zh.load_trans_cache(p)["k"], entry)
