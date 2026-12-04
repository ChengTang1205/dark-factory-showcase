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
from datetime import datetime, timezone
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


def _parse_date(raw: str | None) -> float:
    if not raw:
        return 0.0
    s = raw.strip()
    try:
        dt = email.utils.parsedate_to_datetime(s)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.timestamp()
    except Exception:
        pass
    # ISO 8601 fallback (Atom feeds)
    try:
        iso = s.replace("Z", "+00:00")
        dt = datetime.fromisoformat(iso)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.timestamp()
    except Exception:
        return 0.0


def _local_tag(tag: str) -> str:
    return tag.rsplit("}", 1)[-1].lower() if "}" in tag else tag.lower()


def _fetch_one_feed(feed_cfg: dict, max_items: int, timeout: int = 8) -> tuple[str, list[dict], str | None]:
    name = feed_cfg["name"]
    url = feed_cfg["url"]
    cat = feed_cfg.get("category", "general")
    weight = float(feed_cfg.get("weight", 1.0))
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
        pub_raw = ""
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
            elif lt in ("pubdate", "published", "updated", "date") and ch.text and not pub_raw:
                pub_raw = ch.text.strip()

        if not title:
            continue
        ts = _parse_date(pub_raw)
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
      <div class="kicker">⚡ Daily Signal Brief · Dark Factory v2 (0 Token · 纯本地实时去重降噪)</div>
      <h1 id="pageTitle"></h1>
      <div class="sub" id="pageSub"></div>
    </div>
    <div class="controls">
      <button class="btn primary" id="copyLlmBtn">📋 复制 Top 15 喂给 AI 总结 (省 95% Token)</button>
      <button class="btn" id="themeBtn">浅色 Light</button>
    </div>
  </header>

  <section class="kpi-grid" id="kpiGrid"></section>

  <section class="toolbar">
    <div class="tabs" id="catTabs"></div>
    <div style="display:flex; gap:8px; align-items:center; flex-wrap:wrap;">
      <label style="font-size:12.5px; color:var(--muted); display:inline-flex; gap:5px; align-items:center; cursor:pointer;">
        <input type="checkbox" id="multiOnly" /> 仅看多源共振热点 (≥2 报道)
      </label>
      <input class="search" id="searchBox" type="search" placeholder="搜索关键词（如 Nvidia / Fed / 美联储）..." />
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
const readIds = new Set(JSON.parse(localStorage.getItem("daily_brief_read_v1") || "[]"));

function esc(s) {{ return String(s ?? "").replace(/[&<>"']/g, c => ({{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}})[c]); }}
function toast(msg) {{
  const el = document.getElementById("toast"); el.textContent = msg; el.classList.add("show");
  clearTimeout(window._tt); window._tt = setTimeout(() => el.classList.remove("show"), 2200);
}}

const CAT_NAMES = {{
  all: "🔥 全部高信号",
  finance: "📈 金融 / 美股 / 宏观",
  ai_tech: "🤖 AI / 大模型 / 科技",
  cn: "🇨🇳 中文商业与科技"
}};

function renderHeader() {{
  document.getElementById("pageTitle").textContent = D.title;
  document.getElementById("pageSub").innerHTML = `
    <span class="pill blue mono">${{esc(D.generated_at)}} (GMT+8)</span>
    <span class="pill green">${{D.feeds_ok}} / ${{D.feeds_total}} 实时订阅源</span>
    <span class="pill purple mono">纯本地去重耗时: ${{D.dedup_ms.toFixed(1)}} ms (0 Token)</span>
    <span class="pill amber">🔄 每 30 分钟云端自动刷新</span>
  `;
  const st = D.stats;
  document.getElementById("kpiGrid").innerHTML = `
    <div class="kpi">
      <div class="kpi-lbl">原始抓取文章 · Raw Fetched</div>
      <div class="kpi-val mono">${{st.raw_fetched}}</div>
      <div class="kpi-sub">跨 ${{D.feeds_ok}} 个实时 RSS/Atom 源</div>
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

function renderTabs() {{
  const counts = {{ all: D.events.length, finance: 0, ai_tech: 0, cn: 0 }};
  for (const ev of D.events) if (counts[ev.category] != null) counts[ev.category]++;
  document.getElementById("catTabs").innerHTML = ["all", "finance", "ai_tech", "cn"].map(k =>
    `<button class="tab ${{activeCat === k ? "active" : ""}}" data-c="${{k}}">${{CAT_NAMES[k]}} (${{counts[k]}})</button>`
  ).join("");
  document.querySelectorAll("#catTabs .tab").forEach(b => b.addEventListener("click", () => {{ activeCat = b.dataset.c; renderTabs(); renderList(); }}));
}}

function renderList() {{
  const q = query.trim().toLowerCase();
  const filtered = D.events.filter(ev => {{
    if (activeCat !== "all" && ev.category !== activeCat) return false;
    if (multiOnly && ev.count < 2) return false;
    if (q) {{
      const hay = (ev.title + " " + ev.snippet + " " + ev.sources.join(" ")).toLowerCase();
      if (!hay.includes(q)) return false;
    }}
    return true;
  }});

  if (!filtered.length) {{
    document.getElementById("eventList").innerHTML = `<div class="ev-card" style="color:var(--muted);">当前筛选条件下暂无事件。</div>`;
    return;
  }}

  document.getElementById("eventList").innerHTML = filtered.map((ev, idx) => {{
    const isHot = ev.count >= 2;
    const isRead = readIds.has(ev.id);
    const catPillCls = ev.category === "finance" ? "green" : ev.category === "ai_tech" ? "blue" : "purple";
    const dupHtml = ev.others.length ? `
      <details class="ev-more">
        <summary>展开被自动折叠的其余 ${{ev.others.length}} 篇同事件报道（${{esc(ev.sources.join(" · "))}}）</summary>
        <ul class="dup-list">
          ${{ev.others.map(o => `<li><span class="pill mono">${{esc(o.source)}}</span> <a href="${{esc(o.url)}}" target="_blank" rel="noopener noreferrer">${{esc(o.title)}} ↗</a></li>`).join("")}}
        </ul>
      </details>
    ` : "";
    return `
      <article class="ev-card ${{isHot ? "hot" : ""}} ${{isRead ? "read" : ""}}">
        <div class="ev-top">
          <div class="ev-pills">
            <span class="pill mono">#${{idx + 1}}</span>
            <span class="pill ${{catPillCls}}">${{CAT_NAMES[ev.category] || ev.category}}</span>
            <span class="pill mono">${{esc(ev.source)}}</span>
            ${{isHot ? `<span class="pill amber">🔥 ${{ev.count}} 篇同事件折叠 (${{ev.unique_sources}} 源)</span>` : ""}}
            ${{ev.seen_before ? `<span class="pill">昨日已推</span>` : ""}}
            <span class="pill mono">Signal ${{ev.signal_score.toFixed(1)}}</span>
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
}}

document.getElementById("searchBox").addEventListener("input", e => {{ query = e.target.value; renderList(); }});
document.getElementById("multiOnly").addEventListener("change", e => {{ multiOnly = e.target.checked; renderList(); }});
document.getElementById("themeBtn").addEventListener("click", () => {{
  const cur = document.documentElement.getAttribute("data-theme");
  const nxt = cur === "dark" ? "light" : "dark";
  document.documentElement.setAttribute("data-theme", nxt);
  document.getElementById("themeBtn").textContent = nxt === "dark" ? "浅色 Light" : "深色 Dark";
}});
document.getElementById("copyLlmBtn").addEventListener("click", async () => {{
  const top15 = D.events.slice(0, 15).map((e, i) =>
    `${{i+1}}. [${{e.category}} | ${{e.count}} 篇报道 | ${{e.source}}] ${{e.title}}\\n   摘要: ${{e.snippet.slice(0, 180)}}`
  ).join("\\n");
  const prompt = `请根据以下已由本地引擎去重浓缩的今日 Top 15 高信号金融与科技事件，用中文为我生成一份 300 字以内的核心要点晨报（按宏观/美股/AI 分组）：\\n\\n` + top15;
  try {{ await navigator.clipboard.writeText(prompt); toast("✅ 已复制压缩版 Top 15 提示词，直接发给 AI 省 95% Token！"); }} catch (_) {{}}
}});

renderHeader();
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
    max_per_feed = int(cfg.get("max_items_per_feed", 25))
    max_age_sec = float(cfg.get("max_age_hours", 48)) * 3600.0
    boost_kws = [k.lower() for k in cfg.get("boost_keywords", [])]
    mute_kws = [k.lower() for k in cfg.get("mute_keywords", [])]

    raw_articles: list[dict] = []
    feeds_ok = 0
    with concurrent.futures.ThreadPoolExecutor(max_workers=10) as ex:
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

        # Personal signal score: multi-source resonance + feed authority + keyword boost + freshness
        combined_low = " ".join(m["title"].lower() for m in members)
        kw_hits = sum(1 for kw in boost_kws if kw in combined_low)
        avg_weight = sum(m["feed_weight"] for m in members) / len(members)
        newest_ts = max((m["published_ts"] for m in members), default=0.0)
        age_h = max(0.0, (now - newest_ts) / 3600.0) if newest_ts > 0 else 12.0
        recency = 1.0 / (1.0 + age_h / 24.0)
        resonance = 1.0 + 1.15 * math.log2(len(members)) + 0.55 * max(0, len(unique_sources) - 1)
        sig = resonance * avg_weight * (1.0 + min(0.8, kw_hits * 0.14)) * (0.65 + 0.35 * recency)

        fp = _event_fingerprint(rep["title"])
        seen_before = fp in seen_map
        if seen_before and len(members) < 3:
            sig *= 0.45

        events.append(
            {
                "id": cl.cluster_id,
                "title": rep["title"],
                "snippet": rep["snippet"][:260],
                "source": rep["source"],
                "category": rep["category"],
                "url": rep["url"],
                "count": len(members),
                "unique_sources": len(unique_sources),
                "sources": unique_sources,
                "signal_score": round(sig, 2),
                "seen_before": seen_before,
                "others": [
                    {"title": o["title"], "source": o["source"], "url": o["url"]}
                    for o in others
                ],
                "_fp": fp,
            }
        )

    events.sort(key=lambda e: (-e["signal_score"], -e["count"], e["title"]))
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
        "events": events[: max(top_n, 60)],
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
            md_lines.append(f"{idx}. **[{ev['source']}] [{ev['title']}]({ev['url']})**{hot}")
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
