"""Validate real generated maps, including subpath deployments, without a network."""
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

from brief_runner import check_sitemap as check
from brief_runner.brief_seo import write_seo_static_bundle

BASE = "https://example.test/reader"


class SitemapChecks(unittest.TestCase):
    def setUp(self):
        work = TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.app = Path(work.name)
        self.map = self.app / "sitemap.xml"
        self.home = self.app / "index.html"
        self.home.write_text(f'<link rel="canonical" href="{BASE}/">')
        (self.app / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: {BASE}/sitemap.xml\n")
        self.write_map(BASE + "/")

    def write_map(self, *urls):
        rows = "".join(f"<url><loc>{url}</loc></url>" for url in urls)
        self.map.write_text(f'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{rows}</urlset>')

    def test_generated_map_has_only_unique_html_canonicals(self):
        result = write_seo_static_bundle(self.app, {"date": "2026-12-30", "events": []}, site_url=BASE)
        self.assertEqual(check.validate(self.app, BASE), result["sitemap_urls"])
        root = ET.parse(self.map)
        self.assertFalse(root.findall(".//{*}lastmod"))
        locs = [e.text for e in root.findall(".//{*}loc")]
        self.assertIn(BASE + "/weekly/2026-W53.html", locs)
        self.assertNotIn(BASE + "/weekly/", locs)
        self.assertIn(BASE + "/daily/2026-12-30.html", locs)
        self.assertIn(BASE + "/builder/", locs)
        self.assertTrue(all(u.endswith(("/", ".html")) for u in locs))

    def test_invalid_locations_and_missing_page(self):
        self.assertEqual(check.validate(self.app, BASE), 1)
        for bad in (BASE + "/", BASE + "/rss.xml", BASE + "/missing/", BASE + "2/", BASE + "/../x/"):
            with self.subTest(bad=bad), self.assertRaises((ValueError, FileNotFoundError)):
                self.write_map(BASE + "/", bad)
                check.validate(self.app, BASE)

    def test_robots_and_canonical(self):
        for markup in ("", '<link rel="canonical" href="https://other.test/">',
                       self.home.read_text() + '<meta name="robots" content="noindex,follow">'):
            self.home.write_text(markup)
            with self.assertRaisesRegex(ValueError, "canonical"):
                check.validate(self.app, BASE)
        (self.app / "robots.txt").write_text("User-agent: *\nDisallow: /")
        with self.assertRaisesRegex(ValueError, "robots"):
            check.validate(self.app, BASE)

    @patch.object(check.time, "sleep")
    @patch.object(check, "urlopen")
    def test_live_requires_this_build_and_key(self, fetch, sleep):
        key = check.get_indexnow_key()
        (self.app / (key + ".txt")).write_text(key)
        def reply(url, timeout):
            data = (self.app / url.split("/")[-1]).read_bytes()
            response = BytesIO(data)
            response.geturl = lambda: url
            return response
        fetch.side_effect = lambda req, timeout: reply(req.full_url, timeout)
        check.verify_live(self.app, BASE)
        self.assertEqual(fetch.call_count, 2)
        for call in fetch.call_args_list:
            self.assertEqual(call.args[0].get_header("User-agent"), "SignalBrief-IndexNow/1.0")
        # The proxy can still serve a prior build after GitHub Pages reports success.
        fetch.side_effect = [OSError("not ready")] * 3 + [
            reply(BASE + "/sitemap.xml", 10), reply(BASE + "/" + key + ".txt", 10)]
        check.verify_live(self.app, BASE)
        self.assertEqual([c.args[0] for c in sleep.call_args_list], [5, 10, 15])
        sleep.reset_mock()
        fetch.side_effect = lambda url, timeout: reply(BASE + "/index.html", timeout)
        with self.assertRaisesRegex(ValueError, "redirected"):
            check.verify_live(self.app, BASE)
        self.assertEqual(sleep.call_count, 6)
        def stale(req, timeout):
            response = BytesIO(b"previous deployment")
            response.geturl = lambda: req.full_url
            return response
        fetch.side_effect = stale
        with self.assertRaisesRegex(ValueError, "content does not match"):
            check.verify_live(self.app, BASE)
        fetch.side_effect = check.HTTPError(BASE, 403, "Forbidden", {}, None)
        with self.assertRaisesRegex(ValueError, "HTTP 403"):
            check.verify_live(self.app, BASE)
