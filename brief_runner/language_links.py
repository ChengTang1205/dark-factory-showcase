"""Suggest other-language reading without merging events or counting extra sources."""
from __future__ import annotations

import math
import re
from collections import defaultdict

# Use only named subjects and narrowly defined topics in *original* headlines.
# ASCII boundaries allow English names next to Han characters. A ticker,
# machine translation, broad entity tag or publisher alone cannot create a link.
_SUBJECTS = tuple(re.compile(pattern, re.I | re.ASCII) for pattern in (
    r"\bGoogle\b|谷歌", r"\bGemini\b", r"\bOpenAI\b", r"\bChatGPT\b",
    r"\bAnthropic\b", r"\bClaude\b", r"\bNvidia\b|英[伟偉][达達]|[辉輝][达達]",
    r"\bMicrosoft\b|微[软軟]", r"\bApple\b|[苹蘋]果公司", r"\bMeta\b",
    r"\bTSMC\b|[台臺][积積][电電]", r"\bIntel\b|英特[尔爾]",
    r"\bTesla\b|特斯拉", r"\bBYD\b|比[亚亞]迪", r"\bOracle\b|甲骨文",
))
_TOPICS = tuple(re.compile(pattern, re.I | re.ASCII) for pattern in (
    r"\b(?:stole|steals?|theft of)\b.{0,32}\bcode\b|\bcode\b.{0,24}\b(?:theft|stolen)\b"
    r"|(?:[偷盗盜窃竊]).{0,16}(?:代[码碼]|程式[码碼])|(?:代[码碼]|程式[码碼]).{0,8}(?:被[偷盗盜窃竊]|遭[竊窃]|失[竊窃])",
    r"\bdata (?:breach|leak)\b|(?:数据|數據|资料|資料)(?:泄露|洩漏|外洩|外泄)",
    r"\bantitrust (?:lawsuit|suit|trial|case)\b|反[垄壟][断斷](?:案|[诉訴][讼訟])",
    r"\bchip export (?:controls?|curbs?|ban|restrictions?)\b|(?:芯片|晶片)出口(?:管制|禁令|限制)",
    r"\bloan (?:terms|conditions)\b|[贷貸]款(?:条件|條件|[条條]款)",
    r"\bself-driving software update\b|(?:自[动動][驾駕][驶駛]|智[驾駕])(?:[软軟]件)?更新",
))
_MODEL = re.compile(r"\b(gemini|claude|(?:chat)?gpt)[ -]?(\d+(?:\.\d+)*)\b", re.I | re.ASCII)


# A place on its own is ambiguous. For geographic links require one region
# and one concrete event type in the same original title. Keep these buckets
# apart from technology subjects, and don't link forecasts to incident reports.
_NEW_YORK = re.compile(r"\bNew York(?: State)?\b(?! City)|[纽紐][约約]州", re.I | re.ASCII)
_REGIONS = (_NEW_YORK,) + tuple(re.compile(pattern, re.I | re.ASCII) for pattern in (
    r"\bKashmir\b|[喀克]什米[尔爾]",
    r"\bNepal\b|尼泊[尔爾]", r"\bHokkaido\b|北海道", r"\bAlaska\b|阿拉斯加",
    r"\bIceland\b|冰[岛島]", r"\bTaiwan\b|[台臺][湾灣]",
))
_INCIDENTS = tuple(re.compile(pattern, re.I | re.ASCII) for pattern in (
    r"\bavalanches?\b|雪崩", r"\bearthquakes?\b|地震",
    r"\bvolcan(?:o|ic) eruptions?\b|火山[喷噴][发發]",
))
_AI_LAW = re.compile(
    r"\bRAISE\s*(?:Act\b|法案)|\bAI safety law\b|AI(?:安全|管控)(?:新法|法案)", re.I | re.ASCII)
_SPECULATIVE = re.compile(
    r"[?？]|演[练練]|模[拟擬]|[风風][险險]|[预預][报報]|周年|去年的?|往年|警[告报報]|可能|恐[将將]|"
    r"\b(?:drills?|forecasts?|warnings?|alerts?|risks?|simulat\w*|anniversary|last year|could|might)\b", re.I | re.ASCII)


def _geographic_key(title: str) -> tuple | None:
    if _SPECULATIVE.search(title) or re.search(r"(?<!\d)(?:19|20)\d\d(?!\d)", title):
        return None
    regions = [r for r in _REGIONS if r.search(title)]
    if len(regions) != 1:
        return None
    region = regions[0]
    actions = [a for a in _INCIDENTS if a.search(title)]
    if region is _NEW_YORK and _AI_LAW.search(title):
        actions.append(_AI_LAW)
    if len(actions) == 1:
        return "geo", region, actions[0]
    return None


def index_language_links(events: list[dict]) -> None:
    """Attach at most two IDs in the current edition; never widen either group."""
    buckets = defaultdict(dict)
    for event in events:
        event.pop("cross_language_ids", None)
        eid, lang = event.get("id"), event.get("lang")
        reports = [event, *(event.get("others") or [])]
        if not eid or lang not in ("zh", "en") or any(r.get("lang") != lang for r in reports):
            continue
        for report in reports:
            title = (report.get("title") or "")[:320]
            ts = report.get("published_ts")
            if not isinstance(ts, (int, float)) or not math.isfinite(ts) or ts <= 0:
                continue
            place = _geographic_key(title)
            if place:
                bucket = buckets[place]
                bucket[eid] = (lang, max(ts, bucket.get(eid, (lang, 0))[1]))
                continue
            topics = tuple(i for i, rx in enumerate(_TOPICS) if rx.search(title))
            if len(topics) != 1:
                continue
            subjects = tuple(i for i, rx in enumerate(_SUBJECTS) if rx.search(title))
            if not subjects:
                continue
            versions = tuple(sorted(_MODEL.findall(title.lower())))
            bucket = buckets[subjects, topics[0], versions]
            bucket[eid] = (lang, max(ts, bucket.get(eid, (lang, 0))[1]))

    peers = defaultdict(dict)
    for key, bucket in buckets.items():
        # A crowded topic is too ambiguous for an inline suggestion.
        if not 2 <= len(bucket) <= 6:
            continue
        if key[0] == "geo" and len(bucket) > 2 and key[-1] is not _AI_LAW:
            continue
        for eid, (lang, ts) in bucket.items():
            for target, (other_lang, other_ts) in bucket.items():
                if lang != other_lang and abs(ts - other_ts) <= 86400:
                    peers[eid][target] = max(other_ts, peers[eid].get(target, 0))
    for event in events:
        hits = peers.get(event.get("id"))
        if hits:
            event["cross_language_ids"] = sorted(hits, key=lambda k: (-hits[k], k))[:2]
