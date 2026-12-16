"""Build bilingual coverage pages from an already ranked and translated edition."""

from __future__ import annotations

import hashlib
import html
import json
import re
import textwrap
import unicodedata
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit

if __package__:
    from .brief_og import _FastCanvas
    from .en_labels import english_source
else:
    from brief_og import _FastCanvas
    from en_labels import english_source


STORY_INDEX = "stories/_index.json"
_PATH = re.compile(r"stories/([0-9]{4}-[0-9]{2}-[0-9]{2})/[A-Za-z0-9_-]{1,96}/")
_HAN = re.compile(r"[\u3400-\u9fff\uf900-\ufaff\U00020000-\U000323af]")
_HKT = timezone(timedelta(hours=8))
_PER_EDITION = 5
_PER_DAY = 10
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


def _reports(event: dict) -> list[dict]:
    """One clickable article per feed label. Do not rely on an aggregate 'count'."""
    seen_sources, seen_links = set(), set()
    items = []
    for report in [event, *(event.get("others") or [])]:
        if not isinstance(report, dict) or not _url(report.get("url")) or not report.get("title"):
            continue
        if not isinstance(report.get("source"), str) or not isinstance(report["title"], str):
            continue
        label = report["source"].strip().casefold()
        url = report["url"].partition("#")[0]
        if not label or label in seen_sources or url in seen_links:
            continue
        seen_sources.add(label)
        seen_links.add(url)
        items.append(report)
    return items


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
    headline = f"{title} · {brand}"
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
<a href="{root}builder/?lang={locale[:2]}">{'Build your own' if en else '自建早报'}</a>
<a href="{local}lab/quiz/">{'Which headlines belong together?' if en else '这两条新闻该合并吗？'}</a>
<a data-github-target="github_story" href="https://github.com/ChengTang1205/signal-brief" rel="noopener">GitHub ↗</a></footer>
{_SHARE if day else ''}</body></html>"""


def _story(base: str, path: str, day: str, event: dict, reports: list[dict],
           title: str, en: bool) -> str:
    suffix = "en" if en else "zh"
    count = len(reports)
    count_label = f"{count} sources" if en else f"{count} 个来源"
    translated = "Translated" if en else "译文"
    original = "Original" if en else "原文"
    fallback = "Read the source article" if en else "阅读原始报道"
    # Prioritize contrasting original languages, then the edition's source order.
    native = [r for r in reports if _text(en, r["title"])]
    other = [r for r in reports if not _text(en, r["title"]) and _title(r, en)]
    highlights = (native[:1] + other[:1] + native[1:] + other[1:])[:3]
    cards = []
    for report in highlights:
        label = original if report in native else translated
        cards.append(f'<a href="{esc(report["url"])}" target="_blank" rel="noopener noreferrer">'
                     f'<small>{esc(_name(report, en))} · {label}</small>'
                     f'<strong>{esc(_title(report, en))}</strong>'
                     f'<span>{"Read article" if en else "阅读原文"} ↗</span></a>')

    impact = _text(en, event.get("impact_" + suffix))
    angles = _text(en, event.get("angles_" + suffix))
    lead = _text(en, event.get("snippet_" + suffix), event.get("snippet"))
    intro = ""
    if impact or angles:
        notes = [(impact, "Why it matters" if en else "核心影响"),
                 (angles, "Different angles" if en else "报道角度")]
        intro = '<div class="editor">' + "".join(
            f'<p><strong>{label}</strong>{esc(value)}</p>' for value, label in notes if value) + "</div>"
    elif lead and lead != title:
        intro = f'<p>{esc(lead[:320])}</p>'

    # The representative event timestamp can be the newest update in its cluster.
    timeline = []
    for r in sorted(reports, key=lambda item: _time(item) or datetime.max.replace(tzinfo=_HKT)):
        moment = _time(r)
        stamp = moment.strftime("%m-%d %H:%M") if moment else ""
        if r is event and stamp:
            stamp += " · " + ("Group update" if en else "本组更新")
        source = _name(r, en)
        language = ("Chinese" if en else "中文") if _HAN.search(r["title"]) else ("English" if en else "英文")
        timeline.append(f'<li><a href="{esc(r["url"])}" target="_blank" rel="noopener noreferrer">'
                        f'<span class="stamp">{esc(source)} ↗ <small>{language}</small><time>{stamp}</time></span>'
                        f'<span>{esc(_title(r, en) or fallback)}</span></a></li>')
    warning = ("Headlines are grouped automatically and may be translated. Several outlets can cite "
               "one report. A source count alone cannot establish independent verification." if en else
               "系统自动聚合相关报道，部分标题经过翻译。多家媒体可能转引同一报道，来源数量不代表独立核实。")
    content = f"""<article>
<p class="kicker">{day}　·　{count_label}</p><h1>{esc(title)}</h1>
{intro}
<div class="actions"><button id="share" type="button" data-done="{'Link copied' if en else '已复制链接'}">
{'Copy story link' if en else '复制专题链接'}</button>
<a href="#timeline">{'All sources' if en else '查看全部来源'} ↓</a></div>
<h2>{'Compare headlines' if en else '各家如何报道'}</h2>
<div class="columns">{''.join(cards)}</div><p class="note">{warning}</p>
<h2 id="timeline">{'Source timeline' if en else '来源时间线'} <small>UTC+8</small></h2>
<ol class="list">{''.join(timeline)}</ol></article>"""
    names = ", ".join(_name(r, en) for r in highlights)
    summary = angles or impact or lead or title
    desc = f"{count_label} · {names} · {summary}"[:200]
    return _page(base, path, en, title, desc, content, day, tuple(r["url"] for r in reports))


def _directory(rows: dict, en: bool) -> str:
    links = []
    for path, row in rows.items():
        title = row["en" if en else "zh"]
        count = f'{row["count"]} sources' if en else f'{row["count"]} 个来源'
        href = "./" + path.removeprefix("stories/")
        links.append(f'<li><a href="{href}"><small>{path.split("/")[1]} · {count}</small>'
                     f'<strong>{esc(title)}</strong></a></li>')
    if not links:
        return "<p>Check back for the next edition.</p>" if en else "<p>本期暂无多源专题，请查看实时早报。</p>"
    return '<ol class="list index">' + "".join(links) + "</ol>"


def story_assets(path: str) -> tuple[str, str, str]:
    return path + "index.html", "en/" + path + "index.html", path + "card.png"


def read_story_index(root: Path) -> dict[str, dict]:
    """Only valid bilingual page paths and source fingerprints may enter the archive."""
    manifest = root / STORY_INDEX
    if not manifest.exists():
        return {}
    records = json.loads(manifest.read_text(encoding="utf-8"))
    if not isinstance(records, dict):
        raise ValueError("Story archive index must be an object")
    for path, row in records.items():
        match = _PATH.fullmatch(path)
        if not match or date.fromisoformat(match[1]).isoformat() != match[1]:
            raise ValueError(f"Invalid archive story path: {path!r}")
        if (not isinstance(row, dict) or row.keys() - {"zh", "en", "count", "links"}
                or not isinstance(row.get("count"), int) or row["count"] < 2
                or not isinstance(row.get("en"), str) or not _text(True, row["en"])
                or not isinstance(row.get("zh"), str) or not _text(False, row["zh"])
                or not isinstance(row.get("links", []), list)
                or not all(isinstance(link, str) and re.fullmatch("[a-f0-9]{24}", link)
                           for link in row.get("links", []))):
            raise ValueError(f"Invalid story metadata for {path}")
    return records


def _story_path(day: str, event: dict, reports: list[dict], prior: dict) -> tuple[str, list[str]]:
    """A changed lead story can change the feed's event ID without changing the event."""
    key = str(event.get("id") or "")
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,96}", key):
        key = "story-" + hashlib.sha256((key or reports[0]["url"]).encode()).hexdigest()[:20]
    path = f"stories/{day}/{key}/"
    links = sorted(hashlib.sha256(r["url"].partition("#")[0].encode()).hexdigest()[:24] for r in reports)
    if path not in prior:
        # Two unchanged articles are stronger evidence than a single common roundup.
        matches = [(len(previous.intersection(links)), old) for old, previous in prior.items()]
        common, old = max(matches, default=(0, ""))
        if common >= 2:
            path = old
    return path, links


def write_event_pages(app_dir: Path, payload: dict, base_url: str) -> list[str]:
    """Write up to five bilingual groups, retain prior pages and link the live events."""
    base = _url(base_url.rstrip("/"))
    if not base or urlsplit(base).query or urlsplit(base).fragment:
        raise ValueError("Invalid event site URL")
    stamp = payload.get("date") or str(payload.get("generated_at", ""))[:10]
    day = date.fromisoformat(stamp).isoformat() if stamp else ""
    manifest = app_dir / STORY_INDEX
    history = {path: row for path, row in read_story_index(app_dir).items()
               if all((app_dir / name).is_file() for name in story_assets(path))}
    candidates = []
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
        mixed = any(_text(True, r["title"]) for r in reports) and any(_text(False, r["title"]) for r in reports)
        candidates.append((mixed, event, reports, zh, en))

    # Stable sort preserves rank within each language group.
    current = {}
    prior = {path: set(row.get("links") or ()) for path, row in history.items()
             if path.startswith(f"stories/{day}/")}
    remaining = max(0, _PER_DAY - len(prior))
    for _, event, reports, zh, en in sorted(candidates, key=lambda item: not item[0]):
        path, links = _story_path(day, event, reports, prior)
        if path not in prior and remaining == 0:
            continue
        if path not in current and len(current) < _PER_EDITION:
            for english, title, prefix in [(False, zh, ""), (True, en, "en")]:
                folder = app_dir / prefix / path
                folder.mkdir(parents=True, exist_ok=True)
                page = _story(base, path, day, event, reports, title, english)
                (folder / "index.html").write_text(page, encoding="utf-8")
            _card(app_dir / path / "card.png", day, en, reports)
            current[path] = {"zh": zh, "en": en, "count": len(reports), "links": links}
            if path not in prior:
                remaining -= 1
        if path in current or path in history:
            event.update(event_path=path, event_path_en="en/" + path)

    rows = {**current, **{k: v for k, v in history.items() if k not in current}}
    _overview_card(app_dir / "stories/overview.png")
    urls = []
    for english, prefix in [(False, ""), (True, "en/")]:
        title = "Compare Chinese and English news coverage" if english else "多源对读 · 中英文媒体如何报道同一事件"
        desc = ("Pick a story to compare headlines, see when each source reported it and open the original articles. "
                "Check the timeline for later updates and look for outlets citing the same report." if english
                else "选择一件新闻，对照中英文媒体的标题和报道角度。按时间线打开各家原文，分辨后续进展与多家媒体转引的同一篇报道。")
        content = f'<h1>{title}</h1><p>{desc}</p>{_directory(rows, english)}'
        folder = app_dir / prefix / "stories"
        folder.mkdir(parents=True, exist_ok=True)
        page = _page(base, "stories/", english, title, desc, content)
        (folder / "index.html").write_text(page, encoding="utf-8")
        urls.append(prefix + "stories/")
        urls.extend(prefix + path for path in rows)
    manifest.write_text(json.dumps(rows, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return urls
