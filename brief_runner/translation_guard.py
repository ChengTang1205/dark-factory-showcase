"""Conservative checks for direct comparisons between value and growth stocks."""

import re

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
    ):
        # Existing readers fall back to the original when no translation is supplied.
        article["title_zh"] = ""
        if "snippet_zh" in article:
            article["snippet_zh"] = ""
    snippet = article.get("snippet")
    if snippet in _CORRECTED_SUMMARIES:
        article["snippet_zh"] = _CORRECTED_SUMMARIES[snippet]
