"""Regression checks on the actual public build, including subdirectory hosting."""
import json
from html.parser import HTMLParser
from pathlib import Path
import sys
import tempfile
import unittest
from urllib.parse import urljoin
import xml.etree.ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "brief_runner"))
from brief_project import english_reader
from brief_seo import write_seo_static_bundle
from site_config import inject_page_services

BASE = "https://example.test/my-site"


class Links(HTMLParser):
    def __init__(self, text):
        super().__init__()
        self.tags = []
        self.feed(text)

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))

    def read(self, tag_name, **values):
        return [attrs for tag, attrs in self.tags if tag == tag_name
                and all(attrs.get(k) == v for k, v in values.items())]


class ProjectPages(unittest.TestCase):
    def test_live_head_and_bilingual_reader(self):
        src = (Path(__file__).parent.parent / "brief_runner/flagship_index.html").read_text(encoding="utf-8")
        page = english_reader(src.replace("__SITE_BASE_URL__", BASE), BASE)
        dom = Links(page)
        self.assertEqual(dom.read("html")[0]["lang"], "en")
        self.assertEqual(dom.read("link", rel="canonical")[0]["href"], BASE + "/en/live/")
        self.assertEqual(urljoin(BASE + "/en/live/", dom.read("base")[0]["href"]), BASE + "/")
        for name in ("title", "description", "image"):
            val = dom.read("meta", property="og:" + name)[0]["content"]
            self.assertEqual(val, dom.read("meta", name="twitter:" + name)[0]["content"])
            self.assertNotRegex(val, r"[\u4e00-\u9fff]")
        ld = json.loads(page.split('type="application/ld+json">')[1].split("</script>")[0])
        self.assertEqual(ld["url"], BASE + "/en/live/")
        self.assertEqual(len(dom.read("script", src="./pulse.js")), 1)
        self.assertEqual(len(dom.read("button", id="uiLangBtn")), 1)

    def test_project_and_growth_links_in_bundle(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = Path(tmp)
            (app / "data/archive").mkdir(parents=True)
            (app / "en/live").mkdir(parents=True)
            (app / "en/live/index.html").write_text("<head></head>")
            write_seo_static_bundle(app, {"date": "2026-12-16", "feeds_total": 43,
                                         "events": [], "market_ticker": []},
                                    site_url=BASE, arch_dir=app / "data/archive")
            inject_page_services(app, {"PULSE_URL": "https://example.test/pulse", "QUOTES_BASE": ""})
            urls = [it.text for it in ET.parse(app / "sitemap.xml").findall(".//{*}loc")]
            self.assertEqual(urls.count(BASE + "/en/live/"), 1)
            for prefix in ("", "en/"):
                for slug in ("lab/play/", "open-source/", "guides/", "guides/research/",
                             "guides/dedup/", "guides/actions/"):
                    path = prefix + slug
                    self.assertEqual(urls.count(BASE + "/" + path), 1, path)
                    source = (app / path / "index.html").read_text(encoding="utf-8")
                    dom = Links(source)
                    self.assertEqual(len(dom.read("script", **{"data-endpoint": "https://example.test/pulse"})), 1)
                    for a in dom.read("a"):
                        if "data-star-context" in a:
                            self.assertEqual(a["data-github-target"], "github_" + a["data-star-context"])
                    if slug == "open-source/":
                        self.assertIn("43", source)
                        for local in ("lab/play/?mode=own", "guides/actions/", "guides/dedup/", "guides/research/"):
                            self.assertIn(BASE + "/" + prefix + local, [
                                urljoin(BASE + "/" + path, a["href"]) for a in dom.read("a")])
            for card in ("live-en", "open-source"):
                self.assertEqual((app / "og" / (card + ".png")).read_bytes()[:4], b"\x89PNG")
