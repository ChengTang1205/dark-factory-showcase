"""Static bilingual engineering blog generator for Signal Brief (/blog/).

Generates SEO-friendly CN & EN architecture write-ups with bidirectional hreflang,
TechArticle JSON-LD, architecture tables, honest cost breakdown, and live demos.
"""

from __future__ import annotations

import html
import json
from pathlib import Path

BLOG_POSTS: list[dict[str, str]] = [
    {
        "slug": "zero-cost-serverless-finance-terminal-zh",
        "alt_slug": "zero-cost-serverless-finance-terminal-en",
        "lang": "zh-CN",
        "hreflang": "zh-CN",
        "alt_hreflang": "en",
        "date": "2026-12-11",
        "updated": "2026-12-15",
        "title": "零成本实战：用 GitHub Actions + 免费 Gemini + Cloudflare 搭一个 120 源双语财经情报与 MCP 终端",
        "desc": "不买 VPS、不交月费，如何用 GitHub Actions、免费 Google AI Studio（Gemini 3.5 Flash-Lite）、Cloudflare Pages、4 个 Workers 与 D1 打造 120 源双语新闻、45 资产 K 线、20 组对比工具、双人播客与 7 工具 Remote MCP 终端。",
        "read_min": "8 分钟阅读",
    },
    {
        "slug": "zero-cost-serverless-finance-terminal-en",
        "alt_slug": "zero-cost-serverless-finance-terminal-zh",
        "lang": "en",
        "hreflang": "en",
        "alt_hreflang": "zh-CN",
        "date": "2026-12-11",
        "updated": "2026-12-15",
        "title": "How I Built a $0 Serverless Bilingual Finance & AI Terminal on Free Gemini, Cloudflare Pages, 4 Workers, D1, and Remote MCP",
        "desc": "A practical engineering breakdown of building a true $0/mo real-time global finance & AI news terminal with 120 feeds, free Gemini 3.5 Flash-Lite, 45 live tickers + 20 comparison pages, a daily dual-host AI podcast, first-party D1 analytics, and a 7-tool Remote MCP server.",
        "read_min": "8 min read",
    },
]


def _esc(val: object) -> str:
    return html.escape(str(val if val is not None else ""), quote=True)


def _article_body_zh(site_base: str) -> str:
    return f"""
<article class="card" style="padding:24px 26px;line-height:1.82;">
  <p>大多数个人开发者在做财经或科技情报站时，很快会遇到同一堵墙：买一台云服务器 + 维护数据库 + 跑定时爬虫 + 接大模型 API + 套行情数据接口，还没来得及有第一个真实用户，每个月先掏出去几十美元和一堆运维精力。</p>
  <p><strong>信号早报（Signal Brief）</strong>走了一条完全相反的路：<strong>零常驻服务器、纯静态 + 边缘无服务器架构</strong>。整套系统把 120 个全球中英文一手媒体（华尔街见闻、CNBC、BBC、Hacker News、GitHub Trending、SemiAnalysis、Stratechery、NBA 中文/外网快讯等）、45 个全球核心资产实时行情与 20 组高频标的对比工具、每日双人 AI 音频播客，以及可供 Claude / Cursor 直连的 7 工具公开 Remote MCP，全部塞进了 GitHub Actions、免费 Google AI Studio 与 Cloudflare 的免费额度里。</p>
  <p>在线体验：<a href="{_esc(site_base)}/" style="color:var(--accent);font-weight:700;">{_esc(site_base)}/</a> ｜ 金融对比工具：<a href="{_esc(site_base)}/tools/" style="color:var(--accent);font-weight:700;">{_esc(site_base)}/tools/</a> ｜ 开源仓库：<a href="https://github.com/ChengTang1205/signal-brief" target="_blank" rel="noopener" style="color:var(--accent);font-weight:700;">ChengTang1205/signal-brief (MIT)</a></p>

  <h2 style="margin-top:26px;">1. 整体架构：把重计算留在 Actions，把低延迟留给边缘节点</h2>
  <p>整套架构按「冷/热数据分离」拆成 6 个极轻量的组件：</p>
  <ul class="bullets" style="font-size:14.2px;color:var(--text);">
    <li><strong>GitHub Actions（每 30 分钟离线编校）</strong>：并发抓取 120 个 RSS/Atom/JSON 源，用本地语义与实体锚点去重压缩 ~50% 重复报道，生成 55 KB gzip 首屏轻载包 <code>latest-top.json</code> + 完整 <code>latest.json</code>、13 频道 RSS、双人对话 MP3 + <code>podcast.xml</code>，以及 180+ 个静态 SEO 页面（永久 Git 分支日刊归档、中英双语 45 标的百科、20 组 <code>/compare/</code> 对比页、30 个热议实体时间线、<code>llms.txt</code> 与 <code>sitemap.xml</code>）。</li>
    <li><strong>Cloudflare Pages（静态托管与 PWA）</strong>：直接托管零框架单文件前端 <code>flagship_index.html</code>（支持渐进式首屏加载、PWA 一键固定桌面与 08:30 日历提醒 <code>.ics</code>）与全部静态归档，全球 CDN 秒开、天然抗突发流量。</li>
    <li><strong>Worker #1 <code>signal-brief-quotes</code>（实时行情与技术指标）</strong>：60 秒边缘缓存刷新 45 个核心资产报价、美债 10Y-3M 利差、VIX 与加密情绪；点击任意标的按需计算 <code>1M–MAX</code> 历史走势、<code>MA20/50/200</code>、<code>RSI(14)</code>、<code>MACD</code> 和 52 周分位，并支持全球任意美/港/A 股搜索。</li>
    <li><strong>Worker #2 <code>signal-brief-mcp</code>（7 工具免鉴权 Remote MCP）</strong>：基于 Streamable HTTP JSON-RPC 2.0，通过 Cloudflare <strong>Service Binding</strong> 零网络跳数直连 <code>signal-brief-quotes</code>，已上架官方 MCP Registry 与 Glama（Grade A）。</li>
    <li><strong>Worker #3 <code>signal-brief-subscribe</code> + Cloudflare D1（第一方实时 UV 雷达 &amp; 邮件订阅）</strong>：在边缘对 <code>date + IP + UA + 加密盐值</code> 做 SHA-256 哈希去重，不落盘原始 IP、无 Cookie 弹窗，却能实时看清每天的真实独立访客、回访留存与来源渠道。</li>
    <li><strong>Worker #4 <code>signal-brief-ai-qa</code> + Workers AI + KV</strong>：支撑站内流式单篇追问、个股涨跌 AI 归因和自选组合简报，24 小时 KV 共享缓存让重复提问几乎零消耗。</li>
  </ul>

  <h2 style="margin-top:26px;">2. 真实成本清单（零套路透明拆解）</h2>
  <div class="cal-box" style="margin:14px 0;">
    <div class="cal-row"><strong>GitHub Actions + GitHub Pages</strong> — <strong>$0 / 月</strong>（公开仓库无限分钟数，单次增量构建约 50–80 秒）</div>
    <div class="cal-row"><strong>Cloudflare Pages + 4 个 Workers + D1 + KV</strong> — <strong>$0 / 月</strong>（Free Plan 每日 10 万次 Worker 请求、D1 500 万次读，个人站余量极充裕）</div>
    <div class="cal-row"><strong>免费大模型编校（Google AI Studio <code>gemini-3.5-flash-lite</code>）</strong> — <strong>$0 / 月</strong>（配合 7 天本地增量去重缓存，热更新单次仅需 ~5 次请求；同时兼容 DeepSeek / 任意 OpenAI 接口，并内置本地 Argos CTranslate2 离线兜底）</div>
    <div class="cal-row"><strong>Edge-TTS 双人播客 + 渐进式首屏</strong> — <strong>$0 / 月</strong>（自动合成每日双主持人 MP3；首屏仅拉取 55 KB gzip 的 <code>latest-top.json</code>，体积下降 83%，后台静默补全 500+ 条完整资讯）</div>
  </div>

  <h2 style="margin-top:26px;">3. 踩过的 5 个真实工程坑与解法</h2>
  <ol style="padding-left:20px;font-size:14.2px;">
    <li style="margin-bottom:10px;"><strong>前端「AI 塑料模板感」怎么破？</strong> 第一版做完后被朋友评价“一眼 AI 写的”。后来彻底推翻渐变发光卡片，改用 <em>Yahoo Finance × Financial Times × Ground News × Semafor</em> 四重报刊骨架：实景配图破文字墙、极细分割线、零 UI Emoji、黑体/宋体切换、外媒 vs 中文源覆盖比例条，再把「核心影响」和「多源视角」拆成清晰双栏，阅读效率瞬间拉开差距。</li>
    <li style="margin-bottom:10px;"><strong>播客音频不能每次构建覆写同一个 URL</strong>：Apple Podcasts 和小宇宙会按 <code>&lt;guid&gt;</code> 和音频 URL 校验历史单集。我们改成每日生成带 SHA-256 指纹的不可变 MP3 文件并从线上归档冷恢复，确保每天 08:00 准时出新一期且往期链接永不失效。</li>
    <li style="margin-bottom:10px;"><strong>日刊静态页如果按 7 天滚动删除，SEO 权重永远攒不起来</strong>：早期为了省缓存把超过 7 天的 <code>daily/*.html</code> 删了，结果搜索引擎刚收录完就变 404。现在改成永久累计静态日刊，配合 <code>/en/asset/*</code> 双语 <code>hreflang</code>、30 个热议实体 7 日时间线、专属 <code>1200×630</code> PNG 分享图，并在每次部署后自动 POST <code>IndexNow</code> 秒推 Bing 与 AI 搜索。</li>
    <li style="margin-bottom:10px;"><strong>第三方统计工具在隐私浏览器下经常漏报</strong>：CF Web Analytics 容易被广告拦截器屏蔽，且只看粗略 Pageview。我们用 100 行 Worker + D1 做了第一方 <code>sendBeacon('/pulse')</code> 探针，加盐哈希区分新老访客、过滤自动化爬虫并支持 <code>?owner=1</code> 永久屏蔽自己，数据瞬间干净。</li>
    <li style="margin-bottom:10px;"><strong>跨 Worker 调用别走公网 HTTP</strong>：MCP Worker 最初通过公网 URL 调 Quotes Worker，既多一次 TLS 握手又可能撞同域路由限制；改成 Cloudflare <code>Service Binding</code> 后，内部调用延迟几乎降为 0ms。</li>
  </ol>

  <h2 style="margin-top:26px;">4. 1 行配置接入你的 AI 助手（免费免 Key）</h2>
  <p>如果你平时用 Claude Desktop、Cursor 或 Cherry Studio，可以直接把实时 120 源财经科技情报和全球任意股票技术指标接进去：</p>
  <pre style="background:var(--surface-2);border:1px solid var(--border);border-radius:10px;padding:14px;overflow-x:auto;font-size:13px;">{{
  "mcpServers": {{
    "signal-brief": {{
      "url": "https://signal-brief-mcp.signal-brief-ctang.workers.dev/mcp"
    }}
  }}
}}</pre>

  <p style="margin-top:18px;">整套代码已按 MIT 协议开源，欢迎 Fork 部署自己的专属情报站，也欢迎点进 <a href="{_esc(site_base)}/tools/" style="color:var(--accent);">20 组标的对比与金融工具</a>、<a href="{_esc(site_base)}/asset/" style="color:var(--accent);">45 标的百科</a>、<a href="{_esc(site_base)}/entity/" style="color:var(--accent);">30 热议实体时间线</a> 或 <a href="{_esc(site_base)}/widgets/" style="color:var(--accent);">实时 SVG 挂件</a> 实际体验。</p>
</article>
"""


def _article_body_en(site_base: str) -> str:
    return f"""
<article class="card" style="padding:24px 26px;line-height:1.82;">
  <p>Most indie financial news aggregators die from infrastructure drag before they ever reach 100 readers: a rented VPS, a managed database, brittle cron scrapers, paid market-data APIs, and constant maintenance.</p>
  <p><strong>Signal Brief</strong> takes the opposite constraint: <strong>zero always-on servers</strong>. Every 30 minutes, a fully automated serverless pipeline ingests 120 Chinese and English first-hand sources (CNBC, BBC, WSJ, Hacker News, GitHub Trending, SemiAnalysis, Stratechery, WallstreetCN, NBA feeds, and more), deduplicates cross-lingual coverage, tracks 45 live global tickers with technical indicators &amp; 20 comparison pages, synthesizes a daily two-host podcast, and exposes a zero-auth 7-tool Remote MCP server — all inside GitHub Actions, Google AI Studio's free tier, and Cloudflare's free tier.</p>
  <p>Live English Hub: <a href="{_esc(site_base)}/en/" style="color:var(--accent);font-weight:700;">{_esc(site_base)}/en/</a> &nbsp;|&nbsp; 20 Comparisons &amp; Tools: <a href="{_esc(site_base)}/tools/?lang=en" style="color:var(--accent);font-weight:700;">{_esc(site_base)}/tools/</a> &nbsp;|&nbsp; Source Code: <a href="https://github.com/ChengTang1205/signal-brief" target="_blank" rel="noopener" style="color:var(--accent);font-weight:700;">ChengTang1205/signal-brief (MIT)</a></p>

  <h2 style="margin-top:26px;">1. Architecture: Offline Heavy Lifting + Edge Low-Latency Reads</h2>
  <ul class="bullets" style="font-size:14.2px;color:var(--text);">
    <li><strong>GitHub Actions (every 30 min)</strong>: Fetches 120 feeds concurrently, runs local semantic + entity-anchor deduplication (~50% noise compression), generates a 55 KB gzip progressive first-paint slice (<code>latest-top.json</code>) + full <code>latest.json</code>, 13 vertical RSS feeds, immutable daily dual-host MP3 episodes + <code>podcast.xml</code>, and 180+ static SEO pages (Git-backed permanent daily archives, bilingual CN/EN 45-asset pages, 20 <code>/compare/</code> pages, 30 entity timelines, per-page 1200×630 PNG social cards, <code>llms.txt</code>, and <code>sitemap.xml</code>), then pings <strong>IndexNow</strong> post-deploy.</li>
    <li><strong>Cloudflare Pages + Installable PWA</strong>: Serves the single-file zero-framework frontend (with PWA install prompt &amp; 08:30 daily <code>.ics</code> calendar reminder) and static archive directly from the edge.</li>
    <li><strong>Worker #1 — <code>signal-brief-quotes</code></strong>: Refreshes 45 global assets (US/HK/China indices, AI leaders, Treasuries, VIX, commodities, FX, crypto) with 60s edge caching, plus on-demand <code>1M–MAX</code> chart history, <code>MA20/50/200</code>, <code>RSI(14)</code>, <code>MACD</code>, 52-week percentiles, and global stock/ETF search.</li>
    <li><strong>Worker #2 — <code>signal-brief-mcp</code></strong>: Public Streamable HTTP JSON-RPC 2.0 Remote MCP server connected to the quotes worker via Cloudflare <strong>Service Binding</strong> (zero public hops). Listed on the Official MCP Registry and Glama (Grade A).</li>
    <li><strong>Worker #3 — <code>signal-brief-subscribe</code> + Cloudflare D1</strong>: Privacy-first first-party UV analytics using daily salted SHA-256 hashes (no cookies, no raw IP storage) alongside newsletter waitlist storage.</li>
    <li><strong>Worker #4 — <code>signal-brief-ai-qa</code> + Workers AI + KV</strong>: Powers streaming article Q&amp;A, stock move attribution, and custom portfolio briefs backed by a 24-hour shared KV cache.</li>
  </ul>

  <h2 style="margin-top:26px;">2. Honest Monthly Cost Breakdown</h2>
  <div class="cal-box" style="margin:14px 0;">
    <div class="cal-row"><strong>GitHub Actions + GitHub Pages</strong> — <strong>$0/mo</strong> (public repo; incremental builds take ~55–80s)</div>
    <div class="cal-row"><strong>Cloudflare Pages + 4 Workers + D1 + KV</strong> — <strong>$0/mo</strong> (Free Plan: 100k Worker req/day, 5M D1 reads/day)</div>
    <div class="cal-row"><strong>Free Bilingual LLM (Google AI Studio <code>gemini-3.5-flash-lite</code>)</strong> — <strong>$0/mo</strong> (7-day incremental cache cuts warm builds to ~5 LLM calls/run; supports DeepSeek/OpenAI-compatible APIs and falls back gracefully to local CTranslate2 NMT offline)</div>
    <div class="cal-row"><strong>Edge-TTS Podcast + 55 KB Progressive Bootstrap</strong> — <strong>$0/mo</strong> (dual-host neural TTS + 83% lighter initial JSON payload via <code>latest-top.json</code>)</div>
  </div>

  <h2 style="margin-top:26px;">3. Five Real Engineering Lessons Along the Way</h2>
  <ol style="padding-left:20px;font-size:14.2px;">
    <li style="margin-bottom:10px;"><strong>Escaping the "AI-slop UI" look</strong>: Early iterations looked like a generic dark-glow template. Rebuilding around an editorial <em>Yahoo Finance × Financial Times × Ground News × Semafor</em> layout — crisp hairlines, real photography, cross-lingual source-split bars, and 2-column structured impact cards — dramatically improved readability.</li>
    <li style="margin-bottom:10px;"><strong>Immutable podcast audio archives</strong>: Podcast directories validate episode GUIDs and stable media URLs. Hashing each morning's MP3 into a content-addressed file and cold-restoring prior episodes guarantees zero broken enclosures.</li>
    <li style="margin-bottom:10px;"><strong>Never prune indexed SEO pages</strong>: Rolling 7-day deletion turns freshly indexed pages into 404s. Switching to permanent daily HTML retention, adding bilingual <code>hreflang</code> CN/EN asset pages, 30 entity timelines, and pure-Python slice-accelerated 1200×630 PNG OG cards turns every day's run into compounding search equity.</li>
    <li style="margin-bottom:10px;"><strong>First-party D1 analytics over ad-blocked scripts</strong>: A tiny <code>sendBeacon('/pulse')</code> endpoint in D1 gives accurate daily new vs. returning UV without third-party trackers or cookies, plus <code>?owner=1</code> self-muting.</li>
    <li style="margin-bottom:10px;"><strong>Use Service Bindings between Workers</strong>: Calling the quotes Worker from the MCP Worker over a Cloudflare Service Binding eliminates extra TLS hops and works reliably across edge colos.</li>
  </ol>

  <h2 style="margin-top:26px;">4. Connect to Claude / Cursor in 1 Line (Free, No API Key)</h2>
  <pre style="background:var(--surface-2);border:1px solid var(--border);border-radius:10px;padding:14px;overflow-x:auto;font-size:13px;">{{
  "mcpServers": {{
    "signal-brief": {{
      "url": "https://signal-brief-mcp.signal-brief-ctang.workers.dev/mcp"
    }}
  }}
}}</pre>

  <p style="margin-top:18px;">Everything is MIT-licensed. Try the <a href="{_esc(site_base)}/en/" style="color:var(--accent);">live English hub</a>, explore <a href="{_esc(site_base)}/tools/?lang=en" style="color:var(--accent);">20 stock/ETF comparisons &amp; calculators</a>, browse the <a href="{_esc(site_base)}/en/asset/" style="color:var(--accent);">45 Core Asset pages</a>, or drop a <a href="{_esc(site_base)}/widgets/" style="color:var(--accent);">live auto-updating SVG pulse widget</a> into your README.</p>
</article>
"""


def write_blog_pages(app_dir: Path, site_base: str, seo_css: str) -> list[str]:
    """Generate /blog/index.html and bilingual CN/EN technical write-ups; return generated URLs."""
    blog_dir = app_dir / "blog"
    blog_dir.mkdir(parents=True, exist_ok=True)
    urls: list[str] = [f"{site_base}/blog/"]

    cards_html = []
    for post in BLOG_POSTS:
        slug = post["slug"]
        alt_slug = post["alt_slug"]
        canon = f"{site_base}/blog/{slug}.html"
        alt_url = f"{site_base}/blog/{alt_slug}.html"
        zh_url = canon if post["lang"] == "zh-CN" else alt_url
        en_url = canon if post["lang"] == "en" else alt_url
        og_img = f"{site_base}/og-cover.png?v={post['date']}"
        is_en = post["lang"] == "en"
        urls.append(canon)

        json_ld = json.dumps(
            {
                "@context": "https://schema.org",
                "@type": "TechArticle",
                "headline": post["title"],
                "description": post["desc"],
                "datePublished": post["date"],
                "dateModified": post.get("updated", post["date"]),
                "inLanguage": post["lang"],
                "url": canon,
                "image": og_img,
                "author": {"@type": "Person", "name": "ChengTang1205", "url": "https://github.com/ChengTang1205"},
                "publisher": {"@type": "Organization", "name": "Signal Brief"},
            },
            ensure_ascii=False,
        ).replace("</", "<\\/")

        body_html = _article_body_en(site_base) if is_en else _article_body_zh(site_base)
        alt_label = "中文版" if is_en else "English Version"
        home_href = "../index.html?lang=en" if is_en else "../index.html"
        home_lbl = "Live Terminal (EN)" if is_en else "实时交互终端"
        asset_href = "../en/asset/index.html" if is_en else "../asset/index.html"
        asset_lbl = "45 Assets" if is_en else "45 标的百科"

        page_html = f"""<!DOCTYPE html>
<html lang="{_esc(post['lang'])}">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<title>{_esc(post['title'])} | Signal Brief</title>
<meta name="description" content="{_esc(post['desc'][:180])}" />
<link rel="canonical" href="{_esc(canon)}" />
<link rel="alternate" hreflang="zh-CN" href="{_esc(zh_url)}" />
<link rel="alternate" hreflang="en" href="{_esc(en_url)}" />
<link rel="alternate" hreflang="x-default" href="{_esc(en_url)}" />
<meta property="og:type" content="article" />
<meta property="og:title" content="{_esc(post['title'])}" />
<meta property="og:description" content="{_esc(post['desc'][:180])}" />
<meta property="og:image" content="{_esc(og_img)}" />
<meta property="og:url" content="{_esc(canon)}" />
<meta name="twitter:card" content="summary_large_image" />
<script type="application/ld+json">{json_ld}</script>
<style>{seo_css}</style>
</head>
<body>
<div class="wrap">
  <header class="nav">
    <a class="brand" href="{home_href}">⚡ Signal Brief</a>
    <div class="nav-links">
      <a class="pill primary" href="{home_href}">{home_lbl}</a>
      <a class="pill" href="./{_esc(alt_slug)}.html">{alt_label}</a>
      <a class="pill" href="{asset_href}">{asset_lbl}</a>
      <a class="pill" href="./index.html">Blog</a>
    </div>
  </header>

  <section class="hero">
    <div class="hero-kicker">ENGINEERING WRITE-UP · {_esc(post['date'])} · {_esc(post['read_min'])}</div>
    <h1>{_esc(post['title'])}</h1>
    <div class="meta">{_esc(post['desc'])}</div>
  </section>

  <main>{body_html}</main>

  <footer>
    <span>⚡ Signal Brief · Open-Source $0 Serverless Intelligence Terminal</span>
    <span><a href="{home_href}">{home_lbl}</a> · <a href="./index.html">Blog</a> · <a href="../sitemap.xml">Sitemap</a></span>
  </footer>
</div>
</body>
</html>"""
        (blog_dir / f"{slug}.html").write_text(page_html, encoding="utf-8")

        cards_html.append(
            f'<article class="card">'
            f'<div class="card-meta"><span class="tag">{_esc(post["lang"])}</span>'
            f'<span>{_esc(post["date"])}</span><span>· {_esc(post["read_min"])}</span></div>'
            f'<h2><a href="./{_esc(slug)}.html">{_esc(post["title"])} →</a></h2>'
            f'<p class="snip">{_esc(post["desc"])}</p>'
            f"</article>"
        )

    idx_canon = f"{site_base}/blog/"
    index_html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<title>技术博客与架构复盘 · Engineering Blog | Signal Brief 信号早报</title>
<meta name="description" content="信号早报（Signal Brief）开源架构复盘与零成本 Serverless 实战文章（中英双语）：Cloudflare Pages、Workers、D1、Remote MCP 与自动化 SEO。" />
<link rel="canonical" href="{_esc(idx_canon)}" />
<style>{seo_css}</style>
</head>
<body>
<div class="wrap">
  <header class="nav">
    <a class="brand" href="../index.html">⚡ 信号早报</a>
    <div class="nav-links">
      <a class="pill primary" href="../index.html">⚡ 实时交互终端</a>
      <a class="pill" href="../index.html?lang=en">English UI</a>
      <a class="pill" href="../asset/index.html">45 标的百科</a>
      <a class="pill" href="../entity/index.html">30 热议实体</a>
    </div>
  </header>
  <section class="hero">
    <div class="hero-kicker">SIGNAL BRIEF ENGINEERING BLOG</div>
    <h1>技术博客与零成本架构实战（中英双语）</h1>
    <div class="meta">拆解 Signal Brief 如何在 $0 服务器成本下稳定运转 120 源财经科技新闻、免费 Gemini 编校、45 全球资产 K 线、20 组对比页、双人播客与 7 工具 Remote MCP。</div>
  </section>
  <main>{"".join(cards_html)}</main>
  <footer>
    <span>⚡ Signal Brief 信号早报 · MIT Open Source</span>
    <span><a href="../index.html">返回首页</a> · <a href="https://github.com/ChengTang1205/signal-brief" target="_blank" rel="noopener">GitHub</a> · <a href="../sitemap.xml">Sitemap</a></span>
  </footer>
</div>
</body>
</html>"""
    (blog_dir / "index.html").write_text(index_html, encoding="utf-8")
    return urls
