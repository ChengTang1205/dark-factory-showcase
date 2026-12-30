"""Offline checks for deployment notifications. No real IndexNow requests."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from brief_runner import ping_indexnow as ping


SITE = "https://news.example/reader"


class IncrementalIndexNowTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "dist"
        self.root.mkdir()
        self.sitemap = self.root / "sitemap.xml"
        self.state = Path(temp.name) / "cache" / "index.json"
        self.args = ["--site-url", SITE, "--sitemap", str(self.sitemap), "--state", str(self.state), "--strict"]
        submit = patch.object(ping, "submit_indexnow", return_value=(200, ""))
        self.submit = submit.start()
        self.addCleanup(submit.stop)
        quiet = patch("builtins.print")
        quiet.start()
        self.addCleanup(quiet.stop)

    def write(self, path, body="<h1>Live news</h1>"):
        file = self.root / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(body, encoding="utf-8")

    def map(self, *paths):
        entries = "".join(f"<url><loc>{SITE}/{path}</loc></url>" for path in paths)
        self.sitemap.write_text(f'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{entries}</urlset>')

    def batches(self):
        return [c.args[2] for c in self.submit.call_args_list]

    def test_unchanged_build_and_render_clocks_do_not_repeat(self):
        self.map("", "topic/news", "daily/old.html", "en/live/index.html", "llms.txt")
        self.write("index.html")
        self.write("en/live/index.html")
        self.write("daily/old.html")
        self.write("llms.txt", "Last Updated: 2026-12-30 10:00")
        self.write("topic/news.html", "<div>更新于 2026-12-30 10:00</div> <a href='a'>News</a><script>v1</script>")
        self.write("data/latest-top.json", '{"generated_ts":1,"events":[{"title":"Launch"}]}')
        self.assertEqual(ping.main(self.args), 0)
        self.assertEqual(len(self.batches()[0]), 5)
        prior = self.state.read_bytes()
        self.submit.reset_mock()
        self.write("topic/news.html", "<div>更新于 2027-01-01 11:00</div> <a href='a'>News</a><script>v2</script>")
        self.write("llms.txt", "Last Updated: 2027-01-01 11:00")
        self.write("data/latest-top.json", '{"generated_ts":2,"events":[{"title":"Launch"}]}')
        self.assertEqual(ping.main(self.args), 0)
        self.submit.assert_not_called()
        self.assertEqual(self.state.read_bytes(), prior)
        self.write("data/latest-top.json", '{"generated_ts":3,"events":[{"title":"Launch canceled"}]}')
        self.write("topic/news.html", "<div>更新于 2027-01-01 11:05</div> <a href='b'>News</a>")
        self.assertEqual(ping.main(self.args), 0)
        self.assertEqual(self.batches(), [[SITE + "/", SITE + "/topic/news", SITE + "/en/live/index.html"]])

    def test_added_changed_removed_and_omitted_but_still_live(self):
        self.map("tools/", "a", "b")
        for name in ("tools/index.html", "a.html", "b.html"):
            self.write(name)
        self.assertEqual(ping.main(self.args), 0)
        self.submit.reset_mock()
        self.map("tools/", "new/")
        self.write("tools/index.html", "<h1>Changes</h1>")
        self.write("new/index.html")
        (self.root / "a.html").unlink()
        self.submit.return_value = (429, "slow down")
        prior = self.state.read_bytes()
        self.assertEqual(ping.main(self.args), 1)
        self.assertEqual(self.batches(), [[SITE + "/new/", SITE + "/a", SITE + "/tools/"]])
        self.assertEqual(self.state.read_bytes(), prior)
        self.submit.return_value = (202, "")
        self.assertEqual(ping.main(self.args), 0)
        self.assertEqual(self.batches()[0], self.batches()[1])
        self.assertNotIn(SITE + "/a", json.loads(self.state.read_text())["pages"])
        self.submit.reset_mock()
        self.assertEqual(ping.main(self.args), 0)
        self.submit.assert_not_called()

    def test_only_unconfirmed_batches_retry_after_partial_failure(self):
        paths = [f"stories/{n}/" for n in range(610)]
        self.map(*paths)
        for path in paths:
            self.write(path + "index.html")
        self.submit.side_effect = [(200, ""), (503, "try later")]
        self.assertEqual(ping.main(self.args), 1)
        self.assertEqual([len(batch) for batch in self.batches()], [300, 300])
        self.assertEqual(len(json.loads(self.state.read_text())["pages"]), 300)
        self.submit.reset_mock(side_effect=True)
        self.assertEqual(ping.main(self.args), 0)
        self.assertEqual([len(batch) for batch in self.batches()], [300, 10])
        self.assertEqual(sum(self.batches(), []), [SITE + "/" + p for p in paths[300:]])
        self.assertEqual(len(json.loads(self.state.read_text())["pages"]), 610)

    def test_bad_input_cannot_wipe_accepted_pages(self):
        self.write("index.html")
        self.map("")
        self.assertEqual(ping.main(self.args), 0)
        prior = self.state.read_bytes()
        self.submit.reset_mock()
        (self.root / "index.html").unlink()
        for bad in ("<html/>", "<urlset>", "<urlset/>", "<urlset><url/></urlset>",
                    "<urlset><url><loc>https://elsewhere.example/</loc></url></urlset>"):
            self.sitemap.write_text(bad)
            self.assertEqual(ping.main(self.args), 1)
        self.map("missing/")
        self.assertEqual(ping.main(self.args), 1)
        self.assertEqual(self.state.read_bytes(), prior)
        self.submit.assert_not_called()

    def test_dedup_scope_and_dry_run(self):
        self.write("index.html")
        paths = [SITE + "/", SITE + "/", SITE + "/rss.xml", SITE + "/%2e%2e/example", SITE + "/%2Fetc",
                 "https://news.example/other/", "https://news.example.evil.org/reader/"]
        self.sitemap.write_text("<urlset>" + "".join(f"<url><loc>{url}</loc></url>" for url in paths) + "</urlset>")
        self.assertEqual(ping.extract_sitemap_urls(str(self.sitemap), SITE), [SITE + "/"])
        self.assertEqual(ping.main(self.args + ["--dry-run"]), 0)
        self.assertFalse(self.state.exists())
        self.submit.assert_not_called()

    def test_decline_public_state_file(self):
        self.map("")
        self.write("index.html")
        unsafe = self.root / ".state" / "accepted.json"
        self.assertEqual(ping.main(self.args + ["--state", str(unsafe)]), 1)
        self.assertFalse(unsafe.exists())
        self.submit.assert_not_called()

    def test_changing_home_page_does_not_starve_later_urls_on_repeated_429(self):
        self.map("", "news", "tools")
        args = self.args + ["--limit", "1"]
        for file in ("index.html", "news.html", "tools.html"):
            self.write(file)
        self.assertEqual(ping.main(args), 0)
        self.write("news.html", "New story")
        self.write("tools.html", "Improved tool")
        for i, expected in enumerate(("", "news", "tools")):
            self.write("index.html", f"Always changing {i}")
            self.submit.reset_mock()
            self.submit.side_effect = [(200, ""), (429, "slow down")]
            self.assertEqual(ping.main(args), 1)
            self.assertEqual(self.batches()[0], [SITE + "/" + expected])

    def test_foreign_state_is_not_sent_to_this_site(self):
        self.write("index.html")
        self.map("")
        self.state.parent.mkdir()
        self.state.write_text(json.dumps({"site": SITE, "pages": {"https://other.example/": "x"}}))
        self.assertEqual(ping.main(self.args), 1)
        self.submit.assert_not_called()


if __name__ == "__main__":
    unittest.main()
