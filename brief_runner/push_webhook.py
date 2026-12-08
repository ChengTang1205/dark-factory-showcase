#!/usr/bin/env python3
"""Optional zero-dep morning brief webhook pusher for Feishu (飞书) & WeCom (企业微信).

Triggered automatically by GitHub Actions at the 08:30 (GMT+8) slot (or manual --force)
ONLY when FEISHU_WEBHOOK_URL or WECOM_WEBHOOK_URL secret is configured.
"""

from __future__ import annotations

import argparse
import json
import os
import urllib.request
from pathlib import Path

SITE_URL = "https://signal-brief-e8i.pages.dev/"


def _post_json(url: str, body: dict, timeout: int = 12) -> tuple[bool, str]:
    req = urllib.request.Request(
        url,
        data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json; charset=utf-8"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return 200 <= resp.status < 300, resp.read().decode("utf-8", errors="ignore")[:200]
    except Exception as exc:
        return False, f"{type(exc).__name__}: {exc}"


def build_digest_lines(payload: dict, top_n: int = 8) -> tuple[str, list[str]]:
    gen = payload.get("generated_at", "")
    dig = payload.get("daily_digest") or {}
    headline = dig.get("headline") or "今日全球高信号热点早报"
    summary = dig.get("summary") or ""

    lines = []
    if summary:
        lines.append(f"🧠 **60 秒全局总览**：{summary}\n")
    lines.append("📌 **今日重点热点**")
    for idx, ev in enumerate(payload.get("events", [])[:top_n], 1):
        title = ev.get("title_zh") or ev.get("title", "")
        src = ev.get("source", "")
        hot = f" 🔥{ev['count']}篇" if ev.get("count", 1) >= 2 else ""
        imp = ev.get("impact_zh") or ""
        lines.append(f"{idx}. [{title}]({ev.get('url', SITE_URL)})（{src}{hot}）")
        if imp:
            lines.append(f"   > 💡 {imp}")
    lines.append(f"\n👉 [打开完整双语交互早报]({SITE_URL})")
    return f"⚡ 信号早报 · {gen} | {headline}", lines


def push_feishu(url: str, title: str, lines: list[str]) -> tuple[bool, str]:
    card = {
        "msg_type": "interactive",
        "card": {
            "header": {"title": {"tag": "plain_text", "content": title}, "template": "blue"},
            "elements": [{"tag": "markdown", "content": "\n".join(lines)}],
        },
    }
    return _post_json(url, card)


def push_wecom(url: str, title: str, lines: list[str]) -> tuple[bool, str]:
    body = {"msgtype": "markdown", "markdown": {"content": f"### {title}\n\n" + "\n".join(lines)}}
    return _post_json(url, body)


def main() -> int:
    p = argparse.ArgumentParser(description="Push Daily Signal Brief to Feishu / WeCom webhook.")
    p.add_argument("--data", required=True, help="Path to latest.json")
    args = p.parse_args()

    feishu = os.environ.get("FEISHU_WEBHOOK_URL", "").strip()
    wecom = os.environ.get("WECOM_WEBHOOK_URL", "").strip()
    if not feishu and not wecom:
        print("[push_webhook] No FEISHU_WEBHOOK_URL / WECOM_WEBHOOK_URL configured; skipping.")
        return 0

    payload = json.loads(Path(args.data).read_text(encoding="utf-8"))
    title, lines = build_digest_lines(payload)
    if feishu:
        ok, msg = push_feishu(feishu, title, lines)
        print(f"[push_webhook] Feishu: ok={ok} {msg}")
    if wecom:
        ok, msg = push_wecom(wecom, title, lines)
        print(f"[push_webhook] WeCom: ok={ok} {msg}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
