#!/usr/bin/env python3
"""AI Privacy Guard — Single-File Zero-Dependency Standalone CLI (v1.0.0).
Usage: python3 pii_guard.py --clip | python3 pii_guard.py file.txt --style reversible --map vault.json
"""

from __future__ import annotations

"""AI Privacy Guard — Hardened Pure-Python Zero-Dependency PII Detection & Redaction Engine.

Evolved by Antigravity Dark Factory v2 and security-hardened against Independent Reviewer audit:
- 9 Enterprise Structured & Contextual PII Classes:
  EMAIL, PHONE, CREDIT_CARD, SSN, IBAN, BANK_ACCOUNT, IP_ADDRESS, MAC_ADDRESS, URL
- Zero external dependencies (Python 3.10+ stdlib only)
- Sub-millisecond linear-time (ReDoS-free) scanning
- Supports tag redaction ([EMAIL]), reversible placeholder redaction (<EMAIL_1> + restore),
  and partial masking (al***@acme.com, ****-****-****-1111)
"""


import ipaddress
import re
import unicodedata
from collections.abc import Collection
from dataclasses import dataclass

SUPPORTED_LABELS: tuple[str, ...] = (
    "EMAIL",
    "PHONE",
    "CREDIT_CARD",
    "SSN",
    "IBAN",
    "BANK_ACCOUNT",
    "IP_ADDRESS",
    "MAC_ADDRESS",
    "URL",
)


@dataclass(frozen=True)
class PIISpan:
    start: int
    end: int
    label: str
    text: str
    confidence: float = 1.0


# ---------------------------------------------------------------------------
# Priority / confidence hierarchy (higher wins on overlap; URL encloses all)
# ---------------------------------------------------------------------------
_CONF_URL = 0.96
_CONF_IBAN = 0.95
_CONF_EMAIL = 0.94
_CONF_IPV6 = 0.93
_CONF_IPV4 = 0.92
_CONF_MAC = 0.90
_CONF_CREDIT_CARD = 0.88
_CONF_SSN = 0.86
_CONF_PHONE = 0.82
_CONF_BANK_ACCOUNT = 0.75

# ---------------------------------------------------------------------------
# URL (case-insensitive RFC 3986 http(s):// with O(n) balanced-paren stripping)
# ---------------------------------------------------------------------------
_URL_RE = re.compile(r"(?i)https?://[^\s<>\"'`\x00-\x1f]+")
_URL_STRIP_PUNCT = frozenset(".,;:'\"!?")

# ---------------------------------------------------------------------------
# EMAIL (RFC 5321/5322 subset: no consecutive domain dots, preserves trailing '...')
# ---------------------------------------------------------------------------
_EMAIL_RE = re.compile(
    r"(?<![A-Za-z0-9._%+-])"
    r"[A-Za-z0-9_%+-]+(?:\.[A-Za-z0-9_%+-]+)*"
    r"@"
    r"(?:[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?\.)+"
    r"[A-Za-z]{2,24}"
    r"(?![A-Za-z0-9_-])"
)

# ---------------------------------------------------------------------------
# IBAN (ISO 13616 country-length table + mod-97 checksum)
# ---------------------------------------------------------------------------
_IBAN_LENGTHS: dict[str, int] = {
    "AD": 24, "AE": 23, "AL": 28, "AO": 25, "AT": 20, "AZ": 28,
    "BA": 20, "BE": 16, "BF": 28, "BG": 22, "BH": 22, "BI": 27,
    "BJ": 28, "BR": 29, "BY": 28, "CF": 27, "CG": 27, "CH": 21,
    "CI": 28, "CM": 27, "CR": 22, "CV": 25, "CY": 28, "CZ": 24,
    "DE": 22, "DJ": 27, "DK": 18, "DO": 28, "DZ": 26, "EE": 20,
    "EG": 29, "ES": 24, "FI": 18, "FK": 18, "FO": 18, "FR": 27,
    "GA": 27, "GB": 22, "GE": 22, "GI": 23, "GL": 18, "GQ": 27,
    "GR": 27, "GT": 28, "GW": 25, "HN": 28, "HR": 21, "HU": 28,
    "IE": 22, "IL": 23, "IQ": 23, "IR": 26, "IS": 26, "IT": 27,
    "JO": 30, "KM": 27, "KW": 30, "KZ": 20, "LB": 28, "LC": 32,
    "LI": 21, "LT": 20, "LU": 20, "LV": 21, "LY": 25, "MA": 28,
    "MC": 27, "MD": 24, "ME": 22, "MG": 27, "MK": 19, "ML": 28,
    "MN": 20, "MR": 27, "MT": 31, "MU": 30, "MZ": 25, "NE": 28,
    "NI": 28, "NL": 18, "NO": 15, "OM": 23, "PK": 24, "PL": 28,
    "PS": 29, "PT": 25, "QA": 29, "RO": 24, "RS": 22, "RU": 33,
    "SA": 24, "SC": 31, "SD": 18, "SE": 24, "SI": 19, "SK": 24,
    "SM": 27, "SN": 28, "SO": 23, "ST": 25, "SV": 28, "TD": 27,
    "TG": 28, "TL": 23, "TN": 24, "TR": 26, "UA": 29, "VA": 22,
    "VG": 24, "XK": 20, "YE": 30,
}
_IBAN_HEAD_RE = re.compile(r"(?<![A-Za-z0-9])[A-Z]{2}\d{2}")

# ---------------------------------------------------------------------------
# IP ADDRESS (strict RFC IPv4 + User-Agent exclusion + RFC 4291 IPv6)
# ---------------------------------------------------------------------------
_OCTET = r"(?:25[0-5]|2[0-4]\d|1\d{2}|[1-9]\d|\d)"
_IPV4_RE = re.compile(
    rf"(?<![A-Za-z0-9_]){_OCTET}\.{_OCTET}\.{_OCTET}\.{_OCTET}(?![A-Za-z0-9_])"
)
_IPV4_UA_PREFIX_RE = re.compile(
    r"(?i)\b(?:chrome|chromium|crios|edge|edg|firefox|fxios|safari|opera|opr|"
    r"webkit|applewebkit|gecko|trident|mozilla|version|android|dalvik|okhttp|curl|python)/$"
)
_IPV6_CAND_RE = re.compile(
    r"(?:[0-9a-fA-F]*:){2,}[0-9a-fA-F]*(?:\.(?:\d{1,3}\.){2}\d{1,3})?"
)
_IPV6_GLUED_PREFIX_RE = re.compile(r"(?i)(?<![A-Za-z0-9_])(?:ip|ipv6|ipaddress)$")

# ---------------------------------------------------------------------------
# MAC ADDRESS (IEEE-802 colon, hyphen, Cisco dot; consistent separators)
# ---------------------------------------------------------------------------
_MAC_COLON_RE = re.compile(
    r"(?<![A-Za-z0-9_:])(?:[0-9a-fA-F]{2}:){5}[0-9a-fA-F]{2}(?![A-Za-z0-9_]|:[0-9a-fA-F])"
)
_MAC_HYPHEN_RE = re.compile(
    r"(?<![A-Za-z0-9_-])(?:[0-9a-fA-F]{2}-){5}[0-9a-fA-F]{2}(?![A-Za-z0-9_]|-[0-9a-fA-F]{2}(?![A-Za-z0-9]))"
)
_MAC_DOT_RE = re.compile(
    r"(?<![A-Za-z0-9_.])(?:[0-9a-fA-F]{4}\.){2}[0-9a-fA-F]{4}(?![A-Za-z0-9_])"
)

# ---------------------------------------------------------------------------
# CREDIT CARD (Luhn + real IIN prefixes + consistent grouping, no 15-digit IMEI)
# ---------------------------------------------------------------------------
_CC_CAND_RE = re.compile(
    r"(?<![\dA-Za-z-])"
    r"(?:"
    r"\d{4}([- ])\d{4}\1\d{4}\1\d{4}"           # 4-4-4-4 (16 digits)
    r"|\d{4}([- ])\d{6}\2\d{5}"                 # 4-6-5 Amex (15 digits)
    r"|\d{4}([- ])\d{6}\3\d{4}"                 # 4-6-4 Diners (14 digits)
    r"|\d{4}([- ])\d{4}\4\d{4}\4\d{4}\4\d{1,3}" # 17-19 grouped
    r"|\d{13,19}"                               # compact 13-19 digits
    r")"
    r"(?![\dA-Za-z-])"
)

# ---------------------------------------------------------------------------
# SSN (US SSA rules: AAA-GG-SSSS; reject embedded hyphenated codes & glued codes)
# ---------------------------------------------------------------------------
_SSN_RE = re.compile(r"(?<![\d-])(\d{3})-(\d{2})-(\d{4})(?![A-Za-z0-9-])")
_SSN_GLUED_LABEL_RE = re.compile(
    r"(?i)\b(?:ssn|social[ \t]+security(?:[ \t]+number)?|tin|tax[ \t]*id|number)[ \t]*$"
)

# ---------------------------------------------------------------------------
# PHONE (Horizontal whitespace only [ \t] — never crosses newlines!)
# ---------------------------------------------------------------------------
_PHONE_EXT = r"(?:[ \t,]*(?:ext\.?|x|extension)[ \t]*\d{1,6})?"
_PHONE_INTL_RE = re.compile(
    rf"(?<![\d+A-Za-z_])"
    rf"(?:\(\+[1-9]\d{{0,2}}\)|\+[1-9]\d{{0,2}})(?:[ \t.-]?\(?\d{{1,5}}\)?){{1,5}}"
    rf"{_PHONE_EXT}"
    rf"(?![\dA-Za-z_%])"
)
_PHONE_PAREN_RE = re.compile(
    rf"(?<![\dA-Za-z_-])"
    rf"(?:1[ \t.-]?)?\(\d{{2,5}}\)[ \t.-]?(?:\d{{2,5}}(?:[ \t.-]\d{{2,5}}){{1,2}}|\d{{6,9}})"
    rf"{_PHONE_EXT}"
    rf"(?![\dA-Za-z_%])"
)
_PHONE_GROUPED_RE = re.compile(
    rf"(?<![\dA-Za-z_-])"
    rf"(?:"
    rf"1[- .]\d{{3}}[- .](?:\d{{3}}[- .]\d{{4}}|\d{{7}})" # 1-800-555-0199
    r"|\d{3}[- .]\d{3}[- .]\d{4}"                         # 800-555-0199, 415 555 0199
    r"|\d{2,4}[-.]\d{2,4}[- .]\d{3,5}"                    # 07.5550.0199, 03.5550 0199
    r"|\d{2,4} \d{2,4}[-.]\d{3,5}"                        # 08 5550.0199, 5550 555-0199
    r"|0\d{1,3} \d{3,4} \d{4}"                            # 020 7946 0958
    r"|0\d(?:[- .]\d{2}){4}"                              # 01 42 68 55 00
    r"|0\d{2,4}[- .]\d{5,8}"                              # 01234-567890
    r"|\d{3,5}-\d{5,8}"                                   # 555-1234567
    rf")"
    rf"{_PHONE_EXT}"
    rf"(?![\dA-Za-z_%-])"
)
_PHONE_CUE_RE = re.compile(
    r"(?i)\b(?:phone|tel(?:ephone)?|mobile|cell|fax|hotline|call|reach(?:ed)?|contact|dial)\b"
)
_PHONE_LABELED_COMPACT_RE = re.compile(
    r"(?i)\b(?:phone|tel(?:ephone)?|mobile|cell|fax|hotline)(?:[ \t]+(?:#|no\.?|number))?[ \t]*[:\-][ \t]*(\d{10,12})(?![\dA-Za-z_])"
)
_PHONE_EXT_STRIP_RE = re.compile(r"(?i)[ \t,]*(?:ext\.?|x|extension)[ \t]*\d{1,6}$")
_PHONE_PART_SPLIT_RE = re.compile(r"[- .]")
_IMEI_HYPHEN_RE = re.compile(r"^\d{2}-\d{6}-\d{6}-\d$")
_ZIP_PLUS4_RE = re.compile(r"^\d{5}-\d{4}$")
_DATE_LIKE_RE = re.compile(r"^(?:\d{4}[-.]\d{2}[-.]\d{2}|\d{2}[-.]\d{2}[-.]\d{4})$")
_YEAR_RANGE_RE = re.compile(r"(?:^(?:19|20)\d{2}[- ](?:19|20)\d{2}\b|\b(?:19|20)\d{2}-(?:19|20)\d{2}$)")
_YEAR_BUILD_RE = re.compile(r"^(?:19|20)\d{2}\.(?:0?[1-9]|1[0-2])\.\d{3,5}$")
_PHONE_NEG_LABEL_RE = re.compile(
    r"(?i)\b(?:order|invoice|ref(?:erence)?|ticket|zip|postal|tracking|serial|imei|id|build|version|release|fy|revenue|values|compare)(?:[ \t]+(?:#|no\.?))?[ \t]*[:\-]?[ \t]*$"
)
_SPACE_ONLY_4DIGIT_COL_RE = re.compile(r"^\d{4}(?: \d{4})+$")

# ---------------------------------------------------------------------------
# BANK ACCOUNT (8-17 digit candidates with strict financial context scoring; ReDoS-safe)
# ---------------------------------------------------------------------------
_BANK_CAND_RE = re.compile(r"(?<![\dA-Za-z])\d{8,17}(?![\dA-Za-z-])")

_BANK_NON_BANK_ACCOUNT_RE = re.compile(
    r"(?i)\b(?:user|employee|member|patient|student|tutor|customer|client|admin|"
    r"guest|service|staff|vendor|partner|aws|gcp|azure|github|gitlab|slack|"
    r"jira|zoom|cloud|login|support|email|test|demo)(?:'s|’s)?[ \t]+accounts?\b"
)
_BANK_CHECKING_VERB_RE = re.compile(
    r"(?i)\bchecking[ \t]+(?:the[ \t]+|a[ \t]+|an[ \t]+|our[ \t]+|your[ \t]+|my[ \t]+)?(?:order|ticket|ref|reference|record|server|code|id|status|balance|\d)"
)
_BANK_EXPLICIT_PHRASE_RE = re.compile(
    r"(?i)\b(?:(?:bank|checking|savings|loan|investment|brokerage|escrow|payroll|merchant)[ \t]+accounts?|"
    r"account[ \t]+(?:number|no\.?|#)|accts?\b|iban|routing(?:[ \t]*(?:number|no\.?|#))?|sort[ \t]+codes?)\b"
)
_BANK_STRONG_CUE_RE = re.compile(
    r"(?i)\b(?:accounts?|accts?|iban|routing|savings|brokerage|investments?|"
    r"wires?|ach|swift|bic|sort[ \t]+codes?|beneficiar(?:y|ies)|credit[ \t]+unions?|"
    r"banks?|banking|deposits?|loans?|mortgages?|payroll)\b"
)
_BANK_MOD_CUE_RE = re.compile(
    r"(?i)\b(?:transfers?|payments?|billing|statements?|balances?|remittances?|"
    r"payouts?|escrow|overdrafts?|ledgers?|treasury|direct[ \t]+debits?|standing[ \t]+orders?)\b"
)
_BANK_TRANSFER_PREP_RE = re.compile(
    r"(?i)\b(?:payments?|transfers?|wires?|deposits?|payouts?|remittances?|funds?)\b"
    r"[^.!?\n;]{0,45}\b(?:from|(?<!up )to|into|via|through)[ \t]*$"
)
_BANK_ENDING_PREFIX_RE = re.compile(r"(?i)\bending[ \t]+(?:with|in|on)[ \t]*[:\-]?[ \t]*$")
_BANK_CRYPTO_NEG_RE = re.compile(
    r"(?i)\b(?:bitcoin|litecoin|ethereum|btc|eth|crypto(?:currency)?|wallet)\b"
)
_BANK_TXN_CUE_RE = re.compile(r"(?i)\btransactions?\b")
# ReDoS-safe: single collapsed-space matching (zero adjacent \s* quantifiers!)
_BANK_IMMEDIATE_NEG_COLLAPSED_RE = re.compile(
    r"(?i)(?:"
    r"\b(?:user(?: id)?|employee(?: id)?|member(?: id)?|patient(?: id)?|"
    r"student(?: id)?|tutor(?: id)?|ref(?:erence)?(?: id)?|orders?|"
    r"tickets?|servers?|records?|medical cases?|using the code|"
    r"tracking|serial|zip(?: code)?|postal|imei|confirmation|booking|"
    r"reservation|session|invoice(?: id)?|case(?: id)?|po|sku|pid|uid|gid|"
    r"version|build|flight|gate|room|customer(?: id)?|client(?: id)?|"
    r"id|code|pin|badge|policy|claim|contract|project|asset|device|license|"
    r"receipt|batch|lot|voucher|merchant|vendor|partner|document|doc|file|"
    r"masked(?: number)?|(?:(?:credit|debit) )?card(?: number)?|"
    r"last (?:four|4) digits)"
    r"(?: (?:#|no\.?|number|num|id))?"
    r"(?: (?:is|was|are|as))?"
    r"(?: ?[:\-])?"
    r"(?: ?#)?"
    r"(?: ?['\"(\[])?$"
    r"|(?:'s|’s)(?: ['\"(\[])?$"
    r")"
)
_BANK_SUFFIX_NEG_RE = re.compile(
    r"(?i)^[ \t]*['\")\]]?[ \t]*(?:\(|-[ \t]*)?(?:user(?:[ \t]+id)?|employee|member|patient|student|tutor|ref(?:erence)?|order|ticket|server|record|case|code|id)\b"
)
_BANK_CLAUSE_NEG_RE = re.compile(
    r"(?i)\b(?:user|employee|member|patient|student|tutor|ref[ \t]*id|reference|"
    r"order|ticket|server|record|medical[ \t]+case|using[ \t]+the[ \t]+code|tracking|"
    r"serial|imei|zip|postal|invoice|sku)\b"
)
_CURRENCY_SUFFIX_RE = re.compile(
    r"^[ \t]*(?:USD|EUR|GBP|CAD|AUD|JPY|CHF|CNY|RMB|INR|HKD|SGD|NZD|SEK|NOK|DKK|%)\b"
)
_UNIT_SUFFIX_RE = re.compile(
    r"^[ \t]*(?:px|ms|kb|mb|gb|tb|kg|km|cm|mm|million|billion|thousand|units|employees)\b",
    re.IGNORECASE,
)
_CURRENCY_WORD_PREFIX_RE = re.compile(r"(?i)\b(?:USD|EUR|GBP|CHF|CAD|AUD|JPY|INR|HKD|SGD|KM)[ \t]*$")
_DATE_CUE_PREFIX_RE = re.compile(r"(?i)\b(?:date|dob|born|birth|expires?|exp)[ \t]*[:\-]?[ \t]*$")
_COMPACT_YYYYMMDD_RE = re.compile(r"^(?:19|20)\d{2}(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])$")
_BANK_DIRECT_ACCOUNT_PREFIX_RE = re.compile(
    r"(?i)\b(?:accounts?|accts?)(?: (?:#|no\.?|number|num))?(?: ?[:\-])?(?: ?\()?$"
)
_SENTENCE_SPLIT_CHARS = frozenset(".!?\n;")
_ABBREV_DOT_RE = re.compile(
    r"(?i)\b(?:no|nos|acct|ref|mr|mrs|ms|dr|prof|inc|ltd|corp|dept|vs|fig|approx|est|tel|ext)\.$"
)
_MULTI_SPACE_RE = re.compile(r"[ \t]+")


def _collapse_ws(s: str) -> str:
    return _MULTI_SPACE_RE.sub(" ", s).strip()


def _is_currency_char(ch: str) -> bool:
    return unicodedata.category(ch) == "Sc" or ch == "\u0192"


def _has_currency_prefix(text: str, s: int) -> bool:
    i = s - 1
    while i >= 0 and text[i] in (" ", "\t"):
        i -= 1
    if i >= 0 and _is_currency_char(text[i]):
        return True
    return bool(_CURRENCY_WORD_PREFIX_RE.search(text[max(0, s - 8) : s]))


def _luhn_valid(digits: str) -> bool:
    total = 0
    alt = False
    for ch in reversed(digits):
        d = ord(ch) - 48
        if alt:
            d *= 2
            if d > 9:
                d -= 9
        total += d
        alt = not alt
    return total % 10 == 0


def _valid_card_iin(digits: str) -> bool:
    n = len(digits)
    if n < 13 or n > 19:
        return False
    if n == 15:
        return digits.startswith(("34", "37"))
    if n == 14:
        p3 = int(digits[:3])
        p2 = int(digits[:2])
        return (300 <= p3 <= 305) or p2 in (36, 38, 39)
    if n == 13:
        return digits.startswith("4")
    if digits.startswith("4"):
        return True
    p2 = int(digits[:2])
    p4 = int(digits[:4])
    if 51 <= p2 <= 55 or 2221 <= p4 <= 2720:
        return True
    if p2 in (50, 56, 57, 58) or digits.startswith("6"):
        return True
    if 30 <= p2 <= 39:
        return True
    return False


def _iban_mod97_valid(iban_compact: str) -> bool:
    rearranged = iban_compact[4:] + iban_compact[:4]
    num_parts: list[str] = []
    for ch in rearranged:
        if "0" <= ch <= "9":
            num_parts.append(ch)
        else:
            num_parts.append(str(ord(ch) - 55))
    return int("".join(num_parts)) % 97 == 1


def _strip_url_trailing(url: str) -> str:
    """O(n) trailing punctuation & unbalanced bracket trimmer."""
    open_paren = url.count("(")
    close_paren = url.count(")")
    open_brack = url.count("[")
    close_brack = url.count("]")
    end = len(url)
    while end > 0:
        last = url[end - 1]
        if last in _URL_STRIP_PUNCT:
            end -= 1
        elif last == ")" and close_paren > open_paren:
            close_paren -= 1
            end -= 1
        elif last == "]" and close_brack > open_brack:
            close_brack -= 1
            end -= 1
        else:
            break
    return url[:end]


def _is_dot_boundary_ok(text: str, start: int, end: int) -> bool:
    if start >= 2 and text[start - 1] == "." and (text[start - 2].isalnum() or text[start - 2] == "."):
        return False
    if end + 1 < len(text) and text[end] == "." and (text[end + 1].isalnum() or text[end + 1] == "."):
        return False
    return True


def _detect_urls(text: str, out: list[PIISpan]) -> None:
    if "http" not in text.lower():
        return
    for m in _URL_RE.finditer(text):
        cleaned = _strip_url_trailing(m.group())
        if len(cleaned) > 8:
            s = m.start()
            e = s + len(cleaned)
            out.append(PIISpan(start=s, end=e, label="URL", text=cleaned, confidence=_CONF_URL))


def _detect_emails(text: str, out: list[PIISpan]) -> None:
    if "@" not in text:
        return
    n = len(text)
    for m in _EMAIL_RE.finditer(text):
        s, e = m.start(), m.end()
        if e < n and text[e] == ".":
            if e + 1 < n and text[e + 1].isalnum():
                continue
            # Reject malformed consecutive dots inside a domain (e.g. bob@example..com),
            # while allowing valid sentence-ending ellipses (e.g. alice@example.com...)
            if e + 2 < n and text[e + 1] == "." and text[e + 2].isalnum():
                continue
        out.append(PIISpan(start=s, end=e, label="EMAIL", text=m.group(), confidence=_CONF_EMAIL))


def _detect_ibans(text: str, out: list[PIISpan]) -> None:
    n = len(text)
    for m in _IBAN_HEAD_RE.finditer(text):
        s = m.start()
        cc = text[s : s + 2]
        target_len = _IBAN_LENGTHS.get(cc)
        if target_len is None:
            continue
        compact: list[str] = [text[s], text[s + 1], text[s + 2], text[s + 3]]
        pos = s + 4
        while pos < n and len(compact) < target_len:
            ch = text[pos]
            if ("A" <= ch <= "Z") or ("0" <= ch <= "9"):
                compact.append(ch)
                pos += 1
            elif ch in (" ", "-") and pos + 1 < n:
                nxt = text[pos + 1]
                if ("A" <= nxt <= "Z") or ("0" <= nxt <= "9"):
                    pos += 1
                else:
                    break
            else:
                break
        if len(compact) != target_len:
            continue
        if pos < n and text[pos].isalnum():
            continue
        iban_str = "".join(compact)
        if _iban_mod97_valid(iban_str):
            out.append(
                PIISpan(start=s, end=pos, label="IBAN", text=text[s:pos], confidence=_CONF_IBAN)
            )


def _try_parse_ipv6(cand: str) -> bool:
    if not cand or cand == "::":
        return False
    if cand.count(":") < 3 and not any("0" <= c <= "9" for c in cand):
        return False
    try:
        ipaddress.IPv6Address(cand)
        return True
    except ValueError:
        return False


def _detect_ips(text: str, out: list[PIISpan]) -> None:
    n = len(text)
    if "." in text:
        for m in _IPV4_RE.finditer(text):
            s, e = m.start(), m.end()
            if not _is_dot_boundary_ok(text, s, e):
                continue
            if s > 0 and text[s - 1] == "/" and _IPV4_UA_PREFIX_RE.search(text[max(0, s - 20) : s]):
                continue
            out.append(
                PIISpan(start=s, end=e, label="IP_ADDRESS", text=m.group(), confidence=_CONF_IPV4)
            )

    if text.count(":") >= 2:
        for m in _IPV6_CAND_RE.finditer(text):
            s, e = m.start(), m.end()
            cand = m.group()

            if cand.endswith(":") and not cand.endswith("::"):
                cand = cand[:-1]
                e -= 1

            # Handle leading ':' or label:IPv6 prefixes (e.g. host1:2001:db8::1, ip6:fe80::1)
            glued_ok = False
            if cand.startswith(":") and not cand.startswith("::"):
                cand = cand[1:]
                s += 1
            elif s > 0 and (text[s - 1].isalnum() or text[s - 1] == "_") and not cand.startswith("::"):
                first_colon = cand.find(":")
                stripped = cand[first_colon + 1 :] if (first_colon > 0 and not cand[first_colon:].startswith("::")) else ""
                if stripped and _try_parse_ipv6(stripped):
                    cand = stripped
                    s += first_colon + 1
                elif (
                    text[s - 1].isalpha()
                    and _IPV6_GLUED_PREFIX_RE.search(text[max(0, s - 12) : s])
                    and cand.count(":") >= 3
                    and _try_parse_ipv6(cand)
                ):
                    glued_ok = True

            if not _try_parse_ipv6(cand):
                continue
            if s > 0 and not glued_ok:
                prev = text[s - 1]
                if prev.isalnum() or prev == "_":
                    continue
                if prev == ":" and cand.startswith("::"):
                    continue
                if prev == ":" and s >= 2 and text[s - 2] == ":":
                    continue
            if e < n:
                nxt = text[e]
                if nxt.isalnum() or nxt in "_:":
                    continue
                if nxt == "." and e + 1 < n and (text[e + 1].isalnum() or text[e + 1] == "."):
                    continue
            out.append(
                PIISpan(start=s, end=e, label="IP_ADDRESS", text=cand, confidence=_CONF_IPV6)
            )


def _detect_macs(text: str, out: list[PIISpan]) -> None:
    if ":" in text:
        for m in _MAC_COLON_RE.finditer(text):
            out.append(PIISpan(m.start(), m.end(), "MAC_ADDRESS", m.group(), _CONF_MAC))
    if "-" in text:
        for m in _MAC_HYPHEN_RE.finditer(text):
            out.append(PIISpan(m.start(), m.end(), "MAC_ADDRESS", m.group(), _CONF_MAC))
    if "." in text:
        for m in _MAC_DOT_RE.finditer(text):
            s, e = m.start(), m.end()
            if _is_dot_boundary_ok(text, s, e):
                out.append(PIISpan(s, e, "MAC_ADDRESS", m.group(), _CONF_MAC))


def _detect_credit_cards(text: str, out: list[PIISpan]) -> None:
    for m in _CC_CAND_RE.finditer(text):
        s, e = m.start(), m.end()
        if not _is_dot_boundary_ok(text, s, e):
            continue
        if s > 0 and _is_currency_char(text[s - 1]):
            continue
        raw = m.group()
        digits = raw.replace("-", "").replace(" ", "")
        if not _valid_card_iin(digits):
            continue
        if _luhn_valid(digits):
            out.append(
                PIISpan(start=s, end=e, label="CREDIT_CARD", text=raw, confidence=_CONF_CREDIT_CARD)
            )


def _detect_ssns(text: str, out: list[PIISpan]) -> None:
    if "-" not in text:
        return
    for m in _SSN_RE.finditer(text):
        s, e = m.start(), m.end()
        if s > 0 and text[s - 1].isalpha():
            if not _SSN_GLUED_LABEL_RE.search(text[max(0, s - 40) : s]):
                continue
        aaa, gg, ssss = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if aaa == 0 or aaa == 666 or aaa >= 900 or gg == 0 or ssss == 0:
            continue
        out.append(PIISpan(start=s, end=e, label="SSN", text=m.group(), confidence=_CONF_SSN))


def _valid_phone_candidate(text: str, s: int, e: int, raw: str, has_plus: bool, has_paren: bool) -> bool:
    if not _is_dot_boundary_ok(text, s, e):
        return False
    if _has_currency_prefix(text, s):
        return False
    suffix = text[e : e + 14]
    if _CURRENCY_SUFFIX_RE.match(suffix) or _UNIT_SUFFIX_RE.match(suffix):
        return False
    core = _PHONE_EXT_STRIP_RE.sub("", raw)
    if _IMEI_HYPHEN_RE.match(core) or _ZIP_PLUS4_RE.match(core) or _DATE_LIKE_RE.match(core):
        return False
    digits = "".join(ch for ch in core if "0" <= ch <= "9")
    nd = len(digits)
    if has_plus:
        min_d = 7 if (" " in core or "-" in core or "(" in core or "." in core) else 8
        return min_d <= nd <= 15
    if has_paren:
        return 7 <= nd <= 13
    if not (9 <= nd <= 13):
        return False
    if _SPACE_ONLY_4DIGIT_COL_RE.match(core):
        return False
    # Reject adjacent numeric-column continuations for ANY space-containing candidate
    # (prevents multi-column tables and mixed-separator credit cards like '4111-1111 1111 1111')
    if " " in core:
        if s >= 2 and text[s - 1] == " " and text[s - 2].isdigit():
            return False
        if e + 1 < len(text) and text[e] == " " and text[e + 1].isdigit():
            return False
    if _PHONE_NEG_LABEL_RE.search(text[max(0, s - 30) : s]):
        return False
    has_phone_cue = bool(_PHONE_CUE_RE.search(text[max(0, s - 35) : s]))
    if not has_phone_cue:
        if _YEAR_RANGE_RE.search(core) or _YEAR_BUILD_RE.match(core):
            return False
        # Reject space+decimal business numbers (e.g. '2026 1450.250' or '123.456 7890') unless phone-shaped (leading 0)
        if " " in core and "." in core and not core.startswith("0"):
            return False
    if "-" in core or "." in core or " " in core:
        parts = _PHONE_PART_SPLIT_RE.split(core)
        if len(parts) == 3 and [len(p) for p in parts] in ([3, 2, 4], [4, 2, 2], [2, 2, 4]):
            return False
    if nd == 9 and not has_phone_cue:
        return False
    return True


def _detect_phones(text: str, out: list[PIISpan]) -> None:
    if "+" in text:
        for m in _PHONE_INTL_RE.finditer(text):
            s, e = m.start(), m.end()
            raw = m.group()
            if _valid_phone_candidate(text, s, e, raw, has_plus=True, has_paren=False):
                out.append(PIISpan(start=s, end=e, label="PHONE", text=raw, confidence=_CONF_PHONE))

    if "(" in text:
        for m in _PHONE_PAREN_RE.finditer(text):
            s, e = m.start(), m.end()
            raw = m.group()
            if _valid_phone_candidate(text, s, e, raw, has_plus=False, has_paren=True):
                out.append(PIISpan(start=s, end=e, label="PHONE", text=raw, confidence=_CONF_PHONE))

    if "-" in text or "." in text or " " in text:
        for m in _PHONE_GROUPED_RE.finditer(text):
            s, e = m.start(), m.end()
            raw = m.group()
            if _valid_phone_candidate(text, s, e, raw, has_plus=False, has_paren=False):
                out.append(PIISpan(start=s, end=e, label="PHONE", text=raw, confidence=_CONF_PHONE))

    if ":" in text or "-" in text:
        for m in _PHONE_LABELED_COMPACT_RE.finditer(text):
            s, e = m.start(1), m.end(1)
            out.append(
                PIISpan(start=s, end=e, label="PHONE", text=text[s:e], confidence=_CONF_PHONE - 0.01)
            )


def _sentence_bounds(text: str, s: int, e: int) -> tuple[int, int]:
    n = len(text)
    left = s
    limit_left = max(0, s - 160)
    while left > limit_left:
        ch = text[left - 1]
        if ch in _SENTENCE_SPLIT_CHARS:
            if ch == "." and _ABBREV_DOT_RE.search(text[max(0, left - 12) : left]):
                left -= 1
                continue
            break
        left -= 1
    right = e
    limit_right = min(n, e + 160)
    while right < limit_right:
        ch = text[right]
        if ch in _SENTENCE_SPLIT_CHARS:
            if ch == "." and _ABBREV_DOT_RE.search(text[max(0, right - 12) : right + 1]):
                right += 1
                continue
            break
        right += 1
    return left, right


def _detect_bank_accounts(text: str, out: list[PIISpan], iban_spans: list[PIISpan] | None = None) -> None:
    n = len(text)
    for m in _BANK_CAND_RE.finditer(text):
        s, e = m.start(), m.end()
        if not _is_dot_boundary_ok(text, s, e):
            continue
        if s > 0 and text[s - 1].isalpha():
            continue
        if e < n and text[e].isalpha():
            continue
        raw = m.group()

        prefix_immediate = text[max(0, s - 16) : s]
        suffix_immediate = text[e : min(n, e + 28)]
        if _has_currency_prefix(text, s):
            continue
        if _CURRENCY_SUFFIX_RE.match(suffix_immediate) or _UNIT_SUFFIX_RE.match(suffix_immediate):
            continue
        if len(raw) == 8 and _COMPACT_YYYYMMDD_RE.match(raw):
            continue
        if _DATE_CUE_PREFIX_RE.search(prefix_immediate):
            continue

        prefix_label = text[max(0, s - 45) : s]
        prefix_collapsed = _collapse_ws(prefix_label)
        if _BANK_IMMEDIATE_NEG_COLLAPSED_RE.search(prefix_collapsed):
            continue
        if len(raw) >= 13 and _BANK_ENDING_PREFIX_RE.search(prefix_label):
            continue
        if _BANK_SUFFIX_NEG_RE.match(suffix_immediate):
            continue

        sent_l, sent_r = _sentence_bounds(text, s, e)
        sent_ctx = text[sent_l:sent_r]
        near_ctx = text[max(sent_l, s - 50) : min(sent_r, e + 45)]

        sent_clean = _BANK_CHECKING_VERB_RE.sub(" ", _BANK_NON_BANK_ACCOUNT_RE.sub(" ", sent_ctx))
        near_clean = _BANK_CHECKING_VERB_RE.sub(" ", _BANK_NON_BANK_ACCOUNT_RE.sub(" ", near_ctx))
        prefix_clean = _BANK_CHECKING_VERB_RE.sub(" ", _BANK_NON_BANK_ACCOUNT_RE.sub(" ", prefix_label))
        prefix_clean_collapsed = _collapse_ws(prefix_clean)

        if s > 0 and text[s - 1] == "-":
            if not _BANK_DIRECT_ACCOUNT_PREFIX_RE.search(prefix_clean_collapsed):
                continue

        score = 0.0
        has_strong_cue = False

        if _BANK_EXPLICIT_PHRASE_RE.search(near_clean):
            score += 3.5
            has_strong_cue = True
        elif _BANK_STRONG_CUE_RE.search(near_clean):
            score += 2.5
            has_strong_cue = True
        elif _BANK_EXPLICIT_PHRASE_RE.search(sent_clean):
            score += 2.5
            has_strong_cue = True
        elif _BANK_STRONG_CUE_RE.search(sent_clean):
            score += 1.5
            has_strong_cue = True

        if not has_strong_cue and _BANK_TRANSFER_PREP_RE.search(prefix_clean):
            if not _BANK_CRYPTO_NEG_RE.search(near_clean):
                score += 3.0
                has_strong_cue = True

        if not has_strong_cue and iban_spans:
            has_sent_iban = any(
                ib.start >= sent_l and ib.end <= sent_r and (ib.end <= s or ib.start >= e)
                for ib in iban_spans
            )
            if has_sent_iban and (_BANK_MOD_CUE_RE.search(near_clean) or _BANK_TXN_CUE_RE.search(near_clean)):
                score += 3.0
                has_strong_cue = True

        if _BANK_MOD_CUE_RE.search(near_clean):
            score += 1.5
        elif _BANK_MOD_CUE_RE.search(sent_clean):
            score += 1.0

        if not has_strong_cue:
            continue

        if not _BANK_DIRECT_ACCOUNT_PREFIX_RE.search(prefix_clean_collapsed):
            if _BANK_CLAUSE_NEG_RE.search(prefix_clean) and not _BANK_EXPLICIT_PHRASE_RE.search(prefix_clean):
                score -= 3.5
            elif _BANK_CLAUSE_NEG_RE.search(near_clean) and not _BANK_EXPLICIT_PHRASE_RE.search(prefix_clean):
                score -= 2.0

        if score >= 2.5:
            conf = _CONF_BANK_ACCOUNT + min(0.04, score * 0.005)
            out.append(PIISpan(start=s, end=e, label="BANK_ACCOUNT", text=raw, confidence=conf))


def partial_mask(label: str, raw: str) -> str:
    """Human-readable partial redaction preserving format hints."""
    if label == "EMAIL" and "@" in raw:
        local, dom = raw.split("@", 1)
        head = local[:2] if len(local) > 2 else local[:1]
        return f"{head}***@{dom}"
    if label == "CREDIT_CARD":
        last4 = "".join(ch for ch in raw if ch.isdigit())[-4:]
        return f"****-****-****-{last4}"
    if label == "SSN" and len(raw) >= 4:
        return f"***-**-{raw[-4:]}"
    if label == "IBAN" and len(raw) >= 8:
        return f"{raw[:4]}****{raw[-4:]}"
    if label == "PHONE":
        digits = "".join(ch for ch in raw if ch.isdigit())
        return f"***-***-{digits[-4:]}" if len(digits) >= 4 else "***"
    if label == "BANK_ACCOUNT" and len(raw) >= 4:
        return f"{'*' * (len(raw) - 4)}{raw[-4:]}"
    if label == "IP_ADDRESS":
        return "[IP_MASKED]"
    if label == "MAC_ADDRESS":
        return f"{raw[:5]}:**:**:**" if ":" in raw else "[MAC_MASKED]"
    if label == "URL":
        scheme = raw.split("://", 1)[0]
        return f"{scheme}://[REDACTED_URL]"
    return f"[{label}]"


def restore_text(text: str, vault: dict[str, str]) -> str:
    """Restore reversible placeholders (e.g. `<EMAIL_1>`) back to original values."""
    if not text or not vault:
        return text
    out = text
    for token in sorted(vault.keys(), key=len, reverse=True):
        out = out.replace(token, vault[token])
    return out


class PIIRedactor:
    """Detects and redacts sensitive PII spans in arbitrary text."""

    def __init__(self, labels: Collection[str] | None = None) -> None:
        if labels is None:
            self._enabled: frozenset[str] = frozenset(SUPPORTED_LABELS)
        else:
            invalid = set(labels) - set(SUPPORTED_LABELS)
            if invalid:
                raise ValueError(f"Unsupported labels: {sorted(invalid)}")
            self._enabled = frozenset(labels)

    def detect(self, text: str) -> list[PIISpan]:
        if not text:
            return []

        candidates: list[PIISpan] = []
        _detect_urls(text, candidates)
        _detect_emails(text, candidates)

        has_digit = any("0" <= ch <= "9" for ch in text)
        if has_digit:
            iban_start_idx = len(candidates)
            _detect_ibans(text, candidates)
            iban_spans = candidates[iban_start_idx:]
            _detect_ips(text, candidates)
            _detect_macs(text, candidates)
            _detect_credit_cards(text, candidates)
            _detect_ssns(text, candidates)
            _detect_phones(text, candidates)
            _detect_bank_accounts(text, candidates, iban_spans)
        else:
            if ":" in text:
                _detect_ips(text, candidates)
            if ":" in text or "-" in text or "." in text:
                _detect_macs(text, candidates)

        if not candidates:
            return []

        candidates.sort(key=lambda sp: (-sp.confidence, -(sp.end - sp.start), sp.start))
        kept: list[PIISpan] = []
        for sp in candidates:
            if any(not (sp.end <= k.start or sp.start >= k.end) for k in kept):
                continue
            kept.append(sp)
        kept = [sp for sp in kept if sp.label in self._enabled]
        kept.sort(key=lambda sp: (sp.start, sp.end))
        return kept

    def redact(
        self,
        text: str,
        *,
        style: str = "tag",
        placeholder_fmt: str = "[{label}]",
        vault: dict[str, str] | None = None,
    ) -> tuple[str, list[PIISpan], dict[str, str]]:
        """Redact PII spans.

        Styles:
        - "tag": `[EMAIL]`, `[CREDIT_CARD]`, etc.
        - "reversible": `<EMAIL_1>`, `<BANK_ACCOUNT_1>` (reuses same token for identical values)
        - "partial": `al***@acme.com`, `****-****-****-1111`, etc.

        Returns `(redacted_text, spans, token_to_original_vault)`.
        """
        spans = self.detect(text)
        out_vault: dict[str, str] = dict(vault) if vault else {}
        if not spans:
            return text, [], out_vault

        # Build reverse lookup (label, original_text) -> existing token for consistent reversible tags
        rev_map: dict[tuple[str, str], str] = {}
        counters: dict[str, int] = {}
        for tok, orig in out_vault.items():
            if tok.startswith("<") and tok.endswith(">") and "_" in tok:
                lbl_part, idx_part = tok[1:-1].rsplit("_", 1)
                if idx_part.isdigit():
                    rev_map[(lbl_part, orig)] = tok
                    counters[lbl_part] = max(counters.get(lbl_part, 0), int(idx_part))

        parts: list[str] = []
        cursor = 0
        for sp in spans:
            parts.append(text[cursor : sp.start])
            if style == "reversible":
                key = (sp.label, sp.text)
                tok = rev_map.get(key)
                if tok is None:
                    nxt = counters.get(sp.label, 0) + 1
                    counters[sp.label] = nxt
                    tok = f"<{sp.label}_{nxt}>"
                    rev_map[key] = tok
                    out_vault[tok] = sp.text
                parts.append(tok)
            elif style == "partial":
                parts.append(partial_mask(sp.label, sp.text))
            else:
                parts.append(placeholder_fmt.format(label=sp.label))
            cursor = sp.end
        parts.append(text[cursor:])
        return "".join(parts), spans, out_vault

# ===========================================================================
# CLI Entrypoint
# ===========================================================================
"""Command-line interface for AI Privacy Guard (`pii-guard`).

Examples:
    # 1. Scrub clipboard directly before pasting into ChatGPT / Gemini (macOS / Linux / Windows)
    pii-guard --clip

    # 2. Reversible redaction: paste <EMAIL_1> to LLM, then restore original values from LLM reply!
    pii-guard report.txt --style reversible --map vault.json -o safe_report.txt
    pii-guard --restore llm_reply.txt --map vault.json -o final_reply.txt

    # 3. Pipe any log / email / CSV
    cat server.log | pii-guard --style partial

    # 4. Launch offline local browser UI (zero network, 100% local)
    pii-guard --web
"""


import argparse
import json
import platform
import shutil
import subprocess
import sys
import time
import webbrowser
from collections import Counter
from pathlib import Path



def _read_clipboard() -> str:
    sys_name = platform.system()
    if sys_name == "Darwin":
        cmd = ["pbpaste"]
    elif sys_name == "Windows":
        cmd = ["powershell", "-NoProfile", "-Command", "Get-Clipboard -Raw"]
    else:
        if shutil.which("wl-paste"):
            cmd = ["wl-paste", "--no-newline"]
        elif shutil.which("xclip"):
            cmd = ["xclip", "-selection", "clipboard", "-o"]
        elif shutil.which("xsel"):
            cmd = ["xsel", "--clipboard", "--output"]
        else:
            raise RuntimeError("No clipboard utility found (install xclip, xsel, or wl-clipboard).")
    return subprocess.check_output(cmd, text=True)


def _write_clipboard(text: str) -> None:
    sys_name = platform.system()
    if sys_name == "Darwin":
        cmd = ["pbcopy"]
    elif sys_name == "Windows":
        cmd = ["clip"]
    else:
        if shutil.which("wl-copy"):
            cmd = ["wl-copy"]
        elif shutil.which("xclip"):
            cmd = ["xclip", "-selection", "clipboard", "-i"]
        elif shutil.which("xsel"):
            cmd = ["xsel", "--clipboard", "--input"]
        else:
            raise RuntimeError("No clipboard utility found (install xclip, xsel, or wl-clipboard).")
    subprocess.run(cmd, input=text, text=True, check=True)


def _open_local_web_ui() -> int:
    candidates = [
        Path(__file__).resolve().parent / "web" / "redact.html",
        Path(__file__).resolve().parents[3] / "publish_site" / "redact.html",
    ]
    for c in candidates:
        if c.exists():
            url = c.as_uri()
            print(f"Opening offline AI Privacy Guard Web UI: {url}", file=sys.stderr)
            webbrowser.open(url)
            return 0
    print(
        "Local redact.html not bundled here. Open online (runs 100% locally in browser):\n"
        "  https://chengtang1205.github.io/dark-factory-showcase/redact.html",
        file=sys.stderr,
    )
    return 1


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="pii-guard",
        description="AI Privacy Guard — Zero-dependency local PII scrubber before pasting into LLMs.",
    )
    p.add_argument(
        "input",
        nargs="?",
        help="Input file path (omit to read from stdin, or pass --clip for clipboard).",
    )
    p.add_argument("-o", "--output", help="Write redacted/restored text to file instead of stdout.")
    p.add_argument(
        "--clip",
        action="store_true",
        help="Read from system clipboard and write safe text right back to clipboard.",
    )
    p.add_argument(
        "--style",
        choices=("tag", "reversible", "partial"),
        default="tag",
        help="Redaction style: tag ([EMAIL]), reversible (<EMAIL_1>), or partial (al***@acme.com).",
    )
    p.add_argument(
        "--map",
        dest="map_file",
        help="JSON vault path for saving/loading reversible placeholder mappings.",
    )
    p.add_argument(
        "--restore",
        action="store_true",
        help="Restore reversible placeholders (<EMAIL_1> -> original) using --map vault JSON.",
    )
    p.add_argument(
        "--only",
        help=f"Comma-separated subset of labels to redact ({','.join(SUPPORTED_LABELS)}).",
    )
    p.add_argument(
        "--exclude",
        help="Comma-separated labels to skip (e.g. URL,IP_ADDRESS).",
    )
    p.add_argument(
        "--json",
        dest="as_json",
        action="store_true",
        help="Output structured JSON report (redacted text, spans, counts, latency_ms).",
    )
    p.add_argument(
        "--web",
        action="store_true",
        help="Open the pure-local offline browser Web UI (redact.html).",
    )
    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.web:
        return _open_local_web_ui()

    # Load input text
    if args.clip:
        raw_text = _read_clipboard()
    elif args.input:
        raw_text = Path(args.input).read_text(encoding="utf-8")
    elif not sys.stdin.isatty():
        raw_text = sys.stdin.read()
    else:
        parser.print_help(sys.stderr)
        return 2

    # Restore mode
    if args.restore:
        if not args.map_file:
            print("Error: --restore requires --map <vault.json>", file=sys.stderr)
            return 2
        vault = json.loads(Path(args.map_file).read_text(encoding="utf-8"))
        restored = restore_text(raw_text, vault)
        if args.clip:
            _write_clipboard(restored)
            print(f"Restored {len(vault)} placeholder mappings into clipboard.", file=sys.stderr)
        elif args.output:
            Path(args.output).write_text(restored, encoding="utf-8")
            print(f"Restored text written to {args.output}", file=sys.stderr)
        else:
            sys.stdout.write(restored)
        return 0

    # Resolve enabled labels
    enabled = set(SUPPORTED_LABELS)
    if args.only:
        req = {x.strip().upper() for x in args.only.split(",") if x.strip()}
        invalid = req - set(SUPPORTED_LABELS)
        if invalid:
            print(f"Error: unknown label(s) {sorted(invalid)}. Supported: {SUPPORTED_LABELS}", file=sys.stderr)
            return 2
        enabled = req
    if args.exclude:
        exc = {x.strip().upper() for x in args.exclude.split(",") if x.strip()}
        enabled -= exc

    existing_vault: dict[str, str] = {}
    if args.style == "reversible" and args.map_file and Path(args.map_file).exists():
        existing_vault = json.loads(Path(args.map_file).read_text(encoding="utf-8"))

    redactor = PIIRedactor(labels=enabled)
    t0 = time.perf_counter()
    redacted, spans, vault = redactor.redact(raw_text, style=args.style, vault=existing_vault)
    dt_ms = (time.perf_counter() - t0) * 1000.0

    if args.style == "reversible" and args.map_file:
        Path(args.map_file).write_text(
            json.dumps(vault, indent=2, ensure_ascii=False), encoding="utf-8"
        )

    counts = Counter(sp.label for sp in spans)

    if args.as_json:
        payload = {
            "redacted_text": redacted,
            "count": len(spans),
            "counts_by_label": dict(sorted(counts.items())),
            "latency_ms": round(dt_ms, 3),
            "spans": [
                {"start": s.start, "end": s.end, "label": s.label, "text": s.text}
                for s in spans
            ],
            "vault": vault if args.style == "reversible" else {},
        }
        out_str = json.dumps(payload, indent=2, ensure_ascii=False)
        if args.output:
            Path(args.output).write_text(out_str, encoding="utf-8")
        else:
            print(out_str)
        return 0

    if args.clip:
        _write_clipboard(redacted)
        summary = ", ".join(f"{k}:{v}" for k, v in sorted(counts.items())) or "0 PII found"
        print(
            f"[AI Privacy Guard] Clipboard scrubbed ({len(spans)} items: {summary}) in {dt_ms:.2f} ms.",
            file=sys.stderr,
        )
    elif args.output:
        Path(args.output).write_text(redacted, encoding="utf-8")
        summary = ", ".join(f"{k}:{v}" for k, v in sorted(counts.items())) or "0 PII found"
        print(
            f"[AI Privacy Guard] Wrote {args.output} ({len(spans)} items: {summary}) in {dt_ms:.2f} ms.",
            file=sys.stderr,
        )
    else:
        sys.stdout.write(redacted)
        if sys.stderr.isatty():
            summary = ", ".join(f"{k}:{v}" for k, v in sorted(counts.items())) or "0 PII found"
            print(f"\n[AI Privacy Guard] {len(spans)} redacted ({summary}) in {dt_ms:.2f} ms.", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
