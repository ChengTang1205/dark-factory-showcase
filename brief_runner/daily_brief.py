#!/usr/bin/env python3
"""Daily Signal Brief — Zero-Dependency Personal Morning Brief & News Deduplicator.

Fetches your favorite Finance, Macro, AI/Tech, and Chinese Business RSS/Atom feeds,
filters ad/promo noise, deduplicates & clusters multi-source breaking stories in <100ms
using the Dark Factory evolved `NewsDeduplicator` (0 external deps, 0 LLM tokens),
and renders a crisp interactive local HTML morning brief (plus optional Markdown export).

Usage:
    python3 daily_brief.py --open
    python3 daily_brief.py --feeds feeds.json -o brief_today.html --markdown brief_today.md
    python3 daily_brief.py --no-seen   # ignore cross-day seen history
"""

from __future__ import annotations

import argparse
import concurrent.futures
import email.utils
import hashlib
import html
import json
import math
import re
import subprocess
import sys
import time
import webbrowser
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

# Prefer bundled evolved engine; fall back to showcase_news_dedup baseline if not yet synced
try:
    from news_dedup_engine import EventCluster, NewsDeduplicator, NewsItem
except ImportError:
    sys.path.insert(0, str(HERE.parents[1] / "showcase_news_dedup" / "src"))
    from news_dedup import EventCluster, NewsDeduplicator, NewsItem  # type: ignore


_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"\s+")
_RSS_BOILERPLATE_RE = re.compile(
    r"(?i)(?:Article URL:\s*\S+|Comments URL:\s*\S+|Points:\s*\d+|#\s*Comments:\s*\d+|点击查看原文>?|查看原文>?|Read more\.\.\.?)"
)


def _clean_html(raw: str | None) -> str:
    if not raw:
        return ""
    txt = html.unescape(_TAG_RE.sub(" ", raw))
    txt = _RSS_BOILERPLATE_RE.sub(" ", txt)
    return _WS_RE.sub(" ", txt).strip()


def _parse_date(raw: str | None, force_tz_offset: float | None = None) -> float:
    if not raw:
        return 0.0
    s = raw.strip()
    dt = None
    try:
        dt = email.utils.parsedate_to_datetime(s)
    except Exception:
        pass
    if dt is None:
        # ISO 8601 fallback (Atom feeds)
        try:
            iso = s.replace("Z", "+00:00")
            dt = datetime.fromisoformat(iso)
        except Exception:
            return 0.0
    if force_tz_offset is not None:
        dt = dt.replace(tzinfo=timezone(timedelta(hours=float(force_tz_offset))))
    elif dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.timestamp()


def _local_tag(tag: str) -> str:
    return tag.rsplit("}", 1)[-1].lower() if "}" in tag else tag.lower()


def _fetch_one_feed(feed_cfg: dict, max_items: int, timeout: int = 8) -> tuple[str, list[dict], str | None]:
    name = feed_cfg["name"]
    url = feed_cfg["url"]
    cat = feed_cfg.get("category", "general")
    weight = float(feed_cfg.get("weight", 1.0))
    force_tz_offset = feed_cfg.get("force_tz_offset")
    try:
        raw = subprocess.check_output(
            ["curl", "-fsSL", "--max-time", str(timeout), "-A", "Mozilla/5.0 DailySignalBrief/1.0", url],
            stderr=subprocess.DEVNULL,
        )
        root = ET.fromstring(raw)
    except Exception as exc:
        return name, [], f"{type(exc).__name__}"

    entries = root.findall(".//item") or root.findall(".//{http://www.w3.org/2005/Atom}entry")
    out: list[dict] = []
    for idx, el in enumerate(entries[:max_items]):
        title = ""
        desc = ""
        link = ""
        ts = 0.0
        for ch in el:
            lt = _local_tag(ch.tag)
            if lt == "title" and ch.text and not title:
                title = _clean_html(ch.text)
            elif lt in ("description", "summary", "content", "encoded") and ch.text:
                cleaned = _clean_html(ch.text)
                if len(cleaned) > len(desc):
                    desc = cleaned
            elif lt == "link":
                href = ch.attrib.get("href")
                if href and not link:
                    link = href.strip()
                elif ch.text and not link:
                    link = ch.text.strip()
            elif lt in ("pubdate", "published", "updated", "date") and ch.text:
                cand_ts = _parse_date(ch.text.strip(), force_tz_offset=force_tz_offset)
                if cand_ts > ts:
                    ts = cand_ts

        if not title:
            continue
        snippet = desc[:550] if desc else title
        combined = f"{title}. {snippet}" if snippet and snippet != title else title
        uid = hashlib.sha256(f"{name}|{link}|{title}".encode("utf-8")).hexdigest()[:12]
        out.append(
            {
                "id": f"art_{uid}",
                "title": title,
                "snippet": snippet,
                "text": combined[:650],
                "source": name,
                "category": cat,
                "feed_weight": weight,
                "url": link or url,
                "published_ts": ts,
            }
        )

    # Safeguard: detect Chinese feeds emitting UTC+8 mislabeled as GMT/UTC and clamp minor future clock skew
    now = time.time()
    if force_tz_offset is None and cat == "cn" and out:
        max_ts = max((a["published_ts"] for a in out), default=0.0)
        if max_ts > now + 1800 and (max_ts - 28800) <= now + 600:
            for a in out:
                if a["published_ts"] > 0:
                    a["published_ts"] -= 28800
    for a in out:
        if a["published_ts"] > now:
            a["published_ts"] = now
    return name, out, None


def _load_seen(path: Path, ttl_days: int = 3) -> dict[str, float]:
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        cutoff = time.time() - ttl_days * 86400
        return {k: float(v) for k, v in data.items() if float(v) >= cutoff}
    except Exception:
        return {}


def _save_seen(path: Path, seen: dict[str, float]) -> None:
    try:
        path.write_text(json.dumps(seen, indent=2), encoding="utf-8")
    except Exception:
        pass


def _event_fingerprint(title: str) -> str:
    norm = re.sub(r"[^a-z0-9\u4e00-\u9fff]+", "", title.lower())
    return hashlib.sha256(norm[:80].encode("utf-8")).hexdigest()[:16]


def _compile_kw_pattern(kw: str) -> re.Pattern[str]:
    k = kw.strip()
    if all(ord(c) < 128 for c in k):
        return re.compile(rf"(?<![a-z0-9]){re.escape(k)}(?![a-z0-9])", re.I)
    return re.compile(re.escape(k), re.I)


def render_brief_html(payload: dict, *, show_hub_nav: bool = False) -> str:
    safe_json = json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")
    title_esc = html.escape(payload.get("title", "Daily Signal Brief"))
    return f"""<!DOCTYPE html>
<html lang="zh-CN" data-theme="dark">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>{title_esc}</title>
<style>
  :root {{
    --bg: #080d1a; --surface: #11192e; --surface-2: #17223d; --border: #253456;
    --text: #eaf0fa; --muted: #8fa2c4; --accent: #38bdf8; --accent-soft: rgba(56,189,248,0.14);
    --green: #22c55e; --green-soft: rgba(34,197,94,0.14);
    --amber: #f59e0b; --amber-soft: rgba(245,158,11,0.14);
    --purple: #a855f7; --purple-soft: rgba(168,85,247,0.15);
    --red: #f43f5e; --red-soft: rgba(244,63,94,0.14);
    --code-bg: #090f1d; --shadow: 0 12px 32px rgba(0,0,0,0.35);
  }}
  [data-theme="light"] {{
    --bg: #f4f7fb; --surface: #ffffff; --surface-2: #f0f4fa; --border: #d9e2ef;
    --text: #0f172a; --muted: #52637d; --accent: #0284c7; --accent-soft: rgba(2,132,199,0.10);
    --green: #15803d; --green-soft: rgba(21,128,61,0.10);
    --amber: #b45309; --amber-soft: rgba(180,83,9,0.10);
    --purple: #7e22ce; --purple-soft: rgba(126,34,206,0.10);
    --red: #be123c; --red-soft: rgba(190,18,60,0.10);
    --code-bg: #f8fafc; --shadow: 0 8px 24px rgba(15,23,42,0.07);
  }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "PingFang SC", "Hiragino Sans GB", sans-serif;
    background: var(--bg); color: var(--text); line-height: 1.58;
  }}
  .wrap {{ max-width: 1120px; margin: 0 auto; padding: 20px 22px 64px; }}
  .demo-nav {{
    display: flex; gap: 8px; flex-wrap: wrap; align-items: center; padding: 10px 14px;
    margin-bottom: 18px; border-radius: 14px; background: var(--surface); border: 1px solid var(--border); box-shadow: var(--shadow);
  }}
  .demo-nav a {{
    text-decoration: none; padding: 6px 12px; border-radius: 9px; font-size: 12.5px; font-weight: 700;
    color: var(--text); background: var(--surface-2); border: 1px solid var(--border);
  }}
  .demo-nav a:hover {{ border-color: var(--accent); color: var(--accent); }}
  .demo-nav a.active {{ background: var(--accent); color: #061320; border-color: transparent; }}
  header {{ display: flex; justify-content: space-between; align-items: flex-start; flex-wrap: wrap; gap: 14px; margin-bottom: 18px; }}
  .kicker {{ font-size: 12px; font-weight: 800; color: var(--accent); letter-spacing: 0.05em; text-transform: uppercase; }}
  h1 {{ margin: 4px 0 6px; font-size: 25px; font-weight: 900; letter-spacing: -0.02em; }}
  .sub {{ font-size: 13px; color: var(--muted); display: flex; gap: 8px; flex-wrap: wrap; align-items: center; }}
  .controls {{ display: flex; gap: 8px; flex-wrap: wrap; align-items: center; }}
  .btn {{
    cursor: pointer; border: 1px solid var(--border); background: var(--surface); color: var(--text);
    padding: 7px 13px; border-radius: 10px; font-size: 12.5px; font-weight: 700; text-decoration: none;
    display: inline-flex; align-items: center; gap: 6px; transition: all 0.15s ease;
  }}
  .btn:hover {{ border-color: var(--accent); color: var(--accent); }}
  .btn.primary {{ background: var(--green); color: #041d0f; border-color: transparent; }}
  .kpi-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 12px; margin-bottom: 18px; }}
  .kpi {{
    background: var(--surface); border: 1px solid var(--border); border-radius: 14px;
    padding: 14px 16px; box-shadow: var(--shadow);
  }}
  .kpi-lbl {{ font-size: 11px; font-weight: 700; color: var(--muted); text-transform: uppercase; letter-spacing: 0.04em; }}
  .kpi-val {{ font-size: 24px; font-weight: 900; margin: 4px 0 2px; }}
  .kpi-sub {{ font-size: 12px; color: var(--muted); }}
  .toolbar {{
    display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 10px;
    background: var(--surface); border: 1px solid var(--border); border-radius: 14px;
    padding: 12px 14px; margin-bottom: 16px;
  }}
  .tabs {{ display: flex; gap: 7px; flex-wrap: wrap; }}
  .tab {{
    cursor: pointer; border: 1px solid var(--border); background: var(--surface-2); color: var(--text);
    padding: 6px 12px; border-radius: 9px; font-size: 12.5px; font-weight: 700;
  }}
  .tab.active {{ background: var(--accent); color: #061320; border-color: transparent; }}
  .sort-group {{
    display: inline-flex; padding: 3px; border-radius: 10px;
    background: var(--code-bg); border: 1px solid var(--border); gap: 3px;
  }}
  .sort-btn {{
    cursor: pointer; border: none; background: transparent; color: var(--muted);
    padding: 5px 11px; border-radius: 7px; font-size: 12.5px; font-weight: 700; transition: all 0.15s ease;
  }}
  .sort-btn:hover {{ color: var(--text); }}
  .sort-btn.active {{ background: var(--accent); color: #061320; }}
  .pill.time-fresh {{ color: var(--green); background: var(--green-soft); border-color: rgba(34,197,94,0.32); }}
  .pill.time-recent {{ color: var(--accent); background: var(--accent-soft); border-color: transparent; }}
  .pill.time-older {{ color: var(--muted); background: var(--surface-2); border-color: var(--border); }}
  .dup-time {{ font-size: 11.5px; color: var(--muted); margin-right: 4px; }}
  .search {{
    background: var(--code-bg); color: var(--text); border: 1px solid var(--border);
    border-radius: 9px; padding: 7px 12px; font-size: 13px; min-width: 220px; outline: none;
  }}
  .search:focus {{ border-color: var(--accent); }}
  .list {{ display: flex; flex-direction: column; gap: 12px; }}
  .ev-card {{
    background: var(--surface); border: 1px solid var(--border); border-radius: 15px;
    padding: 16px 18px; box-shadow: var(--shadow); transition: border-color 0.15s ease, opacity 0.15s ease;
  }}
  .ev-card:hover {{ border-color: var(--accent); }}
  .ev-card.hot {{ border-left: 4px solid var(--amber); }}
  .ev-card.read {{ opacity: 0.52; }}
  .ev-top {{ display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 8px; margin-bottom: 6px; }}
  .ev-pills {{ display: flex; gap: 6px; flex-wrap: wrap; align-items: center; }}
  .pill {{
    display: inline-flex; align-items: center; gap: 4px; padding: 2px 9px; border-radius: 999px;
    font-size: 11.5px; font-weight: 700; background: var(--surface-2); border: 1px solid var(--border);
  }}
  .pill.amber {{ color: var(--amber); background: var(--amber-soft); border-color: transparent; }}
  .pill.green {{ color: var(--green); background: var(--green-soft); border-color: transparent; }}
  .pill.blue {{ color: var(--accent); background: var(--accent-soft); border-color: transparent; }}
  .pill.purple {{ color: var(--purple); background: var(--purple-soft); border-color: transparent; }}
  .pill.red {{ color: var(--red); background: var(--red-soft); border-color: transparent; }}
  .pill.teal {{ color: #2dd4bf; background: rgba(45,212,191,0.14); border-color: transparent; }}
  [data-theme="light"] .pill.teal {{ color: #0f766e; background: rgba(15,118,110,0.10); }}
  .pill.sig-btn {{ cursor: pointer; transition: border-color 0.15s ease, color 0.15s ease; }}
  .pill.sig-btn:hover {{ border-color: var(--accent); color: var(--accent); }}
  .pill.sig-high {{ color: var(--amber); background: var(--amber-soft); border-color: rgba(245,158,11,0.35); }}
  .pill.match-pill {{ color: var(--green); background: var(--green-soft); border-color: rgba(34,197,94,0.35); }}
  .ev-card.pref-hit {{ border-color: rgba(56,189,248,0.45); }}
  .info-panel {{
    display: none; background: var(--surface); border: 1px solid var(--purple); border-radius: 14px;
    padding: 16px 18px; margin-bottom: 16px; box-shadow: var(--shadow);
  }}
  .info-panel.open {{ display: block; }}
  .formula-box {{
    margin: 10px 0 12px; padding: 10px 14px; border-radius: 10px;
    background: var(--code-bg); border: 1px solid var(--border);
    font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 13px; font-weight: 700;
    color: var(--accent); overflow-x: auto;
  }}
  .factor-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 10px; }}
  .factor-card {{
    background: var(--surface-2); border: 1px solid var(--border); border-radius: 11px; padding: 10px 12px;
    font-size: 12.3px; color: var(--muted); line-height: 1.5;
  }}
  .factor-card strong {{ display: block; color: var(--text); font-size: 12.8px; margin-bottom: 3px; }}
  .tier-row {{
    display: flex; gap: 8px; flex-wrap: wrap; align-items: center; margin-top: 12px; padding-top: 10px;
    border-top: 1px dashed var(--border); font-size: 12.2px; color: var(--muted);
  }}
  .pref-panel {{
    background: var(--surface); border: 1px solid var(--border); border-radius: 14px;
    padding: 13px 15px; margin-bottom: 14px; box-shadow: var(--shadow);
  }}
  .pref-head {{
    display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 8px;
    margin-bottom: 10px;
  }}
  .pref-row {{ display: flex; gap: 7px; flex-wrap: wrap; align-items: center; margin-top: 8px; }}
  .pref-lbl {{ font-size: 12px; font-weight: 700; color: var(--muted); min-width: 66px; }}
  .preset-btn {{
    cursor: pointer; border: 1px solid var(--border); background: var(--code-bg); color: var(--text);
    padding: 5px 10px; border-radius: 8px; font-size: 12px; font-weight: 700; transition: all 0.15s ease;
  }}
  .preset-btn:hover {{ border-color: var(--accent); color: var(--accent); }}
  .preset-btn.active {{ background: var(--purple-soft); color: var(--purple); border-color: var(--purple); }}
  .topic-chip {{
    cursor: pointer; border: 1px solid var(--border); background: var(--surface-2); color: var(--text);
    padding: 5px 11px; border-radius: 999px; font-size: 12.2px; font-weight: 700;
    display: inline-flex; align-items: center; gap: 4px; transition: all 0.15s ease;
  }}
  .topic-chip:hover {{ border-color: var(--accent); }}
  .topic-chip.fav {{
    background: var(--green-soft); color: var(--green); border-color: var(--green);
    box-shadow: 0 0 0 1px rgba(34,197,94,0.18);
  }}
  .kw-input {{
    flex: 1; min-width: 220px; background: var(--code-bg); color: var(--text);
    border: 1px solid var(--border); border-radius: 9px; padding: 6px 11px; font-size: 12.5px; outline: none;
  }}
  .kw-input:focus {{ border-color: var(--accent); }}
  .ev-title {{ margin: 4px 0 6px; font-size: 16.5px; font-weight: 800; line-height: 1.38; }}
  .ev-title a {{ color: var(--text); text-decoration: none; }}
  .ev-title a:hover {{ color: var(--accent); text-decoration: underline; }}
  .ev-snip {{ font-size: 13.2px; color: var(--muted); margin: 0 0 8px; }}
  .ev-more {{ margin-top: 8px; padding-top: 8px; border-top: 1px dashed var(--border); }}
  .ev-more summary {{ cursor: pointer; font-size: 12.5px; font-weight: 700; color: var(--accent); user-select: none; }}
  .dup-list {{ margin: 8px 0 0; padding-left: 18px; display: flex; flex-direction: column; gap: 5px; font-size: 12.5px; }}
  .dup-list a {{ color: var(--text); text-decoration: none; }}
  .dup-list a:hover {{ color: var(--accent); text-decoration: underline; }}
  .mono {{ font-family: ui-monospace, SFMono-Regular, Menlo, monospace; }}
  .toast {{
    position: fixed; bottom: 20px; right: 20px; background: var(--green); color: #052010;
    font-weight: 800; padding: 10px 16px; border-radius: 12px; font-size: 13px;
    opacity: 0; transform: translateY(10px); transition: all 0.2s ease; pointer-events: none;
  }}
  .toast.show {{ opacity: 1; transform: translateY(0); }}
  .btn.accent {{ background: var(--accent); color: #061320; border-color: transparent; font-weight: 800; }}
  .btn.accent:hover {{ filter: brightness(1.08); color: #061320; }}
  .btn:disabled {{ opacity: 0.6; cursor: wait; }}
  .refresh-panel {{
    display: none; background: var(--surface); border: 1px solid var(--accent); border-radius: 14px;
    padding: 14px 16px; margin-bottom: 16px; box-shadow: var(--shadow);
  }}
  .refresh-panel.open {{ display: block; }}
  .refresh-row {{ display: flex; gap: 8px; flex-wrap: wrap; align-items: center; margin-top: 10px; }}
  .tok-input {{
    flex: 1; min-width: 240px; background: var(--code-bg); color: var(--text);
    border: 1px solid var(--border); border-radius: 9px; padding: 7px 11px;
    font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 12.5px; outline: none;
  }}
  .tok-input:focus {{ border-color: var(--accent); }}
  .status-bar {{
    display: none; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 8px;
    background: var(--accent-soft); border: 1px solid var(--accent); border-radius: 12px;
    padding: 10px 14px; margin-bottom: 16px; font-size: 13px; font-weight: 700; color: var(--accent);
  }}
  .status-bar.show {{ display: flex; }}
</style>
</head>
<body>
<div class="wrap">
  <nav class="demo-nav" id="hubNav" style="display:{'flex' if show_hub_nav else 'none'};">
    <a href="index.html">🏠 总览首页</a>
    <a href="markdown-it.html">Demo 1: markdown-it</a>
    <a href="rag-fiqa.html">Demo 2: 词法 RAG</a>
    <a href="hybrid-rag-fiqa.html">Demo 3: Hybrid RAG</a>
    <a href="pii-redactor.html">Demo 4: 隐私脱敏</a>
    <a href="news-dedup.html">Demo 5: 资讯去重评测</a>
    <a href="redact.html">🛡️ 脱敏工具</a>
    <a href="brief-sample.html" class="active">📰 今日早报示例</a>
  </nav>

  <header>
    <div>
      <div class="kicker">⚡ Daily Signal Brief · Dark Factory v2 (0 Token · 纯本地实时去重 · 多主题动态推荐)</div>
      <h1 id="pageTitle"></h1>
      <div class="sub" id="pageSub"></div>
    </div>
    <div class="controls">
      <button class="btn accent" id="refreshNowBtn">🔄 立即更新</button>
      <button class="btn" id="refreshCfgBtn" title="配置一键刷新 Token">⚙️</button>
      <button class="btn" id="signalInfoBtn">ℹ️ Signal 算法说明</button>
      <button class="btn primary" id="copyLlmBtn">📋 复制 Top 15 喂给 AI 总结</button>
      <button class="btn" id="themeBtn">浅色 Light</button>
    </div>
  </header>

  <div class="status-bar" id="refreshStatusBar">
    <span id="refreshStatusText">⏳ 正在云端抓取最新新闻...</span>
    <span class="mono" id="refreshTimer" style="font-size:12px;">0s</span>
  </div>

  <section class="info-panel" id="signalInfoPanel">
    <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:8px;">
      <strong style="font-size:14.5px;">📐 什么是 Signal（信号分）？—— 纯本地实时推荐算法透明拆解（0 Token）</strong>
      <button class="btn" id="closeInfoBtn" style="padding:3px 9px; font-size:12px;">✕ 关闭</button>
    </div>
    <div style="font-size:12.8px; color:var(--muted); margin-top:6px;">
      <code>Signal</code> 衡量<b>「一条事件有多值得你优先阅读」</b>。系统先用 Dark Factory 进化出的去重聚类引擎把跨媒体重复报道合并为单一事件，再按下面 4 项因子实时相乘打分；当你调整下方<b>关注主题</b>或<b>自定义关键词</b>时，浏览器会在 1 毫秒内动态重算全站每一条新闻的 Signal 分并重排推荐：
    </div>
    <div class="formula-box">
      Signal = 多源共振 × 媒体权威权重 × 核心词与个人偏好加权（主题 + 自定义词） × 时间新鲜度
    </div>
    <div class="factor-grid">
      <div class="factor-card">
        <strong>1. 🔥 多源共振（核心放大器）</strong>
        同一件事被越多篇、越多不同媒体同时报道，分值越高：单篇报道 <code>1.0×</code>，3 家媒体 5 篇约 <code>4.8×</code>，6 家媒体 15 篇可达 <code>8.2×</code>。
      </div>
      <div class="factor-card">
        <strong>2. 🏛️ 媒体权威权重</strong>
        按源头公信力预设基础权重：如美联储 <code>1.40</code>、WSJ / NYT / BBC / OpenAI / 华尔街见闻 <code>1.35</code>、STAT / The Block <code>1.30</code>、社区讨论源 <code>0.90</code>。
      </div>
      <div class="factor-card">
        <strong>3. 🎯 动态主题与关键词偏好（可定制）</strong>
        勾选你关注的主题后，主频道命中 <b>×2.20 (+120%)</b>，跨频道标题语义命中 <b>×1.60 (+60%)</b>，其余主题柔降至 <code>0.40×</code>；自定义关注词每命中 1 词额外 <b>+80%</b>（上限 +200%）。
      </div>
      <div class="factor-card">
        <strong>4. ⏱️ 时间新鲜度</strong>
        刚发布的突发拿满分 <code>1.00×</code>，随发布时长平滑衰减（最低保底 <code>0.65×</code>），确保重要深度报道不会过快沉底。
      </div>
    </div>
    <div class="tier-row">
      <strong style="color:var(--text);">分值速查：</strong>
      <span class="pill mono">1.0 – 2.2 普通单源快讯</span>
      <span class="pill blue mono">2.3 – 6.0 重点焦点 / 偏好命中</span>
      <span class="pill amber mono">6.0+ 跨源刷屏级大事件</span>
      <span style="margin-left:auto;">💡 鼠标悬停在任意卡片的 <code>Signal X.X</code> 上，可查看该条新闻的实时逐项拆解公式。</span>
    </div>
  </section>

  <section class="refresh-panel" id="refreshPanel">
    <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:8px;">
      <strong style="font-size:14px;">⚡ 随时一键触发云端抓取最新新闻（0 Token · 约 30 秒自动刷新本页）</strong>
      <button class="btn" id="closePanelBtn" style="padding:3px 9px; font-size:12px;">✕ 关闭</button>
    </div>
    <div style="font-size:12.5px; color:var(--muted); margin-top:6px;">
      <b>方式 A（推荐，一次配置以后永久一键原地刷新）：</b>
      点此 <a href="https://github.com/settings/personal-access-tokens/new" target="_blank" rel="noopener noreferrer" style="color:var(--accent); font-weight:700;">新建 Fine-Grained Token ↗</a>（仅勾选仓库 <code>dark-factory-showcase</code> 的 <code>Actions: Read and write</code> 权限），粘贴到下方。Token <b>只存在你当前浏览器本地</b>，绝不上传服务器。
    </div>
    <div class="refresh-row">
      <input class="tok-input" id="patInput" type="password" placeholder="粘贴 github_pat_...（仅存本地 localStorage）" />
      <button class="btn accent" id="saveAndRunBtn">💾 保存并立即更新</button>
      <button class="btn" id="clearPatBtn">🗑️ 清除本地 Token</button>
    </div>
    <div class="refresh-row" style="padding-top:10px; border-top:1px dashed var(--border);">
      <span style="font-size:12.5px; color:var(--muted);"><b>方式 B（免配置）：</b></span>
      <a class="btn" id="ghDispatchLink" href="https://github.com/ChengTang1205/dark-factory-showcase/actions/workflows/update-brief.yml" target="_blank" rel="noopener noreferrer">🔗 去 GitHub 点 Run workflow ↗</a>
      <button class="btn" id="watchLatestBtn">👀 监听云端构建完成后自动刷新</button>
      <button class="btn" id="hardReloadBtn">♻️ 强制拉取线上最新缓存</button>
    </div>
  </section>

  <section class="kpi-grid" id="kpiGrid"></section>

  <section class="pref-panel" id="prefPanel">
    <div class="pref-head">
      <div style="display:flex; align-items:center; gap:8px; flex-wrap:wrap;">
        <strong style="font-size:13.8px;">🎯 个性化主题与推荐权重</strong>
        <span class="pill blue" id="prefStatusPill">综合全景（均衡推荐）</span>
      </div>
      <div style="display:flex; align-items:center; gap:10px; flex-wrap:wrap;">
        <label style="font-size:12.3px; color:var(--muted); display:inline-flex; gap:5px; align-items:center; cursor:pointer;">
          <input type="checkbox" id="onlyFavToggle" /> 仅看我关注的主题
        </label>
        <button class="btn" id="resetPrefBtn" style="padding:3px 9px; font-size:11.8px;">↺ 重置默认</button>
      </div>
    </div>
    <div class="pref-row">
      <span class="pref-lbl">场景预设：</span>
      <div id="presetGroup" style="display:flex; gap:6px; flex-wrap:wrap;"></div>
    </div>
    <div class="pref-row">
      <span class="pref-lbl">重点主题：</span>
      <div id="topicPrefGroup" style="display:flex; gap:6px; flex-wrap:wrap;"></div>
    </div>
    <div class="pref-row">
      <span class="pref-lbl">关注词加权：</span>
      <input class="kw-input" id="customKwInput" type="text" placeholder="输入你重点关注的公司/话题（逗号分隔，如: Nvidia, 黄金, Claude, 降息, Bitcoin）→ 实时 +80% Signal" />
    </div>
  </section>

  <section class="toolbar">
    <div class="tabs" id="catTabs"></div>
    <div style="display:flex; gap:10px; align-items:center; flex-wrap:wrap;">
      <div class="sort-group" id="sortGroup" role="group" aria-label="排序方式">
        <button class="sort-btn" data-sort="time">🕒 最新时间优先</button>
        <button class="sort-btn" data-sort="signal">🔥 推荐信号优先</button>
      </div>
      <label style="font-size:12.5px; color:var(--muted); display:inline-flex; gap:5px; align-items:center; cursor:pointer;">
        <input type="checkbox" id="multiOnly" /> 仅看多源共振热点 (≥2 报道)
      </label>
      <input class="search" id="searchBox" type="search" placeholder="搜索关键词（如 Nvidia / Fed / 黄金）..." />
    </div>
  </section>

  <section class="list" id="eventList"></section>
</div>
<div class="toast" id="toast"></div>

<script id="brief-data" type="application/json">{safe_json}</script>
<script>
const D = JSON.parse(document.getElementById("brief-data").textContent);
let activeCat = "all";
let query = "";
let multiOnly = false;
const SORT_KEY = "daily_brief_sort_v1";
const PREF_KEY = "daily_brief_prefs_v1";
let sortMode = localStorage.getItem(SORT_KEY) === "signal" ? "signal" : "time";
const readIds = new Set(JSON.parse(localStorage.getItem("daily_brief_read_v1") || "[]"));

const TOPIC_ORDER = ["finance", "ai_tech", "world", "science", "crypto", "cn"];
const CAT_META = {{
  all:     {{ label: "🔥 全部主题", short: "全部", cls: "blue" }},
  finance: {{ label: "📈 金融 / 宏观", short: "金融宏观", cls: "green" }},
  ai_tech: {{ label: "🤖 AI / 科技", short: "AI科技", cls: "blue" }},
  world:   {{ label: "🌍 全球要闻", short: "全球要闻", cls: "red" }},
  science: {{ label: "🧬 科学 / 医药", short: "科学医药", cls: "teal" }},
  crypto:  {{ label: "🪙 Web3 / 加密", short: "Web3加密", cls: "amber" }},
  cn:      {{ label: "🇨🇳 中文商业科技", short: "中文商业", cls: "purple" }},
}};

const PRESETS = [
  {{ id: "all",     label: "✨ 综合全景",     topics: [],                         kws: "" }},
  {{ id: "finance", label: "💼 金融投研",     topics: ["finance", "world", "cn"], kws: "" }},
  {{ id: "ai",      label: "🤖 AI 与硬科技",  topics: ["ai_tech", "science"],     kws: "" }},
  {{ id: "crypto",  label: "🪙 Web3 加密",    topics: ["crypto", "finance"],      kws: "" }},
  {{ id: "science", label: "🧬 科学医药前沿", topics: ["science", "ai_tech"],     kws: "" }},
  {{ id: "cn",      label: "🇨🇳 中文商业焦点", topics: ["cn", "finance", "ai_tech"], kws: "" }},
];

function loadPrefs() {{
  try {{
    const p = JSON.parse(localStorage.getItem(PREF_KEY) || "{{}}");
    return {{
      favTopics: Array.isArray(p.favTopics) ? p.favTopics.filter(t => TOPIC_ORDER.includes(t)) : [],
      onlyFav: !!p.onlyFav,
      customKwRaw: typeof p.customKwRaw === "string" ? p.customKwRaw : "",
      preset: typeof p.preset === "string" ? p.preset : "all",
    }};
  }} catch (_) {{
    return {{ favTopics: [], onlyFav: false, customKwRaw: "", preset: "all" }};
  }}
}}
let prefs = loadPrefs();
function savePrefs() {{ localStorage.setItem(PREF_KEY, JSON.stringify(prefs)); }}

function parseCustomKws(raw) {{
  return String(raw || "")
    .split(/[,，、;；\\n]+/)
    .map(s => s.trim().toLowerCase())
    .filter(Boolean)
    .slice(0, 15);
}}
function matchKeyword(textLower, kw) {{
  if (/^[a-z0-9_.\\-&+]+$/i.test(kw) && kw.length <= 4) {{
    const escaped = kw.replace(/[.*+?^${{}}()|[\\]\\\\]/g, "\\\\$&");
    return new RegExp(`(?<![a-z0-9])${{escaped}}(?![a-z0-9])`, "i").test(textLower);
  }}
  return textLower.includes(kw);
}}

function esc(s) {{ return String(s ?? "").replace(/[&<>"']/g, c => ({{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}})[c]); }}
function toast(msg) {{
  const el = document.getElementById("toast"); el.textContent = msg; el.classList.add("show");
  clearTimeout(window._tt); window._tt = setTimeout(() => el.classList.remove("show"), 2600);
}}

function pad2(n) {{ return String(n).padStart(2, "0"); }}
function fmtExactTime(ts) {{
  if (!ts) return "";
  const d = new Date(ts * 1000);
  return `${{pad2(d.getMonth() + 1)}}-${{pad2(d.getDate())}} ${{pad2(d.getHours())}}:${{pad2(d.getMinutes())}}`;
}}
function fmtRelTime(ts) {{
  if (!ts) return "时间未知";
  const nowSec = Math.max(Date.now() / 1000, D.generated_ts || 0);
  const diff = Math.max(0, Math.floor(nowSec - ts));
  if (diff < 60) return "刚刚";
  if (diff < 3600) return `${{Math.floor(diff / 60)}} 分钟前`;
  if (diff < 86400) return `${{Math.floor(diff / 3600)}} 小时前`;
  return `${{Math.floor(diff / 86400)}} 天前`;
}}
function fmtTimePill(ts) {{
  if (!ts) return "🕒 时间未知";
  return `🕒 ${{fmtRelTime(ts)}} · ${{fmtExactTime(ts)}}`;
}}
function timePillClass(ts) {{
  if (!ts) return "time-older";
  const nowSec = Math.max(Date.now() / 1000, D.generated_ts || 0);
  const ageMin = Math.max(0, (nowSec - ts) / 60);
  if (ageMin <= 60) return "time-fresh";
  if (ageMin <= 360) return "time-recent";
  return "time-older";
}}

function computeSignal(ev, customKws) {{
  const nowSec = Math.max(Date.now() / 1000, D.generated_ts || 0);
  const ageH = ev.published_ts > 0 ? Math.max(0, (nowSec - ev.published_ts) / 3600) : 12;
  const recency = 1.0 / (1.0 + ageH / 24.0);
  const freshFactor = 0.65 + 0.35 * recency;

  const resonance = ev.resonance || 1.0;
  const avgWeight = ev.avg_weight || 1.0;
  const baseKwFactor = 1.0 + Math.min(0.6, (ev.base_kw_hits || 0) * 0.12);

  const evTopics = (ev.topics && ev.topics.length) ? ev.topics : [ev.category];
  let topicFactor = 1.0;
  let topicMatchType = "none";
  if (prefs.favTopics.length > 0) {{
    if (prefs.favTopics.includes(ev.category)) {{
      topicFactor = 2.20;
      topicMatchType = "primary";
    }} else if (evTopics.some(t => prefs.favTopics.includes(t))) {{
      topicFactor = 1.60;
      topicMatchType = "cross";
    }} else {{
      topicFactor = 0.40;
    }}
  }}

  const matchedKws = [];
  if (customKws.length > 0) {{
    const hay = (ev.title + " " + ev.snippet).toLowerCase();
    for (const kw of customKws) {{
      if (matchKeyword(hay, kw)) matchedKws.push(kw);
    }}
  }}
  const userKwFactor = 1.0 + Math.min(2.0, matchedKws.length * 0.80);
  const seenFactor = (ev.seen_before && ev.count < 3) ? 0.45 : 1.0;

  const score = resonance * avgWeight * baseKwFactor * topicFactor * userKwFactor * freshFactor * seenFactor;
  const parts = [
    `共振 ${{resonance.toFixed(2)}}`,
    `权威 ${{avgWeight.toFixed(2)}}`,
    `核心词 ${{baseKwFactor.toFixed(2)}}`,
  ];
  if (prefs.favTopics.length > 0) parts.push(`主题偏好 ${{topicFactor.toFixed(2)}}`);
  if (matchedKws.length > 0) parts.push(`关注词 ${{userKwFactor.toFixed(2)}}`);
  parts.push(`新鲜度 ${{freshFactor.toFixed(2)}}`);
  if (seenFactor < 1) parts.push(`昨日降权 0.45`);
  const breakdown = `Signal ${{score.toFixed(1)}} = ${{parts.join(" × ")}}（点击查看算法说明）`;

  return {{
    score,
    topicMatchType,
    matchedKws,
    breakdown,
    isPrefHit: topicMatchType !== "none" || matchedKws.length > 0,
  }};
}}

function syncSortButtons() {{
  document.querySelectorAll("#sortGroup .sort-btn").forEach(b => {{
    b.classList.toggle("active", b.dataset.sort === sortMode);
  }});
}}

function getVisibleEvents() {{
  const q = query.trim().toLowerCase();
  const customKws = parseCustomKws(prefs.customKwRaw);
  const scored = [];
  for (const ev of D.events) {{
    if (activeCat !== "all" && ev.category !== activeCat) continue;
    if (multiOnly && ev.count < 2) continue;
    const sig = computeSignal(ev, customKws);
    if (prefs.onlyFav && prefs.favTopics.length > 0 && sig.topicMatchType === "none" && sig.matchedKws.length === 0) {{
      continue;
    }}
    if (q) {{
      const hay = (ev.title + " " + ev.snippet + " " + ev.sources.join(" ")).toLowerCase();
      if (!hay.includes(q)) continue;
    }}
    scored.push({{ ev, sig }});
  }}
  scored.sort((a, b) => {{
    if (sortMode === "time") {{
      const ta = a.ev.published_ts || 0;
      const tb = b.ev.published_ts || 0;
      if (tb !== ta) return tb - ta;
      return (b.sig.score - a.sig.score) || (b.ev.count - a.ev.count);
    }}
    if (Math.abs(b.sig.score - a.sig.score) > 1e-6) return b.sig.score - a.sig.score;
    if (b.ev.count !== a.ev.count) return b.ev.count - a.ev.count;
    return (b.ev.published_ts || 0) - (a.ev.published_ts || 0);
  }});
  return scored;
}}

function renderHeader() {{
  document.getElementById("pageTitle").textContent = D.title;
  document.getElementById("pageSub").innerHTML = `
    <span class="pill blue mono">${{esc(D.generated_at)}} (GMT+8)</span>
    <span class="pill green">${{D.feeds_ok}} / ${{D.feeds_total}} 实时订阅源 · ${{TOPIC_ORDER.length}} 大主题</span>
    <span class="pill purple mono">纯本地去重耗时: ${{D.dedup_ms.toFixed(1)}} ms (0 Token)</span>
    <span class="pill amber">🔄 每 30 分钟云端自动刷新</span>
  `;
  const st = D.stats;
  document.getElementById("kpiGrid").innerHTML = `
    <div class="kpi">
      <div class="kpi-lbl">原始抓取文章 · Raw Fetched</div>
      <div class="kpi-val mono">${{st.raw_fetched}}</div>
      <div class="kpi-sub">跨 ${{D.feeds_ok}} 个实时 RSS/Atom 源（6 大主题）</div>
    </div>
    <div class="kpi">
      <div class="kpi-lbl">自动剔除噪音 · Noise Filtered</div>
      <div class="kpi-val mono" style="color:var(--amber);">${{st.ads_filtered + st.duplicates_collapsed}}</div>
      <div class="kpi-sub">广告/水文 ${{st.ads_filtered}} 条 · 重复报道折叠 ${{st.duplicates_collapsed}} 条</div>
    </div>
    <div class="kpi">
      <div class="kpi-lbl">高信号独立事件 · Unique Events</div>
      <div class="kpi-val mono" style="color:var(--green);">${{st.unique_events}}</div>
      <div class="kpi-sub">信息流体积压缩 <b>-${{st.reduction_pct.toFixed(1)}}%</b></div>
    </div>
    <div class="kpi">
      <div class="kpi-lbl">多源共振热点 · Hot Multi-Source</div>
      <div class="kpi-val mono" style="color:var(--accent);">${{st.multi_source_events}}</div>
      <div class="kpi-sub">被 ≥2 篇报道同时聚焦的核心大事</div>
    </div>
  `;
}}

function renderPrefs() {{
  document.getElementById("presetGroup").innerHTML = PRESETS.map(p =>
    `<button class="preset-btn ${{prefs.preset === p.id ? "active" : ""}}" data-preset="${{p.id}}">${{p.label}}</button>`
  ).join("");
  document.getElementById("topicPrefGroup").innerHTML = TOPIC_ORDER.map(t => {{
    const isFav = prefs.favTopics.includes(t);
    return `<button class="topic-chip ${{isFav ? "fav" : ""}}" data-topic="${{t}}">${{isFav ? "⭐ " : ""}}${{CAT_META[t].label}}</button>`;
  }}).join("");
  document.getElementById("onlyFavToggle").checked = prefs.onlyFav;
  const kwEl = document.getElementById("customKwInput");
  if (kwEl.value !== prefs.customKwRaw) kwEl.value = prefs.customKwRaw;

  const customKws = parseCustomKws(prefs.customKwRaw);
  const statusEl = document.getElementById("prefStatusPill");
  if (!prefs.favTopics.length && !customKws.length) {{
    statusEl.textContent = "综合全景（6 主题均衡推荐）";
    statusEl.className = "pill blue";
  }} else {{
    const bits = [];
    if (prefs.favTopics.length) bits.push(`重点加权 ${{prefs.favTopics.length}} 个主题 (×2.2)`);
    if (customKws.length) bits.push(`${{customKws.length}} 个自定义词 (+80%)`);
    if (prefs.onlyFav && prefs.favTopics.length) bits.push("仅看已选");
    statusEl.textContent = bits.join(" · ");
    statusEl.className = "pill green";
  }}

  document.querySelectorAll("#presetGroup .preset-btn").forEach(btn => {{
    btn.addEventListener("click", () => {{
      const p = PRESETS.find(x => x.id === btn.dataset.preset);
      if (!p) return;
      prefs.preset = p.id;
      prefs.favTopics = [...p.topics];
      if (p.id === "all") {{
        prefs.onlyFav = false;
      }} else {{
        sortMode = "signal";
        localStorage.setItem(SORT_KEY, sortMode);
        toast(`🎯 已切换「${{p.label}}」，动态重算 Signal 并按推荐优先排序`);
      }}
      savePrefs();
      renderPrefs();
      renderList();
    }});
  }});

  document.querySelectorAll("#topicPrefGroup .topic-chip").forEach(btn => {{
    btn.addEventListener("click", () => {{
      const t = btn.dataset.topic;
      const i = prefs.favTopics.indexOf(t);
      if (i >= 0) prefs.favTopics.splice(i, 1); else prefs.favTopics.push(t);
      prefs.preset = prefs.favTopics.length === 0 ? "all" : "custom";
      if (prefs.favTopics.length > 0 && sortMode === "time") {{
        toast("⭐ 已动态更新 Signal 推荐分（切到「🔥 推荐信号优先」或勾选「仅看我关注的主题」立见重排）");
      }}
      savePrefs();
      renderPrefs();
      renderList();
    }});
  }});
}}

function renderTabs() {{
  const counts = {{ all: D.events.length }};
  for (const t of TOPIC_ORDER) counts[t] = 0;
  for (const ev of D.events) if (counts[ev.category] != null) counts[ev.category]++;
  document.getElementById("catTabs").innerHTML = ["all", ...TOPIC_ORDER].map(k =>
    `<button class="tab ${{activeCat === k ? "active" : ""}}" data-c="${{k}}">${{CAT_META[k].label}} (${{counts[k]}})</button>`
  ).join("");
  document.querySelectorAll("#catTabs .tab").forEach(b => b.addEventListener("click", () => {{ activeCat = b.dataset.c; renderTabs(); renderList(); }}));
}}

function renderList() {{
  syncSortButtons();
  const visible = getVisibleEvents();

  if (!visible.length) {{
    document.getElementById("eventList").innerHTML = `<div class="ev-card" style="color:var(--muted);">当前筛选或关注主题条件下暂无匹配事件，可取消勾选「仅看我关注的主题」或切换频道。</div>`;
    return;
  }}

  document.getElementById("eventList").innerHTML = visible.map(({{ ev, sig }}, idx) => {{
    const isHot = ev.count >= 2;
    const isRead = readIds.has(ev.id);
    const meta = CAT_META[ev.category] || {{ label: ev.category, cls: "blue" }};
    const tCls = timePillClass(ev.published_ts);
    const sigCls = sig.score >= 6 ? "sig-high" : (sig.score >= 2.3 ? "blue" : "");
    const prefBadges = [];
    if (sig.topicMatchType === "primary") prefBadges.push(`<span class="pill match-pill">⭐ 偏好主题 ×2.2</span>`);
    else if (sig.topicMatchType === "cross") prefBadges.push(`<span class="pill match-pill">⭐ 跨源主题命中 ×1.6</span>`);
    if (sig.matchedKws.length) prefBadges.push(`<span class="pill match-pill">🎯 命中: ${{esc(sig.matchedKws.slice(0, 3).join(", "))}}</span>`);

    const dupHtml = ev.others.length ? `
      <details class="ev-more">
        <summary>展开被自动折叠的其余 ${{ev.others.length}} 篇同事件报道（${{esc(ev.sources.join(" · "))}}）</summary>
        <ul class="dup-list">
          ${{ev.others.map(o => `<li>${{o.published_ts ? `<span class="dup-time mono">${{fmtExactTime(o.published_ts)}}</span>` : ""}}<span class="pill mono">${{esc(o.source)}}</span> <a href="${{esc(o.url)}}" target="_blank" rel="noopener noreferrer">${{esc(o.title)}} ↗</a></li>`).join("")}}
        </ul>
      </details>
    ` : "";
    return `
      <article class="ev-card ${{isHot ? "hot" : ""}} ${{sig.isPrefHit ? "pref-hit" : ""}} ${{isRead ? "read" : ""}}">
        <div class="ev-top">
          <div class="ev-pills">
            <span class="pill mono">#${{idx + 1}}</span>
            <span class="pill ${{tCls}} mono js-time" data-ts="${{ev.published_ts || 0}}" title="新闻最新更新时间">${{fmtTimePill(ev.published_ts)}}</span>
            <span class="pill ${{meta.cls}}">${{meta.label}}</span>
            <span class="pill mono">${{esc(ev.source)}}</span>
            ${{isHot ? `<span class="pill amber">🔥 ${{ev.count}} 篇同事件折叠 (${{ev.unique_sources}} 源)</span>` : ""}}
            ${{prefBadges.join("")}}
            ${{ev.seen_before ? `<span class="pill">昨日已推</span>` : ""}}
            <button type="button" class="pill mono sig-btn ${{sigCls}}" data-sig-help="1" title="${{esc(sig.breakdown)}}">Signal ${{sig.score.toFixed(1)}} ⓘ</button>
          </div>
          <button class="btn" style="padding:3px 9px; font-size:11.5px;" data-read="${{esc(ev.id)}}">${{isRead ? "↺ 标为未读" : "✓ 已读"}}</button>
        </div>
        <h3 class="ev-title"><a href="${{esc(ev.url)}}" target="_blank" rel="noopener noreferrer">${{esc(ev.title)}} ↗</a></h3>
        <p class="ev-snip">${{esc(ev.snippet)}}</p>
        ${{dupHtml}}
      </article>
    `;
  }}).join("");

  document.querySelectorAll("[data-read]").forEach(btn => {{
    btn.addEventListener("click", () => {{
      const id = btn.dataset.read;
      if (readIds.has(id)) readIds.delete(id); else readIds.add(id);
      localStorage.setItem("daily_brief_read_v1", JSON.stringify([...readIds]));
      renderList();
    }});
  }});
  document.querySelectorAll("[data-sig-help]").forEach(btn => {{
    btn.addEventListener("click", () => {{
      const panel = document.getElementById("signalInfoPanel");
      panel.classList.add("open");
      panel.scrollIntoView({{ behavior: "smooth", block: "nearest" }});
    }});
  }});
}}

document.getElementById("signalInfoBtn").addEventListener("click", () => {{
  document.getElementById("signalInfoPanel").classList.toggle("open");
}});
document.getElementById("closeInfoBtn").addEventListener("click", () => {{
  document.getElementById("signalInfoPanel").classList.remove("open");
}});
document.getElementById("onlyFavToggle").addEventListener("change", e => {{
  prefs.onlyFav = e.target.checked;
  if (prefs.onlyFav && prefs.favTopics.length === 0) {{
    toast("💡 请先在上方点击勾选 1 个或多个「重点主题」");
  }}
  savePrefs();
  renderPrefs();
  renderList();
}});
document.getElementById("customKwInput").addEventListener("input", e => {{
  prefs.customKwRaw = e.target.value;
  savePrefs();
  renderPrefs();
  renderList();
}});
document.getElementById("resetPrefBtn").addEventListener("click", () => {{
  prefs = {{ favTopics: [], onlyFav: false, customKwRaw: "", preset: "all" }};
  savePrefs();
  renderPrefs();
  renderList();
  toast("↺ 已恢复综合全景默认推荐");
}});

document.querySelectorAll("#sortGroup .sort-btn").forEach(btn => {{
  btn.addEventListener("click", () => {{
    sortMode = btn.dataset.sort;
    localStorage.setItem(SORT_KEY, sortMode);
    renderList();
  }});
}});
setInterval(() => {{
  document.querySelectorAll(".js-time").forEach(el => {{
    const ts = Number(el.dataset.ts || 0);
    if (ts) el.textContent = fmtTimePill(ts);
  }});
}}, 60000);

document.getElementById("searchBox").addEventListener("input", e => {{ query = e.target.value; renderList(); }});
document.getElementById("multiOnly").addEventListener("change", e => {{ multiOnly = e.target.checked; renderList(); }});
document.getElementById("themeBtn").addEventListener("click", () => {{
  const cur = document.documentElement.getAttribute("data-theme");
  const nxt = cur === "dark" ? "light" : "dark";
  document.documentElement.setAttribute("data-theme", nxt);
  document.getElementById("themeBtn").textContent = nxt === "dark" ? "浅色 Light" : "深色 Dark";
}});
document.getElementById("copyLlmBtn").addEventListener("click", async () => {{
  const top15 = getVisibleEvents().slice(0, 15).map(({{ ev, sig }}, i) => {{
    const tsStr = ev.published_ts ? ` | ${{fmtExactTime(ev.published_ts)}}` : "";
    const meta = CAT_META[ev.category] || {{ short: ev.category }};
    return `${{i+1}}. [${{meta.short}} | Signal ${{sig.score.toFixed(1)}} | ${{ev.count}} 篇报道 | ${{ev.source}}${{tsStr}}] ${{ev.title}}\\n   摘要: ${{ev.snippet.slice(0, 180)}}`;
  }}).join("\\n");
  const modeLabel = sortMode === "time" ? "按最新时间排序" : "按动态推荐 Signal 排序";
  const prefNote = prefs.favTopics.length ? `（用户重点关注：${{prefs.favTopics.map(t => CAT_META[t].short).join("、")}}）` : "";
  const prompt = `请根据以下已由本地引擎去重浓缩的今日 Top 15 高信号事件（${{modeLabel}}${{prefNote}}），用中文为我生成一份 300 字以内的核心要点晨报（按主题分组）：\\n\\n` + top15;
  try {{ await navigator.clipboard.writeText(prompt); toast("✅ 已复制当前排序与偏好的 Top 15 提示词，直接发给 AI 省 95% Token！"); }} catch (_) {{}}
}});

// ---- On-Demand Cloud Refresh (GitHub Actions workflow_dispatch + Live Polling) ----
const GH_OWNER = "ChengTang1205";
const GH_REPO = "dark-factory-showcase";
const GH_WORKFLOW = "update-brief.yml";
const PAT_KEY = "daily_brief_gh_pat_v1";
const RUNS_API = `https://api.github.com/repos/${{GH_OWNER}}/${{GH_REPO}}/actions/workflows/${{GH_WORKFLOW}}/runs?per_page=1`;
const DISPATCH_API = `https://api.github.com/repos/${{GH_OWNER}}/${{GH_REPO}}/actions/workflows/${{GH_WORKFLOW}}/dispatches`;

function setRefreshStatus(msg, show = true) {{
  const bar = document.getElementById("refreshStatusBar");
  document.getElementById("refreshStatusText").textContent = msg;
  bar.classList.toggle("show", show);
}}

async function getLatestRun(pat) {{
  const headers = {{ "Accept": "application/vnd.github+json" }};
  if (pat) headers["Authorization"] = `Bearer ${{pat}}`;
  const resp = await fetch(`${{RUNS_API}}&_t=${{Date.now()}}`, {{ headers, cache: "no-store" }});
  if (!resp.ok) return null;
  const data = await resp.json();
  return (data.workflow_runs && data.workflow_runs[0]) || null;
}}

async function pollUntilDeployed(prevRunId, pat) {{
  const btn = document.getElementById("refreshNowBtn");
  btn.disabled = true;
  const startMs = Date.now();
  const timerId = setInterval(() => {{
    document.getElementById("refreshTimer").textContent = `${{Math.floor((Date.now() - startMs) / 1000)}}s`;
  }}, 1000);

  let targetId = null;
  try {{
    for (let i = 0; i < 45; i++) {{
      await new Promise(r => setTimeout(r, 3000));
      const run = await getLatestRun(pat);
      if (!run) continue;
      if (!targetId && run.id !== prevRunId) targetId = run.id;
      if (targetId && run.id === targetId) {{
        if (run.status === "completed") {{
          clearInterval(timerId);
          if (run.conclusion === "success") {{
            setRefreshStatus("✅ 云端抓取与去重已完成！正在加载最新早报...");
            await new Promise(r => setTimeout(r, 2000));
            const base = location.href.split("?")[0];
            location.replace(`${{base}}?_r=${{Date.now()}}`);
            return;
          }} else {{
            setRefreshStatus(`⚠️ 云端任务结束状态: ${{run.conclusion}}，请查看 GitHub Actions 日志`);
            btn.disabled = false;
            return;
          }}
        }} else {{
          setRefreshStatus(`⏳ 云端正在拉取 ${{D.feeds_total}} 源并去重部署（状态: ${{run.status}}）...`);
        }}
      }}
    }}
    setRefreshStatus("⚠️ 等待超时，可点击「强制拉取线上最新缓存」查看结果");
  }} finally {{
    clearInterval(timerId);
    btn.disabled = false;
  }}
}}

async function triggerCloudRefresh(pat) {{
  const btn = document.getElementById("refreshNowBtn");
  btn.disabled = true;
  setRefreshStatus(`🚀 正在触发 GitHub 云端抓取 ${{D.feeds_total}} 个实时新闻源...`);
  try {{
    const prev = await getLatestRun(pat);
    const prevId = prev ? prev.id : null;
    const resp = await fetch(DISPATCH_API, {{
      method: "POST",
      headers: {{
        "Accept": "application/vnd.github+json",
        "Authorization": `Bearer ${{pat}}`,
        "Content-Type": "application/json",
      }},
      body: JSON.stringify({{ ref: "main" }}),
    }});
    if (resp.status === 204 || resp.ok) {{
      document.getElementById("refreshPanel").classList.remove("open");
      toast("🚀 已触发云端刷新，约 30 秒后自动更新页面！");
      setRefreshStatus(`⏳ 已提交云端任务，正在抓取 ${{D.feeds_total}} 源并去重（约 30 秒）...`);
      await pollUntilDeployed(prevId, pat);
    }} else if (resp.status === 401) {{
      setRefreshStatus("❌ HTTP 401：Token 本身无效或已过期，请检查复制是否完整。");
      document.getElementById("refreshPanel").classList.add("open");
      btn.disabled = false;
    }} else if (resp.status === 403) {{
      let detail = "";
      try {{ const j = await resp.json(); if (j && j.message) detail = ` (${{j.message}})`; }} catch (_) {{}}
      setRefreshStatus(`❌ HTTP 403 权限不足${{detail}}：请在 Token 设置中选「Only select repositories → dark-factory-showcase」并开启「Actions: Read and write」。`);
      document.getElementById("refreshPanel").classList.add("open");
      btn.disabled = false;
    }} else {{
      setRefreshStatus(`⚠️ 触发失败 (HTTP ${{resp.status}})，可改用下方 GitHub 快捷链接。`);
      btn.disabled = false;
    }}
  }} catch (err) {{
    setRefreshStatus(`⚠️ 网络请求失败: ${{err.message}}`);
    btn.disabled = false;
  }}
}}

function syncRefreshBtnLabel() {{
  const hasPat = !!localStorage.getItem(PAT_KEY);
  document.getElementById("refreshNowBtn").textContent = hasPat ? "🔄 立即更新" : "🔄 立即更新";
  document.getElementById("patInput").value = localStorage.getItem(PAT_KEY) || "";
}}

document.getElementById("refreshNowBtn").addEventListener("click", () => {{
  const pat = (localStorage.getItem(PAT_KEY) || "").trim();
  if (pat) {{
    triggerCloudRefresh(pat);
  }} else {{
    document.getElementById("refreshPanel").classList.toggle("open");
  }}
}});
document.getElementById("refreshCfgBtn").addEventListener("click", () => {{
  document.getElementById("refreshPanel").classList.toggle("open");
}});
document.getElementById("closePanelBtn").addEventListener("click", () => {{
  document.getElementById("refreshPanel").classList.remove("open");
}});
document.getElementById("saveAndRunBtn").addEventListener("click", () => {{
  const pat = document.getElementById("patInput").value.trim();
  if (!pat) {{ toast("请先粘贴 GitHub Fine-Grained Token"); return; }}
  localStorage.setItem(PAT_KEY, pat);
  syncRefreshBtnLabel();
  triggerCloudRefresh(pat);
}});
document.getElementById("clearPatBtn").addEventListener("click", () => {{
  localStorage.removeItem(PAT_KEY);
  syncRefreshBtnLabel();
  toast("🗑️ 已清除本地保存的 Token");
}});
document.getElementById("watchLatestBtn").addEventListener("click", async () => {{
  document.getElementById("refreshPanel").classList.remove("open");
  const prev = await getLatestRun(null);
  setRefreshStatus("👀 正在监听新的云端刷新任务完成（去 GitHub 点 Run workflow 后此处将自动刷新）...");
  await pollUntilDeployed(prev ? prev.id : null, null);
}});
document.getElementById("hardReloadBtn").addEventListener("click", () => {{
  const base = location.href.split("?")[0];
  location.replace(`${{base}}?_r=${{Date.now()}}`);
}});
syncRefreshBtnLabel();

renderHeader();
renderPrefs();
renderTabs();
renderList();
</script>
</body>
</html>"""


def run_brief(
    feeds_path: Path,
    out_html: Path,
    out_md: Path | None = None,
    use_seen: bool = True,
    show_hub_nav: bool = False,
) -> dict:
    cfg = json.loads(feeds_path.read_text(encoding="utf-8"))
    feeds = cfg.get("feeds", [])
    max_per_feed = int(cfg.get("max_items_per_feed", 20))
    max_age_sec = float(cfg.get("max_age_hours", 48)) * 3600.0
    boost_patterns = [_compile_kw_pattern(k) for k in cfg.get("boost_keywords", []) if k.strip()]
    topic_patterns = {
        topic: [_compile_kw_pattern(k) for k in kws if k.strip()]
        for topic, kws in cfg.get("topic_keywords", {}).items()
    }
    mute_kws = [k.lower() for k in cfg.get("mute_keywords", [])]

    raw_articles: list[dict] = []
    feeds_ok = 0
    with concurrent.futures.ThreadPoolExecutor(max_workers=14) as ex:
        futs = [ex.submit(_fetch_one_feed, f, max_per_feed) for f in feeds]
        for fut in concurrent.futures.as_completed(futs):
            name, items, err = fut.result()
            if not err and items:
                feeds_ok += 1
                raw_articles.extend(items)

    now = time.time()
    ads_filtered = 0
    stale_filtered = 0
    clean_articles: list[dict] = []
    seen_urls: set[str] = set()
    for a in raw_articles:
        if a["url"] in seen_urls:
            continue
        seen_urls.add(a["url"])
        low = f"{a['title']} {a['snippet']}".lower()
        if any(mk in low for mk in mute_kws):
            ads_filtered += 1
            continue
        if a["published_ts"] > 0 and (now - a["published_ts"]) > max_age_sec:
            stale_filtered += 1
            continue
        clean_articles.append(a)

    # Deduplicate & cluster with Dark Factory evolved engine
    news_items = [
        NewsItem(
            id=a["id"],
            title=a["title"],
            text=a["text"],
            source=a["source"],
            url=a["url"],
            published_ts=a["published_ts"],
        )
        for a in clean_articles
    ]
    by_id = {a["id"]: a for a in clean_articles}
    dedup = NewsDeduplicator()
    t0 = time.perf_counter()
    clusters: list[EventCluster] = dedup.cluster(news_items)
    dedup_ms = (time.perf_counter() - t0) * 1000.0

    seen_path = Path.home() / ".daily_brief_seen.json"
    seen_map = _load_seen(seen_path) if use_seen else {}

    events: list[dict] = []
    for cl in clusters:
        rep = by_id[cl.representative_id]
        members = [by_id[mid] for mid in cl.member_ids]
        others = [m for m in members if m["id"] != rep["id"]]
        unique_sources = sorted({m["source"] for m in members})

        # Signal score components: multi-source resonance + feed authority + keyword boost + freshness
        combined_titles = " ".join(m["title"] for m in members)
        kw_hits = sum(1 for pat in boost_patterns if pat.search(combined_titles))
        avg_weight = sum(m["feed_weight"] for m in members) / len(members)
        newest_ts = max((m["published_ts"] for m in members), default=0.0)
        age_h = max(0.0, (now - newest_ts) / 3600.0) if newest_ts > 0 else 12.0
        recency = 1.0 / (1.0 + age_h / 24.0)
        resonance = 1.0 + 1.15 * math.log2(len(members)) + 0.55 * max(0, len(unique_sources) - 1)
        base_kw_factor = 1.0 + min(0.6, kw_hits * 0.12)
        sig = resonance * avg_weight * base_kw_factor * (0.65 + 0.35 * recency)

        # Cross-topic semantic tags based on representative headline (avoids tangential noise in large clusters)
        rep_title = rep["title"]
        matched_topics = {rep["category"]}
        for topic_id, pats in topic_patterns.items():
            if topic_id not in matched_topics and any(p.search(rep_title) for p in pats):
                matched_topics.add(topic_id)

        fp = _event_fingerprint(rep["title"])
        seen_before = fp in seen_map
        if seen_before and len(members) < 3:
            sig *= 0.45

        others.sort(key=lambda o: (-o["published_ts"], o["source"]))

        events.append(
            {
                "id": cl.cluster_id,
                "title": rep["title"],
                "snippet": rep["snippet"][:260],
                "source": rep["source"],
                "category": rep["category"],
                "topics": sorted(matched_topics),
                "url": rep["url"],
                "published_ts": round(newest_ts, 1),
                "count": len(members),
                "unique_sources": len(unique_sources),
                "sources": unique_sources,
                "resonance": round(resonance, 3),
                "avg_weight": round(avg_weight, 3),
                "base_kw_hits": kw_hits,
                "signal_score": round(sig, 2),
                "seen_before": seen_before,
                "others": [
                    {
                        "title": o["title"],
                        "source": o["source"],
                        "url": o["url"],
                        "published_ts": round(o["published_ts"], 1),
                    }
                    for o in others
                ],
                "_fp": fp,
            }
        )

    events.sort(key=lambda e: (-e["signal_score"], -e["count"], -e["published_ts"], e["title"]))
    top_n = int(cfg.get("top_events_default", 40))

    if use_seen:
        for ev in events[:top_n]:
            seen_map[ev["_fp"]] = now
        _save_seen(seen_path, seen_map)

    for ev in events:
        ev.pop("_fp", None)

    raw_total = len(raw_articles)
    dups_collapsed = max(0, len(clean_articles) - len(clusters))
    reduction_pct = (1.0 - (len(clusters) / max(1, raw_total))) * 100.0
    payload = {
        "title": cfg.get("title", "Daily Signal Brief"),
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "generated_ts": round(now, 1),
        "feeds_ok": feeds_ok,
        "feeds_total": len(feeds),
        "dedup_ms": round(dedup_ms, 2),
        "stats": {
            "raw_fetched": raw_total,
            "ads_filtered": ads_filtered,
            "stale_filtered": stale_filtered,
            "clean_articles": len(clean_articles),
            "unique_events": len(clusters),
            "duplicates_collapsed": dups_collapsed,
            "multi_source_events": sum(1 for e in events if e["count"] >= 2),
            "reduction_pct": round(reduction_pct, 1),
        },
        "events": events[: max(top_n, 450)],
    }

    out_html.write_text(render_brief_html(payload, show_hub_nav=show_hub_nav), encoding="utf-8")

    if out_md is not None:
        md_lines = [
            f"# {payload['title']} ({payload['generated_at']})",
            "",
            f"> 抓取 `{raw_total}` 篇 → 过滤噪音 `{ads_filtered}` 篇 → 折叠重复 `{dups_collapsed}` 篇 → **`{len(clusters)}` 个独立事件（压缩 -{reduction_pct:.1f}%，纯本地耗时 `{dedup_ms:.1f} ms`）**",
            "",
        ]
        for idx, ev in enumerate(events[:20], 1):
            hot = f" 🔥×{ev['count']}" if ev["count"] >= 2 else ""
            ts_str = (
                f" ({datetime.fromtimestamp(ev['published_ts']).strftime('%m-%d %H:%M')})"
                if ev["published_ts"] > 0
                else ""
            )
            md_lines.append(f"{idx}. **[{ev['source']}] [{ev['title']}]({ev['url']})**{ts_str}{hot}")
            if ev["snippet"] and ev["snippet"] != ev["title"]:
                md_lines.append(f"   - {ev['snippet'][:180]}")
        out_md.write_text("\n".join(md_lines) + "\n", encoding="utf-8")

    return payload


def main() -> int:
    p = argparse.ArgumentParser(description="Daily Signal Brief — Zero-dep local RSS dedup & morning brief.")
    p.add_argument("--feeds", default=str(HERE / "feeds.json"), help="Path to feeds.json config")
    p.add_argument("-o", "--output", default=str(HERE / "brief_today.html"), help="Output HTML path")
    p.add_argument("--markdown", help="Optional Markdown output path")
    p.add_argument("--no-seen", action="store_true", help="Do not read/update cross-day seen cache")
    p.add_argument("--hub-nav", action="store_true", help="Include Showcase Hub top navigation bar")
    p.add_argument("--open", action="store_true", help="Open generated brief in browser")
    args = p.parse_args()

    out_html = Path(args.output).resolve()
    out_md = Path(args.markdown).resolve() if args.markdown else None
    payload = run_brief(
        Path(args.feeds),
        out_html,
        out_md=out_md,
        use_seen=not args.no_seen,
        show_hub_nav=args.hub_nav,
    )
    st = payload["stats"]
    print(
        f"[Daily Signal Brief] {payload['feeds_ok']}/{payload['feeds_total']} feeds | "
        f"{st['raw_fetched']} raw -> {st['unique_events']} unique events "
        f"(-{st['reduction_pct']:.1f}%, {st['multi_source_events']} multi-source hot stories, "
        f"ads={st['ads_filtered']}, dedup={payload['dedup_ms']:.1f} ms)"
    )
    print(f"HTML Brief: {out_html}")
    if out_md:
        print(f"Markdown  : {out_md}")
    if args.open:
        webbrowser.open(out_html.as_uri())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
