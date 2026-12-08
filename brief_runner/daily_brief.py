#!/usr/bin/env python3
"""Daily Signal Brief — Zero-Dependency Personal Morning Brief & News Deduplicator.

Fetches your favorite Finance, Macro, AI/Tech, and Chinese Business RSS/Atom feeds,
filters ad/promo noise, deduplicates & clusters multi-source breaking stories in <100ms
using the Dark Factory evolved `NewsDeduplicator` (0 external deps, 0 LLM tokens),
and renders a crisp interactive local HTML morning brief (plus optional Markdown export).

Usage:
    python3 daily_brief.py --open
    python3 daily_brief.py --feeds feeds.json -o brief_today.html --markdown brief_today.md
    python3 daily_brief.py --no-seen   # ignore cross-day seen history
"""

from __future__ import annotations

import argparse
import concurrent.futures
import email.utils
import hashlib
import html
import json
import math
import re
import subprocess
import sys
import time
import webbrowser
import xml.etree.ElementTree as ET
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

# Prefer bundled evolved engine; fall back to showcase_news_dedup baseline if not yet synced
try:
    from news_dedup_engine import EventCluster, NewsDeduplicator, NewsItem
except ImportError:
    sys.path.insert(0, str(HERE.parents[1] / "showcase_news_dedup" / "src"))
    from news_dedup import EventCluster, NewsDeduplicator, NewsItem  # type: ignore

from brief_enhancers import (
    load_feed_cache,
    merge_cross_lingual,
    pick_best_representative,
    post_polish_ct2_zh,
    save_feed_cache,
    trad_to_simp,
    translate_events_incremental_deepseek,
    write_pwa_app_bundle,
)


_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"\s+")
_CJK_RE = re.compile(r"[\u4e00-\u9fff]")
_BAD_XML_CTRL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")
_STRAY_AMP_RE = re.compile(r"&(?!#(?:\d+|x[0-9a-fA-F]+);|[a-zA-Z][a-zA-Z0-9]+;)")
_TRANS_MARKER_RE = re.compile(r"§\s*(\d+)\s*§\s*")
_TRANS_CLEAN_RE = re.compile(r"§\s*\d*\s*§?")
_RSS_BOILERPLATE_RE = re.compile(
    r"(?i)(?:Article URL:\s*\S+|Comments URL:\s*\S+|Points:\s*\d+|#\s*Comments:\s*\d+|点击查看原文>?|查看原文>?|Read more\.\.\.?)"
)


def _is_mostly_chinese(text: str) -> bool:
    if not text:
        return False
    cjk = len(_CJK_RE.findall(text))
    non_ws = len(_WS_RE.sub("", text))
    return cjk >= 4 and (cjk / max(1, non_ws)) >= 0.16


def _parse_xml_tolerant(raw_bytes: bytes) -> ET.Element:
    try:
        return ET.fromstring(raw_bytes)
    except ET.ParseError:
        txt = raw_bytes.decode("utf-8", errors="ignore")
        txt = _BAD_XML_CTRL_RE.sub("", txt)
        txt = _STRAY_AMP_RE.sub("&amp;", txt)
        return ET.fromstring(txt.encode("utf-8"))


def _translate_chunk_zh(indexed_items: list[tuple[int, str]], timeout: int = 12) -> dict[int, str]:
    """Zero-token batch EN->ZH translator using Google Translate public gtx endpoint."""
    if not indexed_items:
        return {}
    lines = []
    for pos, (_, txt) in enumerate(indexed_items):
        clean = _WS_RE.sub(" ", txt).replace("§", " ").strip()
        lines.append(f"§{pos}§ {clean}")
    joined = "\n".join(lines)
    try:
        raw = subprocess.check_output(
            [
                "curl",
                "-fsSL",
                "--max-time",
                str(timeout),
                "-X",
                "POST",
                "-A",
                "Mozilla/5.0 DailySignalBrief/1.0",
                "--data-urlencode",
                f"q={joined}",
                "https://translate.googleapis.com/translate_a/single?client=gtx&sl=auto&tl=zh-CN&dt=t",
            ],
            stderr=subprocess.DEVNULL,
        )
        parsed = json.loads(raw.decode("utf-8"))
        full_zh = "".join(seg[0] for seg in parsed[0] if seg and seg[0])
    except Exception:
        return {}

    parts = _TRANS_MARKER_RE.split(full_zh)
    out: dict[int, str] = {}
    if len(parts) >= 3:
        for i in range(1, len(parts) - 1, 2):
            try:
                pos = int(parts[i])
            except ValueError:
                continue
            if 0 <= pos < len(indexed_items):
                val = _WS_RE.sub(" ", _TRANS_CLEAN_RE.sub("", parts[i + 1])).strip()
                if val:
                    out[indexed_items[pos][0]] = val
    return out


_CT2_MODEL_URL = "https://argos-net.com/v1/translate-en_zh-1_9.argosmodel"
_SENT_SPLIT_RE = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9\"'“‘(])")
_PRESERVE_CASE = {
    "openai", "nvidia", "anthropic", "deepseek", "google", "apple", "microsoft", "meta", "tesla", "amazon",
    "bitcoin", "ethereum", "solana", "nasdaq", "fed", "china", "chinese", "america", "american", "russia",
    "russian", "ukraine", "ukrainian", "israel", "gaza", "iran", "europe", "european", "japan", "japanese",
    "korea", "korean", "india", "indian", "taiwan", "trump", "biden", "powell", "musk", "huang", "jensen",
    "modi", "altman", "claude", "gemini", "chatgpt", "starkware", "lockheed", "martin", "senate", "congress",
    "white", "house", "wall", "street", "monday", "tuesday", "wednesday", "thursday", "friday", "saturday",
    "sunday", "jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec",
}


def _normalize_title_case(text: str) -> str:
    """Convert English Title-Cased headlines to natural sentence case for cleaner NMT output."""
    words = text.split()
    alpha_words = [w for w in words if len(w) >= 4 and w[0].isalpha()]
    if len(alpha_words) < 4:
        return text
    cap_ratio = sum(1 for w in alpha_words if w[0].isupper() and not w.isupper()) / len(alpha_words)
    if cap_ratio < 0.62:
        return text
    out = []
    for i, w in enumerate(words):
        core = re.sub(r"^[^A-Za-z0-9]+|[^A-Za-z0-9]+$", "", w)
        low = core.lower()
        # Keep first word, acronyms (NSA/AI/FDA/GDP/S&P), CamelCase (OpenAI/DeepSeek), or known proper nouns
        if (
            i == 0
            or (len(core) >= 2 and core.isupper())
            or any(c.isupper() for c in core[1:])
            or low in _PRESERVE_CASE
            or (i > 0 and words[i - 1].endswith((":", "—", "-", "?", "!")))
        ):
            out.append(w)
        else:
            out.append(w.lower())
    return " ".join(out)


def _clean_sp_zh(raw: str) -> str:
    s = re.sub(r"([A-Za-z0-9])▁([A-Za-z0-9])", r"\1 \2", raw)
    s = s.replace("▁", "")
    s = re.sub(r"\s*,\s*", "，", s)
    s = re.sub(r"(?<=[\u4e00-\u9fff])\s+(?=[\u4e00-\u9fff])", "", s)
    return _WS_RE.sub(" ", s).strip()


def _ensure_ct2_en_zh_model() -> Path | None:
    """Locate or download the open-source Argos CTranslate2 EN->ZH int8 model (~79 MB)."""
    candidates = [
        Path.home() / ".cache" / "daily_brief_nmt" / "translate-en_zh-1_9",
        Path.home() / ".local" / "share" / "argos-translate" / "packages" / "translate-en_zh-1_9",
    ]
    for p in candidates:
        if (p / "model" / "model.bin").exists() and (p / "sentencepiece.model").exists():
            return p

    target_root = Path.home() / ".cache" / "daily_brief_nmt"
    target_root.mkdir(parents=True, exist_ok=True)
    archive = target_root / "translate-en_zh-1_9.argosmodel"
    try:
        subprocess.check_call(
            ["curl", "-fsSL", "--max-time", "90", "-o", str(archive), _CT2_MODEL_URL],
            stderr=subprocess.DEVNULL,
        )
        with zipfile.ZipFile(archive, "r") as zf:
            for info in zf.infolist():
                # Only extract model & sentencepiece files (skip stanza)
                if "/stanza/" in info.filename:
                    continue
                zf.extract(info, target_root)
        archive.unlink(missing_ok=True)
        model_dir = target_root / "translate-en_zh-1_9"
        if (model_dir / "model" / "model.bin").exists() and (model_dir / "sentencepiece.model").exists():
            return model_dir
    except Exception:
        archive.unlink(missing_ok=True)
    return None


def _translate_texts_ct2_zh(texts: list[str]) -> dict[int, str] | None:
    """100% local CPU batch EN->ZH neural translation via CTranslate2 int8 (0 API, 0 Token)."""
    try:
        import ctranslate2  # type: ignore
        import sentencepiece as spm  # type: ignore
    except ImportError:
        return None

    model_dir = _ensure_ct2_en_zh_model()
    if model_dir is None:
        return None

    sp = spm.SentencePieceProcessor(model_file=str(model_dir / "sentencepiece.model"))
    tr = ctranslate2.Translator(
        str(model_dir / "model"),
        device="cpu",
        compute_type="int8",
        inter_threads=4,
        intra_threads=1,
    )

    # Split multi-sentence texts cleanly so NMT never truncates long snippets
    sent_tokens: list[list[str]] = []
    sent_owners: list[int] = []
    for idx, txt in enumerate(texts):
        t = _WS_RE.sub(" ", txt).strip()
        if not t or _is_mostly_chinese(t):
            continue
        sents = _SENT_SPLIT_RE.split(t) if len(t) > 110 else [t]
        for s in sents[:3]:
            s_norm = _normalize_title_case(s.strip())
            if s_norm:
                sent_tokens.append(sp.encode(s_norm, out_type=str))
                sent_owners.append(idx)

    if not sent_tokens:
        return {}

    translated = tr.translate_batch(sent_tokens, max_batch_size=64, beam_size=2, max_decoding_length=128)
    grouped: dict[int, list[str]] = {}
    for owner, res in zip(sent_owners, translated):
        if res.hypotheses:
            piece = _clean_sp_zh(sp.decode(res.hypotheses[0]))
            if piece:
                grouped.setdefault(owner, []).append(piece)

    return {idx: "".join(parts) for idx, parts in grouped.items()}


def _translate_texts_zh(texts: list[str], max_chars: int = 1750, max_items: int = 14) -> tuple[dict[int, str], str]:
    """Translate short English texts into Simplified Chinese (local CTranslate2 primary, online fallback)."""
    ct2_res = _translate_texts_ct2_zh(texts)
    if ct2_res is not None:
        return ct2_res, "local-ct2"

    chunks: list[list[tuple[int, str]]] = []
    cur: list[tuple[int, str]] = []
    cur_len = 0
    for idx, txt in enumerate(texts):
        t = txt.strip()
        if not t or _is_mostly_chinese(t):
            continue
        if cur and (cur_len + len(t) > max_chars or len(cur) >= max_items):
            chunks.append(cur)
            cur = []
            cur_len = 0
        cur.append((idx, t))
        cur_len += len(t) + 8
    if cur:
        chunks.append(cur)

    if not chunks:
        return {}, "none"

    results: dict[int, str] = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as ex:
        futs = [ex.submit(_translate_chunk_zh, ch) for ch in chunks]
        for fut in concurrent.futures.as_completed(futs):
            try:
                results.update(fut.result())
            except Exception:
                pass
    return results, "online-gtx"


def _clean_html(raw: str | None) -> str:
    if not raw:
        return ""
    txt = html.unescape(_TAG_RE.sub(" ", raw))
    txt = _RSS_BOILERPLATE_RE.sub(" ", txt)
    return _WS_RE.sub(" ", txt).strip()


def _parse_date(raw: str | None, force_tz_offset: float | None = None) -> float:
    if not raw:
        return 0.0
    s = raw.strip()
    dt = None
    try:
        dt = email.utils.parsedate_to_datetime(s)
    except Exception:
        pass
    if dt is None:
        # ISO 8601 fallback (Atom feeds)
        try:
            iso = s.replace("Z", "+00:00")
            dt = datetime.fromisoformat(iso)
        except Exception:
            return 0.0
    if force_tz_offset is not None:
        dt = dt.replace(tzinfo=timezone(timedelta(hours=float(force_tz_offset))))
    elif dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.timestamp()


def _local_tag(tag: str) -> str:
    return tag.rsplit("}", 1)[-1].lower() if "}" in tag else tag.lower()


def _fetch_one_feed(feed_cfg: dict, max_items: int, timeout: int = 8) -> tuple[str, str, list[dict], str | None, float]:
    name = feed_cfg["name"]
    url = feed_cfg["url"]
    cat = feed_cfg.get("category", "general")
    weight = float(feed_cfg.get("weight", 1.0))
    force_tz_offset = feed_cfg.get("force_tz_offset")
    t0 = time.perf_counter()
    root = None
    last_err = ""
    for attempt_timeout in (timeout, max(timeout + 4, 12)):
        try:
            raw = subprocess.check_output(
                ["curl", "-fsSL", "--max-time", str(attempt_timeout), "-A", "Mozilla/5.0 DailySignalBrief/1.0", url],
                stderr=subprocess.DEVNULL,
            )
            root = _parse_xml_tolerant(raw)
            break
        except Exception as exc:
            last_err = f"{type(exc).__name__}"
            time.sleep(0.8)
    if root is None:
        return name, cat, [], last_err, round((time.perf_counter() - t0) * 1000.0, 1)

    entries = root.findall(".//item") or root.findall(".//{http://www.w3.org/2005/Atom}entry")
    out: list[dict] = []
    for idx, el in enumerate(entries[:max_items]):
        title = ""
        desc = ""
        link = ""
        ts = 0.0
        for ch in el:
            lt = _local_tag(ch.tag)
            if lt == "title" and ch.text and not title:
                title = _clean_html(ch.text)
            elif lt in ("description", "summary", "content", "encoded") and ch.text:
                cleaned = _clean_html(ch.text)
                if len(cleaned) > len(desc):
                    desc = cleaned
            elif lt == "link":
                href = ch.attrib.get("href")
                if href and not link:
                    link = href.strip()
                elif ch.text and not link:
                    link = ch.text.strip()
            elif lt in ("pubdate", "published", "updated", "date") and ch.text:
                cand_ts = _parse_date(ch.text.strip(), force_tz_offset=force_tz_offset)
                if cand_ts > ts:
                    ts = cand_ts

        if not title:
            continue
        if _is_mostly_chinese(title):
            title = trad_to_simp(title)
            if desc:
                desc = trad_to_simp(desc)
        snippet = desc[:550] if desc else title
        combined = f"{title}. {snippet}" if snippet and snippet != title else title
        uid = hashlib.sha256(f"{name}|{link}|{title}".encode("utf-8")).hexdigest()[:12]
        out.append(
            {
                "id": f"art_{uid}",
                "title": title,
                "snippet": snippet,
                "text": combined[:650],
                "source": name,
                "category": cat,
                "feed_weight": weight,
                "url": link or url,
                "published_ts": ts,
            }
        )

    # Safeguard: detect Chinese feeds emitting UTC+8 mislabeled as GMT/UTC and clamp minor future clock skew
    now = time.time()
    if force_tz_offset is None and cat == "cn" and out:
        max_ts = max((a["published_ts"] for a in out), default=0.0)
        if max_ts > now + 1800 and (max_ts - 28800) <= now + 600:
            for a in out:
                if a["published_ts"] > 0:
                    a["published_ts"] -= 28800
    for a in out:
        if a["published_ts"] > now:
            a["published_ts"] = now
    return name, cat, out, None, round((time.perf_counter() - t0) * 1000.0, 1)


def _load_seen(path: Path, ttl_days: int = 3) -> dict[str, float]:
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        cutoff = time.time() - ttl_days * 86400
        return {k: float(v) for k, v in data.items() if float(v) >= cutoff}
    except Exception:
        return {}


def _save_seen(path: Path, seen: dict[str, float]) -> None:
    try:
        path.write_text(json.dumps(seen, indent=2), encoding="utf-8")
    except Exception:
        pass


def _event_fingerprint(title: str) -> str:
    norm = re.sub(r"[^a-z0-9\u4e00-\u9fff]+", "", title.lower())
    return hashlib.sha256(norm[:80].encode("utf-8")).hexdigest()[:16]


def _compile_kw_pattern(kw: str) -> re.Pattern[str]:
    k = kw.strip()
    if all(ord(c) < 128 for c in k):
        return re.compile(rf"(?<![a-z0-9]){re.escape(k)}(?![a-z0-9])", re.I)
    return re.compile(re.escape(k), re.I)


def render_brief_html(payload: dict, *, show_hub_nav: bool = False, standalone_app: bool = False) -> str:
    safe_json = json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")
    title_esc = html.escape(payload.get("title", "信号早报 · 全球多主题实时中文智能早报"))
    dig = payload.get("daily_digest") or {}
    og_title = html.escape(
        f"信号早报 · {dig['headline']}" if dig.get("headline") else payload.get("title", "信号早报 · 全球多主题实时中文智能早报")
    )
    og_desc = html.escape(
        (dig.get("summary") or "每30分钟自动聚合34个全球财经、AI科技、宏观、医药与Web3实时源，去重降噪与DeepSeek中文精译。")[:180]
    )
    og_head = (
        f'<meta name="description" content="{og_desc}" />\n'
        f'<meta property="og:type" content="website" />\n'
        f'<meta property="og:title" content="{og_title}" />\n'
        f'<meta property="og:description" content="{og_desc}" />\n'
        f'<meta property="og:image" content="https://signal-brief-e8i.pages.dev/og-cover.png" />\n'
        f'<meta property="og:url" content="https://signal-brief-e8i.pages.dev/" />\n'
        f'<meta name="twitter:card" content="summary_large_image" />\n'
        f'<meta name="twitter:title" content="{og_title}" />\n'
        f'<meta name="twitter:description" content="{og_desc}" />\n'
        f'<meta name="twitter:image" content="https://signal-brief-e8i.pages.dev/og-cover.png" />\n'
    )
    cf_beacon = (
        '<script defer src="https://static.cloudflareinsights.com/beacon.min.js" '
        'data-cf-beacon=\'{"token": "789d6f52c3f941ab9236ce8737907ff2"}\'></script>\n'
        if standalone_app
        else ""
    )
    pwa_head = (
        '<link rel="manifest" href="./manifest.json" />\n'
        '<link rel="icon" href="./icon.svg" type="image/svg+xml" />\n'
        '<meta name="theme-color" content="#080d1a" />\n'
        '<meta name="apple-mobile-web-app-capable" content="yes" />\n'
        '<meta name="apple-mobile-web-app-status-bar-style" content="black-translucent" />\n'
        '<meta name="apple-mobile-web-app-title" content="信号早报" />\n'
        '<link rel="alternate" type="application/rss+xml" title="信号早报 RSS" href="./rss.xml" />\n'
        if standalone_app
        else ""
    )
    return f"""<!DOCTYPE html>
<html lang="zh-CN" data-theme="dark">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>{title_esc}</title>
{og_head}{pwa_head}{cf_beacon}<style>
  :root {{
    --bg: #080d1a; --surface: #11192e; --surface-2: #17223d; --border: #253456;
    --text: #eaf0fa; --muted: #8fa2c4; --accent: #38bdf8; --accent-soft: rgba(56,189,248,0.14);
    --green: #22c55e; --green-soft: rgba(34,197,94,0.14);
    --amber: #f59e0b; --amber-soft: rgba(245,158,11,0.14);
    --purple: #a855f7; --purple-soft: rgba(168,85,247,0.15);
    --red: #f43f5e; --red-soft: rgba(244,63,94,0.14);
    --code-bg: #090f1d; --shadow: 0 12px 32px rgba(0,0,0,0.35);
  }}
  [data-theme="light"] {{
    --bg: #f4f7fb; --surface: #ffffff; --surface-2: #f0f4fa; --border: #d9e2ef;
    --text: #0f172a; --muted: #52637d; --accent: #0284c7; --accent-soft: rgba(2,132,199,0.10);
    --green: #15803d; --green-soft: rgba(21,128,61,0.10);
    --amber: #b45309; --amber-soft: rgba(180,83,9,0.10);
    --purple: #7e22ce; --purple-soft: rgba(126,34,206,0.10);
    --red: #be123c; --red-soft: rgba(190,18,60,0.10);
    --code-bg: #f8fafc; --shadow: 0 8px 24px rgba(15,23,42,0.07);
  }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "PingFang SC", "Hiragino Sans GB", sans-serif;
    background: var(--bg); color: var(--text); line-height: 1.58;
  }}
  .wrap {{ max-width: 1120px; margin: 0 auto; padding: 20px 22px 64px; }}
  .demo-nav {{
    display: flex; gap: 8px; flex-wrap: wrap; align-items: center; padding: 10px 14px;
    margin-bottom: 18px; border-radius: 14px; background: var(--surface); border: 1px solid var(--border); box-shadow: var(--shadow);
  }}
  .demo-nav a {{
    text-decoration: none; padding: 6px 12px; border-radius: 9px; font-size: 12.5px; font-weight: 700;
    color: var(--text); background: var(--surface-2); border: 1px solid var(--border);
  }}
  .demo-nav a:hover {{ border-color: var(--accent); color: var(--accent); }}
  .demo-nav a.active {{ background: var(--accent); color: #061320; border-color: transparent; }}
  header {{ display: flex; justify-content: space-between; align-items: flex-start; flex-wrap: wrap; gap: 14px; margin-bottom: 18px; }}
  .kicker {{ font-size: 12px; font-weight: 800; color: var(--accent); letter-spacing: 0.05em; text-transform: uppercase; }}
  h1 {{ margin: 4px 0 6px; font-size: 25px; font-weight: 900; letter-spacing: -0.02em; }}
  .sub {{ font-size: 13px; color: var(--muted); display: flex; gap: 8px; flex-wrap: wrap; align-items: center; }}
  .controls {{ display: flex; gap: 8px; flex-wrap: wrap; align-items: center; }}
  .btn {{
    cursor: pointer; border: 1px solid var(--border); background: var(--surface); color: var(--text);
    padding: 7px 13px; border-radius: 10px; font-size: 12.5px; font-weight: 700; text-decoration: none;
    display: inline-flex; align-items: center; gap: 6px; transition: all 0.15s ease;
  }}
  .btn:hover {{ border-color: var(--accent); color: var(--accent); }}
  .btn.primary {{ background: var(--green); color: #041d0f; border-color: transparent; }}
  .kpi-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 12px; margin-bottom: 18px; }}
  .kpi {{
    background: var(--surface); border: 1px solid var(--border); border-radius: 14px;
    padding: 14px 16px; box-shadow: var(--shadow);
  }}
  .kpi-lbl {{ font-size: 11px; font-weight: 700; color: var(--muted); text-transform: uppercase; letter-spacing: 0.04em; }}
  .kpi-val {{ font-size: 24px; font-weight: 900; margin: 4px 0 2px; }}
  .kpi-sub {{ font-size: 12px; color: var(--muted); }}
  .toolbar {{
    display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 10px;
    background: var(--surface); border: 1px solid var(--border); border-radius: 14px;
    padding: 12px 14px; margin-bottom: 16px;
  }}
  .tabs {{ display: flex; gap: 7px; flex-wrap: wrap; }}
  .tab {{
    cursor: pointer; border: 1px solid var(--border); background: var(--surface-2); color: var(--text);
    padding: 6px 12px; border-radius: 9px; font-size: 12.5px; font-weight: 700;
  }}
  .tab.active {{ background: var(--accent); color: #061320; border-color: transparent; }}
  .sort-group {{
    display: inline-flex; padding: 3px; border-radius: 10px;
    background: var(--code-bg); border: 1px solid var(--border); gap: 3px;
  }}
  .sort-btn {{
    cursor: pointer; border: none; background: transparent; color: var(--muted);
    padding: 5px 11px; border-radius: 7px; font-size: 12.5px; font-weight: 700; transition: all 0.15s ease;
  }}
  .sort-btn:hover {{ color: var(--text); }}
  .sort-btn.active {{ background: var(--accent); color: #061320; }}
  .pill.time-fresh {{ color: var(--green); background: var(--green-soft); border-color: rgba(34,197,94,0.32); }}
  .pill.time-recent {{ color: var(--accent); background: var(--accent-soft); border-color: transparent; }}
  .pill.time-older {{ color: var(--muted); background: var(--surface-2); border-color: var(--border); }}
  .dup-time {{ font-size: 11.5px; color: var(--muted); margin-right: 4px; }}
  .search {{
    background: var(--code-bg); color: var(--text); border: 1px solid var(--border);
    border-radius: 9px; padding: 7px 12px; font-size: 13px; min-width: 220px; outline: none;
  }}
  .search:focus {{ border-color: var(--accent); }}
  .list {{ display: flex; flex-direction: column; gap: 12px; }}
  .ev-card {{
    background: var(--surface); border: 1px solid var(--border); border-radius: 15px;
    padding: 16px 18px; box-shadow: var(--shadow); transition: border-color 0.15s ease, opacity 0.15s ease;
  }}
  .ev-card:hover {{ border-color: var(--accent); }}
  .ev-card.hot {{ border-left: 4px solid var(--amber); }}
  .ev-card.read {{ opacity: 0.52; }}
  .ev-top {{ display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 8px; margin-bottom: 6px; }}
  .ev-pills {{ display: flex; gap: 6px; flex-wrap: wrap; align-items: center; }}
  .pill {{
    display: inline-flex; align-items: center; gap: 4px; padding: 2px 9px; border-radius: 999px;
    font-size: 11.5px; font-weight: 700; background: var(--surface-2); border: 1px solid var(--border);
  }}
  .pill.amber {{ color: var(--amber); background: var(--amber-soft); border-color: transparent; }}
  .pill.green {{ color: var(--green); background: var(--green-soft); border-color: transparent; }}
  .pill.blue {{ color: var(--accent); background: var(--accent-soft); border-color: transparent; }}
  .pill.purple {{ color: var(--purple); background: var(--purple-soft); border-color: transparent; }}
  .pill.red {{ color: var(--red); background: var(--red-soft); border-color: transparent; }}
  .pill.teal {{ color: #2dd4bf; background: rgba(45,212,191,0.14); border-color: transparent; }}
  [data-theme="light"] .pill.teal {{ color: #0f766e; background: rgba(15,118,110,0.10); }}
  .pill.sig-btn {{ cursor: pointer; transition: border-color 0.15s ease, color 0.15s ease; }}
  .pill.sig-btn:hover {{ border-color: var(--accent); color: var(--accent); }}
  .pill.sig-high {{ color: var(--amber); background: var(--amber-soft); border-color: rgba(245,158,11,0.35); }}
  .pill.match-pill {{ color: var(--green); background: var(--green-soft); border-color: rgba(34,197,94,0.35); }}
  .ev-card.pref-hit {{ border-color: rgba(56,189,248,0.45); }}
  .info-panel {{
    display: none; background: var(--surface); border: 1px solid var(--purple); border-radius: 14px;
    padding: 16px 18px; margin-bottom: 16px; box-shadow: var(--shadow);
  }}
  .info-panel.open {{ display: block; }}
  .formula-box {{
    margin: 10px 0 12px; padding: 10px 14px; border-radius: 10px;
    background: var(--code-bg); border: 1px solid var(--border);
    font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 13px; font-weight: 700;
    color: var(--accent); overflow-x: auto;
  }}
  .factor-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 10px; }}
  .factor-card {{
    background: var(--surface-2); border: 1px solid var(--border); border-radius: 11px; padding: 10px 12px;
    font-size: 12.3px; color: var(--muted); line-height: 1.5;
  }}
  .factor-card strong {{ display: block; color: var(--text); font-size: 12.8px; margin-bottom: 3px; }}
  .tier-row {{
    display: flex; gap: 8px; flex-wrap: wrap; align-items: center; margin-top: 12px; padding-top: 10px;
    border-top: 1px dashed var(--border); font-size: 12.2px; color: var(--muted);
  }}
  .pref-panel {{
    background: var(--surface); border: 1px solid var(--border); border-radius: 14px;
    padding: 13px 15px; margin-bottom: 14px; box-shadow: var(--shadow);
  }}
  .pref-head {{
    display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 8px;
    margin-bottom: 10px;
  }}
  .pref-row {{ display: flex; gap: 7px; flex-wrap: wrap; align-items: center; margin-top: 8px; }}
  .pref-lbl {{ font-size: 12px; font-weight: 700; color: var(--muted); min-width: 66px; }}
  .preset-btn {{
    cursor: pointer; border: 1px solid var(--border); background: var(--code-bg); color: var(--text);
    padding: 5px 10px; border-radius: 8px; font-size: 12px; font-weight: 700; transition: all 0.15s ease;
  }}
  .preset-btn:hover {{ border-color: var(--accent); color: var(--accent); }}
  .preset-btn.active {{ background: var(--purple-soft); color: var(--purple); border-color: var(--purple); }}
  .topic-chip {{
    cursor: pointer; border: 1px solid var(--border); background: var(--surface-2); color: var(--text);
    padding: 5px 11px; border-radius: 999px; font-size: 12.2px; font-weight: 700;
    display: inline-flex; align-items: center; gap: 4px; transition: all 0.15s ease;
  }}
  .topic-chip:hover {{ border-color: var(--accent); }}
  .topic-chip.fav {{
    background: var(--green-soft); color: var(--green); border-color: var(--green);
    box-shadow: 0 0 0 1px rgba(34,197,94,0.18);
  }}
  .kw-input {{
    flex: 1; min-width: 220px; background: var(--code-bg); color: var(--text);
    border: 1px solid var(--border); border-radius: 9px; padding: 6px 11px; font-size: 12.5px; outline: none;
  }}
  .kw-input:focus {{ border-color: var(--accent); }}
  .ev-title {{ margin: 4px 0 6px; font-size: 16.5px; font-weight: 800; line-height: 1.38; }}
  .ev-title a {{ color: var(--text); text-decoration: none; }}
  .ev-title a:hover {{ color: var(--accent); text-decoration: underline; }}
  .ev-snip {{ font-size: 13.2px; color: var(--muted); margin: 0 0 8px; }}
  .ev-more {{ margin-top: 8px; padding-top: 8px; border-top: 1px dashed var(--border); }}
  .ev-more summary {{ cursor: pointer; font-size: 12.5px; font-weight: 700; color: var(--accent); user-select: none; }}
  .dup-list {{ margin: 8px 0 0; padding-left: 18px; display: flex; flex-direction: column; gap: 5px; font-size: 12.5px; }}
  .dup-list a {{ color: var(--text); text-decoration: none; }}
  .dup-list a:hover {{ color: var(--accent); text-decoration: underline; }}
  .mono {{ font-family: ui-monospace, SFMono-Regular, Menlo, monospace; }}
  .toast {{
    position: fixed; bottom: 20px; right: 20px; background: var(--green); color: #052010;
    font-weight: 800; padding: 10px 16px; border-radius: 12px; font-size: 13px;
    opacity: 0; transform: translateY(10px); transition: all 0.2s ease; pointer-events: none;
  }}
  .toast.show {{ opacity: 1; transform: translateY(0); }}
  .btn.accent {{ background: var(--accent); color: #061320; border-color: transparent; font-weight: 800; }}
  .btn.accent:hover {{ filter: brightness(1.08); color: #061320; }}
  .btn:disabled {{ opacity: 0.6; cursor: wait; }}
  .refresh-panel {{
    display: none; background: var(--surface); border: 1px solid var(--accent); border-radius: 14px;
    padding: 14px 16px; margin-bottom: 16px; box-shadow: var(--shadow);
  }}
  .refresh-panel.open {{ display: block; }}
  .refresh-row {{ display: flex; gap: 8px; flex-wrap: wrap; align-items: center; margin-top: 10px; }}
  .tok-input {{
    flex: 1; min-width: 240px; background: var(--code-bg); color: var(--text);
    border: 1px solid var(--border); border-radius: 9px; padding: 7px 11px;
    font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 12.5px; outline: none;
  }}
  .tok-input:focus {{ border-color: var(--accent); }}
  .status-bar {{
    display: none; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 8px;
    background: var(--accent-soft); border: 1px solid var(--accent); border-radius: 12px;
    padding: 10px 14px; margin-bottom: 16px; font-size: 13px; font-weight: 700; color: var(--accent);
  }}
  .status-bar.show {{ display: flex; }}
  .top5-panel {{
    background: linear-gradient(135deg, var(--surface) 0%, var(--surface-2) 100%);
    border: 1px solid var(--accent); border-radius: 15px;
    padding: 14px 16px; margin-bottom: 16px; box-shadow: var(--shadow);
  }}
  .top5-head {{
    display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 8px;
  }}
  .top5-list {{ margin: 10px 0 0; padding: 0; list-style: none; display: flex; flex-direction: column; gap: 8px; }}
  .top5-item {{
    display: flex; align-items: baseline; gap: 9px; padding: 8px 10px; border-radius: 10px;
    background: var(--code-bg); border: 1px solid var(--border); transition: border-color 0.15s ease;
  }}
  .top5-item:hover {{ border-color: var(--accent); }}
  .top5-rank {{
    font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 12px; font-weight: 900;
    color: var(--amber); min-width: 22px; text-align: center;
  }}
  .top5-body {{ flex: 1; min-width: 0; }}
  .top5-link {{ color: var(--text); text-decoration: none; font-size: 14px; font-weight: 800; line-height: 1.4; }}
  .top5-link:hover {{ color: var(--accent); text-decoration: underline; }}
  .top5-meta {{ display: flex; gap: 6px; flex-wrap: wrap; align-items: center; margin-top: 4px; font-size: 11.5px; color: var(--muted); }}
  .ev-orig {{ font-size: 12.2px; color: var(--muted); margin: -2px 0 6px; line-height: 1.4; font-weight: 500; }}
  .seg-group {{
    display: inline-flex; padding: 3px; border-radius: 10px;
    background: var(--code-bg); border: 1px solid var(--border); gap: 3px;
  }}
  .seg-btn {{
    cursor: pointer; border: none; background: transparent; color: var(--muted);
    padding: 5px 10px; border-radius: 7px; font-size: 12.2px; font-weight: 700; transition: all 0.15s ease;
  }}
  .seg-btn:hover {{ color: var(--text); }}
  .seg-btn.active {{ background: var(--accent); color: #061320; }}
  .btn.share {{ background: var(--purple); color: #ffffff; border-color: transparent; font-weight: 800; }}
  .btn.share:hover {{ filter: brightness(1.1); color: #ffffff; }}
  .btn.saved-on {{ background: var(--amber-soft); color: var(--amber); border-color: var(--amber); }}
  .impact-box {{
    margin: 4px 0 8px; padding: 7px 11px; border-radius: 9px;
    background: var(--accent-soft); border-left: 3px solid var(--accent);
    font-size: 12.6px; color: var(--text); line-height: 1.48;
  }}
  .impact-box strong {{ color: var(--accent); }}
  .pill.new-badge {{ color: #052010; background: var(--green); border-color: transparent; font-weight: 900; }}
  .pill.click-pill {{ cursor: pointer; }}
  .pill.click-pill:hover {{ border-color: var(--accent); }}
  .health-panel {{
    display: none; background: var(--surface); border: 1px solid var(--border); border-radius: 14px;
    padding: 13px 15px; margin-bottom: 16px; box-shadow: var(--shadow);
  }}
  .health-panel.open {{ display: block; }}
  .health-grid {{
    display: grid; grid-template-columns: repeat(auto-fill, minmax(195px, 1fr)); gap: 7px; margin-top: 10px;
  }}
  .health-item {{
    display: flex; justify-content: space-between; align-items: center; gap: 6px;
    padding: 5px 9px; border-radius: 8px; background: var(--code-bg); border: 1px solid var(--border);
    font-size: 11.8px;
  }}
  .health-item.bad {{ border-color: var(--red); color: var(--red); }}
  .date-sel {{
    background: var(--surface); color: var(--text); border: 1px solid var(--border);
    border-radius: 9px; padding: 6px 10px; font-size: 12.2px; font-weight: 700; cursor: pointer; outline: none;
  }}
  .date-sel:focus {{ border-color: var(--accent); }}
  .card-actions {{ display: flex; gap: 6px; align-items: center; }}
  .digest-panel {{
    background: linear-gradient(135deg, rgba(56,189,248,0.12) 0%, rgba(168,85,247,0.10) 100%);
    border: 1px solid rgba(56,189,248,0.45); border-radius: 15px;
    padding: 15px 18px; margin-bottom: 14px; box-shadow: var(--shadow);
  }}
  .digest-head {{ display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 8px; margin-bottom: 6px; }}
  .digest-title {{ font-size: 16px; font-weight: 900; color: var(--text); margin: 2px 0 6px; }}
  .digest-body {{ font-size: 13.6px; color: var(--text); line-height: 1.65; margin: 0; opacity: 0.94; }}
  .digest-themes {{ display: flex; gap: 6px; flex-wrap: wrap; margin-top: 9px; }}
  .stats-drawer {{ display: none; margin-bottom: 14px; }}
  .stats-drawer.open {{ display: block; }}
  .pref-extra {{ display: none; margin-top: 8px; padding-top: 8px; border-top: 1px dashed var(--border); }}
  .pref-extra.open {{ display: block; }}
  .ev-bullets {{
    margin: 4px 0 8px; padding: 6px 10px; border-radius: 9px;
    background: var(--surface-2); border: 1px solid var(--border);
  }}
  .ev-bullets summary {{ cursor: pointer; font-size: 12.2px; font-weight: 700; color: var(--green); user-select: none; }}
  .ev-bullets ul {{ margin: 6px 0 2px; padding-left: 18px; font-size: 12.6px; color: var(--text); line-height: 1.55; }}
  .load-more-wrap {{ display: flex; justify-content: center; gap: 10px; margin-top: 16px; flex-wrap: wrap; }}
  .modal-mask {{
    display: none; position: fixed; inset: 0; z-index: 999;
    background: rgba(4, 8, 18, 0.78); backdrop-filter: blur(4px);
    align-items: center; justify-content: center; padding: 16px;
  }}
  .modal-mask.open {{ display: flex; }}
  .modal-box {{
    background: var(--surface); border: 1px solid var(--border); border-radius: 16px;
    max-width: 520px; width: 100%; max-height: 92vh; overflow-y: auto;
    padding: 16px; box-shadow: 0 24px 60px rgba(0,0,0,0.55);
  }}
  .poster-preview {{ width: 100%; border-radius: 12px; border: 1px solid var(--border); margin: 10px 0; display: block; }}
  @media (max-width: 680px) {{
    .wrap {{ padding: 14px 12px 52px; }}
    h1 {{ font-size: 20px; }}
    .kpi-grid {{ grid-template-columns: repeat(2, 1fr); gap: 8px; }}
    .kpi {{ padding: 11px 12px; }}
    .kpi-val {{ font-size: 20px; }}
    .ev-card {{ padding: 13px 14px; }}
    .ev-title {{ font-size: 15.5px; }}
    .search, .kw-input {{ min-width: 100%; width: 100%; }}
    .demo-nav {{ padding: 8px 10px; gap: 6px; }}
    .demo-nav a {{ padding: 4px 8px; font-size: 11.5px; }}
  }}
</style>
</head>
<body>
<div class="wrap">
  <nav class="demo-nav" id="hubNav" style="display:{'flex' if show_hub_nav else 'none'};">
    <a href="index.html">🏠 总览首页</a>
    <a href="markdown-it.html">Demo 1: markdown-it</a>
    <a href="rag-fiqa.html">Demo 2: 词法 RAG</a>
    <a href="hybrid-rag-fiqa.html">Demo 3: Hybrid RAG</a>
    <a href="pii-redactor.html">Demo 4: 隐私脱敏</a>
    <a href="news-dedup.html">Demo 5: 资讯去重评测</a>
    <a href="redact.html">🛡️ 脱敏工具</a>
    <a href="brief-sample.html" class="active">📰 今日早报示例</a>
  </nav>

  <header>
    <div>
      <div class="kicker">⚡ Daily Signal Brief · 全球多主题实时中文智能早报（自动去重 · 双语翻译 · 0 Token）</div>
      <h1 id="pageTitle"></h1>
      <div class="sub" id="pageSub"></div>
    </div>
    <div class="controls">
      <button class="btn accent" id="refreshNowBtn">🔄 刷新最新</button>
      <select class="date-sel" id="dateSelect" title="切换近 7 天历史归档" style="display:none;"></select>
      <button class="btn share" id="posterBtn">🖼️ 生成海报</button>
      <button class="btn" id="copyWechatBtn">📤 复制早报</button>
      <button class="btn" id="statsToggleBtn" title="查看抓取与去重数据监控">📊 监控</button>
      <button class="btn" id="signalInfoBtn" title="查看推荐分算法透明说明">ℹ️ 算法</button>
      <button class="btn primary" id="copyLlmBtn" title="复制压缩版 Top 15 发给 AI 深度总结">🤖 喂给 AI</button>
      {'<a class="btn" href="./rss.xml" target="_blank" rel="noopener noreferrer" title="RSS 订阅源">📡 RSS</a>' if standalone_app else '<a class="btn" href="app/index.html" title="打开无技术导航栏的纯净独立 App 版">📱 纯净 App</a>'}
      <button class="btn" id="themeBtn">浅色</button>
      <button class="btn" id="refreshCfgBtn" title="管理员设置：配置一键即时抓取 Token">⚙️</button>
    </div>
  </header>

  <div class="status-bar" id="refreshStatusBar">
    <span id="refreshStatusText">⏳ 正在检查最新早报...</span>
    <span class="mono" id="refreshTimer" style="font-size:12px;"></span>
  </div>

  <section class="health-panel" id="healthPanel">
    <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:8px;">
      <strong style="font-size:13.8px;" id="healthTitle">📡 订阅源实时健康状态</strong>
      <button class="btn" id="closeHealthBtn" style="padding:3px 9px; font-size:12px;">✕ 关闭</button>
    </div>
    <div class="health-grid" id="healthGrid"></div>
  </section>

  <section class="info-panel" id="signalInfoPanel">
    <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:8px;">
      <strong style="font-size:14.5px;">📐 什么是「推荐分（Signal）」？—— 纯本地实时推荐算法透明拆解（0 Token）</strong>
      <button class="btn" id="closeInfoBtn" style="padding:3px 9px; font-size:12px;">✕ 关闭</button>
    </div>
    <div style="font-size:12.8px; color:var(--muted); margin-top:6px;">
      <code>推荐分（Signal）</code>衡量<b>「一条事件有多值得你优先阅读」</b>。系统先用去重聚类引擎把跨媒体重复报道合并为单一事件，再按下面 4 项因子实时相乘打分；当你调整下方<b>关注主题</b>或<b>自定义关键词</b>（支持中英文同义词互通）时，浏览器会在 1 毫秒内动态重算全站每一条新闻的推荐分并重排：
    </div>
    <div class="formula-box">
      推荐分 (Signal) = 多源共振 × 媒体权威权重 × 核心词与个人偏好加权（主题 + 自定义词） × 时间新鲜度
    </div>
    <div class="factor-grid">
      <div class="factor-card">
        <strong>1. 🔥 多源共振（核心放大器）</strong>
        同一件事被越多篇、越多不同媒体同时报道，分值越高：单篇报道 <code>1.0×</code>，3 家媒体 5 篇约 <code>4.8×</code>，6 家媒体 15 篇可达 <code>8.2×</code>。
      </div>
      <div class="factor-card">
        <strong>2. 🏛️ 媒体权威权重</strong>
        按源头公信力预设基础权重：如美联储 <code>1.40</code>、WSJ / NYT / BBC / FT中文 / 华尔街见闻 / OpenAI <code>1.35</code>、STAT / The Block / 量子位 <code>1.25–1.30</code>、社区讨论源 <code>0.90</code>。
      </div>
      <div class="factor-card">
        <strong>3. 🎯 动态主题与关键词偏好（中英互通）</strong>
        勾选你关注的主题后，主频道命中 <b>×2.20 (+120%)</b>，跨频道标题语义命中 <b>×1.60 (+60%)</b>，其余主题柔降至 <code>0.40×</code>；自定义关注词每命中 1 词额外 <b>+80%</b>（上限 +200%，如输「英伟达」「降息」自动同步命中英文 <code>Nvidia / rate cut</code>）。
      </div>
      <div class="factor-card">
        <strong>4. ⏱️ 时间新鲜度</strong>
        刚发布的突发拿满分 <code>1.00×</code>，随发布时长平滑衰减（最低保底 <code>0.65×</code>），确保重要深度报道不会过快沉底。
      </div>
    </div>
    <div class="tier-row">
      <strong style="color:var(--text);">分值速查：</strong>
      <span class="pill mono">1.0 – 2.2 普通单源快讯</span>
      <span class="pill blue mono">2.3 – 6.0 重点焦点 / 偏好命中</span>
      <span class="pill amber mono">6.0+ 跨源刷屏级大事件</span>
      <span style="margin-left:auto;">💡 鼠标悬停在任意卡片的 <code>推荐分 X.X</code> 上，可查看该条新闻的实时逐项拆解公式。</span>
    </div>
  </section>

  <section class="refresh-panel" id="refreshPanel">
    <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:8px;">
      <strong style="font-size:14px;">⚙️ 管理员设置：随时一键触发云端抓取最新新闻（0 Token · 约 35 秒自动刷新）</strong>
      <button class="btn" id="closePanelBtn" style="padding:3px 9px; font-size:12px;">✕ 关闭</button>
    </div>
    <div style="font-size:12.5px; color:var(--muted); margin-top:6px;">
      <b>说明：</b>普通读者无需任何配置，系统每 30 分钟自动更新全站内容。如果你是站长/管理员，希望不等定时任务随时即时抓取，可配置个人 GitHub Fine-Grained Token（仅勾选仓库 <code>dark-factory-showcase</code> 的 <code>Actions: Read and write</code> 权限；Token <b>仅存于你当前浏览器本地</b>，绝不上传）：
      <a href="https://github.com/settings/personal-access-tokens/new" target="_blank" rel="noopener noreferrer" style="color:var(--accent); font-weight:700;">新建 Token ↗</a>
    </div>
    <div class="refresh-row">
      <input class="tok-input" id="patInput" type="password" placeholder="粘贴 github_pat_...（仅存本地 localStorage）" />
      <button class="btn accent" id="saveAndRunBtn">💾 保存并立即抓取</button>
      <button class="btn" id="clearPatBtn">🗑️ 清除本地 Token</button>
    </div>
    <div class="refresh-row" style="padding-top:10px; border-top:1px dashed var(--border);">
      <span style="font-size:12.5px; color:var(--muted);"><b>快捷方式：</b></span>
      <a class="btn" id="ghDispatchLink" href="https://github.com/ChengTang1205/dark-factory-showcase/actions/workflows/update-brief.yml" target="_blank" rel="noopener noreferrer">🔗 去 GitHub 点 Run workflow ↗</a>
      <button class="btn" id="watchLatestBtn">👀 监听云端构建完成后自动刷新</button>
      <button class="btn" id="hardReloadBtn">♻️ 强制拉取线上最新缓存</button>
    </div>
  </section>

  <div class="stats-drawer" id="statsDrawer">
    <section class="kpi-grid" id="kpiGrid"></section>
  </div>

  <section class="digest-panel" id="digestPanel" style="display:none;">
    <div class="digest-head">
      <span class="pill blue">🧠 AI 主编 60 秒全局总览</span>
      <span class="mono" id="digestSourceLbl" style="font-size:11.5px; color:var(--muted);"></span>
    </div>
    <div class="digest-title" id="digestTitle"></div>
    <p class="digest-body" id="digestBody"></p>
    <div class="digest-themes" id="digestThemes"></div>
  </section>

  <section class="top5-panel" id="top5Panel">
    <div class="top5-head">
      <div style="display:flex; align-items:center; gap:8px; flex-wrap:wrap;">
        <strong style="font-size:14.2px;">📌 30 秒速览 · 今日 5 大必看</strong>
        <span class="pill amber" id="top5ContextPill">综合全景</span>
      </div>
      <div style="display:flex; align-items:center; gap:7px; flex-wrap:wrap;">
        <button class="btn" id="copyTop5Btn" style="padding:3px 9px; font-size:11.8px;">📤 复制这 5 条</button>
        <button class="btn" id="toggleTop5Btn" style="padding:3px 9px; font-size:11.8px;">▾ 收起</button>
      </div>
    </div>
    <ol class="top5-list" id="top5List"></ol>
  </section>

  <section class="pref-panel" id="prefPanel">
    <div class="pref-head" style="margin-bottom:0;">
      <div style="display:flex; align-items:center; gap:7px; flex-wrap:wrap; flex:1;">
        <span class="pref-lbl" style="min-width:auto;">🎯 场景：</span>
        <div id="presetGroup" style="display:flex; gap:5px; flex-wrap:wrap;"></div>
        <span class="pill blue" id="prefStatusPill" style="font-size:11px;">综合全景</span>
      </div>
      <div style="display:flex; align-items:center; gap:7px; flex-wrap:wrap;">
        <button class="btn" id="togglePrefExtraBtn" style="padding:3px 9px; font-size:11.8px;">⚙️ 定制主题与关注词 ▾</button>
      </div>
    </div>
    <div class="pref-extra" id="prefExtra">
      <div class="pref-row" style="margin-top:0;">
        <span class="pref-lbl">重点主题：</span>
        <div id="topicPrefGroup" style="display:flex; gap:6px; flex-wrap:wrap;"></div>
      </div>
      <div class="pref-row">
        <span class="pref-lbl">关注词加权：</span>
        <input class="kw-input" id="customKwInput" type="text" placeholder="输入关注的公司/话题（中英互通，逗号分隔，如: 英伟达, 美联储, 降息, 比特币, 黄金）→ +80% 推荐分" />
      </div>
      <div class="pref-row" style="justify-content:space-between;">
        <label style="font-size:12.3px; color:var(--muted); display:inline-flex; gap:5px; align-items:center; cursor:pointer;">
          <input type="checkbox" id="onlyFavToggle" /> 仅看我关注的主题
        </label>
        <div style="display:flex; gap:7px; flex-wrap:wrap;">
          <button class="btn" id="copyPrefLinkBtn" style="padding:3px 9px; font-size:11.8px;" title="复制包含当前主题与关注词的专属链接发给同事">🔗 复制专属链接</button>
          <button class="btn" id="resetPrefBtn" style="padding:3px 9px; font-size:11.8px;">↺ 重置默认</button>
        </div>
      </div>
    </div>
  </section>

  <section class="toolbar">
    <div class="tabs" id="catTabs"></div>
    <div style="display:flex; gap:8px; align-items:center; flex-wrap:wrap;">
      <div class="sort-group" id="sortGroup" role="group" aria-label="排序方式">
        <button class="sort-btn" data-sort="time">🕒 最新时间优先</button>
        <button class="sort-btn" data-sort="signal">🔥 推荐分优先</button>
      </div>
      <div class="seg-group" id="transGroup" role="group" aria-label="译文显示">
        <button class="seg-btn" data-trans="bi">译 双语</button>
        <button class="seg-btn" data-trans="zh">中 纯中文</button>
        <button class="seg-btn" data-trans="orig">EN 原文</button>
      </div>
      <div class="seg-group" id="srcLangGroup" role="group" aria-label="来源语言">
        <button class="seg-btn" data-lang="all">🌐 全部源</button>
        <button class="seg-btn" data-lang="zh">🇨🇳 仅中文源</button>
        <button class="seg-btn" data-lang="en">🇺🇸 仅英文源</button>
      </div>
      <div class="seg-group" id="timeWinGroup" role="group" aria-label="时间范围">
        <button class="seg-btn" data-win="0">全部 48h</button>
        <button class="seg-btn" data-win="2">⚡ 近 2h</button>
        <button class="seg-btn" data-win="12">🕒 近 12h</button>
      </div>
      <label style="font-size:12.3px; color:var(--muted); display:inline-flex; gap:4px; align-items:center; cursor:pointer;">
        <input type="checkbox" id="onlyNewToggle" /> <span id="onlyNewLbl">🆕 仅看新增</span>
      </label>
      <label style="font-size:12.3px; color:var(--muted); display:inline-flex; gap:4px; align-items:center; cursor:pointer;">
        <input type="checkbox" id="hideReadToggle" /> 👁️ 隐藏已读
      </label>
      <label style="font-size:12.3px; color:var(--muted); display:inline-flex; gap:4px; align-items:center; cursor:pointer;">
        <input type="checkbox" id="multiOnly" /> 多源热点 (≥2)
      </label>
      <input class="search" id="searchBox" type="search" placeholder="搜索中英文词（如 英伟达 / 降息 / 比特币，中英互通）..." />
    </div>
  </section>

  <section class="list" id="eventList"></section>
  <div class="load-more-wrap" id="loadMoreWrap"></div>
</div>

<div class="modal-mask" id="posterModal">
  <div class="modal-box">
    <div style="display:flex; justify-content:space-between; align-items:center; gap:8px;">
      <strong style="font-size:14.5px;">🖼️ 今日早报长图海报（长按或点击下载发群 / 朋友圈）</strong>
      <button class="btn" id="closePosterBtn" style="padding:3px 9px; font-size:12px;">✕ 关闭</button>
    </div>
    <img class="poster-preview" id="posterImg" alt="信号早报海报预览" />
    <div style="display:flex; gap:8px; justify-content:flex-end; flex-wrap:wrap;">
      <button class="btn" id="posterThemeToggleBtn">🌓 切换浅色/深色海报</button>
      <a class="btn accent" id="posterDownloadLink" download="signal-brief-poster.png">⬇️ 下载高清海报 (PNG)</a>
    </div>
  </div>
</div>
<div class="toast" id="toast"></div>

<script id="brief-data" type="application/json">{safe_json}</script>
<script>
const IS_STANDALONE_APP = {'true' if standalone_app else 'false'};
let D = JSON.parse(document.getElementById("brief-data").textContent);
let activeCat = "all";
let query = "";
let multiOnly = false;
let timeWinHours = 0;
let onlyNew = false;
let hideRead = false;
let displayLimit = 30;
let posterLightMode = false;
const SORT_KEY = "daily_brief_sort_v1";
const PREF_KEY = "daily_brief_prefs_v1";
const TRANS_KEY = "daily_brief_trans_v1";
const TOP5_FOLD_KEY = "daily_brief_top5_fold_v1";
const SAVED_KEY = "daily_brief_saved_v1";
const LAST_VISIT_KEY = "daily_brief_last_visit_v1";
let sortMode = localStorage.getItem(SORT_KEY) === "signal" ? "signal" : "time";
let transMode = ["bi", "zh", "orig"].includes(localStorage.getItem(TRANS_KEY)) ? localStorage.getItem(TRANS_KEY) : "bi";
let srcLang = "all";
let top5Collapsed = localStorage.getItem(TOP5_FOLD_KEY) === "1";
const readIds = new Set(JSON.parse(localStorage.getItem("daily_brief_read_v1") || "[]"));

// Track previous visit timestamp so newly arrived stories show a crisp "🆕 新" badge
const prevVisitTs = Number(localStorage.getItem(LAST_VISIT_KEY) || "0");
localStorage.setItem(LAST_VISIT_KEY, String(Math.floor(Date.now() / 1000)));

function loadSavedMap() {{
  try {{
    const obj = JSON.parse(localStorage.getItem(SAVED_KEY) || "{{}}");
    return (obj && typeof obj === "object") ? obj : {{}};
  }} catch (_) {{ return {{}}; }}
}}
let savedMap = loadSavedMap();
function saveSavedMap() {{ localStorage.setItem(SAVED_KEY, JSON.stringify(savedMap)); }}
function isEventNew(ev) {{
  return prevVisitTs > 0 && (ev.published_ts || 0) > prevVisitTs;
}}

const TOPIC_ORDER = ["finance", "ai_tech", "world", "science", "crypto", "cn"];
const CAT_META = {{
  all:     {{ label: "🔥 全部主题", short: "全部", cls: "blue" }},
  finance: {{ label: "📈 金融 / 宏观", short: "金融宏观", cls: "green" }},
  ai_tech: {{ label: "🤖 AI / 科技", short: "AI科技", cls: "blue" }},
  world:   {{ label: "🌍 全球要闻", short: "全球要闻", cls: "red" }},
  science: {{ label: "🧬 科学 / 医药", short: "科学医药", cls: "teal" }},
  crypto:  {{ label: "🪙 Web3 / 加密", short: "Web3加密", cls: "amber" }},
  cn:      {{ label: "🇨🇳 中文商业科技", short: "中文商业", cls: "purple" }},
}};

const PRESETS = [
  {{ id: "all",     label: "✨ 综合全景",     topics: [],                         kws: "" }},
  {{ id: "finance", label: "💼 金融投研",     topics: ["finance", "world", "cn"], kws: "" }},
  {{ id: "ai",      label: "🤖 AI 与硬科技",  topics: ["ai_tech", "science"],     kws: "" }},
  {{ id: "crypto",  label: "🪙 Web3 加密",    topics: ["crypto", "finance"],      kws: "" }},
  {{ id: "science", label: "🧬 科学医药前沿", topics: ["science", "ai_tech"],     kws: "" }},
  {{ id: "cn",      label: "🇨🇳 中文商业焦点", topics: ["cn", "finance", "ai_tech"], kws: "" }},
];

// Bilingual Chinese <-> English Synonym Dictionary for seamless search & custom watchlist matching
const SYNONYM_GROUPS = [
  ["英伟达", "nvidia", "nvda"],
  ["黄仁勋", "jensen huang", "jensen"],
  ["美联储", "fed", "federal reserve", "fomc"],
  ["鲍威尔", "powell", "jerome powell"],
  ["降息", "rate cut", "cut rates", "cuts rates", "easing"],
  ["加息", "rate hike", "hike rates", "tightening"],
  ["利率", "interest rate", "rates"],
  ["通胀", "inflation", "cpi", "pce"],
  ["美股", "wall street", "s&p 500", "s&p", "nasdaq", "dow", "stocks"],
  ["纳斯达克", "nasdaq"],
  ["标普", "s&p 500", "s&p"],
  ["黄金", "gold", "bullion"],
  ["原油", "石油", "oil", "crude", "opec"],
  ["美元", "dollar", "usd"],
  ["美债", "国债", "收益率", "treasury", "bond", "yield"],
  ["央行", "central bank", "ecb", "boj", "pboc"],
  ["财报", "业绩", "营收", "earnings", "revenue", "guidance"],
  ["关税", "贸易战", "tariff", "tariffs", "trade war"],
  ["比特币", "bitcoin", "btc"],
  ["以太坊", "ethereum", "eth"],
  ["加密货币", "加密", "虚拟货币", "crypto", "cryptocurrency"],
  ["稳定币", "stablecoin", "usdt", "usdc"],
  ["区块链", "blockchain", "web3", "defi"],
  ["人工智能", "ai", "artificial intelligence"],
  ["大模型", "语言模型", "llm", "foundation model", "gpt"],
  ["智能体", "agent", "agents", "agentic"],
  ["芯片", "半导体", "算力", "chip", "chips", "semiconductor", "gpu"],
  ["开源", "open source", "open-source"],
  ["机器人", "具身智能", "robot", "robotics", "humanoid"],
  ["苹果", "apple", "aapl", "iphone"],
  ["微软", "microsoft", "msft"],
  ["谷歌", "google", "alphabet", "gemini"],
  ["特斯拉", "tesla", "tsla"],
  ["马斯克", "musk", "elon musk"],
  ["亚马逊", "amazon", "amzn", "aws"],
  ["脸书", "扎克伯格", "meta", "zuckerberg"],
  ["奥特曼", "sam altman", "altman"],
  ["特朗普", "川普", "trump"],
  ["白宫", "white house"],
  ["参议院", "国会", "senate", "congress"],
  ["欧盟", "欧洲", "eu", "europe", "european"],
  ["中国", "china", "chinese"],
  ["乌克兰", "ukraine", "ukrainian"],
  ["俄罗斯", "russia", "russian"],
  ["以色列", "加沙", "中东", "israel", "gaza", "middle east"],
  ["伊朗", "iran"],
  ["制裁", "sanctions"],
  ["量子", "quantum"],
  ["癌症", "抗癌", "肿瘤", "cancer", "tumor"],
  ["疫苗", "vaccine"],
  ["医药", "制药", "生物医药", "pharma", "biotech", "fda", "drug"],
  ["基因", "gene", "crispr", "dna"],
  ["气候", "碳中和", "climate", "carbon"],
  ["核聚变", "核能", "fusion", "nuclear"],
  ["太空", "航天", "space", "nasa", "spacex"],
  ["新能源", "电动车", "ev", "electric vehicle"],
  ["自动驾驶", "autonomous", "self-driving", "robotaxi"],
];

function expandTerm(rawTerm) {{
  const t = String(rawTerm || "").trim().toLowerCase();
  if (!t) return [];
  const out = new Set([t]);
  for (const grp of SYNONYM_GROUPS) {{
    if (grp.some(w => w === t || (t.length >= 2 && w.includes(t)) || (w.length >= 2 && t.includes(w)))) {{
      for (const w of grp) out.add(w);
    }}
  }}
  return [...out];
}}

function loadPrefs() {{
  try {{
    const p = JSON.parse(localStorage.getItem(PREF_KEY) || "{{}}");
    return {{
      favTopics: Array.isArray(p.favTopics) ? p.favTopics.filter(t => TOPIC_ORDER.includes(t)) : [],
      onlyFav: !!p.onlyFav,
      customKwRaw: typeof p.customKwRaw === "string" ? p.customKwRaw : "",
      preset: typeof p.preset === "string" ? p.preset : "all",
    }};
  }} catch (_) {{
    return {{ favTopics: [], onlyFav: false, customKwRaw: "", preset: "all" }};
  }}
}}
let prefs = loadPrefs();
function savePrefs() {{ localStorage.setItem(PREF_KEY, JSON.stringify(prefs)); }}

function parseCustomKws(raw) {{
  return String(raw || "")
    .split(/[,，、;；\\n]+/)
    .map(s => s.trim().toLowerCase())
    .filter(Boolean)
    .slice(0, 15);
}}
function matchKeyword(textLower, kw) {{
  if (/^[a-z0-9_.\\-&+]+$/i.test(kw) && kw.length <= 4) {{
    const escaped = kw.replace(/[.*+?^${{}}()|[\\]\\\\]/g, "\\\\$&");
    return new RegExp(`(?<![a-z0-9])${{escaped}}(?![a-z0-9])`, "i").test(textLower);
  }}
  return textLower.includes(kw);
}}
function matchExpandedTerm(textLower, term) {{
  const variants = expandTerm(term);
  return variants.some(v => matchKeyword(textLower, v));
}}

function esc(s) {{ return String(s ?? "").replace(/[&<>"']/g, c => ({{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}})[c]); }}
function toast(msg) {{
  const el = document.getElementById("toast"); el.textContent = msg; el.classList.add("show");
  clearTimeout(window._tt); window._tt = setTimeout(() => el.classList.remove("show"), 2800);
}}

function pad2(n) {{ return String(n).padStart(2, "0"); }}
function fmtExactTime(ts) {{
  if (!ts) return "";
  const d = new Date(ts * 1000);
  return `${{pad2(d.getMonth() + 1)}}-${{pad2(d.getDate())}} ${{pad2(d.getHours())}}:${{pad2(d.getMinutes())}}`;
}}
function fmtRelTime(ts) {{
  if (!ts) return "时间未知";
  const nowSec = Math.max(Date.now() / 1000, D.generated_ts || 0);
  const diff = Math.max(0, Math.floor(nowSec - ts));
  if (diff < 60) return "刚刚";
  if (diff < 3600) return `${{Math.floor(diff / 60)}} 分钟前`;
  if (diff < 86400) return `${{Math.floor(diff / 3600)}} 小时前`;
  return `${{Math.floor(diff / 86400)}} 天前`;
}}
function fmtTimePill(ts) {{
  if (!ts) return "🕒 时间未知";
  return `🕒 ${{fmtRelTime(ts)}} · ${{fmtExactTime(ts)}}`;
}}
function timePillClass(ts) {{
  if (!ts) return "time-older";
  const nowSec = Math.max(Date.now() / 1000, D.generated_ts || 0);
  const ageMin = Math.max(0, (nowSec - ts) / 60);
  if (ageMin <= 60) return "time-fresh";
  if (ageMin <= 360) return "time-recent";
  return "time-older";
}}

function getEventDisplay(ev) {{
  const hasZh = ev.lang === "en" && !!(ev.title_zh && ev.title_zh.trim());
  const hasSnipZh = ev.lang === "en" && !!(ev.snippet_zh && ev.snippet_zh.trim());
  if (transMode === "orig" || !hasZh) {{
    return {{
      primaryTitle: ev.title,
      subTitle: "",
      snippet: (transMode !== "orig" && hasSnipZh) ? ev.snippet_zh : ev.snippet,
    }};
  }}
  if (transMode === "zh") {{
    return {{
      primaryTitle: ev.title_zh,
      subTitle: "",
      snippet: hasSnipZh ? ev.snippet_zh : ev.snippet,
    }};
  }}
  // bi (bilingual)
  return {{
    primaryTitle: ev.title_zh,
    subTitle: ev.title,
    snippet: hasSnipZh ? ev.snippet_zh : ev.snippet,
  }};
}}

function computeSignal(ev, customKws) {{
  const nowSec = Math.max(Date.now() / 1000, D.generated_ts || 0);
  const ageH = ev.published_ts > 0 ? Math.max(0, (nowSec - ev.published_ts) / 3600) : 12;
  const recency = 1.0 / (1.0 + ageH / 24.0);
  const freshFactor = 0.65 + 0.35 * recency;

  const resonance = ev.resonance || 1.0;
  const avgWeight = ev.avg_weight || 1.0;
  const baseKwFactor = 1.0 + Math.min(0.6, (ev.base_kw_hits || 0) * 0.12);

  const evTopics = (ev.topics && ev.topics.length) ? ev.topics : [ev.category];
  let topicFactor = 1.0;
  let topicMatchType = "none";
  if (prefs.favTopics.length > 0) {{
    if (prefs.favTopics.includes(ev.category)) {{
      topicFactor = 2.20;
      topicMatchType = "primary";
    }} else if (evTopics.some(t => prefs.favTopics.includes(t))) {{
      topicFactor = 1.60;
      topicMatchType = "cross";
    }} else {{
      topicFactor = 0.40;
    }}
  }}

  const matchedKws = [];
  if (customKws.length > 0) {{
    const hay = `${{ev.title}} ${{ev.title_zh || ""}} ${{ev.snippet}} ${{ev.snippet_zh || ""}}`.toLowerCase();
    for (const kw of customKws) {{
      if (matchExpandedTerm(hay, kw)) matchedKws.push(kw);
    }}
  }}
  const userKwFactor = 1.0 + Math.min(2.0, matchedKws.length * 0.80);
  const seenFactor = (ev.seen_before && ev.count < 3) ? 0.45 : 1.0;

  const score = resonance * avgWeight * baseKwFactor * topicFactor * userKwFactor * freshFactor * seenFactor;
  const parts = [
    `共振 ${{resonance.toFixed(2)}}`,
    `权威 ${{avgWeight.toFixed(2)}}`,
    `核心词 ${{baseKwFactor.toFixed(2)}}`,
  ];
  if (prefs.favTopics.length > 0) parts.push(`主题偏好 ${{topicFactor.toFixed(2)}}`);
  if (matchedKws.length > 0) parts.push(`关注词 ${{userKwFactor.toFixed(2)}}`);
  parts.push(`新鲜度 ${{freshFactor.toFixed(2)}}`);
  if (seenFactor < 1) parts.push(`昨日降权 0.45`);
  const breakdown = `推荐分 ${{score.toFixed(1)}} (Signal) = ${{parts.join(" × ")}}（点击查看算法说明）`;

  return {{
    score,
    topicMatchType,
    matchedKws,
    breakdown,
    isPrefHit: topicMatchType !== "none" || matchedKws.length > 0,
  }};
}}

function syncToolbarControls() {{
  document.querySelectorAll("#sortGroup .sort-btn").forEach(b => {{
    b.classList.toggle("active", b.dataset.sort === sortMode);
  }});
  document.querySelectorAll("#transGroup .seg-btn").forEach(b => {{
    b.classList.toggle("active", b.dataset.trans === transMode);
  }});
  document.querySelectorAll("#srcLangGroup .seg-btn").forEach(b => {{
    b.classList.toggle("active", b.dataset.lang === srcLang);
  }});
  document.querySelectorAll("#timeWinGroup .seg-btn").forEach(b => {{
    b.classList.toggle("active", Number(b.dataset.win) === timeWinHours);
  }});
  const newCnt = D.events.filter(isEventNew).length;
  const lbl = document.getElementById("onlyNewLbl");
  if (lbl) lbl.textContent = prevVisitTs > 0 ? `🆕 仅看新增 (${{newCnt}})` : "🆕 仅看新增";
}}

function getVisibleEvents(overrideSort = null) {{
  const q = query.trim().toLowerCase();
  const qTokens = q ? q.split(/\\s+/).filter(Boolean) : [];
  const customKws = parseCustomKws(prefs.customKwRaw);
  const nowSec = Math.max(Date.now() / 1000, D.generated_ts || 0);
  const sourcePool = activeCat === "saved" ? Object.values(savedMap) : D.events;
  const scored = [];
  for (const ev of sourcePool) {{
    if (activeCat !== "all" && activeCat !== "saved" && ev.category !== activeCat) continue;
    if (srcLang !== "all" && (ev.lang || "en") !== srcLang) continue;
    if (multiOnly && (ev.count || 1) < 2) continue;
    if (hideRead && readIds.has(ev.id)) continue;
    if (onlyNew && activeCat !== "saved" && !isEventNew(ev)) continue;
    if (timeWinHours > 0 && activeCat !== "saved") {{
      const ts = ev.published_ts || 0;
      if (!ts || (nowSec - ts) > timeWinHours * 3600) continue;
    }}
    const sig = computeSignal(ev, customKws);
    if (activeCat !== "saved" && prefs.onlyFav && prefs.favTopics.length > 0 && sig.topicMatchType === "none" && sig.matchedKws.length === 0) {{
      continue;
    }}
    if (qTokens.length) {{
      const hay = `${{ev.title}} ${{ev.title_zh || ""}} ${{ev.snippet}} ${{ev.snippet_zh || ""}} ${{ev.impact_zh || ""}} ${{(ev.sources || []).join(" ")}}`.toLowerCase();
      if (!qTokens.every(tok => matchExpandedTerm(hay, tok))) continue;
    }}
    scored.push({{ ev, sig }});
  }}
  const mode = overrideSort || sortMode;
  scored.sort((a, b) => {{
    if (mode === "time") {{
      const ta = a.ev.published_ts || 0;
      const tb = b.ev.published_ts || 0;
      if (tb !== ta) return tb - ta;
      return (b.sig.score - a.sig.score) || ((b.ev.count || 1) - (a.ev.count || 1));
    }}
    if (Math.abs(b.sig.score - a.sig.score) > 1e-6) return b.sig.score - a.sig.score;
    if ((b.ev.count || 1) !== (a.ev.count || 1)) return (b.ev.count || 1) - (a.ev.count || 1);
    return (b.ev.published_ts || 0) - (a.ev.published_ts || 0);
  }});
  return scored;
}}

function renderHealth() {{
  const fs = D.feed_status || [];
  const failed = fs.filter(x => !x.ok).length;
  const cached = fs.filter(x => x.cached).length;
  const note = failed ? ` · ${{failed}} 个异常` : (cached ? ` · ${{cached}} 个缓存兜底` : " · 全部实时在线");
  document.getElementById("healthTitle").textContent = `📡 订阅源健康面板（${{D.feeds_ok}} / ${{D.feeds_total}} 可用${{note}}）`;
  document.getElementById("healthGrid").innerHTML = fs.map(x => `
    <div class="health-item ${{x.ok ? "" : "bad"}}">
      <span style="overflow:hidden; text-overflow:ellipsis; white-space:nowrap;">${{x.cached ? "🟡" : (x.ok ? "🟢" : "🔴")}} ${{esc(x.name)}}</span>
      <span class="mono" style="color:var(--muted); flex-shrink:0;">${{x.cached ? `兜底 ${{x.count}}条` : (x.ok ? `${{x.count}}条` : esc(x.err || "超时"))}}</span>
    </div>
  `).join("");
}}

function renderDigest() {{
  const panel = document.getElementById("digestPanel");
  const dig = D.daily_digest || {{}};
  if (!dig.summary) {{
    panel.style.display = "none";
    return;
  }}
  panel.style.display = "block";
  document.getElementById("digestTitle").textContent = dig.headline || "今日全球焦点总览";
  document.getElementById("digestBody").textContent = dig.summary;
  document.getElementById("digestSourceLbl").textContent =
    (dig.source || "").includes("deepseek") ? "DeepSeek AI 主编实时串联" : "自动摘要";
  document.getElementById("digestThemes").innerHTML = (dig.themes || [])
    .map(t => `<span class="pill purple"># ${{esc(t)}}</span>`).join("");
}}

function renderDateSelector() {{
  const sel = document.getElementById("dateSelect");
  const dates = D.archive_dates || [];
  if (!IS_STANDALONE_APP || dates.length <= 1) {{
    sel.style.display = "none";
    return;
  }}
  sel.style.display = "inline-flex";
  const curDate = D.date || dates[0];
  sel.innerHTML = dates.map((dt, idx) =>
    `<option value="${{esc(dt)}}" ${{dt === curDate ? "selected" : ""}}>${{idx === 0 ? `📅 今日 (${{dt}})` : `📅 ${{dt}} 归档`}}</option>`
  ).join("");
}}

function renderHeader() {{
  document.getElementById("pageTitle").textContent = D.title;
  const cnCount = D.events.filter(e => e.lang === "zh").length;
  const trCount = D.events.filter(e => e.lang === "en" && e.title_zh).length;
  const engLabel = (D.translate_engine || "").includes("deepseek") ? "DeepSeek 编辑级精译" : "本地神经双语翻译";
  const newCnt = D.events.filter(isEventNew).length;
  document.getElementById("pageSub").innerHTML = `
    <span class="pill blue mono">${{esc(D.generated_at)}} (GMT+8)</span>
    <button type="button" class="pill green click-pill" id="healthTogglePill" title="点击查看全部订阅源在线健康状态">📡 ${{D.feeds_ok}} / ${{D.feeds_total}} 实时源 ▾</button>
    <span class="pill purple">🇨🇳 原生中文 ${{cnCount}} 条 · ${{engLabel}} ${{trCount}} 条</span>
    ${{prevVisitTs > 0 && newCnt > 0 ? `<span class="pill new-badge">🆕 距上次访问新增 ${{newCnt}} 条</span>` : `<span class="pill amber">🔄 每 30 分钟云端自动刷新</span>`}}
  `;
  const hBtn = document.getElementById("healthTogglePill");
  if (hBtn) hBtn.addEventListener("click", () => document.getElementById("healthPanel").classList.toggle("open"));
  renderHealth();
  renderDateSelector();
  renderDigest();
  const st = D.stats;
  document.getElementById("kpiGrid").innerHTML = `
    <div class="kpi">
      <div class="kpi-lbl">原始抓取文章 · Raw Fetched</div>
      <div class="kpi-val mono">${{st.raw_fetched}}</div>
      <div class="kpi-sub">跨 ${{D.feeds_ok}} 个中英文实时源（6 大主题）</div>
    </div>
    <div class="kpi">
      <div class="kpi-lbl">自动剔除噪音 · Noise Filtered</div>
      <div class="kpi-val mono" style="color:var(--amber);">${{st.ads_filtered + st.duplicates_collapsed}}</div>
      <div class="kpi-sub">广告/水文 ${{st.ads_filtered}} 条 · 重复报道折叠 ${{st.duplicates_collapsed}} 条</div>
    </div>
    <div class="kpi">
      <div class="kpi-lbl">高信号独立事件 · Unique Events</div>
      <div class="kpi-val mono" style="color:var(--green);">${{st.unique_events}}</div>
      <div class="kpi-sub">信息流压缩 <b>-${{st.reduction_pct.toFixed(1)}}%</b> · 去重 ${{D.dedup_ms.toFixed(0)}}ms</div>
    </div>
    <div class="kpi">
      <div class="kpi-lbl">多源共振热点 · Hot Multi-Source</div>
      <div class="kpi-val mono" style="color:var(--accent);">${{st.multi_source_events}}</div>
      <div class="kpi-sub">被 ≥2 篇报道同时聚焦的核心大事</div>
    </div>
  `;
}}

function renderTop5() {{
  const top5 = getVisibleEvents("signal").slice(0, 5);
  const listEl = document.getElementById("top5List");
  const toggleBtn = document.getElementById("toggleTop5Btn");
  const ctxEl = document.getElementById("top5ContextPill");
  const activePreset = PRESETS.find(p => p.id === prefs.preset);
  const ctxBits = [];
  if (prefs.favTopics.length) {{
    ctxBits.push(activePreset && activePreset.id !== "all" ? activePreset.label : prefs.favTopics.map(t => CAT_META[t].short).join(" + "));
  }} else {{
    ctxBits.push("综合全景");
  }}
  if (activeCat !== "all") ctxBits.push(CAT_META[activeCat].short);
  if (srcLang === "zh") ctxBits.push("仅中文源");
  if (srcLang === "en") ctxBits.push("仅英文源");
  ctxEl.textContent = ctxBits.join(" · ");

  listEl.style.display = top5Collapsed ? "none" : "flex";
  toggleBtn.textContent = top5Collapsed ? "▸ 展开" : "▾ 收起";
  if (top5Collapsed) return;

  if (!top5.length) {{
    listEl.innerHTML = `<li class="top5-item" style="color:var(--muted); font-size:12.8px;">当前筛选条件下暂无速览事件。</li>`;
    return;
  }}
  listEl.innerHTML = top5.map(({{ ev, sig }}, idx) => {{
    const disp = getEventDisplay(ev);
    const meta = CAT_META[ev.category] || {{ short: ev.category, cls: "blue" }};
    return `
      <li class="top5-item">
        <span class="top5-rank">${{idx + 1}}</span>
        <div class="top5-body">
          <a class="top5-link" href="${{esc(ev.url)}}" target="_blank" rel="noopener noreferrer">${{esc(disp.primaryTitle)}} ↗</a>
          <div class="top5-meta">
            <span class="pill ${{meta.cls}}" style="padding:1px 7px; font-size:11px;">${{meta.short}}</span>
            <span>${{esc(ev.source)}}</span>
            <span>· ${{fmtRelTime(ev.published_ts)}}</span>
            ${{ev.count >= 2 ? `<span style="color:var(--amber); font-weight:700;">· 🔥 ${{ev.count}} 篇 (${{ev.unique_sources}} 源)</span>` : ""}}
            <span class="mono" style="color:var(--accent); font-weight:700;">· 推荐分 ${{sig.score.toFixed(1)}}</span>
          </div>
        </div>
      </li>
    `;
  }}).join("");
}}

function renderPrefs() {{
  document.getElementById("presetGroup").innerHTML = PRESETS.map(p =>
    `<button class="preset-btn ${{prefs.preset === p.id ? "active" : ""}}" data-preset="${{p.id}}">${{p.label}}</button>`
  ).join("");
  document.getElementById("topicPrefGroup").innerHTML = TOPIC_ORDER.map(t => {{
    const isFav = prefs.favTopics.includes(t);
    return `<button class="topic-chip ${{isFav ? "fav" : ""}}" data-topic="${{t}}">${{isFav ? "⭐ " : ""}}${{CAT_META[t].label}}</button>`;
  }}).join("");
  document.getElementById("onlyFavToggle").checked = prefs.onlyFav;
  const kwEl = document.getElementById("customKwInput");
  if (kwEl.value !== prefs.customKwRaw) kwEl.value = prefs.customKwRaw;

  const customKws = parseCustomKws(prefs.customKwRaw);
  const statusEl = document.getElementById("prefStatusPill");
  if (!prefs.favTopics.length && !customKws.length) {{
    statusEl.textContent = "综合全景（6 主题均衡推荐）";
    statusEl.className = "pill blue";
  }} else {{
    const bits = [];
    if (prefs.favTopics.length) bits.push(`重点加权 ${{prefs.favTopics.length}} 个主题 (×2.2)`);
    if (customKws.length) bits.push(`${{customKws.length}} 个关注词 (+80% 中英互通)`);
    if (prefs.onlyFav && prefs.favTopics.length) bits.push("仅看已选");
    statusEl.textContent = bits.join(" · ");
    statusEl.className = "pill green";
  }}

  document.querySelectorAll("#presetGroup .preset-btn").forEach(btn => {{
    btn.addEventListener("click", () => {{
      const p = PRESETS.find(x => x.id === btn.dataset.preset);
      if (!p) return;
      prefs.preset = p.id;
      prefs.favTopics = [...p.topics];
      if (p.id === "all") {{
        prefs.onlyFav = false;
      }} else {{
        sortMode = "signal";
        localStorage.setItem(SORT_KEY, sortMode);
        toast(`🎯 已切换「${{p.label}}」，动态重算推荐分并刷新「30 秒速览」`);
      }}
      savePrefs();
      renderPrefs();
      renderList();
    }});
  }});

  document.querySelectorAll("#topicPrefGroup .topic-chip").forEach(btn => {{
    btn.addEventListener("click", () => {{
      const t = btn.dataset.topic;
      const i = prefs.favTopics.indexOf(t);
      if (i >= 0) prefs.favTopics.splice(i, 1); else prefs.favTopics.push(t);
      prefs.preset = prefs.favTopics.length === 0 ? "all" : "custom";
      if (prefs.favTopics.length > 0 && sortMode === "time") {{
        toast("⭐ 已动态更新推荐分与顶部 Top 5（切到「🔥 推荐分优先」或勾选「仅看我关注的主题」立见重排）");
      }}
      savePrefs();
      renderPrefs();
      renderList();
    }});
  }});
}}

function renderTabs() {{
  const counts = {{ all: 0 }};
  for (const t of TOPIC_ORDER) counts[t] = 0;
  for (const ev of D.events) {{
    if (srcLang !== "all" && (ev.lang || "en") !== srcLang) continue;
    counts.all++;
    if (counts[ev.category] != null) counts[ev.category]++;
  }}
  const savedCnt = Object.keys(savedMap).length;
  const tabHtml = ["all", ...TOPIC_ORDER].map(k =>
    `<button class="tab ${{activeCat === k ? "active" : ""}}" data-c="${{k}}">${{CAT_META[k].label}} (${{counts[k]}})</button>`
  ).join("") + `<button class="tab ${{activeCat === "saved" ? "active" : ""}}" data-c="saved">⭐ 我的收藏 (${{savedCnt}})</button>`;
  document.getElementById("catTabs").innerHTML = tabHtml;
  document.querySelectorAll("#catTabs .tab").forEach(b => b.addEventListener("click", () => {{ activeCat = b.dataset.c; renderTabs(); renderList(true); }}));
}}

function renderList(resetPage = false) {{
  if (resetPage) displayLimit = 30;
  syncToolbarControls();
  renderTop5();
  const visible = getVisibleEvents();
  const moreWrap = document.getElementById("loadMoreWrap");

  if (!visible.length) {{
    const emptyMsg = activeCat === "saved"
      ? "你还没有收藏任何资讯，点击卡片右上角「☆ 收藏」即可跨天永久保存。"
      : "当前筛选或关注主题条件下暂无匹配事件，可放宽时间范围、取消勾选「仅看新增 / 仅看我关注的主题」或切换频道。";
    document.getElementById("eventList").innerHTML = `<div class="ev-card" style="color:var(--muted);">${{emptyMsg}}</div>`;
    if (moreWrap) moreWrap.innerHTML = "";
    return;
  }}

  const shown = visible.slice(0, displayLimit);
  const remaining = Math.max(0, visible.length - shown.length);
  const evById = new Map(visible.map(x => [x.ev.id, x.ev]));
  document.getElementById("eventList").innerHTML = shown.map(({{ ev, sig }}, idx) => {{
    const isHot = (ev.count || 1) >= 2;
    const isRead = readIds.has(ev.id);
    const isSaved = !!savedMap[ev.id];
    const isNew = activeCat !== "saved" && isEventNew(ev);
    const meta = CAT_META[ev.category] || {{ label: ev.category, cls: "blue" }};
    const tCls = timePillClass(ev.published_ts);
    const sigCls = sig.score >= 6 ? "sig-high" : (sig.score >= 2.3 ? "blue" : "");
    const disp = getEventDisplay(ev);
    const showSnip = !!(disp.snippet && disp.snippet.trim() && disp.snippet.trim() !== disp.primaryTitle.trim() && disp.snippet.trim() !== ev.title.trim());
    const prefBadges = [];
    if (sig.topicMatchType === "primary") prefBadges.push(`<span class="pill match-pill">⭐ 偏好主题 ×2.2</span>`);
    else if (sig.topicMatchType === "cross") prefBadges.push(`<span class="pill match-pill">⭐ 跨源主题命中 ×1.6</span>`);
    if (sig.matchedKws.length) prefBadges.push(`<span class="pill match-pill">🎯 命中: ${{esc(sig.matchedKws.slice(0, 3).join(", "))}}</span>`);

    const bulletsHtml = (ev.bullets_zh && ev.bullets_zh.length) ? `
      <details class="ev-bullets">
        <summary>📖 要点速读（免跳转外网 · ${{ev.bullets_zh.length}} 条核心事实）</summary>
        <ul>${{ev.bullets_zh.map(b => `<li>${{esc(b)}}</li>`).join("")}}</ul>
      </details>
    ` : "";

    const dupHtml = (ev.others && ev.others.length) ? `
      <details class="ev-more">
        <summary>展开被自动折叠的其余 ${{ev.others.length}} 篇同事件报道（${{esc((ev.sources || []).join(" · "))}}）</summary>
        <ul class="dup-list">
          ${{ev.others.map(o => {{
            const oTitle = (transMode !== "orig" && o.title_zh) ? o.title_zh : o.title;
            return `<li>${{o.published_ts ? `<span class="dup-time mono">${{fmtExactTime(o.published_ts)}}</span>` : ""}}<span class="pill mono">${{esc(o.source)}}</span> <a href="${{esc(o.url)}}" target="_blank" rel="noopener noreferrer">${{esc(oTitle)}} ↗</a></li>`;
          }}).join("")}}
        </ul>
      </details>
    ` : "";
    return `
      <article class="ev-card ${{isHot ? "hot" : ""}} ${{sig.isPrefHit ? "pref-hit" : ""}} ${{isRead ? "read" : ""}}">
        <div class="ev-top">
          <div class="ev-pills">
            <span class="pill mono">#${{idx + 1}}</span>
            ${{isNew ? `<span class="pill new-badge">🆕 新</span>` : ""}}
            <span class="pill ${{tCls}} mono js-time" data-ts="${{ev.published_ts || 0}}" title="新闻最新更新时间">${{fmtTimePill(ev.published_ts)}}</span>
            <span class="pill ${{meta.cls}}">${{meta.label}}</span>
            <span class="pill mono">${{esc(ev.source)}}</span>
            ${{ev.lang === "en" && ev.title_zh && transMode !== "orig" ? `<span class="pill" title="已自动翻译为简体中文">译</span>` : ""}}
            ${{isHot ? `<span class="pill amber">🔥 ${{ev.count}} 篇同事件折叠 (${{ev.unique_sources}} 源)</span>` : ""}}
            ${{prefBadges.join("")}}
            ${{ev.seen_before ? `<span class="pill">昨日已推</span>` : ""}}
            <button type="button" class="pill mono sig-btn ${{sigCls}}" data-sig-help="1" title="${{esc(sig.breakdown)}}">推荐分 ${{sig.score.toFixed(1)}} ⓘ</button>
          </div>
          <div class="card-actions">
            <button class="btn ${{isSaved ? "saved-on" : ""}}" style="padding:3px 9px; font-size:11.5px;" data-save="${{esc(ev.id)}}">${{isSaved ? "★ 已收藏" : "☆ 收藏"}}</button>
            <button class="btn" style="padding:3px 9px; font-size:11.5px;" data-read="${{esc(ev.id)}}">${{isRead ? "↺ 未读" : "✓ 已读"}}</button>
          </div>
        </div>
        <h3 class="ev-title"><a href="${{esc(ev.url)}}" target="_blank" rel="noopener noreferrer">${{esc(disp.primaryTitle)}} ↗</a></h3>
        ${{disp.subTitle ? `<div class="ev-orig">${{esc(disp.subTitle)}}</div>` : ""}}
        ${{ev.impact_zh ? `<div class="impact-box"><strong>💡 核心影响：</strong>${{esc(ev.impact_zh)}}</div>` : ""}}
        ${{bulletsHtml}}
        ${{showSnip ? `<p class="ev-snip">${{esc(disp.snippet)}}</p>` : ""}}
        ${{dupHtml}}
      </article>
    `;
  }}).join("");

  if (moreWrap) {{
    if (remaining > 0) {{
      moreWrap.innerHTML = `
        <button class="btn accent" id="loadMoreBtn">👇 加载更多（剩余 ${{remaining}} 条）</button>
        <button class="btn" id="loadAllBtn">展开全部 ${{visible.length}} 条</button>
      `;
      document.getElementById("loadMoreBtn").addEventListener("click", () => {{ displayLimit += 30; renderList(false); }});
      document.getElementById("loadAllBtn").addEventListener("click", () => {{ displayLimit = visible.length; renderList(false); }});
    }} else {{
      moreWrap.innerHTML = `<span style="font-size:12px; color:var(--muted);">已展示全部 ${{visible.length}} 条精选事件</span>`;
    }}
  }}

  document.querySelectorAll("[data-save]").forEach(btn => {{
    btn.addEventListener("click", () => {{
      const id = btn.dataset.save;
      if (savedMap[id]) {{
        delete savedMap[id];
        toast("已取消收藏");
      }} else {{
        const ev = evById.get(id);
        if (ev) savedMap[id] = ev;
        toast("⭐ 已加入「我的收藏」（跨天保留）");
      }}
      saveSavedMap();
      renderTabs();
      renderList();
    }});
  }});
  document.querySelectorAll("[data-read]").forEach(btn => {{
    btn.addEventListener("click", () => {{
      const id = btn.dataset.read;
      if (readIds.has(id)) readIds.delete(id); else readIds.add(id);
      localStorage.setItem("daily_brief_read_v1", JSON.stringify([...readIds]));
      renderList();
    }});
  }});
  document.querySelectorAll("[data-sig-help]").forEach(btn => {{
    btn.addEventListener("click", () => {{
      const panel = document.getElementById("signalInfoPanel");
      panel.classList.add("open");
      panel.scrollIntoView({{ behavior: "smooth", block: "nearest" }});
    }});
  }});
}}

function buildWechatShareText(items, heading) {{
  const lines = [
    `📰 ${{heading}}（${{D.generated_at}}）`,
    `━━━━━━━━━━━━━━━━`,
  ];
  items.forEach(({{ ev, sig }}, idx) => {{
    const meta = CAT_META[ev.category] || {{ short: ev.category }};
    const title = (ev.lang === "en" && ev.title_zh) ? ev.title_zh : ev.title;
    const snip = (ev.lang === "en" && ev.snippet_zh) ? ev.snippet_zh : ev.snippet;
    const hot = ev.count >= 2 ? ` 🔥${{ev.count}}篇/${{ev.unique_sources}}源` : "";
    const tm = ev.published_ts ? ` · ${{fmtExactTime(ev.published_ts)}}` : "";
    lines.push(`${{idx + 1}}. 【${{meta.short}}】${{title}}${{hot}}`);
    if (snip && snip !== title && snip !== ev.title) {{
      lines.push(`   要点：${{snip.slice(0, 95)}}${{snip.length > 95 ? "…" : ""}}`);
    }}
    lines.push(`   来源：${{ev.source}}${{tm}} | ${{ev.url}}`);
  }});
  lines.push(`━━━━━━━━━━━━━━━━`);
  lines.push(`👉 完整实时双语版：${{location.href.split("?")[0]}}`);
  return lines.join("\\n");
}}

document.getElementById("toggleTop5Btn").addEventListener("click", () => {{
  top5Collapsed = !top5Collapsed;
  localStorage.setItem(TOP5_FOLD_KEY, top5Collapsed ? "1" : "0");
  renderTop5();
}});
document.getElementById("copyTop5Btn").addEventListener("click", async () => {{
  const top5 = getVisibleEvents("signal").slice(0, 5);
  const txt = buildWechatShareText(top5, "今日 5 大必看早报");
  try {{ await navigator.clipboard.writeText(txt); toast("📤 已复制今日 5 大必看，可直接粘贴到微信 / 飞书群！"); }} catch (_) {{}}
}});
document.getElementById("copyWechatBtn").addEventListener("click", async () => {{
  const items = getVisibleEvents().slice(0, 10);
  const label = sortMode === "time" ? "最新热点早报 Top 10" : "高信号精选早报 Top 10";
  const txt = buildWechatShareText(items, label);
  try {{ await navigator.clipboard.writeText(txt); toast("📤 已复制微信/飞书排版早报 Top 10，直接粘贴即可发送！"); }} catch (_) {{}}
}});

document.getElementById("statsToggleBtn").addEventListener("click", () => {{
  document.getElementById("statsDrawer").classList.toggle("open");
}});
document.getElementById("togglePrefExtraBtn").addEventListener("click", () => {{
  const box = document.getElementById("prefExtra");
  const open = box.classList.toggle("open");
  document.getElementById("togglePrefExtraBtn").textContent = open ? "⚙️ 收起定制面板 ▴" : "⚙️ 定制主题与关注词 ▾";
}});

function wrapCanvasText(ctx, text, maxW, maxLines = 3) {{
  const chars = Array.from(String(text || ""));
  const lines = [];
  let cur = "";
  for (const ch of chars) {{
    const test = cur + ch;
    if (ctx.measureText(test).width > maxW && cur) {{
      lines.push(cur);
      cur = ch;
      if (lines.length >= maxLines) break;
    }} else {{
      cur = test;
    }}
  }}
  if (cur && lines.length < maxLines) lines.push(cur);
  if (lines.length === maxLines && chars.length > lines.join("").length) {{
    lines[maxLines - 1] = lines[maxLines - 1].slice(0, -1) + "…";
  }}
  return lines;
}}

function renderPosterPng() {{
  const top5 = getVisibleEvents("signal").slice(0, 5);
  const dig = D.daily_digest || {{}};
  const W = 900;
  const pad = 48;
  const cardW = W - pad * 2;
  const light = posterLightMode;
  const C = light
    ? {{ bg: "#f4f7fb", surface: "#ffffff", border: "#d7e2ef", text: "#0f172a", muted: "#52637d", accent: "#0284c7", amber: "#b45309", soft: "#e0f2fe" }}
    : {{ bg: "#080d1a", surface: "#11192e", border: "#253456", text: "#eaf0fa", muted: "#8fa2c4", accent: "#38bdf8", amber: "#f59e0b", soft: "rgba(56,189,248,0.14)" }};

  // Measure dynamic height first
  const tmp = document.createElement("canvas").getContext("2d");
  const fontBase = '-apple-system, BlinkMacSystemFont, "PingFang SC", "Hiragino Sans GB", sans-serif';
  let y = 172;
  let digLines = [];
  if (dig.summary) {{
    tmp.font = `500 22px ${{fontBase}}`;
    digLines = wrapCanvasText(tmp, dig.summary, cardW - 44, 5);
    y += 72 + digLines.length * 32 + 28;
  }}
  const itemLayouts = top5.map(({{ ev, sig }}) => {{
    const title = (ev.lang === "en" && ev.title_zh) ? ev.title_zh : ev.title;
    tmp.font = `800 25px ${{fontBase}}`;
    const tLines = wrapCanvasText(tmp, title, cardW - 68, 2);
    tmp.font = `500 20px ${{fontBase}}`;
    const iLines = ev.impact_zh ? wrapCanvasText(tmp, "💡 " + ev.impact_zh, cardW - 68, 2) : [];
    const h = 34 + tLines.length * 35 + (iLines.length ? iLines.length * 28 + 10 : 0) + 34;
    y += h + 16;
    return {{ ev, sig, tLines, iLines, h }};
  }});
  const H = Math.max(820, y + 115);

  const canvas = document.createElement("canvas");
  canvas.width = W;
  canvas.height = H;
  const ctx = canvas.getContext("2d");
  ctx.fillStyle = C.bg;
  ctx.fillRect(0, 0, W, H);

  // Header brand
  ctx.fillStyle = C.accent;
  ctx.font = `800 20px ${{fontBase}}`;
  ctx.fillText("⚡ SIGNAL BRIEF · 全球多主题实时中文早报", pad, 64);
  ctx.fillStyle = C.text;
  ctx.font = `900 40px ${{fontBase}}`;
  ctx.fillText(dig.headline ? dig.headline.slice(0, 20) : "今日高信号早报速览", pad, 114);
  ctx.fillStyle = C.muted;
  ctx.font = `600 20px ${{fontBase}}`;
  ctx.fillText(`${{D.generated_at}} (GMT+8)  ·  34 源去重精译  ·  6 大主题`, pad, 148);

  let curY = 172;
  if (digLines.length) {{
    const boxH = 56 + digLines.length * 32 + 16;
    ctx.fillStyle = C.soft;
    ctx.strokeStyle = C.accent;
    ctx.lineWidth = 2;
    ctx.beginPath(); ctx.roundRect(pad, curY, cardW, boxH, 16); ctx.fill(); ctx.stroke();
    ctx.fillStyle = C.accent;
    ctx.font = `800 20px ${{fontBase}}`;
    ctx.fillText("🧠 AI 主编 60 秒全局脉络", pad + 22, curY + 34);
    ctx.fillStyle = C.text;
    ctx.font = `500 22px ${{fontBase}}`;
    digLines.forEach((ln, k) => ctx.fillText(ln, pad + 22, curY + 68 + k * 32));
    curY += boxH + 22;
  }}

  itemLayouts.forEach((it, idx) => {{
    ctx.fillStyle = C.surface;
    ctx.strokeStyle = C.border;
    ctx.lineWidth = 1.5;
    ctx.beginPath(); ctx.roundRect(pad, curY, cardW, it.h, 16); ctx.fill(); ctx.stroke();
    // Rank pill
    ctx.fillStyle = C.amber;
    ctx.font = `900 26px ${{fontBase}}`;
    ctx.fillText(String(idx + 1).padStart(2, "0"), pad + 18, curY + 42);
    // Title
    ctx.fillStyle = C.text;
    ctx.font = `800 25px ${{fontBase}}`;
    it.tLines.forEach((ln, k) => ctx.fillText(ln, pad + 56, curY + 42 + k * 35));
    let subY = curY + 42 + it.tLines.length * 35 + 4;
    if (it.iLines.length) {{
      ctx.fillStyle = C.accent;
      ctx.font = `600 20px ${{fontBase}}`;
      it.iLines.forEach((ln, k) => ctx.fillText(ln, pad + 56, subY + k * 28));
      subY += it.iLines.length * 28 + 6;
    }}
    ctx.fillStyle = C.muted;
    ctx.font = `600 18px ${{fontBase}}`;
    const meta = CAT_META[it.ev.category] || {{ short: it.ev.category }};
    const hot = (it.ev.count || 1) >= 2 ? `  ·  🔥 ${{it.ev.count}}篇/${{it.ev.unique_sources}}源` : "";
    ctx.fillText(`${{meta.short}}  ·  ${{it.ev.source}}${{hot}}  ·  推荐分 ${{it.sig.score.toFixed(1)}}`, pad + 56, subY + 12);
    curY += it.h + 16;
  }});

  // Footer
  ctx.fillStyle = C.border;
  ctx.fillRect(pad, curY + 12, cardW, 1.5);
  ctx.fillStyle = C.accent;
  ctx.font = `800 22px ${{fontBase}}`;
  ctx.fillText("👉 实时双语交互版：signal-brief-e8i.pages.dev", pad, curY + 52);
  ctx.fillStyle = C.muted;
  ctx.font = `500 18px ${{fontBase}}`;
  ctx.fillText("每 30 分钟自动更新 · 手机浏览器打开可「添加到主屏幕」", pad, curY + 82);

  const dataUrl = canvas.toDataURL("image/png");
  document.getElementById("posterImg").src = dataUrl;
  const dl = document.getElementById("posterDownloadLink");
  dl.href = dataUrl;
  dl.download = `signal-brief-${{D.date || "today"}}.png`;
}}

document.getElementById("posterBtn").addEventListener("click", () => {{
  posterLightMode = document.documentElement.getAttribute("data-theme") === "light";
  renderPosterPng();
  document.getElementById("posterModal").classList.add("open");
}});
document.getElementById("closePosterBtn").addEventListener("click", () => {{
  document.getElementById("posterModal").classList.remove("open");
}});
document.getElementById("posterModal").addEventListener("click", e => {{
  if (e.target.id === "posterModal") e.target.classList.remove("open");
}});
document.getElementById("posterThemeToggleBtn").addEventListener("click", () => {{
  posterLightMode = !posterLightMode;
  renderPosterPng();
}});

document.getElementById("closeHealthBtn").addEventListener("click", () => {{
  document.getElementById("healthPanel").classList.remove("open");
}});
document.getElementById("copyPrefLinkBtn").addEventListener("click", async () => {{
  const u = new URL(location.href.split("?")[0]);
  if (prefs.preset && prefs.preset !== "all") u.searchParams.set("preset", prefs.preset);
  if (prefs.favTopics.length) u.searchParams.set("topics", prefs.favTopics.join(","));
  if (prefs.onlyFav) u.searchParams.set("onlyFav", "1");
  if (prefs.customKwRaw.trim()) u.searchParams.set("kw", prefs.customKwRaw.trim());
  if (sortMode !== "time") u.searchParams.set("sort", sortMode);
  if (srcLang !== "all") u.searchParams.set("lang", srcLang);
  if (timeWinHours > 0) u.searchParams.set("win", String(timeWinHours));
  try {{
    await navigator.clipboard.writeText(u.toString());
    toast("🔗 已复制专属偏好链接，发给同事打开即进入同款定制频道！");
  }} catch (_) {{}}
}});
document.getElementById("dateSelect").addEventListener("change", async e => {{
  const dt = e.target.value;
  const dates = D.archive_dates || [];
  const url = dt === dates[0] ? `./data/latest.json?_t=${{Date.now()}}` : `./data/archive/${{dt}}.json`;
  try {{
    const resp = await fetch(url, {{ cache: "no-store" }});
    if (!resp.ok) throw new Error("HTTP " + resp.status);
    const nextD = await resp.json();
    nextD.archive_dates = dates;
    D = nextD;
    renderHeader();
    renderTabs();
    renderList();
    toast(`📅 已切换至 ${{dt}} 早报快照（共 ${{D.events.length}} 条）`);
  }} catch (_) {{
    toast("⚠️ 暂无法加载该日期归档，请稍后再试");
  }}
}});
document.querySelectorAll("#timeWinGroup .seg-btn").forEach(btn => {{
  btn.addEventListener("click", () => {{
    timeWinHours = Number(btn.dataset.win || 0);
    renderList();
  }});
}});
document.getElementById("onlyNewToggle").addEventListener("change", e => {{
  onlyNew = e.target.checked;
  if (onlyNew && prevVisitTs === 0) toast("💡 首次访问已记录时间戳，下次再来即可一键筛选新增内容");
  renderList();
}});
document.getElementById("hideReadToggle").addEventListener("change", e => {{
  hideRead = e.target.checked;
  renderList();
}});

function applyUrlParams() {{
  const sp = new URLSearchParams(location.search);
  let changed = false;
  if (sp.has("preset")) {{
    const p = PRESETS.find(x => x.id === sp.get("preset"));
    if (p) {{ prefs.preset = p.id; prefs.favTopics = [...p.topics]; changed = true; }}
  }}
  if (sp.has("topics")) {{
    const ts = sp.get("topics").split(",").filter(t => TOPIC_ORDER.includes(t));
    prefs.favTopics = ts;
    prefs.preset = ts.length ? (sp.get("preset") || "custom") : "all";
    changed = true;
  }}
  if (sp.get("onlyFav") === "1") {{ prefs.onlyFav = true; changed = true; }}
  if (sp.has("kw")) {{ prefs.customKwRaw = sp.get("kw"); changed = true; }}
  if (sp.get("sort") === "signal" || sp.get("sort") === "time") sortMode = sp.get("sort");
  if (["all", "zh", "en"].includes(sp.get("lang"))) srcLang = sp.get("lang");
  if (["0", "2", "12"].includes(sp.get("win"))) timeWinHours = Number(sp.get("win"));
  if (changed) savePrefs();
}}
applyUrlParams();

document.getElementById("signalInfoBtn").addEventListener("click", () => {{
  document.getElementById("signalInfoPanel").classList.toggle("open");
}});
document.getElementById("closeInfoBtn").addEventListener("click", () => {{
  document.getElementById("signalInfoPanel").classList.remove("open");
}});
document.getElementById("onlyFavToggle").addEventListener("change", e => {{
  prefs.onlyFav = e.target.checked;
  if (prefs.onlyFav && prefs.favTopics.length === 0) {{
    toast("💡 请先在上方点击勾选 1 个或多个「重点主题」");
  }}
  savePrefs();
  renderPrefs();
  renderList();
}});
document.getElementById("customKwInput").addEventListener("input", e => {{
  prefs.customKwRaw = e.target.value;
  savePrefs();
  renderPrefs();
  renderList();
}});
document.getElementById("resetPrefBtn").addEventListener("click", () => {{
  prefs = {{ favTopics: [], onlyFav: false, customKwRaw: "", preset: "all" }};
  savePrefs();
  renderPrefs();
  renderList();
  toast("↺ 已恢复综合全景默认推荐");
}});

document.querySelectorAll("#sortGroup .sort-btn").forEach(btn => {{
  btn.addEventListener("click", () => {{
    sortMode = btn.dataset.sort;
    localStorage.setItem(SORT_KEY, sortMode);
    renderList();
  }});
}});
document.querySelectorAll("#transGroup .seg-btn").forEach(btn => {{
  btn.addEventListener("click", () => {{
    transMode = btn.dataset.trans;
    localStorage.setItem(TRANS_KEY, transMode);
    renderList();
  }});
}});
document.querySelectorAll("#srcLangGroup .seg-btn").forEach(btn => {{
  btn.addEventListener("click", () => {{
    srcLang = btn.dataset.lang;
    renderTabs();
    renderList();
  }});
}});
setInterval(() => {{
  document.querySelectorAll(".js-time").forEach(el => {{
    const ts = Number(el.dataset.ts || 0);
    if (ts) el.textContent = fmtTimePill(ts);
  }});
}}, 60000);

document.getElementById("searchBox").addEventListener("input", e => {{ query = e.target.value; renderList(); }});
document.getElementById("multiOnly").addEventListener("change", e => {{ multiOnly = e.target.checked; renderList(); }});
document.getElementById("themeBtn").addEventListener("click", () => {{
  const cur = document.documentElement.getAttribute("data-theme");
  const nxt = cur === "dark" ? "light" : "dark";
  document.documentElement.setAttribute("data-theme", nxt);
  document.getElementById("themeBtn").textContent = nxt === "dark" ? "浅色 Light" : "深色 Dark";
}});
document.getElementById("copyLlmBtn").addEventListener("click", async () => {{
  const top15 = getVisibleEvents().slice(0, 15).map(({{ ev, sig }}, i) => {{
    const tsStr = ev.published_ts ? ` | ${{fmtExactTime(ev.published_ts)}}` : "";
    const meta = CAT_META[ev.category] || {{ short: ev.category }};
    const t = (ev.lang === "en" && ev.title_zh) ? `${{ev.title_zh}} (${{ev.title}})` : ev.title;
    const s = (ev.lang === "en" && ev.snippet_zh) ? ev.snippet_zh : ev.snippet;
    return `${{i+1}}. [${{meta.short}} | 推荐分 ${{sig.score.toFixed(1)}} | ${{ev.count}} 篇报道 | ${{ev.source}}${{tsStr}}] ${{t}}\\n   摘要: ${{s.slice(0, 180)}}`;
  }}).join("\\n");
  const modeLabel = sortMode === "time" ? "按最新时间排序" : "按动态推荐分排序";
  const prefNote = prefs.favTopics.length ? `（用户重点关注：${{prefs.favTopics.map(t => CAT_META[t].short).join("、")}}）` : "";
  const prompt = `请根据以下已由本地引擎去重浓缩的今日 Top 15 高信号事件（${{modeLabel}}${{prefNote}}），用中文为我生成一份 300 字以内的核心要点晨报（按主题分组，指出关键影响）：\\n\\n` + top15;
  try {{ await navigator.clipboard.writeText(prompt); toast("🤖 已复制双语 Top 15 提示词，直接发给 AI 省 95% Token！"); }} catch (_) {{}}
}});

// ---- On-Demand Cloud Refresh (GitHub Actions workflow_dispatch + Live Polling) ----
const GH_OWNER = "ChengTang1205";
const GH_REPO = "dark-factory-showcase";
const GH_WORKFLOW = "update-brief.yml";
const PAT_KEY = "daily_brief_gh_pat_v1";
const RUNS_API = `https://api.github.com/repos/${{GH_OWNER}}/${{GH_REPO}}/actions/workflows/${{GH_WORKFLOW}}/runs?per_page=1`;
const DISPATCH_API = `https://api.github.com/repos/${{GH_OWNER}}/${{GH_REPO}}/actions/workflows/${{GH_WORKFLOW}}/dispatches`;

function setRefreshStatus(msg, show = true) {{
  const bar = document.getElementById("refreshStatusBar");
  document.getElementById("refreshStatusText").textContent = msg;
  bar.classList.toggle("show", show);
}}

async function getLatestRun(pat) {{
  const headers = {{ "Accept": "application/vnd.github+json" }};
  if (pat) headers["Authorization"] = `Bearer ${{pat}}`;
  const resp = await fetch(`${{RUNS_API}}&_t=${{Date.now()}}`, {{ headers, cache: "no-store" }});
  if (!resp.ok) return null;
  const data = await resp.json();
  return (data.workflow_runs && data.workflow_runs[0]) || null;
}}

async function pollUntilDeployed(prevRunId, pat) {{
  const btn = document.getElementById("refreshNowBtn");
  btn.disabled = true;
  const startMs = Date.now();
  const timerId = setInterval(() => {{
    document.getElementById("refreshTimer").textContent = `${{Math.floor((Date.now() - startMs) / 1000)}}s`;
  }}, 1000);

  let targetId = null;
  try {{
    for (let i = 0; i < 45; i++) {{
      await new Promise(r => setTimeout(r, 3000));
      const run = await getLatestRun(pat);
      if (!run) continue;
      if (!targetId && run.id !== prevRunId) targetId = run.id;
      if (targetId && run.id === targetId) {{
        if (run.status === "completed") {{
          clearInterval(timerId);
          if (run.conclusion === "success") {{
            setRefreshStatus("✅ 云端抓取与去重已完成！正在加载最新早报...");
            await new Promise(r => setTimeout(r, 2000));
            const base = location.href.split("?")[0];
            location.replace(`${{base}}?_r=${{Date.now()}}`);
            return;
          }} else {{
            setRefreshStatus(`⚠️ 云端任务结束状态: ${{run.conclusion}}，请查看 GitHub Actions 日志`);
            btn.disabled = false;
            return;
          }}
        }} else {{
          setRefreshStatus(`⏳ 云端正在拉取 ${{D.feeds_total}} 源并去重部署（状态: ${{run.status}}）...`);
        }}
      }}
    }}
    setRefreshStatus("⚠️ 等待超时，可点击「强制拉取线上最新缓存」查看结果");
  }} finally {{
    clearInterval(timerId);
    btn.disabled = false;
  }}
}}

async function triggerCloudRefresh(pat) {{
  const btn = document.getElementById("refreshNowBtn");
  btn.disabled = true;
  setRefreshStatus(`🚀 正在触发 GitHub 云端抓取 ${{D.feeds_total}} 个实时新闻源...`);
  try {{
    const prev = await getLatestRun(pat);
    const prevId = prev ? prev.id : null;
    const resp = await fetch(DISPATCH_API, {{
      method: "POST",
      headers: {{
        "Accept": "application/vnd.github+json",
        "Authorization": `Bearer ${{pat}}`,
        "Content-Type": "application/json",
      }},
      body: JSON.stringify({{ ref: "main" }}),
    }});
    if (resp.status === 204 || resp.ok) {{
      document.getElementById("refreshPanel").classList.remove("open");
      toast("🚀 已触发云端刷新，约 30 秒后自动更新页面！");
      setRefreshStatus(`⏳ 已提交云端任务，正在抓取 ${{D.feeds_total}} 源并去重（约 30 秒）...`);
      await pollUntilDeployed(prevId, pat);
    }} else if (resp.status === 401) {{
      setRefreshStatus("❌ HTTP 401：Token 本身无效或已过期，请检查复制是否完整。");
      document.getElementById("refreshPanel").classList.add("open");
      btn.disabled = false;
    }} else if (resp.status === 403) {{
      let detail = "";
      try {{ const j = await resp.json(); if (j && j.message) detail = ` (${{j.message}})`; }} catch (_) {{}}
      setRefreshStatus(`❌ HTTP 403 权限不足${{detail}}：请在 Token 设置中选「Only select repositories → dark-factory-showcase」并开启「Actions: Read and write」。`);
      document.getElementById("refreshPanel").classList.add("open");
      btn.disabled = false;
    }} else {{
      setRefreshStatus(`⚠️ 触发失败 (HTTP ${{resp.status}})，可改用下方 GitHub 快捷链接。`);
      btn.disabled = false;
    }}
  }} catch (err) {{
    setRefreshStatus(`⚠️ 网络请求失败: ${{err.message}}`);
    btn.disabled = false;
  }}
}}

function syncRefreshBtnLabel() {{
  const hasPat = !!localStorage.getItem(PAT_KEY);
  document.getElementById("refreshNowBtn").textContent = hasPat ? "🔄 立即抓取更新" : "🔄 刷新最新";
  document.getElementById("patInput").value = localStorage.getItem(PAT_KEY) || "";
}}

async function checkVisitorLatest() {{
  const btn = document.getElementById("refreshNowBtn");
  btn.disabled = true;
  document.getElementById("refreshTimer").textContent = "";
  setRefreshStatus("🔄 正在检查线上是否有更新的早报版本...");
  try {{
    const base = location.href.split("?")[0];
    if (location.protocol.startsWith("http")) {{
      const resp = await fetch(`${{base}}?_chk=${{Date.now()}}`, {{ cache: "no-store" }});
      if (resp.ok) {{
        const txt = await resp.text();
        const m = txt.match(/"generated_ts"\\s*:\\s*([0-9.]+)/);
        const remoteTs = m ? Number(m[1]) : 0;
        if (remoteTs > (D.generated_ts || 0) + 5) {{
          setRefreshStatus("✅ 发现更新的云端早报，正在为您自动加载...");
          location.replace(`${{base}}?_r=${{Date.now()}}`);
          return;
        }}
      }}
    }}
    const minsSince = Math.max(0, Math.floor((Date.now() / 1000 - (D.generated_ts || 0)) / 60));
    const nextIn = Math.max(1, 30 - (minsSince % 30));
    setRefreshStatus(`✅ 当前已是最新云端早报（生成于 ${{D.generated_at}} · 系统每 30 分钟自动更新，距下次预计刷新约 ${{nextIn}} 分钟）`);
    toast("✅ 已是最新早报内容");
  }} catch (_) {{
    setRefreshStatus(`✅ 当前展示早报生成于 ${{D.generated_at}}（系统每 30 分钟自动刷新）`);
  }} finally {{
    btn.disabled = false;
  }}
}}

document.getElementById("refreshNowBtn").addEventListener("click", () => {{
  const pat = (localStorage.getItem(PAT_KEY) || "").trim();
  if (pat) {{
    triggerCloudRefresh(pat);
  }} else {{
    checkVisitorLatest();
  }}
}});
document.getElementById("refreshCfgBtn").addEventListener("click", () => {{
  document.getElementById("refreshPanel").classList.toggle("open");
}});
document.getElementById("closePanelBtn").addEventListener("click", () => {{
  document.getElementById("refreshPanel").classList.remove("open");
}});
document.getElementById("saveAndRunBtn").addEventListener("click", () => {{
  const pat = document.getElementById("patInput").value.trim();
  if (!pat) {{ toast("请先粘贴 GitHub Fine-Grained Token"); return; }}
  localStorage.setItem(PAT_KEY, pat);
  syncRefreshBtnLabel();
  triggerCloudRefresh(pat);
}});
document.getElementById("clearPatBtn").addEventListener("click", () => {{
  localStorage.removeItem(PAT_KEY);
  syncRefreshBtnLabel();
  toast("🗑️ 已清除本地保存的 Token");
}});
document.getElementById("watchLatestBtn").addEventListener("click", async () => {{
  document.getElementById("refreshPanel").classList.remove("open");
  const prev = await getLatestRun(null);
  setRefreshStatus("👀 正在监听新的云端刷新任务完成（去 GitHub 点 Run workflow 后此处将自动刷新）...");
  await pollUntilDeployed(prev ? prev.id : null, null);
}});
document.getElementById("hardReloadBtn").addEventListener("click", () => {{
  const base = location.href.split("?")[0];
  location.replace(`${{base}}?_r=${{Date.now()}}`);
}});
syncRefreshBtnLabel();
if (IS_STANDALONE_APP && "serviceWorker" in navigator && location.protocol.startsWith("http")) {{
  navigator.serviceWorker.register("./sw.js").catch(() => {{}});
}}

renderHeader();
renderPrefs();
renderTabs();
renderList();
</script>
</body>
</html>"""


def run_brief(
    feeds_path: Path,
    out_html: Path,
    out_md: Path | None = None,
    use_seen: bool = True,
    show_hub_nav: bool = False,
    translate: bool = True,
    app_dir: Path | None = None,
    trans_cache_path: Path | None = None,
    feed_cache_path: Path | None = None,
) -> dict:
    cfg = json.loads(feeds_path.read_text(encoding="utf-8"))
    feeds = cfg.get("feeds", [])
    max_per_feed = int(cfg.get("max_items_per_feed", 20))
    max_age_sec = float(cfg.get("max_age_hours", 48)) * 3600.0
    boost_patterns = [_compile_kw_pattern(k) for k in cfg.get("boost_keywords", []) if k.strip()]
    topic_patterns = {
        topic: [_compile_kw_pattern(k) for k in kws if k.strip()]
        for topic, kws in cfg.get("topic_keywords", {}).items()
    }
    mute_kws = [k.lower() for k in cfg.get("mute_keywords", [])]

    f_cache_path = feed_cache_path or (Path.home() / ".cache" / "daily_brief_feed_cache.json")
    feed_cache = load_feed_cache(f_cache_path, ttl_hours=24)

    raw_articles: list[dict] = []
    feed_status: list[dict] = []
    feeds_ok = 0
    now_fetch = time.time()
    with concurrent.futures.ThreadPoolExecutor(max_workers=16) as ex:
        futs = [ex.submit(_fetch_one_feed, f, max_per_feed) for f in feeds]
        for fut in concurrent.futures.as_completed(futs):
            name, cat, items, err, ms = fut.result()
            ok = not err and bool(items)
            used_cache = False
            if ok:
                feeds_ok += 1
                raw_articles.extend(items)
                feed_cache[name] = {"ts": now_fetch, "items": items}
            elif name in feed_cache and feed_cache[name].get("items"):
                cached_items = feed_cache[name]["items"]
                raw_articles.extend(cached_items)
                feeds_ok += 1
                used_cache = True
                items = cached_items
            feed_status.append(
                {
                    "name": name,
                    "category": cat,
                    "ok": ok or used_cache,
                    "cached": used_cache,
                    "count": len(items),
                    "ms": ms,
                    "err": "" if ok else (f"缓存兜底({err})" if used_cache else (err or "empty")),
                }
            )
    save_feed_cache(f_cache_path, feed_cache)
    feed_status.sort(key=lambda x: (x["ok"], not x.get("cached", False), x["category"], x["name"]))

    now = time.time()
    ads_filtered = 0
    stale_filtered = 0
    clean_articles: list[dict] = []
    seen_urls: set[str] = set()
    for a in raw_articles:
        if a["url"] in seen_urls:
            continue
        seen_urls.add(a["url"])
        low = f"{a['title']} {a['snippet']}".lower()
        if any(mk in low for mk in mute_kws):
            ads_filtered += 1
            continue
        if a["published_ts"] > 0 and (now - a["published_ts"]) > max_age_sec:
            stale_filtered += 1
            continue
        clean_articles.append(a)

    # Deduplicate & cluster with Dark Factory evolved engine
    news_items = [
        NewsItem(
            id=a["id"],
            title=a["title"],
            text=a["text"],
            source=a["source"],
            url=a["url"],
            published_ts=a["published_ts"],
        )
        for a in clean_articles
    ]
    by_id = {a["id"]: a for a in clean_articles}
    dedup = NewsDeduplicator()
    t0 = time.perf_counter()
    clusters: list[EventCluster] = dedup.cluster(news_items)
    dedup_ms = (time.perf_counter() - t0) * 1000.0

    seen_path = Path.home() / ".daily_brief_seen.json"
    seen_map = _load_seen(seen_path) if use_seen else {}

    events: list[dict] = []
    for cl in clusters:
        members = [by_id[mid] for mid in cl.member_ids]
        rep = pick_best_representative(members, by_id[cl.representative_id])
        others = [m for m in members if m["id"] != rep["id"]]
        unique_sources = sorted({m["source"] for m in members})

        # Signal score components: multi-source resonance + feed authority + keyword boost + freshness
        combined_titles = " ".join(m["title"] for m in members)
        kw_hits = sum(1 for pat in boost_patterns if pat.search(combined_titles))
        avg_weight = sum(m["feed_weight"] for m in members) / len(members)
        newest_ts = max((m["published_ts"] for m in members), default=0.0)
        age_h = max(0.0, (now - newest_ts) / 3600.0) if newest_ts > 0 else 12.0
        recency = 1.0 / (1.0 + age_h / 24.0)
        resonance = 1.0 + 1.15 * math.log2(len(members)) + 0.55 * max(0, len(unique_sources) - 1)
        base_kw_factor = 1.0 + min(0.6, kw_hits * 0.12)
        sig = resonance * avg_weight * base_kw_factor * (0.65 + 0.35 * recency)

        # Cross-topic semantic tags based on representative headline (avoids tangential noise in large clusters)
        rep_title = rep["title"]
        matched_topics = {rep["category"]}
        for topic_id, pats in topic_patterns.items():
            if topic_id not in matched_topics and any(p.search(rep_title) for p in pats):
                matched_topics.add(topic_id)

        fp = _event_fingerprint(rep["title"])
        seen_before = fp in seen_map
        if seen_before and len(members) < 3:
            sig *= 0.45

        others.sort(key=lambda o: (-o["published_ts"], o["source"]))

        ev_lang = "zh" if _is_mostly_chinese(rep["title"]) else "en"
        events.append(
            {
                "id": cl.cluster_id,
                "title": rep["title"],
                "title_zh": "",
                "snippet": rep["snippet"][:260],
                "snippet_zh": "",
                "impact_zh": "",
                "bullets_zh": [],
                "lang": ev_lang,
                "source": rep["source"],
                "category": rep["category"],
                "topics": sorted(matched_topics),
                "url": rep["url"],
                "published_ts": round(newest_ts, 1),
                "count": len(members),
                "unique_sources": len(unique_sources),
                "sources": unique_sources,
                "resonance": round(resonance, 3),
                "avg_weight": round(avg_weight, 3),
                "base_kw_hits": kw_hits,
                "signal_score": round(sig, 2),
                "seen_before": seen_before,
                "others": [
                    {
                        "title": o["title"],
                        "title_zh": "",
                        "source": o["source"],
                        "url": o["url"],
                        "published_ts": round(o["published_ts"], 1),
                    }
                    for o in others
                ],
                "_fp": fp,
            }
        )

    events.sort(key=lambda e: (-e["signal_score"], -e["count"], -e["published_ts"], e["title"]))
    top_n = int(cfg.get("top_events_default", 40))

    if use_seen:
        for ev in events[:top_n]:
            seen_map[ev["_fp"]] = now
        _save_seen(seen_path, seen_map)

    for ev in events:
        ev.pop("_fp", None)

    final_events = events[: max(top_n, 450)]

    # Incremental DeepSeek LLM translation + 1-line impact (with persistent cache & local CTranslate2 fallback)
    translate_ms = 0.0
    translated_count = 0
    cache_hits = 0
    llm_translated = 0
    translate_engine = "none"
    daily_digest: dict = {}
    if translate and final_events:
        t_tr = time.perf_counter()
        c_path = trans_cache_path or (Path.home() / ".cache" / "daily_brief_trans_cache.json")
        cache_hits, llm_translated, ds_engine, daily_digest = translate_events_incremental_deepseek(final_events, c_path)

        # Local CTranslate2 fallback for any remaining untranslated English strings
        to_trans: list[str] = []
        slots: list[tuple[dict, str]] = []
        for ev in final_events:
            if ev["lang"] == "en" and not ev["title_zh"]:
                to_trans.append(ev["title"])
                slots.append((ev, "title_zh"))
                if ev["snippet"] and ev["snippet"] != ev["title"] and not _is_mostly_chinese(ev["snippet"]):
                    to_trans.append(ev["snippet"][:240])
                    slots.append((ev, "snippet_zh"))
            for o in ev["others"]:
                if not o["title_zh"] and not _is_mostly_chinese(o["title"]):
                    to_trans.append(o["title"])
                    slots.append((o, "title_zh"))
        fb_engine = "none"
        if to_trans:
            tr_map, fb_engine = _translate_texts_zh(to_trans)
            for idx, zh_txt in tr_map.items():
                obj, field = slots[idx]
                obj[field] = post_polish_ct2_zh(zh_txt) if fb_engine == "local-ct2" else zh_txt

        if ds_engine == "deepseek-cached" and fb_engine == "none":
            translate_engine = "deepseek-cached"
        elif ds_engine == "deepseek-cached" and fb_engine != "none":
            translate_engine = f"deepseek+{fb_engine}"
        else:
            translate_engine = fb_engine if fb_engine != "none" else ds_engine

        translated_count = sum(1 for ev in final_events if ev["lang"] == "en" and ev["title_zh"])
        translate_ms = (time.perf_counter() - t_tr) * 1000.0

        # Post-translation cross-lingual deduplication (merge CN + EN coverage of same event)
        final_events = merge_cross_lingual(final_events, now)

    raw_total = len(raw_articles)
    dups_collapsed = max(0, len(clean_articles) - len(final_events))
    reduction_pct = (1.0 - (len(final_events) / max(1, raw_total))) * 100.0
    today_date = datetime.now().strftime("%Y-%m-%d")
    payload = {
        "title": cfg.get("title", "信号早报 · 全球多主题实时中文智能早报"),
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "generated_ts": round(now, 1),
        "date": today_date,
        "archive_dates": [today_date],
        "feeds_ok": feeds_ok,
        "feeds_total": len(feeds),
        "feed_status": feed_status,
        "dedup_ms": round(dedup_ms, 2),
        "translate_ms": round(translate_ms, 1),
        "translated_count": translated_count,
        "cache_hits": cache_hits,
        "llm_translated": llm_translated,
        "translate_engine": translate_engine,
        "daily_digest": daily_digest,
        "stats": {
            "raw_fetched": raw_total,
            "ads_filtered": ads_filtered,
            "stale_filtered": stale_filtered,
            "clean_articles": len(clean_articles),
            "unique_events": len(final_events),
            "duplicates_collapsed": dups_collapsed,
            "multi_source_events": sum(1 for e in final_events if e["count"] >= 2),
            "reduction_pct": round(reduction_pct, 1),
        },
        "events": final_events,
    }

    if app_dir is not None:
        arch_dir = app_dir / "data" / "archive"
        existing_dates = sorted([f.stem for f in arch_dir.glob("????-??-??.json")], reverse=True) if arch_dir.exists() else []
        dates_preview = sorted(set([today_date] + existing_dates), reverse=True)[:7]
        payload["archive_dates"] = dates_preview
        html_standalone = render_brief_html(payload, show_hub_nav=False, standalone_app=True)
        write_pwa_app_bundle(app_dir, payload, html_standalone, keep_days=7)

    out_html.write_text(render_brief_html(payload, show_hub_nav=show_hub_nav, standalone_app=False), encoding="utf-8")

    if out_md is not None:
        md_lines = [
            f"# {payload['title']} ({payload['generated_at']})",
            "",
            f"> 抓取 `{raw_total}` 篇 → 过滤噪音 `{ads_filtered}` 篇 → 折叠重复 `{dups_collapsed}` 篇 → **`{len(final_events)}` 个独立事件（压缩 -{reduction_pct:.1f}%，纯本地耗时 `{dedup_ms:.1f} ms`）**",
            "",
        ]
        for idx, ev in enumerate(final_events[:20], 1):
            hot = f" 🔥×{ev['count']}" if ev["count"] >= 2 else ""
            ts_str = (
                f" ({datetime.fromtimestamp(ev['published_ts']).strftime('%m-%d %H:%M')})"
                if ev["published_ts"] > 0
                else ""
            )
            disp_t = ev["title_zh"] or ev["title"]
            disp_s = ev["snippet_zh"] or ev["snippet"]
            md_lines.append(f"{idx}. **[{ev['source']}] [{disp_t}]({ev['url']})**{ts_str}{hot}")
            if ev.get("impact_zh"):
                md_lines.append(f"   - 💡 {ev['impact_zh']}")
            if disp_s and disp_s != disp_t and disp_s != ev["title"]:
                md_lines.append(f"   - {disp_s[:180]}")
        out_md.write_text("\n".join(md_lines) + "\n", encoding="utf-8")

    return payload


def main() -> int:
    p = argparse.ArgumentParser(description="Daily Signal Brief — Zero-dep local RSS dedup & morning brief.")
    p.add_argument("--feeds", default=str(HERE / "feeds.json"), help="Path to feeds.json config")
    p.add_argument("-o", "--output", default=str(HERE / "brief_today.html"), help="Output HTML path")
    p.add_argument("--app-dir", help="Optional standalone PWA App output directory (with JSON, 7-day archive & RSS)")
    p.add_argument("--trans-cache", help="Optional incremental translation cache JSON path")
    p.add_argument("--feed-cache", help="Optional 24h per-feed fallback cache JSON path")
    p.add_argument("--markdown", help="Optional Markdown output path")
    p.add_argument("--no-seen", action="store_true", help="Do not read/update cross-day seen cache")
    p.add_argument("--no-translate", action="store_true", help="Skip automatic EN->ZH batch translation")
    p.add_argument("--hub-nav", action="store_true", help="Include Showcase Hub top navigation bar")
    p.add_argument("--open", action="store_true", help="Open generated brief in browser")
    args = p.parse_args()

    out_html = Path(args.output).resolve()
    out_md = Path(args.markdown).resolve() if args.markdown else None
    app_dir = Path(args.app_dir).resolve() if args.app_dir else None
    trans_cache = Path(args.trans_cache).resolve() if args.trans_cache else None
    feed_cache = Path(args.feed_cache).resolve() if args.feed_cache else None
    payload = run_brief(
        Path(args.feeds),
        out_html,
        out_md=out_md,
        use_seen=not args.no_seen,
        show_hub_nav=args.hub_nav,
        translate=not args.no_translate,
        app_dir=app_dir,
        trans_cache_path=trans_cache,
        feed_cache_path=feed_cache,
    )
    st = payload["stats"]
    print(
        f"[Daily Signal Brief] {payload['feeds_ok']}/{payload['feeds_total']} feeds | "
        f"{st['raw_fetched']} raw -> {st['unique_events']} unique events "
        f"(-{st['reduction_pct']:.1f}%, {st['multi_source_events']} multi-source hot stories, "
        f"ads={st['ads_filtered']}, dedup={payload['dedup_ms']:.1f} ms, "
        f"translated={payload['translated_count']} (cache={payload['cache_hits']}, llm={payload['llm_translated']}) "
        f"via {payload.get('translate_engine')} in {payload['translate_ms']:.0f} ms)"
    )
    print(f"HTML Brief: {out_html}")
    if app_dir:
        print(f"PWA App   : {app_dir}")
    if out_md:
        print(f"Markdown  : {out_md}")
    if args.open:
        webbrowser.open(out_html.as_uri())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
