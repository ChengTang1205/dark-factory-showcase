"""Zero-dependency SEO Static Daily Edition, Topic Landing Page, Sitemap & Robots generator.

Generates crawler-friendly, zero-JS-required HTML5 + JSON-LD pages inside brief_app/:
  - daily/YYYY-MM-DD.html   (Permanent static daily brief archive for Google/Bing/Baidu indexing)
  - daily/index.html        (Archive directory linking all daily editions & 13 topics)
  - topic/{cat}.html        (13 keyword-rich static vertical landing pages)
  - sitemap.xml             (Full XML sitemap referencing SITE_BASE_URL)
  - robots.txt              (Crawler directives + Sitemap location)
"""

from __future__ import annotations

import html
import json
import os
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse

DEFAULT_SITE_URL = "https://signal-brief-e8i.pages.dev"
SUBSCRIBE_API_URL = "https://signal-brief-subscribe.signal-brief-ctang.workers.dev/subscribe"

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
            boxes.append(f'<div class="mkt-box"><span>{_esc(m.get("label"))}</span><span class="{cls}">{arr}{abs(pct):.2f}%</span></div>')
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


def write_seo_static_bundle(
    app_dir: Path,
    payload: dict,
    *,
    site_url: str | None = None,
    arch_dir: Path | None = None,
) -> dict[str, int]:
    """Generate static daily editions, 13 topic landing pages, Weekly Digest, sitemap.xml & robots.txt."""
    site_base = get_site_base_url(site_url)
    daily_dir = app_dir / "daily"
    topic_dir = app_dir / "topic"
    weekly_dir = app_dir / "weekly"
    daily_dir.mkdir(parents=True, exist_ok=True)
    topic_dir.mkdir(parents=True, exist_ok=True)
    weekly_dir.mkdir(parents=True, exist_ok=True)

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

    # Generate sitemap.xml & robots.txt
    url_entries: list[tuple[str, str, str, str]] = [
        (f"{site_base}/", today_str, "hourly", "1.0"),
        (f"{site_base}/daily/", today_str, "daily", "0.9"),
        (f"{site_base}/weekly/", today_str, "weekly", "0.9"),
        (f"{site_base}/weekly/{week_id}.html", today_str, "weekly", "0.85"),
    ]
    for dt in all_dates:
        url_entries.append((f"{site_base}/daily/{dt}.html", dt, "daily", "0.85"))
    for cat_id in TOPIC_SEO_META:
        url_entries.append((f"{site_base}/topic/{cat_id}.html", today_str, "hourly", "0.8"))
    url_entries.append((f"{site_base}/rss.xml", today_str, "hourly", "0.6"))
    url_entries.append((f"{site_base}/rss-featured.xml", today_str, "hourly", "0.65"))
    url_entries.append((f"{site_base}/podcast.xml", today_str, "daily", "0.6"))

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

    return {"daily_pages": len(all_dates), "topic_pages": len(TOPIC_SEO_META), "sitemap_urls": len(url_entries)}
