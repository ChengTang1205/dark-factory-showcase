"""Offline regressions for digest composition after the last translation pass."""

import json
import os
import sys
import time
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "brief_runner"))
import brief_enhancers as enhancers
import daily_brief as runner


EN = "Apple will launch new smart glasses and phones in September"
ZH = "苹果即将举行智能眼镜和手机发布会"
NATIVE = "独家报道：国产大模型发布新版"


class ChineseDigestTests(unittest.TestCase):
    def run_offline(self, *, translation=None, translate=True):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            feed = {"name": "Example News", "category": "gadgets"}
            cfg = root / "feeds.json"
            cfg.write_text(json.dumps({"feeds": [feed]}), encoding="utf-8")
            item = {
                "title": EN, "snippet": "", "text": EN, "source": feed["name"],
                "category": feed["category"], "url": "https://example.org/glasses",
                "id": "1", "feed_weight": 1.0, "published_ts": time.time(),
            }
            with (
                patch.dict(os.environ, {"DEEPSEEK_API_KEY": "", "GEMINI_API_KEY": ""}),
                patch.object(runner, "_fetch_one_feed", return_value=(feed["name"], "gadgets", [item], "", 0)),
                patch.object(runner, "fetch_market_ticker", return_value=[]),
                patch.object(runner, "_enrich_top_event_images"),
                patch.object(runner, "add_english_edition"),
                patch.object(runner, "render_brief_html", return_value=""),
                patch.object(runner, "_translate_texts_ct2_zh", return_value={0: translation} if translation else None),
                patch.object(runner, "_translate_chunk_zh", return_value={}),
            ):
                return runner.run_brief(
                    cfg, root / "brief.html", use_seen=False, translate=translate,
                    feed_cache_path=root / "feed.json", trans_cache_path=root / "translations.json",
                )

    def test_ct2_title_reaches_the_digest_channel_and_calendar(self):
        payload = self.run_offline(translation=ZH)
        digest = payload["daily_digest"]
        self.assertEqual(digest["source"], "rule-fallback")
        self.assertIn(ZH, digest["summary"])
        self.assertIn(ZH, digest["channels"]["gadgets"])
        row = next(row for row in payload["upcoming_calendar"] if row.get("event_id"))
        self.assertEqual(row["title"], ZH)
        self.assertEqual(row["event_id"], payload["events"][0]["id"])
        self.assertEqual(payload["events"][0]["title"], EN)

    def test_unavailable_engines_never_echo_english_in_chinese_brief(self):
        payload = self.run_offline()
        self.assertIn("暂不可用", payload["daily_digest"]["summary"])
        self.assertIn("暂不可用", payload["daily_digest"]["channels"]["gadgets"])
        self.assertFalse(any(row.get("event_id") for row in payload["upcoming_calendar"]))
        self.assertEqual(payload["events"][0]["title"], EN)

    def test_no_translation_keeps_original_forward_calendar(self):
        payload = self.run_offline(translate=False)
        self.assertEqual(payload["daily_digest"], {})
        self.assertEqual(payload["translate_engine"], "none")
        row = next(row for row in payload["upcoming_calendar"] if row.get("event_id"))
        self.assertTrue(row["title"].startswith("Apple will launch"))

    def test_fallback_uses_final_order_and_skips_untranslated_copy(self):
        events = [
            {"category": "ai_tech", "title": NATIVE},
            {"category": "ai_tech", "title": EN, "title_zh": EN},
            {"category": "ai_tech", "title": EN, "title_zh": ZH},
        ]
        previous = {"source": "rule-fallback", "summary": EN, "channels": {"ai_tech": EN}}
        digest = enhancers.finalize_chinese_digest(events, previous)
        for section in [digest["summary"], digest["channels"]["ai_tech"]]:
            self.assertNotIn("Apple", section)
            self.assertLess(section.index(NATIVE), section.index(ZH))

    def test_preserves_fresh_and_cached_editorial_copy(self):
        events = [{"category": "ai_tech", "title": NATIVE}, {"category": "gadgets", "title_zh": ZH}]
        for source in ["deepseek", "deepseek-cached", "gemini", "gemini-cached"]:
            editorial = {
                "source": source, "summary": "主编导读：新技术落地引发关注。",
                "headline": "科技产业动态", "themes": ["科技"], "channels": {"ai_tech": "主编频道导读"},
                "calendar": [{"date": "明日", "title": "科技发布会"}],
            }
            result = enhancers.finalize_chinese_digest(events, editorial)
            for key in ("source", "summary", "headline", "themes", "calendar"):
                self.assertEqual(result[key], editorial[key])
            self.assertEqual(result["channels"]["ai_tech"], "主编频道导读")
            self.assertIn(ZH, result["channels"]["gadgets"])
            self.assertNotIn("gadgets", editorial["channels"])


if __name__ == "__main__":
    unittest.main()
