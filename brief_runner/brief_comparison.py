"""Build dated price comparisons without requiring JS, a paid API or a live browser."""

from __future__ import annotations

import calendar
import json
import math
import os
import re
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from html import escape
from pathlib import Path
from urllib.parse import quote
from zoneinfo import ZoneInfo


RANGES = {
    "1M": ("近一个月", "1 month"), "3M": ("近三个月", "3 months"),
    "6M": ("近六个月", "6 months"), "YTD": ("今年以来", "Year to date"),
    "1Y": ("近一年", "1 year"), "3Y": ("近三年", "3 years"), "5Y": ("近五年", "5 years"),
}


def _get(url: str) -> dict:
    # curl bounds the whole request (including DNS) and uses the system trust store.
    res = subprocess.run(["curl", "-q", "-fsS", "--max-time", "5", "-A", "Mozilla/5.0", url],
                         capture_output=True, check=True, timeout=6)
    return json.loads(res.stdout)


def _bars(symbol, series, weekly=False):
    zone = ("Asia/Hong_Kong" if symbol.endswith(".HK") or symbol == "^HSI" else
            "Asia/Shanghai" if symbol.endswith((".SS", ".SZ")) else
            "UTC" if symbol.endswith("-USD") else "America/New_York")
    tz = ZoneInfo(zone)
    today = datetime.now(tz).date()
    before = today - timedelta(days=today.weekday()) if weekly else today
    prices = {}
    for t, c in series:
        if not (isinstance(t, (float, int)) and isinstance(c, (float, int)) and
                0 < t < 1e10 and math.isfinite(c) and c > 0):
            continue
        day = datetime.fromtimestamp(t, tz).date()
        if weekly:
            day -= timedelta(days=day.weekday())
        if day < before:  # Never mix the in-progress session or week into closes.
            prices[day.isoformat()] = c
    return prices


def _download(symbol, worker):
    ticker = quote(symbol, safe="")
    data = {"daily": {}, "weekly": {}}
    try:
        result = _get(f"https://query1.finance.yahoo.com/v8/finance/chart/{ticker}?range=5y&interval=1d")
        chart = result["chart"]["result"][0]
        if chart["meta"]["symbol"] == symbol and chart["meta"]["dataGranularity"] == "1d":
            data["daily"] = _bars(symbol, zip(chart["timestamp"], chart["indicators"]["quote"][0]["close"]))
            data["currency"] = chart["meta"].get("currency")
    except (KeyError, TypeError, IndexError, ValueError, OSError, subprocess.SubprocessError):
        pass
    if len(data["daily"]) < 2 and worker:
        for name, path in (("daily", f"detail?symbol={ticker}"), ("weekly", f"history?symbol={ticker}&range=5y")):
            try:
                result = _get(f"{worker.rstrip('/')}/{path}")
                if result["ok"] and result["symbol"] == symbol and (name == "daily" or result["interval"] == "1wk"):
                    data[name] = _bars(symbol, ((r["t"], r["c"]) for r in result["series"]), name == "weekly")
                    if result.get("currency"):
                        data["currency"] = result["currency"]
            except (KeyError, TypeError, IndexError, ValueError, OSError, subprocess.SubprocessError):
                continue
    if not isinstance(data.get("currency"), str):
        data.pop("currency", None)
    return data


def _usable(data):
    # Cached JSON is disposable. Malformed or stale history should never abort a build.
    for name in ("daily", "weekly"):
        series = data.get(name)
        if not isinstance(series, dict):
            return False
        if any(date.fromisoformat(day).isoformat() != day or not isinstance(value, (int, float))
               or not math.isfinite(value) or value <= 0 for day, value in series.items()):
            return False
    return isinstance(data.get("currency", ""), str) and len(data["daily"]) >= 2


def load_histories(symbols, worker):
    """One fetch per distinct configured symbol, opt-in for build jobs only."""
    if os.getenv("SIGNAL_COMPARE_SNAPSHOTS") != "1":
        return {}
    cache = Path(os.getenv("SIGNAL_COMPARE_CACHE") or Path.home() / ".cache" / "signal_brief_comparisons")
    now = time.time()
    deadline = time.monotonic() + 22

    def read(symbol):
        path = cache / f"{quote(symbol, safe='')}.json"
        cached = {}
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            if (isinstance(raw, dict) and raw.get("symbol") == symbol and
                    _usable(raw) and
                    0 <= now - raw["fetched"] <= 7 * 86400):
                cached = raw
                if now - raw["fetched"] < 6 * 3600:
                    return cached
        except (OSError, ValueError, KeyError, TypeError):
            pass
        if time.monotonic() > deadline:
            return cached
        data = _download(symbol, worker)
        if (len(data["daily"]) < 2 or
                (cached and max(data["daily"]) < max(cached["daily"]))):
            return cached
        data.update(symbol=symbol, fetched=now)
        try:
            cache.mkdir(exist_ok=True, parents=True)
            tmp = path.with_suffix(f".{os.getpid()}.tmp")
            tmp.write_text(json.dumps(data, separators=(",", ":")), encoding="utf-8")
            tmp.replace(path)
        except OSError:
            pass
        return data

    symbols = sorted(set(symbols))
    with ThreadPoolExecutor(max_workers=8) as pool:
        return dict(zip(symbols, pool.map(read, symbols)))


def _start(end, period):
    if period == "YTD":
        return date(end.year - 1, 12, 31)
    back = int(period[0]) * (12 if period.endswith("Y") else 1)
    year, month = divmod(end.year * 12 + end.month - 1 - back, 12)
    return date(year, month + 1, min(end.day, calendar.monthrange(year, month + 1)[1]))


def _weekly(daily):
    rows = {}
    today = datetime.now(timezone.utc).date()
    for key in sorted(daily):
        d = date.fromisoformat(key)
        monday = d - timedelta(days=d.weekday())
        if monday + timedelta(days=7) <= today:
            rows[monday.isoformat()] = daily[key]
    return rows


def snapshot(symbols, histories, period):
    """Same dates and sampling for all series. No interpolation or filling gaps."""
    prices = [histories.get(sym, {}).get("daily", {}) for sym in symbols]
    weekly = False
    for _ in range(2):
        keys = sorted(set.intersection(*(set(p) for p in prices)))
        if len(keys) < 2:
            return None
        end = date.fromisoformat(keys[-1])
        cutoff = _start(end, period)
        if date.fromisoformat(keys[0]) <= cutoff + timedelta(days=10):
            break
        if weekly or period not in ("3Y", "5Y"):
            return None
        weekly = True
        prices = [histories[sym].get("weekly") or _weekly(p) for sym, p in zip(symbols, prices)]
    # Anchor on the prior common close when the anniversary is a holiday.
    start = max((key for key in keys if key <= cutoff.isoformat()), default=keys[0])
    keys = keys[keys.index(start):]
    if (len(keys) < 2 or abs(date.fromisoformat(start) - cutoff).days > 10 or
            (period == "YTD" and date.fromisoformat(start).year == end.year) or
            any((date.fromisoformat(b) - date.fromisoformat(a)).days > (21 if weekly else 14)
                for a, b in zip(keys, keys[1:]))):
        return None
    series = []
    for sym, p in zip(symbols, prices):
        values = [p[key] for key in keys]
        peak = values[0]
        drawdown = 0
        for value in values:
            peak = max(peak, value)
            drawdown = min(drawdown, value / peak - 1)
        change = [(v / values[0] - 1) * 100 for v in values]
        currency = histories[sym].get("currency") or (
            "HKD" if sym.endswith(".HK") else "CNY" if sym.endswith((".SS", ".SZ")) else "USD")
        series.append(dict(symbol=sym, currency=currency, first=values[0], last=values[-1],
                           change=change, drawdown=drawdown * 100))
    return dict(dates=keys, weekly=weekly, series=series)


def _plot(result):
    """Return static SVG and a text equivalent. Dates are spaced by calendar day."""
    dates = result["dates"]
    series = result["series"]
    lows = min(min(r["change"]) for r in series)
    highs = max(max(r["change"]) for r in series)
    rough = max(1, (highs - lows) / 4)
    magnitude = 10 ** math.floor(math.log10(rough))
    step = min((n * magnitude for n in (1, 2, 3, 4, 5, 6, 8, 10)), key=lambda n: abs(n - rough))
    lo = math.floor(lows / step)
    hi = math.ceil(highs / step)
    if hi == lo:
        hi, lo = 1, -1
    first = date.fromisoformat(dates[0])
    days = [(date.fromisoformat(d) - first).days for d in dates]
    paths, rows, ticks = [], [], []
    for value in range(lo, hi + 1):
        y = 100 * (hi - value) / (hi - lo)
        ticks.append(f'<span class="axis{" zero" if value == 0 else ""}" style="top:{y:.3f}%">{value * step}%</span>')
    for i, row in enumerate(series):
        points = " ".join(
            f"{d * 800 / days[-1]:.1f},{200 * (hi - v / step) / (hi - lo):.1f}"
            for d, v in zip(days, row["change"])
        )
        sym = escape(row["symbol"])
        paths.append(f'<polyline class="trace{i}" points="{points}" vector-effect="non-scaling-stroke"/>')
        unit = '<span data-en="pts">点</span>' if sym.startswith("^") else escape(row["currency"])
        rows.append(f'''<tr><th scope="row" class="trace{i}">{sym}</th>
          <td>{row["change"][-1]:+.2f}%</td><td>{row["drawdown"]:.2f}%</td>
          <td>{row["first"]:,.2f} → {row["last"]:,.2f} {unit}</td></tr>''')
    samples = (f'<span data-en="{len(dates)} weeks · Mon">{len(dates)} 周 · 周一起算</span>'
               if result["weekly"] else f'<span data-en="{len(dates)} daily closes">{len(dates)} 个共同收盘日</span>')
    return f'''<div class="plot" aria-hidden="true">{"".join(ticks)}
        <svg viewBox="0 0 800 200" preserveAspectRatio="none">{"".join(paths)}</svg></div>
      <div class="span-dates"><time>{dates[0]}</time>{samples}<time>{dates[-1]}</time></div>
      <table><thead><tr><th scope="col" data-en="Symbol">标的</th>
        <th scope="col" data-en="Change">区间涨跌</th><th scope="col" data-en="Max drawdown">最大回撤</th>
        <th scope="col" data-en="First → last">期初 → 期末</th></tr></thead><tbody>{"".join(rows)}</tbody></table>'''


def _related(root, symbols, payload, match_asset):
    assets = {a.get("symbol"): a for a in payload.get("market_ticker") or [] if isinstance(a, dict)}
    events = payload.get("events") or []
    edition = quote(str(payload.get("date") or ""), safe="")
    seen = set()
    links = []
    han = re.compile(r"[\u3400-\u9fff\uf900-\ufaff]")
    labels = {"AVGO": "博通", "AMD": "超微半导体", "1211.HK": "比亚迪", "3690.HK": "美团",
              "600519.SS": "贵州茅台", "300750.SZ": "宁德时代", "PDD": "拼多多"}
    for sym in symbols:
        asset = assets.get(sym) or {"symbol": sym, "label": labels.get(sym, "")}
        direct, _ = match_asset(asset, events, limit=6) if match_asset else ([], [])
        count = 0
        for ev in direct:
            key = str(ev.get("id") or "")
            if not key or key in seen:
                continue
            title = str(ev.get("title_zh") or ev.get("title") or "").strip()
            en = str((ev.get("preferred_en") or {}).get("title") or ev.get("title_en") or ev.get("title") or "").strip()
            if not han.search(title) or not en or han.search(en):
                continue
            href = f'{root}?event={quote(key, safe="")}&amp;edition={edition}&amp;utm_source=compare_news'
            story = str(ev.get("event_path") or "")
            if re.fullmatch(r"stories/\d{4}-\d{2}-\d{2}/[A-Za-z0-9_-]{1,96}/", story):
                href = f"{root}{story}?utm_source=compare_news"
            links.append(f'<a href="{href}"><b>{escape(sym)}</b><span data-en="{escape(en)}">{escape(title)}</span></a>')
            seen.add(key)
            count += 1
            if count == 2:
                break
    if not links:
        links.append('<p data-en="No direct matches in this edition. Check coverage by symbol.">本期暂无直接相关报道，可按标的查看动态。</p>')
        for sym in symbols:
            links.append(f'<a href="{root}?ticker={quote(sym, safe="")}&amp;utm_source=compare_news">{escape(sym)} ↗</a>')
    return '<section class="compare-news"><h2 data-en="Related news">相关新闻</h2>' + "".join(links) + '</section>'


def comparison_html(root, symbols, snapshots, quotes, payload, match_asset):
    controls = "".join(
        f'<button type="button" aria-pressed="{str(p == "1Y").lower()}" data-period="{p}">{p}</button>'
        for p in RANGES
    )
    panels = []
    for period, result in snapshots.items():
        body = _plot(result) if result else (
            '<p class="missing" data-en="Insufficient shared history for this period. Try a different range or check again later.">'
            '该区间可对齐的历史价格不足，请切换周期或稍后重试。</p>')
        panels.append(f'<div data-range="{period}"{"" if period == "1Y" else " hidden"}>{body}</div>')
    links = " · ".join(f'<a href="https://finance.yahoo.com/quote/{quote(sym, safe="")}/history/">{escape(sym)} ↗</a>'
                      for sym in symbols)
    extra = ('<p data-en="GC=F is a gold futures series. Contract rolls can affect returns.">'
             'GC=F 为黄金期货序列，换月可能影响区间涨跌。</p>') if "GC=F" in symbols else ""
    interactive = (f'<a id="expand-chart" href="{root}?compare={quote(",".join(symbols), safe=",")}&amp;range=1Y&amp;utm_source=tools_compare" '
                   'data-en="Add symbols or export a chart →">添加标的或导出图表 →</a>') if quotes else ""
    return f'''<section id="comparison">
      <div class="plot-head"><h2 data-en="Cumulative price change">累计价格变化</h2>
        <div class="periods">{controls}</div></div>
      <div aria-live="polite">{"".join(panels)}</div>
      <div class="share"><button type="button" id="copy" data-en="Copy comparison link">复制对比链接</button>
        <span role="status" id="status"></span>{interactive}</div>
      <details class="method"><summary data-en="Price sources and calculation method">行情来源与计算口径</summary>
        <p>Yahoo Finance · {links}</p>
        <p data-en="We use the provider’s Close field as supplied, without further adjustments or use of Adj Close. Changes exclude FX conversion, reinvested dividends, fees and taxes. Indices are in points.">采用行情源提供的收盘价（Close），不再额外复权，未使用调整收盘价（Adj Close）。不计算换汇、分红再投或税费。指数以点计。</p>
        <p data-en="We match completed sessions by local calendar date. Markets close at different times. The start is the prior common close on or before the target date, or the first available close nearby. YTD starts at the previous year’s last shared close.">按各市场当地日期对齐已结束的交易日，收盘时刻可能不同。取目标日或此前最近共同收盘价为起点，历史不足时取附近首个可用值。今年以来从上年最后一个共同收盘日计算。</p>
        <p data-en="Change equals price divided by the first price minus one. Maximum drawdown is the largest decline from a running peak. Missing sessions are skipped. If only weekly closes are available for long periods, dates label the week starting Monday. Weekly samples can miss intraweek moves.">累计涨跌为当期价格除以期初价格再减 1。最大回撤取区间内从此前最高价跌至其后低点的最大跌幅。缺失日跳过，长周期缺少日线时按周对齐，日期标注为该周周一，周内波动可能被忽略。</p>
        {extra}
      </details>
    </section>''' + _related(root, symbols, payload or {}, match_asset)
