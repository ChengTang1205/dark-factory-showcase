"""Offline coverage of the publication gates and local quality retries."""

import io
import json
import os
from contextlib import ExitStack, redirect_stdout
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import textwrap
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from brief_runner import check_publication as checks, english_edition as en


class PublicationTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.home = b'<html><script src="data/latest.json"></script></html>'
        self.feed = b'<rss><channel><title>Brief</title><item><title>Story</title></item></channel></rss>'
        (self.root / "index.html").write_bytes(self.home)
        (self.root / "rss.xml").write_bytes(self.feed)
        (self.root / "data").mkdir()
        self.digest = checks.feed_hash(self.feed)
        self.output = self.root / "output"
        self.summary = self.root / "summary"
        stack = ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(patch.dict(os.environ, {"GITHUB_OUTPUT": str(self.output),
                                                  "GITHUB_STEP_SUMMARY": str(self.summary),
                                                  "GEMINI_API_KEY": ""}))
        stack.enter_context(redirect_stdout(io.StringIO()))
        self.workflow = (Path(__file__).resolve().parents[1] / ".github/workflows/update-brief.yml").read_text()

    def edition(self, n, fail):
        payload = {"events": [{"id": "ev_art_1234567890ab"}] * n,
                   "english_edition": {"missing_headlines": fail, "missing_details": [
                       {"index": 0, "reason": "untranslated"}, {"index": 1, "reason": "::secret"}]}}
        payload["events"][1] = {"id": "[click](https://unsafe.invalid/)", "title": "::error::bad"}
        (self.root / "data/latest.json").write_text(json.dumps(payload))

    def test_missing_headline_gate_is_unchanged_and_reports_safe_identifiers(self):
        self.edition(579, 12)
        with self.assertRaisesRegex(ValueError, "previous deployment"):
            checks.preflight(self.root)
        log = self.summary.read_text()
        self.assertIn("ev_art_1234567890ab", log)
        self.assertIn("untranslated", log)
        for unsafe in ("::secret", "unsafe.invalid", "::error::"):
            self.assertNotIn(unsafe, log)
        self.assertFalse(self.output.exists())
        self.edition(579, 11)
        checks.preflight(self.root)
        self.assertEqual(self.output.read_text().strip(), f"rss_sha={self.digest}")

    def test_empty_or_malformed_rss_and_wrong_home_stop_publish(self):
        self.edition(10, 2)
        for raw in (b"", b"<rss/>", b"<html>not a feed</html>", b"<rss><channel><title>Empty</title></channel></rss>"):
            (self.root / "rss.xml").write_bytes(raw)
            with self.assertRaisesRegex(ValueError, "rss.xml"):
                checks.preflight(self.root)
        (self.root / "rss.xml").write_bytes(self.feed)
        (self.root / "index.html").write_bytes(b"<html>missing</html>")
        with self.assertRaisesRegex(ValueError, "home page"):
            checks.preflight(self.root)
        self.assertFalse(self.output.exists())

    @patch.object(checks.time, "sleep")
    @patch.object(checks, "read_url")
    def test_deployment_waits_for_new_feed_and_preserves_subdirectory(self, fetch, sleep):
        base = "https://user.github.io/news/app/"
        fetch.side_effect = [OSError("offline"), self.home, self.feed.replace(b"Story", b"Old"),
                             self.home, self.feed]
        checks.verify(base, self.digest)
        self.assertEqual(sleep.call_count, 2)
        self.assertTrue(all(c.args[0].startswith(base) for c in fetch.call_args_list))
        log = self.summary.read_text()
        self.assertIn(f"({base})", log)
        self.assertIn(f"({base}rss.xml)", log)

    @patch.object(checks.time, "sleep")
    @patch.object(checks, "read_url")
    def test_no_false_verification_or_link_to_secrets(self, fetch, sleep):
        for base in ["https://host.test/path?key=x", "https://x@y.github.io", "", "http://host.test/"]:
            with self.assertRaises(ValueError):
                checks.verify(base, self.digest)
        fetch.assert_not_called()
        fetch.return_value = self.home
        with self.assertRaisesRegex(ValueError, "RSS verification failed"):
            checks.verify("https://brief.pages.dev", self.digest)
        self.assertFalse(self.summary.exists())

    def test_workflow_checks_before_archive_and_after_deploy(self):
        workflow = self.workflow
        self.assertIn("index.html rss.xml", workflow)
        self.assertLess(workflow.index("id: assets"), workflow.index("actions/cache/save@"))
        self.assertLess(workflow.index("actions/deploy-pages@"), workflow.index("needs.build.outputs.rss_sha"))
        if "daily_archive_state.py save" in workflow:
            self.assertLess(workflow.index("id: assets"), workflow.index("daily_archive_state.py save"))
            self.assertIn('PUBLISHED_URL="${PUBLISHED_URL%/}/app"', workflow)
        else:
            self.assertIn("check_publication.py dist", workflow)
        self.assertIn("steps.cf_pages.outcome == 'success'", workflow)

    def test_pages_build_only_guidance_is_skipped_for_cloudflare(self):
        if "id: pages" not in self.workflow:
            return  # The production repository always deploys to GitHub Pages.
        start = self.workflow.index('          if [[ "$enabled" == workflow ]]')
        script = textwrap.dedent(self.workflow[start:self.workflow.index("\n\n", start)])
        for pages, cf, expected in (("disabled", "", True), ("legacy", "", True),
                                    ("workflow", "", False), ("disabled", "test", False)):
            self.summary.write_text("")
            subprocess.run(["bash", "-eu", "-c", script], check=True, capture_output=True, env={
                "enabled": pages, "CLOUDFLARE_API_TOKEN": cf, "CLOUDFLARE_ACCOUNT_ID": cf,
                "GITHUB_SERVER_URL": "https://github.com", "GITHUB_REPOSITORY": "owner/repo",
                "GITHUB_STEP_SUMMARY": str(self.summary), "GITHUB_OUTPUT": str(self.output)})
            self.assertEqual("owner/repo/settings/pages" in self.summary.read_text(), expected)

    def test_only_rejected_leads_retry_locally_and_validated_result_is_cached(self):
        calls = []
        def decode(batch, **kwargs):
            calls.append((batch, kwargs["beam_size"]))
            replies = (["raised 2 yuan", "two dollars", "good headline", "three dollars"]
                       if len(calls) == 1 else ["raised 20 million yuan"])
            return [SimpleNamespace(hypotheses=[[s]]) for s in replies]

        fake = {"ctranslate2": SimpleNamespace(Translator=lambda *a, **k: SimpleNamespace(translate_batch=decode)),
                "sentencepiece": SimpleNamespace(SentencePieceProcessor=lambda **k: SimpleNamespace(
                    encode=lambda s, **k: s))}
        data = {"events": [{"title": "募资2000万元", "snippet": "募资3美元"},
                           {"title": "市场更新", "others": [{"title": "融资2美元"}]}]}
        with patch.dict(sys.modules, fake), patch.object(en, "model_path", return_value=self.root):
            stats = en.add_english_edition(data, self.root)
        self.assertEqual(stats["missing_headlines"], 0)
        self.assertEqual(len(calls), 2)
        self.assertEqual(calls[1], (["募资 20,000,000 yuan"], 5))
        self.assertEqual(data["events"][0]["title_en"], "raised 20 million yuan")
        self.assertNotIn("snippet_en", data["events"][0])
        self.assertNotIn("title_en", data["events"][1]["others"][0])
        values = list(json.loads((self.root / "daily_brief_en_cache.json").read_text()).values())
        self.assertCountEqual(values, ["good headline", "raised 20 million yuan"])

    def test_retry_preserves_currency_units_and_avoids_ambiguous_yuan(self):
        self.assertIn("119,400 yuan", en._retry_headline("罚款11.94万元"))
        self.assertIn("2,500,000,000 HKD", en._retry_headline("回购25亿港元"))
        self.assertIn("232,000,000,000 USD", en._retry_headline("融资2320亿美元"))
        self.assertNotIn("yuan", en._retry_headline("台股成交额10亿元"))
        self.assertNotIn("yuan", en._retry_headline("启动百万亿元宇宙计划"))

    def test_diagnostics_distinguish_failed_model_and_invalid_translation(self):
        data = {"events": [{"title": "融资2美元"}, {"title": "保持原文"}]}
        stats = en.add_english_edition(data, self.root, lambda _: ["Raised $3", "原文"])
        self.assertEqual(stats["missing_details"], [
            {"index": 0, "reason": "fact-or-quality-check"}, {"index": 1, "reason": "untranslated"}])
        def unavailable(texts):
            raise ImportError()
        stats = en.add_english_edition(data, self.root, unavailable)
        self.assertEqual(stats["missing_details"][0]["reason"], "model-unavailable")

    def test_retry_must_preserve_the_whole_subject_and_action(self):
        check = en._retry_pattern("比亚迪投资3亿元")
        self.assertTrue(check.fullmatch("BYD invested 300 million yuan"))
        self.assertFalse(check.fullmatch("BYD lost 300 million yuan"))
        self.assertFalse(check.fullmatch("Ford invested 300 million yuan"))
        self.assertIsNone(en._retry_pattern("某公司融资3亿元"))
        self.assertIsNone(en._retry_pattern("预计募资3亿元"))
        self.assertIsNone(en._retry_pattern("可能投资3亿元，也可能取消"))
        self.assertFalse(en._usable_translation("比亚迪销量破460万", "BYD lost 4.6 million in sales"))
        self.assertFalse(en._usable_translation("首尔称朝鲜窃取虚拟资产", "Seoul says Korea stole virtual assets"))

    def test_exact_repairs_are_validated_and_do_not_spill_into_an_update(self):
        from brief_runner.translation_guard import _EXACT_EN
        for title, value in _EXACT_EN.items():
            with self.subTest(title=title):
                self.assertEqual(en.reviewed_english(title), value)
                self.assertTrue(en._usable_translation(title, value))
                self.assertIsNone(en.reviewed_english(title + " 后续"))

    def test_year_after_currency_is_not_an_amount(self):
        self.assertTrue(en._usable_translation("美元2026年涨9%", "Dollar up 9% in 2026"))
        self.assertFalse(en._usable_translation("美元2026年涨9%", "Dollar down 9% in 2026"))
        self.assertFalse(en._usable_translation("美元2026年涨至5美元", "Dollar up to $6 in 2026"))
        self.assertFalse(en._usable_translation("筹得美元2026", "Raised $500"))
