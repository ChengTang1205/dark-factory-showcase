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

if __package__:
    from .brief_builder import write_builder
    from .brief_events import source_story, story_sources, write_event_pages
    from .brief_lab import write_lab
    from .brief_play import write_play
    from .brief_quiz import write_quiz
    from .brief_workflows import write_workflows
    from .brief_project import write_project
    from .brief_guides import write_guides
    from .brief_tools import COMPARE as TOOL_COMPARE_PAIRS, write_tools
    from .site_config import service_urls
else:
    from brief_builder import write_builder
    from brief_events import source_story, story_sources, write_event_pages
    from brief_lab import write_lab
    from brief_play import write_play
    from brief_quiz import write_quiz
    from brief_workflows import write_workflows
    from brief_project import write_project
    from brief_guides import write_guides
    from brief_tools import COMPARE as TOOL_COMPARE_PAIRS, write_tools
    from site_config import service_urls

try:
    from brief_runner.brief_blog import BLOG_POSTS, write_blog_pages
    from brief_runner.brief_og import write_asset_og_png, write_daily_og_png
except ImportError:
    from brief_blog import BLOG_POSTS, write_blog_pages
    from brief_og import write_asset_og_png, write_daily_og_png

DEFAULT_SITE_URL = "https://signal-brief-e8i.pages.dev"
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
    "SOXX": "iShares Semiconductor ETF",
    "KWEB": "KraneShares CSI China Internet ETF",
    "0981.HK": "SMIC",
    "^TYX": "US 30Y Treasury Yield",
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

# The interactive search "q" broadens discovery (e.g. "美股" for the S&P 500).
# Direct coverage needs evidence in the headline, not in the AI summary or tags.
_ASSET_ALIASES: dict[str, tuple[str, ...]] = {
    "^GSPC": ("标普500", "标普 500", "S&P 500", "S&P500", "SPX"),
    "^IXIC": ("纳斯达克", "纳指", "Nasdaq"),
    "^DJI": ("道琼斯", "道指", "Dow Jones", "DJIA"),
    "^HSI": ("恒生指数", "恒指", "Hang Seng Index", "HSI"),
    "3033.HK": ("恒生科技ETF", "恒生科技指数ETF", "Hang Seng Tech ETF"),
    "000001.SS": ("上证指数", "沪指", "上证综指", "Shanghai Composite"),
    "000300.SS": ("沪深300", "沪深 300", "CSI 300"),
    "^N225": ("日经225", "日经 225", "日经指数", "Nikkei"),
    "^GDAXI": ("德国DAX", "DAX"),
    "NVDA": ("英伟达", "辉达", "NVIDIA"),
    "AAPL": ("苹果", "Apple", "iPhone", "AirPods", "iPad", "MacBook"),
    "MSFT": ("微软", "Microsoft"),
    "GOOGL": ("谷歌", "Alphabet", "Google", "GOOG"),
    "AMZN": ("亚马逊", "Amazon", "AWS"),
    "META": ("Facebook", "Meta Platforms"),
    "TSLA": ("特斯拉", "Tesla"),
    "TSM": ("台积电", "台積電", "TSMC"),
    "0700.HK": ("腾讯", "Tencent"),
    "9988.HK": ("阿里巴巴", "阿里云", "Alibaba", "BABA"),
    "3690.HK": ("美团", "Meituan"),
    "1810.HK": ("小米", "Xiaomi"),
    "1211.HK": ("比亚迪", "BYD"),
    "600519.SS": ("茅台", "Moutai", "600519"),
    "300750.SZ": ("宁德时代", "CATL", "300750"),
    "0981.HK": ("中芯国际", "SMIC"),
    "PDD": ("拼多多", "Temu"),
    "^TNX": ("10年期美债", "10年期美国国债", "美债10年期", "10-year Treasury", "10-year US Treasury"),
    "^TYX": ("30年期美债", "30年期美国国债", "30-year Treasury", "30-year US Treasury"),
    "^FVX": ("5年期美债", "5年期美国国债", "5-year Treasury", "5-year US Treasury"),
    "^IRX": ("3个月期美债", "3个月期美国国债", "3-month Treasury", "3-month US Treasury"),
    "^VIX": ("VIX", "恐慌指数"),
    "DX-Y.NYB": ("美元指数", "Dollar Index", "DXY"),
    "GC=F": ("黄金", "金价", "Gold", "XAU"),
    "SI=F": ("白银", "银价", "Silver", "XAG"),
    "HG=F": ("铜价", "现货铜", "沪铜", "伦铜", "期铜", "铜期货", "Copper"),
    "CL=F": ("WTI", "西得克萨斯", "West Texas Intermediate", "美油"),
    "BZ=F": ("Brent", "布伦特原油", "布伦特油价", "布油"),
    "CNH=X": ("CNH", "离岸人民币", "美元兑人民币", "USD/CNH"),
    "JPY=X": ("日元", "日圆", "yen", "USD/JPY", "JPY"),
    "EURUSD=X": ("欧元兑美元", "欧元/美元", "EUR/USD", "EURUSD", "euro dollar"),
    "BTC-USD": ("比特币", "Bitcoin", "BTC"),
    "ETH-USD": ("以太坊", "以太币", "Ethereum", "ETH"),
    "SOL-USD": ("Solana", "SOL"),
    "MSTR": ("MicroStrategy", "微策略", "Strategy Inc"),
    "COIN": ("Coinbase", "Coinbase Global"),
}


def _asset_slug(symbol: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", str(symbol or "").strip().lower()).strip("-")


def _term_pattern(terms: list[str]) -> re.Pattern:
    # English words can touch Chinese characters, e.g. “买入ETH” but not “method”.
    alternatives = []
    for term in terms:
        if len(term) < 2:
            continue
        prefix = r"(?<![a-z0-9])" if term[0].isascii() else ""
        suffix = r"(?![a-z0-9])" if term[-1].isascii() else ""
        alternatives.append(prefix + re.escape(term) + suffix)
    return re.compile("|".join(alternatives) or r"(?!)", re.I)


_NON_MARKET_METAL = re.compile(
    r"\b(?:medals?|olympic\w*|cross[- ]country|wins? (?:gold|silver)|golden|silver lining|"
    r"medall?ists?|silverware)\b|silver \(red\)|金牌|银牌|夺金|摘银|黄金(?:秒|周|时代|时段|时间|年龄|搭档|法则|比例)",
    re.I,
)


def _match_asset_events(asset: dict, events: list[dict], limit: int = 12) -> tuple[list[dict], list[dict]]:
    symbol = str(asset.get("symbol") or "").strip().upper()
    aliases = _ASSET_ALIASES.get(symbol, (asset.get("label") or "", ASSET_EN_MAP.get(symbol, "")))
    terms = [symbol, *aliases]
    if symbol == "COIN":
        terms = ["$COIN", *aliases]
    pattern = _term_pattern(terms)
    kind = asset.get("kind") or "index"
    sector_cat = ASSET_KIND_META.get(kind, ("", "", "finance"))[2]
    direct, context = [], []
    seen: set[str] = set()
    for ev in events:
        key = ev.get("id") or ev.get("url") or ev.get("title") or ev.get("title_zh")
        if not key or key in seen:
            continue
        seen.add(key)
        headline = f"{ev.get('title') or ''} {ev.get('title_zh') or ''}"
        if kind == "cmdty" and ev.get("category") == "sports":
            continue
        if symbol in {"GC=F", "SI=F"} and _NON_MARKET_METAL.search(headline):
            continue
        if pattern.search(headline):
            direct.append(ev)
        elif ev.get("category") == sector_cat:
            context.append(ev)
    # Preserve the feed's signal ranking. Background never pads the direct count.
    return direct[:limit], context[:4]


def _asset_news_sections(asset: dict, events: list[dict], label: str, *, english: bool = False) -> str:
    direct, context = _match_asset_events(asset, events)
    render = _render_event_articles_en if english else _render_event_articles
    if english:
        heading = f"Headlines mentioning {label} ({len(direct)})"
        empty = "No matching headlines in this edition."
        background = "Related sector news"
    else:
        heading = f"标题提及「{label}」的报道（{len(direct)} 篇）"
        empty = "本期暂无直接提及该标的的报道。"
        background = "板块背景"
    sections = [f'<h2>{_esc(heading)}</h2>', render(direct) or f'<p class="snip">{empty}</p>']
    if context:
        sections.extend([f'<h2>{background}</h2>', render(context)])
    return "\n".join(sections)


def _fmt_asset_price(val: object, decimals: object = 2) -> str:
    try:
        dec = max(0, min(4, int(decimals if decimals is not None else 2)))
        return f"{float(val):,.{dec}f}"
    except Exception:
        return "—"


TOPIC_EN_SHORT: dict[str, str] = {
    "finance": "Macro & Finance",
    "ai_tech": "AI & Tech",
    "ev_auto": "EV & Autonomy",
    "dev_sec": "Dev & Security",
    "startup": "Startups & VC",
    "world": "World",
    "science": "Science & Bio",
    "crypto": "Crypto & Web3",
    "cn": "China Business",
    "gadgets": "Gadgets",
    "gaming": "Gaming",
    "health": "Health",
    "sports": "Sports",
}

ENTITY_SEO_META: list[dict[str, object]] = [
    {"slug": "fed", "name": "美联储", "en": "Federal Reserve", "terms": ["美联储", "federal reserve", "fomc", "powell", "鲍威尔", "降息", "加息"], "tickers": ["^GSPC", "^TNX", "DX-Y.NYB", "GC=F"], "desc": "追踪美联储利率决议、FOMC 纪要、鲍威尔表态与全球资产定价影响的跨日时间线。"},
    {"slug": "nvidia", "name": "英伟达", "en": "NVIDIA", "terms": ["英伟达", "nvidia", "nvda", "黄仁勋", "cuda", "blackwell"], "tickers": ["NVDA", "TSM", "AVGO", "^IXIC"], "desc": "聚合英伟达 GPU 算力、数据中心财报、AI 芯片生态与供应链最新跨语种报道。"},
    {"slug": "openai", "name": "OpenAI", "en": "OpenAI", "terms": ["openai", "chatgpt", "gpt-5", "gpt-4", "sam altman", "奥特曼", "sora"], "tickers": ["MSFT", "NVDA", "GOOGL"], "desc": "持续跟踪 OpenAI 新模型发布、商业化进展、融资动态与 AI 行业竞争格局。"},
    {"slug": "anthropic", "name": "Anthropic", "en": "Anthropic", "terms": ["anthropic", "claude", "claude code", "mcp"], "tickers": ["AMZN", "GOOGL", "NVDA"], "desc": "追踪 Anthropic 与 Claude 大模型、Agent 编程生态及 MCP 协议最新进展。"},
    {"slug": "ai-llm", "name": "AI大模型", "en": "AI & Foundation Models", "terms": ["ai大模型", "大模型", "llm", "人工智能", "deepseek", "gemini", "llama", "agent"], "tickers": ["NVDA", "MSFT", "GOOGL", "META"], "desc": "每日聚合全球大模型训练推理、开源权重、AI Agent 与产业落地高信号新闻。"},
    {"slug": "ai-chips", "name": "AI芯片", "en": "AI Semiconductors", "terms": ["ai芯片", "半导体", "芯片", "semiconductor", "gpu", "hbm", "tsmc", "台积电", "asml"], "tickers": ["NVDA", "TSM", "AVGO"], "desc": "覆盖算力芯片、晶圆代工、HBM 存储与半导体出口管制等产业链核心动态。"},
    {"slug": "bitcoin", "name": "比特币", "en": "Bitcoin", "terms": ["比特币", "bitcoin", "btc", "ibit", "现货etf"], "tickers": ["BTC-USD", "IBIT", "MSTR", "COIN"], "desc": "实时追踪比特币价格催化、现货 ETF 资金流、机构持仓与加密监管动态。"},
    {"slug": "crypto", "name": "加密市场", "en": "Crypto Markets", "terms": ["加密市场", "加密货币", "crypto", "ethereum", "以太坊", "solana", "web3", "defi"], "tickers": ["BTC-USD", "ETH-USD", "SOL-USD", "COIN"], "desc": "聚合比特币、以太坊、Solana、交易所监管与链上安全高信号精选。"},
    {"slug": "us-stocks", "name": "美股", "en": "US Equities", "terms": ["美股", "标普", "纳斯达克", "道琼斯", "wall street", "s&p 500", "nasdaq"], "tickers": ["^GSPC", "^IXIC", "^DJI", "^VIX"], "desc": "每日跟踪标普 500、纳斯达克、美股科技七巨头财报与华尔街策略观点。"},
    {"slug": "china-market", "name": "中国市场", "en": "China & HK Markets", "terms": ["中国市场", "a股", "港股", "恒生", "上证", "中概股", "china stocks", "hang seng"], "tickers": ["^HSI", "3033.HK", "000001.SS", "000300.SS"], "desc": "聚合港股恒生科技、A 股龙头、中概股财报与宏观政策最新跨语种解读。"},
    {"slug": "apple", "name": "苹果", "en": "Apple", "terms": ["苹果", "apple", "aapl", "iphone", "ios", "mac", "tim cook"], "tickers": ["AAPL", "TSM"], "desc": "追踪苹果硬件新品、端侧 AI、供应链动态、App Store 监管与财报表现。"},
    {"slug": "google", "name": "谷歌", "en": "Google & Alphabet", "terms": ["谷歌", "google", "alphabet", "googl", "gemini", "deepmind", "waymo"], "tickers": ["GOOGL", "NVDA"], "desc": "覆盖 Google 搜索、Gemini 模型、DeepMind 前沿研究、云业务与 Waymo 动态。"},
    {"slug": "microsoft", "name": "微软", "en": "Microsoft", "terms": ["微软", "microsoft", "msft", "azure", "copilot", "github"], "tickers": ["MSFT", "NVDA"], "desc": "跟踪微软 Azure 云增长、Copilot 商业化、GitHub 生态与企业级 AI 布局。"},
    {"slug": "meta", "name": "Meta", "en": "Meta Platforms", "terms": ["meta", "facebook", "instagram", "llama", "扎克伯格", "zuckerberg"], "tickers": ["META", "NVDA"], "desc": "聚合 Meta 开源 Llama 模型、AI 广告变现、算力资本开支与智能眼镜进展。"},
    {"slug": "tesla", "name": "特斯拉", "en": "Tesla", "terms": ["特斯拉", "tesla", "tsla", "马斯克", "musk", "fsd", "robotaxi", "optimus"], "tickers": ["TSLA", "1211.HK"], "desc": "实时追踪特斯拉交付数据、FSD 自动驾驶、Robotaxi 与人形机器人 Optimus。"},
    {"slug": "ev-auto", "name": "新能源车", "en": "EV & Autonomous Driving", "terms": ["新能源车", "电动车", "比亚迪", "byd", "小米汽车", "智驾", "自动驾驶", "电池", "宁德时代"], "tickers": ["TSLA", "1211.HK", "1810.HK", "300750.SZ"], "desc": "追踪全球新能源汽车销量、动力电池、激光雷达与高阶智驾落地进展。"},
    {"slug": "tariffs", "name": "关税贸易", "en": "Tariffs & Global Trade", "terms": ["关税贸易", "关税", "tariff", "trade war", "贸易", "出口管制", "制裁"], "tickers": ["DX-Y.NYB", "CNH=X", "^GSPC", "^HSI"], "desc": "跨日记录中美欧关税政策、贸易摩擦、供应链重构与汇率市场反应。"},
    {"slug": "inflation-cpi", "name": "通胀CPI", "en": "Inflation & CPI/PCE", "terms": ["通胀cpi", "通胀", "cpi", "pce", "inflation", "非农", "就业"], "tickers": ["^TNX", "^GSPC", "GC=F", "DX-Y.NYB"], "desc": "紧盯美国及全球 CPI/PCE 通胀数据、非农就业与央行降息路径预期变化。"},
    {"slug": "us-treasury", "name": "美债利率", "en": "US Treasuries & Yields", "terms": ["美债利率", "美债", "国债收益率", "treasury", "yield", "bond"], "tickers": ["^TNX", "^FVX", "^IRX", "DX-Y.NYB"], "desc": "监控 10 年期与 3 个月美债收益率曲线、财政发债拍卖与全球流动性信号。"},
    {"slug": "oil-energy", "name": "原油能源", "en": "Oil & Global Energy", "terms": ["原油能源", "原油", "油价", "opec", "crude", "brent", "wti", "天然气", "核电"], "tickers": ["CL=F", "BZ=F"], "desc": "聚焦 WTI/布伦特原油、OPEC+ 产量决议、地缘供应风险与 AI 数据中心电力需求。"},
    {"slug": "gold", "name": "黄金", "en": "Gold & Precious Metals", "terms": ["黄金", "金价", "gold", "xau", "白银", "央行购金"], "tickers": ["GC=F", "SI=F", "DX-Y.NYB"], "desc": "追踪现货与期货黄金走势、央行购金、避险需求与实际利率相关性动态。"},
    {"slug": "wall-street", "name": "华尔街投行", "en": "Wall Street & Banks", "terms": ["华尔街投行", "高盛", "摩根大通", "摩根士丹利", "goldman", "jpmorgan", "blackrock", "贝莱德"], "tickers": ["^GSPC", "^DJI", "IBIT"], "desc": "汇总高盛、摩根大通、贝莱德等顶级投行与资管机构的最新研报观点与业绩。"},
    {"slug": "earnings", "name": "财报业绩", "en": "Corporate Earnings", "terms": ["财报业绩", "财报", "业绩", "earnings", "revenue", "guidance", "营收", "净利润"], "tickers": ["NVDA", "AAPL", "MSFT", "0700.HK"], "desc": "集中追踪美股、港股与 A 股核心权重公司的季度财报超预期与业绩指引。"},
    {"slug": "cybersecurity", "name": "网络安全", "en": "Cybersecurity", "terms": ["网络安全", "漏洞", "cve", "ransomware", "zero-day", "security", "黑客", "攻击"], "tickers": ["MSFT", "GOOGL"], "desc": "及时预警高危 CVE 漏洞、云安全事件、供应链投毒与企业防御最佳实践。"},
    {"slug": "github-oss", "name": "GitHub开源", "en": "GitHub & Open Source", "terms": ["github开源", "github", "开源", "open source", "rust", "python", "linux"], "tickers": ["MSFT"], "desc": "每日筛选 GitHub Trending 爆款开源项目、基础设施框架与开发者生态趋势。"},
    {"slug": "robotics", "name": "机器人", "en": "Robotics & Embodied AI", "terms": ["机器人", "具身智能", "人形机器人", "robotics", "humanoid", "unitree", "宇树"], "tickers": ["TSLA", "NVDA"], "desc": "追踪人形机器人、具身智能模型、工业自动化与供应链核心进展。"},
    {"slug": "quantum", "name": "量子计算", "en": "Quantum Computing", "terms": ["量子计算", "量子", "quantum", "qubit"], "tickers": ["GOOGL", "MSFT"], "desc": "汇总谷歌、IBM 及前沿科研机构的量子比特纠错、芯片突破与商业应用。"},
    {"slug": "stablecoin", "name": "稳定币", "en": "Stablecoins & Payments", "terms": ["稳定币", "stablecoin", "usdc", "usdt", "circle", "tether", "rwa"], "tickers": ["COIN", "BTC-USD", "ETH-USD"], "desc": "关注 USDC/USDT 发行规模、美国稳定币立法、跨境结算与 RWA 资产代币化。"},
    {"slug": "trump", "name": "特朗普", "en": "US Policy & Trump Administration", "terms": ["特朗普", "trump", "白宫", "white house", "财政部"], "tickers": ["^GSPC", "DX-Y.NYB", "BTC-USD", "GC=F"], "desc": "聚合影响全球股市、汇市、关税、能源与加密监管的美国政策动向。"},
    {"slug": "europe", "name": "欧盟欧洲", "en": "Europe & ECB", "terms": ["欧盟欧洲", "欧盟", "欧洲央行", "ecb", "europe", "eu", "德国", "英国"], "tickers": ["^GDAXI", "EURUSD=X"], "desc": "跟踪欧洲央行货币政策、欧盟 AI 与科技监管、DAX 指数及欧元汇率动态。"},
]


def _render_hreflang(zh_url: str, en_url: str, default_url: str | None = None) -> str:
    xdef = default_url or zh_url
    return (
        f'<link rel="alternate" hreflang="zh-CN" href="{_esc(zh_url)}" />\n'
        f'<link rel="alternate" hreflang="en" href="{_esc(en_url)}" />\n'
        f'<link rel="alternate" hreflang="x-default" href="{_esc(xdef)}" />'
    )


def _english_value(*options: object) -> str:
    """Old archive entries may predate the English fields."""
    for value in options:
        text = str(value or "").strip()
        if text and not re.search(r"[\u3400-\u9fff\uf900-\ufaff]", text):
            return text
    return ""


def _english_headline(event: dict) -> str:
    return _english_value((event.get("preferred_en") or {}).get("title"), event.get("title_en"), event.get("title"))


def _english_lead(events: list[dict], date: str) -> str:
    for event in events:
        title = _english_headline(event)
        if title:
            return title
    return f"Signal Brief Daily Edition — {date}"


_ARCHIVE_TRACKING = """
<script>
(() => {
  const links = document.querySelectorAll("a[data-story-link]");
  links.forEach(link => link.addEventListener("click", () => {
    window.sbPulse?.("tool_use", "coverage_open_archive");
  }));
  if (typeof IntersectionObserver !== "function") return;
  let seen = false;
  const observer = new IntersectionObserver(entries => {
    if (seen || document.visibilityState !== "visible" || !window.sbPulse) return;
    for (const entry of entries) {
      const link = entry.target;
      if (!entry.isIntersecting || entry.intersectionRatio < 0.5 || !link.isConnected ||
          !entry.intersectionRect.width || !entry.intersectionRect.height) continue;
      if (link.checkVisibility && !link.checkVisibility({opacityProperty:true, visibilityProperty:true})) continue;
      seen = true;
      observer.disconnect();
      document.removeEventListener("visibilitychange", watch);
      window.sbPulse("tool_use", "coverage_view_archive");
      break;
    }
  }, {threshold: 0.5});
  function watch() {
    observer.disconnect();
    if (!seen && document.visibilityState === "visible") links.forEach(link => observer.observe(link));
  }
  // pulse.js is deferred and may be omitted on independent installations.
  document.addEventListener("DOMContentLoaded", () => {
    if (!window.sbPulse) return;
    document.addEventListener("visibilitychange", watch);
    watch();
  }, {once:true});
})();
</script>
"""


def _share_preview(title: str, description: str, image: str, url: str) -> str:
    title, description, image = _esc(title), _esc(description[:180]), _esc(image)
    return f"""<meta property="og:title" content="{title}" />
<meta property="og:description" content="{description}" />
<meta property="og:image" content="{image}" />
<meta property="og:url" content="{_esc(url)}" />
<meta name="twitter:card" content="summary_large_image" />
<meta name="twitter:title" content="{title}" />
<meta name="twitter:description" content="{description}" />
<meta name="twitter:image" content="{image}" />"""


def _story_link(path: str | None, en: bool = False) -> str:
    if not path:
        return ""
    # Both /daily/ and /en/daily/ go up one level to their own language root.
    text = "Compare headlines and timeline" if en else "对读各家标题与报道时间线"
    return f'<a class="pill primary" data-story-link href="../{_esc(path)}">{text} →</a>'


def _write_archive_page(file: Path, page: str) -> None:
    if "data-story-link" in page and "coverage_view_archive" not in page:
        page = page.replace("</body>", _ARCHIVE_TRACKING + "</body>", 1)
    file.write_text(page, encoding="utf-8")


def _archive_edition(payload: dict, sources: dict) -> dict:
    # Ignore unverified paths in the rolling cache, including paths missing
    # after a partial restore. Keep private rendering fields out of public JSON.
    events = []
    for ev in payload.get("events") or []:
        path = source_story(sources, ev.get("url"))
        if ev.get("event_path") and ev["event_path"] != path:
            path = ""
        events.append(dict(ev, _coverage=path))
    return dict(payload, events=events)


def _link_frozen_cards(file: Path, sources: dict, en: bool) -> None:
    """Enhance the deployed copy without regenerating the historical edition."""
    if not sources:
        return
    original = file.read_text(encoding="utf-8")

    def link(match):
        card = match[1]
        lead = re.search(r'<h2><a href="([^"]+)"', card)
        if lead and "data-story-link" not in card:
            card += _story_link(source_story(sources, html.unescape(lead[1])), en)
        return card + "</article>"

    page = re.sub(r'(<article class="card">.*?)</article>', link, original, flags=re.S)
    if page != original:
        _write_archive_page(file, page)


def _render_event_articles_en(events: list[dict], limit: int = 20) -> str:
    """Keep ranked translated reports alongside native English coverage."""
    # Prefer available headlines over placeholders on older archive pages.
    ranked = sorted(events, key=lambda e: not _english_headline(e))
    blocks = []
    for idx, ev in enumerate(ranked[:limit], 1):
        title = _english_headline(ev) or "Read the original report in Chinese"
        cat = str(ev.get("category") or "")
        cat_lbl = TOPIC_EN_SHORT.get(cat) or _english_value(cat, "Global")
        report = ev.get("preferred_en") or ev
        src = _english_value(report.get("source_en"), report.get("source"), "Chinese-language source")
        ts_str = _fmt_ts(ev.get("published_ts", 0))
        cnt = int(ev.get("count", 1) or 1)
        uniq = int(ev.get("unique_sources", 1) or 1)
        hot_html = f'<span class="hot">{cnt} articles · {uniq} publisher{"s" if uniq != 1 else ""}</span>' if cnt >= 2 else ""
        snip = _english_value(report.get("snippet_en"), report.get("snippet"))

        parts = [
            '<article class="card">',
            f'<div class="card-meta"><span class="tag">{_esc(cat_lbl)}</span><strong>{_esc(src)}</strong>'
            + (f"<span>· {_esc(ts_str)}</span>" if ts_str else "")
            + (f"<span>·</span>{hot_html}" if hot_html else "")
            + "</div>",
            f'<h2><a href="{_esc(report.get("url", "#"))}" target="_blank" rel="noopener noreferrer">{idx}. {_esc(title)} ↗</a></h2>',
        ]
        if snip and snip != title:
            parts.append(f'<p class="snip">{_esc(snip[:280])}</p>')
        if ev.get("_coverage"):
            parts.append(_story_link(ev["_coverage"], True))
        parts.append("</article>")
        blocks.append("\n".join(parts))
    return "\n".join(blocks)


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
main > h2 { font-size: 17px; margin: 18px 0 12px; }
.asset-search { width: 100%; margin-top: 12px; padding: 10px; border: 1px solid var(--border); border-radius: 8px; background: var(--surface-2); color: var(--text); font-size: 16px; }
[hidden] { display: none !important; }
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


def _render_sub_cta(site_base: str, topics_val: str = "all") -> str:
    endpoint = service_urls(site_base)["SUBSCRIBE_URL"]
    feed = "featured" if topics_val == "all" else topics_val
    if not endpoint:
        return f'<a class="pill primary" href="../rss-{_esc(feed)}.xml">RSS</a>'
    label = TOPIC_SEO_META.get(topics_val, {}).get("short", "精选早报")
    return f"""
<section class="sub-cta" aria-label="追踪早报">
  <div class="nav-links">
    <a class="pill primary" href="../rss-{_esc(feed)}.xml">订阅{_esc(label)} RSS</a>
    <a class="pill" href="../podcast.xml">双人播客 RSS</a>
    <a class="pill" href="../index.html">在线听早报</a>
  </div>
  <p class="meta" id="seoSubHint">邮件晨报尚未开通。留下邮箱加入候补名单，开通后开始接收。</p>
  <form class="sub-form" id="seoSubForm">
    <input class="sub-input" id="seoSubEmail" type="email" aria-label="电子邮箱" aria-describedby="seoSubHint" required placeholder="输入你的邮箱（如 name@domain.com）" />
    <button class="sub-btn" type="submit" id="seoSubBtn">加入候补名单</button>
  </form>
  <div id="seoSubMsg" role="status" style="font-size:12.5px;margin-top:8px;color:var(--accent);"></div>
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
    btn.disabled = true; msg.textContent = "正在登记…";
    try {{
      var r = await fetch("{endpoint}", {{
        method: "POST",
        headers: {{ "Content-Type": "application/json" }},
        body: JSON.stringify({{ email: em, topics: "{_esc(topics_val)}", source: "seo" }})
      }});
      var j = await r.json();
      msg.textContent = j.ok ? (j.message || (j.delivery_ready ? "订阅成功。" : "已加入候补名单。")) : ("⚠️ " + (j.error || "订阅失败，请重试"));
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
        hot_html = f'<span class="hot">{cnt} 篇 · {uniq} 家媒体</span>' if cnt >= 2 else ""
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
        if ev.get("_coverage"):
            parts.append(_story_link(ev["_coverage"]))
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
    feeds_total = int(payload.get("feeds_total") or 120)
    summary = str(dig.get("summary") or f"每日聚合全球 {feeds_total} 个一手财经、AI、科技与商业信源，去重降噪与中文精译。").strip()
    events = payload.get("events") or []
    cal = payload.get("upcoming_calendar") or []
    mkt = (payload.get("market_ticker") or [])[:6]
    canon = f"{site_base}/daily/{date_str}.html"
    en_canon = f"{site_base}/en/daily/{date_str}.html"
    og_img = f"{site_base}/og/daily/{date_str}.png"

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
{_render_hreflang(canon, en_canon)}
<meta property="og:type" content="article" />
{_share_preview(f"信号早报 {date_str} · {headline}", summary, og_img, canon)}
<script type="application/ld+json">{json_ld}</script>
<style>{_SEO_CSS}</style>
</head>
<body>
<div class="wrap">
  <header class="nav">
    <a class="brand" href="../index.html">⚡ 信号早报</a>
    <div class="nav-links">
      <a class="pill primary" href="../index.html">⚡ 实时交互版（含 AI 追问）</a>
      <a class="pill" href="../en/daily/{_esc(date_str)}.html">English</a>
      <a class="pill" href="./index.html">📚 往期日刊</a>
      <a class="pill" href="../asset/index.html">📊 45 标的百科</a>
      <a class="pill" href="../entity/index.html">🏷️ 热议实体</a>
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
  {_render_sub_cta(site_base, "all")}
  {arch_links}
  <footer>
    <span>⚡ 信号早报 · 全球 {feeds_total} 源 13 板块实时双语精译</span>
    <span><a href="../index.html">返回实时首页</a> · <a href="../sitemap.xml">Sitemap</a> · <a href="../rss.xml">RSS</a></span>
  </footer>
</div>
</body>
</html>"""


def _render_en_hub_page(payload: dict, latest_date: str, site_base: str) -> str:
    """Crawler-friendly English Edition root landing page (/en/index.html) preventing 404 on /en/."""
    gen_at = str(payload.get("generated_at") or latest_date)
    feeds_total = int(payload.get("feeds_total") or 120)
    canon = f"{site_base}/en/"
    zh_canon = f"{site_base}/"
    og_img = f"{site_base}/og/live-en.png"
    evs = payload.get("events") or []
    lead_items = []
    for ev in evs:
        if len(lead_items) == 8:
            break
        report = ev.get("preferred_en") or ev
        title = _english_headline(ev)
        src = _english_value(report.get("source_en"), report.get("source"), "Chinese-language source")
        url = str(report.get("url") or ev.get("url") or "").strip()
        if title:
            lead_items.append(
                f'<li style="padding:11px 0;border-bottom:1px solid var(--border);list-style:none;">'
                f'<a href="{_esc(url or "../?lang=en")}" style="color:var(--text);text-decoration:none;font-weight:700;font-size:15px;line-height:1.45;display:inline-block;">{_esc(title)}</a>'
                f'<div class="meta" style="margin-top:3px;">{_esc(src)}</div></li>'
            )
    leads_html = "".join(lead_items)
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>Signal Brief — Live English Edition | Global Markets, AI & Finance</title>
<meta name="description" content="Real-time bilingual global finance, macro and AI news terminal across {feeds_total} curated sources, 45+ live market assets, financial calculators and zero-auth Remote MCP." />
<link rel="canonical" href="{_esc(canon)}" />
<link rel="alternate" hreflang="en" href="{_esc(canon)}" />
<link rel="alternate" hreflang="zh-CN" href="{_esc(zh_canon)}" />
<link rel="alternate" hreflang="x-default" href="{_esc(zh_canon)}" />
<meta property="og:type" content="website" />
<meta property="og:title" content="Signal Brief — Live English Edition" />
<meta property="og:description" content="{feeds_total}-source deduplicated global finance & AI briefing, 45+ live tickers, interactive stock compare & Remote MCP." />
<meta property="og:image" content="{_esc(og_img)}" />
<meta property="og:url" content="{_esc(canon)}" />
<meta name="twitter:card" content="summary_large_image" />
<style>{_SEO_CSS}</style>
</head>
<body>
<div class="wrap">
  <header class="nav">
    <a class="brand" href="../?lang=en">⚡ Signal Brief</a>
    <div class="nav-links">
      <a class="pill primary" href="./live/">Open Live English Terminal</a>
      <a class="pill" href="./daily/{_esc(latest_date)}.html">📰 Today's Edition</a>
      <a class="pill" href="./asset/">📊 45 Live Assets</a>
      <a class="pill" href="../tools/?lang=en">🧮 Financial Tools</a>
      <a class="pill" href="../builder/?lang=en">⚙️ Feed Builder</a>
      <a class="pill" href="../">中文版</a>
    </div>
  </header>
  <section class="hero">
    <div class="hero-kicker">⚡ SIGNAL BRIEF · ENGLISH EDITION · {_esc(latest_date)}</div>
    <h1>Global Markets, AI & Macro Briefing</h1>
    <div class="meta">Updated {_esc(gen_at)} (GMT+8) · {feeds_total} first-hand CN/EN sources · Cross-lingual deduplication & live market workbench</div>
    <p style="margin:14px 0 0;"><a class="pill primary" href="./live/">Read the live briefing →</a> <a class="pill" href="./tour/">How does news grouping work?</a></p>
  </section>
  <section style="margin-top:20px;">
    <h2>Today's Top Stories</h2>
    <ul style="padding:0;margin:8px 0 0;">{leads_html}</ul>
  </section>
  <section style="margin-top:24px;display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:12px;">
    <a class="pill" href="./stories/">Compare coverage across sources →</a>
    <a class="pill" href="./stories/daily.xml" type="application/rss+xml">Daily comparison RSS</a>
    <a class="pill" href="https://github.com/ChengTang1205/signal-brief" data-github-target="github_en_hub">Source code on GitHub →</a>
    <a class="pill" href="./daily/">📚 English Daily Archive →</a>
    <a class="pill" href="./asset/">📊 45 Global Asset Pages →</a>
    <a class="pill" href="../tools/?lang=en">🧮 Stock Compare & Calculators →</a>
    <a class="pill" href="./lab/dedup/">🧪 Deduplication Lab →</a>
    <a class="pill" href="./lab/quiz/">Take the headline quiz →</a>
    <a class="pill" href="./n8n/">Download n8n workflows →</a>
    <a class="pill" href="./lab/play/">Try your own headlines →</a>
    <a class="pill" href="./open-source/">Open-source project →</a>
    <a class="pill" href="./guides/">Guides →</a>
  </section>
</div>
</body>
</html>"""


def _render_daily_index(editions: list[dict], site_base: str) -> str:
    canon = f"{site_base}/daily/"
    en_canon = f"{site_base}/en/daily/"
    # Group permanently retained editions by YYYY-MM month for clean browsing as history grows
    by_month: dict[str, list[dict]] = {}
    for ed in editions:
        ym = str(ed.get("date") or "")[:7] or "Archive"
        by_month.setdefault(ym, []).append(ed)
    month_sections = []
    for ym in sorted(by_month.keys(), reverse=True):
        grp = by_month[ym]
        rows = "\n".join(
            f"""<article class="card">
              <div class="card-meta"><span class="tag">📅 {_esc(ed["date"])}</span><span>更新于 {_esc(ed["generated_at"])}</span><span>· {int(ed.get("count") or 0)} 条高信号事件</span></div>
              <h2><a href="./{_esc(ed["date"])}.html">{_esc(ed["headline"])} →</a></h2>
              <p class="snip">{_esc(str(ed.get("summary") or "")[:200])}</p>
            </article>"""
            for ed in grp
        )
        month_sections.append(f'<h2 style="font-size:16px;margin:20px 0 10px;color:var(--accent);">{_esc(ym)}（共 {len(grp)} 期）</h2>{rows}')
    body_html = "\n".join(month_sections)
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<title>每日永久归档日刊（共 {len(editions)} 期） · 信号早报 | 全球财经与 AI 科技精选</title>
<meta name="description" content="浏览信号早报全部 {len(editions)} 期永久静态日刊归档，每天 3 分钟回顾全球金融宏观、AI 科技、新能源智驾、开发安全等 13 大领域高信号热点。" />
<link rel="canonical" href="{_esc(canon)}" />
{_render_hreflang(canon, en_canon)}
<style>{_SEO_CSS}</style>
</head>
<body>
<div class="wrap">
  <header class="nav">
    <a class="brand" href="../index.html">⚡ 信号早报</a>
    <div class="nav-links">
      <a class="pill primary" href="../index.html">⚡ 打开实时交互版</a>
      <a class="pill" href="../en/daily/index.html">English Archive</a>
      <a class="pill" href="../asset/index.html">📊 45 标的百科</a>
      <a class="pill" href="../entity/index.html">🏷️ 热议实体</a>
      <a class="pill" href="../blog/index.html">✍️ 技术博客</a>
    </div>
  </header>
  <section class="hero">
    <div class="hero-kicker">📚 SIGNAL BRIEF PERMANENT ARCHIVE · {len(editions)} EDITIONS</div>
    <h1>信号早报 · 每日静态日刊永久归档</h1>
    <div class="meta">按日期回顾中英文新闻，或<a href="../stories/">阅读多源对读专题</a>。</div>
  </section>
  {_topic_nav_strip("../")}
  <main>{body_html}</main>
  {_render_sub_cta(site_base, "all")}
  <footer>
    <span>⚡ 信号早报 · 永久日刊归档 · 每 30 分钟自动更新</span>
    <span><a href="../index.html">实时交互版</a> · <a href="../en/daily/index.html">English</a> · <a href="../sitemap.xml">Sitemap</a></span>
  </footer>
</div>
</body>
</html>"""


def _render_daily_page_en(payload: dict, all_dates: list[str], site_base: str) -> str:
    date_str = str(payload.get("date") or datetime.now().strftime("%Y-%m-%d"))
    gen_at = str(payload.get("generated_at") or date_str)
    feeds_total = int(payload.get("feeds_total") or 120)
    events = payload.get("events") or []
    en_events = [e for e in events if e.get("lang") == "en"]
    lead_en = _english_lead(events, date_str)
    mkt = (payload.get("market_ticker") or [])[:6]
    canon = f"{site_base}/en/daily/{date_str}.html"
    zh_canon = f"{site_base}/daily/{date_str}.html"
    og_img = f"{site_base}/og/daily/{date_str}.png"
    desc_txt = f"Signal Brief daily edition for {date_str}: {lead_en}. Top deduplicated global finance, macro & AI stories from {feeds_total} curated sources."

    mkt_boxes = []
    for m in mkt:
        sym = str(m.get("symbol") or "")
        pct = float(m.get("pct") or 0.0)
        cls = "mkt-up" if pct >= 0 else "mkt-dn"
        arr = "▲" if pct >= 0 else "▼"
        slug = _asset_slug(sym)
        nm = ASSET_EN_MAP.get(sym) or _english_value(m.get("label"), sym)
        mkt_boxes.append(f'<a class="mkt-box" style="text-decoration:none;color:inherit;" href="../asset/{_esc(slug)}.html"><span>{_esc(nm)}</span><span class="{cls}">{arr}{abs(pct):.2f}%</span></a>')
    mkt_html = '<div class="mkt-grid">' + "".join(mkt_boxes) + "</div>" if mkt_boxes else ""

    other_dates = [d for d in all_dates if d != date_str][:7]
    arch_links = (
        '<div style="margin:16px 0;display:flex;gap:8px;flex-wrap:wrap;align-items:center;"><span style="font-size:12.5px;color:var(--muted);font-weight:700;">Previous Editions:</span>'
        + "".join(f'<a class="pill" href="./{d}.html">{d}</a>' for d in other_dates)
        + '<a class="pill" href="./index.html">All Archives</a></div>'
    )

    json_ld = json.dumps(
        {
            "@context": "https://schema.org",
            "@type": "CollectionPage",
            "name": f"Signal Brief Daily Edition ({date_str}) | {lead_en}",
            "description": desc_txt[:180],
            "url": canon,
            "datePublished": date_str,
            "inLanguage": "en",
            "image": og_img,
        },
        ensure_ascii=False,
    ).replace("</", "<\\/")

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<title>Signal Brief {date_str} · Global Finance &amp; AI Daily Brief ({feeds_total} Sources)</title>
<meta name="description" content="{_esc(desc_txt[:175])}" />
<link rel="canonical" href="{_esc(canon)}" />
{_render_hreflang(zh_canon, canon, default_url=canon)}
<meta property="og:type" content="article" />
{_share_preview(f"Signal Brief {date_str} · {lead_en[:90]}", desc_txt, og_img, canon)}
<script type="application/ld+json">{json_ld}</script>
<style>{_SEO_CSS}</style>
</head>
<body>
<div class="wrap">
  <header class="nav">
    <a class="brand" href="../../index.html?lang=en">⚡ Signal Brief</a>
    <div class="nav-links">
      <a class="pill primary" href="../../index.html?lang=en">Live Interactive Terminal</a>
      <a class="pill" href="../../daily/{_esc(date_str)}.html">Chinese edition</a>
      <a class="pill" href="../asset/index.html">45 Core Assets</a>
      <a class="pill" href="./index.html">Daily Archive</a>
    </div>
  </header>

  <section class="hero">
    <div class="hero-kicker">SIGNAL BRIEF DAILY EDITION · {_esc(date_str)}</div>
    <h1>{_esc(lead_en)}</h1>
    <div class="meta">Updated {_esc(gen_at)} (GMT+8) · {payload.get("feeds_ok", feeds_total)}/{feeds_total} global feeds online · {len(events)} stories, including {len(en_events)} English originals</div>
    {mkt_html}
  </section>

  <main>
    {_render_event_articles_en(events, limit=30)}
  </main>

  {arch_links}
  <footer>
    <span>⚡ Signal Brief · Zero-Cost Bilingual Global Finance &amp; AI Terminal</span>
    <span><a href="../../index.html?lang=en">Live Terminal</a> · <a href="../asset/index.html">45 Assets</a> · <a href="../../sitemap.xml">Sitemap</a></span>
  </footer>
</div>
</body>
</html>"""


def _render_daily_index_en(editions: list[dict], site_base: str) -> str:
    canon = f"{site_base}/en/daily/"
    zh_canon = f"{site_base}/daily/"
    rows = "\n".join(
        f"""<article class="card">
          <div class="card-meta"><span class="tag">{_esc(ed["date"])}</span><span>Updated {_esc(ed["generated_at"])}</span><span>· {int(ed.get("count") or 0)} signals</span></div>
          <h2><a href="./{_esc(ed["date"])}.html">Signal Brief Daily Edition — {_esc(ed["date"])} →</a></h2>
          <p class="snip">{_esc(_english_value(ed.get("en_headline"), ed.get("headline"))[:200])}</p>
        </article>"""
        for ed in editions
    )
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<title>Daily Brief Permanent Archive ({len(editions)} Editions) | Signal Brief</title>
<meta name="description" content="Browse all {len(editions)} permanent daily editions of Signal Brief — deduplicated global finance, macro, AI &amp; tech news from curated sources." />
<link rel="canonical" href="{_esc(canon)}" />
{_render_hreflang(zh_canon, canon, default_url=canon)}
<style>{_SEO_CSS}</style>
</head>
<body>
<div class="wrap">
  <header class="nav">
    <a class="brand" href="../../index.html?lang=en">⚡ Signal Brief</a>
    <div class="nav-links">
      <a class="pill primary" href="../../index.html?lang=en">Live Terminal (EN)</a>
      <a class="pill" href="../../daily/index.html">Chinese archive</a>
      <a class="pill" href="../asset/index.html">45 Core Assets</a>
      <a class="pill" href="../../blog/zero-cost-serverless-finance-terminal-en.html">Architecture Blog</a>
    </div>
  </header>
  <section class="hero">
    <div class="hero-kicker">PERMANENT DAILY ARCHIVE · {len(editions)} EDITIONS</div>
    <h1>Signal Brief · Daily Archive (English)</h1>
    <div class="meta">Browse each edition by date or <a href="../stories/">compare coverage across sources</a>.</div>
  </section>
  <main>{rows}</main>
  <footer>
    <span>⚡ Signal Brief · Permanent Archive</span>
    <span><a href="../../index.html?lang=en">Live Terminal</a> · <a href="../../sitemap.xml">Sitemap</a></span>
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
{_share_preview(f"{ch_hl} · 信号早报", ch_sum, og_img, canon)}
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
      <a class="pill" href="../asset/">查行情</a>
      <a class="pill" href="../entity/">追踪话题</a>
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
  {_render_sub_cta(site_base, cat_id)}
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
        key=lambda e: (-(len(e["_days"]) * 3.0 + e["_peak_score"]), -int(e.get("unique_sources", 1) or 1)),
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
    w_feeds = int(latest_p.get("feeds_total") or 120)
    desc_txt = f"{span_str} · 从近 {len(dates_asc)} 天的报道中选出 {len(top_weekly)} 件新闻。{lead_hl}"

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
        f'{_esc((ev.get("title_zh") or ev.get("title") or "").strip())} ↗</a> {_story_link(ev.get("_coverage"))}</div>'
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
{_share_preview(f"信号早报精选周刊 · {week_id}", desc_txt, og_img, canon)}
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

  {_render_sub_cta(site_base, "all")}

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
    feeds_total = int(payload.get("feeds_total") or 120)
    price_str = _fmt_asset_price(asset.get("price"), asset.get("decimals", 2))
    pct = float(asset.get("pct") or 0.0)
    pct_cls = "mkt-up" if pct >= 0 else "mkt-dn"
    pct_sign = "+" if pct >= 0 else ""
    pct_str = f"{pct_sign}{pct:.2f}%"
    canon = f"{site_base}/asset/{slug}.html"
    en_canon = f"{site_base}/en/asset/{slug}.html"
    og_img = f"{site_base}/og/asset/{slug}.png?v={date_str}"
    sym_q = quote(sym, safe="")
    interactive_zh = f"../index.html?ticker={sym_q}"
    interactive_en = f"../index.html?ticker={sym_q}&lang=en"
    yh_url = f"https://finance.yahoo.com/quote/{sym_q}/"

    name_combo = f"{label} ({en_name} · {sym})" if (en_name and en_name.lower() != label.lower()) else f"{label} ({sym})"
    page_title = f"{name_combo} 今日行情、技术指标与相关新闻 | Signal Brief 信号早报"
    desc_txt = (
        f"{name_combo} 最新报价 {price_str}（当日 {pct_str}）。"
        f"查看 MA20/MA50/MA200、RSI(14)、MACD 技术指标、52 周分位，以及来自全球 {feeds_total} 个中英文权威信源的相关要闻与影响分析。"
    )

    events = payload.get("events") or []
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
{_render_hreflang(canon, en_canon)}
<meta property="og:type" content="website" />
<meta property="og:title" content="{_esc(page_title)}" />
<meta property="og:description" content="{_esc(desc_txt[:180])}" />
<meta property="og:image" content="{_esc(og_img)}" />
<meta property="og:url" content="{_esc(canon)}" />
<meta name="twitter:card" content="summary_large_image" />
<meta name="twitter:image" content="{_esc(og_img)}" />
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
      <a class="pill" href="../en/asset/{_esc(slug)}.html">English</a>
      <a class="pill" href="./index.html">📊 全部 45 标的</a>
      <a class="pill" href="../entity/index.html">🏷️ 热议实体</a>
      <a class="pill" href="../topic/{_esc(topic_cat)}.html">{_esc((TOPIC_SEO_META.get(topic_cat) or {}).get("name", "相关板块"))}</a>
    </div>
  </header>

  <section class="hero">
    <div class="hero-kicker">GLOBAL ASSET SIGNAL · {_esc(kind_zh)} · {_esc(kind_en)} · {_esc(sym)}</div>
    <h1>{_esc(name_combo)} 今日行情与相关新闻</h1>
    <div class="meta">行情快照生成于 {_esc(gen_at)} (GMT+8) · 汇总全球 {feeds_total} 个中英文信源</div>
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
    {_asset_news_sections(asset, events, label)}
  </main>

  <section class="cal-box">
    <div style="font-weight:900;font-size:14.5px;margin-bottom:8px;">同板块核心标的快速切换（{_esc(kind_zh)}）</div>
    <div class="mkt-grid">{peer_links}</div>
  </section>

  {_render_sub_cta(site_base, topic_cat)}

  <footer>
    <span>⚡ Signal Brief 信号早报 · 45 全球核心资产百科 · 支持 Remote MCP AI 工具直连</span>
    <span><a href="../index.html">实时交互版</a> · <a href="./index.html">全部标的</a> · <a href="../sitemap.xml">Sitemap</a></span>
  </footer>
</div>
</body>
</html>"""


def _asset_find_box(english: bool = False) -> str:
    placeholder = "Filter by ticker or name" if english else "搜索代码、中文名或英文名"
    empty = "No matches in this directory." if english else "当前目录没有匹配的标的，可在首页搜索更多股票。"
    return f"""
    <input type="search" class="asset-search" id="assetFilter" placeholder="{placeholder}" aria-label="{placeholder}">
    <p role="status" id="assetEmpty" hidden>{empty}</p>
    <script>
    document.getElementById("assetFilter").addEventListener("input", function() {{
      const key = this.value.trim().toLowerCase();
      for (const item of document.querySelectorAll("main [data-search]")) {{
        item.hidden = !item.dataset.search.toLowerCase().includes(key);
      }}
      for (const group of document.querySelectorAll("main section")) {{
        group.hidden = !group.querySelector("[data-search]:not([hidden])");
      }}
      document.getElementById("assetEmpty").hidden = !!document.querySelector("main section:not([hidden])");
    }});
    </script>"""


def _render_asset_index(all_assets: list[dict], payload: dict, site_base: str) -> str:
    date_str = str(payload.get("date") or datetime.now().strftime("%Y-%m-%d"))
    gen_at = str(payload.get("generated_at") or date_str)
    canon = f"{site_base}/asset/"
    en_canon = f"{site_base}/en/asset/"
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
            search_text = " ".join([sym, a.get("label") or "", en_name, *_ASSET_ALIASES.get(sym, ())])
            boxes.append(
                f'<a class="mkt-box" data-search="{_esc(search_text)}" style="text-decoration:none;color:inherit;flex-direction:column;align-items:flex-start;gap:4px;padding:10px 12px;" href="./{_esc(slug)}.html">'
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
<meta name="description" content="免费查看全球 {len(all_assets)} 个核心股指、美股 AI 巨头、中港龙头（腾讯/阿里/茅台/宁德时代）、美债利率、黄金原油与比特币实时行情、技术指标与双语相关新闻。" />
<link rel="canonical" href="{_esc(canon)}" />
{_render_hreflang(canon, en_canon)}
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
      <a class="pill" href="../en/asset/index.html">🌐 English Directory</a>
      <a class="pill" href="../entity/index.html">🏷️ 热议实体</a>
      <a class="pill" href="../daily/index.html">📚 每日归档</a>
      <a class="pill" href="../blog/index.html">✍️ 技术博客</a>
    </div>
  </header>

  <section class="hero">
    <div class="hero-kicker">GLOBAL MARKETS DIRECTORY · {len(all_assets)} CORE ASSETS</div>
    <h1>全球 {len(all_assets)} 大核心资产行情与新闻百科</h1>
    <div class="meta">更新时间：{_esc(gen_at)} (GMT+8) · 点击任意标的查看今日匹配双语新闻，并一键直达交互 K 线（1M–MAX + MA/RSI/MACD 技术指标）</div>
    {_asset_find_box()}
  </section>

  <main>{"".join(sections_html)}</main>

  {_render_sub_cta(site_base, "finance")}

  <footer>
    <span>⚡ Signal Brief 信号早报 · 全球中英文财经与科技实时情报站</span>
    <span><a href="../index.html">实时交互版</a> · <a href="../daily/index.html">每日归档</a> · <a href="../sitemap.xml">Sitemap</a></span>
  </footer>
</div>
</body>
</html>"""


def _render_asset_page_en(asset: dict, payload: dict, all_assets: list[dict], site_base: str) -> str:
    """Render an English-language static SEO page (/en/asset/<slug>.html) with hreflang & dedicated OG PNG."""
    sym = str(asset.get("symbol") or "").strip()
    slug = _asset_slug(sym)
    en_name = ASSET_EN_MAP.get(sym) or _english_value(asset.get("label"), sym)
    kind = str(asset.get("kind") or "index")
    _, kind_en, _ = ASSET_KIND_META.get(kind, ("全球行情", "Global Markets", "finance"))
    date_str = str(payload.get("date") or datetime.now().strftime("%Y-%m-%d"))
    gen_at = str(payload.get("generated_at") or date_str)
    feeds_total = int(payload.get("feeds_total") or 120)
    price_str = _fmt_asset_price(asset.get("price"), asset.get("decimals", 2))
    pct = float(asset.get("pct") or 0.0)
    pct_cls = "mkt-up" if pct >= 0 else "mkt-dn"
    pct_str = f"{'+' if pct >= 0 else ''}{pct:.2f}%"
    canon = f"{site_base}/en/asset/{slug}.html"
    zh_canon = f"{site_base}/asset/{slug}.html"
    og_img = f"{site_base}/og/asset/{slug}.png?v={date_str}"
    sym_q = quote(sym, safe="")
    interactive_en = f"../../index.html?ticker={sym_q}&lang=en"
    yh_url = f"https://finance.yahoo.com/quote/{sym_q}/"

    page_title = f"{en_name} ({sym}) Price Snapshot, Charts & News Today | Signal Brief"
    desc_txt = (
        f"{en_name} ({sym}) price snapshot {price_str} ({pct_str} today). "
        f"Explore 1M-MAX interactive chart, MA20/MA50/MA200, RSI(14), MACD technical indicators, 52-week range & real-time news from {feeds_total} global feeds."
    )

    events = payload.get("events") or []
    peers = [
        a for a in all_assets
        if str(a.get("symbol") or "") != sym and (
            a.get("kind") == kind or (kind in ("cmdty", "fx") and a.get("kind") in ("cmdty", "fx"))
        )
    ]
    peer_links = "".join(
        f'<a class="mkt-box" style="text-decoration:none;color:inherit;" href="./{_esc(_asset_slug(str(p.get("symbol") or "")))}.html">'
        f'<span><strong>{_esc(ASSET_EN_MAP.get(str(p.get("symbol") or "")) or _english_value(p.get("label"), p.get("symbol")))}</strong> <span style="color:var(--muted);font-size:11px;">{_esc(p.get("symbol"))}</span></span>'
        f'<span class="{"mkt-up" if float(p.get("pct") or 0) >= 0 else "mkt-dn"}">'
        f'{"+" if float(p.get("pct") or 0) >= 0 else ""}{float(p.get("pct") or 0):.2f}%</span></a>'
        for p in peers[:12]
    )

    json_ld = json.dumps(
        {
            "@context": "https://schema.org",
            "@type": "WebPage",
            "name": page_title,
            "description": desc_txt,
            "url": canon,
            "dateModified": gen_at,
            "inLanguage": "en",
            "image": og_img,
            "breadcrumb": {
                "@type": "BreadcrumbList",
                "itemListElement": [
                    {"@type": "ListItem", "position": 1, "name": "Signal Brief", "item": f"{site_base}/?lang=en"},
                    {"@type": "ListItem", "position": 2, "name": "Global Markets Directory", "item": f"{site_base}/en/asset/"},
                    {"@type": "ListItem", "position": 3, "name": f"{en_name} ({sym})", "item": canon},
                ],
            },
        },
        ensure_ascii=False,
    ).replace("</", "<\\/")

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<title>{_esc(page_title)}</title>
<meta name="description" content="{_esc(desc_txt[:180])}" />
<link rel="canonical" href="{_esc(canon)}" />
{_render_hreflang(zh_canon, canon, default_url=canon)}
<meta property="og:type" content="website" />
<meta property="og:title" content="{_esc(page_title)}" />
<meta property="og:description" content="{_esc(desc_txt[:180])}" />
<meta property="og:image" content="{_esc(og_img)}" />
<meta property="og:url" content="{_esc(canon)}" />
<meta name="twitter:card" content="summary_large_image" />
<meta name="twitter:image" content="{_esc(og_img)}" />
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
    <a class="brand" href="../../index.html?lang=en">⚡ Signal Brief</a>
    <div class="nav-links">
      <a class="pill primary" href="{_esc(interactive_en)}">Open Interactive Chart</a>
      <a class="pill" href="../../asset/{_esc(slug)}.html">Chinese edition</a>
      <a class="pill" href="./index.html">All 45 Assets</a>
      <a class="pill" href="../daily/index.html">Daily Archive</a>
    </div>
  </header>

  <section class="hero">
    <div class="hero-kicker">GLOBAL ASSET INTELLIGENCE · {_esc(kind_en.upper())} · {_esc(sym)}</div>
    <h1>{_esc(en_name)} ({_esc(sym)}) Quote, Charts &amp; News</h1>
    <div class="meta">Updated {_esc(gen_at)} (GMT+8) · Aggregated from {feeds_total} curated global feeds · Free, no login required</div>
    <div class="asset-snap">
      <span class="asset-px">{_esc(price_str)}</span>
      <span class="asset-chg {pct_cls}">{_esc(pct_str)}</span>
      <span style="font-size:12.5px;color:var(--muted);">1M–MAX Interactive Chart · Compare Mode (Alpha) · MA20/50/200 · RSI(14) · MACD · 52W Range</span>
    </div>
    <div class="cta-row">
      <a class="pill primary" href="{_esc(interactive_en)}">Open {_esc(sym)} Interactive Chart &amp; Technicals ↗</a>
      <a class="pill" href="{_esc(yh_url)}" target="_blank" rel="noopener noreferrer">Yahoo Finance ↗</a>
      <a class="pill" href="../../blog/zero-cost-serverless-finance-terminal-en.html">How It's Built ($0 Serverless)</a>
    </div>
  </section>

  <main>
    {_asset_news_sections(asset, events, en_name, english=True)}
  </main>

  <section class="cal-box">
    <div style="font-weight:900;font-size:14.5px;margin-bottom:8px;">Peer Assets in {_esc(kind_en)}</div>
    <div class="mkt-grid">{peer_links}</div>
  </section>

  <footer>
    <span>⚡ Signal Brief · 45 Core Global Assets · Zero-Auth 7-Tool Remote MCP</span>
    <span><a href="../../index.html?lang=en">Live Terminal</a> · <a href="./index.html">All Assets</a> · <a href="../../sitemap.xml">Sitemap</a></span>
  </footer>
</div>
</body>
</html>"""


def _render_asset_index_en(all_assets: list[dict], payload: dict, site_base: str) -> str:
    date_str = str(payload.get("date") or datetime.now().strftime("%Y-%m-%d"))
    gen_at = str(payload.get("generated_at") or date_str)
    canon = f"{site_base}/en/asset/"
    zh_canon = f"{site_base}/asset/"
    og_img = f"{site_base}/og-cover.png?v={date_str}"

    buckets: list[tuple[str, list[str]]] = [
        ("Global Equity Indices", ["index"]),
        ("US AI & Big Tech", ["tech"]),
        ("China & Hong Kong Leaders", ["cn_hk"]),
        ("US Treasury Yields & Volatility", ["rates"]),
        ("Commodities & Global FX", ["cmdty", "fx"]),
        ("Crypto & Digital Asset Equities", ["crypto"]),
    ]

    sections_html = []
    for en_t, kinds in buckets:
        grp = [a for a in all_assets if a.get("kind") in kinds]
        if not grp:
            continue
        boxes = []
        for a in grp:
            sym = str(a.get("symbol") or "")
            slug = _asset_slug(sym)
            en_name = ASSET_EN_MAP.get(sym) or _english_value(a.get("label"), sym)
            px = _fmt_asset_price(a.get("price"), a.get("decimals", 2))
            pct = float(a.get("pct") or 0.0)
            cls = "mkt-up" if pct >= 0 else "mkt-dn"
            sign = "+" if pct >= 0 else ""
            search_text = " ".join([sym, a.get("label") or "", en_name, *_ASSET_ALIASES.get(sym, ())])
            boxes.append(
                f'<a class="mkt-box" data-search="{_esc(search_text)}" style="text-decoration:none;color:inherit;flex-direction:column;align-items:flex-start;gap:4px;padding:10px 12px;" href="./{_esc(slug)}.html">'
                f'<div style="width:100%;display:flex;justify-content:space-between;align-items:baseline;gap:6px;">'
                f'<strong style="font-size:13.5px;">{_esc(en_name)}</strong>'
                f'<span class="{cls}" style="font-variant-numeric:tabular-nums;">{sign}{pct:.2f}%</span></div>'
                f'<div style="width:100%;display:flex;justify-content:space-between;font-size:11.5px;color:var(--muted);">'
                f'<span>{_esc(sym)}</span><span style="font-variant-numeric:tabular-nums;color:var(--text);font-weight:700;">{_esc(px)}</span></div></a>'
            )
        sections_html.append(
            f'<section class="cal-box"><div style="font-weight:900;font-size:15px;margin-bottom:8px;">'
            f'{_esc(en_t)} <span style="font-weight:600;font-size:12px;color:var(--muted);">({len(grp)})</span></div>'
            f'<div class="mkt-grid" style="grid-template-columns:repeat(auto-fill,minmax(220px,1fr));">{"".join(boxes)}</div></section>'
        )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<title>45 Global Assets Live Quotes, Technical Analysis &amp; News Directory | Signal Brief</title>
<meta name="description" content="Free real-time quotes, MA/RSI/MACD technical indicators, and multilingual global news for 45 core assets: S&amp;P 500, Nasdaq, NVIDIA, Apple, Tencent, Alibaba, Gold, Crude Oil &amp; Bitcoin." />
<link rel="canonical" href="{_esc(canon)}" />
{_render_hreflang(zh_canon, canon, default_url=canon)}
<meta property="og:type" content="website" />
<meta property="og:title" content="45 Global Assets Live Quotes &amp; Technicals | Signal Brief" />
<meta property="og:image" content="{_esc(og_img)}" />
<meta property="og:url" content="{_esc(canon)}" />
<style>{_SEO_CSS}</style>
</head>
<body>
<div class="wrap">
  <header class="nav">
    <a class="brand" href="../../index.html?lang=en">⚡ Signal Brief</a>
    <div class="nav-links">
      <a class="pill primary" href="../../index.html?lang=en">Live Terminal (Search Any Ticker)</a>
      <a class="pill" href="../../asset/index.html">Chinese directory</a>
      <a class="pill" href="../daily/index.html">Daily Archive</a>
      <a class="pill" href="../../blog/zero-cost-serverless-finance-terminal-en.html">Engineering Blog</a>
    </div>
  </header>

  <section class="hero">
    <div class="hero-kicker">GLOBAL MARKETS DIRECTORY · {len(all_assets)} CORE ASSETS</div>
    <h1>Global Markets Quotes, Technicals &amp; News Directory</h1>
    <div class="meta">Updated {_esc(gen_at)} (GMT+8) · Select any asset for today's matched news and 1-click interactive charts (1M–MAX + MA/RSI/MACD)</div>
    {_asset_find_box(english=True)}
  </section>

  <main>{"".join(sections_html)}</main>

  <footer>
    <span>⚡ Signal Brief · Zero-Cost Bilingual Global Finance &amp; AI Terminal</span>
    <span><a href="../../index.html?lang=en">Live Terminal</a> · <a href="../daily/index.html">Daily Archive</a> · <a href="../../sitemap.xml">Sitemap</a></span>
  </footer>
</div>
</body>
</html>"""


def _collect_entity_timeline(entity_meta: dict[str, object], arch_payloads: dict[str, dict]) -> tuple[list[tuple[str, list[dict]]], dict[str, int]]:
    """Collect multi-day chronological timeline (up to 7 archive days) & sentiment summary for one entity."""
    name = str(entity_meta["name"])
    pattern = _term_pattern([str(t) for t in (entity_meta.get("terms") or [])])
    dates_desc = sorted(arch_payloads.keys(), reverse=True)[:7]
    timeline: list[tuple[str, list[dict]]] = []
    sent_counts = {"bullish": 0, "bearish": 0, "risk": 0, "total": 0}
    seen_global: set[str] = set()

    for dt in dates_desc:
        p = arch_payloads[dt]
        day_hits: list[dict] = []
        for ev in p.get("events") or []:
            ents = [str(x) for x in (ev.get("entities") or [])]
            title_blob = f"{ev.get('title_zh') or ''} {ev.get('title') or ''}".lower()
            if entity_meta.get("slug") == "gold" and (
                ev.get("category") == "sports" or _NON_MARKET_METAL.search(title_blob)
            ):
                continue
            matched = (name in ents) or pattern.search(title_blob)
            if not matched:
                continue
            dedup_key = str(ev.get("url") or ev.get("id") or ev.get("title") or "")
            if dedup_key in seen_global:
                continue
            seen_global.add(dedup_key)
            day_hits.append(ev)
            s = str(ev.get("sentiment") or "neutral")
            if s in sent_counts:
                sent_counts[s] += 1
            sent_counts["total"] += 1
            if len(day_hits) >= 8:
                break
        if day_hits:
            timeline.append((dt, day_hits))
    return timeline, sent_counts


def _render_entity_page(
    entity_meta: dict[str, object],
    arch_payloads: dict[str, dict],
    today_payload: dict,
    all_assets: list[dict],
    site_base: str,
) -> tuple[str, int]:
    slug = str(entity_meta["slug"])
    name = str(entity_meta["name"])
    en_name = str(entity_meta["en"])
    desc = str(entity_meta["desc"])
    date_str = str(today_payload.get("date") or datetime.now().strftime("%Y-%m-%d"))
    gen_at = str(today_payload.get("generated_at") or date_str)
    canon = f"{site_base}/entity/{slug}.html"
    og_img = f"{site_base}/og-cover.png?v={date_str}"

    timeline, sent = _collect_entity_timeline(entity_meta, arch_payloads)
    asset_by_sym = {str(a.get("symbol") or ""): a for a in all_assets}
    linked_assets = [asset_by_sym[s] for s in (entity_meta.get("tickers") or []) if s in asset_by_sym]
    asset_boxes = "".join(
        f'<a class="mkt-box" style="text-decoration:none;color:inherit;" href="../asset/{_esc(_asset_slug(str(a.get("symbol") or "")))}.html">'
        f'<span><strong>{_esc(a.get("label"))}</strong> <span style="color:var(--muted);font-size:11px;">{_esc(a.get("symbol"))}</span></span>'
        f'<span class="{"mkt-up" if float(a.get("pct") or 0) >= 0 else "mkt-dn"}">'
        f'{"+" if float(a.get("pct") or 0) >= 0 else ""}{float(a.get("pct") or 0):.2f}%</span></a>'
        for a in linked_assets
    )
    asset_sec = (
        f'<section class="cal-box"><div style="font-weight:900;font-size:14.5px;margin-bottom:8px;">关联核心资产实时行情</div>'
        f'<div class="mkt-grid">{asset_boxes}</div></section>'
        if asset_boxes
        else ""
    )

    if timeline:
        tl_blocks = "\n".join(
            f'<h2 style="font-size:16.5px;margin:20px 0 10px;color:var(--accent);">📅 {_esc(dt)}（{len(evs)} 条进展）</h2>'
            + _render_event_articles(evs, limit=8)
            for dt, evs in timeline
        )
    else:
        tl_blocks = '<div class="card"><p class="snip">近 7 天暂无直接命中该实体的突发事件，可返回实时首页查看各信源最新动态。</p></div>'

    peer_pills = "".join(
        f'<a class="pill" href="./{_esc(em["slug"])}.html">{_esc(em["name"])}</a>'
        for em in ENTITY_SEO_META
        if em["slug"] != slug
    )

    page_title = f"{name} ({en_name}) 最新消息与 7 日时间线追踪 | Signal Brief 信号早报"
    meta_desc = f"{desc} 近 7 天收录 {sent['total']} 条跨语种高信号报道（利好 {sent['bullish']} · 利空 {sent['bearish']} · 风险警示 {sent['risk']}）。"

    json_ld = json.dumps(
        {
            "@context": "https://schema.org",
            "@type": "CollectionPage",
            "name": page_title,
            "description": meta_desc[:180],
            "url": canon,
            "dateModified": gen_at,
            "inLanguage": "zh-CN",
            "breadcrumb": {
                "@type": "BreadcrumbList",
                "itemListElement": [
                    {"@type": "ListItem", "position": 1, "name": "信号早报", "item": f"{site_base}/"},
                    {"@type": "ListItem", "position": 2, "name": "30 热议实体专题", "item": f"{site_base}/entity/"},
                    {"@type": "ListItem", "position": 3, "name": name, "item": canon},
                ],
            },
        },
        ensure_ascii=False,
    ).replace("</", "<\\/")

    html_out = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<title>{_esc(page_title)}</title>
<meta name="description" content="{_esc(meta_desc[:180])}" />
<link rel="canonical" href="{_esc(canon)}" />
<meta property="og:type" content="website" />
{_share_preview(page_title, meta_desc, og_img, canon)}
<script type="application/ld+json">{json_ld}</script>
<style>{_SEO_CSS}</style>
</head>
<body>
<div class="wrap">
  <header class="nav">
    <a class="brand" href="../index.html">⚡ 信号早报</a>
    <div class="nav-links">
      <a class="pill primary" href="../index.html">⚡ 打开实时交互版</a>
      <a class="pill" href="./index.html">🏷️ 全部 30 实体</a>
      <a class="pill" href="../asset/index.html">📊 45 标的百科</a>
      <a class="pill" href="../daily/index.html">📚 每日归档</a>
    </div>
  </header>

  <section class="hero">
    <div class="hero-kicker">ENTITY TIMELINE TRACKER · {_esc(en_name.upper())}</div>
    <h1>「{_esc(name)}」最新进展与 7 日脉络时间线</h1>
    <div class="meta">更新时间：{_esc(gen_at)} (GMT+8) · 近 {min(7, len(arch_payloads))} 天共收录 {sent["total"]} 条跨语种高信号报道 · 利好 {sent["bullish"]} · 利空 {sent["bearish"]} · 风险警示 {sent["risk"]}</div>
    <div class="digest">{_esc(desc)}</div>
  </section>

  {asset_sec}
  <main>{tl_blocks}</main>

  <section class="cal-box" style="margin-top:20px;">
    <div style="font-weight:900;font-size:14.5px;margin-bottom:8px;">更多热议实体专题</div>
    <div class="topics-strip" style="margin:0;">{peer_pills}</div>
  </section>

  {_render_sub_cta(site_base, "all")}

  <footer>
    <span>⚡ Signal Brief 信号早报 · 30 热议实体 7 日时间线追踪</span>
    <span><a href="../index.html">实时交互版</a> · <a href="./index.html">全部实体</a> · <a href="../sitemap.xml">Sitemap</a></span>
  </footer>
</div>
</body>
</html>"""
    return html_out, sent["total"]


def _render_entity_index(entity_counts: list[tuple[dict[str, object], int]], payload: dict, site_base: str) -> str:
    gen_at = str(payload.get("generated_at") or payload.get("date") or "")
    canon = f"{site_base}/entity/"
    ranked = sorted(entity_counts, key=lambda x: (-x[1], str(x[0]["slug"])))
    cards = "".join(
        f'<a class="mkt-box" style="text-decoration:none;color:inherit;flex-direction:column;align-items:flex-start;gap:5px;padding:12px 14px;" href="./{_esc(em["slug"])}.html">'
        f'<div style="width:100%;display:flex;justify-content:space-between;align-items:baseline;gap:6px;">'
        f'<strong style="font-size:14.5px;">{_esc(em["name"])}</strong>'
        f'<span class="tag">{cnt} 条</span></div>'
        f'<div style="font-size:11.5px;color:var(--muted);">{_esc(em["en"])}</div>'
        f'<div style="font-size:12px;color:var(--muted);line-height:1.45;">{_esc(str(em["desc"])[:58])}</div></a>'
        for em, cnt in ranked
    )
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<title>30 大热议实体 7 日时间线专题 · 美联储/英伟达/OpenAI/比特币 | Signal Brief 信号早报</title>
<meta name="description" content="按时间线追踪美联储、英伟达、OpenAI、Anthropic、比特币、美股、港A股、关税贸易等 30 个全球核心财经与科技实体的最新跨语种高信号动态。" />
<link rel="canonical" href="{_esc(canon)}" />
<style>{_SEO_CSS}</style>
</head>
<body>
<div class="wrap">
  <header class="nav">
    <a class="brand" href="../index.html">⚡ 信号早报</a>
    <div class="nav-links">
      <a class="pill primary" href="../index.html">⚡ 实时交互终端</a>
      <a class="pill" href="../asset/index.html">📊 45 标的百科</a>
      <a class="pill" href="../daily/index.html">📚 每日归档</a>
      <a class="pill" href="../blog/index.html">✍️ 技术博客</a>
    </div>
  </header>
  <section class="hero">
    <div class="hero-kicker">HOT ENTITY TIMELINES · {len(ranked)} TRACKED TOPICS</div>
    <h1>全球 30 大热议实体 7 日时间线专题</h1>
    <div class="meta">更新时间：{_esc(gen_at)} (GMT+8) · 按近期报道热度自动排序，点击任意实体查看跨日演进脉络与关联资产实时行情</div>
  </section>
  <main>
    <div class="mkt-grid" style="grid-template-columns:repeat(auto-fill,minmax(240px,1fr));">{cards}</div>
  </main>
  {_render_sub_cta(site_base, "all")}
  <footer>
    <span>⚡ Signal Brief 信号早报 · 30 热议实体追踪</span>
    <span><a href="../index.html">实时交互版</a> · <a href="../asset/index.html">45 标的百科</a> · <a href="../sitemap.xml">Sitemap</a></span>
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
    feeds_ok = int(payload.get("feeds_ok") or payload.get("feeds_total") or 120)
    feeds_total = int(payload.get("feeds_total") or 120)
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
    feeds_total = int(payload.get("feeds_total") or 120)
    dig = payload.get("daily_digest") if isinstance(payload.get("daily_digest"), dict) else {}
    headline = str(dig.get("headline") or "").strip()

    asset_lines = "\n".join(
        f"- [{a.get('label')} ({ASSET_EN_MAP.get(str(a.get('symbol') or ''), a.get('symbol'))} · {a.get('symbol')})]({site_base}/asset/{_asset_slug(str(a.get('symbol') or ''))}.html): Live price {_fmt_asset_price(a.get('price'), a.get('decimals', 2))} ({'+' if float(a.get('pct') or 0) >= 0 else ''}{float(a.get('pct') or 0):.2f}%)"
        for a in unique_assets[:20]
    )
    compare_lines = "\n".join(
        f"- [{syms.replace(',', ' vs ')} · {en_label}]({site_base}/compare/{slug}/): {en_desc}"
        for slug, (syms, _zh_label, _zh_desc, _zh_note, en_label, en_desc, _en_note) in TOOL_COMPARE_PAIRS.items()
    )
    topic_lines = "\n".join(
        f"- [{meta['short']}]({site_base}/topic/{cid}.html): {meta['desc']}"
        for cid, meta in TOPIC_SEO_META.items()
    )

    return f"""# Signal Brief (信号早报)

> Zero-server-cost, 30-minute real-time bilingual (CN/EN) global finance, macro & AI news terminal, 45-asset live market & technical indicators workbench, 20 stock/ETF comparison pages & calculators, daily dual-host AI podcast, and 7-tool zero-auth Remote MCP server.

- Last Updated: {gen_at} (GMT+8)
- Sources Tracked: {feeds_total} curated Chinese & English first-hand feeds across 13 verticals (incl. finance, macro, AI, dev/sec, energy, crypto & NBA)
- Today's Lead Headline: {headline}

## Live Interactive Terminal & Tools
- [Compare coverage in English]({site_base}/en/stories/) · [Chinese]({site_base}/stories/): Selected events with links to the original reports.
- [Chinese Flagship UI]({site_base}/): Full interactive terminal with {feeds_total}-source deduplicated news, Ground News cross-lingual bars, Semafor impact splits, 45-asset live quotes, Market Heatmap, 1-click Daily Poster, PWA install & 08:30 daily calendar reminder.
- [Live English reader]({site_base}/en/live/)
- [Build your own news reader]({site_base}/en/open-source/) · [Chinese]({site_base}/open-source/)
- [Interactive headline quiz]({site_base}/en/lab/quiz/) · [Chinese]({site_base}/lab/quiz/)
- [n8n news and paper workflows]({site_base}/en/n8n/) · [Chinese]({site_base}/n8n/)
- [Daily coverage comparison RSS]({site_base}/en/stories/daily.xml) · [Chinese feed]({site_base}/stories/daily.xml)
- [Install the Python headline grouper](https://github.com/ChengTang1205/signal-brief/blob/main/docs/dedup-python.md)
- [Local headline grouping tool]({site_base}/en/lab/play/) · [Chinese]({site_base}/lab/play/)
- [Guides to Python deduplication, AI research and GitHub Actions]({site_base}/en/guides/) · [Chinese]({site_base}/guides/)
- [Interactive tour]({site_base}/en/tour/): Compare two archived headline clusters with their Python replays and trace a story through publication.
- [English Hub]({site_base}/en/): Crawlable English edition hub linking to daily English archives, 45 English asset pages, and live English reader.
- [English Interactive UI]({site_base}/?lang=en): Full English interface with live market quotes, interactive charts, and Gemini-translated bilingual digests.
- [Financial Tools, DCA & Compound Calculators]({site_base}/tools/): Free client-side DCA backtester, compound growth calculator, and 20 stock/ETF/crypto return comparison pages.
- [Custom Feed Builder (Zero Login)]({site_base}/builder/): Build a custom RSS/GitHub Actions briefing bot for Feishu, WeCom, or Telegram in 3 minutes.
- [Cross-Lingual Deduplication Lab]({site_base}/en/lab/dedup/): Inspect how Signal Brief clusters multi-source breaking news across Chinese and English feeds.
- [Direct Ticker Diagnostics Deep-Link]({site_base}/?ticker=NVDA&lang=en): Replace `NVDA` with any global stock, ETF, index, commodity, or crypto ticker (e.g., `0700.HK`, `600519.SS`, `BTC-USD`, `^GSPC`).

## Public Zero-Auth Remote MCP Server (Streamable HTTP JSON-RPC 2.0)
- Endpoint: {service_urls(site_base)["MCP_URL"] or "Not configured"}
- Official MCP Registry ID: `io.github.ChengTang1205/signal-brief`
- Glama Connector (Grade A): https://glama.ai/mcp/connectors/io.github.ChengTang1205/signal-brief
- Tools: `get_top_signals`, `search_signals`, `get_market_and_risk_pulse`, `search_market_ticker`, `get_asset_technicals`, `get_entity_timeline`, `get_catalyst_calendar`

## Machine-Readable Feeds & Audio Podcast
- [Fast Bootstrap JSON (~55 KB gzip)]({site_base}/data/latest-top.json): Progressive first-paint top-signal slice covering all 13 verticals and 45 quotes.
- [Live Full JSON Payload]({site_base}/data/latest.json): Full structured daily events, 45-asset quotes, risk pulse, hot entities & catalyst calendar.
- [Featured High-Signal RSS]({site_base}/rss-featured.xml)
- [Full Site RSS]({site_base}/rss.xml)
- [Daily Dual-Host AI Podcast RSS]({site_base}/podcast.xml)
- [Apple Podcasts Show](https://podcasts.apple.com/hk/podcast/id6845326834)
- [Embeddable Live SVG Market Pulse Widgets]({site_base}/widgets/)

## Static Archives, Bilingual Asset Pages & Engineering Blog
- [45 Core Global Assets Directory (ZH)]({site_base}/asset/)
- [45 Core Global Assets Directory (EN)]({site_base}/en/asset/)
- [30 Hot Entity 7-Day Timelines]({site_base}/entity/)
- [Permanent Daily Archives (ZH)]({site_base}/daily/)
- [Permanent Daily Archives (EN)]({site_base}/en/daily/)
- [Weekly Milestone Digest]({site_base}/weekly/)
- [Engineering Blog ($0 Serverless Architecture)]({site_base}/blog/)
- [XML Sitemap]({site_base}/sitemap.xml)

## 20 Stock, ETF & Asset Comparison Pages (/compare/)
{compare_lines}

## Top Tracked Assets (Sample of 45 Static SEO Pages)
{asset_lines}

## 13 News Verticals
{topic_lines}

## Open Source
- [GitHub Repository (MIT License)](https://github.com/ChengTang1205/signal-brief)
"""


def _load_permanent_index(index_path: Path) -> dict[str, dict]:
    if not index_path.exists():
        return {}
    try:
        raw = json.loads(index_path.read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            return {str(k): v for k, v in raw.items() if isinstance(v, dict)}
    except Exception:
        pass
    return {}


def write_seo_static_bundle(
    app_dir: Path,
    payload: dict,
    *,
    site_url: str | None = None,
    arch_dir: Path | None = None,
    story_urls: list[str] | None = None,
) -> dict[str, int]:
    """Generate permanent CN/EN daily archives, 13 topics, 45 CN/EN asset pages, 30 entity timelines, dedicated OG PNGs, /blog/, llms.txt, IndexNow key, SVG widgets, sitemap.xml & robots.txt."""
    site_base = get_site_base_url(site_url)
    daily_dir = app_dir / "daily"
    en_daily_dir = app_dir / "en" / "daily"
    topic_dir = app_dir / "topic"
    weekly_dir = app_dir / "weekly"
    asset_dir = app_dir / "asset"
    en_asset_dir = app_dir / "en" / "asset"
    entity_dir = app_dir / "entity"
    widgets_dir = app_dir / "widgets"
    og_asset_dir = app_dir / "og" / "asset"
    og_daily_dir = app_dir / "og" / "daily"
    for d in (daily_dir, en_daily_dir, topic_dir, weekly_dir, asset_dir, en_asset_dir, entity_dir, widgets_dir, og_asset_dir, og_daily_dir):
        d.mkdir(parents=True, exist_ok=True)

    today_str = str(payload.get("date") or datetime.now().strftime("%Y-%m-%d"))
    if story_urls is None:
        story_urls = write_event_pages(app_dir, payload, site_base)
    sources = story_sources(app_dir)
    payload = _archive_edition(payload, sources.get(today_str, {}))
    arch_payloads: dict[str, dict] = {today_str: payload}

    if arch_dir and arch_dir.exists():
        for f in sorted(arch_dir.glob("????-??-??.json"), reverse=True)[:60]:
            if f.stem in arch_payloads:
                continue
            try:
                archive = json.loads(f.read_text(encoding="utf-8"))
                arch_payloads[f.stem] = _archive_edition(archive, sources.get(f.stem, {}))
            except Exception:
                continue

    # Permanent daily archive index: merge persisted metadata + existing disk HTML + fresh JSON payloads (NEVER delete old daily HTML!)
    daily_idx_path = daily_dir / "_index.json"
    perm_meta = _load_permanent_index(daily_idx_path)
    for existing_html in daily_dir.glob("????-??-??.html"):
        dt_stem = existing_html.stem
        if dt_stem not in perm_meta:
            perm_meta[dt_stem] = {
                "date": dt_stem,
                "generated_at": dt_stem,
                "headline": f"{dt_stem} 全球高信号热点早报",
                "en_headline": f"Signal Brief Daily Edition — {dt_stem}",
                "summary": "",
                "count": 0,
            }

    # A deployment restores the committed version of each dated issue. Do not
    # replace it from the mutable seven-day cache (the live homepage still updates).
    freeze = os.environ.get("SIGNAL_BRIEF_FREEZE_DAILY_ARCHIVE") == "1"
    frozen_dates = {
        stamp for stamp in perm_meta
        if freeze and (daily_dir / f"{stamp}.html").is_file()
        and (en_daily_dir / f"{stamp}.html").is_file()
        and (og_daily_dir / f"{stamp}.png").is_file()
    }
    fresh_dates = sorted(arch_payloads.keys(), reverse=True)
    all_perm_dates = sorted(set(perm_meta.keys()) | set(fresh_dates), reverse=True)
    og_count = 0

    for dt in frozen_dates:
        _link_frozen_cards(daily_dir / f"{dt}.html", sources.get(dt), False)
        _link_frozen_cards(en_daily_dir / f"{dt}.html", sources.get(dt), True)

    for dt in fresh_dates:
        if dt in frozen_dates:
            continue
        p = arch_payloads[dt]
        dig = p.get("daily_digest") if isinstance(p.get("daily_digest"), dict) else {}
        evs = p.get("events") or []
        en_lead = _english_lead(evs, dt)
        _write_archive_page(daily_dir / f"{dt}.html", _render_daily_page(p, all_perm_dates, site_base))
        _write_archive_page(en_daily_dir / f"{dt}.html", _render_daily_page_en(p, all_perm_dates, site_base))
        write_daily_og_png(og_daily_dir / f"{dt}.png", p, site_base=site_base)
        og_count += 1
        perm_meta[dt] = {
            "date": dt,
            "generated_at": str(p.get("generated_at") or dt),
            "headline": str(dig.get("headline") or f"{dt} 全球高信号热点早报").strip(),
            "en_headline": en_lead,
            "summary": str(dig.get("summary") or "").strip(),
            "count": len(evs),
        }

    daily_idx_path.write_text(json.dumps(perm_meta, ensure_ascii=False, indent=2), encoding="utf-8")
    editions_meta = [perm_meta[d] for d in all_perm_dates if d in perm_meta]
    (daily_dir / "index.html").write_text(_render_daily_index(editions_meta, site_base), encoding="utf-8")

    en_existing_dates = sorted({f.stem for f in en_daily_dir.glob("????-??-??.html")}, reverse=True)
    en_editions_meta = [perm_meta[d] for d in en_existing_dates if d in perm_meta]
    (en_daily_dir / "index.html").write_text(_render_daily_index_en(en_editions_meta, site_base), encoding="utf-8")
    (app_dir / "en" / "index.html").write_text(_render_en_hub_page(payload, today_str, site_base), encoding="utf-8")

    for cat_id in TOPIC_SEO_META:
        _write_archive_page(topic_dir / f"{cat_id}.html", _render_topic_page(cat_id, payload, site_base))

    # Generate automatic Weekly Signal Digest (/weekly/index.html + /weekly/YYYY-Www.html)
    recent_7_payloads = {dt: arch_payloads[dt] for dt in fresh_dates[:7]}
    try:
        iso_y, iso_w, _ = datetime.strptime(today_str, "%Y-%m-%d").isocalendar()
    except Exception:
        iso_y, iso_w, _ = datetime.now().isocalendar()
    week_id = f"{iso_y}-W{iso_w:02d}"
    weekly_html = _render_weekly_page(recent_7_payloads, site_base, week_id)
    _write_archive_page(weekly_dir / f"{week_id}.html", weekly_html)
    _write_archive_page(weekly_dir / "index.html", weekly_html)

    # Generate 45 core asset static SEO landing pages (CN /asset/* + EN /en/asset/* + dedicated /og/asset/*.png)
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
        sym = str(a.get("symbol") or "")
        sl = _asset_slug(sym)
        en_nm = ASSET_EN_MAP.get(sym) or str(a.get("label") or sym)
        _, kind_en, _ = ASSET_KIND_META.get(str(a.get("kind") or "index"), ("全球行情", "Global Markets", "finance"))
        px_str = _fmt_asset_price(a.get("price"), a.get("decimals", 2))
        write_asset_og_png(
            og_asset_dir / f"{sl}.png",
            a,
            en_name=en_nm,
            kind_en=kind_en,
            site_base=site_base,
            date_str=today_str,
            price_str=px_str,
        )
        og_count += 1
        _write_archive_page(asset_dir / f"{sl}.html", _render_asset_page(a, payload, unique_assets, site_base))
        _write_archive_page(en_asset_dir / f"{sl}.html", _render_asset_page_en(a, payload, unique_assets, site_base))
        asset_slugs.append(sl)
    keep_asset_html = {f"{sl}.html" for sl in asset_slugs} | {"index.html"}
    for old_asset_html in asset_dir.glob("*.html"):
        if old_asset_html.name not in keep_asset_html:
            old_asset_html.unlink(missing_ok=True)
    for old_en_html in en_asset_dir.glob("*.html"):
        if old_en_html.name not in keep_asset_html:
            old_en_html.unlink(missing_ok=True)
    (asset_dir / "index.html").write_text(_render_asset_index(unique_assets, payload, site_base), encoding="utf-8")
    (en_asset_dir / "index.html").write_text(_render_asset_index_en(unique_assets, payload, site_base), encoding="utf-8")

    # Generate 30 hot entity timeline pages (/entity/index.html + /entity/<slug>.html)
    entity_counts: list[tuple[dict[str, object], int]] = []
    entity_slugs: list[str] = []
    for em in ENTITY_SEO_META:
        eslug = str(em["slug"])
        ehtml, ecnt = _render_entity_page(em, recent_7_payloads, payload, unique_assets, site_base)
        _write_archive_page(entity_dir / f"{eslug}.html", ehtml)
        entity_counts.append((em, ecnt))
        entity_slugs.append(eslug)
    (entity_dir / "index.html").write_text(_render_entity_index(entity_counts, payload, site_base), encoding="utf-8")

    # Generate bilingual engineering blog (/blog/)
    blog_urls = write_blog_pages(app_dir, site_base, _SEO_CSS)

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
        (f"{site_base}/en/", today_str, "hourly", "0.95"),
        (f"{site_base}/daily/", today_str, "daily", "0.9"),
        (f"{site_base}/en/daily/", today_str, "daily", "0.9"),
        (f"{site_base}/weekly/", today_str, "weekly", "0.9"),
        (f"{site_base}/weekly/{week_id}.html", today_str, "weekly", "0.85"),
        (f"{site_base}/asset/", today_str, "hourly", "0.9"),
        (f"{site_base}/en/asset/", today_str, "hourly", "0.9"),
        (f"{site_base}/entity/", today_str, "hourly", "0.85"),
        (f"{site_base}/widgets/", today_str, "hourly", "0.75"),
    ]
    # Keep the lab reachable in the first IndexNow batch even after the story archive grows.
    for url in write_lab(app_dir, site_base) + write_play(app_dir, site_base, payload) + write_quiz(app_dir, site_base):
        url_entries.append((url, today_str, "monthly", "0.85"))
    project_paths = write_project(app_dir, site_base, int(payload.get("feeds_total") or 120))
    for path in project_paths + write_guides(app_dir, site_base) + write_workflows(app_dir, site_base):
        url_entries.append((f"{site_base}/{path}", today_str, "monthly", "0.85"))
    if (app_dir / "en/live/index.html").is_file():
        url_entries.append((f"{site_base}/en/live/", today_str, "hourly", "0.95"))
    for path in story_urls:
        url_entries.append((f"{site_base}/{path}", today_str, "daily", "0.88"))
    write_builder(app_dir, site_base, payload)
    extra_urls = [f"{site_base}/builder/", *write_tools(app_dir, site_base, payload=payload, match_asset=_match_asset_events)]
    for url in extra_urls:
        url_entries.append((url, today_str, "weekly", "0.9"))
    for bu in blog_urls:
        url_entries.append((bu, today_str, "monthly", "0.85"))
    for dt in all_perm_dates:
        url_entries.append((f"{site_base}/daily/{dt}.html", dt, "daily", "0.85"))
    for dt in en_existing_dates:
        url_entries.append((f"{site_base}/en/daily/{dt}.html", dt, "daily", "0.85"))
    for cat_id in TOPIC_SEO_META:
        url_entries.append((f"{site_base}/topic/{cat_id}.html", today_str, "hourly", "0.8"))
    for sl in asset_slugs:
        url_entries.append((f"{site_base}/asset/{sl}.html", today_str, "hourly", "0.8"))
        url_entries.append((f"{site_base}/en/asset/{sl}.html", today_str, "hourly", "0.8"))
    for esl in entity_slugs:
        url_entries.append((f"{site_base}/entity/{esl}.html", today_str, "hourly", "0.8"))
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
        "daily_pages": len(all_perm_dates),
        "en_daily_pages": len(en_existing_dates),
        "topic_pages": len(TOPIC_SEO_META),
        "asset_pages": len(asset_slugs),
        "en_asset_pages": len(asset_slugs),
        "entity_pages": len(entity_slugs),
        "blog_pages": len(blog_urls),
        "og_images": og_count,
        "sitemap_urls": len(url_entries),
    }
