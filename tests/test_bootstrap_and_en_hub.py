import json
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "brief_runner"))
from brief_enhancers import build_bootstrap_payload
from brief_seo import write_seo_static_bundle
from brief_tools import write_tools


class BootstrapAndBilingualSeoTests(unittest.TestCase):
    def test_bootstrap_payload_trims_events_and_preserves_every_channel(self):
        categories = ["finance", "ai_tech", "world", "crypto", "dev_sec"]
        events = [
            {
                "id": f"ev_{i}",
                "title": f"Story {i}",
                "category": categories[i % len(categories)],
                "source": "Reuters",
                "url": f"https://example.test/{i}",
            }
            for i in range(180)
        ]
        payload = {
            "date": "2026-12-15",
            "generated_at": "2026-12-15 10:00",
            "feeds_ok": 116,
            "feeds_total": 116,
            "feed_status": [{"name": "Reuters", "ok": True}] * 116,
            "market_ticker": [{"symbol": "NVDA", "price": 150.0}],
            "events": events,
        }
        lite = build_bootstrap_payload(payload, top_n=20, per_cat=3)
        self.assertTrue(lite["_partial"])
        self.assertEqual(lite["feed_status"], [])
        self.assertEqual(len(payload["events"]), 180)
        self.assertLess(len(lite["events"]), 40)
        self.assertGreaterEqual(len(lite["events"]), 20)
        cats_present = {e["category"] for e in lite["events"]}
        self.assertEqual(cats_present, set(categories))
        self.assertEqual(lite["market_ticker"], payload["market_ticker"])

    def test_en_root_hub_and_tools_language_toggle_generated(self):
        payload = {
            "date": "2026-12-15",
            "generated_at": "2026-12-15 10:00",
            "feeds_ok": 116,
            "feeds_total": 116,
            "market_ticker": [{"symbol": "NVDA", "label": "英伟达", "kind": "tech", "price": 150.0, "pct": 2.5}],
            "daily_digest": {"headline": "测试早报", "summary": "测试总览", "source": "deepseek"},
            "events": [
                {
                    "id": "ev_1",
                    "title": "Oracle beats revenue estimates",
                    "title_zh": "甲骨文营收超预期",
                    "category": "finance",
                    "source": "CNBC",
                    "url": "https://example.test/oracle",
                    "lang": "en",
                    "count": 2,
                }
            ],
        }
        with TemporaryDirectory() as tmp:
            app = Path(tmp)
            (app / "data" / "archive").mkdir(parents=True, exist_ok=True)
            write_seo_static_bundle(app, payload, arch_dir=app / "data" / "archive")
            en_index = (app / "en" / "index.html").read_text(encoding="utf-8")
            self.assertIn('<html lang="en">', en_index)
            self.assertIn('hreflang="zh-CN"', en_index)
            self.assertIn("Oracle beats revenue estimates", en_index)
            sitemap = (app / "sitemap.xml").read_text(encoding="utf-8")
            self.assertIn("/en/</loc>", sitemap)

            write_tools(app, "https://signal-brief-e8i.pages.dev")
            tools_html = (app / "tools" / "index.html").read_text(encoding="utf-8")
            self.assertIn('id="lang-switch"', tools_html)
            self.assertIn('href="?lang=en"', tools_html)


if __name__ == "__main__":
    unittest.main()
