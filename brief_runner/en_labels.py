"""English display labels for the built-in feeds and canonical topic keys.

This module is shared by the reader and the static builders. Keep it independent
of the builders, which import these labels while they are being initialized.
"""

import re
from urllib.parse import urlsplit


SOURCES = {
    "FT中文网": "FT Chinese",
    "FT中文网热门深度": "FT Chinese Top Stories",
    "雪球今日话题": "Xueqiu Daily Topics",
    "英为财情中文": "Investing.com China",
    "中新网财经": "China News Service · Finance",
    "中央社财经": "CNA · Finance",
    "量子位": "QbitAI",
    "IT之家": "IT Home",
    "科技新报 TechNews": "TechNews Taiwan",
    "TechOrange 科技报橘": "TechOrange",
    "Solidot": "Solidot",
    "纽约时报中文": "The New York Times Chinese Edition",
    "BBC中文": "BBC Chinese",
    "德国之声中文 DW": "DW Chinese",
    "法广中文 RFI": "RFI Chinese",
    "共同社中文": "Kyodo News Chinese Edition",
    "韩联社中文": "Yonhap Chinese Edition",
    "科技新报生技": "TechNews · Biotech",
    "泛科学 PanSci": "PanSci",
    "PANews 中文": "PANews",
    "深潮 TechFlow": "TechFlow",
    "动区动趋 BlockTempo": "BlockTempo",
    "区块客 Blockcast": "Blockcast",
    "华尔街见闻": "Wallstreetcn",
    "钛媒体": "TMTPost",
    "InfoQ 中文": "InfoQ China",
    "爱范儿 (ifanr)": "ifanr",
    "少数派 (sspai)": "sspai",
    "V2EX 热门": "V2EX · Trending",
    "中央社产经": "CNA · Industry",
    "ETtoday 车云": "ETtoday · Auto",
    "OSCHINA 开源中国": "OSCHINA",
    "博客园新闻": "CNBlogs News",
    "蓝点网": "Landian News",
    "白鲸出海": "Baijing",
    "经理人月刊": "Manager Today",
    "小众软件 Appinn": "Appinn",
    "苹果仁 AppleAlmond": "AppleAlmond",
    "电脑王阿达": "KOCPC",
    "游研社": "Youyanshe",
    "机核 GCORES": "GCORES",
    "巴哈姆特 GNN": "Bahamut GNN",
    "4Gamers 中文": "4Gamers",
    "Heho 健康": "Heho Health",
    "华人健康网": "Top1Health",
    "ETtoday 运动云": "ETtoday · Sports",
    "中央社运动": "CNA · Sports",
    "NBA 中文快讯": "NBA China Wire",
    "阮一峰的网络日志": "Ruan Yifeng’s Blog",
}

ENTITIES = {
    # Match the public topic names in brief_seo.ENTITY_SEO_META.
    "美联储": "Federal Reserve",
    "英伟达": "NVIDIA",
    "AI大模型": "AI & Foundation Models",
    "AI芯片": "AI Semiconductors",
    "比特币": "Bitcoin",
    "加密市场": "Crypto Markets",
    "美股": "US Equities",
    "中国市场": "China & HK Markets",
    "苹果": "Apple",
    "谷歌": "Google & Alphabet",
    "微软": "Microsoft",
    "特斯拉": "Tesla",
    "新能源车": "EV & Autonomous Driving",
    "关税贸易": "Tariffs & Global Trade",
    "通胀CPI": "Inflation & CPI/PCE",
    "美债利率": "US Treasuries & Yields",
    "原油能源": "Oil & Global Energy",
    "黄金": "Gold & Precious Metals",
    "华尔街投行": "Wall Street & Banks",
    "财报业绩": "Corporate Earnings",
    "网络安全": "Cybersecurity",
    "GitHub开源": "GitHub & Open Source",
    "机器人": "Robotics & Embodied AI",
    "量子计算": "Quantum Computing",
    "稳定币": "Stablecoins & Payments",
    "特朗普": "US Policy & Trump Administration",
    "欧盟欧洲": "Europe & ECB",
    "NBA": "NBA",
    # Additional entities used by brief_enhancers._ENTITY_RULES.
    "亚马逊": "Amazon",
    "英特尔": "Intel",
    "高通": "Qualcomm",
    "博通": "Broadcom",
    "台积电": "TSMC",
    "三星": "Samsung",
    "甲骨文": "Oracle",
    "SpaceX太空": "SpaceX & Spaceflight",
    "华为": "Huawei",
    "阿里巴巴": "Alibaba",
    "腾讯": "Tencent",
    "字节跳动": "ByteDance",
    "小米": "Xiaomi",
    "比亚迪": "BYD",
    "蔚来": "NIO",
    "小鹏理想": "XPeng & Li Auto",
    "宁德时代": "CATL",
    "中芯国际": "SMIC",
    "蚂蚁集团": "Ant Group",
    "拼多多京东": "Pinduoduo & JD.com",
    "鸿海富士康": "Hon Hai / Foxconn",
    "跨境出海": "Cross-border Business",
    "自动驾驶": "Autonomous Driving",
    "融资并购": "Funding & Mergers",
    "以太坊": "Ethereum",
    "币安": "Binance",
    "美国政经": "US Politics & Economy",
    "日本": "Japan",
    "韩国": "South Korea",
    "俄乌局势": "Russia & Ukraine",
    "中东局势": "Middle East",
    "印度东南亚": "India & Southeast Asia",
    "FDA医药": "FDA & Pharmaceuticals",
    "减肥药GLP1": "GLP-1 & Weight Loss",
    "癌症抗癌": "Cancer Research",
    "疫苗免疫": "Vaccines & Immunity",
    "基因脑科学": "Genetics & Neuroscience",
    "气候环境": "Climate & Environment",
    "睡眠健康": "Sleep & Longevity",
    "饮食营养": "Diet & Nutrition",
    "心理压力": "Mental Health",
    "运动康复": "Exercise & Recovery",
    "数码硬件": "Consumer Electronics",
    "任天堂": "Nintendo",
    "Steam游戏": "Steam & PC Gaming",
    "主机大作": "Console Gaming",
    "影音流媒体": "Film & Streaming",
    "动漫二次元": "Anime & Manga",
    "足球英超": "Football & Premier League",
    "F1赛车": "Formula 1",
    "综合体育": "Sports",
}

_HAN = re.compile(r"[\u3400-\u9fff\uf900-\ufaff\U00020000-\U000323af]")


def english_source(name: str, url: str = "") -> str:
    """Show the publication name, or the original host for unknown Chinese feeds."""
    name = (name or "").strip()
    if name in SOURCES:
        return SOURCES[name]
    if name and not _HAN.search(name):
        return name
    try:
        host = urlsplit(url or "").hostname or ""
        domain = host.encode("idna").decode("ascii").removeprefix("www.")
        if domain and re.fullmatch(r"[a-z0-9.-]+", domain, re.I):
            return domain
    except (ValueError, UnicodeError):
        pass
    return "Original source"
