"""Stable publisher identities for the site's feed labels, never a claim of independence."""
from __future__ import annotations

import math

# Explicit channel aliases avoid hiding similarly named but unrelated feeds.
_FAMILIES = {
    "CNBC": ("CNBC Markets", "CNBC Top News", "CNBC Tech"),
    "The Verge": ("The Verge AI", "The Verge Tech"),
    "Ars Technica": ("Ars Technica Science", "Ars Technica Tech"),
    "BBC": ("BBC中文", "BBC World", "BBC Health", "BBC Sport", "BBC Football"),
    "NYT": ("纽约时报中文", "NYT World", "NYT Health"),
    "ScienceDaily": ("ScienceDaily Health", "ScienceDaily Top"),
    "Yahoo Sports": ("Yahoo Sports NBA",),
    "中央社": ("中央社财经", "中央社产经", "中央社运动"),
    "科技新报": ("科技新报 TechNews", "科技新报生技"),
    "ETtoday": ("ETtoday 车云", "ETtoday 运动云"),
    "FT中文网": ("FT中文网热门深度",),
    "InfoQ": ("InfoQ 中文", "InfoQ Global"),
    "Investing.com": ("英为财情中文", "Investing.com Macro"),
}
_BRANDS = {alias.casefold(): brand for brand, aliases in _FAMILIES.items() for alias in (*aliases, brand)}


def publisher_key(label: str) -> str:
    name = " ".join((label or "").split())
    return _BRANDS.get(name.casefold(), name)


def publisher_labels(labels) -> list[str]:
    """Keep the first channel label so language, title and URL stay paired."""
    by_brand = {}
    for label in labels:
        if key := publisher_key(label):
            by_brand.setdefault(key, label)
    return list(by_brand.values())


def rank_coverage(event: dict, now: float) -> None:
    """Use the same coverage and recency formula before and after bilingual merging."""
    reports = [event, *event.get("others", [])]
    labels = [r["source"] for r in reports if r.get("source")]
    outlets = publisher_labels(labels)
    n = len(outlets)
    event.update(sources=sorted(set(labels)), publishers=outlets, unique_sources=n, count=len(reports))
    # A publisher sending the same story to three verticals gets one vote.
    resonance = 1 + 1.15 * math.log2(max(1, n)) + .55 * max(0, n - 1)
    stamp = event.get("published_ts") or 0
    age_hours = max(0, (now - stamp) / 3600) if stamp > 0 else 12
    freshness = .65 + .35 / (1 + age_hours / 24)
    boost = 1 + min(.6, event.get("base_kw_hits", 0) * .12)
    seen = .45 if event.get("seen_before") and n < 3 else 1
    event["resonance"] = round(resonance, 3)
    event["signal_score"] = round(resonance * event.get("avg_weight", 1) * boost * freshness * seen, 2)


def story_order(event: dict):
    return (-event["signal_score"], -event.get("unique_sources", 1), -event["published_ts"], event["title"])


def coverage_stats(events: list[dict], *, raw: int, clean: int, candidates: int,
                   selected: int, ads: int, stale: int) -> dict:
    """Count only reports present in the published groups as collapsed coverage."""
    published = sum(1 + len(e.get("others", [])) for e in events)
    collapsed = published - len(events)
    return {
        "raw_fetched": raw, "repeated_urls": raw - clean - ads - stale,
        "ads_filtered": ads, "stale_filtered": stale, "clean_articles": clean,
        "candidate_events": candidates, "selected_events": selected,
        "unpublished_reports": clean - published, "published_reports": published,
        "post_translation_merges": selected - len(events),
        "unique_events": len(events), "duplicates_collapsed": collapsed,
        "multi_report_events": sum(bool(e.get("others")) for e in events),
        "multi_source_events": sum(e["unique_sources"] >= 2 for e in events),
        "reduction_pct": round(100 * collapsed / max(1, published), 1),
    }
