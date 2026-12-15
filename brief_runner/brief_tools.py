"""Generate the financial tools, comparison entry points and their social cards."""

from __future__ import annotations

from html import escape
import json
from pathlib import Path
from shutil import copyfile

if __package__:
    from .brief_og import _FastCanvas
    from .brief_comparison import RANGES, comparison_html, load_histories, snapshot
    from .site_config import service_urls
else:
    from brief_og import _FastCanvas
    from brief_comparison import RANGES, comparison_html, load_histories, snapshot
    from site_config import service_urls


COMPARE = {
    "nvda-vs-tsm": (
        "NVDA,TSM", "英伟达与台积电",
        "把英伟达和台积电的美国上市证券放到同一条时间轴，比较芯片设计和制造环节的价格变化。",
        "先查看近一年走势，再切换到近三年。留意两条曲线从什么时候开始分开，以及各自从阶段高点回落了多少。",
        "NVIDIA and TSMC",
        "Compare the US-listed shares of NVIDIA and TSMC over the same period.",
        "Switch between one and three years. Note when the lines diverge and how far each security falls from its peak.",
    ),
    "qqq-vs-voo": (
        "QQQ,VOO", "纳斯达克 100 与标普 500 ETF",
        "对比两只美股 ETF 的价格走势、区间涨跌和最大回撤。",
        'QQQ 跟踪纳斯达克 100 指数，VOO 跟踪标普 500 指数。比较时可以分别观察今年以来和近五年的价格变化。'
        '基金资料见',
        "Nasdaq-100 and S&P 500 ETFs",
        "Compare prices, returns and maximum drawdowns for QQQ and VOO.",
        "QQQ tracks the Nasdaq-100 and VOO tracks the S&P 500. Compare year-to-date and five-year returns. Fund information from",
    ),
    "0700-hk-vs-9988-hk": (
        "0700.HK,9988.HK", "腾讯与阿里巴巴",
        "在相同周期内比较腾讯控股与阿里巴巴的港股走势，查看区间涨跌和最大回撤。",
        "这里选用两只港股。若某个时间段价格走势分化，可在早报里分别查看两家公司的财报、业务更新和市场报道。",
        "Tencent and Alibaba",
        "Compare returns and maximum drawdowns for the Hong Kong listings of Tencent and Alibaba.",
        "When the price trends diverge, check each company’s earnings and business updates in the news feed.",
    ),
    "nvda-vs-tsm-vs-avgo": (
        "NVDA,TSM,AVGO", "英伟达、台积电与博通",
        "将三只芯片股从共同的价格基准出发，比较区间涨跌和回撤。",
        "可以从近一年切到近三个月，观察三只股票的相对次序是否变化。若某条曲线的终点更高，也可对照它在途中经历的最大回撤。",
        "NVIDIA, TSMC and Broadcom",
        "Compare returns and drawdowns for three semiconductor stocks from a common starting point.",
        "Check whether the rankings change from one year to three months. Compare each final return with the largest drawdown along the way.",
    ),
    "nvda-vs-amd": (
        "NVDA,AMD", "英伟达与 AMD",
        "同轴对比全球两大 GPU 与数据中心 AI 算力芯片龙头（NVDA vs AMD）的区间收益与最大回撤。",
        "英伟达主导训练与推理生态，AMD 主打数据中心 GPU 与 CPU 双线追赶。切换近一年与近三年走势，观察产品迭代周期中的收益剪刀差。",
        "NVIDIA and AMD",
        "Compare price changes and drawdowns for AI chip rivals NVIDIA (NVDA) and AMD.",
        "Compare 1-year and 3-year normalized returns to see how product cycles and data-center AI demand drove divergence between NVDA and AMD.",
    ),
    "aapl-vs-msft": (
        "AAPL,MSFT", "苹果与微软",
        "比较全球市值最高的两大科技巨头（AAPL vs MSFT）在相同时间窗口下的收益表现与回撤韧性。",
        "苹果侧重消费硬件与服务生态，微软侧重企业云与 AI 生产力。对比近三年和近五年走势，观察两家巨头的抗回撤能力。",
        "Apple and Microsoft",
        "Compare normalized returns and maximum drawdowns for mega-cap tech leaders Apple (AAPL) and Microsoft (MSFT).",
        "Contrast Apple’s consumer hardware ecosystem with Microsoft’s cloud and enterprise AI growth across 1Y, 3Y and 5Y horizons.",
    ),
    "spy-vs-qqq": (
        "SPY,QQQ", "标普 500 SPY 与纳指 100 QQQ",
        "对比美股最具代表性的宽基指数 ETF（SPY）与科技成长 ETF（QQQ）的区间收益与回撤差距。",
        "SPY 覆盖美国 500 家大盘企业，QQQ 聚焦纳斯达克前 100 家非金融巨头。在加息周期与 AI 牛市中，两者的弹性与最大回撤截然不同。",
        "SPY and QQQ ETFs",
        "Compare S&P 500 (SPY) vs Nasdaq-100 (QQQ) performance and drawdowns over 1M to 5Y.",
        "SPY tracks the broad S&P 500 while QQQ tilts heavily toward mega-cap technology. Compare upside capture against drawdown depth.",
    ),
    "voo-vs-vti": (
        "VOO,VTI", "Vanguard 标普 500 VOO 与全美市场 VTI",
        "对比定投群体最常纠结的两只 Vanguard 核心指数 ETF（VOO vs VTI）的长期收益重合度与细微差异。",
        "VOO 持有标普 500 大盘股，VTI 额外纳入中小盘美股。切换至近三年和近五年，观察大盘龙头领跑阶段两者的微小分化。",
        "VOO and VTI ETFs",
        "Compare Vanguard S&P 500 (VOO) vs Vanguard Total Stock Market (VTI) returns and drawdowns.",
        "VOO holds large-cap US stocks while VTI adds mid- and small-cap exposure. Compare 3Y and 5Y curves to inspect tracking divergence.",
    ),
    "tsla-vs-byd": (
        "TSLA,1211.HK", "特斯拉与比亚迪",
        "同屏对比中美两大新能源车与智驾龙头（特斯拉 TSLA vs 比亚迪 1211.HK）的价格走势与波动幅度。",
        "两只股票分别以美元和港元计价。特斯拉估值高度绑定 FSD 智驾与机器人预期，比亚迪侧重全球销量规模与垂直供应链优势。",
        "Tesla and BYD",
        "Compare EV leaders Tesla (TSLA) and BYD (1211.HK) across returns and maximum drawdowns.",
        "Note that TSLA trades in USD and 1211.HK in HKD. Compare how autonomy narratives vs global EV volume growth shaped both curves.",
    ),
    "btc-vs-gold": (
        "BTC-USD,GC=F", "比特币与黄金",
        "对比数字黄金（比特币 BTC-USD）与传统避险资产（COMEX 黄金 GC=F）在通胀、利率与地缘周期中的收益与波动。",
        "观察两者在不同宏观环境下的相关性变化：风险偏好升温时比特币弹性更大，避险潮来袭时黄金的回撤通常显著更小。",
        "Bitcoin and Gold",
        "Compare Bitcoin (BTC-USD) and COMEX Gold (GC=F) returns and drawdowns over the same timeframe.",
        "Contrast Bitcoin’s high-beta liquidity sensitivity against Gold’s defensive drawdown profile across 1Y, 3Y and 5Y periods.",
    ),
    "googl-vs-meta": (
        "GOOGL,META", "谷歌与 Meta",
        "对比全球两大数字广告与开源/闭源 AI 大模型巨头（GOOGL vs META）的股价收益与回撤表现。",
        "两家公司核心现金牛均来自数字广告，同时重金投入 AI 算力资本开支。结合早报 AI 频道观察资本开支与广告变现节奏。",
        "Alphabet and Meta",
        "Compare Alphabet (GOOGL) and Meta Platforms (META) returns and drawdowns.",
        "Both giants pair high-margin digital ads with massive AI capex. Compare how markets rewarded AI monetization across multiple horizons.",
    ),
    "tsm-vs-asml": (
        "TSM,ASML", "台积电与阿斯麦 ASML",
        "对比全球半导体制造绝对垄断环节的两大核心支柱：晶圆代工龙头台积电（TSM）与光刻机龙头 ASML。",
        "台积电直接受益于 AI 芯片流片与先进封装扩产，ASML 反映全球晶圆厂资本开支周期与出口管制预期。",
        "TSMC and ASML",
        "Compare semiconductor supply-chain pillars TSMC (TSM) and ASML over 1M to 5Y.",
        "TSMC captures immediate AI wafer demand while ASML tracks multi-year fab capex and export-control cycles.",
    ),
    "nvda-vs-aapl": (
        "NVDA,AAPL", "英伟达与苹果",
        "对比 AI 算力基础设施王者（NVDA）与消费电子终端霸主（AAPL）在近年市值登顶之争中的收益差距。",
        "观察近一年与近三年收益率曲线，对比高弹性算力周期股与高现金流消费科技龙头的风险收益特征。",
        "NVIDIA and Apple",
        "Compare AI infrastructure leader NVIDIA (NVDA) against consumer tech giant Apple (AAPL).",
        "Compare the risk-reward profile of high-growth AI silicon against Apple’s steady cash-flow compounding across 1Y and 3Y.",
    ),
    "amzn-vs-msft": (
        "AMZN,MSFT", "亚马逊与微软",
        "对比全球前两大公有云厂商（AWS 母公司亚马逊 AMZN vs Azure 母公司微软 MSFT）的区间收益与回撤。",
        "两家巨头均在重仓 AI 云基础设施与自研芯片，切换近一年与今年以来周期，观察云增速预期差带来的走势分化。",
        "Amazon and Microsoft",
        "Compare cloud and AI titans Amazon (AMZN) and Microsoft (MSFT) returns and drawdowns.",
        "Track how AWS and Azure AI cloud momentum translated into equity performance across YTD, 1Y and 5Y ranges.",
    ),
    "mstr-vs-btc": (
        "MSTR,BTC-USD", "Strategy (MSTR) 与比特币",
        "对比比特币财库代表股 Strategy（MSTR）与现货比特币（BTC-USD）的杠杆放大效应与回撤差异。",
        "MSTR 通过可转债和增发放大比特币敞口，上涨周期往往跑赢现货，但在回调期最大回撤也常显著深于 BTC 现货。",
        "Strategy (MSTR) and Bitcoin",
        "Compare Bitcoin proxy stock Strategy (MSTR) against spot Bitcoin (BTC-USD).",
        "Observe how corporate leverage amplifies both upside outperformance and downside drawdowns relative to spot BTC.",
    ),
    "eth-vs-btc": (
        "ETH-USD,BTC-USD", "以太坊与比特币",
        "对比加密市场前两大核心资产（以太坊 ETH-USD vs 比特币 BTC-USD）的相对强弱、阶段收益与回撤。",
        "在现货 ETF 资金流和链上生态轮动中，ETH 与 BTC 的汇率走势分化明显。可切换 3M、1Y 和 3Y 观察轮动节奏。",
        "Ethereum and Bitcoin",
        "Compare Ethereum (ETH-USD) and Bitcoin (BTC-USD) normalized returns and drawdowns.",
        "Track how spot ETF flows and risk-on cycles shift relative performance between ETH and BTC over 3M, 1Y and 3Y.",
    ),
    "0700-hk-vs-pdd": (
        "0700.HK,PDD", "腾讯与拼多多",
        "对比中国互联网两大高盈利龙头（港股腾讯 0700.HK vs 美股拼多多 PDD）的区间回报与回撤波动。",
        "腾讯以微信生态、游戏与持续回购见长，拼多多聚焦国内性价比电商与 Temu 全球化出海。注意两者分别以港元和美元计价。",
        "Tencent and PDD Holdings",
        "Compare Chinese internet leaders Tencent (0700.HK) and PDD Holdings (PDD).",
        "Contrast Tencent’s buyback-supported gaming and WeChat cash flows with PDD’s e-commerce and Temu growth (quoted in HKD vs USD).",
    ),
    "9988-hk-vs-3690-hk": (
        "9988.HK,3690.HK", "阿里巴巴与美团",
        "同为港股核心互联网权重股，比较阿里巴巴（9988.HK）与美团（3690.HK）在电商、云 AI 与本地生活周期中的走势。",
        "两只标的均以港元计价，可直接对比相对收益差。阿里近年重点押注阿里云与千问 AI，美团聚焦即时零售与海外扩张。",
        "Alibaba and Meituan",
        "Compare Hong Kong internet heavyweights Alibaba (9988.HK) and Meituan (3690.HK).",
        "Both trade in HKD—compare how Alibaba’s cloud/AI pivot stacks up against Meituan’s local-commerce resilience.",
    ),
    "600519-ss-vs-300750-sz": (
        "600519.SS,300750.SZ", "贵州茅台与宁德时代",
        "对比 A 股消费与新能源制造两大标志性核心资产（贵州茅台 600519.SS vs 宁德时代 300750.SZ）的周期切换。",
        "两者均以人民币计价，分别代表传统高端消费现金流与全球动力电池制造出海，是观察 A 股风格切换的经典窗口。",
        "Kweichow Moutai and CATL",
        "Compare China A-share bellwethers Kweichow Moutai (600519.SS) and CATL (300750.SZ).",
        "Both trade in CNY—contrast defensive consumer staples cash flow against global EV battery manufacturing cycles.",
    ),
    "gspc-vs-hsi": (
        "^GSPC,^HSI", "标普 500 与恒生指数",
        "同轴对比美股大盘基准（标普 500 ^GSPC）与港股基准（恒生指数 ^HSI）的跨市场周期与估值修复表现。",
        "适合宏观资产配置视角：切换今年以来、近一年与近五年，直观对比中美港权益市场的轮动节奏与最大回撤。",
        "S&P 500 and Hang Seng Index",
        "Compare US benchmark S&P 500 (^GSPC) against Hong Kong’s Hang Seng Index (^HSI).",
        "A macro allocation lens comparing US equity momentum against Hong Kong valuation rebounds across YTD, 1Y and 5Y.",
    ),
}

TOOLS = {
    "tools": ("金融工具", "Financial tools", "比较股票与 ETF，按月模拟定投，查看复利的逐年变化。",
        "Compare stocks and ETFs, simulate monthly investing and explore compound growth."),
    "tools/stock-compare": ("股票与 ETF 对比", "Stock & ETF comparison", "选择 2 至 4 个股票或 ETF 代码，比较同一时间段的价格变化。",
        "Choose two to four stock or ETF symbols to compare over the same period."),
    "tools/compound-interest": ("复利计算器", "Compound growth", "输入初始本金、年化收益率和年数，查看逐年复利与本金的变化。",
        "Enter an initial amount, annual return and investment period to see how your balance changes each year."),
    "tools/dca-calculator": ("定投计算器", "Monthly investing", "设置每月投入和扣款时点，比较累计投入与期末余额。",
        "Choose a monthly amount and contribution date, then compare total contributions with the final balance."),
}


def _card(path: Path, caption: str, compare: bool, yearly=None) -> None:
    canvas = _FastCanvas()
    white, mint = (246, 250, 255), (103, 221, 194)
    canvas.draw_text("SIGNAL BRIEF", 64, 74, 6, white)
    canvas.fill_rect(64, 158, 1072, 2, (73, 106, 144))
    scale = max(3, min(14, 1060 // max(1, 6 * len(caption))))
    canvas.draw_text(caption, 64, 199 if yearly else 250, scale, mint)
    if yearly:
        first, last = yearly["dates"][0], yearly["dates"][-1]
        canvas.draw_text(f"1Y SNAPSHOT   {first} / {last}", 64, 336, 4, white)
        canvas.draw_text("SYMBOL", 64, 402, 3, mint)
        canvas.draw_text("PRICE CHANGE", 415, 402, 3, mint)
        canvas.draw_text("MAX DRAWDOWN", 818, 402, 3, mint)
        for i, row in enumerate(yearly["series"]):
            y = 452 + 56 * i
            canvas.draw_text(row["symbol"], 64, y, 5, white)
            canvas.draw_text(f'{row["change"][-1]:+.2f}%', 415, y, 5, white)
            canvas.draw_text(f'{row["drawdown"]:.2f}%', 818, y, 5, white)
    else:
        line = "PRICE CHANGE / DRAWDOWN" if compare else "FINANCIAL TOOLS"
        canvas.draw_text(line, 64, 480, 5, white)
    canvas.save_png(path)


def _picker(root: str, symbols: str, available: bool) -> str:
    if not available:
        return (f'<div class="guide"><h2 data-en="Price history is unavailable on this site">此站尚未接入历史行情</h2>'
                f'<p><span data-en="Site owners can enable price comparisons by setting ">站点维护者可配置 </span><code>SIGNAL_QUOTES_BASE</code><span data-en="."> 开启走势对比。</span></p>'
                f'<a href="{root}tools/dca-calculator/" data-en="Try the offline contribution calculator →">使用离线定投计算器 →</a></div>')
    fields = (
        f'<label data-en="Stock or ETF symbols">股票或 ETF 代码<input type="text" name="compare" required value="{symbols}" '
        'maxlength="64" autocapitalize="characters" spellcheck="false"></label>'
        '<small data-en="Separate with commas, e.g. QQQ, VOO, SPY">以逗号分隔，例如 QQQ, VOO, SPY</small>'
    )
    choices = "".join(
        f'<option data-en="{english}" value="{key}"{" selected" if key == "1Y" else ""}>{label}</option>'
        for key, (label, english) in RANGES.items()
    )
    return f"""<form action="{root}" method="get" id="compare">
      {fields}
      <label data-en="Time frame">对比周期<select name="range">{choices}</select></label>
      <input type="hidden" name="utm_source" value="tools_compare">
      <input type="hidden" name="lang" value="en" disabled>
      <button type="submit" data-en="View interactive chart →">查看交互图表 →</button>
    </form>"""


def _backtest() -> str:
    return """<section id="history" hidden>
      <h2 data-en="Historical backtest">历史定投回测</h2>
      <p data-en="Simulate buying the same security each month in US dollars and compare contributions with ending market value.">每月以美元买入同一只证券，查看历史投入与期末市值。</p>
      <div class="sheet">
        <form id="backtest">
          <label data-en="US-listed security">美国上市证券<select name="symbol">
            <optgroup label="ETF"><option>QQQ</option><option>VOO</option><option>SPY</option></optgroup>
            <optgroup label="股票" data-en="Stocks"><option>NVDA</option><option>TSM</option><option>AVGO</option></optgroup>
          </select></label>
          <label data-en="Monthly contribution (USD)">每月投入（美元）<input type="number" name="deposit" min="0.01" max="1000000000" required step="0.01" value="1000"></label>
          <label data-en="Completed months">完整月份<select name="months">
            <option value="12" data-en="Last 12 months">近 12 个月</option><option value="36" data-en="Last 36 months">近 36 个月</option>
            <option value="60" data-en="Last 60 months">近 60 个月</option><option value="120" data-en="Last 120 months">近 120 个月</option>
          </select></label>
          <button data-en="Run backtest">运行历史回测</button>
        </form>
        <div class="results" aria-live="polite">
          <p id="historical-status" data-en="Pick a security and time frame to see monthly purchases.">选择标的和期限，运行后查看每月买入记录。</p>
          <div id="historical-result" hidden>
            <span data-en="Ending market value (USD)">期末市值（美元）</span><strong id="market-value"></strong>
            <div class="totals"><div data-en="Contributions">累计投入<b id="historical-cost"></b></div><div data-en="Gain or loss">累计盈亏<b id="historical-gain"></b></div></div>
            <details><summary data-en="Monthly purchases (USD)">每月买入明细（美元）</summary>
              <table><thead><tr><th data-en="Month">月份</th><th data-en="Close">收盘价</th><th data-en="Market value">期末市值</th></tr></thead><tbody id="purchases"></tbody></table>
            </details>
          </div>
        </div>
      </div>
      <p class="method" data-en="Using Yahoo Finance monthly prices, the simulation buys fractional shares at each completed month’s close and values them at the last purchase price. It excludes the current month in New York time, dividend reinvestment, taxes, fees and currency effects. All amounts are in USD.">数据来自 Yahoo Finance 月线。按美东时间排除本月，每个完整月份取该月收盘价买入，允许碎股，期末按最后一次买入价估值。仅按美元报价计算，不含分红再投资、税费和汇率变化。</p>
    </section>"""


def _calculator(monthly: bool) -> str:
    deposit = 1000 if monthly else 0
    initial = 0 if monthly else 10000
    jump = '<p id="history-link" hidden><a href="#history" data-en="Backtest with historical prices ↓">使用历史月线回测 ↓</a></p>' if monthly else ""
    return f"""{jump}<section class="sheet">
      <form id="calculator" data-tool="{'dca' if monthly else 'compound'}">
        <label data-en="Initial amount">初始本金<input type="number" name="initial" min="0" max="1000000000" required step="0.01" value="{initial}"></label>
        <label data-en="Monthly contribution">每月投入<input type="number" name="deposit" min="0" max="1000000000" required step="0.01" value="{deposit}"></label>
        <div class="pair">
          <label data-en="Effective annual return (%)">有效年化率 (%)<input type="number" name="annual" min="-100" max="100" step="0.01" required value="5"></label>
          <label data-en="Years">年数<input type="number" name="years" min="1" max="60" required value="10"></label>
        </div>
        <label data-en="Contribution timing">每月投入时间<select name="timing"><option value="end" data-en="End of month">月末</option><option value="start" data-en="Start of month">月初</option></select></label>
        <button type="submit" data-en="Calculate">计算</button>
      </form>
      <div class="results" aria-live="polite">
        <p id="invalid" hidden data-en="Check the input limits and decimal places.">请检查输入范围及小数位数。</p>
        <div id="outcome" hidden>
          <span id="term"></span>
          <strong id="balance"></strong>
          <div class="totals"><div data-en="Contributions">累计投入<b id="cost"></b></div><div data-en="Gain or loss">累计盈亏<b id="gain"></b></div></div>
          <div id="plot" aria-hidden="true"></div>
          <div class="key" data-en="Yearly balance ">逐年余额 <span data-en="Contributions">累计投入</span></div>
          <details><summary data-en="Annual breakdown">每年明细</summary>
            <table><thead><tr><th data-en="Year">年份</th><th data-en="Contributions">累计投入</th><th data-en="Closing balance">年末余额</th></tr></thead><tbody id="rows"></tbody></table>
          </details>
        </div>
        <noscript data-en="Enable JavaScript to calculate locally.">启用 JavaScript 后可在本机进行计算。</noscript>
      </div>
    </section>
    <section class="note"><h2 data-en="How it works">如何计算</h2>
      <p data-en="The constant monthly return equals the twelfth root of (1 + annual return) minus one. Start-of-month contributions earn that month’s return. End-of-month contributions start earning next month. Set the monthly amount to zero for a lump sum.">假设每月收益率固定，按 (1 + 有效年化率) 的十二次方根减 1 计算。月初投入参与当月复利，月末投入从下月开始计息。每月投入设为 0 即可模拟一次性投入。</p>
      <p data-en="This projection assumes a constant return in one currency. It excludes fees, taxes and inflation. Calculations run locally and shared links omit your amounts.">这是固定收益率的假设情景。金额沿用输入的同一币种，忽略税费与通胀。所有金额仅在本机计算，分享链接只包含工具地址。</p></section>
    {_backtest() if monthly else ""}"""


def _links(root: str, path: str) -> str:
    items = []
    keys = [k for k in COMPARE if path != f"compare/{k}"]
    # Keep the hub page linked to all 20 comparisons; cap individual compare pages to 10 peers for clean layout.
    if path.startswith("compare/"):
        slug = path.split("/", 1)[1]
        all_keys = list(COMPARE.keys())
        pos = all_keys.index(slug) if slug in all_keys else 0
        rotated = all_keys[pos + 1 :] + all_keys[:pos]
        keys = rotated[:10]
    for key in keys:
        symbols, title, _, _, english, _, _ = COMPARE[key]
        items.append(f'<a href="{root}compare/{key}/"><strong>{symbols.replace(",", " / ")}</strong><span data-en="{escape(english)} ↗">{title} ↗</span></a>')
    return '<section><h2 data-en="Popular comparisons">热门对比</h2><div class="links">' + "".join(items) + "</div></section>"


def _schema_jsonld(
    base: str,
    path: str,
    canonical: str,
    title: str,
    caption: str,
    description: str,
    preview: str,
    is_pair: bool,
    symbols: str,
) -> str:
    crumbs = [
        {"@type": "ListItem", "position": 1, "name": "信号早报 Signal Brief", "item": f"{base}/"},
        {"@type": "ListItem", "position": 2, "name": "金融工具 Financial Tools", "item": f"{base}/tools/"},
    ]
    if path != "tools":
        crumbs.append({"@type": "ListItem", "position": 3, "name": title, "item": canonical})
    graph: list[dict] = [
        {
            "@type": "WebApplication",
            "name": f"{title} | 信号早报 Signal Brief",
            "alternateName": caption,
            "url": canonical,
            "image": f"{base}/{preview}",
            "description": description,
            "applicationCategory": "FinanceApplication",
            "operatingSystem": "Any",
            "inLanguage": ["zh-CN", "en"],
            "isAccessibleForFree": True,
            "offers": {"@type": "Offer", "price": "0", "priceCurrency": "USD"},
        },
        {"@type": "BreadcrumbList", "itemListElement": crumbs},
    ]
    if is_pair:
        pair_txt = symbols.replace(",", " vs ")
        graph.append(
            {
                "@type": "FAQPage",
                "mainEntity": [
                    {
                        "@type": "Question",
                        "name": f"如何免费对比 {pair_txt} 的历史收益与最大回撤？",
                        "acceptedAnswer": {
                            "@type": "Answer",
                            "text": "在页面选择 1M–5Y 时间段，即可比较各标的共同收盘日的价格涨跌和最大回撤。",
                        },
                    },
                    {
                        "@type": "Question",
                        "name": f"How to compare {pair_txt} historical returns and max drawdown for free?",
                        "acceptedAnswer": {
                            "@type": "Answer",
                            "text": f"Select a time frame from 1M to 5Y to compare available price changes and maximum drawdowns for {pair_txt} on common dates.",
                        },
                    },
                ],
            }
        )
    blob = json.dumps({"@context": "https://schema.org", "@graph": graph}, ensure_ascii=False).replace("</", "<\\/")
    return f'<script type="application/ld+json">{blob}</script>'


def write_tools(app_dir: Path, site_base: str, *, payload=None, match_asset=None) -> list[str]:
    """Publish self-contained static pages under either a domain or a project prefix."""
    base = site_base.rstrip("/")
    worker = service_urls(base)["QUOTES_BASE"]
    quotes = bool(worker)
    histories = load_histories(
        (symbol for pair in COMPARE.values() for symbol in pair[0].split(",")), worker
    )
    assets = Path(__file__).with_name("tools")
    (app_dir / "tools").mkdir(exist_ok=True, parents=True)
    for asset in ("tools.css", "tools.js"):
        copyfile(assets / asset, app_dir / "tools" / asset)
    urls = []
    pages = dict(TOOLS)
    for slug, (symbols, label, description, _, _, en_description, _) in COMPARE.items():
        pair = symbols.replace(",", " vs ")
        pages[f"compare/{slug}"] = (f"{label}对比", pair, description, en_description)

    for path, (heading, caption, description, en_description) in pages.items():
        root = "../" * len(path.split("/"))
        canonical = f"{base}/{path}/"
        urls.append(canonical)
        preview = f"{path}/card.png"
        is_pair = path.startswith("compare/")
        title = f"{caption} · {heading}" if is_pair else heading
        yearly = None
        og_description = description
        share = '<div class="share"><button type="button" id="copy" data-en="Copy page link">复制本页链接</button><span role="status" id="status"></span></div>'
        nav = "".join(
            f'<a data-en="{escape(english)}" href="{root}{href}/"{" aria-current=page" if path == href else ""}>{label}</a>'
            for href, (label, english, _, _) in TOOLS.items()
        )
        if path in ("tools/dca-calculator", "tools/compound-interest"):
            content = _calculator(path == "tools/dca-calculator")
        elif path == "tools":
            content = f"""<section class="sheet">
              {_picker(root, "NVDA,TSM,AVGO", quotes)}
              <div class="guide">
                <h2 data-en="Lump sum or monthly contributions">一次投入或每月定投</h2>
                <p data-en="Compare two contribution schedules over ten years at the same assumed annual return.">用相同的假设年化率，看看不同投入节奏对十年后余额的影响。</p>
                <a class="scenario" href="./compound-interest/"><strong data-en="Compound growth calculator →">复利计算器 →</strong><span data-en="How does a single investment of 10,000 grow each year?">一次存入 10,000，利息如何逐年增加？</span></a>
                <a class="scenario" href="./dca-calculator/"><strong data-en="Monthly investment calculator →">定投计算器 →</strong><span data-en="What changes if you invest 1,000 each month at the start or end of the month?">每月投入 1,000，月初和月末扣款有何差别？</span></a>
              </div></section>"""
        else:
            symbols = "NVDA,TSM,AVGO"
            note = "可在图表中切换周期、添加标的或导出图片。切换起点时，留意累计变化和最大回撤是否同步改变。"
            en_note = "Change the date range, add symbols or export a chart. Compare how the start date affects total returns and drawdowns."
            references = ""
            if is_pair:
                symbols, _, _, note, _, _, en_note = COMPARE[path.split("/")[-1]]
                if path == "compare/qqq-vs-voo":
                    references = (
                        ' <a href="https://www.invesco.com/us/en/financial-products/etfs/invesco-qqq-trust-series-1.html">Invesco QQQ</a>'
                        ' <span data-en="and">和</span> <a href="https://advisors.vanguard.com/investments/products/voo/vanguard-s-and-p-500-etf">Vanguard VOO</a>'
                        '<span data-en=".">。</span>'
                    )
            if is_pair:
                tickers = symbols.split(",")
                snapshots = {p: snapshot(tickers, histories, p) for p in RANGES}
                yearly = snapshots["1Y"]
                if yearly:
                    metrics = " · ".join(
                        f'{r["symbol"]} {r["change"][-1]:+.2f}% / {r["drawdown"]:.2f}%'
                        for r in yearly["series"]
                    )
                    og_description = f'近一年价格变化 / 最大回撤（{yearly["dates"][0]} 至 {yearly["dates"][-1]}）{metrics}'
                share = ""
                content = (comparison_html(root, tickers, snapshots, quotes, payload, match_asset)
                           + f'<aside class="note"><h2 data-en="Reading the comparison">如何解读</h2>'
                             f'<p><span data-en="{escape(en_note)}">{escape(note)}</span>{references}</p></aside>')
            else:
                content = f"""<section class="sheet">
              {_picker(root, symbols, quotes)}
              <div class="guide"><h2 data-en="Reading the chart">如何读懂对比图</h2>
                <p><span data-en="{escape(en_note)}">{note}</span>{references}</p><p data-en="Each chart starts at the same baseline. Maximum drawdown is the largest decline from a peak to a later low. Longer periods use weekly prices and can miss moves within a week.">图表以区间起始价格为基准。最大回撤表示从区间内某个高点到随后低点的最大跌幅。长周期以周线采样，可能略去周内波动。</p>
                <p data-en="Prices come from the market data service in each listing’s currency. Returns exclude exchange rate changes, dividend reinvestment and transaction costs.">数据由主站行情服务提供，采用各自报价币种，未计入汇率变化、分红再投资或交易成本。</p>
              </div></section>"""
        _card(app_dir / preview, caption, is_pair, yearly)
        jsonld = _schema_jsonld(
            base,
            path,
            canonical,
            title,
            caption,
            description,
            preview,
            is_pair,
            symbols if is_pair else "NVDA,TSM,AVGO",
        )
        html = f"""<!doctype html>
<html lang="zh-CN"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escape(title)} | 信号早报</title>
<link rel="canonical" href="{escape(canonical)}">
<meta name="description" content="{escape(description)}">
<meta property="og:title" content="{escape(title)} | 信号早报">
<meta property="og:description" content="{escape(og_description)}">
<meta property="og:type" content="website">
<meta property="og:url" content="{escape(canonical)}">
<meta property="og:image" content="{escape(base)}/{preview}">
<meta property="og:image:width" content="1200"><meta property="og:image:height" content="630">
<meta property="og:image:alt" content="{escape(caption)} · {escape(og_description)}">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:image" content="{escape(base)}/{preview}">
<meta name="twitter:description" content="{escape(og_description)}">
{jsonld}
<link rel="stylesheet" href="{root}tools/tools.css">
<script defer src="{root}tools/tools.js"></script>
</head><body>
<header><a class="brand" href="{root}?utm_source=tools" data-en="Signal Brief">信号早报 <b>Signal Brief</b></a>
<div class="header-actions"><a class="lang-switch" id="lang-switch" href="?lang=en" data-en="中文">English</a><a href="{root}?utm_source=tools" data-en="Latest brief →">最新早报 →</a></div></header>
<nav>{nav}</nav>
<main><h1 data-en="{escape(caption)}">{heading}</h1><p class="intro" data-en="{escape(en_description)}">{description}</p>
{content}
{share}
{_links(root, path)}
</main>
<footer><a href="{root}builder/" data-en="Build your brief">定制你的早报</a><a href="https://github.com/ChengTang1205/signal-brief" data-github-target="github_{'compare' if is_pair else 'tools'}" data-en="Source on GitHub ↗">GitHub 源码 ↗</a></footer>
</body></html>"""
        (app_dir / path / "index.html").write_text(html, encoding="utf-8")
    return urls
