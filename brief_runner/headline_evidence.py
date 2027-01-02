"""Describe explicit reporting windows in original headlines, never infer a rule from a translation."""
from __future__ import annotations

import re
import unicodedata

# Only a single, unqualified "within …" tied to reporting counts. Avoid
# calendar arithmetic, business days, ranges, negated obligations and proposals.
_WINDOW = re.compile(
    r"(?<![\d.,一二两兩三四五六七八九十百千万至到~–—-])([1-9]\d{0,2}|[一二两兩三四五六七八九十])\s*"
    r"(天|小[时時])(?:以)?[内內]\s*(?:[须須需]|必[须須])?\s*(?:向.{1,12}?)?(?:通[报報]|上[报報]|[报報]告)"
    r"|\b(?:report|notify|disclose)\s+"
    r"(?:(?:(?:critical|major|serious|AI|safety|security|cyber)\s+){0,3}"
    r"(?:incidents?|breach(?:es)?|violations?|regulators|authorities)\s+)?"
    r"\bwithin\s+([1-9]\d{0,2}|one|two|three|four|five|six|seven|eight|nine|ten)\s+(days?|hours?)\b",
    re.I | re.ASCII,
)
_MULTIPLE = re.compile(
    r"(?:\d+|[一二两兩三四五六七八九十]+|\b(?:one|two|three|four|five|six|seven|eight|nine|ten))"
    r"\s*(?:天|小[时時]|days?\b|hours?\b)", re.I | re.ASCII,
)
_UNSURE = re.compile(
    r"[?？]|不必|无[义義][务務]|無義務|不要求|不强制|非强制|无须|無須|无需|無需|不[须須需]|不再|不得|未要求|拟|擬|建议|提[议議]|"
    r"至少|最高|最多|大?[约約](?=\s*[\d一二两兩三四五六七八九十])|超[过過]|接近|[～~–—]|\d\s*[-至到]\s*\d|"
    r"\b(?:no|not|without|never|nearly|about|less|more|may|could|propos\w*|would|might)\b", re.I | re.ASCII,
)
_NUMBERS = {word: i for i, word in enumerate("one two three four five six seven eight nine ten".split(), 1)}
_NUMBERS.update({word: i for i, word in enumerate("一二三四五六七八九十", 1)})
_NUMBERS.update({"两": 2, "兩": 2})
_COMPANY = re.compile(r"\b(?:Google|Meta|Microsoft|OpenAI|Anthropic|Apple|Amazon|NVIDIA)\b|谷歌|微[软軟]|英[伟偉][达達]", re.I | re.ASCII)
_REGULATED = re.compile(r"\b(?:regulated under|subject to|covered by)\b|受.{0,22}(?:[监監]管|[规規]管)", re.I | re.ASCII)


def reporting_window(title: str, en: bool) -> tuple[int, str] | None:
    if len(title) > 400:
        return None
    text = unicodedata.normalize("NFKC", title)
    match = _WINDOW.search(text)
    if not match or _UNSURE.search(text) or len(_MULTIPLE.findall(text)) > 1:
        return None
    num, unit = (match[1] or match[3]).lower(), (match[2] or match[4]).lower()
    count = int(num) if num.isdigit() else _NUMBERS[num]
    days = unit == "天" or unit.startswith("day")
    label = ("day" if days else "hour") + ("s" if count > 1 else "")
    return count * (24 if days else 1), (f"{count} {label}" if en else f"{count} " + ("天" if days else "小时"))


def focus(title: str, en: bool) -> str:
    if window := reporting_window(title, en):
        return f"report within {window[1]}" if en else f"{window[1]}内通报"
    if (_REGULATED.search(title) and not _UNSURE.search(title) and
            len({name.lower() for name in _COMPANY.findall(title)}) >= 2):
        return "companies covered" if en else "受监管企业"
    return ""


def window_comparison(reports: list[dict], en: bool) -> str:
    """Compare the lengths alone. The start dates and legal terms may differ."""
    pairs = [(r["source"], window) for r in reports if (window := reporting_window(r["title"], en))]
    if len(pairs) != 2:
        return ""
    (left, (hours, first)), (right, (other_hours, second)) = pairs
    if hours != other_hours or first == second or left == right:
        return ""
    text = (f"{left} gives {first} and {right} gives {second} for reporting. The durations match."
            if en else f"{left} 提到 {first}内通报，{right} 提到 {second}内通报，两者时长相同。")
    for row in reports:
        if row["source"] not in (left, right) and focus(row["title"], en):
            names = list(dict.fromkeys(_COMPANY.findall(row["title"])))
            examples = (" and " if en else "、").join(names[:2])
            text += (f" {row['source']} names companies covered, including {examples}."
                     if en else f"{row['source']} 列出 {examples} 等受监管企业。")
    return text
