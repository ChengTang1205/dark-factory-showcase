"""Generate the financial tools, comparison entry points and their social cards."""

from __future__ import annotations

from html import escape
from pathlib import Path
from shutil import copyfile

if __package__:
    from .brief_og import _FastCanvas
    from .site_config import service_urls
else:
    from brief_og import _FastCanvas
    from site_config import service_urls


COMPARE = {
    "nvda-vs-tsm": (
        "NVDA,TSM", "英伟达与台积电",
        "把英伟达和台积电的美国上市证券放到同一条时间轴，比较芯片设计和制造环节的价格变化。",
        "先查看近一年走势，再切换到近三年。留意两条曲线从什么时候开始分开，以及各自从阶段高点回落了多少。",
    ),
    "qqq-vs-voo": (
        "QQQ,VOO", "纳斯达克 100 与标普 500 ETF",
        "对比两只美股 ETF 的价格走势、区间涨跌和最大回撤。",
        'QQQ 跟踪纳斯达克 100 指数，VOO 跟踪标普 500 指数。比较时可以分别观察今年以来和近五年的价格变化。'
        '基金资料见 <a href="https://www.invesco.com/us/en/financial-products/etfs/invesco-qqq-trust-series-1.html">Invesco QQQ</a>'
        ' 和 <a href="https://advisors.vanguard.com/investments/products/voo/vanguard-s-and-p-500-etf">Vanguard VOO</a>。',
    ),
    "0700-hk-vs-9988-hk": (
        "0700.HK,9988.HK", "腾讯与阿里巴巴",
        "在相同周期内比较腾讯控股与阿里巴巴的港股走势，查看区间涨跌和最大回撤。",
        "这里选用两只港股。若某个时间段价格走势分化，可在早报里分别查看两家公司的财报、业务更新和市场报道。",
    ),
    "nvda-vs-tsm-vs-avgo": (
        "NVDA,TSM,AVGO", "英伟达、台积电与博通",
        "将三只芯片股从共同的价格基准出发，比较区间涨跌和回撤。",
        "可以从近一年切到近三个月，观察三只股票的相对次序是否变化。若某条曲线的终点更高，也可对照它在途中经历的最大回撤。",
    ),
}

TOOLS = {
    "tools": ("金融工具", "Financial tools", "比较股票与 ETF，按月模拟定投，查看复利的逐年变化。"),
    "tools/stock-compare": ("股票与 ETF 对比", "Stock & ETF compare", "选择 2 至 4 个股票或 ETF 代码，比较同一时间段的价格变化。"),
    "tools/compound-interest": ("复利计算器", "Compound growth", "输入初始本金、年化收益率和年数，查看逐年复利与本金的变化。"),
    "tools/dca-calculator": ("定投计算器", "Monthly investing", "设置每月投入和扣款时点，比较累计投入与期末余额。"),
}


def _card(path: Path, caption: str, compare: bool) -> None:
    canvas = _FastCanvas()
    white, mint = (246, 250, 255), (103, 221, 194)
    canvas.draw_text("SIGNAL BRIEF", 64, 74, 6, white)
    canvas.fill_rect(64, 158, 1072, 2, (73, 106, 144))
    scale = min(14, 1060 // (6 * len(caption)))
    canvas.draw_text(caption, 64, 250, scale, mint)
    line = "PRICE CHANGE / DRAWDOWN" if compare else "FINANCIAL TOOLS"
    canvas.draw_text(line, 64, 480, 5, white)
    canvas.save_png(path)


def _picker(root: str, symbols: str, custom: bool, available: bool) -> str:
    if not available:
        return (f'<div class="guide"><h2>此站尚未接入历史行情</h2>'
                f'<p>站点维护者可配置 <code>SIGNAL_QUOTES_BASE</code> 开启走势对比。</p>'
                f'<a href="{root}tools/dca-calculator/">使用离线定投计算器 →</a></div>')
    fields = (
        f'<label>股票或 ETF 代码<input type="text" name="compare" required value="{symbols}" '
        'maxlength="64" autocapitalize="characters" spellcheck="false"></label>'
        '<small>以逗号分隔，例如 QQQ, VOO, SPY</small>'
        if custom else f'<input type="hidden" name="compare" value="{symbols}">'
    )
    periods = {"1M": "近一个月", "3M": "近三个月", "6M": "近六个月", "YTD": "今年以来",
               "1Y": "近一年", "3Y": "近三年", "5Y": "近五年"}
    choices = "".join(
        f'<option value="{key}"{" selected" if key == "1Y" else ""}>{label}</option>'
        for key, label in periods.items()
    )
    return f"""<form action="{root}" method="get" id="compare">
      {fields}
      <label>对比周期<select name="range">{choices}</select></label>
      <input type="hidden" name="utm_source" value="tools_compare">
      <button type="submit">查看交互图表 →</button>
    </form>"""


def _backtest() -> str:
    return """<section id="history" hidden>
      <h2>历史定投回测</h2>
      <p>每月以美元买入同一只证券，查看历史投入与期末市值。</p>
      <div class="sheet">
        <form id="backtest">
          <label>美国上市证券<select name="symbol">
            <optgroup label="ETF"><option>QQQ</option><option>VOO</option><option>SPY</option></optgroup>
            <optgroup label="股票"><option>NVDA</option><option>TSM</option><option>AVGO</option></optgroup>
          </select></label>
          <label>每月投入（美元）<input type="number" name="deposit" min="0.01" max="1000000000" required step="0.01" value="1000"></label>
          <label>完整月份<select name="months">
            <option value="12">近 12 个月</option><option value="36">近 36 个月</option>
            <option value="60">近 60 个月</option><option value="120">近 120 个月</option>
          </select></label>
          <button>运行历史回测</button>
        </form>
        <div class="results" aria-live="polite">
          <p id="historical-status">选择标的和期限，运行后查看每月买入记录。</p>
          <div id="historical-result" hidden>
            期末市值（美元）<strong id="market-value"></strong>
            <div class="totals"><div>累计投入<b id="historical-cost"></b></div><div>累计盈亏<b id="historical-gain"></b></div></div>
            <details><summary>每月买入明细（美元）</summary>
              <table><thead><tr><th>月份</th><th>收盘价</th><th>期末市值</th></tr></thead><tbody id="purchases"></tbody></table>
            </details>
          </div>
        </div>
      </div>
      <p class="method">数据来自 Yahoo Finance 月线。按美东时间排除本月，每个完整月份取该月收盘价买入，允许碎股，期末按最后一次买入价估值。仅按美元报价计算，不含分红再投资、税费和汇率变化。</p>
    </section>"""


def _calculator(monthly: bool) -> str:
    deposit = 1000 if monthly else 0
    initial = 0 if monthly else 10000
    jump = '<p id="history-link" hidden><a href="#history">使用历史月线回测 ↓</a></p>' if monthly else ""
    return f"""{jump}<section class="sheet">
      <form id="calculator" data-tool="{'dca' if monthly else 'compound'}">
        <label>初始本金<input type="number" name="initial" min="0" max="1000000000" required step="0.01" value="{initial}"></label>
        <label>每月投入<input type="number" name="deposit" min="0" max="1000000000" required step="0.01" value="{deposit}"></label>
        <div class="pair">
          <label>有效年化率 (%)<input type="number" name="annual" min="-100" max="100" step="0.01" required value="5"></label>
          <label>年数<input type="number" name="years" min="1" max="60" required value="10"></label>
        </div>
        <label>每月投入时间<select name="timing"><option value="end">月末</option><option value="start">月初</option></select></label>
        <button type="submit">计算</button>
      </form>
      <div class="results" aria-live="polite">
        <p id="invalid" hidden>请检查输入范围及小数位数。</p>
        <div id="outcome" hidden>
          <span id="term"></span>
          <strong id="balance"></strong>
          <div class="totals"><div>累计投入<b id="cost"></b></div><div>累计盈亏<b id="gain"></b></div></div>
          <div id="plot" aria-hidden="true"></div>
          <div class="key">逐年余额 <span>累计投入</span></div>
          <details><summary>每年明细</summary>
            <table><thead><tr><th>年份</th><th>累计投入</th><th>年末余额</th></tr></thead><tbody id="rows"></tbody></table>
          </details>
        </div>
        <noscript>启用 JavaScript 后可在本机进行计算。</noscript>
      </div>
    </section>
    <section class="note"><h2>如何计算</h2>
      <p>假设每月收益率固定，按 (1 + 有效年化率) 的十二次方根减 1 计算。月初投入参与当月复利，月末投入从下月开始计息。每月投入设为 0 即可模拟一次性投入。</p>
      <p>这是固定收益率的假设情景。金额沿用输入的同一币种，忽略税费与通胀。所有金额仅在本机计算，分享链接只包含工具地址。</p></section>
    {_backtest() if monthly else ""}"""


def _links(root: str, path: str) -> str:
    items = []
    for key, (symbols, title, _, _) in COMPARE.items():
        if path != f"compare/{key}":
            items.append(f'<a href="{root}compare/{key}/"><strong>{symbols.replace(",", " / ")}</strong>{title} ↗</a>')
    return '<section><h2>热门对比</h2><div class="links">' + "".join(items) + "</div></section>"


def write_tools(app_dir: Path, site_base: str) -> list[str]:
    """Publish self-contained static pages under either a domain or a project prefix."""
    base = site_base.rstrip("/")
    quotes = bool(service_urls(base)["QUOTES_BASE"])
    assets = Path(__file__).with_name("tools")
    (app_dir / "tools").mkdir(exist_ok=True, parents=True)
    for asset in ("tools.css", "tools.js"):
        copyfile(assets / asset, app_dir / "tools" / asset)
    urls = []
    pages = dict(TOOLS)
    for slug, (symbols, label, description, _) in COMPARE.items():
        pair = symbols.replace(",", " vs ")
        pages[f"compare/{slug}"] = (f"{label}对比", pair, description)

    for path, (heading, caption, description) in pages.items():
        root = "../" * len(path.split("/"))
        canonical = f"{base}/{path}/"
        urls.append(canonical)
        preview = f"{path}/card.png"
        is_pair = path.startswith("compare/")
        title = f"{caption} · {heading}" if is_pair else heading
        _card(app_dir / preview, caption, is_pair)
        nav = "".join(
            f'<a href="{root}{href}/"{" aria-current=page" if path == href else ""}>{label}</a>'
            for href, (label, _, _) in TOOLS.items()
        )
        if path in ("tools/dca-calculator", "tools/compound-interest"):
            content = _calculator(path == "tools/dca-calculator")
        elif path == "tools":
            content = f"""<section class="sheet">
              {_picker(root, "NVDA,TSM,AVGO", True, quotes)}
              <div class="guide">
                <h2>一次投入或每月定投</h2>
                <p>用相同的假设年化率，看看不同投入节奏对十年后余额的影响。</p>
                <a class="scenario" href="./compound-interest/"><strong>复利计算器 →</strong>一次存入 10,000，利息如何逐年增加？</a>
                <a class="scenario" href="./dca-calculator/"><strong>定投计算器 →</strong>每月投入 1,000，月初和月末扣款有何差别？</a>
              </div></section>"""
        else:
            symbols = "NVDA,TSM,AVGO"
            note = "可在图表中切换周期、添加标的或导出图片。切换起点时，留意累计变化和最大回撤是否同步改变。"
            if is_pair:
                symbols, _, _, note = COMPARE[path.split("/")[-1]]
            content = f"""<section class="sheet">
              {_picker(root, symbols, not is_pair, quotes)}
              <div class="guide"><h2>{caption if is_pair else '如何读懂对比图'}</h2>
                <p>{note}</p><p>图表以区间起始价格为基准。最大回撤表示从区间内某个高点到随后低点的最大跌幅。长周期以周线采样，可能略去周内波动。</p>
                <p>数据由主站行情服务提供，采用各自报价币种，未计入汇率变化、分红再投资或交易成本。</p>
              </div></section>"""
        html = f"""<!doctype html>
<html lang="zh-CN"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escape(title)} | 信号早报</title>
<link rel="canonical" href="{escape(canonical)}">
<meta name="description" content="{description}">
<meta property="og:title" content="{escape(title)} | 信号早报">
<meta property="og:description" content="{description}">
<meta property="og:type" content="website">
<meta property="og:url" content="{escape(canonical)}">
<meta property="og:image" content="{escape(base)}/{preview}">
<meta name="twitter:card" content="summary_large_image">
<link rel="stylesheet" href="{root}tools/tools.css">
<script defer src="{root}tools/tools.js"></script>
</head><body>
<header><a class="brand" href="{root}?utm_source=tools">信号早报 <b>Signal Brief</b></a>
<a href="{root}?utm_source=tools">最新早报 →</a></header>
<nav>{nav}</nav>
<main><h1>{heading}</h1><p class="intro">{description}</p>
{content}
<div class="share"><button type="button" id="copy">复制本页链接</button><span role="status" id="status"></span></div>
{_links(root, path)}
</main>
<footer><a href="{root}builder/">定制你的早报</a><a href="https://github.com/ChengTang1205/signal-brief">GitHub 源码 ↗</a></footer>
</body></html>"""
        (app_dir / path / "index.html").write_text(html, encoding="utf-8")
    return urls
