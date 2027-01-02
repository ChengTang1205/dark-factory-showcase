"""Build bilingual coverage pages from an already ranked and translated edition."""

from __future__ import annotations

import hashlib
import html
import json
import re
import textwrap
import unicodedata
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from email.utils import format_datetime
from pathlib import Path
from urllib.parse import quote, urlencode, urlsplit

if __package__:
    from .news_dedup_engine import action_conflict
    from .publisher_stats import publisher_key
    from .brief_og import _FastCanvas
    from .translation_guard import EDITION_ERRATA, correct_edition_html, guard_report, shared_figures
    from .translation_guard import _MONEY, _RATE, _TRADITIONAL
    from .en_labels import english_source
    from .headline_evidence import focus, window_comparison
else:
    from news_dedup_engine import action_conflict
    from publisher_stats import publisher_key
    from brief_og import _FastCanvas
    from translation_guard import EDITION_ERRATA, correct_edition_html, guard_report, shared_figures
    from translation_guard import _MONEY, _RATE, _TRADITIONAL
    from en_labels import english_source
    from headline_evidence import focus, window_comparison


STORY_INDEX = "stories/_index.json"
_PATH = re.compile(r"stories/([0-9]{4}-[0-9]{2}-[0-9]{2})/[A-Za-z0-9_-]{1,96}/")
_HAN = re.compile(r"[\u3400-\u9fff\uf900-\ufaff\U00020000-\U000323af]")
_HKT = timezone(timedelta(hours=8))
_PER_DAY = 10
_FEED_TITLE = ("信号早报 · 每日中英文对读", "Signal Brief · Daily headline comparison")
esc = html.escape


def _url(value: str) -> str:
    if not isinstance(value, str) or re.search(r'[\s\x00-\x1f\x7f\\<>"\x27]', value):
        return ""
    try:
        parsed = urlsplit(value)
        if (parsed.scheme in {"https", "http"} and parsed.hostname
                and parsed.username is None and parsed.port != 0):
            return value
    except ValueError:
        pass
    return ""


def _text(en: bool, *options: str) -> str:
    for value in options:
        text = " ".join(str(value or "").split())
        if text and bool(_HAN.search(text)) != en and (not en or re.search("[a-zA-Z]", text)):
            return text
    return ""


def _title(report: dict, en: bool) -> str:
    return (_text(True, report.get("title"), report.get("title_en")) if en
            else _text(False, report.get("title_zh"), report.get("title")))


def _name(report: dict, en: bool) -> str:
    if not en:
        return report["source"]
    return _text(True, report.get("source_en")) or english_source(report["source"], report["url"])


def _time(report: dict) -> datetime | None:
    try:
        ts = float(report.get("published_ts", 0))
        return datetime.fromtimestamp(ts, _HKT) if ts > 0 else None
    except (ValueError, TypeError, OverflowError, OSError):
        return None


def _reports(event: dict, *, legacy: bool = False) -> list[dict]:
    """One clickable article per publisher (raw labels for old manifest validation). Do not rely on an aggregate 'count'."""
    seen_sources, seen_links = set(), set()
    items = []
    for report in [event, *(event.get("others") or [])]:
        if not isinstance(report, dict) or not _url(report.get("url")) or not report.get("title"):
            continue
        if not isinstance(report.get("source"), str) or not isinstance(report["title"], str):
            continue
        label = report["source"].strip().casefold()
        if label and not legacy:
            label = publisher_key(report["source"]).casefold()
        url = report["url"].partition("#")[0]
        if not label or label in seen_sources or url in seen_links:
            continue
        seen_sources.add(label)
        seen_links.add(url)
        items.append(report)
    return items


def _fingerprint(url: str) -> str:
    return hashlib.sha256(url.partition("#")[0].encode()).hexdigest()[:24]


def _daily_pair(reports: list[dict], languages: dict) -> list[dict]:
    """Use only original titles from this group. Translations help rank, never qualify."""
    pair = []
    for en, lang in [(False, "zh"), (True, "en")]:
        best = None
        for report in reports:
            title = _text(en, report["title"])
            declared = (report.get("lang"), languages.get(report["source"]))
            if not title or any(value and str(value).split("-")[0].lower() != lang for value in declared):
                continue
            if (re.search(r"[\u3040-\u30ff\uac00-\ud7af]", title)
                    or not (re.search("[a-zA-Z]{2}", title) if en else len(_HAN.findall(title)) >= 2)):
                continue
            translated = _title(report, not en)
            if best is None or translated:
                best = {"source": report["source"], "source_en": _name(report, True),
                        "url": report["url"], "title": title,
                        "title_zh" if en else "title_en": translated}
            if translated:
                break
        if not best:
            return []
        pair.append(best)
    return pair


# Only name upstream outlets in explicit attributions in *original* text.
# Unknown names, links and shared wording are not evidence of syndication.
_OUTLETS = {
    "路透社": "Reuters", "路透": "Reuters", "彭博社": "Bloomberg", "彭博": "Bloomberg",
    "美联社": "Associated Press", "新华社": "Xinhua", "法新社": "AFP",
    "纽约时报": "The New York Times", "英国金融时报": "Financial Times",
    "华尔街日报": "The Wall Street Journal", "中央社": "CNA",
}
_ALIASES = {s.lower(): s for s in [
    *_OUTLETS, *_OUTLETS.values(), "CNBC", "BBC", "CNN", "TechCrunch", "Cointelegraph",
    "The Block", "Decrypt", "CoinDesk", "PANews", "TechFlow", "The Verge", "Nikkei", "Axios",
]}
_OUTLET_RX = "(?:" + "|".join(map(re.escape, sorted(_ALIASES, key=len, reverse=True))) + ")"
_CITATION = re.compile(
    rf"(?:据|據|援引|引述)\s*《?({_OUTLET_RX})》?\s*(?:报道|報導|報道|消息|快讯|報訊|称|稱)"
    rf"|\b(?:according to|as reported by|citing a report (?:from|by))\s+({_OUTLET_RX})\b",
    re.I,
)


def _upstream(report: dict, en: bool) -> str:
    snippet = str(report.get("snippet") or "")
    match = _CITATION.search(report["title"] + "\n" + snippet)
    if not match or re.search(r"(?:并非|不是|并未|没有|未|not\s+|never\s+)$",
                              match.string[:match.start()], re.I):
        return ""
    name = _ALIASES[(match[1] or match[2]).lower()]
    english = _OUTLETS.get(name, name)
    if any(publisher_key(label).casefold() == publisher_key(english).casefold() for label in
           (report["source"], _name(report, True))):
        return ""
    return english if en else name


# Use noun phrases for shared mentions. A shared amount or name does not
# imply agreement on direction, causation, timing or independent confirmation.
_TOPICS = (
    ("芯片转运", "chip transshipment", r"[转轉][运運].{0,10}(?:芯片|晶片)|(?:芯片|晶片)[转轉][运運]|\btrans-?ship(?:ping|ment) of .{0,18}chips?\b"),
    ("起诉先后", "who brought charges first", r"(?:首[个個]|率先).{0,8}(?:起[诉訴]|提控)|\bfirst (?:country |nation )?to (?:charge|prosecute|bring charges|file charges)\b"),
    ("全年变化", "full-year change", r"全年.{0,6}(?:[涨漲跌增减減降挫]|下滑)|\b(?:annual|full[ -]year) (?:change|gain|decline|drop|fall|rise|growth)\b"),
    ("两款模型", "two models", r"[两兩]款.{0,18}模型|\btwo (?:[\w.-]+ ){0,3}models\b"),
    ("股价变化", "share price moves", r"股[价價].{0,4}[涨漲跌挫升]|\b(?:stocks?|shares|share price) (?:fall|rise|jump|drop|slide|tumble)s?\b"),
    # "Buy chips" and "acquire a player" do not establish an M&A transaction.
    # Require an explicit corporate target or deal term in the original title.
    ("收购", "acquisition",
     r"收[购購](?:要[约約]|交易|[计計][划劃]|案|[^，。！？、]{0,18}(?:公司|股[权權]|股份|控股[权權])(?!的))"
     r"|\b(?:takeover (?:bid|offer|deal)|acquisition (?:deal|offer)|"
     r"(?:acquir(?:es?|ed|ing)|acquisition of|to buy|buys?) (?:(?:a|the|an|its) )?(?:[0-9.]+% )?"
     r"(?:(?:controlling|majority|minority|tech|software|chip|ai) ){0,2}"
     r"(?:company|firm|start-?up|stake in|subsidiary|chipmaker|ownership of|"
     r"(?:(?!(?:from|for|of|in|via|by|through|at|to) )(?-i:[A-Z][\w.-]*) ){1,3}"
     r"(?:corp(?:oration)?|inc|ltd|llc)))\b(?!['’]s\b)"),
    ("预训练", "pretraining", r"[预預][训訓][练練]|\bpre-?train(?:ing|ed)?\b"),
    ("香港", "Hong Kong", r"香港|\bHong Kong\b"),
    ("暂停提现", "withdrawal suspension", r"(?:暂停|暫停)提[币幣現现]|\b(?:halt|suspend) withdrawals?\b"),
    ("以太坊", "Ethereum", r"以太[坊幣币]|\b(?:ETH|Ethereum)\b"),
    ("芯片出口", "chip exports", r"(?:芯片|晶片)出口|\bchip exports?\b"),
    ("贷款", "loans", r"[貸贷]款|\bloans?\b"),
    ("融资", "financing", r"融[資资]|\bfinancing\b"),
    ("财报", "earnings", r"[财財][报報]|\bearnings\b"),
    ("韩元", "Korean won", r"[韩韓]元|\b(?:Korean )?won stablecoin"),
    ("系统性风险", "systemic risk", r"系[统統]性[风風][险險]|\bsystemic risks?\b"),
    ("安全措施", "safeguards", r"安全措施|\bsafeguards?\b"),
    ("加密经纪商", "crypto brokers", r"加密(?:[货貨][币幣])?[经經][纪紀]商|\bcrypto brokers?\b"),
    ("内部研究模型", "internal research models", r"[内內]部研究模型|\binternal research models?\b"),
    ("虚拟 Mac", "virtual Mac", r"(?:虚拟|虛擬)\s*Mac|\bvirtual Macs?\b"),
    ("法国议会", "French Parliament", r"法[国國][议議][会會]|\bFrench Parliament\b"),
    ("预算案", "budget", r"[预預]算案|\bbudget\b"),
    ("比特币", "Bitcoin", r"比特[币幣]|\b(?:bitcoin|btc)\b"),
    ("量子", "quantum", r"量子|\bquantum\b"),
    ("稳定币", "stablecoin", r"[稳穩]定[币幣]|\bstablecoins?\b"),
    ("币安", "Binance", r"[币幣]安|\bbinance\b"),
    ("永续合约", "perpetuals", r"永[续續]合[约約]|\bperpetuals?\b"),
    ("黄金", "gold", r"[黄黃]金|\bgold\b"),
    ("白银", "silver", r"白[银銀]|\bsilver\b"),
    ("日本", "Japan", r"日本|\bJapan\b"),
    ("利率", "interest rates", r"利率|升息|加息|降息|\binterest rates?\b"),
    ("人工智能", "AI", r"人工智能|人工智慧|(?<![a-z0-9])ai(?![a-z0-9])|\bartificial intelligence\b"),
    ("英伟达", "NVIDIA", r"英[伟偉][达達]|[辉輝][达達]|\bnvidia\b"),
    ("美联储", "Federal Reserve", r"美[联聯][储儲]|\b(?:the Fed|Federal Reserve)\b"),
    ("营收", "revenue", r"[营營]收|\brevenues?\b"),
)
_TOPIC_RX = [(zh, en, re.compile(pattern, re.I)) for zh, en, pattern in _TOPICS]
_NAME_RX = re.compile(r"(?<![A-Za-z0-9])(?:[A-Z][A-Z0-9]{2,9}|[A-Z][A-Za-z0-9]{3,24})(?![A-Za-z0-9])")
_SKIP_NAMES = {"this", "what", "when", "that", "with", "after", "into", "will", "from",
               "amid", "week", "could", "more", "they", "here", "over", "report", "just",
               "today", "says", "first", "next", "some", "year", "under", "which", "have",
               "wall", "street", "than", "your", "about", "here", "these", "their", "where"}


_BUDGET = re.compile(
    r"^法[国國][议議][会會]\s*通[过過]\s*(20\d\d)\s*年(?:[国國]家)?[预預]算案"
    r"|^(?:The )?French Parliament pass(?:es|ed) (20\d\d) (?:national )?budget\b", re.I)


# Keep qualifiers attached to their own figure. Equal nominal amounts need
# not have the same meaning, e.g. "$1m" and "up to $1m".
_QUALIFIERS = (
    ("最高", "up to ", r"不超[过過]|最多|最高(?:可[达達])?|高[达達]|上限[为為]?|\b(?:up to|at most|as much as|no more than)"),
    ("至少", "at least ", r"至少|最低|不低[于於]|\b(?:at least|no less than)"),
    ("超过", "over ", r"超[过過]?|逾|多[于於]|\b(?:over|more than|exceeding)"),
    ("不足", "under ", r"不足|低[于於]|不到|少[于於]|\b(?:under|below|less than)"),
    ("接近", "nearly ", r"接近|近|\b(?:almost|nearly)"),
    ("约", "about ", r"大?[约約]|[约約][为為]|大概|\b(?:about|around|roughly|approximately)"),
)
_PREFIX = re.compile("(?:" + "|".join(f"({rx})" for _, _, rx in _QUALIFIERS) + r")\s*$", re.I)
_CURRENCY_NAMES = {"USD": "美元", "CNY": "元人民币", "HKD": "港元", "TWD": "新台币",
                   "EUR": "欧元", "GBP": "英镑", "JPY": "日元"}


def _mentions(title: str, en: bool) -> dict[tuple[str, str], str]:
    """Map qualified canonical figures to exact, unescaped spans of this title."""
    text = unicodedata.normalize("NFKC", title).lower().translate(_TRADITIONAL)
    if len(text) != len(title):
        return {}  # Normalization moved offsets. Avoid highlighting unrelated words.
    # Some wires abbreviate billion as bln. Keep the source offsets intact.
    text = re.sub(r"([bm])ln\b", r" \1n", text)
    valid = set(shared_figures(text, text, en))
    spans = {}
    for pattern in (_MONEY, _RATE):
        for match in pattern.finditer(text):
            values = shared_figures(match[0], match[0], en)
            if len(values) != 1 or values[0] not in valid:
                continue
            start = match.start()
            prefix = _PREFIX.search(text, max(0, start - 32), start)
            qualifier = ""
            if prefix:
                start = prefix.start()
                qualifier = _QUALIFIERS[prefix.lastindex - 1][int(en)]
            spans.setdefault((values[0], qualifier), title[start:match.end()].strip())
    return spans


def _short_figure(value: str, en: bool) -> str:
    code, _, amount = value.partition(" ")
    if code not in _CURRENCY_NAMES:
        return value
    number = Decimal(amount.replace(",", ""))
    scales = ([(12, " trillion"), (9, " billion"), (6, " million")] if en else
              [(12, "万亿"), (8, "亿"), (4, "万")])
    power, unit = next(((p, u) for p, u in scales if number >= 10 ** p), (0, ""))
    digits = format(number.scaleb(-power).normalize(), ",f")
    return f"{code} {digits}{unit}" if en else f"{digits}{unit}{_CURRENCY_NAMES[code]}"


def _common(reports: list[dict], en: bool) -> str:
    """Summarize what the first two original headlines explicitly mention."""
    a, b = (r["title"] for r in reports[:2])
    # A factual clause requires matching subject, action, object and year
    # in both originals. Otherwise show only mentions, without inferring agreement.
    matches = [_BUDGET.match(title) for title in (a, b)]
    if all(matches) and not re.search(r"[?？]", a + b):
        years = {m[1] or m[2] for m in matches}
        if len(years) == 1:
            year = years.pop()
            return (f"Both headlines report that the French Parliament passed the {year} budget."
                    if en else f"两篇标题都提到法国议会通过了 {year} 年预算案。")
    labels = [(eng if en else zh) for zh, eng, rx in _TOPIC_RX if rx.search(a) and rx.search(b)]
    names = set(_NAME_RX.findall(b))
    for name in _NAME_RX.findall(a):
        if name in names and name.lower() not in _SKIP_NAMES and name not in labels:
            # Skip loose title-case words unless one input is Chinese or the
            # shared orthography is a brand/acronym rather than sentence case.
            if _HAN.search(a + b) or name.isupper() or not name.istitle():
                labels.append(name)
    labels = list(dict.fromkeys(labels))[:4]
    if not labels:
        return ""
    if "以太坊" in labels or "Ethereum" in labels:
        labels = [name for name in labels if name != "ETH"]
    common = _mentions(a, en).keys() & _mentions(b, en).keys()
    labels.extend(prefix + (_short_figure(value, en) if prefix else value)
                  for value, prefix in sorted(common)[:2])
    return ("Both headlines mention " + ", ".join(labels) + "." if en else
            "两篇标题都提到" + "、".join(labels) + "。")


def _headline_details(first: str, second: str, en: bool) -> str:
    """Highlight terms in this title, without inferring omissions in the article."""
    terms = [(eng if en else zh) for zh, eng, rx in _TOPIC_RX if rx.search(first) and not rx.search(second)]
    if (detail := focus(first, en)) and detail != focus(second, en):
        terms.insert(0, detail)
    for term in ("Xcode", "iPhone", "Claude Opus", "Hashstone", "Waystone", "ET5 Touring"):
        pattern = r"(?<![a-z0-9])" + re.escape(term) + r"(?![a-z0-9])"
        if re.search(pattern, first, re.I) and not re.search(pattern, second, re.I):
            terms.append(term)
    # Compare exact money/rate mentions, including units, in original headlines.
    # This says nothing about whether the reports disagree or cover the same metric.
    other = _mentions(second, en)
    figures = [prefix + _short_figure(value, en) for value, prefix in _mentions(first, en)
               if (value, prefix) not in other]
    return (", " if en else "、").join((figures + terms)[:3])


def _contrast(rows: list[dict], en: bool) -> str:
    """Name only the headlines containing a cue. Never infer what the articles omit."""
    lines = []
    for row in rows[:2]:
        if detail := row.get("detail"):
            source = row["source"]
            lines.append(f"{source} also mentions {detail}" if en else f"{source} 的标题另提到{detail}")
    return "  /  ".join(lines)


def _comparison(reports: list[dict], pair: list[dict], en: bool) -> dict:
    # The daily pair stores titles only. Resolve back to the original links
    # before checking the feed excerpts for explicit credit.
    by_url = {r["url"]: r for r in reports if _title(r, en)}
    bilingual = bool(pair) and all(r["url"] in by_url for r in pair)
    selected = []
    if bilingual:
        selected = [by_url.pop(pair[index]["url"]) for index in (en, not en)]
    selected.extend(by_url.values())
    if len(selected) < 2:
        return {}
    rows = [
        {"source": _name(r, en), "url": r["url"], "title": _title(r, en),
         "translated": not _text(en, r["title"]), "cites": _upstream(r, en),
         "detail": _headline_details(r["title"], selected[1-i]["title"], en) if i < 2 else ""}
        for i, r in enumerate(selected[:3])
    ]
    originals = [_mentions(report["title"], en) for report in selected[:2]]
    for i, row in enumerate(rows[:2]):
        # A translated figure is eligible only if the original carried the
        # same currency, value and qualifier, and the other source did not.
        displayed = _mentions(row["title"], en)
        keys = [key for key in originals[i] if key not in originals[1-i]][:3]
        if keys:
            row["original_highlights"] = [originals[i][key] for key in keys]
            row["highlights"] = [displayed[key] for key in keys if key in displayed]
    # All three sources are attached to the story. Home previews may only show
    # the first two, so retain a two-headline cue as well.
    evidence = [{"source": row["source"], "title": r["title"]} for row, r in zip(rows, selected)]
    paired = window_comparison(evidence[:2], en) or _contrast(rows, en)
    return {"bilingual": bilingual, "common": _common(selected, en),
            "contrast": window_comparison(evidence, en) or paired,
            "pair_contrast": paired, "reports": rows}


# Cross-link updates only with a shared named subject AND a specific matching
# topic in the original headlines. The links never change membership or counts.
_UPDATE_TOPICS = [
    re.compile(pattern, re.I) for pattern in (
        r"\bweddings?\b|婚[礼禮]|[结結]婚",
        r"\bexperimental (?:ai )?model\b|[实實][验驗]性(?:AI|人工智[能慧])?模型",
        r"\b(?:chip|semiconductor) exports?\b|(?:芯片|晶片|半[导導]体)出口",
        r"\b(?:debt refinancing|loan terms|loan conditions)\b|再融[资資]|[贷貸]款(?:条件|條件)",
        r"\b(?:antitrust|anti-trust)\b|反[垄壟][断斷]",
        r"\bstablecoins?\b|[稳穩]定[币幣]",
        r"\bpre-?training\b|[预預][训訓][练練]",
        r"\b(?:data breach|data leak)\b|(?:数据|資料)(?:泄露|洩漏|外洩)",
    )
]
_UPDATE_NAME = re.compile(r"(?<![A-Za-z0-9])(?:[A-Z][a-z]+[A-Z][A-Za-z]+|[A-Z]{3,9})(?![A-Za-z0-9])")
_UPDATE_SKIP = {"USD", "CEO", "ETF", "IPO", "CFO", "CTO", "GPU", "CPU", "RSS", "API",
                "BTC", "ETH", "LIVE", "NBA", "NYSE", "SEC", "CFTC", "LLM", "FBI", "USA"}


def _index_updates(events: list[dict]) -> None:
    buckets = {}
    links = {}
    times = {}
    for event in events:
        if not isinstance(event, dict):
            continue
        event.pop("related_ids", None)
        eid, stamp = event.get("id"), event.get("published_ts")
        if not isinstance(eid, str) or not eid or not isinstance(stamp, (int, float)) or stamp <= 0:
            continue
        times[eid] = stamp
        for report in [event, *(event.get("others") or [])]:
            if not isinstance(report, dict) or not isinstance(report.get("title"), str):
                continue
            title = report["title"][:320]
            names = set(_UPDATE_NAME.findall(title)) - _UPDATE_SKIP
            names.update(term for term in ("英伟达", "苹果公司", "特斯拉", "谷歌", "美联储", "微软", "台积电") if term in title)
            for name in names:
                for index, pattern in enumerate(_UPDATE_TOPICS):
                    if pattern.search(title):
                        buckets.setdefault((name, index), set()).add(eid)
    for ids in buckets.values():
        if 2 <= len(ids) <= 8:
            for eid in ids:
                links.setdefault(eid, set()).update(
                    other for other in ids if other != eid and abs(times[eid] - times[other]) <= 48 * 3600)
    for event in events:
        if isinstance(event, dict) and isinstance(event.get("id"), str):
            peers = links.get(event["id"])
            if peers:
                event["related_ids"] = sorted(peers, key=lambda key: (-times[key], key))[:7]


def prepare_comparisons(payload: dict) -> None:
    """Build both versions only after all merges, using the current source links."""
    _index_updates(payload.get("events") or [])
    languages = {f["name"]: f.get("lang") for f in payload.get("feed_status") or []
                 if isinstance(f, dict) and isinstance(f.get("name"), str)}
    for event in payload.get("events") or []:
        if not isinstance(event, dict):
            continue
        for report in [event, *(event.get("others") or [])]:
            if isinstance(report, dict) and isinstance(report.get("title"), str):
                guard_report(report)
        reports = _reports(event) if event.get("others") else []
        pair = _daily_pair(reports, languages) if len(reports) >= 2 else []
        for en, lang in [(False, "zh"), (True, "en")]:
            event.pop("angles_" + lang, None)
            event.pop("comparison_" + lang, None)
            if len(reports) < 2:
                continue
            view = _comparison(reports, pair, en)
            if not view:
                continue
            event["comparison_" + lang] = view
            # Plain-text readers, RSS and the audio briefing get the same two
            # linked headlines, never a claim inferred from another article.
            lines = []
            for r in view["reports"][:2]:
                note = (" (translated)" if en else "（译文）") if r["translated"] else ""
                lines.append(f'{r["source"]}{note} “{r["title"]}”' if en else
                             f'{r["source"]}{note}《{r["title"]}》')
            event["angles_" + lang] = (" · " if en else "，").join(lines)


def _card(file: Path, day: str, title: str, reports: list[dict]) -> None:
    """Reuse the offline rasterizer's Latin alphabet for both preview images."""
    cv = _FastCanvas()
    blue, white, muted = (85, 202, 255), (241, 248, 255), (178, 198, 223)
    cv.fill_rect(64, 52, 8, 40, blue)
    cv.draw_text("SIGNAL BRIEF", 92, 54, 5, white)
    cv.draw_text(day, 890, 57, 4, muted)
    cv.fill_rect(64, 124, 1072, 2, (55, 83, 111))
    cv.draw_text(f"{len(reports)} SOURCES  /  PRESS REVIEW", 64, 167, 4, blue)
    ascii_title = unicodedata.normalize("NFKD", title).encode("ascii", "ignore").decode()
    lines = textwrap.wrap(ascii_title, width=29, max_lines=4, placeholder="...")
    for i, line in enumerate(lines):
        cv.draw_text(line, 64, 241 + i * 64, 6, white)
    media = "  /  ".join(_name(r, True) for r in reports[:3])
    cv.draw_text(textwrap.shorten(media, width=59, placeholder="..."), 64, 550, 3, muted, max_chars=59)
    cv.save_png(file)


def _overview_card(file: Path) -> None:
    """Give the permanent collection an evergreen preview independent of today's stories."""
    cv = _FastCanvas()
    cyan, white, muted = (85, 202, 255), (241, 248, 255), (178, 198, 223)
    cv.draw_text("SIGNAL BRIEF", 66, 64, 5, cyan)
    cv.draw_text("CHINESE / ENGLISH", 732, 70, 4, muted)
    cv.draw_text("COMPARE NEWS COVERAGE", 66, 160, 8, white)
    for i, heading in enumerate(("HEADLINES", "SOURCES", "TIMELINE")):
        x = 66 + 362 * i
        cv.fill_rect(x, 284, 342, 260, (28, 49, 84))
        cv.fill_rect(x, 284, 342, 6, cyan)
        cv.draw_text(heading, x + 24, 324, 4, white)
        for j, width in enumerate(((280, 242, 140), (148, 246, 206), (264, 192, 244))[i]):
            cv.fill_rect(x + 24, 400 + 36 * j, width, 10, muted)
    cv.save_png(file)


_STYLE = """
:root{color-scheme:light dark;--ink:#112036;--muted:#53627a;--line:#d9e1e9;--paper:#fff;--accent:#155489;--wash:#f2f6fa}
@media(prefers-color-scheme:dark){
  :root{--ink:#edf2fa;--muted:#adbed1;--line:#314158;--paper:#0e1727;--accent:#8ad3ff;--wash:#152337}
}
*{box-sizing:border-box}
body{max-width:920px;margin:auto;padding:0 20px 42px;background:var(--paper);color:var(--ink);
 font:16px/1.65 system-ui,"PingFang SC","Microsoft YaHei",sans-serif;overflow-wrap:anywhere}
a{color:var(--accent);text-decoration:none}
a:hover,a:focus-visible{text-decoration:underline;text-underline-offset:4px}
nav,footer,.actions{display:flex;align-items:center;gap:12px 20px;flex-wrap:wrap}
nav,footer{padding:18px 0;font-size:14px}
nav{border-bottom:2px solid var(--ink);margin-bottom:26px}
nav a:first-child{font-weight:850;font-size:19px;color:var(--ink);margin-right:auto}
footer{border-top:1px solid var(--line);margin-top:30px}
h1,h2,p{margin:0}
h1{max-width:42ch;font-size:clamp(26px,4vw,40px);letter-spacing:-.02em;line-height:1.27;margin:10px 0 18px}
h2{font-size:19px;margin:27px 0 9px}
small,time,.note{font-size:13px;color:var(--muted)}
time{font-variant-numeric:tabular-nums}
.kicker{color:var(--accent);font-weight:700;font-size:14px}
.editor{border-left:3px solid var(--accent);background:var(--wash);padding:14px 18px;margin:20px 0}
.editor p+p{margin-top:8px}
.editor strong{color:var(--accent);margin-right:10px}
.columns{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(240px,100%),1fr));gap:12px}
.columns a{display:flex;flex-direction:column;gap:12px;padding:15px;background:var(--wash);border-radius:10px}
.columns strong,.index strong{font-size:17px;color:var(--ink);line-height:1.46}
.columns span{font-size:14px;font-weight:700;margin-top:auto}
.list{list-style:none;padding:0;margin:0}
.list li{border-top:1px solid var(--line);padding:12px 0}
.list li a{display:grid;gap:3px}
.stamp{display:flex;flex-wrap:wrap;gap:6px 14px;align-items:baseline;font-size:14px;font-weight:650}
.stamp time{font-weight:400}
.list li a span:last-child{color:var(--ink)}
.actions{margin-top:22px;font-size:14px}
summary{cursor:pointer;color:var(--accent);font-size:14px;margin:10px 0}
button{background:var(--accent);color:var(--paper);font:inherit;font-weight:700;cursor:pointer;min-height:44px;
 border:0;border-radius:8px;padding:8px 16px}
.note{margin-top:10px}
"""


_SHARE = """
<script>
const share = document.getElementById("share");
share.addEventListener("click", async () => {
  const url = new URL(document.querySelector('link[rel="canonical"]').href);
  url.searchParams.set("utm_source", "story_share");
  try {
    await navigator.clipboard.writeText(url.href);
    share.textContent = share.dataset.done;
    window.sbPulse?.("brief_share", "story_url");
  } catch {
    window.prompt(share.textContent, url.href);
  }
});
</script>
"""


_STORY_ACTIONS = """
<script>
(() => {
  const copy = document.getElementById("copyDailyRss");
  const status = document.getElementById("rssStatus");
  document.getElementById("dailyRssFeed")?.addEventListener("click", () => window.sbPulse?.("tool_use", "daily_rss"));
  copy.addEventListener("click", async () => {
    const url = copy.dataset.url;
    status.textContent = "";
    try {
      await navigator.clipboard.writeText(url);
    } catch {
      status.textContent = copy.dataset.manual + " " + url;
      return;
    }
    status.textContent = copy.dataset.done;
    window.sbPulse?.("tool_use", "daily_rss_copy");
  });
  document.getElementById("followStory")?.addEventListener("click", () => {
    window.sbPulse?.("watch_updates", "story_follow_entry");
  });
})();
</script>
"""


_FOLLOW_CODE = Path(__file__).with_name("story_follow.js").read_text(encoding="utf-8")


def _story_tools(page: str, path: str, en: bool, reports: list[dict]) -> str:
    """Upgrade old static HTML in place without resolving a moving event ID."""
    if path in _UNRELATED or 'data-archive-note' in page or not _PATH.fullmatch(path):
        return page
    if 'id="followStory"' in page:
        script = '<script data-story-follow>\n' + _FOLLOW_CODE + '</script>'
        if '<script data-story-follow>' in page:
            page = re.sub(r'<script data-story-follow>.*?</script>', lambda _: script, page, flags=re.S)
        else:
            page = page.replace("</body>", script + "</body>", 1)
    if 'data-next-reading' in page:
        return page
    root = "../" * (path.count("/") + int(en))
    local = root + ("en/" if en else "")
    more = "More comparisons" if en else "继续对读"
    actions = [f'<a href="{local}stories/">{more} →</a>']
    # Only two public, exact originals may be passed to the browser-only lab.
    titles = [r.get("title", "") for r in reports[:2] if _url(r.get("url", ""))
              and f'href="{esc(r["url"])}"' in page]
    if (len(titles) == 2 and titles[0] != titles[1] and
            all(isinstance(t, str) and t.strip() and len(t) <= 200 and len(t.splitlines()) == 1
                and not re.search(r"[\x00-\x1f\x7f-\x9f\u2028-\u202e\u2066-\u2069]", t) for t in titles)):
        encoded = quote(json.dumps(titles, ensure_ascii=False, separators=(",", ":")), safe="")
        label = "Edit these headlines in the lab" if en else "用这两条原题试试分组"
        actions.append(f'<a href="{local}lab/play/?mode=own#pair={encoded}">{label} ↗</a>')
    bar = '<div class="actions" data-next-reading>' + "".join(actions) + "</div>"
    return page.replace("</ol>", "</ol>" + bar, 1)


def _story_actions(page: str, base: str, path: str, en: bool, event_id: str = "") -> str:
    """Enhance restored HTML too. A permanent slug is not necessarily the current event ID."""
    if ('id="followStory"' not in page and path not in _UNRELATED
            and isinstance(event_id, str) and re.fullmatch(r"[A-Za-z0-9_-]{1,96}", event_id)):
        _, day, slug, _ = path.split("/")
        query = urlencode(dict(event=event_id, edition=day, follow=1, lang="en" if en else "zh", story=slug))
        root = "../" * (path.count("/") + int(en))
        text = "Follow this story" if en else "追踪这件事"
        link = f'<a id="followStory" href="{root}?{esc(query)}"><strong>{text} →</strong></a>'
        page = page.replace('<div class="actions">', '<div class="actions">' + link, 1)
    if 'id="copyDailyRss"' in page:
        return page
    feed = "./daily.xml" if path == "stories/" else "../../daily.xml"
    label = "Daily comparison RSS" if en else "每日对读 RSS"
    tip = ("Paste the feed URL into your RSS reader for up to one comparison per day." if en else
           "粘贴到 RSS 阅读器，每天最多收到一组中英文对读。")
    module = f"""<section>
<div class="actions"><a id="dailyRssFeed" href="{feed}" type="application/rss+xml">{label}</a>
<button id="copyDailyRss" type="button" data-url="{esc(base)}/{'en/' if en else ''}stories/daily.xml"
 data-done="{'Feed URL copied' if en else '订阅地址已复制'}"
 data-manual="{'Copy this URL manually' if en else '请手动复制'}">{'Copy feed URL' if en else '复制订阅地址'}</button></div>
<p class="note" id="rssStatus" role="status">{tip}</p></section>"""
    if path == "stories/":
        page = page.replace("<!--daily-rss-->", module, 1)
    else:
        page = page.replace("</main>", module + "</main>", 1)
    return page.replace("</body>", _STORY_ACTIONS + "</body>", 1)


def _page(base: str, path: str, en: bool, title: str, desc: str, content: str,
          day: str = "", sources: tuple[str, ...] = ()) -> str:
    zh_url = f"{base}/{path}"
    en_url = f"{base}/en/{path}"
    canonical = en_url if en else zh_url
    locale = "en" if en else "zh-CN"
    root = "../" * (path.count("/") + int(en))
    home = root + ("en/live/" if en else "?lang=zh")
    follow = root + f"?lang={locale[:2]}&amp;cat=following#watchPanel"
    local = root + ("en/" if en else "")
    brand = "Signal Brief" if en else "信号早报"
    kind = ("Compare coverage" if en else "多源对读") if day else ""
    headline = " · ".join(filter(None, (title, kind, brand)))
    image = zh_url + ("card.png" if day else "overview.png")
    data = {
        "@context": "https://schema.org", "@type": "Article" if day else "CollectionPage",
        "headline": title, "description": desc, "url": canonical, "inLanguage": locale, "image": image,
        "publisher": {"@type": "Organization", "name": brand, "url": base + "/"},
    }
    if day:
        data.update(datePublished=day, citation=list(sources),
                    isPartOf={"@type": "CollectionPage", "url": base + ("/en/" if en else "/") + "stories/"})
    ld = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")
    return f"""<!doctype html>
<html lang="{locale}"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(headline)}</title><meta name="description" content="{esc(desc)}">
<link rel="canonical" href="{esc(canonical)}">
<link rel="alternate" hreflang="zh-CN" href="{esc(zh_url)}">
<link rel="alternate" hreflang="en" href="{esc(en_url)}">
<link rel="alternate" hreflang="x-default" href="{esc(zh_url)}">
<link rel="alternate" type="application/rss+xml" title="{_FEED_TITLE[en]}" href="{esc(base)}/{'en/' if en else ''}stories/daily.xml">
<meta property="og:url" content="{esc(canonical)}">
<meta property="og:type" content="{'article' if day else 'website'}">
<meta property="og:title" content="{esc(headline)}">
<meta property="og:description" content="{esc(desc)}">
<meta property="og:locale" content="{'en_US' if en else 'zh_CN'}">
<meta property="og:image" content="{esc(image)}">
<meta property="og:image:width" content="1200"><meta property="og:image:height" content="630">
<meta property="og:image:alt" content="{esc(title)}">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{esc(headline)}">
<meta name="twitter:description" content="{esc(desc)}">
<meta name="twitter:image" content="{esc(image)}">
<meta name="twitter:image:alt" content="{esc(title)}">
<script type="application/ld+json">{ld}</script>
<style>{_STYLE}</style></head><body>
<nav><a href="{home}">{brand}</a>
<a href="{local}stories/">{'Compare coverage' if en else '多源对读'}</a>
<a href="{root}{'' if en else 'en/'}{path}" hreflang="{'zh-CN' if en else 'en'}">{'中文' if en else 'EN'}</a></nav>
<main>{content}</main>
<footer><a href="{home}">{'Live briefing' if en else '实时早报'}</a>
<a href="{follow}">{'Follow topics' if en else '关注关键词'}</a>
<a href="{home}#subCard">{'Subscribe' if en else '订阅早报'}</a>
<a href="{local}stories/daily.xml">{'Daily comparison RSS' if en else '每日对读 RSS'}</a>
<a href="{root}builder/?lang={locale[:2]}">{'Build your own' if en else '自建早报'}</a>
<a href="{local}lab/quiz/">{'Which headlines belong together?' if en else '这两条新闻该合并吗？'}</a>
<a data-github-target="github_story" href="https://github.com/ChengTang1205/signal-brief" rel="noopener">GitHub ↗</a></footer>
{_SHARE if day else ''}</body></html>"""


def _with_feedback(page: str, base: str, path: str, en: bool) -> str:
    if 'data-github-target="github_story_feedback"' in page:
        return page
    canonical = base + ("/en/" if en else "/") + path
    query = urlencode({"template": "dedup.yml", "version": canonical})
    prompt = "Report a grouping mistake" if en else "反馈归组问题"
    link = (f'<p class="note"><a data-github-target="github_story_feedback" '
            f'href="https://github.com/ChengTang1205/signal-brief/issues/new?{esc(query)}" '
            f'target="_blank" rel="noopener noreferrer">{prompt} ↗</a></p>')
    return page.replace("</article>", link + "</article>", 1)


def _contrast_note(text: str, en: bool) -> str:
    if not text:
        return ""
    label = "What stands out" if en else "标题看点"
    return (f'<div class="editor" data-headline-contrast><p><strong>{label}</strong>'
            f'{esc(text)}</p></div>')


def _archive_originals(pages: list[str], row: dict, en: bool) -> list[dict]:
    """Use original cards from both languages, anchored to the retained URL fingerprints."""
    sources, originals = {}, {}
    for locale, page in enumerate(pages):
        cards = re.findall(r'<a href="([^"]+)"[^>]*>\s*<small>([^<]+?) · (原文|原题|译文|Original|Translated)</small>\s*<strong>([^<]+)</strong>', page)
        for url, name, label, title in cards:
            key = _fingerprint(html.unescape(url))
            if key not in row.get("links", []):
                continue
            if locale == en:
                sources[key] = (html.unescape(name), html.unescape(url))
            if label in ("原文", "Original"):
                originals[key] = html.unescape(title)
    return [{"source": name, "title": originals[key], "url": url}
            for key, (name, url) in sources.items() if key in originals]


def _archive_deadline_note(pages: list[str], row: dict, en: bool) -> str:
    return window_comparison(_archive_originals(pages, row, en), en)


def _daily_contrast(pair: list[dict], en: bool) -> str:
    if not all(_title(r, en) for r in pair):
        return ""
    rows = [{"source": _name(pair[i], en), "title": pair[i]["title"],
             "detail": _headline_details(pair[i]["title"], pair[not i]["title"], en)}
            for i in (en, not en)]
    return window_comparison(rows, en) or _contrast(rows, en)


def _story(base: str, path: str, day: str, event: dict, reports: list[dict],
           title: str, en: bool, pair: list[dict]) -> str:
    suffix = "en" if en else "zh"
    count = len(reports)
    count_label = f"{count} sources" if en else f"{count} 个来源"
    translated = "Translated" if en else "译文"
    original = "Original" if en else "原文"
    fallback = "Read the source article" if en else "阅读原始报道"
    # Prioritize contrasting original languages, then the edition's source order.
    native = [r for r in reports if _text(en, r["title"])]
    other = [r for r in reports if not _text(en, r["title"]) and _title(r, en)]
    highlights = native[:1] + other[:1] + native[1:] + other[1:]
    if pair:
        paired = {r["url"] for r in pair}
        highlights = [pair[en], pair[not en]] + [r for r in highlights if r["url"] not in paired]
    view = event.get("comparison_" + suffix) or {}
    common = view.get("common", "")
    contrast = view.get("contrast", "")
    links = {r["url"]: r for r in view.get("reports", [])}
    if view and (not pair or not view["bilingual"]):
        # Keep the first two cards aligned with the comparison in either language.
        order = {url: idx for idx, url in enumerate(links)}
        highlights.sort(key=lambda r: order.get(r["url"], 99))
    highlights = highlights[:3]
    cards = []
    for report in highlights:
        heading = _title(report, en)
        label = original if _text(en, report["title"]) else translated
        if not heading:
            label = "Chinese coverage" if en else "英文报道"
            if not en:
                heading = report["title"]
                label += " · 译文待核" if report.get("translation_review") else " · 原题"
        detail = links.get(report["url"], {}).get("detail", "")
        detail_tag = (f'<small>{"Also mentions" if en else "标题另提"} · {esc(detail)}</small>'
                      if detail else "")
        cards.append(f'<a href="{esc(report["url"])}" target="_blank" rel="noopener noreferrer">'
                     f'<small>{esc(_name(report, en))} · {label}</small>'
                     f'<strong>{esc(heading or fallback)}</strong>{detail_tag}'
                     f'<span>{"Read article" if en else "阅读原文"} ↗</span></a>')

    impact = _text(en, event.get("impact_" + suffix))
    lead = _text(en, event.get("snippet_" + suffix), event.get("snippet"))
    notes = []
    if common and not contrast:
        notes.append(("First two headlines" if en else "前两篇的共同点", common))
    if impact:
        notes.append(("Analysis" if en else "影响分析", impact))
    elif not contrast and lead and lead != title:
        notes.append((_name(event, en), lead[:320]))
    intro = ('<div class="editor">' + "".join(
        f'<p><strong>{esc(label)}</strong>{esc(value)}</p>' for label, value in notes) + "</div>"
        if notes else "")

    # The representative event timestamp can be the newest update in its cluster.
    timeline = []
    credits = []
    for r in sorted(reports, key=lambda item: _time(item) or datetime.max.replace(tzinfo=_HKT)):
        moment = _time(r)
        stamp = moment.strftime("%m-%d %H:%M") if moment else ""
        if r is event and stamp:
            stamp += " · " + ("Group update" if en else "本组更新")
        source = _name(r, en)
        if upstream := _upstream(r, en):
            credit = (f"{source} cites {upstream}" if en else f"{source} 引用 {upstream}")
            credits.append(f'<a href="{esc(r["url"])}" target="_blank" rel="noopener noreferrer">{esc(credit)} ↗</a>')
        language = ("Chinese" if en else "中文") if _HAN.search(r["title"]) else ("English" if en else "英文")
        timeline.append(f'<li><a href="{esc(r["url"])}" target="_blank" rel="noopener noreferrer">'
                        f'<span class="stamp">{esc(source)} ↗ <small>{language}</small><time>{stamp}</time></span>'
                        f'<span>{esc(_title(r, en) or (fallback if en else r["title"]))}</span></a></li>')
    warning = ("Headlines are grouped automatically and may be translated. Several outlets can cite "
               "one report. A source count alone cannot establish independent verification." if en else
               "系统自动聚合相关报道，部分标题经过翻译。多家媒体可能转引同一报道，来源数量不代表独立核实。")
    credit_line = (f'<p class="note">{"Source credits" if en else "原文标明的来源"} · '
                   + " · ".join(credits) + "</p>") if credits else ""
    content = f"""<article>
<p class="kicker">{day}　·　{count_label}</p><h1>{esc(title)}</h1>
{_contrast_note(contrast, en)}{intro}
<div class="actions"><button id="share" type="button" data-done="{'Link copied' if en else '已复制链接'}">
{'Copy story link' if en else '复制专题链接'}</button>
<a href="#timeline">{'All sources' if en else '查看全部来源'} ↓</a></div>
<h2>{'Compare headlines' if en else '同一事件，不同报道'}</h2>
<div class="columns">{''.join(cards)}</div>{credit_line}<p class="note">{warning}</p>
<h2 id="timeline">{'Source timeline' if en else '来源时间线'} <small>UTC+8</small></h2>
<ol class="list">{''.join(timeline)}</ol></article>"""
    names = (", " if en else "、").join(_name(r, en) for r in highlights)
    summary = contrast or common or impact or lead or (
        "Compare the headlines and check the source timeline." if en else "对照各家标题，按时间查看原始报道。")
    desc = f"{count_label} · {names} · {summary}"[:200]
    page = _page(base, path, en, title, desc, _with_feedback(content, base, path, en),
                 day, tuple(r["url"] for r in reports))
    if len(reports) == 2 and action_conflict(reports[0]["title"], reports[1]["title"]):
        page = _repair_story_html(page, path, en, caution=True)
    page = _story_actions(page, base, path, en, event.get("id", ""))
    return _story_tools(page, path, en, highlights)


def _perspectives(pair: list[dict], en: bool):
    """Show the reader's language first. Never label a translation as an original."""
    for native in (en, not en):
        report = pair[native]
        title = _title(report, en)
        if en == native:
            label = "English original" if en else "中文原题"
        elif title:
            label = "Chinese coverage · translated" if en else "英文报道 · 译文"
        else:
            label = "Chinese coverage" if en else "英文报道"
            title = "Read the original in Chinese" if en else "阅读英文原文"
        yield report["url"], f"{_name(report, en)} · {label}", title


def _daily_feature(path: str, pair: list[dict], en: bool) -> str:
    cards = "".join(
        f'<a href="{esc(url)}" target="_blank" rel="noopener noreferrer">'
        f'<small>{esc(source)} ↗</small><strong>{esc(title)}</strong></a>'
        for url, source, title in _perspectives(pair, en))
    other = pair[not en]
    return f"""<section id="daily">
<h2>{'Daily comparison' if en else '每日对读'} · <time>{path.split('/')[1]}</time></h2>
{_contrast_note(_daily_contrast(pair, en), en)}
<div class="columns">{cards}</div>
<details><summary>{'Show the original Chinese headline' if en else '展开英文原题'}</summary>
<a href="{esc(other['url'])}" lang="{'zh' if en else 'en'}">{esc(other['title'])} ↗</a></details>
<a href="./{path.removeprefix('stories/')}">{'See all sources and the timeline' if en else '查看全部报道和时间线'} →</a>
</section>"""


def _daily_feed(file: Path, base: str, picks: dict, en: bool) -> None:
    url = base + ("/en/" if en else "/") + "stories/"
    rss = ET.Element("rss", version="2.0", attrib={"xmlns:atom": "http://www.w3.org/2005/Atom"})
    channel = ET.SubElement(rss, "channel")
    ET.SubElement(channel, "title").text = _FEED_TITLE[en]
    ET.SubElement(channel, "link").text = url
    ET.SubElement(channel, "description").text = (
        "Compare Chinese and English coverage of one story, at most once per day." if en else
        "每天最多一组，比较同一事件的中英文报道。")
    ET.SubElement(channel, "language").text = "en" if en else "zh-CN"
    ET.SubElement(channel, "atom:link", href=url + "daily.xml", rel="self", type="application/rss+xml")
    for day in sorted(picks, reverse=True)[:30]:
        path, pair = picks[day]
        item = ET.SubElement(channel, "item")
        ET.SubElement(item, "title").text = f"{day} · {pair[en]['title']}"
        ET.SubElement(item, "link").text = url + path.removeprefix("stories/") + "?utm_source=daily_comparison_rss"
        ET.SubElement(item, "guid", isPermaLink="false").text = url + "daily.xml#" + day
        # Use the edition date in Hong Kong, independent of the build time.
        ET.SubElement(item, "pubDate").text = format_datetime(datetime.fromisoformat(day).replace(tzinfo=_HKT))
        ET.SubElement(item, "description").text = "".join(
            f'<p>{esc(source)}<br/><a href="{esc(link)}">{esc(title)}</a></p>'
            for link, source, title in _perspectives(pair, en))
    ET.indent(rss)
    xml = ET.tostring(rss, encoding="unicode", xml_declaration=True)
    file.write_text(re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]", "", xml), encoding="utf-8")


def _directory(rows: dict, en: bool) -> str:
    links = []
    for path, row in rows.items():
        title = row["en" if en else "zh"]
        count = f'{row["count"]} sources' if en else f'{row["count"]} 个来源'
        if row.get("daily"):
            count = ("Daily comparison · " if en else "每日对读 · ") + count
        href = "./" + path.removeprefix("stories/")
        links.append(f'<li><a href="{href}"><small>{path.split("/")[1]} · {count}</small>'
                     f'<strong>{esc(title)}</strong></a></li>')
    if not links:
        return "<p>Check back for the next edition.</p>" if en else "<p>本期暂无多源专题，请查看实时早报。</p>"
    return '<ol class="list index">' + "".join(links) + "</ol>"


def story_assets(path: str) -> tuple[str, str, str]:
    return path + "index.html", "en/" + path + "index.html", path + "card.png"


def story_sources(root: Path) -> dict[str, dict[str, str]]:
    """Index only unambiguous original links on published, intact story pages."""
    lookup = {}
    for path, row in read_story_index(root).items():
        if path in _UNRELATED or not all((root / name).is_file() for name in story_assets(path)):
            continue
        day = lookup.setdefault(path.split("/")[1], {})
        for key in row.get("links", []):
            if day.setdefault(key, path) != path:
                day[key] = ""
    return lookup


def source_story(lookup: dict, url: str) -> str:
    return lookup.get(_fingerprint(url), "") if _url(url) else ""


def read_story_index(root: Path) -> dict[str, dict]:
    """Accept legacy rows and at most one validated pair of original reports per day."""
    manifest = root / STORY_INDEX
    if not manifest.exists():
        return {}
    records = json.loads(manifest.read_text(encoding="utf-8"))
    if not isinstance(records, dict):
        raise ValueError("Story archive index must be an object")
    picked = set()
    for path, row in records.items():
        match = _PATH.fullmatch(path)
        if not match or date.fromisoformat(match[1]).isoformat() != match[1]:
            raise ValueError(f"Invalid archive story path: {path!r}")
        if (not isinstance(row, dict) or row.keys() - {"zh", "en", "count", "links", "daily"}
                or not isinstance(row.get("count"), int) or row["count"] < 2
                or not isinstance(row.get("en"), str) or not _text(True, row["en"])
                or not isinstance(row.get("zh"), str) or not _text(False, row["zh"])
                or not isinstance(row.get("links", []), list)
                or not all(isinstance(link, str) and re.fullmatch("[a-f0-9]{24}", link)
                           for link in row.get("links", []))):
            raise ValueError(f"Invalid story metadata for {path}")
        if "daily" in row:
            pair = row["daily"]
            if (match[1] in picked or not isinstance(pair, list) or len(pair) != 2
                    or not all(isinstance(r, dict) and all(isinstance(v, str) for v in r.values()) for r in pair)
                    or _daily_pair(_reports({**pair[0], "others": pair[1:]}, legacy=True), {}) != pair
                    or any(_fingerprint(r["url"]) not in row.get("links", []) for r in pair)):
                raise ValueError(f"Invalid daily comparison for {path}")
            picked.add(match[1])
    return records


def _story_path(day: str, event: dict, reports: list[dict], prior: dict) -> tuple[str, list[str]]:
    """A changed lead story can change the feed's event ID without changing the event."""
    key = str(event.get("id") or "")
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,96}", key):
        key = "story-" + hashlib.sha256((key or reports[0]["url"]).encode()).hexdigest()[:20]
    path = f"stories/{day}/{key}/"
    links = sorted(_fingerprint(r["url"]) for r in reports)
    if path not in prior:
        # Two unchanged articles are stronger evidence than a single common roundup.
        matches = [(len(previous.intersection(links)), old) for old, previous in prior.items()]
        common, old = max(matches, default=(0, ""))
        if common >= 2:
            path = old
    return path, links


# Bilingual corrections for editions published before the stronger grouping
# checks. Keep the original headlines, permalinks and citation lists intact.
_UNRELATED = {
    "stories/2026-12-20/ev_art_df8c945319c9/",
    "stories/2026-12-20/ev_art_205c7843e072/",
    "stories/2026-12-20/ev_art_2340a9a4fece/",
    "stories/2026-12-21/ev_art_3ac56f6344b9/",
}
_NOTES = {
    "stories/2026-12-21/ev_art_4487b7e82f99/": (
        "PANews 导语引用 The Block，两家都报道了 SEC 和 CFTC 委员任命。"
        "Investing.com 的标题则聚焦另一项 CFPB 人事任命。",
        "PANews cites The Block. Both headlines cover SEC and CFTC appointments. "
        "The Investing.com headline leads with a separate CFPB nomination.",
    ),
    "stories/2026-12-21/ev_art_3237c519d5cd/": (
        "9to5Mac 与蓝点网报道的是 Grok Build。原分组还收进了另一款产品 Perch 的介绍。",
        "9to5Mac and Landian News cover Grok Build. The original group also included Perch, a separate product.",
    ),
    "stories/2026-12-21/ev_art_68b65da09396/": (
        "博客园和电脑王阿达报道 Rattle 开源，Lobsters 链接讨论的是解析器的三个缺陷。",
        "CNBlogs and KOCPC cover the open-source release of Rattle. The Lobsters link discusses three parser bugs.",
    ),
    "stories/2026-12-20/ev_art_b5ca8a08a18b/": (
        "两篇都报道法国议会通过 2027 年预算案。PANews 的导语明确引用 Cointelegraph。"
        "PANews 标题提到三项未纳入的措施，Cointelegraph 标题聚焦稳定币兑换税。",
        "Both reports cover the passage of the 2027 French budget. PANews cites Cointelegraph. "
        "The PANews headline mentions three omitted measures. Cointelegraph names the stablecoin swap tax.",
    ),
    "stories/2026-12-20/ev_art_6ed9efef6aa7/": (
        "更正：The Block 的标题另提旧钱包转移 9,200 万美元。此前把该角度归给 Decrypt 有误。",
        "Correction: The Block’s headline also mentions a $92 million transfer from old wallets. "
        "We previously attributed this detail to Decrypt in error.",
    ),
}


def _repair_story_html(page: str, path: str, en: bool, *, caution: bool = False) -> str:
    # Old pre-merge comparisons also appear in clipped search / sharing previews.
    # Drop only the old unsupported perspective paragraph and reset its summaries.
    cleaned = re.sub(r"<p><strong>(?:Different angles|报道角度)</strong>[^<]*</p>", "", page)
    cleaned = cleaned.replace('<div class="editor"></div>', "")
    note = _NOTES.get(path, ("", ""))[en]
    if caution and not note and path not in _UNRELATED:
        note = ("These headlines may describe different actions or dates. Check the original reports."
                if en else "两篇标题涉及的动作或日期可能不同，请对照原文核实。")
        cleaned = cleaned.replace("<h2>同一事件，不同报道</h2>", "<h2>相关报道</h2>")
        cleaned = cleaned.replace("<h2>Compare headlines</h2>", "<h2>Related reports</h2>")
    if path in _UNRELATED:
        note = ("Correction: These are separate stories. This archived page retains the original links."
                if en else "更正：这些报道涉及不同事件，旧版误将其合在一起。此处保留各篇原文链接。")
        cleaned = cleaned.replace("<h2>各家如何报道</h2>", "<h2>不同事件的原始报道</h2>")
        cleaned = cleaned.replace("<h2>Compare headlines</h2>", "<h2>Separate reports</h2>")
    if note and 'data-archive-note' not in cleaned:
        cleaned = cleaned.replace("</h1>", f'</h1><div class="editor" data-archive-note>{esc(note)}</div>', 1)
    if cleaned != page:
        headline = re.search(r"<h1>([^<]*)</h1>", cleaned)
        desc = note or (html.unescape(headline[1]) if headline else "")
        if desc:
            cleaned = re.sub(r'(<meta (?:name|property)="(?:og:|twitter:)?description" content=")[^"]*"',
                             lambda m: m[1] + esc(desc) + '"', cleaned)
            def update_ld(match):
                data = json.loads(match[2])
                data["description"] = desc
                return match[1] + json.dumps(data, ensure_ascii=False).replace("<", "\\u003c") + "</script>"
            cleaned = re.sub(r'(<script type="application/ld\+json">)(\{[^\n]*\})</script>', update_ld, cleaned)
    return cleaned


def _archived_caution(pages: list[str], row: dict) -> bool:
    """For old two-source stories, check only original titles with verified links."""
    if row["count"] != 2:
        return False
    titles = {}
    for page, label in zip(pages, ("原文", "Original")):
        pattern = rf'<a href="([^"]+)"[^>]*>\s*<small>[^<]* · {label}</small>\s*<strong>([^<]+)</strong>'
        for url, title in re.findall(pattern, page):
            key = _fingerprint(html.unescape(url))
            if key in row.get("links", []):
                titles[key] = html.unescape(title)
    return len(titles) == 2 and action_conflict(*titles.values())


def _repair_archives(root: Path, history: dict, base: str) -> None:
    """Migrate the restored public copies. Never rewrite source URLs, dates or RSS IDs."""
    retained = {}
    for path, row in history.items():
        day = path.split("/")[1]
        if path == "stories/2026-12-21/ev_art_3ac56f6344b9/" and "Touhou Mystia" in row["en"]:
            # The English title is also baked into the preview image.
            labels = ["IT Home", "4Gamers", "IGN", "PC Gamer"]
            _card(root / path / "card.png", day, correct_edition_html(row["en"], day),
                  [dict(source_en=label) for label in labels])
        files = [root / prefix / path / "index.html" for prefix in ("", "en")]
        pages = [file.read_text(encoding="utf-8") for file in files]
        caution = _archived_caution(pages, row)
        for en, file, old in zip((False, True), files, pages):
            page = _with_feedback(old, base, path, en)
            if 'id="followStory"' not in page:
                if day not in retained:
                    retained[day] = _retained_ids(root, day, history)
                page = _story_actions(page, base, path, en, retained[day].get(path, ""))
            page = correct_edition_html(page, day)
            page = _repair_story_html(page, path, en, caution=caution)
            if "data-archive-note" not in page and "data-headline-contrast" not in page:
                detail = _archive_deadline_note(pages, row, en)
                if detail:
                    page = page.replace("</h1>", "</h1>" + _contrast_note(detail, en), 1)
            pair = row.get("daily")
            page = _story_tools(page, path, en, pair or _archive_originals(pages, row, en))
            if (pair and "data-archive-note" not in page and "data-headline-contrast" not in page
                    and all(f'href="{esc(r["url"])}"' in page and
                            f'<strong>{esc(_title(r, en))}</strong>' in page for r in pair)):
                note = _contrast_note(_daily_contrast(pair, en), en)
                page = page.replace("</h1>", "</h1>" + note, 1)
            if page != old:
                file.write_text(page, encoding="utf-8")
        row["en"] = correct_edition_html(row["en"], day)
        row["zh"] = correct_edition_html(row["zh"], day)
        # The full pair is available in the manifest even on a cold restore.
        for report in row.get("daily", []):
            guard_report(report)
            if "title_zh" not in report:
                report.setdefault("title_en", "")

    for day in EDITION_ERRATA:
        # The rolling JSON cache is independent of the permanent story archive.
        archive = root / "data" / "archive" / (day + ".json")
        if not archive.is_file() or archive.is_symlink():
            continue
        try:
            data = json.loads(archive.read_bytes())
        except (ValueError, OSError):
            continue
        if not isinstance(data, dict) or not isinstance(data.get("events"), list):
            continue
        old_data = json.dumps(data, ensure_ascii=False)
        prepare_comparisons(data)
        for event in data["events"]:
            if not isinstance(event, dict):
                continue
            if f"stories/{day}/{event.get('id')}/" in _UNRELATED:
                for key in ("angles_en", "angles_zh", "comparison_zh", "comparison_en"):
                    event.pop(key, None)
        serialized = json.dumps(data, ensure_ascii=False)
        if old_data != serialized:
            archive.write_text(serialized, encoding="utf-8")


def _retained_ids(root: Path, day: str, history: dict) -> dict:
    """Recover an actual event ID only from the same edition and two matching articles."""
    archive = root / "data" / "archive" / (day + ".json")
    if not archive.is_file() or archive.is_symlink():
        return {}
    try:
        data = json.loads(archive.read_bytes())
    except (ValueError, OSError):
        return {}
    if not isinstance(data, dict) or data.get("date", day) != day or not isinstance(data.get("events"), list):
        return {}
    ids = {}
    for event in data["events"]:
        if not isinstance(event, dict) or not isinstance(event.get("others"), list):
            continue
        path = event.get("event_path")
        if not isinstance(path, str) or path not in history or path.split("/")[1] != day:
            continue
        links = {_fingerprint(report["url"]) for report in _reports(event)}
        if len(links.intersection(history[path].get("links", []))) >= 2:
            ids[path] = event.get("id", "")
    return ids


def _story_budget(payload: dict) -> int:
    """Reserve space for later news. Rebuilding the same edition consumes no extra slots."""
    try:
        stamp = datetime.fromisoformat(payload.get("generated_at") or "")
    except (TypeError, ValueError):
        return _PER_DAY
    hour = stamp.astimezone(_HKT).hour if stamp.tzinfo else stamp.hour
    return 5 if hour < 8 else 7 if hour < 12 else 9 if hour < 18 else _PER_DAY


def write_event_pages(app_dir: Path, payload: dict, base_url: str) -> list[str]:
    """Retain published stories and issue at most ten bilingual groups per day."""
    base = _url(base_url.rstrip("/"))
    if not base or urlsplit(base).query or urlsplit(base).fragment:
        raise ValueError("Invalid event site URL")
    stamp = payload.get("date") or str(payload.get("generated_at", ""))[:10]
    day = date.fromisoformat(stamp).isoformat() if stamp else ""
    manifest = app_dir / STORY_INDEX
    history = {path: row for path, row in read_story_index(app_dir).items()
               if all((app_dir / name).is_file() for name in story_assets(path))}
    _repair_archives(app_dir, history, base)
    prepare_comparisons(payload)
    candidates = []
    languages = {feed["name"]: feed.get("lang") for feed in payload.get("feed_status") or []
                 if isinstance(feed, dict) and isinstance(feed.get("name"), str)}
    for event in payload.get("events") or []:
        event.pop("event_path", None)
        event.pop("event_path_en", None)
        if not event.get("others") or not day:
            continue
        reports = _reports(event)
        if len(reports) < 2:
            continue
        zh = next((_title(r, False) for r in reports if _title(r, False)), "")
        en = _text(True, (event.get("preferred_en") or {}).get("title")) or next(
            (_title(r, True) for r in reports if _title(r, True)), "")
        if not zh or not en:
            continue
        pair = _daily_pair(reports, languages)
        candidates.append((pair, event, reports, zh, en))

    # Keep the top genuine bilingual pair first. Give other sections a chance
    # before filling remaining slots in edition rank order.
    current = {}
    prior = {path: set(row.get("links") or ()) for path, row in history.items()
             if path.startswith(f"stories/{day}/")}
    picked = next((path for path in prior if history[path].get("daily")), None)
    pairs = {}
    remaining = max(0, _story_budget(payload) - len(prior))
    first, rest, categories = [], [], set()
    for candidate in sorted(candidates, key=lambda item: not item[0]):
        category = candidate[1].get("category", "")
        (rest if category in categories else first).append(candidate)
        categories.add(category)
    for pair, event, reports, zh, en in first + rest:
        path, links = _story_path(day, event, reports, prior)
        if path not in prior and remaining == 0:
            continue
        if path not in current:
            if path == picked and not pair:
                # The live group lost a language. Keep the published bilingual edition.
                event.update(event_path=path, event_path_en="en/" + path)
                continue
            if pair:
                pairs[path] = pair
            for english, title, prefix in [(False, zh, ""), (True, en, "en")]:
                folder = app_dir / prefix / path
                folder.mkdir(parents=True, exist_ok=True)
                page = _story(base, path, day, event, reports, title, english, pair)
                (folder / "index.html").write_text(page, encoding="utf-8")
            _card(app_dir / path / "card.png", day, en, reports)
            current[path] = {"zh": zh, "en": en, "count": len(reports), "links": links}
            if path not in prior:
                remaining -= 1
        if path in current or path in history:
            event.update(event_path=path, event_path_en="en/" + path)

    rows = {**current, **{k: v for k, v in history.items() if k not in current}}
    # Skip repeats on quiet days. Rank new pairs by translation completeness, then edition rank.
    if not picked and pairs:
        def identity(pair):
            return tuple(_fingerprint(report["url"]) for report in pair)

        previous = {identity(row["daily"]) for row in history.values() if "daily" in row}
        fresh = (path for path, pair in pairs.items() if identity(pair) not in previous)
        picked = max(fresh, default=None, key=lambda path: (
            bool(pairs[path][0]["title_en"]) + bool(pairs[path][1]["title_zh"])))
    if picked in pairs:
        rows[picked]["daily"] = pairs[picked]
    picks = {path.split("/")[1]: (path, row["daily"]) for path, row in rows.items() if "daily" in row}
    _overview_card(app_dir / "stories/overview.png")
    urls = []
    for english, prefix in [(False, ""), (True, "en/")]:
        title = "Compare Chinese and English news coverage" if english else "多源对读 · 中英文媒体如何报道同一事件"
        desc = ("Pick a story to compare headlines, see when each source reported it and open the original articles. "
                "Check the timeline for later updates and look for outlets citing the same report." if english
                else "选择一件新闻，对照中英文媒体的标题和报道角度。按时间线打开各家原文，分辨后续进展与多家媒体转引的同一篇报道。")
        feature = _daily_feature(*picks[day], english) if day in picks else ""
        content = f"""<h1>{title}</h1><p>{desc}</p>{feature}
<!--daily-rss-->
<div class="actions"><a href="../lab/play/">{'Group your own headlines' if english else '试试在线新闻标题去重工具'} →</a></div>
<h2>{'All stories' if english else '全部专题'}</h2>{_directory(rows, english)}"""
        folder = app_dir / prefix / "stories"
        folder.mkdir(parents=True, exist_ok=True)
        if day in picks:
            _, daily = picks[day]
            names = " / ".join(_name(r, english) for r in daily)
            desc = f"{day} · {names} · {daily[english]['title']}"[:200]
        page = _page(base, "stories/", english, title, desc, content)
        page = _story_actions(page, base, "stories/", english)
        (folder / "index.html").write_text(page, encoding="utf-8")
        _daily_feed(folder / "daily.xml", base, picks, english)
        urls.append(prefix + "stories/")
        urls.extend(prefix + path for path in rows)
    manifest.write_text(json.dumps(rows, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return urls
