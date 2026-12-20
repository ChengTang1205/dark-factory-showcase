"""Per-source checks for localized headlines, monetary figures and percentages."""

import json
import re
from html import escape
import unicodedata
from decimal import Decimal

# Corrections are keyed by exact source text. A syndicated update with different
# wording or a different summary must be evaluated on its own merits.
_CORRECTED_TITLES = {
    "Value Stocks Are Outperforming High-Growth Firms by Widest Margin Since 2000":
        "价值股跑赢高成长股，领先幅度创 2000 年以来之最",
    "Value stocks outperform growth by widest margin since 2000 - WSJ":
        "《华尔街日报》称，价值股跑赢成长股，领先幅度创 2000 年以来之最",
}
_CORRECTED_SUMMARIES = {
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


def guard_translation(article: dict) -> None:
    title = article.get("title", "")
    if title in _CORRECTED_TITLES:
        article["title_zh"] = _CORRECTED_TITLES[title]
    elif article.get("title_zh") and (
        _unsafe_comparison(title, article["title_zh"]) or _unsafe_earnings_beat(title, article["title_zh"])
        or (not re.search(r"[一-鿿]", title) and not facts_preserved(title, article["title_zh"]))
    ):
        # Existing readers fall back to the original when no translation is supplied.
        article["title_zh"] = ""
        if "snippet_zh" in article:
            article["snippet_zh"] = ""
    snippet = article.get("snippet")
    if snippet in _CORRECTED_SUMMARIES:
        article["snippet_zh"] = _CORRECTED_SUMMARIES[snippet]
    elif snippet and article.get("snippet_zh") and not facts_preserved(snippet, article["snippet_zh"]):
        article["snippet_zh"] = ""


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
    original = unicodedata.normalize("NFKC", original)
    key = re.sub(r"""[\s，。！!,:：、“”「」『』"'《》]+""", "", original.translate(_TRADITIONAL).lower())
    return _REVIEWED_EN.get(key)


# Old public HTML carries translated strings but no source payload. Only patch
# exact, reviewed text, and only in issues containing the affected articles.
EDITION_ERRATA = {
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


def _amounts(text: str) -> set:
    result = set()
    for match in _MONEY.finditer(text):
        currency = match["pre"] or match["post"]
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


def facts_preserved(source: str, translated: str) -> bool:
    """Reject explicit conflicts. Avoid guessing the meaning of ambiguous units."""
    src, dst = (unicodedata.normalize("NFKC", t).lower().translate(_TRADITIONAL)
                for t in (source, translated))
    if not dst.strip() or _LOOP.search(dst):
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
    amounts = _amounts(src)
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
    if re.search(r"[一-鿿]", source):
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
