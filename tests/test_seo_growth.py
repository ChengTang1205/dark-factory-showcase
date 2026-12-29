import json
import os
from unittest.mock import patch
import struct
import sys
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "brief_runner"))
from brief_seo import ENTITY_SEO_META, _render_en_hub_page, _asset_news_sections, _match_asset_events, write_seo_static_bundle
from ping_indexnow import extract_sitemap_urls
from brief_tools import write_tools
from site_config import service_urls, inject_page_services


class SeoGrowthTests(unittest.TestCase):
    def test_real_story_links_on_archives_preserve_originals_and_subpaths(self):
        with TemporaryDirectory() as tmp:
            app = Path(tmp)
            payload = self._sample_payload()
            first, other = payload["events"]
            first["others"] = [dict(source="报道", title="英伟达发布新一代 AI 推理集群",
                                    title_en="NVIDIA launches AI inference cluster",
                                    url="https://example.test/more", lang="zh")]
            site = "https://example.test/demo"
            write_seo_static_bundle(app, payload, site_url=site)
            self.assertNotIn("_coverage", first)
            for path in ["daily/2026-12-11.html", "en/daily/2026-12-11.html", "topic/ai_tech.html",
                         "asset/nvda.html", "en/asset/nvda.html", "weekly/index.html", "entity/nvidia.html"]:
                page = (app / path).read_text()
                self.assertIn(f'href="{first["url"]}"', page)
                self.assertIn(f'data-story-link href="../{first["event_path"]}"', page)
                self.assertEqual(page.count("coverage_view_archive"), 1)
                self.assertEqual(page.count("coverage_open_archive"), 1)
                if "asset/" not in path:
                    for prop in ("title", "description", "image"):
                        value = page.split(f'property="og:{prop}" content="')[1].split('"')[0]
                        self.assertTrue(value)
                        self.assertIn(f'name="twitter:{prop}" content="{value}"', page)
            self.assertNotIn("data-story-link", (app / "topic/finance.html").read_text())
            # A stale but plausible path from another event cannot grant a link.
            other["event_path"] = first["event_path"]
            other["event_path_en"] = first["event_path_en"]
            (app / first["event_path_en"] / "index.html").unlink()
            write_seo_static_bundle(app, payload, site_url=site, story_urls=[])
            for path in ["daily/2026-12-11.html", "en/daily/2026-12-11.html", "topic/ai_tech.html", "topic/finance.html"]:
                self.assertNotIn("data-story-link", (app / path).read_text())

    def test_frozen_headlines_stay_intact_when_a_story_becomes_available(self):
        with TemporaryDirectory() as tmp:
            app = Path(tmp)
            payload = self._sample_payload()
            site = "https://example.test/demo"
            write_seo_static_bundle(app, payload, site_url=site)
            first = payload["events"][0]
            frozen = app / "daily/2026-12-11.html"
            prior = frozen.read_text()
            first["others"] = [dict(source="报道", title="英伟达发布新一代 AI 推理集群",
                                    url="https://example.test/more", lang="zh")]
            payload["daily_digest"]["headline"] = "Do not overwrite this edition"
            with patch.dict(os.environ, {"SIGNAL_BRIEF_FREEZE_DAILY_ARCHIVE": "1"}):
                for _ in range(2):
                    write_seo_static_bundle(app, payload, site_url=site)
                    page = frozen.read_text()
                    self.assertNotIn("Do not overwrite", page)
                    self.assertIn(first["title_zh"], page)
                    self.assertIn(first["url"], page)
                    self.assertEqual(page.count('data-story-link href='), 1)
                    self.assertEqual(page.count("coverage_view_archive"), 1)
                    self.assertEqual(page.split("<main>")[0], prior.split("<main>")[0])

    def test_english_hub_links_tour_and_matches_english_attribution(self):
        events = [
            {"title": "只有中文", "source": "中文媒体", "url": "https://example.org/a"},
            {"title_en": "Translated story", "source": "中文媒体", "url": "https://example.org/b"},
            {"title": "中文报道", "preferred_en": {"title": "English coverage", "source": "英文源",
                                                 "source_en": "A press agency", "url": "https://example.org/c"}},
        ]
        html = _render_en_hub_page({"events": events}, "2026-12-01", "https://example.org/demo")
        self.assertIn('href="./tour/"', html)
        self.assertNotIn("只有中文", html)
        self.assertNotIn("中文媒体", html)
        self.assertIn("Translated story", html)
        self.assertIn("A press agency", html)
        self.assertIn('href="https://example.org/c"', html)

    def _sample_payload(self, date_str: str = "2026-12-11") -> dict:
        return {
            "date": date_str,
            "generated_at": f"{date_str} 08:30",
            "feeds_ok": 116,
            "feeds_total": 116,
            "daily_digest": {
                "headline": "美联储释放政策信号，英伟达与中港科技股波动加剧",
                "summary": "全球央行与 AI 算力主线共振。",
            },
            "risk_pulse": {"score": 72, "level": "caution"},
            "market_ticker": [
                {"symbol": "^GSPC", "label": "标普500", "kind": "index", "price": 7046.6, "pct": -1.25, "decimals": 1, "q": "美股", "spark": [7100, 7090, 7060, 7046.6]},
                {"symbol": "NVDA", "label": "英伟达", "kind": "tech", "price": 125.57, "pct": 2.45, "decimals": 2, "q": "英伟达", "spark": [122.1, 123.4, 124.8, 125.57]},
                {"symbol": "0700.HK", "label": "腾讯控股", "kind": "cn_hk", "price": 418.2, "pct": 1.12, "decimals": 2, "q": "腾讯", "spark": [412, 415, 416, 418.2]},
                {"symbol": "BTC-USD", "label": "比特币", "kind": "crypto", "price": 98200.0, "pct": -0.84, "decimals": 1, "q": "比特币", "spark": [99100, 98700, 98400, 98200]},
            ],
            "events": [
                {
                    "id": "ev-nvda-1",
                    "title": "NVIDIA launches next-gen AI inference cluster for global clouds",
                    "title_zh": "英伟达发布新一代全球云端 AI 推理集群",
                    "snippet": "NVIDIA detailed major inference throughput gains across enterprise deployments.",
                    "category": "ai_tech",
                    "source": "CNBC",
                    "lang": "en",
                    "url": "https://example.test/nvda-1",
                    "published_ts": 1796970000,
                    "count": 3,
                    "unique_sources": 3,
                    "signal_score": 92.5,
                    "sentiment": "bullish",
                    "entities": ["英伟达", "AI芯片", "AI大模型"],
                },
                {
                    "id": "ev-fed-1",
                    "title": "Fed officials signal patience on rate path amid sticky inflation",
                    "title_zh": "美联储官员释放利率路径保持耐心信号",
                    "snippet": "Federal Reserve policymakers highlighted persistent services inflation.",
                    "category": "finance",
                    "source": "WSJ",
                    "lang": "en",
                    "url": "https://example.test/fed-1",
                    "published_ts": 1796965000,
                    "count": 2,
                    "unique_sources": 2,
                    "signal_score": 88.0,
                    "sentiment": "risk",
                    "entities": ["美联储", "美股", "通胀CPI"],
                },
            ],
        }

    @patch.dict(os.environ, {}, clear=True)
    def test_tools_and_analytics_are_isolated_on_project_pages(self):
        site = "https://example.github.io/design-news"
        with TemporaryDirectory() as temp:
            root = Path(temp)
            write_tools(root, site)
            inject_page_services(root, service_urls(site))
            compare = root / "tools/stock-compare/index.html"
            self.assertNotIn('id="compare"', compare.read_text())
            self.assertNotIn("workers.dev", compare.read_text())
            self.assertFalse(any(service_urls(site).values()))
            os.environ.update(SIGNAL_QUOTES_BASE="https://quote.example/",
                              SIGNAL_PULSE_URL="https://report.example/pulse")
            write_tools(root, site)
            inject_page_services(root, service_urls(site))
            self.assertIn('action="../../"', compare.read_text())
            self.assertIn('src="../../pulse.js" data-endpoint="https://report.example/pulse"', compare.read_text())
            self.assertIn('window.SIGNAL_QUOTES_BASE="https://quote.example"', (root / "tools/dca-calculator/index.html").read_text())
            os.environ["SIGNAL_QUOTES_BASE"] = 'https://example.org/"><script>'
            with self.assertRaises(ValueError):
                service_urls(site)

    def test_direct_coverage_is_never_padded_with_sector_stories(self):
        aapl = {"symbol": "AAPL", "label": "苹果", "kind": "tech"}
        stories = [{"title": "Apple 发布新产品", "category": "ai_tech"}]
        stories.extend({"title": f"其他科技新闻 {n}", "title_en": f"Other tech news {n}", "category": "ai_tech"} for n in range(13))
        direct, context = _match_asset_events(aapl, stories)
        self.assertEqual(direct, stories[:1])
        self.assertEqual(context, stories[1:5])
        for english, marker in [(False, "板块背景"), (True, "Related sector news")]:
            html = _asset_news_sections(aapl, stories, "Apple", english=english)
            headlines, background = html.split(marker)
            self.assertEqual(headlines.count("<article"), 1)
            self.assertIn("Other tech news" if english else "其他科技新闻", background)

    def test_english_editions_use_translated_headlines_and_keep_source_links(self):
        from brief_seo import _render_daily_page_en, _render_asset_page_en
        story = dict(title="英伟达发布新产品", title_en="NVIDIA launches a new product",
                     source="中文科技", source_en="Tech Today", snippet="测试", snippet_en="Launch details",
                     category="ai_tech", url="https://example.org/zh", lang="zh")
        native = dict(title="NVIDIA adds new features", title_zh="英伟达发布新功能",
                      source="English News", category="ai_tech", lang="en")
        old = dict(title="英伟达旧闻", lang="zh", source="中文媒体", url="https://example.org/old")
        payload = dict(events=[story, native, old], date="2026-12-14")
        site = "https://example.org"
        daily = _render_daily_page_en(payload, [], site)
        self.assertIn("<h1>NVIDIA launches a new product</h1>", daily)
        stock = _render_asset_page_en({"symbol": "NVDA", "kind": "tech"}, payload, [], site)
        for page in [daily, stock]:
            self.assertIn("NVIDIA launches a new product", page)
            self.assertIn("Tech Today", page)
            self.assertIn("Launch details", page)
            self.assertIn("NVIDIA adds new features", page)
            self.assertIn("https://example.org/zh", page)
            self.assertIn("https://example.org/old", page)
            self.assertNotRegex(page, "[一-龥]")

    def test_direct_coverage_uses_full_words_and_specific_names(self):
        for symbol, unrelated, related in [
            ("SI=F", "GB wins cross country silver", "Silver futures rise"),
            ("GC=F", "Goldman Sachs 新研究揭示黄金秒数", "黄金期货上涨"),
            ("BZ=F", "Brentford 布伦特福德击败富勒姆", "Brent crude drops"),
            ("META", "Google checks metadata", "Meta推出新设备"),
            ("ETH-USD", "A new method for weather forecasting", "鲸鱼买入ETH"),
            ("SOL-USD", "Solar power surges", "Solana 开发者大会"),
            ("MSTR", "Bitcoin trading strategy", "MicroStrategy buys Bitcoin"),
            ("^GSPC", "美股收盘，道指涨幅扩大", "标普500指数上涨"),
        ]:
            with self.subTest(symbol=symbol):
                asset = {"symbol": symbol, "q": "美股"}
                direct, _ = _match_asset_events(asset, [{"title": unrelated}, {"title": related}])
                self.assertEqual([e["title"] for e in direct], [related])

    def test_permanent_daily_archive_en_hreflang_og_entities_and_blog(self):
        with TemporaryDirectory() as tmp:
            app_dir = Path(tmp) / "app"
            arch_dir = app_dir / "data" / "archive"
            arch_dir.mkdir(parents=True, exist_ok=True)
            # Pre-seed an old 30-day-old daily HTML that is no longer in JSON archive
            old_daily = app_dir / "daily" / "2026-11-01.html"
            old_daily.parent.mkdir(parents=True, exist_ok=True)
            old_daily.write_text("<html><body>Old edition</body></html>", encoding="utf-8")

            # Seed yesterday's JSON archive to test multi-day entity timeline
            yest = self._sample_payload("2026-12-10")
            yest["events"][0]["id"] = "ev-nvda-0"
            yest["events"][0]["url"] = "https://example.test/nvda-0"
            (arch_dir / "2026-12-10.json").write_text(json.dumps(yest, ensure_ascii=False), encoding="utf-8")

            site = "https://signal-brief-e8i.pages.dev"
            res = write_seo_static_bundle(app_dir, self._sample_payload("2026-12-11"), site_url=site, arch_dir=arch_dir)

            # 1. Permanent daily archive preserved (old 2026-11-01.html NOT deleted!)
            self.assertTrue(old_daily.exists())
            self.assertEqual(res["daily_pages"], 3)
            daily_idx = (app_dir / "daily" / "index.html").read_text(encoding="utf-8")
            self.assertIn("2026-11-01", daily_idx)
            self.assertIn("2026-12-11", daily_idx)

            # 2. Bilingual EN asset + daily pages with bidirectional hreflang
            zh_nvda = (app_dir / "asset" / "nvda.html").read_text(encoding="utf-8")
            en_nvda = (app_dir / "en" / "asset" / "nvda.html").read_text(encoding="utf-8")
            self.assertIn('hreflang="en" href="https://signal-brief-e8i.pages.dev/en/asset/nvda.html"', zh_nvda)
            self.assertIn('hreflang="zh-CN" href="https://signal-brief-e8i.pages.dev/asset/nvda.html"', en_nvda)
            self.assertIn("/og/asset/nvda.png", zh_nvda)
            self.assertIn("/og/asset/nvda.png", en_nvda)
            self.assertTrue((app_dir / "en" / "daily" / "2026-12-11.html").exists())

            for index in ("asset/index.html", "en/asset/index.html"):
                directory = (app_dir / index).read_text(encoding="utf-8")
                self.assertIn('id="assetFilter"', directory)
                self.assertIn('data-search="NVDA 英伟达 NVIDIA', directory)
            self.assertIn("加入候补名单", zh_nvda)
            self.assertNotIn("准点送达", zh_nvda)
            self.assertIn("../rss-ai_tech.xml", zh_nvda)
            self.assertIn("../podcast.xml", zh_nvda)

            # 3. Dedicated 1200x630 PNG OG images valid
            for png_p in [app_dir / "og" / "asset" / "nvda.png", app_dir / "og" / "daily" / "2026-12-11.png"]:
                raw = png_p.read_bytes()
                self.assertTrue(raw.startswith(b"\x89PNG\r\n\x1a\n"))
                w, h = struct.unpack(">II", raw[16:24])
                self.assertEqual((w, h), (1200, 630))

            # 4. 30 Hot Entity timeline pages span both days
            self.assertEqual(res["entity_pages"], len(ENTITY_SEO_META))
            nvda_ent = (app_dir / "entity" / "nvidia.html").read_text(encoding="utf-8")
            self.assertIn("2026-12-11", nvda_ent)
            self.assertIn("2026-12-10", nvda_ent)
            self.assertTrue((app_dir / "entity" / "fed.html").exists())
            self.assertTrue((app_dir / "entity" / "index.html").exists())

            # 5. Bilingual blog pages with hreflang
            self.assertEqual(res["blog_pages"], 3)
            blog_zh = (app_dir / "blog" / "zero-cost-serverless-finance-terminal-zh.html").read_text(encoding="utf-8")
            blog_en = (app_dir / "blog" / "zero-cost-serverless-finance-terminal-en.html").read_text(encoding="utf-8")
            self.assertIn("hreflang=\"en\"", blog_zh)
            self.assertIn("hreflang=\"zh-CN\"", blog_en)

            # 6. Sitemap valid XML & contains permanent old daily + EN + entity + blog URLs
            sm_path = app_dir / "sitemap.xml"
            tree = ET.parse(sm_path)
            locs = {el.text for el in tree.getroot().iter() if el.tag.endswith("loc")}
            self.assertIn(f"{site}/daily/2026-11-01.html", locs)
            self.assertIn(f"{site}/en/asset/nvda.html", locs)
            self.assertIn(f"{site}/entity/fed.html", locs)
            self.assertIn(f"{site}/blog/zero-cost-serverless-finance-terminal-en.html", locs)
            for path in ("builder", "lab/dedup", "en/tour", "tools", "tools/compound-interest",
                         "tools/dca-calculator", "tools/stock-compare", "compare/qqq-vs-voo",
                         "compare/nvda-vs-tsm", "compare/nvda-vs-tsm-vs-avgo", "compare/0700-hk-vs-9988-hk"):
                self.assertIn(f"{site}/{path}/", locs)
                self.assertTrue((app_dir / path / "index.html").is_file())
            inow_urls = extract_sitemap_urls(str(sm_path), site)
            self.assertGreater(len(inow_urls), 50)
            for prefix in ("", "en/"):
                for case in ("revenue", "models", "markets", "merger"):
                    self.assertIn(f"{site}/{prefix}lab/dedup/{case}/", inow_urls)


if __name__ == "__main__":
    unittest.main()
