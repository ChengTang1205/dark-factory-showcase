import hashlib
import os
import sys
import unittest
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "brief_runner"))
import brief_enhancers as podcast
from push_webhook import push_telegram_audio


class PodcastArchiveTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.site = Path(tmp.name) / "site"
        self.base = "https://example.test/app"
        env = patch.dict(os.environ, {"SITE_BASE_URL": self.base, "PODCAST_ARCHIVE_ORIGIN": "", "PODCAST_MEDIA_BASE_URL": ""})
        env.start()
        self.addCleanup(env.stop)

    def payload(self, day, headline, hour=8):
        when = datetime(2026, 12, day, hour, 5, tzinfo=timezone(timedelta(hours=8)))
        return {
            "date": when.date().isoformat(),
            "generated_ts": when.timestamp(),
            "daily_digest": {"headline": headline, "summary": f"{headline} · 今日提要"},
            "events": [{"title": headline}],
        }

    def build(self, root, payload):
        meta = podcast.generate_daily_audio_mp3(payload, root)
        podcast.write_podcast_xml(root / "podcast.xml", {**payload, **meta}, self.base)
        return meta

    def items(self, root):
        return ET.parse(root / "podcast.xml").findall("./channel/item")

    def test_next_day_rerun_and_cold_restore(self):
        a = self.payload(9, "第一期")
        b = self.payload(10, "第二期 & 市场")
        with patch.object(podcast, "_synthesize_podcast_audio", side_effect=[
            (b"first recording" * 1024, "双人"), (b"second recording" * 1024, "双人"),
        ]) as tts:
            self.build(self.site, a)
            original = ET.tostring(self.items(self.site)[0])
            self.build(self.site, self.payload(9, "新头条", 19))
            self.assertEqual(ET.tostring(self.items(self.site)[0]), original)
            self.build(self.site, b)
            self.assertEqual(tts.call_count, 2)

        items = self.items(self.site)
        self.assertEqual([i.findtext("guid") for i in items],
                         ["signal-brief-daily-2026-12-10", "signal-brief-daily-2026-12-09"])
        self.assertEqual(ET.tostring(items[1]), original)
        for item, recording in zip(items, [b"second recording" * 1024, b"first recording" * 1024]):
            date = item.findtext("guid").removeprefix("signal-brief-daily-")
            self.assertEqual(item.findtext("link"), f"{self.base}/daily/{date}.html")
            enclosure = item.find("enclosure")
            file = self.site / urlsplit(enclosure.get("url")).path.removeprefix("/app/")
            self.assertEqual(file.read_bytes(), recording)
            self.assertIn(hashlib.sha256(recording).hexdigest(), file.name)
            self.assertEqual(file.stat().st_size, int(enclosure.get("length")))

        cold = self.site.parent / "clean"
        with patch.dict(os.environ, {"PODCAST_ARCHIVE_ORIGIN": self.site.as_uri()}), \
             patch.object(podcast, "_synthesize_podcast_audio") as tts:
            meta = self.build(cold, self.payload(10, "重试"))
            tts.assert_not_called()
        self.assertEqual(meta["audio_date"], b["date"])
        self.assertEqual((self.site / "data/daily_brief.mp3").read_bytes(),
                         (cold / "data/daily_brief.mp3").read_bytes())
        self.assertEqual([ET.tostring(item).strip() for item in items],
                         [ET.tostring(item).strip() for item in self.items(cold)])
        media = next((self.site / podcast._PODCAST_DIR).glob("*.mp3"))
        media.write_bytes(b"z" * media.stat().st_size)
        with patch.dict(os.environ, {"PODCAST_ARCHIVE_ORIGIN": self.site.as_uri()}):
            with self.assertRaisesRegex(ValueError, "does not match"):
                self.build(self.site.parent / "corrupt", b)

    def test_media_mirror_changes_only_enclosures_and_restores_from_separate_origin(self):
        first = self.payload(9, "原节目")
        second = self.payload(10, "新节目")
        with patch.object(podcast, "_synthesize_podcast_audio", return_value=(b"older" * 3000, "双人")):
            old = self.build(self.site, first)
        self.assertEqual(old["audio_url"], old["audio_mp3"])
        old_item = self.items(self.site)[0]
        old_enclosure = old_item.find("enclosure").get("url")
        mirror = "https://audio.example.test/one/two/"
        with patch.dict(os.environ, {"PODCAST_MEDIA_BASE_URL": mirror}):
            with patch.object(podcast, "_synthesize_podcast_audio", return_value=(b"newer" * 3000, "双人")):
                meta = self.build(self.site, second)
            newer, older = self.items(self.site)
            for item in (newer, older):
                self.assertTrue(item.find("enclosure").get("url").startswith(mirror + podcast._PODCAST_DIR + "/"))
                self.assertTrue(item.findtext("link").startswith(self.base + "/daily/"))
            self.assertEqual(meta["audio_url"], newer.find("enclosure").get("url"))
            self.assertEqual(older.find("enclosure").get("url").split("/")[-1], old_enclosure.split("/")[-1])
            # No other historic item fields change, including show notes, GUID and publication date.
            older.find("enclosure").set("url", old_enclosure)
            self.assertEqual(ET.tostring(older).strip(), ET.tostring(old_item).strip())
            self.assertEqual(ET.parse(self.site / "podcast.xml").findtext("./channel/link"), self.base + "/")
            self.assertEqual((self.site / meta["audio_mp3"]).read_bytes(), b"newer" * 3000)
            cold = self.site.parent / "restored"
            with patch.dict(os.environ, {"PODCAST_ARCHIVE_ORIGIN": self.site.as_uri()}):
                self.assertEqual(self.build(cold, second), meta)
            self.assertEqual((cold / "podcast.xml").read_bytes(), (self.site / "podcast.xml").read_bytes())
            self.assertEqual((cold / "data/daily_brief.mp3").read_bytes(), b"newer" * 3000)

    def test_wait_for_morning_and_keep_previous_on_failure(self):
        with patch.object(podcast, "_synthesize_podcast_audio", return_value=(b"a"*14000, "双人")):
            self.build(self.site, self.payload(9, "昨日"))
        with patch.object(podcast, "_synthesize_podcast_audio", side_effect=OSError("outage")) as tts:
            for hour in [6, 8]:
                today = self.payload(10, "今日", hour)
                meta = self.build(self.site, today)
                self.assertEqual(meta["audio_date"], "2026-12-09")
                self.assertEqual(len(self.items(self.site)), 1)
                sent, _ = push_telegram_audio("", "", self.site / "data/daily_brief.mp3", {**today, **meta})
                self.assertFalse(sent)
            self.assertEqual(tts.call_count, 1)
        with patch.object(podcast, "_synthesize_podcast_audio", return_value=(b"b"*14000, "单人")):
            meta = self.build(self.site, self.payload(10, "今日", 9))
        self.assertEqual(meta["audio_date"], "2026-12-10")
        self.assertEqual(len(self.items(self.site)), 2)
