"""Simplified 么 must survive Taiwan phrase conversion and cache replays."""
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "brief_runner"))
import brief_enhancers as zh
import chinese_text
import daily_brief as daily


class TaiwanVariants:
    """Mirror the relevant tw2sp stages even on runners without OpenCC."""
    def convert(self, text):
        return text.replace("么", "幺").replace("麼", "么").replace("長", "长")


class ChineseNormalizationTests(unittest.TestCase):
    def setUp(self):
        converter = patch.object(chinese_text, "_converter", side_effect=lambda mode: TaiwanVariants() if mode == "tw2sp" else None)
        converter.start()
        self.addCleanup(converter.stop)

    def test_mixed_scripts_repeat_and_legitimate_yao(self):
        expected = '“要么增长，要么出售” 什么、怎么、这么、那么、么么哒，幺妹、幺鸡、幺蛾子、幺幺零'
        converted = zh.trad_to_simp('「要么增長，要麼出售」 什麼、怎么、这么、那麼、么么哒，幺妹、幺鸡、幺蛾子、幺幺零')
        self.assertEqual(converted, expected)
        self.assertEqual(zh.trad_to_simp(converted), expected)
        self.assertEqual(zh.trad_to_simp("我想要幺妹帮忙"), "我想要幺妹帮忙")

    def test_built_in_fallback(self):
        with patch.object(chinese_text, "_converter", return_value=None):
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

class RealChineseTextTests(unittest.TestCase):
    def test_simplified_headlines_do_not_acquire_software_vocabulary(self):
        for original in [
            "核心 PCE 与新增就业，政策文件和法律程序",
            "程序员在 Linux 内核中查看后台进程、布尔值、串行端口和通信信道",
            "布林肯和谢尔盖·布林，人道通道，蚌埠、尼日利亚、厄瓜多尔、塔吉克斯坦",
            "效果显著，抬头看原著，著有名著，合著、土著与著作权",
            "华为昇腾与乾崑，毕昇、张钧甯、哪吒、乾清宫与乾县，积雪覆住路面",
            "巨额新增贷款，出行通道，建立档案，智慧屏，序列，文字，影片，模拟，整合",
            "么么哒、幺妹、幺蛾子、幺幺零，为什么要么进，要么退",
        ]:
            with self.subTest(original=original):
                self.assertEqual(zh.trad_to_simp(original), original)

    def test_rss_preserves_all_existing_ids_and_handles_short_titles(self):
        feed = {"name": "示例", "url": "https://example.com/rss", "lang": "zh"}
        xml = """<rss><channel>
        <item><title>程序员关注核心数据</title><link>https://example.com/核心</link>
        <description>程序员抬头看，变化显著。</description></item>
        <item><title>軟體</title><link>https://example.com/2</link>
        <description>「核心 PCE」與應用程式</description></item>
        <item><title>GPU</title><link>https://example.com/3</link>
        <description>這個季度公司的收入顯著增長。</description></item></channel></rss>"""
        with patch.object(daily.subprocess, "check_output", return_value=xml.encode()):
            _, _, rows, err, _ = daily._fetch_one_feed(feed, 3)
        self.assertFalse(err)
        self.assertEqual([row["title"] for row in rows], ["程序员关注核心数据","软件","GPU"])
        self.assertEqual(rows[0]["snippet"],"程序员抬头看，变化显著。")
        self.assertEqual(rows[1]["snippet"],"“核心 PCE”与应用程序")
        self.assertEqual(rows[2]["snippet"],"这个季度公司的收入显著增长。")
        self.assertEqual(rows[0]["url"],"https://example.com/核心")
        for row, raw in zip(rows, ("程序员关注核心数据", "軟體", "GPU")):
            old = zh._tw2sp(raw) if daily._is_mostly_chinese(raw) else raw
            value = f"示例|{row['url']}|{old}"
            self.assertEqual(row["id"], "art_"+hashlib.sha256(value.encode()).hexdigest()[:12])

    def test_mixed_script_and_source_boundaries(self):
        examples = [
            ("核心 PCE 顯著增長，程式設計師與程序员", "核心 PCE 显著增长，程序员与程序员"),
            ("「軟體、硬體、網路、伺服器與應用程式」", "“软件、硬件、网络、服务器与应用程序”"),
            ("這是什麼？要么開發，要麼出售", "这是什么？要么开发，要么出售"),
            ("隨著公司發展，原著與著作權", "随着公司发展，原著与著作权"),
            ("這份文件 https://example.org/資訊/軟體?name=舊版", "这份文件 https://example.org/資訊/軟體?name=舊版"),
        ]
        for original, expected in examples:
            with self.subTest(original=original):
                self.assertEqual(zh.trad_to_simp(original), expected)
                self.assertEqual(zh.trad_to_simp(expected), expected)

    def test_zhe_particle_and_authorship(self):
        for original, expected in [
            ("失眠怎麼辦？睡不著先起床。", "失眠怎么办？睡不着先起床。"),
            ("睡著了，用不著，看得著，聽不著", "睡着了，用不着，看得着，听不着"),
            ("隨著有關消息公布，影響顯著", "随着有关消息公布，影响显著"),
            ("著名作者著有原著，著作權歸屬", "著名作者著有原著，著作权归属"),
            ("卓著、显著、土著、合著、译著、编著、著书、著称", "卓著、显著、土著、合著、译著、编著、著书、著称"),
        ]:
            with self.subTest(original=original):
                self.assertEqual(zh.trad_to_simp(original), expected)
                self.assertEqual(zh.trad_to_simp(expected), expected)

    def test_opencc_integration_when_installed(self):
        try:
            from opencc import OpenCC
        except ImportError:
            self.skipTest("Optional OpenCC dependency")
        old = OpenCC("tw2sp")
        for raw, expected in [
            ("基金規模擬擴大", "基金规模拟扩大"),
            ("執行長期計畫、微軟體驗、軟體動物", "执行长期计划、微软体验、软体动物"),
            ("隨著轉型影響著市場，有著顯著增長", "随着转型影响着市场，有着显著增长"),
            ("企業執行長與執行教練", "企业首席执行官与执行教练"),
            ("華為昇騰與半導體產業，核心指標", "华为昇腾与半导体产业，核心指标"),
            ("這和原著有關，顯著增長意味著什麼？", "这和原著有关，显著增长意味着什么？"),
            ("核心 PCE 通膨，金融監管文件", "核心 PCE 通膨，金融监管文件"),
            ("喬治亞理工學院", "乔治亚理工学院"),
            ("程式設計師開發的應用程式", "程序员开发的应用程序"),
            ("AI 程序员、抬头、昇腾、原著、著名", "AI 程序员、抬头、昇腾、原著、著名"),
        ]:
            with self.subTest(raw=raw):
                display, identity = zh.feed_title_and_identity(raw)
                self.assertEqual(identity, old.convert(raw))
                self.assertEqual(display, expected)
                self.assertEqual(zh.trad_to_simp(display), display)

    def test_previous_cache_marker_and_ambiguous_words(self):
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder) / "cache.json"
            entry = {"ts": time.time(), "t":"内核 PCE 显着增长", "s":"布尔值、进程、内核、信道及仿真",
                     "i":"人道信道","b":["尼日尔利亚","进程员"], "themes":["擡头"],
                     "channels":{"core":"基金规仿真扩大"}, "items":[{"title":"华为升腾","url":"/进程员"}]}
            p.write_text(json.dumps({"__preserve_me_v1__":True, "key":entry}))
            saved = zh.load_trans_cache(p)["key"]
            self.assertEqual(saved["t"],"核心 PCE 显著增长")
            self.assertEqual(saved["s"],entry["s"])
            self.assertEqual(saved["i"],"人道通道")
            self.assertEqual(saved["b"],["尼日利亚","程序员"])
            self.assertEqual(saved["themes"],["抬头"])
            self.assertEqual(saved["channels"],{"core":"基金规模拟扩大"})
            self.assertEqual(saved["items"],[{"title":"华为昇腾","url":"/进程员"}])
            zh.save_trans_cache(p, {"key":entry})
            self.assertEqual(zh.load_trans_cache(p), {"key":entry})
