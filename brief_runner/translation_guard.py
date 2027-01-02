"""Per-source checks for localized headlines, monetary figures and percentages."""

import json
import re
from html import escape
import unicodedata
from decimal import Decimal

# Corrections are keyed by exact source text. A syndicated update with different
# wording or a different summary must be evaluated on its own merits.
_CORRECTED_TITLES = {
    "Why Adorable Self-Driving Trash Cans Have Been Unleashed In Japan’s Busiest Train Station":
        "日本最繁忙的火车站为何引入可爱的自动驾驶垃圾桶？",
    "The Mavericks’ fast break has gone quiet — they’re winning anyway":
        "独行侠快攻哑火，却依旧在赢球",
    "Experiment finds first evidence of solar neutrino absorption on argon":
        "实验首次发现氩吸收太阳中微子的证据",
    "Density of positive metric entropy in convex billiards":
        "凸台球系统中正度量熵的稠密性",
    "Stephen Curry, Steve Kerr share emotional reactions to Warriors’ Draymond Green trade":
        "斯蒂芬·库里和史蒂夫·科尔谈勇士交易德雷蒙德·格林后的感受",
    "Wizards Not Expected To Buy Out Draymond Green":
        "奇才预计不会买断德雷蒙德·格林的合同",
    "Suns Not Interested In Draymond Green If Bought Out By Wizards":
        "即使奇才买断德雷蒙德·格林的合同，太阳也无意签下他",
    "Nestlé data breach exposed information of 1 million accounts":
        "雀巢发生数据泄露，100 万个账户的信息曝光",
    "Million pound monster: Cat’s new 2,682 hp mining machine can move mountains":
        "重达百万磅的“巨兽”——卡特彼勒新款矿用机械拥有 2,682 马力",
    "2027 Zeekr 001 to launch on January 8 to oppose the next-gen Nio ET5 Touring":
        "2027 款极氪 001 将于 1 月 8 日上市，迎战新一代蔚来 ET5 旅行版",
    "All-new Nio ET5 Touring started presales at 25,470 USD with BaaS":
        "全新蔚来 ET5 旅行版开启预售，采用 BaaS 方案的预售价为 25,470 美元",
    "Value Stocks Are Outperforming High-Growth Firms by Widest Margin Since 2000":
        "价值股跑赢高成长股，领先幅度创 2000 年以来之最",
    "Value stocks outperform growth by widest margin since 2000 - WSJ":
        "《华尔街日报》称，价值股跑赢成长股，领先幅度创 2000 年以来之最",
}
_CORRECTED_SUMMARIES = {
    ("Breach notification service Have I Been Pwned (HIBP) says attackers who breached the systems of "
     "Swiss food and beverage giant Nestlé stole the email addresses and other personal information "
     "of more than 1 million accounts."):
        "数据泄露通报服务 Have I Been Pwned（HIBP）称，攻击者入侵瑞士食品饮料巨头雀巢的系统，"
        "窃取了超过 100 万个账户的电子邮件地址等个人信息。",
    ("The 2027 model year Zeekr 001 will launch in China on January 8 to fight for market share "
     "with the second-generation Nio ET5 Touring."):
        "2027 款极氪 001 将于 1 月 8 日在中国上市，与第二代蔚来 ET5 旅行版争夺市场份额。",
    "As the artificial-intelligence trade unravels, investors are piling into old-economy stalwarts.":
        "随着 AI 交易退潮，投资者正涌向传统经济领域的龙头股。",
}

# Restrict checks to an explicit active-voice comparison with both stock styles.
_STYLE_EN = r"(?:value|(?:high[- ])?growth)\s+(?:stocks|shares|firms|companies|equities)"
_COMPARISON_EN = re.compile(
    rf"^(?P<left>{_STYLE_EN})\s+(?:(?:are|have)\s+)?"
    rf"(?P<direction>out|under)perform(?:s|ed|ing)?\s+(?P<right>{_STYLE_EN})\b",
    re.I,
)
_STYLE_ZH = r"(?:价值|高?成长|高?增长)型?(?:股票?|公司|企业)"
_COMPARISON_ZH = re.compile(
    rf"(?P<left>{_STYLE_ZH})(?:的?表现)?(?:明显|大幅|持续)?"
    rf"(?P<direction>跑赢|胜过|优于|领先于?|跑输|不及|落后于?|逊于)(?P<right>{_STYLE_ZH})"
)


def _unsafe_comparison(title: str, translated: str) -> bool:
    english = _COMPARISON_EN.match(title)
    if not english or "?" in title:
        return False
    value_first = english["left"].lower().startswith("value")
    if value_first == english["right"].lower().startswith("value"):
        return False

    text = re.sub(r"\s+", "", translated)
    if "价值" not in text or not ("成长" in text or "增长" in text):
        return True
    chinese = _COMPARISON_ZH.search(text)
    if not chinese:
        return False
    value_wins = value_first == (english["direction"].lower() == "out")
    translated_wins = chinese["direction"] in {"跑赢", "优于", "胜过", "领先", "领先于"}
    return value_wins != (chinese["left"].startswith("价值") == translated_wins)


_EARNINGS_METRIC_EN = r"(?:revenue|sales|earnings|profit|eps|guidance|estimates?|expectations?|forecasts?|wall street)"
_EARNINGS_BEAT_EN = re.compile(
    rf"(?:\b(?:beats?|beating|topped|tops|surpasses?|surpassed|exceeds?|exceeded)\b.*\b{_EARNINGS_METRIC_EN}\b"
    rf"|\b{_EARNINGS_METRIC_EN}\b.*\b(?:beats?|beating|topped|tops|surpasses?|surpassed|exceeds?|exceeded)\b)",
    re.I,
)
_EARNINGS_NEG_EN = re.compile(r"\b(?:fails?\s+to|failed\s+to|misses?|missed|below|short\s+of|not\s+beat)\b", re.I)
_EARNINGS_INVERTED_ZH = re.compile(r"被打败|被击败|败给|落败|未达预期|不及预期|低于预期")


def _unsafe_earnings_beat(title: str, translated: str) -> bool:
    """Catch active financial 'beats on revenue/guidance' inverted into passive defeat ('被打败')."""
    if not title or "?" in title or _EARNINGS_NEG_EN.search(title):
        return False
    if not _EARNINGS_BEAT_EN.search(title):
        return False
    return bool(_EARNINGS_INVERTED_ZH.search(re.sub(r"\s+", "", translated)))


# Only fix a false friend if the publisher's own text identifies its sense.
# A summary can clarify the headline. It is never borrowed from another outlet.
_NESTLE = re.compile(r"\b(?:Nestle|NESTLE|(?i:nestlé))\b")
_NIO_MODEL = re.compile(r"\bnio\s+e[ctsl]\d", re.I)
_CAR = re.compile(
    r"\b(?:zeekr|nio|byd|chery|xpeng|tesla|honda|mazda|evs?|suvs?|sedans?|electric (?:cars?|scooters?))\b", re.I
)
_SOFTWARE = re.compile(r"\b(?:AI models?|smartphones?|apps?|iPhones?|mainnet|software)\b", re.I)
_LAUNCH = re.compile(r"\blaunch(?:es|ed|ing)?\b", re.I)
_LITERAL_LAUNCH = re.compile(
    r"\b(?:rockets?|missiles?|satellites?|drones?|spacecraft|spacex|nasa|orbit|payloads?|launch control)\b", re.I
)
_POUND = re.compile(r"\b(?:pounds?|lbs?)\b", re.I)
_WEIGHT = re.compile(
    r"\b(?:lbs?|weigh(?:s|ed|ing|t)?|payload|pounds? of (?:force|thrust|cargo|food)|"
    r"pound (?:machine|truck|excavator|battery|baby|fish))\b", re.I
)
_STERLING = re.compile(
    r"£|\b(?:gbp|sterling|currency|exchange rate|costs?|prices?|fines?|funding|bids?|loans?|"
    r"contracts?|revenue|profit|deals?|investments?|raises?|raised|sells?|sold)\b", re.I
)


def _mass_context(source: str, excerpt: str = "") -> bool:
    if _STERLING.search(source):
        return False
    return bool(_WEIGHT.search(source) or (_WEIGHT.search(excerpt) and not _STERLING.search(excerpt)))


def _localize_terms(source: str, translated: str, excerpt: str = "") -> str:
    if _NESTLE.search(source) and "巢穴" in translated and not re.search(r"\bnests?\b", source, re.I):
        if translated.count("巢穴") != 1 or "雀巢" in translated:
            return ""
        translated = translated.replace("巢穴", "雀巢")
    if _NIO_MODEL.search(source):
        translated = re.sub(r"(?:尼欧|牛|(?<![a-z])NIO)\s*(?=E[CTSL]\d)", "蔚来 ", translated, flags=re.I)
        if re.search(r"\bET5 Touring\b", source, re.I):
            translated = re.sub(r"ET5\s*巡回赛", "ET5 旅行版", translated, flags=re.I)
    if re.search(r"\bZeekr\b", source, re.I):
        translated = re.sub(r"(?<![a-z])zeekr(?![a-z])", "极氪", translated, flags=re.I)
    if ("发射" in translated and _LAUNCH.search(source) and not _LITERAL_LAUNCH.search(source)
            and (_CAR.search(source) or _SOFTWARE.search(source))):
        if translated.count("发射") != 1 or re.search("发射[器台架装]|信号|火箭|卫星|导弹", translated):
            return ""
        verb = "发布"
        if _CAR.search(source):
            intransitive = re.search(r"发射(?:$|[，。！、,.!?]|前|后|在|于|并)", translated)
            verb = "上市" if intransitive else "推出"
        translated = translated.replace("发射", verb)
    if _POUND.search(source) and "英镑" in translated:
        # Never infer mass from the subject alone. A truck can cost £1m too.
        if _mass_context(source, excerpt):
            if translated.count("英镑") != 1 or len(_POUND.findall(source)) != 1:
                return ""
            translated = translated.replace("英镑", "磅")
        elif not _STERLING.search(source + " " + excerpt) and re.search(
                r"\b(?:million|billion)[ -]pound\b", source, re.I):
            return ""  # Ambiguous headline without a price or weight clue.
    return translated


# Check the original Unicode, as NFKC folds the decoder's ⁇ marker to "??".
_MISSING_TOKEN = re.compile(r"⁇|�|<unk>|\[unk\]", re.I)
_NBA_LABELS = {
    "Warriors": "勇士", "Pelicans": "鹈鹕", "Celtics": "凯尔特人", "Sixers": "76人",
    "Wizards": "奇才", "Suns": "太阳", "Southwest": "西南赛区", "Draymond Green": "德雷蒙德·格林",
    "Curry": "库里", "Green": "格林", "Kerr": "科尔", "Davis": "戴维斯",
    "Butler": "巴特勒", "Moody": "穆迪", "Flagg": "弗拉格", "Klay": "克莱", "Eason": "伊森",
}
_NBA_LITERAL = {
    "Green": "绿色", "Curry": "咖喱", "Moody": "多愁善感", "Butler": "管家",
    "Wizards": "巫师", "Coward": "胆小", "Flagg": "旗帜",
}
_NBA_NOTES = re.compile(r"([A-Za-z ]{2,40}) Notes: ([A-Za-z.'’ -]+(?:, [A-Za-z.'’ -]+){1,14})")


def _nba_title(title: str, translated: str, article: dict) -> str:
    # A constrained list of names can be rendered without inferring a verb
    # or a team affiliation. Preserve unfamiliar names in the original script.
    notes = _NBA_NOTES.fullmatch(title)
    if notes and notes[1] in _NBA_LABELS:
        names = notes[2].split(", ")
        if sum(n in _NBA_LABELS for n in names) >= 2:
            return _NBA_LABELS[notes[1]] + "动态：" + "、".join(_NBA_LABELS.get(n, n) for n in names)
    # Free prose is ambiguous. Never replace colours, food or occupations
    # globally. Reject an apparent name loss only in a basketball context.
    if "NBA" in (article.get("source") or "") or re.search(r"\b(?:NBA|Draymond Green|Steph(?:en)? Curry)\b", title):
        for name, literal in _NBA_LITERAL.items():
            if (literal in translated and re.search(rf"\b{name}\b", title)
                    and name not in translated and _NBA_LABELS.get(name, name) not in translated):
                return ""
    return translated


def guard_translation(article: dict) -> None:
    title = article.get("title") or ""
    snippet = article.get("snippet") or ""
    candidate = article.get("title_zh") or ""
    if candidate and title in _CORRECTED_TITLES:
        article["title_zh"] = _CORRECTED_TITLES[title]
    elif candidate:
        translated = _nba_title(title, _localize_terms(title, candidate, snippet), article)
        # A translation ending mid-clause is an incomplete decoder output.
        # Limit the check to headlines. Feed excerpts can legitimately cut off.
        truncated = translated.rstrip().endswith((",", "，")) and not title.rstrip().endswith((",", "，"))
        unsafe = (not translated or truncated or _MISSING_TOKEN.search(translated) or _unsafe_comparison(title, translated)
                  or _unsafe_earnings_beat(title, translated)
                  or (not re.search(r"[一-鿿]", title) and not facts_preserved(title, translated, excerpt=snippet)))
        article["title_zh"] = "" if unsafe else translated
        if unsafe:
            # Translated fields may be retried by the local fallback. Leave the
            # flag in place across repeat validation until a title passes.
            if article.get("lang") == "en" or not translated or truncated or _MISSING_TOKEN.search(translated):
                article["translation_review"] = True
            if "snippet_zh" in article:
                article["snippet_zh"] = ""
            return
    if article.get("title_zh"):
        article.pop("translation_review", None)
    if (article.get("title_zh") or article.get("snippet_zh")) and snippet in _CORRECTED_SUMMARIES:
        article["snippet_zh"] = _CORRECTED_SUMMARIES[snippet]
    elif _MISSING_TOKEN.search(article.get("snippet_zh") or ""):
        article["snippet_zh"] = ""
    elif snippet and article.get("snippet_zh"):
        translated = _localize_terms(snippet, article["snippet_zh"])
        article["snippet_zh"] = translated if facts_preserved(snippet, translated) else ""


# Keep corrections tied to the complete original, allowing typography variants
# without treating every story on the same subject as an identical headline.
_TIKTOK_EN = "TikTok says it will appeal an EU fine of 13.7 billion yuan"
_CLAUDE_EN = ("Anthropic unveils Claude Conjectures, publishing hundreds of AI-generated "
              "biology hypotheses and offering $100 million for labs to test them")
_CLAUDE_UP_TO_EN = _CLAUDE_EN.replace("offering $100", "offering up to $100")
_DESIGN_EN = 'EU imposes hefty fine on TikTok over “addictive design”'
_CNA_EN = "Anthropic offers $100 million for scientists to test AI-generated biology hypotheses"
_CORE_EN = ("Bitcoin Core developers respond to criticism and explain that the post-quantum "
            "upgrade offers a migration option while retaining secp256k1")
_RATES_EN = ("Europe and Japan raise rates, Japan’s rate hits a 31-year high, "
             "the Nasdaq surges over 4% and Bitcoin drops below $45,000 again")
_GAME_EN = ("Drunken Goddess Reflux surpasses 3 million copies sold, "
            "developer says no paid DLC planned")
_STEAM_EN = ("Drunken Goddess Reflux tops 3 million sales on Steam, "
             "developer WHO YOU leaves open the possibility of free updates")
_GROK_EN = "Grok Build adds virtual Macs for cloud agents and Android emulators on Linux"
_RATTLE_EN = "Ten times faster than Rust! Anthropic open-sources its compiled language Rattle"
_EXACT_EN = {
    "美国军袭伊朗推升油价！纽约原油涨超 8% 报 87.3 美元，布兰特站上 95 美元":
        "Oil rises after US strikes on Iran, with New York crude up over 8% at $87.3 and Brent above $95",
    "SOL 突破 60 美元，24 小时跌幅 0.31%":
        "SOL moves above $60, down 0.31% over 24 hours",
    "美股三大指数集体下跌，纳指日内跌幅达1.11%":
        "All three major US stock indexes fall as the Nasdaq drops 1.11% intraday",
    "四连涨强势收官！美元2026年涨超9%，创2015年来最强年度表现":
        "Dollar ends on four straight gains, up over 9% in 2026 for its strongest year since 2015",
    "前十个月台湾对美出口超过中国，美对台逆差突破1980亿美元":
        "Taiwan’s exports to the US surpass China’s in the first ten months as the US deficit with Taiwan tops $198 billion",
    "宁夏出台专项资金办法 民企项目最高贴息1500万元":
        "Ningxia announces interest subsidies of up to 15 million yuan for private-sector projects",
    "17家券商前10月增资744亿元 历年同期新高":
        "17 brokerages boost capital by 74.4 billion yuan in the first ten months, a record for the period",
    "银行持债超116万亿元，低利率下的再投资难题":
        "Banks hold more than 116 trillion yuan in bonds and face reinvestment challenges as rates stay low",
    "“十五五”陕西力争省属企业资产总额达4万亿元":
        "Shaanxi targets 4 trillion yuan in total assets for provincial enterprises under the 15th Five-Year Plan",
    "3大境外金融中心前10月赚近30亿美元 OBU成撑场主力":
        "OBUs lead earnings as 3 offshore financial centers make nearly $3 billion in the first 10 months",
    "固态电池“独角兽”卫蓝新能源完成约 20 亿元 Pre-IPO 轮融资":
        "Solid-state battery unicorn WeLion raises about 2 billion yuan in pre-IPO funding",
    "首尔：2026年朝鲜窃取了价值69亿美元的虚拟资产":
        "Seoul says North Korea stole $6.9 billion in virtual assets in 2026",
    "莫德纳专利官司胜诉、涨幅冠标普 500 今年飙 751%":
        "Moderna wins patent case and leads S&P 500 gainers, up 751% this year",
    "2027汽车国补全解读！最高补2万元，第一次买车也能享受":
        "First-time buyers also qualify for 2027 national car subsidies of up to 20,000 yuan",
    "2602 万元罚单落地：“宝付支付”因违规开立支付账户等原因被罚没":
        "Baofu Payment hit with 26.02 million yuan in fines and forfeitures for improper account opening and other violations",
    "5 年“充电自燃”14 次：独居男敲诈 9 家网店获利 4.6 万元被判刑":
        "Man sentenced for extorting 46,000 yuan from 9 online shops by claiming 14 charging fires in 5 years",
    "今年投资超7亿元！汤臣倍健，悄悄变身AI圈“隐形金主”":
        "BYHEALTH emerges as a quiet AI backer as its investments top 700 million yuan this year",
    "23.5亿元落子内蒙古，中国中煤织起煤、路、电、新能源一体化棋局。":
        "China Coal invests 2.35 billion yuan in Inner Mongolia to integrate coal, transport, power and new energy",
    "比亚迪 2026 年销量破 460 万夺冠，王传福新年向经销商发近 10 亿元红包":
        "BYD leads 2026 sales with over 4.6 million vehicles as Wang Chuanfu gives dealers nearly 1 billion yuan in New Year gifts",
    "湖北一男子将房屋一房多租骗取11.94万元以投资虚拟货币，获刑1年8个月":
        "Hubei man gets 1 year and 8 months for a 119,400 yuan rental scam to fund crypto investments",
    "10亿元砸下在华工厂后，三养为什么还卖“临期酱”？":
        "Why does Samyang still sell sauce nearing expiry after investing 1 billion yuan in a factory in China?",
    "过去24小时全网合约爆仓1.13亿美元，多空双爆":
        "Long and short positions liquidated as contract liquidations total $113 million in 24 hours",
    "Lookonchain 周报：稳定币市值增加 2451 万美元，DEX 现货交易量下降":
        "Lookonchain weekly reports stablecoin market cap rose by $24.51 million while DEX spot volume fell",
    "实测微信云备份：128GB iPhone 有救了？ | 附微信瘦身指南":
        "Can WeChat cloud backup help a 128GB iPhone? Hands-on test and tips to free up space",
    "快讯／詹皇回归砍“42岁大三元” 七六人4星轰101分赏公鹿13连败":
        "James returns with a triple-double at 42 as four 76ers stars score 101 to hand Bucks 13th straight loss",
}
_REVIEWED_EN = {
    "独立游戏酒鬼女神的酒诡销量突破300万开发者称没有发布付费dlc的计划": _GAME_EN,
    "酒鬼女神的酒诡steam全球销量突破300万开发者whoyou不排除免费更新方向": _STEAM_EN,
    "助力开发者grokbuild云端智能体添加macos虚拟机linux则支持安卓模拟器": _GROK_EN,
    "比rust快十倍anthropic开源自家编译编程语言rattle": _RATTLE_EN,
    "比特币内核开发者发文回应争议后量子升级目标并非淘汰secp256k1而是提供迁移选项": _CORE_EN,
    "欧日接力升息日本利率创31年新高那指狂飙逾4%比特币再失守4.5万美元": _RATES_EN,
    "anthropic提出ai生物学假说砸1亿美元邀科学家验证": _CNA_EN,
    "anthropic推claudeconjectures公开数百个ai生物学猜想启动最高1亿美元补助实验室验证": _CLAUDE_UP_TO_EN,
    "成瘾性设计欧盟对tiktok处以天价罚款": _DESIGN_EN,
    "tiktok被欧盟罚款137亿元回应将上诉": _TIKTOK_EN,
    "anthropic推出claudeconjectures公开数百个ai生物学猜想设1亿美元巨资邀实验室验证": _CLAUDE_EN,
}
_TRADITIONAL = str.maketrans("歐罰億應將訴開個學設鉅資實驗證萬幣圓漲營潤增長啟動補對癮設計處價",
                             "欧罚亿应将诉开个学设巨资实验证万币圆涨营润增长启动补对瘾设计处价")


def reviewed_english(original: str) -> str | None:
    if original in _EXACT_EN:
        return _EXACT_EN[original]
    original = unicodedata.normalize("NFKC", original)
    key = re.sub(r"""[\s，。！!,:：、“”「」『』"'《》]+""", "", original.translate(_TRADITIONAL).lower())
    return _REVIEWED_EN.get(key)


# Old public HTML carries translated strings but no source payload. Only patch
# exact, reviewed text, and only in issues containing the affected articles.
EDITION_ERRATA = {
    "2026-12-27": {
        "勇士笔记:咖哩，绿，克，达维斯": "勇士动态：库里、格林、科尔、戴维斯",
    },
    "2026-12-28": {
        "为何在日本最繁忙的火车站，":
            _CORRECTED_TITLES["Why Adorable Self-Driving Trash Cans Have Been Unleashed In Japan’s Busiest Train Station"],
    },
    "2026-12-29": {
        "马华人快速突破已经平静下来，":
            _CORRECTED_TITLES["The Mavericks’ fast break has gone quiet — they’re winning anyway"],
    },
    "2026-12-30": {
        "德雷蒙德绿色笔记:六人，阴性，⁇，勇士": "德雷蒙德·格林动态：76人、凯尔特人、鹈鹕、勇士",
        "西南注:旗，klay，胆小，⁇，eason.": "西南赛区动态：弗拉格、克莱、Coward、鹈鹕、伊森",
        "锥形台球中正方形的正方形 ⁇ 的密度": _CORRECTED_TITLES["Density of positive metric entropy in convex billiards"],
    },
    "2026-12-31": {
        "如果被巫师买断，太阳对 Draymond 绿色不感兴趣":
            _CORRECTED_TITLES["Suns Not Interested In Draymond Green If Bought Out By Wizards"],
        "实验发现太阳中微子吸收在 ⁇ 上的第一个证据":
            _CORRECTED_TITLES["Experiment finds first evidence of solar neutrino absorption on argon"],
    },
    "2027-01-01": {
        "实验发现太阳中微子吸收的第一证据":
            _CORRECTED_TITLES["Experiment finds first evidence of solar neutrino absorption on argon"],
    },
    "2027-01-02": {
        "史蒂芬·库里，史蒂夫·克尔分享了对战士德雷蒙德绿色贸易的情感反应":
            _CORRECTED_TITLES["Stephen Curry, Steve Kerr share emotional reactions to Warriors’ Draymond Green trade"],
        "勇士们的笔记: 绿色，咖喱，克罗尔，达维斯，管家，多愁善感": "勇士动态：格林、库里、科尔、戴维斯、巴特勒、穆迪",
        "巫师们不会买出 Draymond 绿色": _CORRECTED_TITLES["Wizards Not Expected To Buy Out Draymond Green"],
        "实验发现太阳中微子吸收在 ⁇ 上的第一个证据":
            _CORRECTED_TITLES["Experiment finds first evidence of solar neutrino absorption on argon"],
    },
    "2026-12-21": {
        ('Indie game "Touhou Mystia\'s Izakaya" surpasses 3 million in sales, '
         'developer says no paid DLC planned'): _GAME_EN,
        ('Steam\'s global sales out of 3 million, and the developer WHO YOU doesn\'t rule out '
         '"free renewal"'): _STEAM_EN,
        ('Indie hit "Touhou Mystia\'s Izakaya" crosses 3 million global sales with no paid DLC plans, '
         'highlighting the strong market appeal of complete narrative content.'): _GAME_EN,
        "Helper developer: Grok Build Cloudside AI add macOS virtual machine Linux supports Android emulator": _GROK_EN,
        "Ten times faster than Rust! Anthropic from a home-produced programming language, Rattle": _RATTLE_EN,
    },
    "2026-12-20": {
        ("Bitcoin nuclear developers sent a response to the dispute: the goal of a later quantum "
         "upgrade is not to phase out secp256k1, but to provide options for migration"): _CORE_EN,
        ("The O-I-I-I-I-I-I-I-I-I-I-I... Japan's interest rate is high at 31, "
         "and that means 4%. Bitcoin lost $45,000."): _RATES_EN,
    },
    "2026-12-18": {
        "“Accessive design”: the EU fined TikTok daily.": _DESIGN_EN,
        "TikTok was fined $13.7 billion by the European Union in response to an appeal.": _TIKTOK_EN,
    },
    "2026-12-19": {
        "Anthropic proposed the AI Biology Hypothesis.": _CNA_EN,
        'Anthropic pushes "Claude Projects": Opens hundreds of AI bioconceptions and activates up to $100 subsidized lab validation!': _CLAUDE_UP_TO_EN,
    },
}


def correct_edition_html(page: str, day: str) -> str:
    for old, corrected in EDITION_ERRATA.get(day, {}).items():
        # Titles containing quotes are JSON-escaped inside structured metadata.
        page = page.replace(json.dumps(old, ensure_ascii=False),
                            json.dumps(corrected, ensure_ascii=False).replace("<", "\\u003c"))
        page = page.replace(escape(old), escape(corrected)).replace(old, escape(corrected))
    return page


# Match explicit units in each publisher's own text. Do not compare dollar
# amounts across publications or do implicit currency conversions.
_NUMBER = r"(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)(?:\.[0-9]+)?"
_SCALE = r"(?:万亿|亿|万|千|billion|million|trillion|thousand|bn|mn|[kmbt](?![a-z]))"
_CURRENCIES = {
    "USD": ("us$", "usd", "$", "美元", "美金", "us dollars", "dollars", "dollar"),
    "CNY": ("人民币", "元人民币", "元", "cny", "rmb", "yuan", "renminbi"),
    "HKD": ("港元", "港币", "hk$", "hkd", "hong kong dollars"),
    "TWD": ("新台币", "新台币元", "nt$", "twd", "taiwan dollars"),
    "EUR": ("欧元", "€", "eur", "euros", "euro"),
    "GBP": ("英镑", "£", "gbp", "pounds"),
    "JPY": ("日元", "日圆", "日币", "jpy", "yen"),
}
_CODES = {alias: code for code, aliases in _CURRENCIES.items() for alias in aliases}
_CURRENCY = "(?:" + "|".join(map(re.escape, sorted(_CODES, key=len, reverse=True))) + ")"
_MONEY = re.compile(
    rf"(?<![a-z$0-9])(?P<pre>{_CURRENCY})\s*(?P<num>{_NUMBER})\s*(?P<scale>{_SCALE})?"
    rf"|(?<![0-9.,])(?P<amount>{_NUMBER})\s*(?P<unit>{_SCALE})?\s*(?P<post>{_CURRENCY})(?!(?<=[a-z])[a-z])"
)
_POWERS = {unit: power for power, units in [
    (3, ("千", "thousand", "k")), (4, ("万",)), (6, ("million", "mn", "m")),
    (8, ("亿",)), (9, ("billion", "b", "bn")), (12, ("trillion", "t", "万亿"))
] for unit in units}
_RATE = re.compile(rf"({_NUMBER})\s*(%|percent(?:age)?\s+points?|per\s*cent\b|个百分点)")
_UP = re.compile(
    r"收高|收涨|上涨|涨(?=近|超|逾|\s*\d)|上升|增长|攀升|跃升|大涨|暴涨|涨幅|(?<!\d)\+\d[\d.]*%"
    r"|\b(?:up(?! to\b)|jumps?|jumped|gains?|gained|rises?|rose|surges?|surged|grew|grows?|increases?|increased)\b"
)
_DOWN = re.compile(
    r"收低|收跌|下跌|跌(?=近|超|逾|\s*\d)|下降|下滑|减少|大跌|暴跌|跌幅|(?<!\d)[−-]\d[\d.]*%"
    r"|\b(?:down|fell|falls?|drops?|dropped|declined?|declines|plunges?|plunged|decreased?)\b"
)
_FINANCIAL = re.compile(r"营收|利润|收入|股价|股市|股指|\b(?:shares?|earnings|revenues?|profits?|stocks?)\b")
# Check only an explicit substitution of one variant for another, not an
# abbreviation or omitted product name (and not a story mentioning both).
_DISTINCT_NAMES = (
    ("claude conjectures", "claude projects"), ("openai", "openrouter"),
    ("deepseek", "deepmind"), ("gemini", "gemma"),
)


_POUND_VALUE = re.compile(
    rf"(?<![0-9.,])({_NUMBER})\s*({_SCALE})?[ -]*(lbs?\b|pounds?\b|磅)"
)


def _weights(text: str, excerpt: str = "") -> set[Decimal]:
    return {Decimal(value.replace(",", "")) * 10 ** _POWERS.get(scale, 0)
            for value, scale, unit in _POUND_VALUE.findall(text)
            if not unit.startswith("pound") or _mass_context(text, excerpt)}


def _amounts(text: str, excerpt: str = "") -> set:
    result = set()
    for match in _MONEY.finditer(text):
        currency = match["pre"] or match["post"]
        # In "美元2026年涨超9%", 2026 is a calendar year, not a dollar amount.
        if (match["pre"] and not match["scale"] and re.fullmatch(r"(?:19|20)[0-9]{2}", match["num"])
                and text[match.end():].lstrip().startswith("年")):
            continue
        if currency == "pounds" and _mass_context(text, excerpt):
            continue
        # '元' alone also occurs in Taiwan quotes, and in non-monetary
        # expressions like '三维元宇宙'. Only infer yuan with a large unit.
        scale = match["scale"] or match["unit"]
        if currency == "元" and (not scale or "台股" in text or text[match.end():].startswith("宇宙")):
            continue
        amount = Decimal((match["num"] or match["amount"]).replace(",", ""))
        factor = 10 ** _POWERS.get(scale, 0)
        result.add((_CODES[currency], amount * factor))
        if match["post"]:
            # An explicit unit at the end can apply to both endpoints.
            prior = re.search(rf"({_NUMBER})\s*(?:至|到|–|-)\s*$", text[:match.start()])
            if prior:
                result.add((_CODES[currency], Decimal(prior[1].replace(",", "")) * factor))
    return result


def _rates(text: str) -> set:
    return {(Decimal(n.replace(",", "")), u.endswith("点") or "point" in u)
            for n, u in _RATE.findall(text)}


def shared_figures(first: str, second: str, en: bool) -> list[str]:
    """Exact values only, preserving both the currency and the type of rate."""
    a, b = (unicodedata.normalize("NFKC", t).lower().translate(_TRADITIONAL) for t in (first, second))
    values = [f"{code} {value.normalize():,f}" for code, value in sorted(_amounts(a) & _amounts(b))]
    for value, points in sorted(_rates(a) & _rates(b)):
        unit = (" percentage points" if en else " 个百分点") if points else "%"
        values.append(format(value.normalize(), "f") + unit)
    return values


def _direction(text: str) -> int:
    return int(bool(_UP.search(text))) - int(bool(_DOWN.search(text)))


# Degenerate decoder loops can preserve every digit in an otherwise broken
# translation. Reject the output, not the source headline or its URL.
_LOOP = re.compile(
    r"([a-z]{1,20})(?:[ \-.,/—]+\1){4,}(?![a-z])"
    r"|([一-鿿]{1,12})\2{4,}|([a-z]{2,14})\3{4,}|\ufffd|<unk>"
)
_QUARTER = re.compile(r"(?<![a-z])q([1-4])(?!\d)|第?([一二三四1-4])季(?:度)?")


def _quarters(text: str) -> set[str]:
    return {(en or zh).translate(str.maketrans("一二三四", "1234")) for en, zh in _QUARTER.findall(text)}


def facts_preserved(source: str, translated: str, *, excerpt: str = "") -> bool:
    """Reject explicit conflicts. Avoid guessing the meaning of ambiguous units."""
    if _MISSING_TOKEN.search(translated):
        return False
    src, dst = (unicodedata.normalize("NFKC", t).lower().translate(_TRADITIONAL)
                for t in (source, translated))
    if not dst.strip() or _LOOP.search(dst):
        return False
    if "销量" in src and re.search(r"销量(?:突破|破|超过|跃升)", src) and re.search(r"\b(?:lost|slumped|fell|plunged)\b", dst):
        return False
    if "朝鲜" in src and "korea" in dst and not re.search(r"\bnorth korea|\bdprk\b", dst):
        return False
    if ("微信" in src and "micro-trust" in dst) or ("爆仓" in src and "contract hatch" in dst):
        return False
    if _QUARTER.search(src) and _QUARTER.search(dst) and _quarters(src) != _quarters(dst):
        return False
    if re.search(r"(?:bitcoin|比特币)\s*(?:core|[内內]核)", src) and re.search(
            r"(?:bitcoin|比特币)\s*(?:nuclear|核能|核武|核开发)", dst):
        return False
    if "酒鬼女神的酒诡" in src and "touhou mystia" in dst:
        return False
    for a, b in _DISTINCT_NAMES:
        if (int(a in src) - int(b in src)) * (int(a in dst) - int(b in dst)) < 0:
            return False
    if "将上诉" in src and re.search(r"in response to an appeal|following an appeal|has appealed", dst):
        return False
    weights = _weights(src, excerpt)
    if weights:
        other = _weights(dst)
        # Numbers written in words may appear as additional digits in Chinese
        # (e.g. "half a million pounds" → "50 万磅"). Compare known values only.
        if (other and not weights.issubset(other)) or (not other and re.search("英镑|英鎊|£|gbp", dst)):
            return False
    amounts = _amounts(src, excerpt)
    rates = _rates(src)
    if amounts and amounts != _amounts(dst):
        return False
    if rates and rates != _rates(dst):
        return False
    if (rates or amounts or _FINANCIAL.search(src)) and _direction(src) * _direction(dst) < 0:
        return False
    return True


def guard_report(report: dict) -> None:
    """Apply to live, cached or externally built reports before publishing."""
    source = report.get("title") or ""
    for field in ("snippet", "impact"):
        raw = report.get("snippet" if field == "snippet" else "impact_zh")
        localized = report.get(field + "_en")
        if raw and localized and not facts_preserved(raw, localized):
            report.pop(field + "_en", None)
    if report.get("lang") != "en" and re.search(r"[一-鿿]", source):
        # A Chinese source with Latin words can have a stale machine rewrite
        # from an earlier edition. Preserve the publisher's native title.
        if report.get("lang") == "zh" and "title_zh" in report:
            report["title_zh"] = ""
        approved = reviewed_english(source)
        if approved:
            report["title_en"] = approved
        elif report.get("title_en") and not facts_preserved(source, report["title_en"]):
            report.pop("title_en", None)
            report.pop("snippet_en", None)
    else:
        guard_translation(report)
