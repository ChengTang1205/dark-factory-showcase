"""Zero-dependency SEO Static Daily Edition, Topic, Asset & Sitemap/Robots generator.

Generates crawler-friendly, zero-JS-required HTML5 + JSON-LD pages inside brief_app/:
  - daily/YYYY-MM-DD.html   (Permanent static daily brief archive for Google/Bing/Baidu indexing)
  - daily/index.html        (Archive directory linking all daily editions & 13 topics)
  - topic/{cat}.html        (13 keyword-rich static vertical landing pages)
  - asset/index.html        (Global 45-asset directory grouped by sector)
  - asset/{slug}.html       (45 static ticker landing pages linking into /?ticker=<SYM>)
  - weekly/YYYY-Www.html    (Automated weekly milestone digest)
  - sitemap.xml             (Full XML sitemap referencing SITE_BASE_URL)
  - robots.txt              (Crawler directives + Sitemap location)
"""

from __future__ import annotations

import html
import json
import os
import re
from datetime import datetime
from pathlib import Path
from urllib.parse import quote, urlparse

DEFAULT_SITE_URL = "https://signal-brief-e8i.pages.dev"
SUBSCRIBE_API_URL = "https://signal-brief-subscribe.signal-brief-ctang.workers.dev/subscribe"
MCP_ENDPOINT_URL = "https://signal-brief-mcp.signal-brief-ctang.workers.dev/mcp"
DEFAULT_INDEXNOW_KEY = "sb9a4f2c8e1d7b3a6f5e0c2d8a4b7e1f"


def get_indexnow_key(explicit: str | None = None) -> str:
    raw = (explicit or os.environ.get("INDEXNOW_KEY", "") or DEFAULT_INDEXNOW_KEY).strip()
    clean = re.sub(r"[^a-zA-Z0-9-]", "", raw)
    return clean if len(clean) >= 8 else DEFAULT_INDEXNOW_KEY

TOPIC_SEO_META: dict[str, dict[str, str]] = {
    "finance": {
        "name": "📈 金融宏观",
        "short": "金融宏观",
        "desc": "实时追踪美联储利率、美股、港A股、债券、黄金与全球宏观经济高信号中文早报。",
    },
    "ai_tech": {
        "name": "🤖 AI科技",
        "short": "AI科技",
        "desc": "每日精选 OpenAI、英伟达、大模型、AI Agent、芯片算力与硅谷一线一手科技情报。",
    },
    "ev_auto": {
        "name": "🚗 新能源智驾",
        "short": "新能源智驾",
        "desc": "聚焦特斯拉、比亚迪、小米汽车、FSD 自动驾驶、Robotaxi 与全球新能源产业链动态。",
    },
    "dev_sec": {
        "name": "🛠️ 开发安全",
        "short": "开发安全",
        "desc": "面向工程师的开源生态、云原生架构、编程语言与高危网络安全漏洞实时简报。",
    },
    "startup": {
        "name": "🚀 创投出海",
        "short": "创投出海",
        "desc": "跟踪全球独角兽融资、YC/Product Hunt 热门新品、SaaS 增长与企业出海动态。",
    },
    "world": {
        "name": "🌍 全球要闻",
        "short": "全球要闻",
        "desc": "聚合 BBC、纽约时报、FT 等全球权威媒体一手国际地缘政治与经贸要闻中文精译。",
    },
    "science": {
        "name": "🧬 科学医药",
        "short": "科学医药",
        "desc": "汇聚 Nature、Science、量子计算、深空探索与 FDA 新药研发前沿进展。",
    },
    "crypto": {
        "name": "🪙 Web3加密",
        "short": "Web3加密",
        "desc": "覆盖比特币、以太坊、ETF 资金流、稳定币监管与链上安全高信号资讯。",
    },
    "cn": {
        "name": "🇨🇳 中文商业",
        "short": "中文商业",
        "desc": "汇总华尔街见闻、钛媒体、36氪、中新网财经等优质中文一线商业与产业报道。",
    },
    "gadgets": {
        "name": "📱 数码效率",
        "short": "数码效率",
        "desc": "追踪苹果生态、消费电子新品、AI 硬件与效率工具评测精选。",
    },
    "gaming": {
        "name": "🎮 游戏影音",
        "short": "游戏影音",
        "desc": "聚合 IGN、游研社、机核、巴哈姆特等全球主机/PC 游戏大作与二次元影音热点。",
    },
    "health": {
        "name": "🩺 健康长寿",
        "short": "健康长寿",
        "desc": "循证医学、睡眠科学、营养代谢、抗衰长寿与公共卫生高可信度每日精选。",
    },
    "sports": {
        "name": "🏀 体育焦点",
        "short": "体育焦点",
        "desc": "NBA、英超、欧冠、F1 赛车与国际顶级体育赛事战报与转会焦点。",
    },
}


ASSET_KIND_META: dict[str, tuple[str, str, str]] = {
    "index": ("全球股指", "Global Indices", "finance"),
    "tech": ("美股 AI 科技", "AI & Big Tech", "ai_tech"),
    "cn_hk": ("中港核心龙头", "China & HK Leaders", "cn"),
    "rates": ("利率与波动率", "Rates & Volatility", "finance"),
    "cmdty": ("大宗商品", "Commodities", "finance"),
    "fx": ("核心外汇", "Global FX", "finance"),
    "crypto": ("加密与概念股", "Crypto & Digital Assets", "crypto"),
}

ASSET_EN_MAP: dict[str, str] = {
    "^GSPC": "S&P 500",
    "^IXIC": "Nasdaq Composite",
    "^DJI": "Dow Jones",
    "^HSI": "Hang Seng Index",
    "3033.HK": "Hang Seng Tech ETF",
    "000001.SS": "Shanghai Composite",
    "000300.SS": "CSI 300",
    "^N225": "Nikkei 225",
    "^GDAXI": "DAX 40",
    "NVDA": "NVIDIA",
    "AAPL": "Apple",
    "MSFT": "Microsoft",
    "GOOGL": "Alphabet Google",
    "AMZN": "Amazon",
    "META": "Meta Platforms",
    "TSLA": "Tesla",
    "TSM": "TSMC",
    "AVGO": "Broadcom",
    "0700.HK": "Tencent",
    "9988.HK": "Alibaba",
    "3690.HK": "Meituan",
    "1810.HK": "Xiaomi",
    "1211.HK": "BYD",
    "600519.SS": "Kweichow Moutai",
    "300750.SZ": "CATL",
    "PDD": "PDD Holdings",
    "^TNX": "US 10Y Treasury Yield",
    "^IRX": "US 3M Treasury Bill",
    "^FVX": "US 5Y Treasury Yield",
    "^VIX": "CBOE VIX Index",
    "DX-Y.NYB": "US Dollar Index DXY",
    "GC=F": "Gold Futures",
    "CL=F": "WTI Crude Oil",
    "BZ=F": "Brent Crude Oil",
    "SI=F": "Silver Futures",
    "HG=F": "Copper Futures",
    "CNH=X": "USD/CNH",
    "EURUSD=X": "EUR/USD",
    "JPY=X": "USD/JPY",
    "BTC-USD": "Bitcoin",
    "ETH-USD": "Ethereum",
    "SOL-USD": "Solana",
    "COIN": "Coinbase",
    "MSTR": "Strategy MicroStrategy",
    "IBIT": "BlackRock Bitcoin ETF",
}

ASSET_SYNONYM_GROUPS: list[tuple[str, ...]] = [
    ("英伟达", "nvidia", "nvda"),
    ("苹果", "apple", "aapl"),
    ("微软", "microsoft", "msft"),
    ("谷歌", "alphabet", "google", "googl", "gemini"),
    ("亚马逊", "amazon", "amzn", "aws"),
    ("meta", "facebook", "扎克伯格"),
    ("特斯拉", "tesla", "tsla", "马斯克", "musk"),
    ("台积电", "tsmc", "tsm"),
    ("博通", "broadcom", "avgo"),
    ("腾讯", "tencent", "0700.hk"),
    ("阿里", "阿里巴巴", "alibaba", "9988.hk", "baba"),
    ("美团", "meituan", "3690.hk"),
    ("小米", "xiaomi", "1810.hk"),
    ("比亚迪", "byd", "1211.hk"),
    ("茅台", "贵州茅台", "moutai", "600519"),
    ("宁德时代", "宁德", "catl", "300750"),
    ("拼多多", "pdd", "temu"),
    ("比特币", "bitcoin", "btc", "ibit"),
    ("以太坊", "ethereum", "eth"),
    ("solana", "sol"),
    ("coinbase", "coin"),
    ("microstrategy", "strategy", "mstr"),
    ("黄金", "gold", "xau"),
    ("原油", "油价", "crude", "wti", "brent", "oil"),
    ("白银", "silver"),
    ("铜", "copper"),
    ("美元", "dxy", "dollar"),
    ("人民币", "离岸人民币", "cnh", "rmb", "yuan"),
    ("日元", "yen", "jpy", "日本央行", "日经", "nikkei"),
    ("欧元", "euro", "ecb", "eurusd"),
    ("美债", "美联储", "fed", "treasury", "yield", "fomc"),
    ("标普", "美股", "s&p", "wall street", "dow", "道琼斯", "纳斯达克", "nasdaq"),
    ("恒生", "港股", "hang seng", "hong kong"),
    ("a股", "上证", "沪深300", "csi 300", "shanghai"),
    ("vix", "恐慌", "volatility"),
]


def _asset_slug(symbol: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", str(symbol or "").strip().lower()).strip("-")


def _asset_search_terms(asset: dict) -> list[str]:
    sym = str(asset.get("symbol") or "").strip()
    label = str(asset.get("label") or "").strip()
    q_val = str(asset.get("q") or "").strip()
    en_name = ASSET_EN_MAP.get(sym, "")
    raw_terms = [q_val, label, en_name, sym]
    # Add clean base ticker for symbols like BTC-USD, 0700.HK, ^GSPC
    clean_sym = re.sub(r"^[\^]", "", sym).split(".")[0].split("-")[0].split("=")[0]
    if len(clean_sym) >= 3 and not clean_sym.isdigit():
        raw_terms.append(clean_sym)
    for token in re.split(r"[\s/·,，()（）]+", f"{q_val} {label} {en_name}"):
        if len(token) >= 2:
            raw_terms.append(token)
    terms: set[str] = set()
    for t in raw_terms:
        tl = t.strip().lower()
        if len(tl) >= 2:
            terms.add(tl)
    # Expand synonyms when a term matches any group
    expanded = set(terms)
    for grp in ASSET_SYNONYM_GROUPS:
        if any(g in terms or any(g in t for t in terms if len(g) >= 2) for g in grp):
            for g in grp:
                if len(g) >= 2:
                    expanded.add(g)
    return sorted(expanded, key=len, reverse=True)


def _match_asset_events(asset: dict, events: list[dict], limit: int = 12) -> tuple[list[dict], bool]:
    terms = _asset_search_terms(asset)
    scored: list[tuple[int, float, dict]] = []
    seen_ids: set[str] = set()
    for ev in events:
        title_blob = " ".join(
            [
                str(ev.get("title_zh") or ""),
                str(ev.get("title") or ""),
                " ".join(str(x) for x in (ev.get("entities") or [])),
            ]
        ).lower()
        body_blob = " ".join(
            [
                str(ev.get("impact_zh") or ""),
                str(ev.get("snippet_zh") or ""),
                str(ev.get("snippet") or ""),
            ]
        ).lower()
        score = 0
        for term in terms:
            if term in title_blob:
                score += 4
            elif term in body_blob:
                score += 1
        if score > 0:
            eid = str(ev.get("id") or ev.get("url") or ev.get("title") or "")
            if eid not in seen_ids:
                seen_ids.add(eid)
                scored.append((score, float(ev.get("published_ts") or 0), ev))
    scored.sort(key=lambda x: (x[0], x[1]), reverse=True)
    matched = [ev for _, _, ev in scored[:limit]]
    if len(matched) >= 3:
        return matched, True
    # Supplement with same-sector events so the page is always rich & useful
    kind = str(asset.get("kind") or "index")
    _, _, fallback_cat = ASSET_KIND_META.get(kind, ("全球行情", "Global Markets", "finance"))
    fallback_cats = {fallback_cat, "finance"}
    for ev in events:
        if len(matched) >= limit:
            break
        eid = str(ev.get("id") or ev.get("url") or ev.get("title") or "")
        if eid in seen_ids:
            continue
        if ev.get("category") in fallback_cats:
            seen_ids.add(eid)
            matched.append(ev)
    return matched, bool(scored)


def _fmt_asset_price(val: object, decimals: object = 2) -> str:
    try:
        dec = max(0, min(4, int(decimals if decimals is not None else 2)))
        return f"{float(val):,.{dec}f}"
    except Exception:
        return "—"


def get_site_base_url(explicit: str | None = None) -> str:
    raw = (explicit or os.environ.get("SITE_BASE_URL", "") or DEFAULT_SITE_URL).strip()
    return raw.rstrip("/") or DEFAULT_SITE_URL


def _esc(val: object) -> str:
    return html.escape(str(val if val is not None else ""), quote=True)


def _fmt_ts(ts: float | int) -> str:
    if not ts:
        return ""
    try:
        return datetime.fromtimestamp(float(ts)).strftime("%m-%d %H:%M")
    except Exception:
        return ""


_SEO_CSS = """
:root {
  --bg: #080d1a; --surface: #10192e; --surface-2: #16213d; --border: #233152;
  --text: #eef3fb; --muted: #93a6c8; --accent: #38bdf8; --accent-soft: rgba(56,189,248,0.12);
  --purple: #c084fc; --amber: #f59e0b; --green: #22c55e; --up: #f43f5e; --down: #22c55e;
}
@media (prefers-color-scheme: light) {
  :root {
    --bg: #f4f7fb; --surface: #ffffff; --surface-2: #f1f5f9; --border: #d7e2ef;
    --text: #0f172a; --muted: #52637d; --accent: #0284c7; --accent-soft: #e0f2fe;
    --purple: #7e22ce; --amber: #b45309; --green: #15803d; --up: #dc2626; --down: #15803d;
  }
}
* { box-sizing: border-box; }
body {
  margin: 0; background: var(--bg); color: var(--text); line-height: 1.65;
  font-family: -apple-system, BlinkMacSystemFont, "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", sans-serif;
}
.wrap { max-width: 860px; margin: 0 auto; padding: 20px 16px 56px; }
.nav {
  display: flex; justify-content: space-between; align-items: center; gap: 10px; flex-wrap: wrap;
  padding-bottom: 14px; border-bottom: 1px solid var(--border); margin-bottom: 18px;
}
.brand { display: inline-flex; align-items: center; gap: 8px; text-decoration: none; color: var(--text); font-weight: 900; font-size: 18px; }
.nav-links { display: flex; gap: 8px; flex-wrap: wrap; }
.pill {
  display: inline-flex; align-items: center; gap: 4px; padding: 5px 11px; border-radius: 999px;
  border: 1px solid var(--border); background: var(--surface); color: var(--text);
  font-size: 12.5px; font-weight: 700; text-decoration: none;
}
.pill:hover, .pill.primary { border-color: var(--accent); background: var(--accent-soft); color: var(--accent); }
.hero {
  background: var(--surface); border: 1px solid var(--border); border-radius: 16px;
  padding: 20px 20px 18px; margin-bottom: 16px;
}
.hero-kicker { font-size: 12px; font-weight: 800; color: var(--accent); letter-spacing: 0.04em; }
h1 { margin: 6px 0 8px; font-size: 24px; line-height: 1.35; }
.meta { font-size: 12.5px; color: var(--muted); }
.digest {
  margin-top: 14px; padding: 12px 14px; border-radius: 11px;
  background: var(--accent-soft); border-left: 3px solid var(--accent); font-size: 14px;
}
.mkt-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(120px, 1fr)); gap: 8px; margin: 14px 0 0; }
.mkt-box {
  background: var(--surface-2); border: 1px solid var(--border); border-radius: 10px;
  padding: 8px 10px; display: flex; justify-content: space-between; align-items: center; font-size: 12.5px;
}
.mkt-up { color: var(--up); font-weight: 800; }
.mkt-dn { color: var(--down); font-weight: 800; }
.topics-strip { display: flex; gap: 6px; flex-wrap: wrap; margin: 0 0 18px; }
.card {
  background: var(--surface); border: 1px solid var(--border); border-radius: 13px;
  padding: 15px 17px; margin-bottom: 12px;
}
.card-meta { font-size: 12px; color: var(--muted); display: flex; gap: 7px; flex-wrap: wrap; align-items: center; margin-bottom: 6px; }
.tag { background: var(--accent-soft); color: var(--accent); font-weight: 800; padding: 1px 7px; border-radius: 99px; font-size: 11px; }
.hot { color: var(--amber); font-weight: 800; }
.card h2 { margin: 0 0 6px; font-size: 17px; line-height: 1.42; }
.card h2 a { color: var(--text); text-decoration: none; }
.card h2 a:hover { color: var(--accent); text-decoration: underline; }
.orig { font-size: 12.2px; color: var(--muted); margin-bottom: 6px; }
.impact {
  margin: 7px 0; padding: 7px 11px; border-radius: 8px;
  background: var(--accent-soft); border-left: 3px solid var(--accent); font-size: 13.2px;
}
.angle {
  margin: 7px 0; padding: 7px 11px; border-radius: 8px;
  background: rgba(168,85,247,0.11); border-left: 3px solid var(--purple); font-size: 12.6px;
}
.bullets { margin: 8px 0 0; padding-left: 18px; font-size: 13px; color: var(--muted); }
.snip { margin: 6px 0 0; font-size: 13.2px; color: var(--muted); }
.sub-cta {
  margin: 24px 0; padding: 18px 20px; border-radius: 14px;
  background: var(--surface); border: 1.5px solid var(--accent);
}
.sub-form { display: flex; gap: 8px; flex-wrap: wrap; margin-top: 10px; }
.sub-input {
  flex: 1 1 220px; padding: 9px 12px; border-radius: 9px; border: 1px solid var(--border);
  background: var(--surface-2); color: var(--text); font-size: 14px; outline: none;
}
.sub-btn {
  cursor: pointer; padding: 9px 18px; border-radius: 9px; border: none;
  background: var(--accent); color: #080d1a; font-weight: 900; font-size: 13.5px;
}
.cal-box {
  background: var(--surface); border: 1px solid var(--border); border-radius: 13px;
  padding: 14px 16px; margin-bottom: 16px;
}
.cal-row { padding: 7px 0; border-top: 1px dashed var(--border); font-size: 13px; }
.cal-row:first-of-type { border-top: none; }
footer {
  margin-top: 28px; padding-top: 16px; border-top: 1px solid var(--border);
  font-size: 12.2px; color: var(--muted); display: flex; justify-content: space-between; flex-wrap: wrap; gap: 8px;
}
footer a { color: var(--accent); text-decoration: none; }
"""


def _render_sub_cta(topics_val: str = "all", heading: str = "📬 免费订阅每日 08:00 信号早报邮件晨报") -> str:
    return f"""
<section class="sub-cta" aria-label="邮件晨报订阅">
  <div style="font-size:15.5px;font-weight:900;">{_esc(heading)}</div>
  <div style="font-size:12.8px;color:var(--muted);margin-top:4px;">每天早上 08:00 (GMT+8) 准点送达高信号双语精选 + 核心影响 + 重磅催化日程，随时一键退订。</div>
  <form class="sub-form" id="seoSubForm">
    <input class="sub-input" id="seoSubEmail" type="email" required placeholder="输入你的邮箱（如 name@domain.com）" />
    <button class="sub-btn" type="submit" id="seoSubBtn">免费订阅晨报</button>
  </form>
  <div id="seoSubMsg" style="font-size:12.5px;margin-top:8px;color:var(--accent);"></div>
</section>
<script>
(function(){{
  var f = document.getElementById("seoSubForm");
  if (!f) return;
  f.addEventListener("submit", async function(e){{
    e.preventDefault();
    var em = (document.getElementById("seoSubEmail").value || "").trim();
    var btn = document.getElementById("seoSubBtn");
    var msg = document.getElementById("seoSubMsg");
    btn.disabled = true; msg.textContent = "正在提交订阅...";
    try {{
      var r = await fetch("{SUBSCRIBE_API_URL}", {{
        method: "POST",
        headers: {{ "Content-Type": "application/json" }},
        body: JSON.stringify({{ email: em, topics: "{_esc(topics_val)}", source: "seo" }})
      }});
      var j = await r.json();
      msg.textContent = j.ok ? (j.message || "✅ 订阅成功！") : ("⚠️ " + (j.error || "订阅失败，请重试"));
    }} catch(_) {{
      msg.textContent = "⚠️ 网络连接异常，请稍后重试";
    }} finally {{ btn.disabled = false; }}
  }});
}})();
</script>
"""


def _render_event_articles(events: list[dict], limit: int = 35) -> str:
    blocks = []
    for idx, ev in enumerate(events[:limit], 1):
        title = (ev.get("title_zh") or ev.get("title") or "").strip()
        orig = ev.get("title", "").strip() if (ev.get("lang") == "en" and ev.get("title_zh")) else ""
        cat = ev.get("category", "")
        cat_lbl = (TOPIC_SEO_META.get(cat) or {}).get("short", cat)
        src = ev.get("source", "")
        ts_str = _fmt_ts(ev.get("published_ts", 0))
        cnt = int(ev.get("count", 1) or 1)
        uniq = int(ev.get("unique_sources", 1) or 1)
        hot_html = f'<span class="hot">🔥 {cnt}篇 · {uniq}源共振</span>' if cnt >= 2 else ""
        imp = (ev.get("impact_zh") or "").strip()
        ang = (ev.get("angles_zh") or "").strip()
        bullets = [b for b in (ev.get("bullets_zh") or []) if str(b).strip()][:3]
        snip = (ev.get("snippet_zh") or ev.get("snippet") or "").strip()

        parts = [
            '<article class="card">',
            f'<div class="card-meta"><span class="tag">{_esc(cat_lbl)}</span><strong>{_esc(src)}</strong>'
            + (f"<span>· {_esc(ts_str)}</span>" if ts_str else "")
            + (f"<span>·</span>{hot_html}" if hot_html else "")
            + "</div>",
            f'<h2><a href="{_esc(ev.get("url", "#"))}" target="_blank" rel="noopener noreferrer">{idx}. {_esc(title)} ↗</a></h2>',
        ]
        if orig:
            parts.append(f'<div class="orig">{_esc(orig)}</div>')
        if imp:
            parts.append(f'<div class="impact"><strong>💡 核心影响：</strong>{_esc(imp)}</div>')
        if ang:
            parts.append(f'<div class="angle"><strong>⚖️ 多源视角对比：</strong>{_esc(ang)}</div>')
        if bullets:
            li_html = "".join(f"<li>{_esc(b)}</li>" for b in bullets)
            parts.append(f'<ul class="bullets">{li_html}</ul>')
        elif snip and snip != title and snip != orig:
            parts.append(f'<p class="snip">{_esc(snip[:260])}</p>')
        parts.append("</article>")
        blocks.append("\n".join(parts))
    return "\n".join(blocks)


def _topic_nav_strip(prefix: str = "../", active_cat: str = "") -> str:
    pills = []
    for cid, meta in TOPIC_SEO_META.items():
        cls = "pill primary" if cid == active_cat else "pill"
        pills.append(f'<a class="{cls}" href="{prefix}topic/{cid}.html">{_esc(meta["name"])}</a>')
    return '<nav class="topics-strip" aria-label="13 领域频道">' + "".join(pills) + "</nav>"


def _render_daily_page(payload: dict, all_dates: list[str], site_base: str) -> str:
    date_str = str(payload.get("date") or datetime.now().strftime("%Y-%m-%d"))
    gen_at = str(payload.get("generated_at") or date_str)
    dig = payload.get("daily_digest") if isinstance(payload.get("daily_digest"), dict) else {}
    headline = str(dig.get("headline") or f"{date_str} 全球高信号热点早报").strip()
    feeds_total = int(payload.get("feeds_total") or 116)
    summary = str(dig.get("summary") or f"每日聚合全球 {feeds_total} 个一手财经、AI、科技与商业信源，去重降噪与中文精译。").strip()
    events = payload.get("events") or []
    cal = payload.get("upcoming_calendar") or []
    mkt = (payload.get("market_ticker") or [])[:6]
    canon = f"{site_base}/daily/{date_str}.html"
    og_img = f"{site_base}/og-cover.png?v={date_str}"

    ld_items = []
    for pos, ev in enumerate(events[:20], 1):
        ld_items.append(
            {
                "@type": "ListItem",
                "position": pos,
                "item": {
                    "@type": "NewsArticle",
                    "headline": (ev.get("title_zh") or ev.get("title") or "")[:110],
                    "url": ev.get("url") or canon,
                    "publisher": {"@type": "Organization", "name": ev.get("source") or "信号早报"},
                    "datePublished": date_str,
                },
            }
        )
    json_ld = json.dumps(
        {
            "@context": "https://schema.org",
            "@type": "CollectionPage",
            "name": f"信号早报 · {date_str} | {headline}",
            "description": summary[:180],
            "url": canon,
            "datePublished": date_str,
            "inLanguage": "zh-CN",
            "mainEntity": {"@type": "ItemList", "itemListElement": ld_items},
        },
        ensure_ascii=False,
    ).replace("</", "<\\/")

    mkt_html = ""
    if mkt:
        boxes = []
        for m in mkt:
            pct = float(m.get("pct", 0) or 0)
            cls = "mkt-up" if pct >= 0 else "mkt-dn"
            arr = "▲" if pct >= 0 else "▼"
            slug = _asset_slug(str(m.get("symbol") or ""))
            href = f"../asset/{slug}.html" if slug else "../asset/"
            boxes.append(f'<a class="mkt-box" style="text-decoration:none;color:inherit;" href="{_esc(href)}"><span>{_esc(m.get("label"))}</span><span class="{cls}">{arr}{abs(pct):.2f}%</span></a>')
        mkt_html = '<div class="mkt-grid">' + "".join(boxes) + "</div>"

    cal_html = ""
    if cal:
        rows = "".join(
            f'<div class="cal-row"><span class="tag">{_esc(c.get("date", "近期"))}</span> '
            f'<strong>[{_esc(c.get("tag", "焦点"))}] {_esc(c.get("title", ""))}</strong>'
            + (f' <span style="color:var(--muted);">— {_esc(c.get("impact", ""))}</span>' if c.get("impact") else "")
            + "</div>"
            for c in cal[:6]
        )
        cal_html = f'<section class="cal-box"><div style="font-weight:900;font-size:14.5px;margin-bottom:6px;">📅 近期重磅催化日程</div>{rows}</section>'

    other_dates = [d for d in all_dates if d != date_str][:7]
    arch_links = (
        '<div style="margin:16px 0;display:flex;gap:8px;flex-wrap:wrap;align-items:center;"><span style="font-size:12.5px;color:var(--muted);font-weight:700;">往期日刊：</span>'
        + "".join(f'<a class="pill" href="./{d}.html">📅 {d}</a>' for d in other_dates)
        + '<a class="pill" href="./index.html">📚 全部归档</a></div>'
    )

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<title>信号早报 {date_str} · {_esc(headline)} | 全球 {feeds_total} 源中文财经与科技日刊</title>
<meta name="description" content="{_esc(summary[:175])}" />
<link rel="canonical" href="{_esc(canon)}" />
<meta property="og:type" content="article" />
<meta property="og:title" content="信号早报 {date_str} · {_esc(headline)}" />
<meta property="og:description" content="{_esc(summary[:175])}" />
<meta property="og:image" content="{_esc(og_img)}" />
<meta property="og:url" content="{_esc(canon)}" />
<meta name="twitter:card" content="summary_large_image" />
<script type="application/ld+json">{json_ld}</script>
<style>{_SEO_CSS}</style>
</head>
<body>
<div class="wrap">
  <header class="nav">
    <a class="brand" href="../index.html">⚡ 信号早报</a>
    <div class="nav-links">
      <a class="pill primary" href="../index.html">⚡ 实时交互版（含 AI 追问）</a>
      <a class="pill" href="./index.html">📚 往期日刊</a>
      <a class="pill" href="../asset/index.html">📊 45 标的百科</a>
      <a class="pill" href="../rss.xml">📡 RSS</a>
      <a class="pill" href="../podcast.xml">🎙️ 播客</a>
    </div>
  </header>

  <section class="hero">
    <div class="hero-kicker">⚡ SIGNAL BRIEF 静态日刊 · {_esc(date_str)}</div>
    <h1>{_esc(headline)}</h1>
    <div class="meta">更新时间：{_esc(gen_at)} (GMT+8) · {payload.get("feeds_ok", feeds_total)}/{feeds_total} 全球信源在线 · 共收录 {len(events)} 条去重高信号事件</div>
    <div class="digest"><strong>🧠 AI 主编 60 秒全局总览：</strong>{_esc(summary)}</div>
    {mkt_html}
  </section>

  {_topic_nav_strip("../")}
  {cal_html}
  <main>
    {_render_event_articles(events, limit=35)}
  </main>
  {_render_sub_cta("all")}
  {arch_links}
  <footer>
    <span>⚡ 信号早报 · 全球 {feeds_total} 源 13 板块实时双语精译</span>
    <span><a href="../index.html">返回实时首页</a> · <a href="../sitemap.xml">Sitemap</a> · <a href="../rss.xml">RSS</a></span>
  </footer>
</div>
</body>
</html>"""


def _render_daily_index(editions: list[dict], site_base: str) -> str:
    canon = f"{site_base}/daily/"
    rows = "\n".join(
        f"""<article class="card">
          <div class="card-meta"><span class="tag">📅 {_esc(ed["date"])}</span><span>更新于 {_esc(ed["generated_at"])}</span><span>· {ed["count"]} 条高信号事件</span></div>
          <h2><a href="./{_esc(ed["date"])}.html">{_esc(ed["headline"])} →</a></h2>
          <p class="snip">{_esc(ed["summary"][:200])}</p>
        </article>"""
        for ed in editions
    )
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<title>每日归档日刊 · 信号早报 | 全球财经、AI 科技与商业中文精选</title>
<meta name="description" content="浏览信号早报近 7 天全部静态日刊归档，每天 3 分钟回顾全球金融宏观、AI 科技、新能源智驾、开发安全等 13 大领域高信号热点。" />
<link rel="canonical" href="{_esc(canon)}" />
<style>{_SEO_CSS}</style>
</head>
<body>
<div class="wrap">
  <header class="nav">
    <a class="brand" href="../index.html">⚡ 信号早报</a>
    <div class="nav-links">
      <a class="pill primary" href="../index.html">⚡ 打开实时交互版</a>
      <a class="pill" href="../asset/index.html">📊 45 标的百科</a>
      <a class="pill" href="../rss.xml">📡 全站 RSS</a>
      <a class="pill" href="../podcast.xml">🎙️ 播客订阅</a>
    </div>
  </header>
  <section class="hero">
    <div class="hero-kicker">📚 SIGNAL BRIEF ARCHIVE</div>
    <h1>信号早报 · 每日静态日刊归档</h1>
    <div class="meta">每一期日刊均自动聚合全球 116 个中英文权威信源，完成跨语种去重与结构化精译。</div>
  </section>
  {_topic_nav_strip("../")}
  <main>{rows}</main>
  {_render_sub_cta("all")}
  <footer>
    <span>⚡ 信号早报 · 每 30 分钟自动更新</span>
    <span><a href="../index.html">实时交互版</a> · <a href="../sitemap.xml">Sitemap</a></span>
  </footer>
</div>
</body>
</html>"""


def _render_topic_page(cat_id: str, payload: dict, site_base: str) -> str:
    meta = TOPIC_SEO_META[cat_id]
    date_str = str(payload.get("date") or datetime.now().strftime("%Y-%m-%d"))
    gen_at = str(payload.get("generated_at") or date_str)
    canon = f"{site_base}/topic/{cat_id}.html"
    og_img = f"{site_base}/og-cover.png?v={date_str}"
    ch_events = [e for e in (payload.get("events") or []) if e.get("category") == cat_id]
    dig_obj = payload.get("daily_digest") or {}
    chs = dig_obj.get("channels") if isinstance(dig_obj, dict) else None
    ch_raw = chs.get(cat_id) if isinstance(chs, dict) else None
    default_hl = f"{meta['short']}今日高信号精选（{date_str}）"
    if isinstance(ch_raw, dict):
        ch_hl = str(ch_raw.get("headline") or default_hl).strip()
        ch_sum = str(ch_raw.get("summary") or meta["desc"]).strip()
    elif isinstance(ch_raw, str) and ch_raw.strip():
        ch_hl = default_hl
        ch_sum = ch_raw.strip()
    else:
        ch_hl = default_hl
        ch_sum = meta["desc"]

    json_ld = json.dumps(
        {
            "@context": "https://schema.org",
            "@type": "CollectionPage",
            "name": f"{meta['short']}早报 · 信号早报",
            "description": meta["desc"],
            "url": canon,
            "dateModified": date_str,
            "inLanguage": "zh-CN",
        },
        ensure_ascii=False,
    ).replace("</", "<\\/")

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<title>{_esc(meta["name"])}早报 ({date_str}) · {_esc(ch_hl)} | 信号早报</title>
<meta name="description" content="{_esc(meta["desc"])}" />
<link rel="canonical" href="{_esc(canon)}" />
<meta property="og:type" content="website" />
<meta property="og:title" content="{_esc(meta["name"])}早报 · 信号早报" />
<meta property="og:description" content="{_esc(ch_sum[:175])}" />
<meta property="og:image" content="{_esc(og_img)}" />
<meta property="og:url" content="{_esc(canon)}" />
<script type="application/ld+json">{json_ld}</script>
<style>{_SEO_CSS}</style>
</head>
<body>
<div class="wrap">
  <header class="nav">
    <a class="brand" href="../index.html">⚡ 信号早报</a>
    <div class="nav-links">
      <a class="pill primary" href="../index.html?cat={_esc(cat_id)}">⚡ 进入交互版「{_esc(meta["short"])}」频道</a>
      <a class="pill" href="../daily/{_esc(date_str)}.html">📅 今日全站日刊</a>
      <a class="pill" href="../rss-{_esc(cat_id)}.xml">📡 本频道 RSS</a>
    </div>
  </header>
  <section class="hero">
    <div class="hero-kicker">{_esc(meta["name"])} · 专属垂直早报</div>
    <h1>{_esc(ch_hl)}</h1>
    <div class="meta">更新于 {_esc(gen_at)} (GMT+8) · 本频道当前收录 {len(ch_events)} 条高信号精选</div>
    <div class="digest"><strong>🧠 频道速览：</strong>{_esc(ch_sum)}</div>
  </section>
  {_topic_nav_strip("../", active_cat=cat_id)}
  <main>
    {_render_event_articles(ch_events, limit=25) or '<div class="card">当前频道暂无更新，请稍后刷新。</div>'}
  </main>
  {_render_sub_cta(cat_id, heading=f"📬 免费订阅「{meta['short']}」每日 08:00 邮件晨报")}
  <footer>
    <span>⚡ 信号早报 · {_esc(meta["short"])}垂直频道</span>
    <span><a href="../index.html?cat={_esc(cat_id)}">交互版频道</a> · <a href="../daily/index.html">全部日刊归档</a> · <a href="../sitemap.xml">Sitemap</a></span>
  </footer>
</div>
</body>
</html>"""


def _render_weekly_page(arch_payloads: dict[str, dict], site_base: str, week_id: str) -> str:
    """Aggregate rolling up-to-7-day archive into a curated Weekly Signal Digest SEO edition."""
    dates_asc = sorted(arch_payloads.keys())
    latest_dt = dates_asc[-1] if dates_asc else datetime.now().strftime("%Y-%m-%d")
    span_str = f"{dates_asc[0]} ~ {latest_dt}" if len(dates_asc) > 1 else latest_dt
    canon = f"{site_base}/weekly/{week_id}.html"
    og_img = f"{site_base}/og-cover.png?v={latest_dt}"

    # Merge events across archived days, keeping best representative & accumulating cross-day presence
    by_key: dict[str, dict] = {}
    ent_totals: dict[str, int] = {}
    for dt in dates_asc:
        p = arch_payloads[dt]
        for ev in (p.get("events") or [])[:160]:
            for ent in (ev.get("entities") or []):
                ent_totals[ent] = ent_totals.get(ent, 0) + 1
            eid = str(ev.get("id") or "")
            if not eid:
                continue
            cur = by_key.get(eid)
            sc = float(ev.get("signal_score", 0) or 0)
            if cur is None:
                entry = dict(ev)
                entry["_days"] = {dt}
                entry["_peak_score"] = sc
                by_key[eid] = entry
            else:
                cur["_days"].add(dt)
                if sc > cur["_peak_score"]:
                    days_seen = cur["_days"]
                    entry = dict(ev)
                    entry["_days"] = days_seen
                    entry["_peak_score"] = sc
                    by_key[eid] = entry

    ranked = sorted(
        by_key.values(),
        key=lambda e: (-(len(e["_days"]) * 3.0 + e["_peak_score"]), -int(e.get("count", 1) or 1)),
    )
    top_weekly = ranked[:15]
    top_ents = sorted(ent_totals.items(), key=lambda kv: -kv[1])[:12]

    # Pick top 1 representative highlight per vertical across the week
    per_cat_top: list[tuple[str, dict]] = []
    for cid in TOPIC_SEO_META:
        hit = next((e for e in ranked if e.get("category") == cid), None)
        if hit:
            per_cat_top.append((cid, hit))

    latest_p = arch_payloads.get(latest_dt) or {}
    dig = latest_p.get("daily_digest") if isinstance(latest_p.get("daily_digest"), dict) else {}
    lead_hl = str(dig.get("headline") or f"{week_id} 全球高信号精选周刊").strip()
    w_feeds = int(latest_p.get("feeds_total") or 116)
    desc_txt = f"信号早报 {week_id}（{span_str}）精选周刊：汇集近 {len(dates_asc)} 天全球 {w_feeds} 个一手信源中热度最高、跨日发酵的 15 大里程碑事件与核心实体脉络。"

    json_ld = json.dumps(
        {
            "@context": "https://schema.org",
            "@type": "CollectionPage",
            "name": f"信号早报精选周刊 · {week_id}",
            "description": desc_txt,
            "url": canon,
            "dateModified": latest_dt,
            "inLanguage": "zh-CN",
        },
        ensure_ascii=False,
    ).replace("</", "<\\/")

    ent_pills = "".join(
        f'<a class="pill" href="../index.html">#{_esc(ent)} <span style="opacity:0.7;">({cnt})</span></a>'
        for ent, cnt in top_ents
    )
    cat_summary_rows = "".join(
        f'<div class="cal-row"><a class="tag" style="text-decoration:none;" href="../topic/{cid}.html">{_esc(TOPIC_SEO_META[cid]["name"])}</a> '
        f'<a href="{_esc(ev.get("url", "#"))}" target="_blank" rel="noopener noreferrer" style="color:var(--text);font-weight:700;text-decoration:none;">'
        f'{_esc((ev.get("title_zh") or ev.get("title") or "").strip())} ↗</a></div>'
        for cid, ev in per_cat_top
    )

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<title>信号早报精选周刊 {week_id} ({span_str}) · 本周 15 大里程碑事件 | 信号早报</title>
<meta name="description" content="{_esc(desc_txt)}" />
<link rel="canonical" href="{_esc(canon)}" />
<meta property="og:type" content="article" />
<meta property="og:title" content="信号早报精选周刊 · {week_id}" />
<meta property="og:description" content="{_esc(desc_txt)}" />
<meta property="og:image" content="{_esc(og_img)}" />
<meta property="og:url" content="{_esc(canon)}" />
<script type="application/ld+json">{json_ld}</script>
<style>{_SEO_CSS}</style>
</head>
<body>
<div class="wrap">
  <header class="nav">
    <a class="brand" href="../index.html">⚡ 信号早报</a>
    <div class="nav-links">
      <a class="pill primary" href="../index.html">⚡ 实时交互版（含 AI 总编）</a>
      <a class="pill" href="../daily/index.html">📚 每日归档</a>
      <a class="pill" href="../asset/index.html">📊 45 标的百科</a>
      <a class="pill" href="../rss-featured.xml">📡 精选 RSS</a>
      <a class="pill" href="../podcast.xml">🎙️ 双人播客</a>
    </div>
  </header>

  <section class="hero">
    <div class="hero-kicker">📰 SIGNAL BRIEF WEEKLY · {_esc(week_id)}</div>
    <h1>本周全球高信号精选周刊（{_esc(span_str)}）</h1>
    <div class="meta">涵盖近 {len(dates_asc)} 天归档 · 从全球 {w_feeds} 个中英文信源提炼本周 Top 15 里程碑事件 · 最新主线：{_esc(lead_hl)}</div>
    <div style="margin-top:12px;display:flex;gap:6px;flex-wrap:wrap;align-items:center;">
      <span style="font-size:12px;color:var(--muted);font-weight:800;">🔥 本周高频实体：</span>{ent_pills}
    </div>
  </section>

  <section class="cal-box">
    <div style="font-weight:900;font-size:14.5px;margin-bottom:6px;">🗂️ 本周 13 大板块代表头条一览</div>
    {cat_summary_rows}
  </section>

  <main>
    <h2 style="font-size:17px;margin:18px 0 12px;">🏆 本周 Top 15 高信号里程碑事件</h2>
    {_render_event_articles(top_weekly, limit=15)}
  </main>

  {_render_sub_cta("all", heading="📬 免费订阅信号早报 · 每日 08:00 晨报 + 每周精选复盘")}

  <footer>
    <span>⚡ 信号早报精选周刊 · 自动沉淀跨日高信号事件</span>
    <span><a href="../index.html">实时交互版</a> · <a href="../daily/index.html">每日归档</a> · <a href="../sitemap.xml">Sitemap</a></span>
  </footer>
</div>
</body>
</html>"""


def _render_asset_page(asset: dict, payload: dict, all_assets: list[dict], site_base: str) -> str:
    sym = str(asset.get("symbol") or "").strip()
    slug = _asset_slug(sym)
    label = str(asset.get("label") or sym).strip()
    en_name = ASSET_EN_MAP.get(sym, "")
    kind = str(asset.get("kind") or "index")
    kind_zh, kind_en, topic_cat = ASSET_KIND_META.get(kind, ("全球行情", "Global Markets", "finance"))
    date_str = str(payload.get("date") or datetime.now().strftime("%Y-%m-%d"))
    gen_at = str(payload.get("generated_at") or date_str)
    feeds_total = int(payload.get("feeds_total") or 116)
    price_str = _fmt_asset_price(asset.get("price"), asset.get("decimals", 2))
    pct = float(asset.get("pct") or 0.0)
    pct_cls = "mkt-up" if pct >= 0 else "mkt-dn"
    pct_sign = "+" if pct >= 0 else ""
    pct_str = f"{pct_sign}{pct:.2f}%"
    canon = f"{site_base}/asset/{slug}.html"
    og_img = f"{site_base}/og-cover.png?v={date_str}"
    sym_q = quote(sym, safe="")
    interactive_zh = f"../index.html?ticker={sym_q}"
    interactive_en = f"../index.html?ticker={sym_q}&lang=en"
    yh_url = f"https://finance.yahoo.com/quote/{sym_q}/"

    name_combo = f"{label} ({en_name} · {sym})" if (en_name and en_name.lower() != label.lower()) else f"{label} ({sym})"
    page_title = f"{name_combo} 今日实时行情、技术指标与全球新闻 | Signal Brief 信号早报"
    desc_txt = (
        f"{name_combo} 最新报价 {price_str}（当日 {pct_str}）。"
        f"查看 MA20/MA50/MA200、RSI(14)、MACD 技术指标、52 周分位，以及来自全球 {feeds_total} 个中英文权威信源的相关要闻与影响分析。"
    )

    events = payload.get("events") or []
    matched_events, has_direct = _match_asset_events(asset, events, limit=12)
    section_title = (
        f"今日与「{label}」直接相关的全球高信号新闻（{len(matched_events)} 篇）"
        if has_direct
        else f"「{kind_zh}」板块今日高信号相关动态（{len(matched_events)} 篇）"
    )

    same_kind_peers = [
        a for a in all_assets
        if str(a.get("symbol") or "") != sym and (
            a.get("kind") == kind or (kind in ("cmdty", "fx") and a.get("kind") in ("cmdty", "fx"))
        )
    ]
    peer_links = "".join(
        f'<a class="mkt-box" style="text-decoration:none;color:inherit;" href="./{_esc(_asset_slug(str(p.get("symbol") or "")))}.html">'
        f'<span><strong>{_esc(p.get("label"))}</strong> <span style="color:var(--muted);font-size:11px;">{_esc(p.get("symbol"))}</span></span>'
        f'<span class="{"mkt-up" if float(p.get("pct") or 0) >= 0 else "mkt-dn"}">'
        f'{"+" if float(p.get("pct") or 0) >= 0 else ""}{float(p.get("pct") or 0):.2f}%</span></a>'
        for p in same_kind_peers[:12]
    )

    json_ld = json.dumps(
        {
            "@context": "https://schema.org",
            "@type": "WebPage",
            "name": page_title,
            "description": desc_txt,
            "url": canon,
            "dateModified": gen_at,
            "inLanguage": ["zh-CN", "en"],
            "breadcrumb": {
                "@type": "BreadcrumbList",
                "itemListElement": [
                    {"@type": "ListItem", "position": 1, "name": "Signal Brief 信号早报", "item": f"{site_base}/"},
                    {"@type": "ListItem", "position": 2, "name": "45 全球核心标的百科", "item": f"{site_base}/asset/"},
                    {"@type": "ListItem", "position": 3, "name": name_combo, "item": canon},
                ],
            },
        },
        ensure_ascii=False,
    ).replace("</", "<\\/")

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<title>{_esc(page_title)}</title>
<meta name="description" content="{_esc(desc_txt[:180])}" />
<link rel="canonical" href="{_esc(canon)}" />
<meta property="og:type" content="website" />
<meta property="og:title" content="{_esc(page_title)}" />
<meta property="og:description" content="{_esc(desc_txt[:180])}" />
<meta property="og:image" content="{_esc(og_img)}" />
<meta property="og:url" content="{_esc(canon)}" />
<meta name="twitter:card" content="summary_large_image" />
<script type="application/ld+json">{json_ld}</script>
<style>{_SEO_CSS}
.asset-snap {{ display:flex; flex-wrap:wrap; align-items:baseline; gap:14px; margin:14px 0 12px; padding:12px 14px; border-radius:11px; background:var(--surface-2); border:1px solid var(--border); }}
.asset-px {{ font-size:28px; font-weight:900; font-variant-numeric:tabular-nums; letter-spacing:-0.02em; }}
.asset-chg {{ font-size:17px; font-weight:800; font-variant-numeric:tabular-nums; }}
.cta-row {{ display:flex; flex-wrap:wrap; gap:8px; margin-top:12px; }}
</style>
</head>
<body>
<div class="wrap">
  <header class="nav">
    <a class="brand" href="../index.html">⚡ 信号早报</a>
    <div class="nav-links">
      <a class="pill primary" href="{_esc(interactive_zh)}">📈 打开交互 K 线</a>
      <a class="pill" href="./index.html">📊 全部 45 标的</a>
      <a class="pill" href="../daily/index.html">📚 每日归档</a>
      <a class="pill" href="../topic/{_esc(topic_cat)}.html">{_esc((TOPIC_SEO_META.get(topic_cat) or {}).get("name", "相关板块"))}</a>
    </div>
  </header>

  <section class="hero">
    <div class="hero-kicker">GLOBAL ASSET SIGNAL · {_esc(kind_zh)} · {_esc(kind_en)} · {_esc(sym)}</div>
    <h1>{_esc(name_combo)} 实时行情与全球新闻</h1>
    <div class="meta">更新时间：{_esc(gen_at)} (GMT+8) · 实时聚合全球 {feeds_total} 个中英文一手信源 · 免登录免费查看</div>
    <div class="asset-snap">
      <span class="asset-px">{_esc(price_str)}</span>
      <span class="asset-chg {pct_cls}">{_esc(pct_str)}</span>
      <span style="font-size:12.5px;color:var(--muted);">含 1M / 3M / 6M / YTD / 1Y / 3Y / 5Y / MAX 交互走势 + MA20/50/200 · RSI(14) · MACD 技术诊断</span>
    </div>
    <div class="cta-row">
      <a class="pill primary" href="{_esc(interactive_zh)}">📊 打开 {_esc(label)} 交互 K 线 &amp; 技术面诊断 ↗</a>
      <a class="pill" href="{_esc(interactive_en)}">🌐 Open Interactive Chart (English) ↗</a>
      <a class="pill" href="{_esc(yh_url)}" target="_blank" rel="noopener noreferrer">Yahoo Finance ↗</a>
    </div>
  </section>

  <main>
    <h2 style="font-size:17px;margin:18px 0 12px;">{_esc(section_title)}</h2>
    {_render_event_articles(matched_events, limit=12)}
  </main>

  <section class="cal-box">
    <div style="font-weight:900;font-size:14.5px;margin-bottom:8px;">同板块核心标的快速切换（{_esc(kind_zh)}）</div>
    <div class="mkt-grid">{peer_links}</div>
  </section>

  {_render_sub_cta(topic_cat, heading=f"📬 追踪「{label}」与全球核心资产 · 免费订阅每日 08:00 晨报")}

  <footer>
    <span>⚡ Signal Brief 信号早报 · 45 全球核心资产百科 · 支持 Remote MCP AI 工具直连</span>
    <span><a href="../index.html">实时交互版</a> · <a href="./index.html">全部标的</a> · <a href="../sitemap.xml">Sitemap</a></span>
  </footer>
</div>
</body>
</html>"""


def _render_asset_index(all_assets: list[dict], payload: dict, site_base: str) -> str:
    date_str = str(payload.get("date") or datetime.now().strftime("%Y-%m-%d"))
    gen_at = str(payload.get("generated_at") or date_str)
    canon = f"{site_base}/asset/"
    og_img = f"{site_base}/og-cover.png?v={date_str}"

    buckets: list[tuple[str, str, list[str]]] = [
        ("全球核心股指", "Global Equity Indices", ["index"]),
        ("美股 AI 与科技巨头", "US AI & Big Tech", ["tech"]),
        ("中港核心龙头股", "China & Hong Kong Leaders", ["cn_hk"]),
        ("美债利率与恐慌波动率", "US Rates & Volatility", ["rates"]),
        ("大宗商品与全球外汇", "Commodities & FX", ["cmdty", "fx"]),
        ("加密资产与概念股", "Crypto & Digital Assets", ["crypto"]),
    ]

    sections_html = []
    for zh_t, en_t, kinds in buckets:
        grp = [a for a in all_assets if a.get("kind") in kinds]
        if not grp:
            continue
        boxes = []
        for a in grp:
            sym = str(a.get("symbol") or "")
            slug = _asset_slug(sym)
            en_name = ASSET_EN_MAP.get(sym, "")
            px = _fmt_asset_price(a.get("price"), a.get("decimals", 2))
            pct = float(a.get("pct") or 0.0)
            cls = "mkt-up" if pct >= 0 else "mkt-dn"
            sign = "+" if pct >= 0 else ""
            sub_lbl = f"{sym}" + (f" · {en_name}" if en_name and en_name.lower() != str(a.get("label") or "").lower() else "")
            boxes.append(
                f'<a class="mkt-box" style="text-decoration:none;color:inherit;flex-direction:column;align-items:flex-start;gap:4px;padding:10px 12px;" href="./{_esc(slug)}.html">'
                f'<div style="width:100%;display:flex;justify-content:space-between;align-items:baseline;gap:6px;">'
                f'<strong style="font-size:13.5px;">{_esc(a.get("label"))}</strong>'
                f'<span class="{cls}" style="font-variant-numeric:tabular-nums;">{sign}{pct:.2f}%</span></div>'
                f'<div style="width:100%;display:flex;justify-content:space-between;font-size:11.5px;color:var(--muted);">'
                f'<span>{_esc(sub_lbl)}</span><span style="font-variant-numeric:tabular-nums;color:var(--text);font-weight:700;">{_esc(px)}</span></div></a>'
            )
        sections_html.append(
            f'<section class="cal-box"><div style="font-weight:900;font-size:15px;margin-bottom:8px;">'
            f'{_esc(zh_t)} <span style="font-weight:600;font-size:12px;color:var(--muted);">· {_esc(en_t)} ({len(grp)})</span></div>'
            f'<div class="mkt-grid" style="grid-template-columns:repeat(auto-fill,minmax(220px,1fr));">{"".join(boxes)}</div></section>'
        )

    json_ld = json.dumps(
        {
            "@context": "https://schema.org",
            "@type": "CollectionPage",
            "name": f"全球 {len(all_assets)} 大核心金融资产行情与新闻百科 | Signal Brief 信号早报",
            "description": "一站查看标普500、纳斯达克、英伟达、苹果、微软、腾讯、阿里、茅台、宁德时代、黄金、原油、美债收益率与比特币实时行情、技术指标与全球一手新闻。",
            "url": canon,
            "dateModified": gen_at,
        },
        ensure_ascii=False,
    ).replace("</", "<\\/")

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<title>全球 {len(all_assets)} 大核心资产实时行情、技术面与新闻百科 | Signal Brief 信号早报</title>
<meta name="description" content="免费查看全球 {len(all_assets)} 个核心股指、美股 AI 巨头、中港龙头（腾讯/阿里/茅台/宁德时代）、美债利率、黄金原油与比特币实时行情、技术指标与 116 源双语相关新闻。" />
<link rel="canonical" href="{_esc(canon)}" />
<meta property="og:type" content="website" />
<meta property="og:title" content="全球 {len(all_assets)} 大核心资产实时行情与新闻百科 | 信号早报" />
<meta property="og:image" content="{_esc(og_img)}" />
<meta property="og:url" content="{_esc(canon)}" />
<script type="application/ld+json">{json_ld}</script>
<style>{_SEO_CSS}</style>
</head>
<body>
<div class="wrap">
  <header class="nav">
    <a class="brand" href="../index.html">⚡ 信号早报</a>
    <div class="nav-links">
      <a class="pill primary" href="../index.html">⚡ 实时交互终端（支持任意全球标的搜索）</a>
      <a class="pill" href="../index.html?lang=en">🌐 English UI</a>
      <a class="pill" href="../daily/index.html">📚 每日归档</a>
      <a class="pill" href="../weekly/index.html">📰 每周周刊</a>
    </div>
  </header>

  <section class="hero">
    <div class="hero-kicker">GLOBAL MARKETS DIRECTORY · {len(all_assets)} CORE ASSETS</div>
    <h1>全球 {len(all_assets)} 大核心资产行情与新闻百科</h1>
    <div class="meta">更新时间：{_esc(gen_at)} (GMT+8) · 点击任意标的查看今日匹配双语新闻，并一键直达交互 K 线（1M–MAX + MA/RSI/MACD 技术指标）</div>
  </section>

  <main>{"".join(sections_html)}</main>

  {_render_sub_cta("finance", heading="📬 免费订阅每日 08:00 全球财经与科技早报")}

  <footer>
    <span>⚡ Signal Brief 信号早报 · 全球 116 源中英文财经与科技实时情报站</span>
    <span><a href="../index.html">实时交互版</a> · <a href="../daily/index.html">每日归档</a> · <a href="../sitemap.xml">Sitemap</a></span>
  </footer>
</div>
</body>
</html>"""


def _truncate_svg_text(text: str, max_units: int = 58) -> str:
    """Truncate mixed CJK/ASCII text neatly by visual width units (CJK ~2, ASCII ~1)."""
    out: list[str] = []
    units = 0
    for ch in str(text or "").strip():
        w = 2 if ord(ch) > 127 else 1
        if units + w > max_units:
            return "".join(out).rstrip() + "…"
        out.append(ch)
        units += w
    return "".join(out)


def _render_pulse_svg(payload: dict, unique_assets: list[dict], site_base: str, *, dark: bool = False) -> str:
    """Render a crisp 800x164 pure-vector editorial market & risk pulse SVG widget for READMEs/blogs."""
    host = urlparse(site_base).netloc or "signal-brief-e8i.pages.dev"
    gen_at = str(payload.get("generated_at") or payload.get("date") or "")[:16]
    feeds_ok = int(payload.get("feeds_ok") or payload.get("feeds_total") or 116)
    feeds_total = int(payload.get("feeds_total") or 116)
    dig = payload.get("daily_digest") if isinstance(payload.get("daily_digest"), dict) else {}
    headline = _truncate_svg_text(str(dig.get("headline") or "Global Finance, AI & Macro Real-Time Signal Terminal"), 68)
    rp = payload.get("risk_pulse") if isinstance(payload.get("risk_pulse"), dict) else {}
    risk_score = rp.get("score")
    risk_lbl = f"RISK {int(risk_score)}/100" if isinstance(risk_score, (int, float)) else "LIVE PULSE"

    pal = (
        {
            "bg": "#0F141D",
            "card": "#171E2C",
            "border": "#2A3448",
            "ink": "#F8FAFC",
            "ink2": "#CBD5E1",
            "muted": "#94A3B8",
            "brand": "#60A5FA",
            "up": "#34D399",
            "dn": "#F87171",
            "pill_bg": "#1E293B",
        }
        if dark
        else {
            "bg": "#FFFFFF",
            "card": "#F8FAFC",
            "border": "#E2E8F0",
            "ink": "#0F172A",
            "ink2": "#334155",
            "muted": "#64748B",
            "brand": "#0F4C81",
            "up": "#0E7A4B",
            "dn": "#C81E1E",
            "pill_bg": "#EFF6FF",
        }
    )

    preferred_syms = ["^GSPC", "^IXIC", "^HSI", "NVDA", "BTC-USD"]
    by_sym = {str(a.get("symbol") or ""): a for a in unique_assets}
    tiles = [by_sym[s] for s in preferred_syms if s in by_sym]
    for a in unique_assets:
        if len(tiles) >= 5:
            break
        if a not in tiles:
            tiles.append(a)
    tiles = tiles[:5]

    tile_svgs: list[str] = []
    start_x = 20
    tile_w = 146
    gap = 7
    tile_y = 76
    tile_h = 56
    for idx, a in enumerate(tiles):
        x = start_x + idx * (tile_w + gap)
        sym = str(a.get("symbol") or "")
        name = ASSET_EN_MAP.get(sym) or str(a.get("label") or sym)
        if name == "S&P 500":
            short_n = "S&P 500"
        elif name == "Nasdaq Composite":
            short_n = "Nasdaq"
        elif name == "Hang Seng Index":
            short_n = "Hang Seng"
        else:
            short_n = _truncate_svg_text(name, 14)
        px = _fmt_asset_price(a.get("price"), a.get("decimals", 2))
        pct = float(a.get("pct") or 0.0)
        pct_col = pal["up"] if pct >= 0 else pal["dn"]
        pct_txt = f"{'+' if pct >= 0 else ''}{pct:.2f}%"
        tile_svgs.append(
            f'  <g transform="translate({x},{tile_y})">\n'
            f'    <rect width="{tile_w}" height="{tile_h}" rx="6" fill="{pal["card"]}" stroke="{pal["border"]}" stroke-width="1"/>\n'
            f'    <text x="10" y="20" font-size="11" font-weight="700" fill="{pal["muted"]}">{_esc(short_n)}</text>\n'
            f'    <text x="10" y="42" font-size="13.5" font-weight="800" fill="{pal["ink"]}" font-family="ui-monospace,SFMono-Regular,Menlo,monospace">{_esc(px)}</text>\n'
            f'    <text x="{tile_w - 10}" y="42" text-anchor="end" font-size="11.5" font-weight="800" fill="{pct_col}" font-family="ui-monospace,SFMono-Regular,Menlo,monospace">{_esc(pct_txt)}</text>\n'
            f"  </g>"
        )

    tiles_block = "\n".join(tile_svgs)
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="800" height="164" viewBox="0 0 800 164" role="img" aria-label="Signal Brief Live Global Markets &amp; AI Pulse">
  <title>Signal Brief · Live Global Markets &amp; AI Pulse ({_esc(gen_at)})</title>
  <style>
    text {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", "Hiragino Sans GB", sans-serif; }}
  </style>
  <rect x="0.5" y="0.5" width="799" height="163" rx="8" fill="{pal["bg"]}" stroke="{pal["border"]}" stroke-width="1"/>
  <rect x="0" y="0" width="800" height="4" rx="2" fill="{pal["brand"]}"/>
  <rect x="20" y="16" width="4" height="18" rx="1" fill="{pal["brand"]}"/>
  <text x="31" y="30" font-size="14" font-weight="800" fill="{pal["ink"]}">SIGNAL BRIEF</text>
  <text x="134" y="30" font-size="12" font-weight="600" fill="{pal["muted"]}">信号早报 · {feeds_ok}/{feeds_total} SOURCES · {_esc(gen_at)} GMT+8</text>
  <rect x="676" y="14" width="104" height="22" rx="11" fill="{pal["pill_bg"]}" stroke="{pal["border"]}" stroke-width="1"/>
  <text x="728" y="29" text-anchor="middle" font-size="10.5" font-weight="800" fill="{pal["brand"]}" font-family="ui-monospace,SFMono-Regular,Menlo,monospace">{_esc(risk_lbl)}</text>
  <text x="20" y="58" font-size="13.5" font-weight="700" fill="{pal["ink2"]}">{_esc(headline)}</text>
{tiles_block}
  <text x="20" y="151" font-size="10.5" font-weight="600" fill="{pal["muted"]}">Free Live Bilingual Terminal · 45 Assets &amp; Technicals · Dual-Host AI Podcast · 7-Tool Remote MCP</text>
  <text x="780" y="151" text-anchor="end" font-size="10.5" font-weight="800" fill="{pal["brand"]}" font-family="ui-monospace,SFMono-Regular,Menlo,monospace">{_esc(host)} ↗</text>
</svg>
"""


def _render_widgets_index(payload: dict, site_base: str) -> str:
    gen_at = str(payload.get("generated_at") or payload.get("date") or "")
    canon = f"{site_base}/widgets/"
    light_url = f"{site_base}/widgets/pulse.svg"
    dark_url = f"{site_base}/widgets/pulse-dark.svg"
    md_light = f"[![Signal Brief Live Pulse]({light_url})]({site_base}/?lang=en)"
    md_dark = f"[![Signal Brief Live Pulse]({dark_url})]({site_base}/?lang=en)"
    html_embed = f'<a href="{site_base}/" target="_blank" rel="noopener"><img src="{light_url}" alt="Signal Brief Live Global Markets &amp; AI Pulse" width="800" /></a>'

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<title>实时信号 SVG 嵌入挂件 | Signal Brief 信号早报</title>
<meta name="description" content="免费嵌入每 30 分钟自动更新的全球市场行情与 AI 早报实时 SVG 挂件，支持 GitHub README、个人博客、Notion 与 Obsidian。" />
<link rel="canonical" href="{_esc(canon)}" />
<style>{_SEO_CSS}
.w-card {{ background: var(--surface); border: 1px solid var(--border); border-radius: 13px; padding: 16px; margin-bottom: 16px; }}
.w-preview {{ margin: 10px 0 12px; overflow-x: auto; }}
.w-preview img {{ max-width: 100%; height: auto; display: block; border-radius: 8px; }}
.code-box {{ background: var(--surface-2); border: 1px solid var(--border); border-radius: 8px; padding: 10px 12px; font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 12px; overflow-x: auto; white-space: pre-wrap; word-break: break-all; color: var(--text); }}
.copy-btn {{ margin-top: 8px; cursor: pointer; padding: 6px 14px; border-radius: 8px; border: 1px solid var(--accent); background: var(--accent-soft); color: var(--accent); font-weight: 800; font-size: 12.5px; }}
</style>
</head>
<body>
<div class="wrap">
  <header class="nav">
    <a class="brand" href="../index.html">⚡ 信号早报</a>
    <div class="nav-links">
      <a class="pill primary" href="../index.html">⚡ 实时交互终端</a>
      <a class="pill" href="../asset/index.html">📊 45 标的百科</a>
      <a class="pill" href="../llms.txt">🤖 llms.txt</a>
      <a class="pill" href="../daily/index.html">📚 每日归档</a>
    </div>
  </header>

  <section class="hero">
    <div class="hero-kicker">EMBEDDABLE LIVE SVG WIDGETS · UPDATED EVERY 30 MIN</div>
    <h1>实时全球行情与早报 SVG 嵌入挂件</h1>
    <div class="meta">最近更新：{_esc(gen_at)} (GMT+8) · 纯矢量 SVG，零 JS、免鉴权、自动刷新，直接粘贴进 GitHub README / 个人博客 / Notion / Obsidian</div>
  </section>

  <section class="w-card">
    <div style="font-weight:900;font-size:15px;">浅色主题 · Light Editorial Card</div>
    <div class="w-preview"><img src="./pulse.svg" alt="Signal Brief Light SVG Widget" /></div>
    <div class="code-box" id="cLight">{_esc(md_light)}</div>
    <button type="button" class="copy-btn" data-copy="cLight">复制 Markdown 代码</button>
  </section>

  <section class="w-card">
    <div style="font-weight:900;font-size:15px;">暗夜主题 · Dark Terminal Card</div>
    <div class="w-preview"><img src="./pulse-dark.svg" alt="Signal Brief Dark SVG Widget" /></div>
    <div class="code-box" id="cDark">{_esc(md_dark)}</div>
    <button type="button" class="copy-btn" data-copy="cDark">复制 Markdown 代码</button>
  </section>

  <section class="w-card">
    <div style="font-weight:900;font-size:15px;">HTML 网站嵌入代码</div>
    <div class="code-box" id="cHtml">{_esc(html_embed)}</div>
    <button type="button" class="copy-btn" data-copy="cHtml">复制 HTML 代码</button>
  </section>

  <footer>
    <span>⚡ Signal Brief 信号早报 · 每 30 分钟自动更新</span>
    <span><a href="../index.html">返回首页</a> · <a href="../asset/index.html">45 标的百科</a> · <a href="../sitemap.xml">Sitemap</a></span>
  </footer>
</div>
<script>
document.querySelectorAll("[data-copy]").forEach(function(btn) {{
  btn.addEventListener("click", function() {{
    var el = document.getElementById(btn.getAttribute("data-copy"));
    if (!el) return;
    navigator.clipboard && navigator.clipboard.writeText(el.textContent || "");
    var old = btn.textContent;
    btn.textContent = "✅ 已复制";
    setTimeout(function() {{ btn.textContent = old; }}, 1500);
  }});
}});
</script>
</body>
</html>"""


def _render_llms_txt(payload: dict, unique_assets: list[dict], site_base: str) -> str:
    """Generate an llmstxt.org compliant /llms.txt index for AI search engines and agents."""
    date_str = str(payload.get("date") or datetime.now().strftime("%Y-%m-%d"))
    gen_at = str(payload.get("generated_at") or date_str)
    feeds_total = int(payload.get("feeds_total") or 116)
    dig = payload.get("daily_digest") if isinstance(payload.get("daily_digest"), dict) else {}
    headline = str(dig.get("headline") or "").strip()

    asset_lines = "\n".join(
        f"- [{a.get('label')} ({ASSET_EN_MAP.get(str(a.get('symbol') or ''), a.get('symbol'))} · {a.get('symbol')})]({site_base}/asset/{_asset_slug(str(a.get('symbol') or ''))}.html): Live price {_fmt_asset_price(a.get('price'), a.get('decimals', 2))} ({'+' if float(a.get('pct') or 0) >= 0 else ''}{float(a.get('pct') or 0):.2f}%)"
        for a in unique_assets[:20]
    )
    topic_lines = "\n".join(
        f"- [{meta['short']}]({site_base}/topic/{cid}.html): {meta['desc']}"
        for cid, meta in TOPIC_SEO_META.items()
    )

    return f"""# Signal Brief (信号早报)

> Zero-server-cost, 30-minute real-time bilingual (CN/EN) global finance, macro & AI news terminal, 45-asset live market & technical indicators workbench, daily dual-host AI podcast, and 7-tool zero-auth Remote MCP server.

- Last Updated: {gen_at} (GMT+8)
- Sources Tracked: {feeds_total} curated Chinese & English first-hand feeds across 13 verticals
- Today's Lead Headline: {headline}

## Live Interactive Terminal
- [Chinese Flagship UI]({site_base}/): Full interactive terminal with 116-source deduplicated news, Ground News cross-lingual bars, Semafor impact splits, 45-asset live quotes, Market Heatmap, and 1-click Daily Poster.
- [English Interactive UI]({site_base}/?lang=en): Full English interface with live market quotes, interactive charts, and original English headlines.
- [Direct Ticker Diagnostics Deep-Link]({site_base}/?ticker=NVDA&lang=en): Replace `NVDA` with any global stock, ETF, index, commodity, or crypto ticker (e.g., `0700.HK`, `600519.SS`, `BTC-USD`, `^GSPC`).

## Public Zero-Auth Remote MCP Server (Streamable HTTP JSON-RPC 2.0)
- Endpoint: {MCP_ENDPOINT_URL}
- Official MCP Registry ID: `io.github.ChengTang1205/signal-brief`
- Glama Connector (Grade A): https://glama.ai/mcp/connectors/io.github.ChengTang1205/signal-brief
- Tools: `get_top_signals`, `search_signals`, `get_market_and_risk_pulse`, `search_market_ticker`, `get_asset_technicals`, `get_entity_timeline`, `get_catalyst_calendar`

## Machine-Readable Feeds & Audio Podcast
- [Live JSON Payload]({site_base}/data/latest.json): Full structured daily events, 45-asset quotes, risk pulse, hot entities & catalyst calendar.
- [Featured High-Signal RSS]({site_base}/rss-featured.xml)
- [Full Site RSS]({site_base}/rss.xml)
- [Daily Dual-Host AI Podcast RSS]({site_base}/podcast.xml)
- [Apple Podcasts Show](https://podcasts.apple.com/hk/podcast/id6845326834)
- [Embeddable Live SVG Market Pulse Widgets]({site_base}/widgets/)

## Static Archives & Directories
- [45 Core Global Assets Directory]({site_base}/asset/)
- [Daily Static Archives]({site_base}/daily/)
- [Weekly Milestone Digest]({site_base}/weekly/)
- [XML Sitemap]({site_base}/sitemap.xml)

## Top Tracked Assets (Sample of 45 Static SEO Pages)
{asset_lines}

## 13 News Verticals
{topic_lines}

## Open Source
- [GitHub Repository (MIT License)](https://github.com/ChengTang1205/signal-brief)
"""


def write_seo_static_bundle(
    app_dir: Path,
    payload: dict,
    *,
    site_url: str | None = None,
    arch_dir: Path | None = None,
) -> dict[str, int]:
    """Generate static daily editions, 13 topic pages, 45 asset pages, Weekly Digest, llms.txt, IndexNow key, SVG widgets, sitemap.xml & robots.txt."""
    site_base = get_site_base_url(site_url)
    daily_dir = app_dir / "daily"
    topic_dir = app_dir / "topic"
    weekly_dir = app_dir / "weekly"
    asset_dir = app_dir / "asset"
    widgets_dir = app_dir / "widgets"
    daily_dir.mkdir(parents=True, exist_ok=True)
    topic_dir.mkdir(parents=True, exist_ok=True)
    weekly_dir.mkdir(parents=True, exist_ok=True)
    asset_dir.mkdir(parents=True, exist_ok=True)
    widgets_dir.mkdir(parents=True, exist_ok=True)

    today_str = str(payload.get("date") or datetime.now().strftime("%Y-%m-%d"))
    arch_payloads: dict[str, dict] = {today_str: payload}

    if arch_dir and arch_dir.exists():
        for f in sorted(arch_dir.glob("????-??-??.json"), reverse=True)[:7]:
            if f.stem in arch_payloads:
                continue
            try:
                arch_payloads[f.stem] = json.loads(f.read_text(encoding="utf-8"))
            except Exception:
                continue

    all_dates = sorted(arch_payloads.keys(), reverse=True)
    editions_meta: list[dict] = []
    for dt in all_dates:
        p = arch_payloads[dt]
        dig = p.get("daily_digest") if isinstance(p.get("daily_digest"), dict) else {}
        (daily_dir / f"{dt}.html").write_text(_render_daily_page(p, all_dates, site_base), encoding="utf-8")
        editions_meta.append(
            {
                "date": dt,
                "generated_at": str(p.get("generated_at") or dt),
                "headline": str(dig.get("headline") or f"{dt} 全球高信号热点早报").strip(),
                "summary": str(dig.get("summary") or "").strip(),
                "count": len(p.get("events") or []),
            }
        )

    # Prune stale daily HTML pages no longer in rolling archive
    keep_html = {f"{d}.html" for d in all_dates} | {"index.html"}
    for old_html in daily_dir.glob("*.html"):
        if old_html.name not in keep_html:
            old_html.unlink(missing_ok=True)

    (daily_dir / "index.html").write_text(_render_daily_index(editions_meta, site_base), encoding="utf-8")

    for cat_id in TOPIC_SEO_META:
        (topic_dir / f"{cat_id}.html").write_text(_render_topic_page(cat_id, payload, site_base), encoding="utf-8")

    # Generate automatic Weekly Signal Digest (/weekly/index.html + /weekly/YYYY-Www.html)
    try:
        iso_y, iso_w, _ = datetime.strptime(today_str, "%Y-%m-%d").isocalendar()
    except Exception:
        iso_y, iso_w, _ = datetime.now().isocalendar()
    week_id = f"{iso_y}-W{iso_w:02d}"
    weekly_html = _render_weekly_page(arch_payloads, site_base, week_id)
    (weekly_dir / f"{week_id}.html").write_text(weekly_html, encoding="utf-8")
    (weekly_dir / "index.html").write_text(weekly_html, encoding="utf-8")

    # Generate 45 core asset static SEO landing pages (/asset/index.html + /asset/<slug>.html)
    raw_assets = [a for a in (payload.get("market_ticker") or []) if isinstance(a, dict) and a.get("symbol")]
    seen_slugs: set[str] = set()
    unique_assets: list[dict] = []
    for a in raw_assets:
        sl = _asset_slug(str(a.get("symbol") or ""))
        if not sl or sl in seen_slugs:
            continue
        seen_slugs.add(sl)
        unique_assets.append(a)
    asset_slugs: list[str] = []
    for a in unique_assets:
        sl = _asset_slug(str(a.get("symbol") or ""))
        (asset_dir / f"{sl}.html").write_text(_render_asset_page(a, payload, unique_assets, site_base), encoding="utf-8")
        asset_slugs.append(sl)
    keep_asset_html = {f"{sl}.html" for sl in asset_slugs} | {"index.html"}
    for old_asset_html in asset_dir.glob("*.html"):
        if old_asset_html.name not in keep_asset_html:
            old_asset_html.unlink(missing_ok=True)
    (asset_dir / "index.html").write_text(_render_asset_index(unique_assets, payload, site_base), encoding="utf-8")

    # Generate embeddable live SVG widgets (/widgets/pulse.svg, pulse-dark.svg, index.html)
    (widgets_dir / "pulse.svg").write_text(_render_pulse_svg(payload, unique_assets, site_base, dark=False), encoding="utf-8")
    (widgets_dir / "pulse-dark.svg").write_text(_render_pulse_svg(payload, unique_assets, site_base, dark=True), encoding="utf-8")
    (widgets_dir / "index.html").write_text(_render_widgets_index(payload, site_base), encoding="utf-8")

    # Generate /llms.txt (AI search & agent index) + public IndexNow verification key file
    (app_dir / "llms.txt").write_text(_render_llms_txt(payload, unique_assets, site_base), encoding="utf-8")
    indexnow_key = get_indexnow_key()
    (app_dir / f"{indexnow_key}.txt").write_text(f"{indexnow_key}\n", encoding="utf-8")

    # Generate sitemap.xml & robots.txt
    url_entries: list[tuple[str, str, str, str]] = [
        (f"{site_base}/", today_str, "hourly", "1.0"),
        (f"{site_base}/daily/", today_str, "daily", "0.9"),
        (f"{site_base}/weekly/", today_str, "weekly", "0.9"),
        (f"{site_base}/weekly/{week_id}.html", today_str, "weekly", "0.85"),
        (f"{site_base}/asset/", today_str, "hourly", "0.9"),
        (f"{site_base}/widgets/", today_str, "hourly", "0.75"),
    ]
    for dt in all_dates:
        url_entries.append((f"{site_base}/daily/{dt}.html", dt, "daily", "0.85"))
    for cat_id in TOPIC_SEO_META:
        url_entries.append((f"{site_base}/topic/{cat_id}.html", today_str, "hourly", "0.8"))
    for sl in asset_slugs:
        url_entries.append((f"{site_base}/asset/{sl}.html", today_str, "hourly", "0.8"))
    url_entries.append((f"{site_base}/rss.xml", today_str, "hourly", "0.6"))
    url_entries.append((f"{site_base}/rss-featured.xml", today_str, "hourly", "0.65"))
    url_entries.append((f"{site_base}/podcast.xml", today_str, "daily", "0.6"))
    url_entries.append((f"{site_base}/llms.txt", today_str, "daily", "0.7"))

    sitemap_body = "\n".join(
        f"  <url><loc>{_esc(loc)}</loc><lastmod>{_esc(lm)}</lastmod><changefreq>{cf}</changefreq><priority>{pr}</priority></url>"
        for loc, lm, cf, pr in url_entries
    )
    sitemap_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        f"{sitemap_body}\n"
        "</urlset>\n"
    )
    (app_dir / "sitemap.xml").write_text(sitemap_xml, encoding="utf-8")

    host_clean = urlparse(site_base).netloc or "signal-brief-e8i.pages.dev"
    robots_txt = (
        "User-agent: *\n"
        "Allow: /\n\n"
        f"# Host: {host_clean}\n"
        f"Sitemap: {site_base}/sitemap.xml\n"
    )
    (app_dir / "robots.txt").write_text(robots_txt, encoding="utf-8")

    return {
        "daily_pages": len(all_dates),
        "topic_pages": len(TOPIC_SEO_META),
        "asset_pages": len(asset_slugs),
        "sitemap_urls": len(url_entries),
    }
