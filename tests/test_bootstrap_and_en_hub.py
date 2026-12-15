import json
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "brief_runner"))
from brief_enhancers import build_bootstrap_payload
from brief_seo import write_seo_static_bundle
from brief_tools import COMPARE, write_tools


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
            llms = (app / "llms.txt").read_text(encoding="utf-8")
            self.assertIn("/compare/nvda-vs-amd/", llms)
            self.assertIn("/tools/", llms)
            self.assertIn("/en/", llms)

            write_tools(app, "https://signal-brief-e8i.pages.dev")
            tools_html = (app / "tools" / "index.html").read_text(encoding="utf-8")
            self.assertIn('id="lang-switch"', tools_html)
            self.assertIn('href="?lang=en"', tools_html)
            self.assertIn('application/ld+json', tools_html)
            self.assertIn('"BreadcrumbList"', tools_html)

    def test_sw_caches_latest_top_and_podcast_avoids_dead_daily_links(self):
        import xml.etree.ElementTree as ET
        import brief_enhancers as enhancers

        self.assertIn("latest-top.json", enhancers._PWA_SW_JS)
        with TemporaryDirectory() as tmp:
            app = Path(tmp)
            pdir = app / enhancers._PODCAST_DIR
            pdir.mkdir(parents=True, exist_ok=True)
            daily = app / "daily"
            daily.mkdir(parents=True, exist_ok=True)
            (daily / "index.html").write_text("<!doctype html><title>Archive</title>", encoding="utf-8")
            (daily / "2026-12-15.html").write_text("<!doctype html><title>12-15</title>", encoding="utf-8")
            for dt in ("2026-12-10", "2026-12-15"):
                mp3 = pdir / f"{dt}-{'a'*64}.mp3"
                mp3.write_bytes(b"ID3" + b"\x00" * 2048)
                item = enhancers._episode_item(
                    {"date": dt, "generated_ts": 1797300000, "daily_digest": {"headline": f"期 {dt}"}, "events": []},
                    "https://signal-brief-e8i.pages.dev",
                    mp3.name,
                    mp3.stat().st_size,
                    "双人",
                )
                (pdir / f"{dt}.xml").write_text(ET.tostring(item, encoding="unicode"), encoding="utf-8")
            enhancers.write_podcast_xml(app / "podcast.xml", {"feeds_total": 116}, "https://signal-brief-e8i.pages.dev/")
            links = {
                el.findtext("guid"): el.findtext("link")
                for el in ET.parse(app / "podcast.xml").findall("./channel/item")
            }
            self.assertEqual(links["signal-brief-daily-2026-12-15"], "https://signal-brief-e8i.pages.dev/daily/2026-12-15.html")
            self.assertEqual(links["signal-brief-daily-2026-12-10"], "https://signal-brief-e8i.pages.dev/daily/")

    def test_write_tools_generates_20_compare_pages_with_og_cards_and_rotated_peers(self):
        self.assertEqual(len(COMPARE), 20)
        for required_slug in (
            "nvda-vs-amd",
            "aapl-vs-msft",
            "spy-vs-qqq",
            "tsla-vs-byd",
            "btc-vs-gold",
            "0700-hk-vs-pdd",
            "600519-ss-vs-300750-sz",
            "gspc-vs-hsi",
        ):
            self.assertIn(required_slug, COMPARE)

        with TemporaryDirectory() as tmp:
            app = Path(tmp)
            urls = write_tools(app, "https://signal-brief-e8i.pages.dev")
            compare_urls = [u for u in urls if "/compare/" in u]
            self.assertEqual(len(compare_urls), 20)

            tools_html = (app / "tools" / "index.html").read_text(encoding="utf-8")
            self.assertEqual(tools_html.count("/compare/"), 20)

            for slug in COMPARE:
                html_path = app / "compare" / slug / "index.html"
                png_path = app / "compare" / slug / "card.png"
                self.assertTrue(html_path.exists(), f"missing {html_path}")
                self.assertTrue(png_path.exists() and png_path.stat().st_size > 1000, f"missing/empty {png_path}")
                html = html_path.read_text(encoding="utf-8")
                self.assertIn(f"https://signal-brief-e8i.pages.dev/compare/{slug}/", html)
                self.assertEqual(html.count('href="../../compare/'), 10)
                self.assertIn('"@type": "FAQPage"', html)
                self.assertIn('"@type": "WebApplication"', html)


if __name__ == "__main__":
    unittest.main()
