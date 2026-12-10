#!/usr/bin/env python3
"""Zero-dep Multi-Channel Distribution Pusher: Telegram Channel (Text + MP3 Audio + Breaking Alerts),
Feishu (飞书) & WeCom (企业微信).

Environment variables (all optional; unconfigured channels gracefully skip):
  - TELEGRAM_BOT_TOKEN   : Bot token from @BotFather
  - TELEGRAM_CHAT_ID     : Target channel/group ID (e.g. @signal_brief_cn or -100xxxxxxxxxx)
  - FEISHU_WEBHOOK_URL   : Feishu custom bot webhook
  - WECOM_WEBHOOK_URL    : WeCom custom bot webhook
  - SITE_BASE_URL        : Canonical site base URL (default: https://signal-brief-e8i.pages.dev)
"""

from __future__ import annotations

import argparse
import html
import json
import os
import time
import urllib.request
import uuid
from pathlib import Path

DEFAULT_SITE_URL = "https://signal-brief-e8i.pages.dev"
PREVIEW_URL = "https://signal-brief-subscribe.signal-brief-ctang.workers.dev/preview"


def _site_base() -> str:
    return (os.environ.get("SITE_BASE_URL", "") or DEFAULT_SITE_URL).strip().rstrip("/") or DEFAULT_SITE_URL


def _esc(val: object) -> str:
    return html.escape(str(val if val is not None else ""), quote=True)


def _post_json(url: str, body: dict, timeout: int = 15) -> tuple[bool, str]:
    req = urllib.request.Request(
        url,
        data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json; charset=utf-8"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return 200 <= resp.status < 300, resp.read().decode("utf-8", errors="ignore")[:240]
    except Exception as exc:
        return False, f"{type(exc).__name__}: {exc}"


def _post_multipart(url: str, fields: dict[str, str], file_field: str, file_path: Path, mime: str, timeout: int = 45) -> tuple[bool, str]:
    boundary = f"----SignalBrief{uuid.uuid4().hex}"
    chunks: list[bytes] = []
    for k, v in fields.items():
        chunks.append(
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="{k}"\r\n\r\n'
            f"{v}\r\n".encode("utf-8")
        )
    file_bytes = file_path.read_bytes()
    chunks.append(
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="{file_field}"; filename="{file_path.name}"\r\n'
        f"Content-Type: {mime}\r\n\r\n".encode("utf-8")
    )
    chunks.append(file_bytes)
    chunks.append(f"\r\n--{boundary}--\r\n".encode("utf-8"))
    body = b"".join(chunks)

    req = urllib.request.Request(
        url,
        data=body,
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return 200 <= resp.status < 300, resp.read().decode("utf-8", errors="ignore")[:240]
    except Exception as exc:
        return False, f"{type(exc).__name__}: {exc}"


# ---- Feishu & WeCom Markdown Morning Brief ----

def build_digest_lines(payload: dict, top_n: int = 8) -> tuple[str, list[str]]:
    site = _site_base()
    gen = payload.get("generated_at", "")
    date_str = payload.get("date", "")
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
        lines.append(f"{idx}. [{title}]({ev.get('url', site)})（{src}{hot}）")
        if imp:
            lines.append(f"   > 💡 {imp}")

    cal = (payload.get("upcoming_calendar") or [])[:3]
    if cal:
        lines.append("\n📅 **近期重磅催化**")
        for c in cal:
            lines.append(f"- 【{c.get('date', '近期')} · {c.get('tag', '焦点')}】{c.get('title', '')}")

    lines.append(f"\n👉 [打开完整双语交互早报]({site}/) ｜ [📚 今日静态日刊]({site}/daily/{date_str}.html)")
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


# ---- Telegram Channel Morning Digest, MP3 Audio & Breaking Multi-Source Alerts ----

def build_telegram_morning_html(payload: dict, top_n: int = 8) -> tuple[str, dict]:
    site = _site_base()
    gen = payload.get("generated_at", "")
    date_str = payload.get("date", "")
    dig = payload.get("daily_digest") or {}
    headline = dig.get("headline") or "今日全球高信号热点早报"
    summary = dig.get("summary") or ""
    mkt = (payload.get("market_ticker") or [])[:4]

    parts = [
        f"⚡ <b>信号早报 · {_esc(date_str or gen)}</b>",
        f"<b>{_esc(headline)}</b>",
    ]
    if mkt:
        mkt_str = " ｜ ".join(
            f"{_esc(m.get('label'))} {'▲' if float(m.get('pct', 0)) >= 0 else '▼'}{abs(float(m.get('pct', 0))):.2f}%"
            for m in mkt
        )
        parts.append(f"<code>{mkt_str}</code>")
    if summary:
        parts.append(f"\n🧠 <b>AI 主编 60 秒总览</b>\n{_esc(summary)}")

    parts.append("\n🔥 <b>今日高信号必读</b>")
    for idx, ev in enumerate((payload.get("events") or [])[:top_n], 1):
        title = (ev.get("title_zh") or ev.get("title") or "").strip()
        src = ev.get("source", "")
        hot = f" 🔥{ev['count']}篇" if int(ev.get("count", 1) or 1) >= 2 else ""
        url = ev.get("url") or site
        line = f'{idx}. <a href="{_esc(url)}">{_esc(title)}</a> <i>（{_esc(src)}{_esc(hot)}）</i>'
        imp = (ev.get("impact_zh") or "").strip()
        if imp:
            line += f"\n   💡 {_esc(imp)}"
        parts.append(line)

    cal = (payload.get("upcoming_calendar") or [])[:3]
    if cal:
        parts.append("\n📅 <b>近期重磅催化日程</b>")
        for c in cal:
            parts.append(f"• <b>[{_esc(c.get('date', '近期'))} · {_esc(c.get('tag', '焦点'))}]</b> {_esc(c.get('title', ''))}")

    parts.append(f"\n📡 {payload.get('feeds_ok', 102)} 源实时双语 · 站内 AI 流式追问 · 每日 08:00 邮件晨报")
    text = "\n".join(parts)[:3950]

    keyboard = {
        "inline_keyboard": [
            [
                {"text": "⚡ 打开信号早报交互版", "url": f"{site}/"},
                {"text": "📚 今日静态日刊", "url": f"{site}/daily/{date_str}.html" if date_str else f"{site}/daily/"},
            ],
            [
                {"text": "📬 预览每日邮件晨报", "url": PREVIEW_URL},
            ],
        ]
    }
    return text, keyboard


def build_telegram_breaking_html(ev: dict) -> tuple[str, dict]:
    site = _site_base()
    title = (ev.get("title_zh") or ev.get("title") or "").strip()
    src = ev.get("source", "")
    cnt = int(ev.get("count", 1) or 1)
    uniq = int(ev.get("unique_sources", 1) or 1)
    imp = (ev.get("impact_zh") or "").strip()
    ang = (ev.get("angles_zh") or "").strip()
    url = ev.get("url") or site

    parts = [
        f"🚨 <b>突发多源共振 · 🔥 {cnt} 篇 / {uniq} 源交叉验证</b>",
        f'<b><a href="{_esc(url)}">{_esc(title)}</a></b>',
        f"<i>首发/代表源：{_esc(src)} · 推荐分 {float(ev.get('signal_score', 0)):.1f}</i>",
    ]
    if imp:
        parts.append(f"\n💡 <b>核心影响：</b>{_esc(imp)}")
    if ang:
        parts.append(f"⚖️ <b>多源视角：</b>{_esc(ang)}")

    keyboard = {
        "inline_keyboard": [
            [
                {"text": "📖 站内速读 & AI 深度追问", "url": f"{site}/"},
                {"text": "↗ 阅读原文", "url": url},
            ]
        ]
    }
    return "\n".join(parts)[:3800], keyboard


def push_telegram_message(token: str, chat_id: str, html_text: str, reply_markup: dict | None = None) -> tuple[bool, str]:
    api = f"https://api.telegram.org/bot{token}/sendMessage"
    body: dict = {
        "chat_id": chat_id,
        "text": html_text,
        "parse_mode": "HTML",
        "disable_web_page_preview": True,
    }
    if reply_markup:
        body["reply_markup"] = reply_markup
    return _post_json(api, body)


def push_telegram_audio(token: str, chat_id: str, audio_path: Path, payload: dict) -> tuple[bool, str]:
    date_str = payload.get("date", "")
    if payload.get("audio_date", date_str) != date_str:
        return False, "today's audio edition is not available"
    if not audio_path.exists() or audio_path.stat().st_size < 4096:
        return False, "audio file missing or empty"
    dig = payload.get("daily_digest") or {}
    hl = (dig.get("headline") or "今日全球高信号语音早报").strip()
    title = payload.get("audio_title") or f"信号早报 {date_str} · {hl[:40]}"
    api = f"https://api.telegram.org/bot{token}/sendAudio"
    fields = {
        "chat_id": chat_id,
        "title": title,
        "performer": "信号早报 AI 主播",
        "caption": f"🎧 {_esc(title)}",
        "parse_mode": "HTML",
    }
    return _post_multipart(api, fields, "audio", audio_path, "audio/mpeg")


def select_breaking_events(payload: dict, state_path: Path, max_per_run: int = 2) -> tuple[list[dict], dict[str, float]]:
    now = time.time()
    pushed: dict[str, float] = {}
    if state_path.exists():
        try:
            raw = json.loads(state_path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                pushed = {str(k): float(v) for k, v in raw.items() if now - float(v) < 72 * 3600}
        except Exception:
            pushed = {}

    picks: list[dict] = []
    for ev in payload.get("events") or []:
        eid = str(ev.get("id") or "")
        if not eid or eid in pushed:
            continue
        pub_ts = float(ev.get("published_ts") or 0)
        if pub_ts > 0 and (now - pub_ts) > 4 * 3600:
            continue
        uniq = int(ev.get("unique_sources", 1) or 1)
        sig = float(ev.get("signal_score", 0) or 0)
        if uniq >= 4 or (uniq >= 3 and sig >= 8.5):
            picks.append(ev)
            if len(picks) >= max_per_run:
                break
    return picks, pushed


def main() -> int:
    p = argparse.ArgumentParser(description="Push Daily Signal Brief to Telegram / Feishu / WeCom.")
    p.add_argument("--data", required=True, help="Path to latest.json")
    p.add_argument("--mode", choices=["morning", "breaking", "all"], default="morning", help="Push mode")
    p.add_argument("--audio", help="Optional path to daily-brief.mp3 for Telegram sendAudio")
    p.add_argument("--state", help="Path to breaking-alert dedup state JSON (default: sibling _tg_pushed.json)")
    p.add_argument("--dry-run", action="store_true", help="Print formatted messages without calling remote APIs")
    args = p.parse_args()

    data_path = Path(args.data)
    payload = json.loads(data_path.read_text(encoding="utf-8"))
    state_path = Path(args.state) if args.state else (data_path.parent / "archive" / "_tg_pushed.json")

    tg_token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    tg_chat = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    feishu = os.environ.get("FEISHU_WEBHOOK_URL", "").strip()
    wecom = os.environ.get("WECOM_WEBHOOK_URL", "").strip()

    if args.dry_run:
        tg_html, tg_kb = build_telegram_morning_html(payload)
        print("=== DRY-RUN TELEGRAM MORNING HTML ===")
        print(tg_html[:1200])
        print("=== DRY-RUN TELEGRAM KEYBOARD ===")
        print(json.dumps(tg_kb, ensure_ascii=False))
        picks, _ = select_breaking_events(payload, state_path)
        print(f"=== DRY-RUN BREAKING CANDIDATES ({len(picks)}) ===")
        for ev in picks:
            b_html, _ = build_telegram_breaking_html(ev)
            print(b_html)
            print("---")
        if args.audio:
            ap = Path(args.audio)
            print(f"=== DRY-RUN AUDIO === exists={ap.exists()} bytes={ap.stat().st_size if ap.exists() else 0}")
        return 0

    if args.mode in ("morning", "all"):
        if tg_token and tg_chat:
            tg_html, tg_kb = build_telegram_morning_html(payload)
            ok, msg = push_telegram_message(tg_token, tg_chat, tg_html, tg_kb)
            print(f"[push_webhook] Telegram morning text: ok={ok} {msg}")
            if args.audio:
                ok_a, msg_a = push_telegram_audio(tg_token, tg_chat, Path(args.audio), payload)
                print(f"[push_webhook] Telegram morning audio: ok={ok_a} {msg_a}")
        else:
            print("[push_webhook] TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID not configured; skipping Telegram morning.")

        if feishu or wecom:
            title, lines = build_digest_lines(payload)
            if feishu:
                ok, msg = push_feishu(feishu, title, lines)
                print(f"[push_webhook] Feishu: ok={ok} {msg}")
            if wecom:
                ok, msg = push_wecom(wecom, title, lines)
                print(f"[push_webhook] WeCom: ok={ok} {msg}")

    if args.mode in ("breaking", "all"):
        if tg_token and tg_chat:
            picks, pushed = select_breaking_events(payload, state_path)
            if not picks:
                print("[push_webhook] No new multi-source breaking alerts for Telegram.")
            else:
                changed = False
                for ev in picks:
                    b_html, b_kb = build_telegram_breaking_html(ev)
                    ok, msg = push_telegram_message(tg_token, tg_chat, b_html, b_kb)
                    print(f"[push_webhook] Telegram breaking ({ev['id']}): ok={ok} {msg}")
                    if ok:
                        pushed[str(ev["id"])] = time.time()
                        changed = True
                if changed:
                    state_path.parent.mkdir(parents=True, exist_ok=True)
                    state_path.write_text(json.dumps(pushed, ensure_ascii=False), encoding="utf-8")
        else:
            print("[push_webhook] TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID not configured; skipping breaking check.")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
