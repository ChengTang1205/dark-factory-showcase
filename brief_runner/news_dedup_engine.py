"""Daily Signal Filter — Pure-Python Zero-Dependency News Event Deduplicator & Clusterer.

Principled multi-view IR + anti-chaining HAC pipeline:
1. Universal wire/media boilerplate stripping, NFKD accent folding, dotted-acronym
   normalization (U.S. -> US), and title/lead deduplication.
2. Fast single-pass bilingual (English/Latin + CJK) tokenization with cached
   inflectional/derivational stemming, proper-noun/acronym/numeric anchors,
   and separated unigram/bigram/entity views (avoiding L2-norm dilution).
3. Sublinear TF-IDF weighting across unigram, lead, entity, and bigram views.
4. Inverted-index dot-product accumulation + Average-Linkage HAC with link-density
   cohesion guard to prevent transitive chaining and protect singletons.
5. Medoid representative selection and cohesion/diversity-aware signal scoring.
"""

from __future__ import annotations

import heapq
import math
import re
import unicodedata
from collections import defaultdict
from dataclasses import dataclass
from datetime import date

# ---------------------------------------------------------------------------
# Public Data Models (preserved API)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class NewsItem:
    id: str
    title: str
    text: str
    source: str = ""
    url: str = ""
    published_ts: float = 0.0


@dataclass(frozen=True)
class EventCluster:
    cluster_id: str
    representative_id: str
    member_ids: tuple[str, ...]
    signal_score: float = 1.0


# ---------------------------------------------------------------------------
# Universal Boilerplate Cleaning & Normalization
# ---------------------------------------------------------------------------

_QUOTE_TRANS = str.maketrans(
    {
        "\u2018": "'",
        "\u2019": "'",
        "\u201c": '"',
        "\u201d": '"',
        "\u2014": " - ",
        "\u2013": " - ",
    }
)

_DATELINE_RE = re.compile(
    r"^(?:[A-Z]{2,}(?:[\s,/]+[A-Za-z.\s]{2,25})?|"
    r"[A-Z][a-z]+,\s*(?:[A-Z][a-z]+(?:\s+[A-Z][a-z]+)?|[A-Z]{2}|[A-Z][a-z]{2,}\s+\d{1,2}))"
    r"\s*\((?:AP|Reuters|AFP|IANS|PTI|EFE|Bloomberg|CNN(?:\s+Business)?|BBC|dpa|Xinhua|TASS|UPI|Kyodo)\)\s*[-—:]?\s*"
)
_BOILER_RE = re.compile(
    r"(?:"
    r"Image copyright|Image caption|Media playback is unsupported[^\n.]*|"
    r"Getty Images|FILE PHOTO:?|AP Photo/?[^\n.]*|Reuters/[^\s]+|"
    r"This article is more than \d+ (?:days?|weeks?|months?|years?) old\.?|"
    r"Read more:|Sign up for [^\n.]*|Follow us on [^\n.]*|Subscribe to [^\n.]*|"
    r"\bThe Latest(?:\s+on)?\s*[:\-–—]?"
    r")",
    re.IGNORECASE | re.ASCII,
)
_PAREN_WIRE_RE = re.compile(
    r"(?:(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)[a-z]*\.?\s+\d{1,2}(?:,\s*\d{4})?\s*)?"
    r"\((?:AP|Reuters|AFP|IANS|PTI|EFE|Bloomberg|CNN(?:\s+Business)?|BBC|dpa|Xinhua|TASS|UPI|Kyodo|"
    r"all times local|EST|EDT|PST|PDT|GMT|UTC)\)",
    re.IGNORECASE | re.ASCII,
)
_PHOTO_CREDIT_RE = re.compile(
    r"(?:[A-Za-z][A-Za-z.\-]+\s+){1,3}[A-Za-z][A-Za-z.\-]+/(?:AFP|Reuters|AP|Getty)(?:/[A-Za-z]+)*(?:\s+Images?)?",
    re.ASCII,
)
_PREFIX_BOILER_RE = re.compile(
    r"^(?:The Latest(?:\s+on)?|BREAKING(?:\s+NEWS)?|UPDATE\s*\d*|Web\s+Desk|News\s+Desk|Staff\s+Reporter|Our\s+Correspondent|Special\s+Correspondent)\s*[:\-–—]?\s*",
    re.IGNORECASE | re.ASCII,
)
_BYLINE_RE = re.compile(
    r"^By\s+[A-Z][a-z]+(?:\s+[A-Z][a-z]+){1,2}\s*(?:[\|\-—\n]+)\s*"
)
_DOTTED_ACRONYM_RE = re.compile(r"\b(?:[A-Za-z]\.){2,}")


def _fold_accents_preserve_cjk(text: str) -> str:
    if text.isascii():
        return text
    return "".join(
        ch for ch in unicodedata.normalize("NFKD", text) if unicodedata.category(ch) != "Mn"
    )


def _clean_text(raw: str) -> str:
    if not raw:
        return ""
    text = raw.translate(_QUOTE_TRANS)
    if not text.isascii():
        text = _fold_accents_preserve_cjk(text)
    if "." in text:
        text = _DOTTED_ACRONYM_RE.sub(lambda m: m.group(0).replace(".", ""), text)
    if "/AFP" in text or "/Reuters" in text or "/AP" in text or "/Getty" in text:
        text = _PHOTO_CREDIT_RE.sub(" ", text)
    text = text.lstrip()
    if "(" in text:
        if len(text) > 10 and text[0].isupper():
            text = _DATELINE_RE.sub("", text)
        if "(" in text:
            text = _PAREN_WIRE_RE.sub(" ", text)
    low = text.lower()
    if (
        "image " in low
        or "media playback" in low
        or "getty" in low
        or "file photo" in low
        or "ap photo" in low
        or "reuters/" in low
        or "more than" in low
        or "read more" in low
        or "sign up" in low
        or "follow us" in low
        or "subscribe" in low
        or "the latest" in low
    ):
        text = _BOILER_RE.sub(" ", text)
    text = text.lstrip()
    if ":" in text[:35] or text[:15].lower().startswith(("the latest", "breaking", "update")):
        text = _PREFIX_BOILER_RE.sub("", text)
    if text.startswith("By "):
        text = _BYLINE_RE.sub("", text)
    return text.strip()


# ---------------------------------------------------------------------------
# Bilingual Tokenization, Stemming & Entity Extraction
# ---------------------------------------------------------------------------

_EN_STOPWORDS = frozenset(
    {
        "a", "about", "above", "after", "again", "against", "all", "also", "am", "an",
        "and", "any", "are", "aren", "as", "at", "be", "because", "been", "before",
        "being", "below", "between", "both", "but", "by", "can", "could", "did", "do",
        "does", "doing", "don", "down", "during", "each", "even", "few", "for", "from",
        "further", "get", "gets", "got", "had", "has", "have", "having", "he", "her",
        "here", "hers", "herself", "him", "himself", "his", "how", "i", "if", "in",
        "into", "is", "it", "its", "itself", "just", "like", "made", "make", "many",
        "may", "me", "might", "more", "most", "much", "must", "my", "myself", "new",
        "no", "nor", "not", "now", "of", "off", "on", "once", "one", "only", "or",
        "other", "our", "ours", "out", "over", "own", "said", "same", "say", "says",
        "saying", "she", "should", "since", "so", "some", "still", "such", "take",
        "than", "that", "the", "their", "theirs", "them", "themselves", "then",
        "there", "these", "they", "this", "those", "through", "to", "told", "too",
        "two", "under", "until", "up", "very", "was", "we", "well", "were", "what",
        "when", "where", "which", "while", "who", "whom", "why", "will", "with",
        "would", "you", "your", "yours", "yourself",
        # Reporting & calendar scaffolding
        "according", "report", "reported", "reports", "monday", "tuesday", "wednesday",
        "thursday", "friday", "saturday", "sunday", "january", "february", "march",
        "april", "june", "july", "august", "september", "october", "november",
        "december", "today", "yesterday", "tomorrow", "week", "weeks", "month",
        "months", "year", "years", "day", "days", "time", "times", "reuters",
        "associated", "press", "bloomberg", "afp", "cnn", "bbc", "news",
    }
)

_NON_ENTITY_CAPS = frozenset(
    {
        "the", "a", "an", "in", "on", "at", "by", "for", "to", "of", "and", "or",
        "but", "as", "if", "is", "are", "was", "were", "be", "been", "being", "it",
        "its", "he", "she", "they", "we", "you", "this", "that", "these", "those",
        "there", "here", "after", "before", "when", "while", "where", "who", "what",
        "which", "how", "why", "all", "some", "many", "most", "more", "several",
        "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten",
        "first", "second", "third", "new", "former", "official", "officials",
        "police", "authorities", "rescuers", "people", "sources", "according",
        "breaking", "latest", "update", "monday", "tuesday", "wednesday", "thursday",
        "friday", "saturday", "sunday", "january", "february", "march", "april",
        "may", "june", "july", "august", "september", "october", "november", "december",
        "today", "yesterday", "tomorrow", "however", "meanwhile", "although", "though",
        "during", "under", "over", "between", "around", "about", "nearly", "least",
    }
)

_ZH_STOPWORDS = frozenset(
    {
        "的", "了", "在", "是", "和", "与", "对", "将", "把", "被", "也", "都", "就",
        "而", "及", "或", "等", "中", "上", "下", "为", "以", "从", "到", "这", "那",
        "其", "于", "年", "月", "日", "表示", "称", "宣布", "报道", "消息", "记者",
        "我们", "他们", "一个", "已经", "目前", "今天", "昨日", "今日", "方面",
    }
)

# Single regex matching Latin words, numbers, or CJK runs
_SCAN_RE = re.compile(
    r"[A-Za-z][A-Za-z0-9'\-]*[A-Za-z0-9]|[A-Za-z]|[0-9]+(?:[.,][0-9]+)*|[\u4e00-\u9fff]+"
)
_PRESERVE_S_ENDINGS = ("ss", "us", "is", "as", "os", "news", "series", "species")
_STEM_CACHE: dict[str, str] = {}


_VOWELS = frozenset("aeiouy")


def _has_vowel(s: str) -> bool:
    for ch in s:
        if ch in _VOWELS:
            return True
    return False


def _stem_en(word: str) -> str:
    """Cached lightweight English inflectional & derivational stemmer."""
    cached = _STEM_CACHE.get(word)
    if cached is not None:
        return cached
    orig = word
    n = len(word)
    if n > 3:
        if word.endswith("'s"):
            word = word[:-2]
            n -= 2
        # Step 1a: Plurals & 3rd-person singular -s
        if n > 4 and word.endswith("ies"):
            word = word[:-3] + "y"
        elif n > 5 and word.endswith("sses"):
            word = word[:-2]
        elif n > 5 and word.endswith(("shes", "ches", "xes", "zes")):
            word = word[:-2]
        elif n > 3 and word.endswith("s") and not word.endswith(_PRESERVE_S_ENDINGS):
            word = word[:-1]

        n = len(word)
        # Step 1b: Past / progressive inflections
        if n > 5 and word.endswith("ing"):
            stem = word[:-3]
            if _has_vowel(stem):
                if len(stem) >= 3 and stem[-1] == stem[-2] and stem[-1] not in "lsz":
                    stem = stem[:-1]
                word = stem
        elif n > 4 and word.endswith("ied"):
            word = word[:-3] + "y"
        elif n > 4 and word.endswith("ed"):
            stem = word[:-2]
            if _has_vowel(stem):
                if len(stem) >= 3 and stem[-1] == stem[-2] and stem[-1] not in "lsz":
                    stem = stem[:-1]
                word = stem

        n = len(word)
        # Step 2: Conservative derivational suffixes
        if n > 6 and word.endswith(("ment", "ness")):
            word = word[:-4]
        elif n > 5 and word.endswith("er") and not word.endswith(("ter", "ther", "der", "ner", "ver", "ber")):
            word = word[:-2]
        elif n > 5 and word.endswith("ly") and not word.endswith(("ily", "ply", "uly", "taly", "nly")):
            if word.endswith("ally") and n > 6:
                word = word[:-2]
            elif not word.endswith("ally"):
                word = word[:-2]

        # Step 3: Silent trailing -e normalization (unifies announce/announced, reverse/reversed)
        if len(word) >= 5 and word.endswith("e") and not word.endswith(("ee", "oe", "ye")):
            word = word[:-1]

    if len(_STEM_CACHE) < 16384:
        _STEM_CACHE[orig] = word
    return word


def _extract_doc_terms(
    title: str,
    text: str,
) -> tuple[dict[str, float], dict[str, float], dict[str, float], dict[str, float]]:
    """Extract separated (uni_tf, lead_tf, ent_tf, bi_tf) dictionaries in one pass."""
    raw_t = title.strip()
    raw_b = text.strip()
    has_distinct_title = False
    if raw_t and raw_b and len(raw_t) >= 12 and raw_b[: min(len(raw_t), 28)].lower() == raw_t[: min(len(raw_t), 28)].lower():
        full_text = _clean_text(raw_b)
        title_end = min(len(full_text), len(raw_t))
        body_ref = title_end
    else:
        clean_t = _clean_text(raw_t)
        clean_b = _clean_text(raw_b)
        if clean_t and clean_b:
            t_head = clean_t[: min(len(clean_t), 28)].lower()
            b_head = clean_b[: min(len(clean_t), 28)].lower()
            if len(t_head) >= 12 and t_head == b_head:
                full_text = clean_b
                title_end = len(clean_t)
                body_ref = title_end
            else:
                full_text = f"{clean_t}\n{clean_b}"
                title_end = len(clean_t)
                body_ref = len(clean_t) + 1
                has_distinct_title = True
        else:
            full_text = clean_t or clean_b
            title_end = len(clean_t) if clean_t else min(len(full_text), 120)
            body_ref = title_end
            has_distinct_title = bool(clean_t and not clean_b)

    uni_tf: dict[str, float] = {}
    lead_tf: dict[str, float] = {}
    ent_tf: dict[str, float] = {}
    bi_tf: dict[str, float] = {}

    cap_run: list[str] = []
    mid_caps: set[str] = set()
    confirmed_caps: set[str] = set()
    deferred_start_caps: list[tuple[str, float]] = []

    stem_cache = _STEM_CACHE
    en_stop = _EN_STOPWORDS
    non_ent = _NON_ENTITY_CAPS
    zh_stop = _ZH_STOPWORDS

    sent_start = True
    prev_stem: str | None = None
    prev_w = 0.0
    prev_end = 0
    bi_cutoff = body_ref + 400
    title_pos_w = 1.85 if has_distinct_title else 1.35

    def _flush_caps() -> None:
        if len(cap_run) >= 2:
            phrase = "ep:" + "_".join(cap_run[:3])
            ent_tf[phrase] = ent_tf.get(phrase, 0.0) + 1.25
            for tok_low in cap_run:
                confirmed_caps.add(tok_low)
        cap_run.clear()

    for m in _SCAN_RE.finditer(full_text):
        pos = m.start()
        if pos > prev_end:
            if not (pos - prev_end == 1 and full_text[prev_end] == " "):
                gap = full_text[prev_end:pos]
                if not gap.isspace() or "\n" in gap:
                    _flush_caps()
                    prev_stem = None
                    for ch in gap:
                        if ch in ".!?\n:;":
                            sent_start = True
                            break
        prev_end = m.end()

        tok = m.group(0)
        in_bi = pos < bi_cutoff
        if pos < title_end:
            pos_w = title_pos_w
            ent_w = 1.25
            lead_w = 1.35
            in_lead = True
        else:
            rel = pos - body_ref
            if rel < 340:
                pos_w = 1.25
                ent_w = 1.1
                lead_w = 1.0
                in_lead = True
            elif rel < 1300:
                pos_w = 1.0
                ent_w = 1.0
                lead_w = 0.0
                in_lead = False
            else:
                pos_w = 0.72
                ent_w = 0.75
                lead_w = 0.0
                in_lead = False

        ch0 = tok[0]

        # 1. CJK run
        if "\u4e00" <= ch0 <= "\u9fff":
            _flush_caps()
            prev_stem = None
            sent_start = False
            run_len = len(tok)
            if run_len == 1:
                if tok not in zh_stop:
                    k1 = "z1:" + tok
                    uni_tf[k1] = uni_tf.get(k1, 0.0) + 0.6 * pos_w
                    if in_lead:
                        lead_tf[k1] = lead_tf.get(k1, 0.0) + 0.6 * lead_w
            else:
                for k in range(run_len):
                    ch = tok[k]
                    if ch not in zh_stop:
                        k1 = "z1:" + ch
                        uni_tf[k1] = uni_tf.get(k1, 0.0) + 0.45 * pos_w
                        if in_lead:
                            lead_tf[k1] = lead_tf.get(k1, 0.0) + 0.45 * lead_w
                    if k + 1 < run_len:
                        bg = tok[k : k + 2]
                        if bg not in zh_stop:
                            k2 = "z2:" + bg
                            uni_tf[k2] = uni_tf.get(k2, 0.0) + 1.15 * pos_w
                            ent_tf[k2] = ent_tf.get(k2, 0.0) + 0.9 * ent_w
                            if in_lead:
                                lead_tf[k2] = lead_tf.get(k2, 0.0) + 1.15 * lead_w
                    if k + 2 < run_len:
                        k3 = "z3:" + tok[k : k + 3]
                        ent_tf[k3] = ent_tf.get(k3, 0.0) + 1.1 * ent_w
            continue

        # 2. Numeric anchor (skip trivial 1-digit numbers)
        if ch0.isdigit():
            _flush_caps()
            sent_start = False
            norm_num = tok.replace(",", "") if "," in tok else tok
            if len(norm_num) >= 2:
                nkey = "n:" + norm_num
                uni_tf[nkey] = uni_tf.get(nkey, 0.0) + pos_w
                ent_tf[nkey] = ent_tf.get(nkey, 0.0) + ent_w
                if in_lead:
                    lead_tf[nkey] = lead_tf.get(nkey, 0.0) + lead_w
                if in_bi and prev_stem is not None:
                    bkey = "b:" + prev_stem + "_" + nkey
                    bi_tf[bkey] = bi_tf.get(bkey, 0.0) + min(prev_w, pos_w)
                prev_stem = nkey if in_bi else None
                prev_w = pos_w
            else:
                prev_stem = None
            continue

        # 3. Latin / English token
        if tok.endswith(("'s", "'S")):
            clean_tok = tok[:-2]
        elif "'" in tok:
            clean_tok = tok.replace("'", "")
        else:
            clean_tok = tok
        if not clean_tok:
            continue
        low = clean_tok.lower()

        is_acronym = len(clean_tok) >= 2 and clean_tok.isupper() and clean_tok.isalpha()
        is_cap = ch0.isupper() and low not in non_ent and low not in en_stop
        if is_acronym or is_cap:
            cap_run.append(low)
            if is_acronym:
                ekey = "e:" + low
                ent_tf[ekey] = ent_tf.get(ekey, 0.0) + 1.2 * ent_w
                confirmed_caps.add(low)
            elif not sent_start:
                ekey = "e:" + low
                ent_tf[ekey] = ent_tf.get(ekey, 0.0) + ent_w
                mid_caps.add(low)
            else:
                deferred_start_caps.append((low, ent_w))
        else:
            _flush_caps()

        sent_start = False

        parts = [p for p in low.split("-") if len(p) >= 2] if "-" in low else (low,)
        emitted_any = False
        for part in parts:
            if len(part) < 2 or part in en_stop:
                continue
            stem = stem_cache.get(part)
            if stem is None:
                stem = _stem_en(part)
            if len(stem) < 2 or stem in en_stop:
                continue
            uni_tf[stem] = uni_tf.get(stem, 0.0) + pos_w
            if in_lead:
                lead_tf[stem] = lead_tf.get(stem, 0.0) + lead_w
            if in_bi:
                if prev_stem is not None:
                    bkey = "b:" + prev_stem + "_" + stem
                    bi_tf[bkey] = bi_tf.get(bkey, 0.0) + min(prev_w, pos_w)
                prev_stem = stem
                prev_w = pos_w
            else:
                prev_stem = None
            emitted_any = True
        if not emitted_any:
            prev_stem = None

    _flush_caps()
    for low, w in deferred_start_caps:
        ekey = "e:" + low
        if low in mid_caps or low in confirmed_caps:
            ent_tf[ekey] = ent_tf.get(ekey, 0.0) + w
        else:
            ent_tf[ekey] = ent_tf.get(ekey, 0.0) + 0.45 * w

    return uni_tf, lead_tf, ent_tf, bi_tf


# Structured bulletins often use identical wording for different issuers or assets.
# Only assign a subject when the headline follows a recognizable single-subject form.
# Standalone wheel and browser replay cannot depend on the publishing pipeline's
# locale converter. Fold the common financial forms for matching, never display.
_FINANCE_FOLD = str.maketrans("營業淨潤報績併實現歸屬預計發證臺積電雲騰訊國際華銀團聯創達資訊龍號萬",
                              "营业净润报绩并实现归属预计发证台积电云腾讯国际华银团联创达资讯龙号万")
_FINANCIAL_HEADLINE = re.compile(
    r"^([a-z0-9\u4e00-\u9fff]{2,24}?)(?:\((?:hk:|tw:)?([a-z0-9.\-]{2,12})\))?:?(?:预计|公布|发布|披露)?"
    r"((?:(?:20\d{2}年度?|第?[一二三四1-4]季[度报]?|q[1-4]|前三季度?|[上下]半年|半年报|全年|年报|(?:1[0-2]|0?[1-9])月):?){1,3})"
    r"(?:预计|实现|合并|归母|归属母公司)?(?:净利润|营业收入|营收|营业利润|净利|业绩预告|业绩快报|财报|盈余)"
)
_QUARTER = re.compile(r"(?:第?([一二三四1-4])季|q([1-4]))")
_EN_QUARTERS = ("first", "second", "third", "fourth")
_EN_FINANCIAL = re.compile(
    r"^([a-z][a-z0-9&. -]{0,55}?)(?:['’]s)?(?:\s*\((?:(?:nasdaq|nyse|hk):\s*)?([a-z0-9.-]{1,12})\))?"
    r"(?:[: ,]+(?:reports?|posts?|announces?|releases?|sees|reported|posted))?[: ,]+"
    r"((?:(?:q[1-4]|[1-4]q|(?:first|second|third|fourth)[ -]quarter|(?:fy\s*|fiscal )?20\d{2}|h[12])[: ,]+){1,3})"
    r"(?:net |operating |quarterly )?(?:profits?|incomes?|earnings|revenues?|sales|results|eps)\b"
)


def _financial_subject(title: str) -> dict[str, str]:
    # Match only periods ahead of the metric, never a comparison year in the
    # body. Keep English names separate from their Chinese transliterations.
    text = unicodedata.normalize("NFKC", title[:150]).lower().translate(_FINANCE_FOLD)
    match = _FINANCIAL_HEADLINE.match("".join(text.split())) or _EN_FINANCIAL.match(text)
    if not match:
        return {}
    issuer, ticker, period = match.groups()
    issuer_key = "issuer_zh" if match.re is _FINANCIAL_HEADLINE else "issuer_en"
    result = {issuer_key: "".join(issuer.split())}
    if ticker:
        result["ticker"] = ticker
    year = re.search(r"20\d{2}", period)
    if year:
        result["fiscal_year"] = year[0]
    month = re.search(r"(\d{1,2})月", period)
    quarter = _QUARTER.search(period)
    ordinal = re.search(r"(first|second|third|fourth)[ -]quarter", period)
    if month:
        span = f"m{int(month[1])}"
    elif "前三季" in period:
        span = "9m"
    elif "半年" in period or "h1" in period or "h2" in period:
        span = "h2" if "下半年" in period or "h2" in period else "h1"
    elif ordinal:
        span = f"q{_EN_QUARTERS.index(ordinal[1]) + 1}"
    elif quarter:
        digit = quarter[1] or quarter[2]
        span = "q" + str("一二三四".index(digit) + 1 if digit in "一二三四" else digit)
    elif reverse := re.search(r"([1-4])q", period):
        span = "q" + reverse[1]
    else:
        span = "fy"
    result["report_period"] = span
    return result


_STOCK_QUOTE = re.compile(r"^([A-Za-z][A-Za-z0-9.-]*)(?:[（(]([A-Z][A-Z0-9.-]*)[)）])?\s*股票盘中")
_MARKET_QUOTE = re.compile(
    r"^(?:现货)?(黄金|白银|比特币|以太坊|以太币|[A-Z]{2,8})\s*(突破|跌破|站上|跌至|升至)\s*([0-9,]+(?:\.\d+)?)"
)
_ASSET_SYMBOLS = {"黄金": "GOLD", "白银": "SILVER", "比特币": "BTC", "以太坊": "ETH", "以太币": "ETH"}
_IMAGE_TOOL = re.compile(r"image (?:model|generat|edit)|图像(?:生成|模型)|[修改]图|拆图层", re.I)
_WORK_AGENT = re.compile(
    r"\bai agents?\b|virtual co-workers?|(?:agents?|assistants?).{0,45}\bwork\b|"
    r"工作助手|AI\s*(?:助手|同事|代理)|代理.{0,45}(?:Workspace|云盘|工作空间)", re.I
)
_PRODUCT_REVIEW = re.compile(r"上手|实测|教学|教程|怎么用|\bhow to\b|\bhands[ -]on\b|\breviews?\b", re.I)
_PRODUCT_LAUNCH = re.compile(r"推出|开放|登场|launch|roll(?:s|ing)? out|introduc|unveil", re.I)
_CJK = re.compile(r"[\u4e00-\u9fff]")
_NANO_BANANA = re.compile(
    r"(?<![a-z0-9])nano\s+banana\s+(\d+(?:\.\d+)*)(?:\s+(pro|mini|ultra))?(?![a-z0-9])", re.I
)
_MINIS = re.compile(r"(?<![a-z0-9])minis(?![a-z0-9])", re.I)
_GOOGLE_BRAND = re.compile(r"(?<![a-z0-9])(?:google|gemini)(?![a-z0-9])|谷歌", re.I)


# A publisher, launch event or repeated lead can dominate the similarity score.
# These anchors only veto contradictory pairs. A shared product alone is never
# enough to join two reports about different incidents.
_PRODUCT_ANCHOR = re.compile(
    r"(?<![a-z0-9])(?P<name>nano\s+banana|medgemma|gemini\s+transcribe|gemini\s+live|"
    r"pixel(?:\s+watch)?|apple\s+(?:watch|pay|pencil|tv|music|vision)|app\s+store|"
    r"muse\s+(?:realtime\s+voice|glimmer)|gta|airpods(?:\s+pro)?|iphone|ipad(?:os)?|macbook|ios|chatgpt|gpt|dall-e|"
    r"claude\s+(?:code|opus|sonnet|haiku)|galaxy\s+[sz]|surface\s+(?:pro|laptop))"
    r"(?:[\s\-‑–]*(?:series\s+)?(?P<version>\d+(?:\.\d+)*))?(?![a-z0-9])",
    re.I,
)
_APPLE_PAY_INSTALLMENTS = re.compile(r"pay later|pay in \d|分期|先买后付", re.I)
_APPLE_PAY_DEALS = re.compile(r"\d+\s*%\s*off|discount|折扣|满减", re.I)


def _product_constraints(title: str) -> dict[str, str]:
    match = _PRODUCT_ANCHOR.search(title)
    if not match:
        return {}
    family = " ".join(match["name"].lower().split())
    if family == "chatgpt":
        family = "gpt"
    constraints = {"product_family": family}
    if match["version"]:
        constraints["product_version"] = match["version"]
    if family == "apple pay":
        if _APPLE_PAY_INSTALLMENTS.search(title):
            constraints["payment_feature"] = "installments"
        elif _APPLE_PAY_DEALS.search(title):
            constraints["payment_feature"] = "discount"
    return constraints


# Repeated feed templates can share almost the entire lead. Extract only
# explicit slots, used as vetoes at both clustering stages and after translation.
_FIXTURE = re.compile(
    r"(?:^|[【\[:])\s*([\u4e00-\u9fff]{2,12})\s*(?:vs\.?|对阵|對陣)\s*"
    r"([\u4e00-\u9fff]{2,12})(?=[】\]\s,:。]|$)"
)
_TEAM_ALIAS = {"公鹿": "雄鹿", "溜马": "步行者", "暴龙": "猛龙", "灰狼": "森林狼",
               "快艇": "快船", "独行侠": "小牛", "塞尔提克": "凯尔特人"}
_SYMPTOM_GUIDE = re.compile(
    r"^([\u4e00-\u9fff]{2,16}?)的?(?:早期|初期|晚期|常见|常見|典型)?的?症[状狀](?:有哪|是什|[?:])"
)
_MAKES = {
    "本田": "honda", "马自达": "mazda", "馬自達": "mazda", "极氪": "zeekr", "極氪": "zeekr",
    "蔚来": "nio", "蔚來": "nio", "比亚迪": "byd", "比亞迪": "byd", "小鹏": "xpeng",
    "特斯拉": "tesla", "丰田": "toyota", "宝马": "bmw", "奥迪": "audi", "日产": "nissan",
}
_VEHICLE = re.compile(
    r'^[“"「【]?(?:(?:20\d\d|all-new|new|全新|新款|改款)\s*){0,2}('
    + "|".join(sorted(set(_MAKES) | set(_MAKES.values()))) + r")(?![a-z])"
    r"(?:\s*(model\s*[3sxy]|[a-z]{1,4}-?\d{1,3}[a-z]?|[a-z]{1,3}-[a-z]|\d{3})(?![a-z0-9]))?"
)
_VEHICLE_CONTEXT = re.compile(r"休旅|开卖|開賣|上市|预售|預售|新车|新車|车款|車款|launch|presales?|pre-sales?|unveil")


def _template_subject(title: str) -> dict[str, str]:
    text = unicodedata.normalize("NFKC", title[:200]).lower()
    if re.search(r"nba|直播|常规赛|篮球|足球|联赛|锦标赛", text) and (match := _FIXTURE.search(text)):
        teams = sorted(_TEAM_ALIAS.get(team, team) for team in match.groups())
        return {"matchup": "/".join(teams)}
    if guide := _SYMPTOM_GUIDE.match(text):
        return {"condition": guide[1]}
    if market := re.match(r"^([a-z ]{2,30}) box office:", text):
        return {"box_office_market": market[1]}
    if payout := re.search(r"\bdeclares (?:a )?\$(\d+(?:\.\d+)?) (?:quarterly )?dividend\b", text):
        amount = payout[1]
        return {"dividend_usd": amount.rstrip("0").rstrip(".") if "." in amount else amount}
    # A competitor in the second half of a headline is not its subject.
    if _VEHICLE_CONTEXT.search(text) and (vehicle := _VEHICLE.match(text)):
        make = vehicle[1]
        result = {"vehicle_make": _MAKES.get(make, make)}
        if vehicle[2]:
            result["vehicle_model"] = re.sub(r"[-\s]", "", vehicle[2])
        return result
    return {}


# Veto incompatible claims only within the same action. The first clause is
# important for roundups: a second company's purchase must not reverse the
# first company's pause. In particular, do not split thousands separators.
_CLAUSE_END = re.compile(r"[;。!、]|,(?!\d|\s*20\d\d\b)|\b(?:while|whereas|but|as)\b|但|而")
_PAUSE = r"(?:(?:[暂暫]停|停止|取消|放[弃棄])了?|[没沒]有|未[曾能]?|不再|否[认認])\s*"
_NEGATED = (r"(?:\b(?:not(?: yet)?|skips?|skipped|pauses?|paused|halts?|halted|stops?|stopped|"
            r"suspends?|suspended|cancels?|cancelled|canceled)|n['’]t(?: yet)?)\s+")
_CLAIM_PREFIX = rf"(?P<negative>{_PAUSE}|{_NEGATED})?"
_CLAIM_PATTERNS = {
    "launch_claim": re.compile(
        _CLAIM_PREFIX + r"(?:发布(?!会|會)|推出|\b(?:launch(?:es|ed|ing)?|unveil(?:s|ed|ing)?|release[sd]?)\b)", re.ASCII
    ),
    "delivery_claim": re.compile(
        _CLAIM_PREFIX + r"(?:交付|发[货貨]|\b(?:deliver(?:s|ed|ing)?|ship(?:s|ped|ping)?)\b)", re.ASCII
    ),
}
for _symbol, _asset in (("btc", r"(?:比特[币幣]|\b(?:bitcoin|btc)\b)"),
                        ("eth", r"(?:以太(?:坊|[币幣])|\b(?:ether|ethereum|eth)\b)")):
    _CLAIM_PATTERNS[_symbol + "_purchase"] = re.compile(
        _CLAIM_PREFIX +
        rf"(?:(?:增持|新增|[买買购購]入|\b(?:buys?|bought|buying|purchases?|purchased|purchasing|adds?|added)\b)"
        rf"\s*(?:\d[\d,.]*\s*[枚个個]?\s*)?{_asset}|{_asset}\s+purchases?\b)", re.ASCII
    )
_PRODUCTION_STOP = re.compile(
    r"停[产產]|(?:[暂暫]停|停止)生[产產]|\b(?:halts?|halted|pauses?|paused|suspends?|suspended) production\b"
)
_PRODUCTION_RESUME = re.compile(r"[复復][产產]|恢[复復]生[产產]|\b(?:resumes?|resumed|restarts?|restarted) production\b")
_TRADE = re.compile(r"\b(?:buys?|bought|purchases?|purchased|sells?|sold|acquires?|acquired)\b|增持|[减減]持|[买買]入|[卖賣]出|收[购購]")
_MONTHS = "jan feb mar apr may jun jul aug sep oct nov dec".split()
_EVENT_DATE = re.compile(
    r"\bon\s+(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|"
    r"aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\.?\s+"
    r"(\d{1,2})(?:st|nd|rd|th)?\b(?:,?\s+(20\d\d)\b)?"
    r"|(?:(20\d\d)年)?(\d{1,2})月(\d{1,2})[日号號]"
    r"|(?<!\d)(20\d\d)-(\d{2})-(\d{2})(?!\d)"
)


# Only compare explicitly named strike locations. A common prediction
# platform or a passing country mention cannot identify the event.
_STRIKE_PLACES = {
    "古巴": "cuba", "伊朗": "iran", "伊拉克": "iraq", "叙利亚": "syria", "敘利亞": "syria",
    "黎巴嫩": "lebanon", "也门": "yemen", "葉門": "yemen", "乌克兰": "ukraine",
    "烏克蘭": "ukraine", "以色列": "israel",
}
_STRIKE_PLACE = re.compile(
    r"\b(?:" + "|".join(sorted(set(_STRIKE_PLACES.values()))) + r")\b|" + "|".join(_STRIKE_PLACES), re.ASCII
)
_STRIKE_EN = r"(?:air[ -]?)?strikes?"
_STRIKE_ZH = r"(?:空[袭襲]|[轰轟]炸|打[击擊])"
_STRIKE = re.compile(rf"\b{_STRIKE_EN}\b|{_STRIKE_ZH}", re.ASCII)
_STRIKE_CONTEXT = re.compile(
    rf"\b{_STRIKE_EN} (?:on|in|against) §|\bthe § {_STRIKE_EN}\b|"
    rf"{_STRIKE_ZH}§|(?:[对對]§(?:的|[发發][动動])?|§遭(?:到)?){_STRIKE_ZH}", re.ASCII,
)


def _action_constraints(title: str) -> dict[str, str]:
    text = unicodedata.normalize("NFKC", title[:240]).lower().translate(_FINANCE_FOLD)
    if "?" in text:
        return {}
    lead = _CLAUSE_END.split(text, maxsplit=1)[0]
    result = {}
    if _STRIKE.search(text):
        places = {_STRIKE_PLACES.get(p, p) for p in _STRIKE_PLACE.findall(text)}
        if len(places) == 1 and _STRIKE_CONTEXT.search(_STRIKE_PLACE.sub("§", text)):
            result["strike_location"] = places.pop()
    for key, pattern in _CLAIM_PATTERNS.items():
        claims = {bool(m["negative"]) for m in pattern.finditer(lead)}
        if len(claims) == 1:
            result[key] = "negative" if True in claims else "positive"
    stopped = bool(_PRODUCTION_STOP.search(lead))
    resumed = bool(_PRODUCTION_RESUME.search(lead))
    if stopped != resumed and not re.search(r"\bnot\b|n['’]t|未|[没沒]有|否[认認]", lead):
        result["production"] = "stop" if stopped else "resume"

    # Dates are vetoes for explicit transactions or deliveries only. Ignore
    # ranges, comparisons, unrelated numbers and the feed publication date.
    delivery = "delivery_claim" in result
    trade = bool(_TRADE.search(lead)) or any(k.endswith("_purchase") for k in result)
    if delivery == trade or re.search(r"\b(?:from|until|between|through)\b|至|以来|[–—]", lead):
        return result
    dates = list(_EVENT_DATE.finditer(lead))
    if len(dates) == 1 and not re.match(r"\s*(?:-|to\b|到|或|and\b)", lead[dates[0].end():]):
        name, day, year, cy, cm, cd, iy, im, iday = dates[0].groups()
        year = year or cy or iy
        month = _MONTHS.index(name[:3]) + 1 if name else int(cm or im)
        try:
            stamp = date(int(year or 2000), month, int(day or cd or iday))
        except ValueError:
            return result
        kind = "delivery" if delivery else "trade"
        result[kind + "_day"] = stamp.isoformat()[5:]
        if year:
            result[kind + "_year"] = year
    return result


def action_conflict(left_title: str, right_title: str) -> bool:
    """Flag possible differences in action or date, without judging which report is right."""
    return _conflicting_subjects(_action_constraints(left_title), _action_constraints(right_title))


def _headline_subject(title: str) -> dict[str, str]:
    title = title.strip().translate(_FINANCE_FOLD)
    financial = _financial_subject(title)
    if financial:
        return financial
    stock = _STOCK_QUOTE.match(title)
    if stock:
        return {"quote": "stock:" + (stock[2] or stock[1]).upper()}
    quote = _MARKET_QUOTE.match(title)
    if quote:
        return {"quote": _ASSET_SYMBOLS.get(quote[1], quote[1]),
                "crossing": quote[2] + quote[3].replace(",", "")}
    # Recurring columns, fund distributions and insider trades have almost
    # identical headlines, but the edition, fund or insider can change.
    issue = re.search(r"第\s*(\d+)\s*期|\badvent day (\d+)\b", title, re.I)
    if issue:
        return {"edition": issue[1] or issue[2]}
    fund = re.match(r"^(.{2,100}? ETF) declares\b", title, re.I)
    if fund:
        return {"fund": fund[1].lower()}
    trade = re.match(r"^(.{2,60}?)(?:出售|斥资|减持|增持).{0,40}?公司股票", title)
    if trade:
        return {"insider": trade[1].lower()}
    # Currency units and asset names alone would make differently sized
    # transfers almost identical. Use only unambiguous transaction amounts.
    amounts = re.findall(r"\$\s*(\d+(?:\.\d+)?)\s*(million|billion|[mb])\b", title, re.I)
    if len(amounts) == 1 and re.search(r"\b(?:mov(?:es?|ed)|transfers?|transferred|sent)\b", title, re.I):
        value, unit = amounts[0]
        return {"transfer": value + unit[0].lower()}
    # A role or venue is shared context, not evidence that two headlines
    # describe the same action. Veto only when *both* actions are explicit.
    action = [kind for kind, pattern in _DISTINCT_ACTIONS if pattern.search(title)]
    image = bool(_IMAGE_TOOL.search(title))
    agent = bool(_WORK_AGENT.search(title))
    subject = _product_constraints(title)
    if image != agent:
        subject["product_kind"] = "image" if image else "work_agent"
    edition = _NANO_BANANA.search(title)
    if edition:
        subject["product_id"] = "nano-banana-" + "-".join(part.lower() for part in edition.groups() if part)
    elif agent and _MINIS.search(title) and _GOOGLE_BRAND.search(title):
        subject["product_id"] = "google-minis"
        subject["product_family"] = "google-minis"
    if subject:
        if _PRODUCT_REVIEW.search(title):
            subject["product_story"] = "review"
        elif _PRODUCT_LAUNCH.search(title):
            subject["product_story"] = "launch"
    if not subject.get("product_family"):
        # Unknown names in parallel launch templates. Do not infer a product
        # from the vendor or a generic word such as "new".
        launch = re.search(r"(?:推出|发布|开放|launch(?:es)? |unveils? |introduces? )\s*[“‘\"]?([A-Z][a-zA-Z0-9-]{2,})", title)
        if launch and launch[1].lower() not in {"the", "new", "its", "api", "app", "pro"}:
            subject["launch_name"] = launch[1].lower()
    # Product directories often reuse identical descriptions after the
    # project name, and TV feeds reuse season and release boilerplate.
    project = re.match(r"^([A-Za-z][\w./-]{1,42})[:：]", title)
    if project and re.search(r"open.source|agents?\b|developer tools?|智能体|开源", title, re.I):
        subject["project"] = project[1].lower()
    work = re.findall(r"《([^《》]{2,60})》", title)
    if len(work) == 1 and re.search(r"动画|电影|开播|上映|剧场版", title):
        # A translated subtitle can differ. Prefer the Chinese work name.
        name = re.search(r"[\u4e00-\u9fff]{2,}", work[0])
        if name:
            subject["work"] = name[0].removesuffix("剧场版")
    subject.update(_template_subject(title))
    subject.update(_action_constraints(title))
    if len(action) == 1:
        subject["action"] = action[0]
    return subject


_DISTINCT_ACTIONS = (
    ("departure", re.compile(r"\b(?:parting ways|step(?:s|ping)? down|resigns?|quits?)\b|离职|离任", re.I)),
    ("penalty", re.compile(r"\b(?:fined?|punish(?:es|ed)?|found guilty|penalt(?:y|ies))\b|罚款|处罚", re.I)),
    ("prediction", re.compile(r"\b(?:prediction market (?:bets?|odds)|odds of)\b|赔率", re.I)),
    ("open-source", re.compile(r"\bopen[ -]sources?\b|开源", re.I)),
    ("defect", re.compile(r"\b(?:bugs?|flaws?|vulnerabilit(?:y|ies))\b|漏洞|缺陷", re.I)),
    ("sanctions", re.compile(r"\bblacklist|\bsanctions?\b|黑名单|制裁", re.I)),
    ("comedy", re.compile(r"\bSNL\b|\bparody\b|周六夜现场|恶搞", re.I)),
    ("approved", re.compile(r"\b(?:confirms?|approves?)\b|批准|确认提名|确认.{0,10}委员", re.I)),
    ("rejected", re.compile(r"\b(?:rejects?|blocks?|vetoes?)\b|否决|驳回", re.I)),
)


def _conflicting_subjects(left: dict[str, str], right: dict[str, str]) -> bool:
    return any(key in right and right[key] != value for key, value in left.items())


# Require evidence in the titles *as well as* in the weighted vectors. This
# stops shared feed introductions, tags and column names from becoming news.
_TOPIC_PHRASES = re.compile(
    r"\b(?:wall street|today in history|ai agents?|senate hearing|google deepmind|"
    r"google research|claude code|openai codex|artificial intelligence|nba|wants? to)\b|"
    r"华尔街|历史上的今天|人工智能|智能体|大模型|独立游戏|开发者|公司股票", re.I | re.ASCII
)


def _event_terms(title: str) -> set[str]:
    # A stream directory can repeat the same viewing instructions for
    # unrelated teams. Do not count these or its publisher as title evidence.
    if "直播" in title and "nba" in title.lower():
        title = re.sub(r"直播网?|(?:免费)?(?:在线|线上)(?:观看|转播|看)?| - [^ -]+$", " ", title)
    words = set()
    for token in _SCAN_RE.findall(_TOPIC_PHRASES.sub(" ", _clean_text(title).lower())):
        if _CJK.match(token):
            words.update(token[k:k+2] for k in range(len(token)-1) if token[k:k+2] not in _ZH_STOPWORDS)
        elif token[0].isalpha():
            for part in token.split("-"):
                if len(part) > 1 and part not in _EN_STOPWORDS and part not in ("ai", "agent", "agents", "jr", "sr", "million", "billion"):
                    if len(part) >= 6 and part.endswith("ian"):
                        part = part[:-1]  # Serbia and Serbian
                    words.add(_stem_en(part))
    return words


def _title_support(left: set[str], right: set[str], english: bool) -> bool:
    common = left & right
    if len(common) < 2:
        return bool(left and left == right)
    if english:
        # Two words can describe just a place or a person. Longer stories
        # need an additional event term. A short headline naming both sides
        # of a merger can omit the word "merger" (e.g. a follow-up).
        smaller = min(len(left), len(right))
        if smaller <= 3 and len(common) == smaller:
            return True
        if "merg" in left or "merg" in right:
            if "merg" not in common and smaller <= 4 and len(common) >= 2:
                return True
            if "merg" in common and len(common) >= 3:
                return True
        if len(common) < 3:
            return False
        if len(common) == 3:
            return len(common) / smaller >= .42 and len(common) / max(len(left), len(right)) >= .27
        return len(common) / smaller >= .35
    if len(common) == 2 and all(_CJK.match(w) for w in common):
        # Two overlapping bigrams often represent just one person's name.
        return min(len(left), len(right)) <= 5
    return True


# ---------------------------------------------------------------------------
# Sparse TF-IDF Vectorization & Similarity
# ---------------------------------------------------------------------------

SparseVec = dict[str, float]


def _build_tfidf_vectors(
    raw_tfs: list[dict[str, float]],
    n_docs: int,
    max_df_ratio: float = 0.55,
) -> tuple[list[SparseVec], dict[str, int]]:
    df: dict[str, int] = {}
    for tf in raw_tfs:
        for term in tf:
            df[term] = df.get(term, 0) + 1

    max_df = max(2, int(max_df_ratio * n_docs)) if n_docs > 12 else n_docs
    idf_map: dict[str, float] = {}
    for term, d in df.items():
        if d <= max_df:
            idf_map[term] = math.log(1.0 + (n_docs + 1.0) / (d + 0.5))

    vectors: list[SparseVec] = []
    for tf in raw_tfs:
        vec: SparseVec = {}
        sq_norm = 0.0
        for term, cnt in tf.items():
            idf = idf_map.get(term)
            if idf is None:
                continue
            w = math.log1p(cnt) * idf
            vec[term] = w
            sq_norm += w * w
        if sq_norm > 0.0:
            inv_norm = 1.0 / math.sqrt(sq_norm)
            for term in vec:
                vec[term] *= inv_norm
        vectors.append(vec)
    return vectors, df


def _cosine(v1: SparseVec, v2: SparseVec) -> float:
    if not v1 or not v2:
        return 0.0
    if len(v1) > len(v2):
        v1, v2 = v2, v1
    s = 0.0
    for k, w in v1.items():
        w2 = v2.get(k)
        if w2 is not None:
            s += w * w2
    return s


def _build_inv_index(
    vecs: list[SparseVec],
    df_map: dict[str, int],
    max_cand_df: int,
) -> dict[str, list[tuple[int, float]]]:
    """Build inverted postings for terms occurring in [2, max_cand_df] documents."""
    inv: dict[str, list[tuple[int, float]]] = defaultdict(list)
    for idx, v in enumerate(vecs):
        for t, w in v.items():
            d = df_map[t]
            if 2 <= d <= max_cand_df:
                inv[t].append((idx, w))
    return inv


def _accumulate_dots(
    vec: SparseVec,
    inv: dict[str, list[tuple[int, float]]],
    idx: int,
) -> dict[int, float]:
    """Accumulate sparse dot products against documents with index > idx."""
    dots: dict[int, float] = {}
    if not vec:
        return dots
    for t, wi in vec.items():
        postings = inv.get(t)
        if postings:
            for j, wj in postings:
                if j > idx:
                    dots[j] = dots.get(j, 0.0) + wi * wj
    return dots


def _build_centroids(
    cluster_ids: list[int],
    members: list[list[int]],
    vecs: list[SparseVec],
) -> dict[int, SparseVec]:
    """Compute L2-normalized mean centroid vectors for multi-article clusters."""
    centroids: dict[int, SparseVec] = {}
    for c in cluster_ids:
        acc: dict[str, float] = {}
        for m in members[c]:
            for t, w in vecs[m].items():
                acc[t] = acc.get(t, 0.0) + w
        sq = sum(w * w for w in acc.values())
        if sq > 0.0:
            inv_n = 1.0 / math.sqrt(sq)
            centroids[c] = {t: w * inv_n for t, w in acc.items()}
        else:
            centroids[c] = {}
    return centroids


def _combined_sim(
    c_uni: float,
    c_lead: float,
    c_ent: float,
    c_bi: float,
    has_ent: bool,
    has_bi: bool,
) -> float:
    """Blend lexical, lead/cross-lead, bigram, and lexically-gated entity similarities."""
    lead_or_uni = c_lead if c_lead > c_uni else c_uni
    if has_bi:
        bi_or_uni = c_bi if c_bi > c_uni else c_uni
        c_lex = 0.72 * c_uni + 0.18 * lead_or_uni + 0.10 * bi_or_uni
    else:
        c_lex = 0.82 * c_uni + 0.18 * lead_or_uni
    if has_ent:
        # Prevent entity-only merges when underlying event/action lexical overlap is low
        ent_gate = 1.0 if c_lex >= 0.12 else (c_lex / 0.12)
        eff_ent = c_ent if c_ent <= 1.5 * c_lex else (1.5 * c_lex)
        return 0.78 * c_lex + 0.22 * ent_gate * eff_ent
    return c_lex


def _centroid_sim(
    u1: SparseVec,
    l1: SparseVec,
    e1: SparseVec,
    b1: SparseVec,
    u2: SparseVec,
    l2: SparseVec,
    e2: SparseVec,
    b2: SparseVec,
) -> float:
    """Compute multi-view centroid similarity including lead and cross-lead views."""
    cu = _cosine(u1, u2)
    cl = _cosine(l1, l2)
    if 0.05 <= cu < 0.25:
        c_cross1 = _cosine(l1, u2)
        c_cross2 = _cosine(u1, l2)
        c_cross = 0.85 * (c_cross1 if c_cross1 > c_cross2 else c_cross2)
        best_lead = cl if cl > c_cross else c_cross
    else:
        best_lead = cl
    has_e = bool(e1 and e2)
    has_b = bool(b1 and b2)
    ce = _cosine(e1, e2) if has_e else 0.0
    cb = _cosine(b1, b2) if has_b else 0.0
    return _combined_sim(cu, best_lead, ce, cb, has_ent=has_e, has_bi=has_b)


# ---------------------------------------------------------------------------
# NewsDeduplicator (Average-Linkage HAC with Cohesion Guard)
# ---------------------------------------------------------------------------


class NewsDeduplicator:
    """Clusters multi-source news articles reporting the same real-world event."""

    def __init__(
        self,
        threshold: float = 0.180,
        min_link_density: float = 0.55,
        min_edge_sim: float = 0.105,
        centroid_threshold: float = 0.210,
        subcluster_threshold: float = 0.250,
    ) -> None:
        self.threshold = threshold
        self.min_link_density = min_link_density
        self.min_edge_sim = min_edge_sim
        self.centroid_threshold = centroid_threshold
        self.subcluster_threshold = subcluster_threshold

    def cluster(self, items: list[NewsItem]) -> list[EventCluster]:
        n = len(items)
        if n == 0:
            return []
        if n == 1:
            it = items[0]
            return [
                EventCluster(
                    cluster_id=f"ev_{it.id}",
                    representative_id=it.id,
                    member_ids=(it.id,),
                    signal_score=1.0,
                )
            ]

        uni_tfs: list[dict[str, float]] = []
        lead_tfs: list[dict[str, float]] = []
        ent_tfs: list[dict[str, float]] = []
        bi_tfs: list[dict[str, float]] = []
        titles = [it.title.strip().translate(_FINANCE_FOLD) for it in items]
        terms = [_event_terms(t) for t in titles]
        for it, title in zip(items, titles):
            u_tf, l_tf, e_tf, b_tf = _extract_doc_terms(title, it.text.translate(_FINANCE_FOLD))
            uni_tfs.append(u_tf)
            lead_tfs.append(l_tf)
            ent_tfs.append(e_tf)
            bi_tfs.append(b_tf)

        uni_vecs, df_uni = _build_tfidf_vectors(uni_tfs, n, max_df_ratio=1.0)
        lead_vecs, _ = _build_tfidf_vectors(lead_tfs, n, max_df_ratio=1.0)
        ent_vecs, df_ent = _build_tfidf_vectors(ent_tfs, n, max_df_ratio=1.0)
        bi_vecs, _ = _build_tfidf_vectors(bi_tfs, n, max_df_ratio=1.0)

        subjects = [_headline_subject(title) for title in titles]
        cjk_titles = [bool(_CJK.search(it.title)) for it in items]
        max_cand_df = n
        inv_uni = _build_inv_index(uni_vecs, df_uni, max_cand_df)
        inv_ent = _build_inv_index(ent_vecs, df_ent, max_cand_df)

        # Accumulate exact cosines across views via inverted indices
        edge_sim: dict[tuple[int, int], float] = {}
        min_edge = self.min_edge_sim
        store_edge = min(min_edge, 0.07)
        for idx in range(n):
            u_dots = _accumulate_dots(uni_vecs[idx], inv_uni, idx)
            e_dots = _accumulate_dots(ent_vecs[idx], inv_ent, idx)

            cand_js = set(u_dots.keys()) | set(e_dots.keys())
            uvi = uni_vecs[idx]
            lvi = lead_vecs[idx]
            evi = ent_vecs[idx]
            bvi = bi_vecs[idx]
            for j in cand_js:
                c_uni = u_dots.get(j, 0.0)
                c_ent = e_dots.get(j, 0.0)
                if subjects[idx] and subjects[j] and _conflicting_subjects(subjects[idx], subjects[j]):
                    continue
                # A shared publisher or umbrella brand cannot identify a specific product.
                named_product_match = (
                    "product_id" in subjects[idx]
                    and subjects[idx]["product_id"] == subjects[j].get("product_id")
                    and (cjk_titles[idx] or cjk_titles[j])
                    and subjects[idx].get("product_story") != "review"
                    and subjects[j].get("product_story") != "review"
                )
                if not named_product_match and titles[idx] and titles[j] and titles[idx] != titles[j]:
                    same_quote = "crossing" in subjects[idx] and "crossing" in subjects[j]
                    english = not (cjk_titles[idx] or cjk_titles[j])
                    if not same_quote and not _title_support(terms[idx], terms[j], english):
                        continue
                if c_uni < 0.05 and c_ent < 0.14 and not named_product_match:
                    continue
                lvj = lead_vecs[j]
                c_lead = _cosine(lvi, lvj)
                if 0.05 <= c_uni < 0.22:
                    c_cross1 = _cosine(lvi, uni_vecs[j])
                    c_cross2 = _cosine(uvi, lvj)
                    c_cross = 0.85 * (c_cross1 if c_cross1 > c_cross2 else c_cross2)
                    best_lead = c_lead if c_lead > c_cross else c_cross
                else:
                    best_lead = c_lead
                bvj = bi_vecs[j]
                c_bi = _cosine(bvi, bvj) if (bvi and bvj and c_uni >= 0.05) else 0.0
                sim = _combined_sim(
                    c_uni,
                    best_lead,
                    c_ent,
                    c_bi,
                    has_ent=bool(evi and ent_vecs[j]),
                    has_bi=bool(bvi and bvj),
                )
                if named_product_match:
                    sim = max(sim, 0.55)
                if sim >= store_edge:
                    edge_sim[(idx, j)] = sim

        # Average-Linkage HAC with link-density guard against transitive chaining
        active = [True] * n
        members: list[list[int]] = [[i] for i in range(n)]
        adj_sum: list[dict[int, float]] = [defaultdict(float) for _ in range(n)]
        adj_cnt: list[dict[int, int]] = [defaultdict(int) for _ in range(n)]

        heap: list[tuple[float, int, int]] = []
        thr = self.threshold
        for (i, j), s in edge_sim.items():
            adj_sum[i][j] = s
            adj_sum[j][i] = s
            if s >= min_edge:
                adj_cnt[i][j] = 1
                adj_cnt[j][i] = 1
            if s >= thr:
                heapq.heappush(heap, (-s, i, j))

        min_dens = self.min_link_density
        while heap:
            neg_avg, u, v = heapq.heappop(heap)
            if not (active[u] and active[v]) or u == v:
                continue
            avg_s = -neg_avg
            if avg_s < thr:
                break

            cur_sum = adj_sum[u].get(v, 0.0)
            denom = len(members[u]) * len(members[v])
            exact_avg = cur_sum / denom
            if abs(exact_avg - avg_s) > 1e-9 or exact_avg < thr:
                continue

            if denom > 1 and (adj_cnt[u].get(v, 0) / denom) < min_dens:
                continue

            if subjects[u] and subjects[v] and _conflicting_subjects(subjects[u], subjects[v]):
                continue
            if (len(members[u]), -u) < (len(members[v]), -v):
                u, v = v, u

            subjects[u].update(subjects[v])
            active[v] = False
            members[u].extend(members[v])
            members[v].clear()

            for w in list(adj_sum[v].keys()):
                if w == u or not active[w]:
                    continue
                adj_sum[u][w] += adj_sum[v][w]
                adj_sum[w][u] = adj_sum[u][w]
                c_vw = adj_cnt[v].get(w, 0)
                if c_vw:
                    adj_cnt[u][w] += c_vw
                    adj_cnt[w][u] = adj_cnt[u][w]
                del adj_sum[w][v]
                adj_cnt[w].pop(v, None)

            adj_sum[u].pop(v, None)
            adj_cnt[u].pop(v, None)
            adj_sum[v].clear()
            adj_cnt[v].clear()

            su = len(members[u])
            for w, s_sum in adj_sum[u].items():
                if not active[w]:
                    continue
                new_avg = s_sum / (su * len(members[w]))
                if new_avg >= thr:
                    a, b = (u, w) if u < w else (w, u)
                    heapq.heappush(heap, (-new_avg, a, b))

        # Stage 2a: Sub-cluster Centroid-Verified Merge (using exact HAC adj_sum/adj_cnt)
        multi_clusters = [c for c in range(n) if active[c] and len(members[c]) >= 2]
        if len(multi_clusters) >= 2:
            cent_uni = _build_centroids(multi_clusters, members, uni_vecs)
            cent_lead = _build_centroids(multi_clusters, members, lead_vecs)
            cent_ent = _build_centroids(multi_clusters, members, ent_vecs)
            cent_bi = _build_centroids(multi_clusters, members, bi_vecs)
            merge_cands: list[tuple[float, int, int]] = []
            min_cross_avg = thr * 0.72
            sub_thr = self.subcluster_threshold
            for i_idx, c1 in enumerate(multi_clusters):
                k1 = len(members[c1])
                for c2 in multi_clusters[i_idx + 1 :]:
                    k2 = len(members[c2])
                    denom = k1 * k2
                    cross_sum = adj_sum[c1].get(c2, 0.0)
                    cross_cnt = adj_cnt[c1].get(c2, 0)
                    if (cross_cnt / denom) < min_dens or (cross_sum / denom) < min_cross_avg:
                        continue
                    c_sim = _centroid_sim(
                        cent_uni[c1],
                        cent_lead[c1],
                        cent_ent[c1],
                        cent_bi[c1],
                        cent_uni[c2],
                        cent_lead[c2],
                        cent_ent[c2],
                        cent_bi[c2],
                    )
                    if c_sim >= sub_thr:
                        merge_cands.append((c_sim, c1, c2))
            merge_cands.sort(key=lambda x: (-x[0], x[1], x[2]))
            for _, c1, c2 in merge_cands:
                if not (active[c1] and active[c2]):
                    continue
                if _conflicting_subjects(subjects[c1], subjects[c2]):
                    continue
                if (len(members[c1]), -c1) < (len(members[c2]), -c2):
                    c1, c2 = c2, c1
                subjects[c1].update(subjects[c2])
                active[c2] = False
                members[c1].extend(members[c2])
                members[c2].clear()

        # Stage 2b: Cohesion-Verified Centroid Attachment for remaining singletons
        multi_clusters = [c for c in range(n) if active[c] and len(members[c]) >= 2]
        if multi_clusters:
            cent_uni = _build_centroids(multi_clusters, members, uni_vecs)
            cent_lead = _build_centroids(multi_clusters, members, lead_vecs)
            cent_ent = _build_centroids(multi_clusters, members, ent_vecs)
            cent_bi = _build_centroids(multi_clusters, members, bi_vecs)

            cent_thr = self.centroid_threshold
            min_direct = max(min_edge, thr * 0.65)
            min_avg_attach = thr * 0.56
            singletons = [c for c in range(n) if active[c] and len(members[c]) == 1]
            for s in singletons:
                best_c = -1
                best_score = -1.0
                su_vec = uni_vecs[s]
                sl_vec = lead_vecs[s]
                se_vec = ent_vecs[s]
                sb_vec = bi_vecs[s]
                for c in multi_clusters:
                    if subjects[s] and _conflicting_subjects(subjects[s], subjects[c]):
                        continue
                    k_c = len(members[c])
                    links = 0
                    pair_sum = 0.0
                    top1 = 0.0
                    top2 = 0.0
                    for m in members[c]:
                        pair = (s, m) if s < m else (m, s)
                        ps = edge_sim.get(pair, 0.0)
                        pair_sum += ps
                        if ps >= min_direct:
                            links += 1
                        if ps > top1:
                            top2 = top1
                            top1 = ps
                        elif ps > top2:
                            top2 = ps
                    avg_to_c = pair_sum / k_c
                    min_links = 1 if k_c <= 2 else max(2, (k_c + 2) // 3)
                    cohesion_ok = links >= min_links and avg_to_c >= min_avg_attach
                    anchor_ok = (
                        k_c >= 3
                        and top1 >= 0.235
                        and top2 >= 0.115
                        and avg_to_c >= 0.11
                    )
                    if not (cohesion_ok or anchor_ok):
                        continue
                    c_sim = _centroid_sim(
                        su_vec,
                        sl_vec,
                        se_vec,
                        sb_vec,
                        cent_uni[c],
                        cent_lead[c],
                        cent_ent[c],
                        cent_bi[c],
                    )
                    eff_cent_thr = cent_thr if cohesion_ok else 0.188
                    if c_sim >= eff_cent_thr and c_sim > best_score:
                        best_score = c_sim
                        best_c = c
                if best_c != -1:
                    subjects[best_c].update(subjects[s])
                    active[s] = False
                    members[best_c].append(s)
                    members[s].clear()

        # Assemble EventClusters with medoid representative & signal score
        clusters: list[EventCluster] = []
        for idx in range(n):
            if not active[idx]:
                continue
            mem = sorted(members[idx])
            k = len(mem)

            if k == 1:
                rep_idx = mem[0]
                cohesion = 1.0
            else:
                best_score = -1e9
                rep_idx = mem[0]
                total_pair_sim = 0.0
                for a in mem:
                    sim_sum = 0.0
                    for b in mem:
                        if a == b:
                            continue
                        pair = (a, b) if a < b else (b, a)
                        sim_sum += edge_sim.get(pair, 0.0)
                    total_pair_sim += sim_sum
                    avg_to_others = sim_sum / (k - 1)
                    title_a = items[a].title
                    boiler_pen = (
                        0.05
                        if (_BOILER_RE.search(title_a) or _PAREN_WIRE_RE.search(title_a))
                        else 0.0
                    )
                    cand_score = avg_to_others - boiler_pen
                    if cand_score > best_score:
                        best_score = cand_score
                        rep_idx = a
                cohesion = total_pair_sim / (k * (k - 1))

            sources = {items[m].source for m in mem if items[m].source}
            src_bonus = 0.25 * max(0, len(sources) - 1)
            signal_score = round(float(k) * (0.7 + 0.3 * cohesion) + src_bonus, 4)

            rep_id = items[rep_idx].id
            member_ids = tuple(items[m].id for m in mem)
            clusters.append(
                EventCluster(
                    cluster_id=f"ev_{rep_id}",
                    representative_id=rep_id,
                    member_ids=member_ids,
                    signal_score=signal_score,
                )
            )

        clusters.sort(key=lambda c: (-c.signal_score, c.representative_id))
        return clusters
