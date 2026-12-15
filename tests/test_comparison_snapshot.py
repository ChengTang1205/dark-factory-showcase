"""Comparisons must remain useful without loading the main site or paid APIs."""

import json
import os
import time
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from brief_runner import brief_comparison as prices
from brief_runner import brief_tools
from brief_runner.brief_seo import _match_asset_events


def series(day, size, gap=1):
    return {(day + timedelta(days=i * gap)).isoformat(): 100 + i % 7 for i in range(size)}


class ComparisonTests(unittest.TestCase):
    def test_same_dates_peak_to_trough_and_previous_year_anchor(self):
        dates = ["2023-12-29", "2024-01-05", "2024-01-12", "2024-01-19", "2024-01-26"]
        a = dict(zip(dates, [100, 120, 90, 105, 110]))
        b = dict(zip(dates, [80, 85, 85, 90, 100]))
        a.update({"2024-01-06": 250, "2024-01-29": 20})  # no common close
        histories = {"A": {"daily": a}, "B": {"daily": b}}
        result = prices.snapshot(["A", "B"], histories, "YTD")
        self.assertEqual(result["dates"], dates)
        self.assertEqual([r["drawdown"] for r in result["series"]], [-25, 0])
        self.assertAlmostEqual(result["series"][0]["change"][-1], 10)
        self.assertEqual(result["series"][1]["change"][-1], 25)
        self.assertIsNone(prices.snapshot(["A", "B"], histories, "5Y"))
        self.assertIsNone(prices.snapshot(["A", "X"], histories, "1M"))
        self.assertEqual(prices._start(date(2024, 3, 31), "1M"), date(2024, 2, 29))

    def test_reject_sparse_data_and_unclosed_bars(self):
        future = time.time() + 86400
        t = datetime(2024, 3, 12, 2, tzinfo=timezone.utc).timestamp()
        rows = [(t, 135), (t + 86400, 0), (t + 172800, float("nan")), (future, 180)]
        self.assertEqual(prices._bars("1211.HK", rows), {"2024-03-12": 135})
        self.assertEqual(prices._bars("NVDA", rows), {"2024-03-11": 135})
        data = {"daily": {"2024-01-01": 120, "2024-02-01": 100}}
        self.assertIsNone(prices.snapshot(["A", "B"], {"A": data, "B": data}, "1M"))

    def test_long_range_falls_back_to_common_weekly_sampling(self):
        full = series(date(2019, 1, 7), 365 * 5 + 1)
        worker = {"daily": dict(list(full.items())[-250:]), "weekly": prices._weekly(full)}
        histories = {"A": {"daily": full}, "B": worker}
        result = prices.snapshot(["A", "B"], histories, "5Y")
        self.assertTrue(result["weekly"])
        self.assertTrue(all(date.fromisoformat(d).weekday() == 0 for d in result["dates"]))
        self.assertFalse(prices.snapshot(["A", "B"], histories, "1M")["weekly"])

    def test_fallback_api_rejects_wrong_symbol_and_uses_close(self):
        t = datetime(2024, 1, 2, 14, tzinfo=timezone.utc).timestamp()
        worker = {"ok": True, "symbol": "QQQ", "series": [{"t": t, "c": 120}, {"t": t + 86400, "c": 125}]}
        with patch.object(prices, "_get", side_effect=[OSError(), worker, dict(worker, symbol="SPY", interval="1wk")]):
            result = prices._download("QQQ", "https://worker.example")
        self.assertEqual(list(result["daily"].values()), [120, 125])
        self.assertEqual(result["weekly"], {})
        chart = {"meta": {"symbol": "QQQ", "dataGranularity": "1d", "currency": "USD"},
                 "timestamp": [t, t + 86400],
                 "indicators": {"quote": [{"close": [101, 105]}], "adjclose": [{"adjclose": [90, 91]}]}}
        with patch.object(prices, "_get", return_value={"chart": {"result": [chart]}}) as fetch:
            result = prices._download("QQQ", "https://worker.example")
            self.assertEqual(list(result["daily"].values()), [101, 105])
            fetch.assert_called_once()

    def test_offline_build_and_cache_isolation(self):
        daily = series(date(2022, 1, 1), 60)
        with TemporaryDirectory() as tmp, patch.dict(os.environ, {"SIGNAL_COMPARE_CACHE": tmp}, clear=True), \
                patch.object(prices, "_download", return_value={"daily": daily, "weekly": {}}) as fetch:
            self.assertEqual(prices.load_histories(["QQQ"], ""), {})
            fetch.assert_not_called()
            os.environ["SIGNAL_COMPARE_SNAPSHOTS"] = "1"
            prices.load_histories(["QQQ", "QQQ"], "")
            self.assertEqual(prices.load_histories(["QQQ"], "")["QQQ"]["daily"], daily)
            fetch.assert_called_once()
            file = Path(tmp, "QQQ.json")
            old = json.loads(file.read_text())
            old["fetched"] -= 86400
            file.write_text(json.dumps(old))
            fetch.return_value = {"daily": {}, "weekly": {}}
            self.assertEqual(prices.load_histories(["QQQ"], "")["QQQ"]["daily"], daily)
            old["daily"]["invalid"] = 0
            file.write_text(json.dumps(old))
            self.assertEqual(prices.load_histories(["QQQ"], "")["QQQ"], {})

    def test_static_data_bilingual_news_and_project_links(self):
        data = {"daily": series(date(2019, 1, 1), 2000)}
        symbols = {s for (syms, *_) in brief_tools.COMPARE.values() for s in syms.split(",")}
        event = {"id": "a&b", "title_zh": "英伟达 <b>新闻", "title": "NVIDIA <script>", "category": "ai_tech"}
        with TemporaryDirectory() as tmp, patch.object(brief_tools, "load_histories", return_value=dict.fromkeys(symbols, data)):
            root = Path(tmp)
            brief_tools.write_tools(root, "https://example.org/brief", payload={"events": [event]},
                                    match_asset=_match_asset_events)
            for slug in brief_tools.COMPARE:
                html = (root / "compare" / slug / "index.html").read_text()
                self.assertEqual(html.count("<svg"), 7)
                self.assertIn('<div data-range="1Y"><div class="plot"', html)
                self.assertIn("Max drawdown", html)
                self.assertIn(f'https://example.org/brief/compare/{slug}/card.png', html)
                self.assertIn("近一年价格变化 / 最大回撤", html)
            nvda = (root / "compare/nvda-vs-tsm/index.html").read_text()
            self.assertIn('href="../../?event=a%26b', nvda)
            self.assertIn("英伟达 &lt;b&gt;", nvda)
            self.assertIn("NVIDIA &lt;script&gt;", nvda)
            self.assertNotIn("workers.dev", nvda)
            self.assertNotIn("NVIDIA <script>", nvda)

    def test_offline_missing_data_does_not_show_a_made_up_chart(self):
        html = prices.comparison_html("../../", ["QQQ", "VOO"], {"1Y": None}, True, {}, None)
        self.assertNotIn("<svg", html)
        self.assertIn("Insufficient shared history", html)
        self.assertIn('href="../../?compare=QQQ,VOO', html)


if __name__ == "__main__":
    unittest.main()
