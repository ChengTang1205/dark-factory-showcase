"""Flagship Editorial UI v7 renderer for Signal Brief (信号早报).

v7 Precision Polish & Workbench Features:
- Clickable Live Global Market Ticker -> instant Entity Tracking linkage
- One-Screen Sticky Scrollable Sidebar + Collapsible Preferences
- Streamlined 1-Row Filter Bar + Collapsible Filter Tray with live active badge
- Mobile Above-the-Fold Diet (compact AI digest + Story #1 immediately visible)
- Professional 7x24 Financial Wire Timeline (hourly headers + vertical rail) + Aa Font Size Toggle
- 3-Second New-Visitor Onboarding Banner
- Dynamic Channel-Specific AI Briefings (switches automatically per channel/preset)
- Background Silent Polling (10 min) + In-Place Live Reload + Watchlist Breaking Alerts
- Enhanced Slide-Over Quick-Reader Drawer (chronological multi-source timeline + Ask AI bar)
- Global Command Palette (⌘K / /) searching actions, channels, entities & bilingual headlines
"""

from __future__ import annotations

import html
import json
import os
from urllib.parse import urlparse

from brief_seo import get_site_base_url


_HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="zh-CN" data-theme="dark" data-font="std">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0, viewport-fit=cover" />
<title>__TITLE_ESC__</title>
__OG_HEAD____PWA_HEAD____CF_BEACON__<style>
  :root {
    --bg: #070b14; --surface: #0f172a; --surface-2: #162038; --border: #233152;
    --text: #eef3fb; --muted: #8b9ec0; --muted-2: #64789c;
    --accent: #38bdf8; --accent-soft: rgba(56,189,248,0.13);
    --green: #22c55e; --green-soft: rgba(34,197,94,0.14);
    --amber: #f59e0b; --amber-soft: rgba(245,158,11,0.14);
    --purple: #a855f7; --purple-soft: rgba(168,85,247,0.14);
    --red: #f43f5e; --red-soft: rgba(244,63,94,0.14);
    --teal: #2dd4bf; --teal-soft: rgba(45,212,191,0.13);
    --code-bg: #0a1020; --shadow: 0 10px 28px rgba(0,0,0,0.34);
    --up: #f43f5e; --down: #22c55e;
  }
  [data-theme="light"] {
    --bg: #f5f7fb; --surface: #ffffff; --surface-2: #f1f5f9; --border: #dce4f0;
    --text: #0f172a; --muted: #52637d; --muted-2: #7b8ca6;
    --accent: #0284c7; --accent-soft: rgba(2,132,199,0.09);
    --green: #15803d; --green-soft: rgba(21,128,61,0.10);
    --amber: #b45309; --amber-soft: rgba(180,83,9,0.10);
    --purple: #7e22ce; --purple-soft: rgba(126,34,206,0.10);
    --red: #dc2626; --red-soft: rgba(220,38,38,0.10);
    --teal: #0f766e; --teal-soft: rgba(15,118,110,0.10);
    --code-bg: #f8fafc; --shadow: 0 6px 20px rgba(15,23,42,0.06);
    --up: #dc2626; --down: #15803d;
  }
  [data-theme="sepia"] {
    --bg: #f4eee1; --surface: #fcf8ef; --surface-2: #efe7d6; --border: #dcd0b8;
    --text: #2a2118; --muted: #695a49; --muted-2: #8c7b67;
    --accent: #b45309; --accent-soft: rgba(180,83,9,0.10);
    --green: #166534; --green-soft: rgba(22,101,52,0.10);
    --amber: #9a3412; --amber-soft: rgba(154,52,18,0.11);
    --purple: #6b21a8; --purple-soft: rgba(107,33,168,0.09);
    --red: #b91c1c; --red-soft: rgba(185,28,28,0.10);
    --teal: #115e59; --teal-soft: rgba(17,94,89,0.10);
    --code-bg: #f3ead8; --shadow: 0 6px 18px rgba(74,55,32,0.07);
    --up: #b91c1c; --down: #166534;
  }
  [data-mkt-scheme="intl"] { --up: var(--green); --down: var(--red); }
  * { box-sizing: border-box; }
  body {
    margin: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "PingFang SC", "Hiragino Sans GB", sans-serif;
    background: var(--bg); color: var(--text); line-height: 1.56; -webkit-font-smoothing: antialiased;
  }
  .mono { font-family: ui-monospace, SFMono-Regular, Menlo, monospace; }

  /* Clickable Live Market Ticker Strip (Seamless Marquee + Hover Pause) */
  .ticker-wrap {
    background: var(--surface); border-bottom: 1px solid var(--border);
    position: sticky; top: 0; z-index: 40;
  }
  .ticker-inner {
    max-width: 1320px; margin: 0 auto; padding: 6px 14px;
    display: flex; align-items: center; gap: 8px;
  }
  .tk-viewport {
    flex: 1; min-width: 0; overflow: hidden; position: relative;
    -webkit-mask-image: linear-gradient(to right, transparent, #000 18px, #000 calc(100% - 18px), transparent);
    mask-image: linear-gradient(to right, transparent, #000 18px, #000 calc(100% - 18px), transparent);
  }
  .tk-viewport.manual-scroll {
    overflow-x: auto; scrollbar-width: none;
    -webkit-mask-image: none; mask-image: none;
  }
  .tk-viewport.manual-scroll::-webkit-scrollbar { display: none; }
  .tk-viewport.manual-scroll .tk-track { animation: none; }
  .tk-viewport.manual-scroll .tk-group-dup { display: none; }
  .tk-track {
    display: inline-flex; align-items: center; width: max-content;
    will-change: transform; animation: tkMarquee 36s linear infinite;
  }
  .tk-viewport:hover .tk-track,
  .tk-viewport:focus-within .tk-track {
    animation-play-state: paused;
  }
  @keyframes tkMarquee {
    0% { transform: translate3d(0, 0, 0); }
    100% { transform: translate3d(-50%, 0, 0); }
  }
  @media (prefers-reduced-motion: reduce) {
    .tk-track { animation: none; }
    .tk-group-dup { display: none; }
  }
  .tk-group {
    display: inline-flex; align-items: center; gap: 6px; padding-right: 6px; flex-shrink: 0;
  }
  .tk-item {
    cursor: pointer; font-family: inherit; background: transparent; border: 1px solid transparent;
    display: inline-flex; align-items: baseline; gap: 6px; white-space: nowrap;
    font-size: 12px; padding: 3px 11px 3px 8px; border-radius: 7px; position: relative;
    transition: background 0.14s ease, border-color 0.14s ease;
  }
  .tk-item::after {
    content: ""; position: absolute; right: -3px; top: 5px; bottom: 5px; width: 1px; background: var(--border);
  }
  .tk-item:hover { background: var(--surface-2); border-color: var(--border); }
  .tk-item.active { background: var(--accent-soft); border-color: var(--accent); }
  .tk-item.active .tk-lbl { color: var(--accent); }
  .tk-lbl { color: var(--muted); font-weight: 700; }
  .tk-px { color: var(--text); font-weight: 800; }
  .tk-pct { font-weight: 800; font-size: 11.5px; }
  .tk-pct.up { color: var(--up); }
  .tk-pct.down { color: var(--down); }
  .tk-actions {
    display: inline-flex; align-items: center; gap: 5px; flex-shrink: 0;
    padding-left: 8px; border-left: 1px solid var(--border);
  }
  .tk-scheme-btn {
    flex-shrink: 0; cursor: pointer; font-size: 11px; font-weight: 700; font-family: inherit;
    background: var(--surface-2); color: var(--muted); border: 1px solid var(--border);
    border-radius: 6px; padding: 3px 7px; white-space: nowrap;
  }
  .tk-scheme-btn:hover { color: var(--accent); border-color: var(--accent); }

  .wrap { max-width: 1320px; margin: 0 auto; padding: 14px 20px 76px; }
  .demo-nav {
    display: flex; gap: 7px; flex-wrap: wrap; align-items: center; padding: 8px 12px;
    margin-bottom: 14px; border-radius: 12px; background: var(--surface); border: 1px solid var(--border);
  }
  .demo-nav a {
    text-decoration: none; padding: 5px 10px; border-radius: 8px; font-size: 12px; font-weight: 700;
    color: var(--text); background: var(--surface-2); border: 1px solid var(--border);
  }
  .demo-nav a:hover { border-color: var(--accent); color: var(--accent); }
  .demo-nav a.active { background: var(--accent); color: #061320; border-color: transparent; }

  /* Clean Editorial Header */
  header {
    display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 12px;
    padding-bottom: 12px; margin-bottom: 12px; border-bottom: 1px solid var(--border);
  }
  .brand-row { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
  .brand-logo {
    width: 34px; height: 34px; border-radius: 10px; display: inline-flex; align-items: center; justify-content: center;
    background: linear-gradient(135deg, #0ea5e9, #6366f1); color: #fff; font-size: 18px; font-weight: 900; flex-shrink: 0;
  }
  h1 { margin: 0; font-size: 21px; font-weight: 900; letter-spacing: -0.02em; }
  .meta-strip { display: flex; gap: 8px; flex-wrap: wrap; align-items: center; margin-top: 3px; font-size: 12px; color: var(--muted); }
  .meta-btn {
    cursor: pointer; background: none; border: none; padding: 0; color: var(--green);
    font-size: 12px; font-weight: 700; font-family: inherit;
  }
  .meta-btn:hover { text-decoration: underline; }
  .controls { display: flex; gap: 7px; align-items: center; flex-wrap: wrap; position: relative; }
  .btn {
    cursor: pointer; border: 1px solid var(--border); background: var(--surface); color: var(--text);
    padding: 6px 12px; border-radius: 9px; font-size: 12.5px; font-weight: 700; text-decoration: none;
    display: inline-flex; align-items: center; gap: 5px; transition: all 0.15s ease; font-family: inherit;
  }
  .btn:hover { border-color: var(--accent); color: var(--accent); }
  .btn.accent { background: var(--accent); color: #051320; border-color: transparent; font-weight: 800; }
  .btn.accent:hover { filter: brightness(1.08); color: #051320; }
  .btn.audio-on { background: var(--green); color: #041d0f; border-color: transparent; }
  .btn.share { background: var(--purple); color: #fff; border-color: transparent; }
  .btn.share:hover { filter: brightness(1.1); color: #fff; }
  .btn.saved-on { background: var(--amber-soft); color: var(--amber); border-color: var(--amber); }
  .btn:disabled { opacity: 0.6; cursor: wait; }

  /* Elegant More Dropdown */
  .more-wrap { position: relative; }
  .more-menu {
    display: none; position: absolute; right: 0; top: calc(100% + 6px); z-index: 60;
    min-width: 235px; background: var(--surface); border: 1px solid var(--border);
    border-radius: 12px; padding: 6px; box-shadow: 0 18px 42px rgba(0,0,0,0.45);
  }
  .more-menu.open { display: flex; flex-direction: column; gap: 3px; }
  .menu-item {
    cursor: pointer; width: 100%; text-align: left; background: transparent; color: var(--text);
    border: none; border-radius: 8px; padding: 8px 10px; font-size: 12.6px; font-weight: 600;
    display: flex; align-items: center; gap: 8px; text-decoration: none; font-family: inherit;
  }
  .menu-item:hover { background: var(--surface-2); color: var(--accent); }
  .menu-sep { height: 1px; background: var(--border); margin: 4px 6px; }
  .date-sel {
    width: 100%; background: var(--code-bg); color: var(--text); border: 1px solid var(--border);
    border-radius: 8px; padding: 6px 8px; font-size: 12px; font-weight: 700; cursor: pointer;
  }

  /* Live Update Silent Polling Bar & 3-Second Onboarding Bar */
  .live-update-bar {
    display: none; align-items: center; justify-content: space-between; gap: 10px; flex-wrap: wrap;
    background: linear-gradient(90deg, rgba(34,197,94,0.16), rgba(56,189,248,0.16));
    border: 1px solid var(--green); border-radius: 11px; padding: 9px 14px; margin-bottom: 12px;
    font-size: 13px; font-weight: 800; color: var(--text); cursor: pointer;
  }
  .live-update-bar.show { display: flex; }
  .live-update-bar.alert {
    background: linear-gradient(90deg, rgba(244,63,94,0.18), rgba(245,158,11,0.18));
    border-color: var(--amber);
  }
  .onboard-bar {
    display: none; align-items: center; justify-content: space-between; gap: 10px; flex-wrap: wrap;
    background: linear-gradient(135deg, rgba(56,189,248,0.11), rgba(168,85,247,0.10));
    border: 1px solid rgba(56,189,248,0.45); border-radius: 12px; padding: 10px 14px; margin-bottom: 12px;
  }
  .onboard-bar.show { display: flex; }
  .onboard-btns { display: flex; gap: 6px; flex-wrap: wrap; align-items: center; }

  /* Status & Collapsible Drawers */
  .status-bar {
    display: none; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 8px;
    background: var(--accent-soft); border: 1px solid var(--accent); border-radius: 11px;
    padding: 9px 13px; margin-bottom: 12px; font-size: 12.8px; font-weight: 700; color: var(--accent);
  }
  .status-bar.show { display: flex; }
  .drawer-box {
    display: none; background: var(--surface); border: 1px solid var(--border); border-radius: 14px;
    padding: 14px 16px; margin-bottom: 14px; box-shadow: var(--shadow);
  }
  .drawer-box.open { display: block; }
  .kpi-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap: 10px; margin-top: 10px; }
  .kpi { background: var(--surface-2); border: 1px solid var(--border); border-radius: 11px; padding: 11px 13px; }
  .kpi-lbl { font-size: 10.5px; font-weight: 700; color: var(--muted); text-transform: uppercase; }
  .kpi-val { font-size: 21px; font-weight: 900; margin: 2px 0; }
  .kpi-sub { font-size: 11.5px; color: var(--muted); }
  .health-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(185px, 1fr)); gap: 6px; margin-top: 10px; }
  .health-item {
    display: flex; justify-content: space-between; align-items: center; gap: 6px;
    padding: 5px 9px; border-radius: 8px; background: var(--code-bg); border: 1px solid var(--border); font-size: 11.5px;
  }
  .health-item.bad { border-color: var(--red); color: var(--red); }
  .formula-box {
    margin: 9px 0; padding: 9px 12px; border-radius: 9px; background: var(--code-bg);
    border: 1px solid var(--border); font-size: 12.5px; font-weight: 700; color: var(--accent); overflow-x: auto;
  }
  .factor-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); gap: 9px; }
  .factor-card { background: var(--surface-2); border: 1px solid var(--border); border-radius: 10px; padding: 9px 11px; font-size: 12px; color: var(--muted); }
  .factor-card strong { display: block; color: var(--text); margin-bottom: 3px; }
  .tok-input {
    flex: 1; min-width: 220px; background: var(--code-bg); color: var(--text);
    border: 1px solid var(--border); border-radius: 9px; padding: 7px 10px; font-size: 12.2px; outline: none;
  }

  /* Desktop 2-Column Editorial Newsroom Layout + One-Screen Sticky Scrollable Sidebar */
  .newsroom { display: grid; grid-template-columns: minmax(0, 1fr) 348px; gap: 18px; align-items: start; }
  .main-col { min-width: 0; }
  .side-col {
    position: sticky; top: 52px; max-height: calc(100vh - 64px); overflow-y: auto;
    scrollbar-width: thin; padding-right: 2px;
    display: flex; flex-direction: column; gap: 12px;
  }
  .side-col::-webkit-scrollbar { width: 4px; }
  .side-col::-webkit-scrollbar-thumb { background: var(--border); border-radius: 99px; }

  /* Side Intelligence Cards */
  .side-card {
    background: var(--surface); border: 1px solid var(--border); border-radius: 14px;
    padding: 13px 15px; box-shadow: var(--shadow);
  }
  .side-card.digest-accent {
    background: linear-gradient(145deg, rgba(56,189,248,0.11) 0%, rgba(168,85,247,0.08) 100%);
    border-color: rgba(56,189,248,0.42);
  }
  .side-head { display: flex; justify-content: space-between; align-items: center; gap: 6px; margin-bottom: 8px; }
  .side-title { font-size: 13.2px; font-weight: 900; color: var(--text); display: inline-flex; align-items: center; gap: 5px; }
  .digest-hl { font-size: 14.8px; font-weight: 900; margin: 2px 0 6px; color: var(--text); line-height: 1.38; }
  .digest-p { font-size: 12.8px; color: var(--text); opacity: 0.92; margin: 0; line-height: 1.62; }
  .theme-tags { display: flex; gap: 5px; flex-wrap: wrap; margin-top: 8px; }
  .tag-chip {
    display: inline-flex; align-items: center; gap: 4px; padding: 2px 8px; border-radius: 999px;
    font-size: 11.2px; font-weight: 700; background: var(--surface-2); border: 1px solid var(--border); color: var(--muted);
  }
  .tag-chip.accent { color: var(--accent); background: var(--accent-soft); border-color: transparent; }
  .tag-chip.purple { color: var(--purple); background: var(--purple-soft); border-color: transparent; }

  /* Hot-Word Entity Radar */
  .radar-wrap { display: flex; flex-wrap: wrap; gap: 6px; }
  .radar-pill {
    cursor: pointer; display: inline-flex; align-items: center; gap: 5px;
    padding: 4px 9px; border-radius: 999px; font-size: 12px; font-weight: 700;
    background: var(--code-bg); color: var(--text); border: 1px solid var(--border); transition: all 0.14s ease;
  }
  .radar-pill:hover, .radar-pill.active { border-color: var(--accent); color: var(--accent); background: var(--accent-soft); }
  .radar-cnt { font-size: 10.8px; color: var(--muted); font-family: ui-monospace, Menlo, monospace; }
  .sdot { width: 6px; height: 6px; border-radius: 50%; display: inline-block; flex-shrink: 0; }
  .sdot.bullish { background: var(--up); }
  .sdot.bearish { background: var(--down); }
  .sdot.risk { background: var(--amber); }
  .sdot.neutral { background: var(--muted-2); }

  /* Compact Top 5 in Sidebar */
  .top5-list { margin: 0; padding: 0; list-style: none; display: flex; flex-direction: column; gap: 6px; }
  .top5-item { display: flex; gap: 8px; align-items: baseline; padding: 5px 0; border-bottom: 1px dashed var(--border); }
  .top5-item:last-child { border-bottom: none; padding-bottom: 0; }
  .top5-num { font-size: 11.5px; font-weight: 900; color: var(--amber); min-width: 16px; }
  .top5-a {
    cursor: pointer; color: var(--text); text-decoration: none; font-size: 12.6px; font-weight: 700; line-height: 1.4;
    display: block;
  }
  .top5-a:hover { color: var(--accent); }
  .top5-sub { font-size: 11px; color: var(--muted); margin-top: 2px; }

  /* Sidebar Preferences + Collapsible Custom Area */
  .preset-grid { display: flex; gap: 5px; flex-wrap: wrap; }
  .preset-btn {
    cursor: pointer; border: 1px solid var(--border); background: var(--code-bg); color: var(--text);
    padding: 4px 8px; border-radius: 7px; font-size: 11.5px; font-weight: 700; font-family: inherit;
  }
  .preset-btn.active { background: var(--purple-soft); color: var(--purple); border-color: var(--purple); }
  .pref-expand-btn {
    cursor: pointer; width: 100%; margin-top: 8px; padding: 5px 9px; border-radius: 8px;
    background: var(--code-bg); border: 1px dashed var(--border); color: var(--muted);
    font-size: 11.6px; font-weight: 700; display: flex; justify-content: space-between; align-items: center; font-family: inherit;
  }
  .pref-expand-btn:hover { color: var(--accent); border-color: var(--accent); }
  .pref-custom-body { display: none; margin-top: 8px; padding-top: 8px; border-top: 1px dashed var(--border); }
  .pref-custom-body.open { display: block; }
  .topic-chip {
    cursor: pointer; border: 1px solid var(--border); background: var(--surface-2); color: var(--text);
    padding: 3px 9px; border-radius: 999px; font-size: 11.5px; font-weight: 700; font-family: inherit;
  }
  .topic-chip.fav { background: var(--green-soft); color: var(--green); border-color: var(--green); }
  .kw-input {
    width: 100%; background: var(--code-bg); color: var(--text); border: 1px solid var(--border);
    border-radius: 8px; padding: 6px 9px; font-size: 12px; outline: none; margin-top: 7px;
  }
  .kw-input:focus { border-color: var(--accent); }

  /* Main Column Tabs + Channel Manager + Streamlined 1-Row Filter Bar */
  .tabs-row {
    display: flex; align-items: center; gap: 6px; margin-bottom: 8px;
  }
  .tabs-bar {
    flex: 1; min-width: 0; display: flex; gap: 6px; overflow-x: auto; padding: 1px 0 3px; scrollbar-width: none;
    -webkit-mask-image: linear-gradient(to right, #000 calc(100% - 22px), transparent);
    mask-image: linear-gradient(to right, #000 calc(100% - 22px), transparent);
  }
  .tabs-bar::-webkit-scrollbar { display: none; }
  .tabs-manage-btn {
    cursor: pointer; flex-shrink: 0; white-space: nowrap;
    border: 1px solid var(--border); background: var(--surface); color: var(--muted);
    padding: 6px 10px; border-radius: 999px; font-size: 11.8px; font-weight: 700; font-family: inherit;
    transition: all 0.14s ease;
  }
  .tabs-manage-btn:hover, .tabs-manage-btn.open, .tabs-manage-btn.has-hidden {
    border-color: var(--accent); color: var(--accent); background: var(--accent-soft);
  }
  .ch-mgr-panel {
    display: none; background: var(--surface); border: 1px solid var(--border); border-radius: 12px;
    padding: 11px 13px; margin-bottom: 10px; box-shadow: var(--shadow);
  }
  .ch-mgr-panel.open { display: block; }
  .ch-mgr-packs { display: flex; gap: 6px; flex-wrap: wrap; align-items: center; margin-bottom: 9px; }
  .ch-mgr-grid { display: flex; gap: 6px; flex-wrap: wrap; }
  .ch-toggle-pill {
    cursor: pointer; display: inline-flex; align-items: center; gap: 5px;
    padding: 4px 10px; border-radius: 999px; font-size: 12px; font-weight: 700; font-family: inherit;
    border: 1px solid var(--green); background: var(--green-soft); color: var(--green);
    transition: all 0.14s ease;
  }
  .ch-toggle-pill.off {
    border-color: var(--border); background: var(--code-bg); color: var(--muted-2); text-decoration: line-through;
  }
  .tab {
    cursor: pointer; white-space: nowrap; border: 1px solid var(--border); background: var(--surface);
    color: var(--muted); padding: 6px 12px; border-radius: 999px; font-size: 12.4px; font-weight: 700; transition: all 0.14s ease; font-family: inherit;
  }
  .tab:hover { color: var(--text); border-color: var(--accent); }
  .tab.active { background: var(--accent); color: #051320; border-color: transparent; font-weight: 800; }

  .filter-bar {
    display: flex; gap: 7px; flex-wrap: nowrap; align-items: center;
    background: var(--surface); border: 1px solid var(--border); border-radius: 12px;
    padding: 7px 10px; margin-bottom: 10px;
  }
  .search-wrap {
    flex: 1; min-width: 140px; display: flex; align-items: center; gap: 6px;
    background: var(--code-bg); border: 1px solid var(--border); border-radius: 8px; padding: 2px 6px 2px 10px;
  }
  .search-wrap:focus-within { border-color: var(--accent); }
  .search-box {
    flex: 1; min-width: 60px; background: transparent; color: var(--text);
    border: none; padding: 4px 0; font-size: 12.6px; outline: none; font-family: inherit;
  }
  .kbd-hint {
    cursor: pointer; flex-shrink: 0; background: var(--surface-2); color: var(--muted);
    border: 1px solid var(--border); border-radius: 5px; padding: 1px 6px; font-size: 11px; font-weight: 800;
  }
  .kbd-hint:hover { color: var(--accent); border-color: var(--accent); }
  .seg {
    display: inline-flex; padding: 2px; border-radius: 8px; background: var(--code-bg); border: 1px solid var(--border); gap: 2px; flex-shrink: 0;
  }
  .seg button {
    cursor: pointer; border: none; background: transparent; color: var(--muted);
    padding: 4px 8px; border-radius: 6px; font-size: 11.8px; font-weight: 700; font-family: inherit; white-space: nowrap;
  }
  .seg button.active { background: var(--accent); color: #051320; }
  .filter-toggle-btn {
    cursor: pointer; flex-shrink: 0; display: inline-flex; align-items: center; gap: 5px;
    background: var(--code-bg); color: var(--muted); border: 1px solid var(--border);
    border-radius: 8px; padding: 5px 10px; font-size: 11.8px; font-weight: 700; font-family: inherit; white-space: nowrap;
  }
  .filter-toggle-btn:hover, .filter-toggle-btn.open, .filter-toggle-btn.has-active { color: var(--accent); border-color: var(--accent); background: var(--accent-soft); }
  .filter-badge {
    background: var(--accent); color: #051320; font-size: 10.5px; font-weight: 900;
    padding: 0 5px; border-radius: 99px; line-height: 1.4;
  }
  .filter-tray {
    display: none; gap: 8px; flex-wrap: wrap; align-items: center;
    background: var(--surface); border: 1px solid var(--border); border-radius: 11px;
    padding: 8px 11px; margin-top: -4px; margin-bottom: 12px;
  }
  .filter-tray.open { display: flex; }
  .mini-sel {
    background: var(--code-bg); color: var(--text); border: 1px solid var(--border);
    border-radius: 8px; padding: 4px 7px; font-size: 11.8px; font-weight: 700; cursor: pointer;
  }
  .chk-pill {
    font-size: 11.8px; color: var(--muted); display: inline-flex; gap: 4px; align-items: center; cursor: pointer; font-weight: 600;
  }

  /* Entity Tracking Active Banner */
  .entity-banner {
    display: none; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 8px;
    background: var(--purple-soft); border: 1px solid var(--purple); border-radius: 11px;
    padding: 9px 13px; margin-bottom: 12px; font-size: 12.6px; font-weight: 700;
  }
  .entity-banner.show { display: flex; }

  /* De-Pilled Editorial Magazine Cards + Hero Cover Lead + Media Brand Badges */
  .list { display: flex; flex-direction: column; gap: 10px; }
  .ev-card {
    background: var(--surface); border: 1px solid var(--border); border-radius: 13px;
    padding: 14px 16px; transition: border-color 0.14s ease, opacity 0.14s ease;
  }
  .ev-card:hover { border-color: var(--accent); }
  .ev-card.hot { border-left: 3.5px solid var(--amber); }
  .ev-card.hero-lead {
    position: relative; overflow: hidden; padding: 18px 18px 15px;
    background: linear-gradient(155deg, rgba(56,189,248,0.11) 0%, var(--surface) 44%, rgba(168,85,247,0.07) 100%);
    border: 1.5px solid rgba(56,189,248,0.48); box-shadow: var(--shadow);
  }
  .ev-card.hero-lead::before {
    content: ""; position: absolute; top: 0; left: 0; right: 0; height: 3px;
    background: linear-gradient(90deg, var(--accent), var(--purple));
  }
  .ev-card.hero-lead.read { opacity: 0.82; }
  .hero-kicker {
    display: inline-flex; align-items: center; gap: 6px; font-size: 11px; font-weight: 900;
    color: #051320; background: linear-gradient(90deg, #38bdf8, #818cf8);
    padding: 2px 9px; border-radius: 999px; margin-bottom: 8px; letter-spacing: 0.02em;
  }
  .ev-card.hero-lead .ev-title { font-size: 20px; font-weight: 900; line-height: 1.36; margin: 4px 0 7px; }
  [data-font="lg"] .ev-card.hero-lead .ev-title { font-size: 22px; }
  .hero-bullets {
    margin: 8px 0 10px; padding: 9px 12px 9px 26px; border-radius: 10px;
    background: var(--code-bg); border: 1px solid var(--border);
    font-size: 13px; color: var(--text); line-height: 1.56;
  }
  .hero-bullets li { margin: 2px 0; }
  .hero-src-pills { display: flex; gap: 5px; flex-wrap: wrap; margin: 4px 0 8px; }
  .hero-src-pill {
    font-size: 10.8px; font-weight: 700; color: var(--muted); background: var(--surface-2);
    border: 1px solid var(--border); border-radius: 6px; padding: 1px 7px;
  }
  .ev-card.pref-hit { box-shadow: inset 0 0 0 1px rgba(56,189,248,0.28); }
  .ev-card.kbd-focus { outline: 2px solid var(--accent); outline-offset: 1px; }
  .ev-card.read { opacity: 0.52; }
  .ev-meta-row {
    display: flex; justify-content: space-between; align-items: center; gap: 8px; flex-wrap: wrap;
    font-size: 11.8px; color: var(--muted); margin-bottom: 5px;
  }
  .ev-meta-left { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }
  .src-badge {
    display: inline-flex; align-items: center; justify-content: center; min-width: 19px; height: 19px;
    padding: 0 4px; border-radius: 5px; font-size: 10px; font-weight: 900; color: #fff;
    letter-spacing: -0.02em; line-height: 1; flex-shrink: 0;
  }
  .ev-src { color: var(--text); font-weight: 700; opacity: 0.9; }
  .ev-fresh { color: var(--green); font-weight: 700; }
  .ev-hot-txt { color: var(--amber); font-weight: 800; }
  .ev-new-dot {
    background: var(--green); color: #041d0f; font-size: 10px; font-weight: 900;
    padding: 1px 5px; border-radius: 4px;
  }
  .ev-sent { font-size: 11px; font-weight: 800; padding: 1px 7px; border-radius: 5px; }
  .ev-sent.bullish { color: var(--up); background: rgba(244,63,94,0.12); }
  [data-mkt-scheme="intl"] .ev-sent.bullish { background: var(--green-soft); }
  .ev-sent.bearish { color: var(--down); background: rgba(34,197,94,0.12); }
  [data-mkt-scheme="intl"] .ev-sent.bearish { background: var(--red-soft); }
  .ev-sent.risk { color: var(--amber); background: var(--amber-soft); }
  .sig-chip {
    cursor: pointer; font-size: 11px; font-weight: 700; color: var(--muted);
    background: var(--code-bg); border: 1px solid var(--border); border-radius: 6px; padding: 1px 6px;
  }
  .sig-chip:hover { color: var(--accent); border-color: var(--accent); }
  .sig-chip.high { color: var(--amber); border-color: rgba(245,158,11,0.35); }
  .ev-title { margin: 2px 0 5px; font-size: 16.5px; font-weight: 850; line-height: 1.4; letter-spacing: -0.01em; }
  .ev-title a { color: var(--text); text-decoration: none; }
  .ev-title a:hover { color: var(--accent); }
  .ev-orig { font-size: 12px; color: var(--muted-2); margin: -2px 0 6px; line-height: 1.38; }
  .impact-strip {
    margin: 5px 0 7px; padding: 6px 10px; border-radius: 8px;
    background: var(--accent-soft); border-left: 3px solid var(--accent);
    font-size: 12.6px; color: var(--text); line-height: 1.48;
  }
  .impact-strip strong { color: var(--accent); }
  .angle-strip {
    margin: 5px 0 7px; padding: 6px 10px; border-radius: 8px;
    background: rgba(168,85,247,0.10); border-left: 3px solid var(--purple);
    font-size: 12.2px; color: var(--text); line-height: 1.48;
  }
  .angle-strip strong { color: var(--purple); }
  .arc-panel {
    display: none; margin: -4px 0 12px; padding: 12px 14px; border-radius: 12px;
    background: var(--surface); border: 1px solid var(--accent);
  }
  .arc-panel.open { display: block; }
  .arc-day-grp { margin-top: 10px; }
  .arc-day-hd {
    font-size: 11.4px; font-weight: 900; color: var(--accent);
    display: flex; align-items: center; gap: 6px; margin-bottom: 5px;
  }
  .arc-list {
    margin: 0; padding: 0 0 0 14px; list-style: none; border-left: 2px solid var(--border);
    display: flex; flex-direction: column; gap: 6px;
  }
  .arc-item { position: relative; font-size: 12.6px; line-height: 1.45; }
  .arc-item::before {
    content: ""; position: absolute; left: -19px; top: 6px; width: 7px; height: 7px; border-radius: 50%;
    background: var(--accent); box-shadow: 0 0 0 3px var(--surface);
  }
  .arc-item.bullish::before { background: var(--up); }
  .arc-item.bearish::before { background: var(--down); }
  .arc-item.risk::before { background: var(--amber); }
  .arc-a { cursor: pointer; color: var(--text); font-weight: 700; text-decoration: none; }
  .arc-a:hover { color: var(--accent); text-decoration: underline; }
  .cal-list { display: flex; flex-direction: column; gap: 8px; }
  .cal-item {
    display: flex; gap: 9px; align-items: flex-start; padding: 7px 8px; border-radius: 9px;
    background: var(--code-bg); border: 1px solid var(--border); cursor: pointer; transition: border-color 0.14s ease;
  }
  .cal-item:hover { border-color: var(--accent); }
  .cal-item.high { border-left: 3px solid var(--amber); }
  .cal-date {
    flex-shrink: 0; min-width: 50px; text-align: center; padding: 3px 5px; border-radius: 6px;
    background: var(--surface-2); border: 1px solid var(--border); font-size: 10.6px; font-weight: 800; color: var(--accent);
    line-height: 1.25;
  }
  .cal-title { font-size: 12.4px; font-weight: 800; color: var(--text); line-height: 1.38; }
  .cal-imp { font-size: 11.2px; color: var(--muted); margin-top: 2px; line-height: 1.4; }
  .cal-tag {
    display: inline-block; font-size: 10px; font-weight: 800; padding: 0 5px; border-radius: 4px;
    background: var(--accent-soft); color: var(--accent); margin-right: 4px;
  }
  .sub-inline-form { display: flex; gap: 6px; margin-top: 8px; }
  .sub-inline-input {
    flex: 1; min-width: 0; padding: 6px 9px; border-radius: 8px; border: 1px solid var(--border);
    background: var(--code-bg); color: var(--text); font-size: 12.2px; outline: none; font-family: inherit;
  }
  .sub-inline-input:focus { border-color: var(--accent); }
  .sub-hub-tabs { display: flex; gap: 6px; margin: 4px 0 6px; }
  .sub-tab-btn {
    flex: 1; cursor: pointer; padding: 7px 10px; border-radius: 9px; border: 1px solid var(--border);
    background: var(--surface-2); color: var(--muted); font-size: 12.6px; font-weight: 800; font-family: inherit;
  }
  .sub-tab-btn.active { border-color: var(--accent); background: var(--accent-soft); color: var(--accent); }
  .sub-topic-grid { display: flex; gap: 5px; flex-wrap: wrap; margin: 8px 0; }
  .sub-ch-card {
    padding: 11px 12px; border-radius: 10px; background: var(--code-bg); border: 1px solid var(--border);
    display: flex; justify-content: space-between; align-items: center; gap: 10px; flex-wrap: wrap;
  }
  /* v11.0 Risk Temperature Pulse + Cross-Domain Convergence + Trend Badges + Spotlight + Bento Grid */
  .risk-pulse-bar {
    display: none; margin: 0 0 11px; padding: 9px 13px; border-radius: 12px;
    background: var(--surface); border: 1px solid var(--border);
    align-items: center; justify-content: space-between; gap: 10px; flex-wrap: wrap;
  }
  .risk-pulse-bar.show { display: flex; }
  .risk-left { display: flex; align-items: center; gap: 9px; flex-wrap: wrap; min-width: 0; }
  .risk-pill {
    display: inline-flex; align-items: center; gap: 5px; font-size: 12px; font-weight: 900;
    padding: 2px 9px; border-radius: 999px; border: 1px solid var(--border); background: var(--surface-2);
  }
  .risk-pill.risk_off { color: var(--up); border-color: rgba(244,63,94,0.45); background: rgba(244,63,94,0.12); }
  .risk-pill.tense { color: var(--amber); border-color: rgba(245,158,11,0.45); background: var(--amber-soft); }
  .risk-pill.neutral { color: var(--accent); border-color: rgba(56,189,248,0.4); background: var(--accent-soft); }
  .risk-pill.risk_on { color: var(--green); border-color: rgba(34,197,94,0.45); background: var(--green-soft); }
  .risk-track {
    position: relative; width: 78px; height: 6px; border-radius: 99px;
    background: linear-gradient(90deg, #22c55e 0%, #eab308 50%, #f43f5e 100%);
    flex-shrink: 0;
  }
  .risk-needle {
    position: absolute; top: -3px; width: 12px; height: 12px; border-radius: 50%;
    background: var(--text); border: 2px solid var(--surface); transform: translateX(-50%);
    box-shadow: 0 0 8px rgba(0,0,0,0.45);
  }
  .conv-row { display: flex; gap: 5px; flex-wrap: wrap; align-items: center; }
  .conv-pill {
    cursor: pointer; font-size: 11.2px; font-weight: 800; padding: 2px 8px; border-radius: 999px;
    border: 1px solid rgba(168,85,247,0.38); background: rgba(168,85,247,0.10); color: var(--text);
    font-family: inherit; transition: all 0.14s ease;
  }
  .conv-pill:hover { border-color: var(--purple); background: rgba(168,85,247,0.22); color: var(--purple); }
  .trend-badge {
    display: inline-flex; align-items: center; gap: 2px; font-size: 10.6px; font-weight: 800;
    padding: 1px 6px; border-radius: 999px; line-height: 1.35;
  }
  .trend-badge.burst { background: rgba(244,63,94,0.14); color: var(--up); }
  .trend-badge.rising { background: var(--amber-soft); color: var(--amber); }
  .trend-badge.sustained { background: rgba(168,85,247,0.14); color: var(--purple); }
  .radar-delta { font-size: 10px; font-weight: 900; color: var(--amber); margin-left: 2px; }
  mark.spot-hl {
    background: rgba(245,158,11,0.24); color: inherit; border-bottom: 1.5px solid var(--amber);
    border-radius: 3px; padding: 0 2px; font-weight: inherit;
  }
  .brief-chat-box {
    display: none; margin-top: 10px; padding-top: 10px; border-top: 1px dashed var(--border);
  }
  .brief-chat-box.open { display: block; }
  .newsroom.bento-wide { grid-template-columns: minmax(0, 1fr); }
  .newsroom.bento-wide .side-col { position: static; max-height: none; overflow: visible; padding-right: 0; display: grid; grid-template-columns: repeat(auto-fit, minmax(290px, 1fr)); gap: 12px; }
  .list.bento-mode {
    display: grid; grid-template-columns: repeat(auto-fill, minmax(340px, 1fr)); gap: 12px; align-items: start;
  }
  .bento-card {
    background: var(--surface); border: 1px solid var(--border); border-radius: 13px; overflow: hidden;
    display: flex; flex-direction: column;
  }
  .bento-head {
    display: flex; justify-content: space-between; align-items: center; gap: 8px;
    padding: 9px 13px; background: var(--surface-2); border-bottom: 1px solid var(--border);
  }
  .bento-head-title { font-size: 13.2px; font-weight: 900; color: var(--text); display: flex; align-items: center; gap: 6px; }
  .bento-list { list-style: none; margin: 0; padding: 4px 0; }
  .bento-row {
    display: flex; gap: 8px; align-items: flex-start; padding: 7px 12px;
    border-bottom: 1px dashed rgba(139,158,192,0.16); cursor: pointer; transition: background 0.12s ease;
  }
  .bento-row:last-child { border-bottom: none; }
  .bento-row:hover { background: var(--surface-2); }
  .bento-row.read { opacity: 0.48; }
  .bento-num { font-size: 11px; font-weight: 900; color: var(--muted); min-width: 15px; padding-top: 2px; }
  .bento-row:nth-child(1) .bento-num { color: var(--amber); }
  .bento-title { font-size: 12.8px; font-weight: 700; color: var(--text); line-height: 1.42; }
  .bento-meta { font-size: 10.8px; color: var(--muted); margin-top: 2px; display: flex; gap: 5px; flex-wrap: wrap; align-items: center; }
  .ev-snip { font-size: 13px; color: var(--muted); margin: 0 0 7px; line-height: 1.54; }
  .ev-snip.clamp-2 { display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }
  .ev-snip.clamp-3 { display: -webkit-box; -webkit-line-clamp: 3; -webkit-box-orient: vertical; overflow: hidden; }
  /* Top 5 Daily Reading Progress Strip */
  .read-prog-wrap { margin: 0 0 9px; }
  .read-prog-meta {
    display: flex; justify-content: space-between; align-items: center;
    font-size: 11.2px; font-weight: 700; color: var(--muted); margin-bottom: 4px;
  }
  .read-prog-meta.done { color: var(--green); }
  .read-prog-track { height: 5px; border-radius: 99px; background: var(--code-bg); overflow: hidden; border: 1px solid var(--border); }
  .read-prog-fill { height: 100%; width: 0; border-radius: 99px; background: linear-gradient(90deg, var(--accent), var(--green)); transition: width 0.3s ease; }
  .top5-item.done .top5-a { opacity: 0.62; text-decoration: line-through; }
  .top5-item.done .top5-num { color: var(--green); }
  .ev-foot {
    display: flex; justify-content: space-between; align-items: center; gap: 8px; flex-wrap: wrap;
    margin-top: 6px; padding-top: 6px; border-top: 1px dashed rgba(139,158,192,0.18);
  }
  .ent-row { display: flex; gap: 5px; flex-wrap: wrap; align-items: center; }
  .ent-tag {
    cursor: pointer; font-size: 11.2px; font-weight: 700; color: var(--accent);
    background: transparent; border: none; padding: 1px 4px; border-radius: 4px; font-family: inherit;
  }
  .ent-tag:hover { background: var(--accent-soft); text-decoration: underline; }
  .depth-badge { font-size: 10.8px; color: var(--muted-2); font-weight: 700; }
  .act-row { display: flex; gap: 5px; align-items: center; }
  .act-btn {
    cursor: pointer; background: transparent; border: 1px solid var(--border); color: var(--muted);
    border-radius: 7px; padding: 2px 8px; font-size: 11.5px; font-weight: 700; font-family: inherit;
  }
  .act-btn:hover { border-color: var(--accent); color: var(--accent); }
  .act-btn.on { color: var(--amber); border-color: var(--amber); background: var(--amber-soft); }

  /* Professional 7x24 Financial Wire Timeline View */
  .list.wire-mode { gap: 0; background: var(--surface); border: 1px solid var(--border); border-radius: 13px; overflow: hidden; }
  .wire-hour-hd {
    padding: 6px 14px; font-size: 11.5px; font-weight: 900; color: var(--accent);
    background: var(--surface-2); border-bottom: 1px solid var(--border); letter-spacing: 0.02em;
    display: flex; align-items: center; gap: 8px;
  }
  .wire-row {
    display: grid; grid-template-columns: 54px 16px minmax(0, 1fr) auto; gap: 8px; align-items: start;
    padding: 10px 14px; border-bottom: 1px solid var(--border); cursor: pointer; transition: background 0.12s ease;
    position: relative;
  }
  .wire-row:last-child { border-bottom: none; }
  .wire-row:hover { background: var(--surface-2); }
  .wire-row.read { opacity: 0.45; }
  .wire-row.kbd-focus { background: var(--accent-soft); }
  .wire-time { font-size: 11.8px; color: var(--accent); font-weight: 800; padding-top: 2px; }
  .wire-rail {
    position: relative; display: flex; justify-content: center; align-self: stretch;
  }
  .wire-rail::before {
    content: ""; position: absolute; top: -10px; bottom: -10px; width: 1.5px; background: var(--border);
  }
  .wire-dot {
    position: relative; z-index: 1; width: 8px; height: 8px; border-radius: 50%; margin-top: 6px;
    background: var(--muted-2); box-shadow: 0 0 0 3px var(--surface);
  }
  .wire-dot.bullish { background: var(--up); }
  .wire-dot.bearish { background: var(--down); }
  .wire-dot.risk { background: var(--amber); }
  .wire-title { font-size: 13.8px; font-weight: 700; color: var(--text); line-height: 1.42; }
  .wire-sub { font-size: 11.8px; color: var(--muted); margin-top: 3px; line-height: 1.45; }
  .wire-right { display: flex; gap: 6px; align-items: center; font-size: 11px; color: var(--muted); white-space: nowrap; padding-top: 2px; }

  /* Comfortable Large Font Mode */
  [data-font="lg"] .ev-title { font-size: 18.5px; line-height: 1.44; }
  [data-font="lg"] .ev-snip { font-size: 14.5px; line-height: 1.62; }
  [data-font="lg"] .impact-strip { font-size: 13.8px; }
  [data-font="lg"] .digest-p { font-size: 14px; line-height: 1.68; }
  [data-font="lg"] .wire-title { font-size: 15.2px; }
  [data-font="lg"] .reader-panel p, [data-font="lg"] .reader-bullets ul { font-size: 15.2px; }

  .load-more-wrap { display: flex; justify-content: center; gap: 8px; margin-top: 14px; flex-wrap: wrap; }

  /* Slide-Over Quick-Reader Drawer + Chronological Multi-Source Timeline + Ask AI Bar */
  .drawer-mask {
    display: none; position: fixed; inset: 0; z-index: 90; background: rgba(3,7,16,0.68); backdrop-filter: blur(3px);
  }
  .drawer-mask.open { display: block; }
  .reader-panel {
    position: fixed; top: 0; right: 0; bottom: 0; width: min(580px, 96vw); z-index: 95;
    background: var(--surface); border-left: 1px solid var(--border); padding: 18px 20px 28px;
    overflow-y: auto; transform: translateX(100%); transition: transform 0.22s ease;
    box-shadow: -16px 0 42px rgba(0,0,0,0.45);
  }
  .reader-panel.open { transform: translateX(0); }
  .reader-bullets {
    margin: 12px 0; padding: 11px 14px; border-radius: 11px; background: var(--surface-2); border: 1px solid var(--border);
  }
  .reader-bullets ul { margin: 6px 0 0; padding-left: 18px; font-size: 13.4px; line-height: 1.62; }
  .ask-ai-box {
    margin-top: 14px; padding: 12px 14px; border-radius: 12px;
    background: var(--code-bg); border: 1px solid var(--border);
  }
  .ask-ai-btns { display: flex; gap: 6px; flex-wrap: wrap; margin-top: 8px; }
  .ai-preset-row { display: flex; gap: 6px; flex-wrap: wrap; margin-top: 9px; }
  .ai-preset-btn {
    cursor: pointer; background: var(--surface); border: 1px solid var(--border); color: var(--text);
    border-radius: 999px; padding: 5px 11px; font-size: 11.8px; font-weight: 700; font-family: inherit;
    transition: all 0.14s ease;
  }
  .ai-preset-btn:hover, .ai-preset-btn.active { border-color: var(--accent); background: var(--accent-soft); color: var(--accent); }
  .ai-q-row { display: flex; gap: 6px; margin-top: 8px; }
  .ai-q-input {
    flex: 1; min-width: 0; padding: 7px 10px; border-radius: 9px;
    border: 1px solid var(--border); background: var(--surface); color: var(--text);
    font-size: 12.5px; outline: none; font-family: inherit;
  }
  .ai-q-input:focus { border-color: var(--accent); }
  .ai-answer-box {
    display: none; margin-top: 10px; padding: 11px 12px; border-radius: 10px;
    background: var(--surface); border: 1px solid var(--accent);
  }
  .ai-answer-box.show { display: block; }
  .ai-answer-hd {
    display: flex; justify-content: space-between; align-items: center; gap: 8px;
    font-size: 11.5px; font-weight: 800; color: var(--accent); margin-bottom: 6px;
  }
  .ai-answer-body {
    font-size: 13.2px; line-height: 1.66; color: var(--text); white-space: pre-wrap; word-break: break-word;
  }
  .ai-fallback-row {
    display: flex; gap: 6px; flex-wrap: wrap; align-items: center;
    margin-top: 9px; padding-top: 8px; border-top: 1px dashed var(--border);
    font-size: 11px; color: var(--muted);
  }
  .evo-timeline {
    margin: 10px 0 0; padding: 0 0 0 14px; list-style: none; border-left: 2px solid var(--border);
    display: flex; flex-direction: column; gap: 10px;
  }
  .evo-item { position: relative; font-size: 12.6px; line-height: 1.48; }
  .evo-item::before {
    content: ""; position: absolute; left: -19px; top: 5px; width: 8px; height: 8px; border-radius: 50%;
    background: var(--accent); box-shadow: 0 0 0 3px var(--surface);
  }
  .evo-item.first::before { background: var(--green); }
  .evo-item.latest::before { background: var(--amber); }
  .evo-item a { color: var(--text); text-decoration: none; font-weight: 600; }
  .evo-item a:hover { color: var(--accent); text-decoration: underline; }
  .evo-role {
    font-size: 10.5px; font-weight: 800; padding: 1px 6px; border-radius: 4px;
    background: var(--surface-2); color: var(--muted); margin-left: 4px;
  }
  .evo-role.first { background: var(--green-soft); color: var(--green); }
  .evo-role.latest { background: var(--amber-soft); color: var(--amber); }

  /* Global Command Palette (⌘K / /) */
  .cmd-mask {
    display: none; position: fixed; inset: 0; z-index: 110; background: rgba(3,7,16,0.72);
    backdrop-filter: blur(4px); align-items: flex-start; justify-content: center; padding: 10vh 14px 20px;
  }
  .cmd-mask.open { display: flex; }
  .cmd-box {
    width: min(620px, 100%); background: var(--surface); border: 1px solid var(--accent);
    border-radius: 16px; box-shadow: 0 24px 64px rgba(0,0,0,0.55); overflow: hidden;
  }
  .cmd-head {
    display: flex; align-items: center; gap: 8px; padding: 12px 14px; border-bottom: 1px solid var(--border);
  }
  .cmd-input {
    flex: 1; background: transparent; border: none; color: var(--text); font-size: 15px; font-weight: 600; outline: none; font-family: inherit;
  }
  .cmd-list { max-height: min(62vh, 460px); overflow-y: auto; padding: 6px; }
  .cmd-group-lbl {
    font-size: 10.8px; font-weight: 800; color: var(--muted); padding: 6px 10px 3px; text-transform: uppercase;
  }
  .cmd-item {
    cursor: pointer; width: 100%; text-align: left; background: transparent; border: none; color: var(--text);
    padding: 8px 10px; border-radius: 9px; display: flex; justify-content: space-between; align-items: center; gap: 10px;
    font-size: 13px; font-weight: 600; font-family: inherit;
  }
  .cmd-item:hover, .cmd-item.active { background: var(--accent-soft); color: var(--accent); }
  .cmd-item-sub { font-size: 11px; color: var(--muted); white-space: nowrap; flex-shrink: 0; }
  .cmd-foot {
    display: flex; justify-content: space-between; padding: 7px 14px; border-top: 1px solid var(--border);
    font-size: 11px; color: var(--muted); background: var(--code-bg);
  }

  /* Floating Commute Audio Brief Bar (Dual-Mode: Studio MP3 + Web Speech TTS) */
  .audio-bar {
    display: none; position: fixed; left: 50%; transform: translateX(-50%); bottom: 18px; z-index: 80;
    width: min(680px, calc(100vw - 24px)); background: var(--surface); border: 1.5px solid var(--accent);
    border-radius: 14px; padding: 10px 14px; box-shadow: 0 18px 46px rgba(0,0,0,0.52);
    flex-direction: column; gap: 7px;
  }
  .audio-bar.open { display: flex; }
  .audio-top-row { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; width: 100%; }
  .audio-prog-row { display: none; align-items: center; gap: 8px; width: 100%; font-size: 11px; color: var(--muted); }
  .audio-prog-row.show { display: flex; }
  .audio-seek { flex: 1; accent-color: var(--accent); cursor: pointer; height: 4px; }
  .audio-info { flex: 1; min-width: 150px; overflow: hidden; }
  .audio-track { font-size: 12.6px; font-weight: 800; color: var(--text); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .audio-sub { font-size: 11px; color: var(--accent); }

  /* Poster Modal */
  .modal-mask {
    display: none; position: fixed; inset: 0; z-index: 98; background: rgba(4,8,18,0.78);
    backdrop-filter: blur(4px); align-items: center; justify-content: center; padding: 16px;
  }
  .modal-mask.open { display: flex; }
  .modal-box {
    background: var(--surface); border: 1px solid var(--border); border-radius: 16px;
    max-width: 500px; width: 100%; max-height: 92vh; overflow-y: auto; padding: 15px;
  }
  .poster-preview { width: 100%; border-radius: 10px; border: 1px solid var(--border); margin: 10px 0; display: block; }

  .toast {
    position: fixed; top: 54px; right: 18px; z-index: 120; background: var(--green); color: #041d0f;
    font-weight: 800; padding: 9px 15px; border-radius: 11px; font-size: 12.8px;
    opacity: 0; transform: translateY(-8px); transition: all 0.2s ease; pointer-events: none;
  }
  .toast.show { opacity: 1; transform: translateY(0); }

  /* Mobile Fixed Bottom Native Tab Bar */
  .mobile-nav {
    display: none; position: fixed; left: 0; right: 0; bottom: 0; z-index: 70;
    background: var(--surface); border-top: 1px solid var(--border);
    padding: 6px 8px calc(6px + env(safe-area-inset-bottom));
    grid-template-columns: repeat(4, 1fr); gap: 4px;
  }
  .mnav-btn {
    cursor: pointer; background: transparent; border: none; color: var(--muted);
    display: flex; flex-direction: column; align-items: center; gap: 2px;
    font-size: 11px; font-weight: 700; padding: 4px 0; border-radius: 8px; font-family: inherit;
  }
  .mnav-btn span.ico { font-size: 16px; line-height: 1; }
  .mnav-btn.active { color: var(--accent); background: var(--accent-soft); }

  @media (max-width: 1060px) {
    .newsroom { grid-template-columns: 1fr; }
    .side-col { position: static; order: -1; max-height: none; overflow-y: visible; padding-right: 0; }
  }
  @media (max-width: 720px) {
    .wrap { padding: 12px 12px 92px; }
    h1 { font-size: 18.5px; }
    .ev-title { font-size: 15.5px; }
    .filter-bar { flex-wrap: wrap; }
    .search-wrap { flex: 1 1 100%; }
    .mobile-nav { display: grid; }
    .audio-bar { bottom: 68px; }
    .wire-row { grid-template-columns: 44px 14px minmax(0, 1fr); }
    .wire-right { display: none; }
    .side-col.m-hide { display: none; }
    .side-col:not(.m-show-all) .m-side-extra { display: none !important; }
    .side-col:not(.m-show-all) #digestPanel { padding: 11px 13px; }
    .side-col:not(.m-show-all) .digest-p {
      display: -webkit-box; -webkit-line-clamp: 3; -webkit-box-orient: vertical; overflow: hidden;
    }
  }
</style>
</head>
<body>
<div class="ticker-wrap" id="tickerWrap" style="display:none;">
  <div class="ticker-inner" id="tickerInner"></div>
</div>

<div class="wrap">
  <nav class="demo-nav" id="hubNav" style="display:__HUB_NAV_DISPLAY__;">
    <a href="index.html">🏠 总览首页</a>
    <a href="markdown-it.html">Demo 1: markdown-it</a>
    <a href="rag-fiqa.html">Demo 2: 词法 RAG</a>
    <a href="hybrid-rag-fiqa.html">Demo 3: Hybrid RAG</a>
    <a href="pii-redactor.html">Demo 4: 隐私脱敏</a>
    <a href="news-dedup.html">Demo 5: 资讯去重评测</a>
    <a href="redact.html">🛡️ 脱敏工具</a>
    <a href="brief-sample.html" class="active">📰 信号早报</a>
  </nav>

  <header>
    <div>
      <div class="brand-row">
        <span class="brand-logo">⚡</span>
        <div>
          <h1 id="pageTitle">信号早报</h1>
          <div class="meta-strip" id="pageSub"></div>
        </div>
      </div>
    </div>
    <div class="controls">
      <button class="btn" id="openSubBtn" title="免费订阅每日 08:00 邮件晨报 / Telegram / RSS">📬 订阅</button>
      <button class="btn" id="audioBtn" title="语音播报今日总览与重点资讯">🎧 听早报</button>
      <button class="btn share" id="posterBtn">🖼️ 海报</button>
      <button class="btn accent" id="refreshNowBtn">🔄 刷新</button>
      <div class="more-wrap">
        <button class="btn" id="moreBtn" aria-label="更多功能">⋯ 更多</button>
        <div class="more-menu" id="moreMenu">
          <div id="dateMenuSlot" style="padding:4px 6px; display:none;">
            <select class="date-sel" id="dateSelect" title="切换近 7 天历史归档"></select>
          </div>
          <button class="menu-item" id="cmdMenuBtn">⌘ 全局搜索与命令面板 (⌘K)</button>
          <button class="menu-item" id="subMenuBtn">📬 订阅每日邮件晨报 / Telegram</button>
          <button class="menu-item" id="copyWechatBtn">📤 复制早报（微信/飞书群）</button>
          <button class="menu-item" id="copyLlmBtn">🤖 复制 Top 15 喂给 AI 总结</button>
          <button class="menu-item" id="exportSavedMdBtn">📋 导出收藏夹 Markdown</button>
          <button class="menu-item" id="exportObsidianSavedBtn">🟣 收藏夹一键写入 Obsidian</button>
          <button class="menu-item" id="statsCardBtn">🏆 我的信息提纯战绩卡</button>
          <div class="menu-sep"></div>
          <button class="menu-item" id="fontSizeBtn">🔤 切换大字号（当前：标准）</button>
          <button class="menu-item" id="themeBtn">🌓 切换浅色 / 深色主题</button>
          <button class="menu-item" id="statsToggleBtn">📊 数据抓取与去重监控</button>
          <button class="menu-item" id="signalInfoBtn">ℹ️ 推荐分 (Signal) 算法说明</button>
          __APP_LINK_ITEM__
          <div class="menu-sep"></div>
          <button class="menu-item" id="refreshCfgBtn">⚙️ 管理员即时抓取设置</button>
        </div>
      </div>
    </div>
  </header>

  <div class="live-update-bar" id="liveUpdateBar" role="button" tabindex="0">
    <span id="liveUpdateText">🆕 云端刚更新新资讯 · 点击无刷新加载</span>
    <span class="btn accent" style="padding:3px 10px; font-size:11.8px;">⚡ 立即加载</span>
  </div>

  <div class="onboard-bar" id="onboardBar">
    <div style="font-size:12.8px; font-weight:800;">👋 欢迎来到信号早报（13 大领域）！3 秒选定你的主关注圈层：</div>
    <div class="onboard-btns">
      <button class="preset-btn" data-ob="finance">💼 金融投研</button>
      <button class="preset-btn" data-ob="ai">🤖 AI硬科技</button>
      <button class="preset-btn" data-ob="ev">🚗 新能源智驾</button>
      <button class="preset-btn" data-ob="dev">🛠️ 开发安全</button>
      <button class="preset-btn" data-ob="gaming">🎮 游戏数码</button>
      <button class="preset-btn" data-ob="health">🩺 健康体育</button>
      <button class="preset-btn" data-ob="all">✨ 全 13 频道</button>
      <button class="act-btn" id="dismissOnboardBtn" title="关闭引导">✕</button>
    </div>
  </div>

  <div class="status-bar" id="refreshStatusBar">
    <span id="refreshStatusText">⏳ 正在检查最新早报...</span>
    <span class="mono" id="refreshTimer" style="font-size:11.5px;"></span>
  </div>

  <section class="drawer-box" id="statsDrawer">
    <div style="display:flex; justify-content:space-between; align-items:center;">
      <strong style="font-size:13.5px;">📊 实时抓取与去重压缩监控</strong>
      <button class="btn" id="closeStatsBtn" style="padding:2px 8px; font-size:11.5px;">✕</button>
    </div>
    <div class="kpi-grid" id="kpiGrid"></div>
  </section>

  <section class="drawer-box" id="healthPanel">
    <div style="display:flex; justify-content:space-between; align-items:center;">
      <strong style="font-size:13.5px;" id="healthTitle">📡 订阅源实时健康状态</strong>
      <button class="btn" id="closeHealthBtn" style="padding:2px 8px; font-size:11.5px;">✕</button>
    </div>
    <div class="health-grid" id="healthGrid"></div>
  </section>

  <section class="drawer-box" id="signalInfoPanel">
    <div style="display:flex; justify-content:space-between; align-items:center;">
      <strong style="font-size:13.8px;">📐 什么是「推荐分（Signal）」？—— 透明算法拆解</strong>
      <button class="btn" id="closeInfoBtn" style="padding:2px 8px; font-size:11.5px;">✕</button>
    </div>
    <div class="formula-box mono">推荐分 (Signal) = 多源共振 × 媒体权威权重 × (核心词 + 你的主题/关注词偏好) × 时间新鲜度</div>
    <div class="factor-grid">
      <div class="factor-card"><strong>1. 🔥 多源共振</strong>同一事件被越多不同媒体报道，分值指数放大（单源 1.0×，6 源 15 篇可达 8.2×）。</div>
      <div class="factor-card"><strong>2. 🏛️ 媒体权威</strong>美联储 1.40、WSJ/NYT/BBC/FT中文/华尔街见闻 1.35、社区源 0.90。</div>
      <div class="factor-card"><strong>3. 🎯 个人动态偏好</strong>右侧勾选重点主题主频道 ×2.2、跨源语义 ×1.6；自定义关注词中英互通 +80%。</div>
      <div class="factor-card"><strong>4. ⏱️ 时间新鲜度</strong>突发满分 1.00×，随时间平滑衰减至保底 0.65×；鼠标悬停任意推荐分可看逐项拆解。</div>
    </div>
  </section>

  <section class="drawer-box" id="refreshPanel">
    <div style="display:flex; justify-content:space-between; align-items:center;">
      <strong style="font-size:13.5px;">⚙️ 管理员即时抓取配置（仅存本地浏览器）</strong>
      <button class="btn" id="closePanelBtn" style="padding:2px 8px; font-size:11.5px;">✕</button>
    </div>
    <div style="font-size:12px; color:var(--muted); margin:6px 0 8px;">
      普通读者无需配置，系统每 30 分钟准点更新。管理员可粘贴仅限 <code>dark-factory-showcase</code> <code>Actions: Read and write</code> 权限的 GitHub Fine-Grained Token 随时一键触发。
    </div>
    <div style="display:flex; gap:7px; flex-wrap:wrap; align-items:center;">
      <input class="tok-input mono" id="patInput" type="password" placeholder="github_pat_..." />
      <button class="btn accent" id="saveAndRunBtn">💾 保存并抓取</button>
      <button class="btn" id="clearPatBtn">🗑️ 清除</button>
      <button class="btn" id="hardReloadBtn">♻️ 强刷缓存</button>
    </div>
  </section>

  <div class="newsroom">
    <main class="main-col" id="mainCol">
      <div class="tabs-row">
        <div class="tabs-bar" id="catTabs"></div>
        <button type="button" class="tabs-manage-btn" id="chMgrBtn" title="订阅或隐藏任意板块">⚙️ 频道</button>
      </div>
      <div class="ch-mgr-panel" id="chMgrPanel">
        <div class="ch-mgr-packs">
          <span style="font-size:12px; font-weight:800; color:var(--text);">📡 频道订阅管理：</span>
          <button type="button" class="preset-btn" data-chpack="all">🌐 全开 13 频道</button>
          <button type="button" class="preset-btn" data-chpack="pro">💼 职场投研精选</button>
          <button type="button" class="preset-btn" data-chpack="geek">🛠️ 极客开发包</button>
          <button type="button" class="preset-btn" data-chpack="life">🎉 生活破圈包</button>
          <button type="button" class="act-btn" id="shareCurChBtn" style="margin-left:auto;">🔗 复制当前频道链接</button>
          <a class="act-btn" id="curChRssLink" style="text-decoration:none; display:none;" href="./rss.xml" target="_blank" rel="noopener noreferrer">📡 本频道 RSS</a>
        </div>
        <div class="ch-mgr-grid" id="chMgrGrid"></div>
      </div>
      <div class="filter-bar">
        <div class="search-wrap">
          <span style="font-size:12.5px; opacity:0.65;">🔍</span>
          <input class="search-box" id="searchBox" type="search" placeholder="搜中英文（英伟达/降息/BTC 自动互通）..." />
          <button type="button" class="kbd-hint mono" id="openCmdBtn" title="打开全局命令面板 (⌘K 或 /)">⌘K</button>
        </div>
        <div class="seg" id="viewGroup" title="切换阅读视图">
          <button data-view="card">📰 杂志</button>
          <button data-view="wire">⚡ 电报</button>
          <button data-view="bento">🧩 看板</button>
        </div>
        <div class="seg" id="sortGroup" title="切换排序方式">
          <button data-sort="signal">✨ 精选</button>
          <button data-sort="time">🕒 最新</button>
        </div>
        <button type="button" class="filter-toggle-btn" id="filterToggleBtn" aria-expanded="false">
          🎛️ 筛选 <span class="filter-badge" id="filterBadge" style="display:none;">0</span> ▾
        </button>
      </div>

      <div class="filter-tray" id="filterTray">
        <div class="seg" id="depthGroup" title="按篇幅筛选">
          <button data-depth="all">全部</button>
          <button data-depth="flash">⚡快讯</button>
          <button data-depth="deep">📚深文</button>
        </div>
        <select class="mini-sel" id="transSel" title="译文模式">
          <option value="bi">译 双语</option>
          <option value="zh">中 纯中文</option>
          <option value="orig">EN 原文</option>
        </select>
        <select class="mini-sel" id="srcLangSel" title="来源语言">
          <option value="all">🌐 全部源</option>
          <option value="zh">🇨🇳 仅中文源</option>
          <option value="en">🇺🇸 仅英文源</option>
        </select>
        <select class="mini-sel" id="timeWinSel" title="时间范围">
          <option value="0">48h 内</option>
          <option value="2">⚡ 近 2h</option>
          <option value="12">🕒 近 12h</option>
        </select>
        <label class="chk-pill"><input type="checkbox" id="onlyNewToggle" /><span id="onlyNewLbl">🆕新增</span></label>
        <label class="chk-pill"><input type="checkbox" id="hideReadToggle" />隐藏已读</label>
        <label class="chk-pill"><input type="checkbox" id="multiOnly" />多源</label>
        <button type="button" class="act-btn" id="clearFiltersBtn" style="margin-left:auto; display:none;">↺ 清空筛选</button>
      </div>

      <div class="risk-pulse-bar" id="riskPulseBar">
        <div class="risk-left">
          <span class="risk-pill neutral" id="riskPill">🟡 震荡中性 · 50</span>
          <div class="risk-track" title="全球市场与舆情风险温度（0 偏暖乐观 → 100 避险警戒）"><div class="risk-needle" id="riskNeedle" style="left:50%;"></div></div>
          <span style="font-size:11.6px; color:var(--muted);" id="riskSummary"></span>
        </div>
        <div class="conv-row" id="convRow"></div>
      </div>

      <div class="entity-banner" id="entityBanner">
        <span id="entityBannerText"></span>
        <div style="display:flex; gap:6px; align-items:center; flex-wrap:wrap;">
          <button type="button" class="btn" id="toggleArcBtn" style="padding:2px 9px; font-size:11.5px;">🕰️ 回溯近 7 天脉络 ▾</button>
          <button type="button" class="btn" id="clearEntityBtn" style="padding:2px 9px; font-size:11.5px;">✕ 退出追踪</button>
        </div>
      </div>
      <section class="arc-panel" id="entityArcPanel"></section>

      <section class="list" id="eventList"></section>
      <div class="load-more-wrap" id="loadMoreWrap"></div>
    </main>

    <aside class="side-col" id="sideCol">
      <section class="side-card digest-accent" id="digestPanel" style="display:none;">
        <div class="side-head">
          <span class="side-title" id="digestHeading">🧠 AI 主编 60 秒总览</span>
          <div style="display:flex; gap:5px; align-items:center;">
            <button class="act-btn" id="digestScopeBtn" style="display:none;">🌐 全局</button>
            <button class="act-btn" id="briefChatToggleBtn" title="就今日全站或当前频道直接向 AI 总编提问">💬 问总编</button>
            <button class="act-btn" id="playDigestBtn" title="语音朗读这段总览">🎧 朗读</button>
          </div>
        </div>
        <div class="digest-hl" id="digestTitle"></div>
        <p class="digest-p" id="digestBody"></p>
        <div class="theme-tags" id="digestThemes"></div>
        <div class="brief-chat-box" id="briefChatBox">
          <div style="font-size:11.8px; font-weight:800; color:var(--accent);" id="briefChatScopeLbl">💬 向 AI 总编追问当前全局脉络（实时流式推演）</div>
          <div class="ai-preset-row" style="margin-top:6px;">
            <button type="button" class="ai-preset-btn" data-brief-q="请提炼当前这批新闻背后最核心的 3 条主线和潜在联动影响。">🧭 3 大核心主线</button>
            <button type="button" class="ai-preset-btn" data-brief-q="综合今天这批新闻，目前市场偏利好和偏风险的领域分别集中在哪些方向？">⚖️ 多空机会与风险</button>
            <button type="button" class="ai-preset-btn" data-brief-q="作为投资者或行业从业者，基于今天的新闻接下来最该盯紧哪 3 件事？">🎯 后续观察清单</button>
          </div>
          <div class="ai-q-row">
            <input type="text" class="ai-q-input" id="briefAiInput" placeholder="问总编（如：今天AI芯片消息汇总？）" />
            <button type="button" class="btn accent" id="briefAiSendBtn" style="padding:5px 10px; font-size:12px;">问</button>
          </div>
          <div class="ai-answer-box" id="briefAiOut">
            <div class="ai-answer-hd">
              <span id="briefAiStatus">⚡ AI 总编串联推演中...</span>
              <button type="button" class="act-btn" id="briefAiCopyBtn" style="display:none;">📋 复制</button>
            </div>
            <div class="ai-answer-body" id="briefAiBody"></div>
          </div>
        </div>
      </section>

      <section class="side-card m-side-extra" id="radarPanel" style="display:none;">
        <div class="side-head">
          <span class="side-title" id="radarTitle">🔥 今日热词雷达</span>
          <span style="font-size:11px; color:var(--muted);">点击追踪脉络</span>
        </div>
        <div class="radar-wrap" id="radarWrap"></div>
      </section>

      <section class="side-card m-side-extra" id="top5Panel">
        <div class="side-head">
          <span class="side-title">📌 今日 5 大必看</span>
          <div style="display:flex; gap:5px; align-items:center;">
            <button type="button" class="act-btn" id="top5StatsBtn" title="生成我的 7 天信息提纯战绩卡">🏆 战绩</button>
            <button type="button" class="act-btn" id="copyTop5Btn">📤 复制</button>
          </div>
        </div>
        <div class="read-prog-wrap" id="top5ProgWrap">
          <div class="read-prog-meta" id="top5ProgText"><span>今日必读进度</span><span class="mono">0 / 5</span></div>
          <div class="read-prog-track"><div class="read-prog-fill" id="top5ProgFill"></div></div>
        </div>
        <ol class="top5-list" id="top5List"></ol>
      </section>

      <section class="side-card m-side-extra" id="calendarPanel" style="display:none;">
        <div class="side-head">
          <span class="side-title">📅 近期重磅催化日程</span>
          <span style="font-size:11px; color:var(--muted);">点击速读</span>
        </div>
        <div class="cal-list" id="calendarList"></div>
      </section>

      <section class="side-card m-side-extra" id="prefPanel">
        <div class="side-head">
          <span class="side-title">🎯 场景与关注偏好</span>
          <button class="act-btn" id="copyPrefLinkBtn" title="复制当前定制频道链接">🔗 分享</button>
        </div>
        <div class="preset-grid" id="presetGroup"></div>
        <button type="button" class="pref-expand-btn" id="prefCustomToggle">
          <span id="prefCustomLbl">⚙️ 定制主题、关注词与突发提醒</span>
          <span id="prefCustomArrow">▾</span>
        </button>
        <div class="pref-custom-body" id="prefCustomBody">
          <div style="display:flex; gap:5px; flex-wrap:wrap;" id="topicPrefGroup"></div>
          <input class="kw-input" id="customKwInput" type="text" placeholder="语法：英伟达(加权), +降息(必含), !NBA(屏蔽)" />
          <div style="display:flex; flex-direction:column; gap:6px; margin-top:8px;">
            <div style="display:flex; justify-content:space-between; align-items:center;">
              <label class="chk-pill"><input type="checkbox" id="onlyFavToggle" /> 仅看关注主题</label>
              <button class="act-btn" id="resetPrefBtn">↺ 重置</button>
            </div>
            <label class="chk-pill" title="页面常开时每 10 分钟静默检查，命中关注词即发桌面提醒">
              <input type="checkbox" id="notifyWatchToggle" /> 🔔 关注词突发桌面提醒
            </label>
          </div>
        </div>
      </section>

      <section class="side-card m-side-extra" id="subscribeSideCard">
        <div class="side-head">
          <span class="side-title">📬 每日 08:00 邮件晨报</span>
          <span id="subCountBadge" style="font-size:11px; color:var(--accent); font-weight:700;">免费订阅</span>
        </div>
        <div style="font-size:12px; color:var(--muted); line-height:1.5;">高信号双语精选 + 核心影响 + 重磅日程，每天早上准点送达邮箱。</div>
        <form class="sub-inline-form" id="sideSubForm">
          <input class="sub-inline-input" id="sideSubEmail" type="email" required placeholder="输入你的邮箱..." />
          <button type="submit" class="btn accent" id="sideSubBtn" style="padding:5px 11px; font-size:12px;">订阅</button>
        </form>
        <div id="sideSubMsg" style="font-size:11.4px; color:var(--accent); margin-top:5px;"></div>
        <div style="display:flex; justify-content:space-between; align-items:center; gap:6px; margin-top:7px; font-size:11.4px;">
          <a href="https://signal-brief-subscribe.signal-brief-ctang.workers.dev/preview" target="_blank" rel="noopener noreferrer" style="color:var(--muted); text-decoration:none;">👀 预览今日邮件 ↗</a>
          <button type="button" class="act-btn" id="openSubMoreBtn">✈️ TG / RSS / 定制</button>
        </div>
      </section>
    </aside>
  </div>
</div>

<!-- Slide-over Quick-Reader Drawer -->
<div class="drawer-mask" id="readerMask"></div>
<aside class="reader-panel" id="readerPanel" aria-label="文章速读抽屉">
  <div style="display:flex; justify-content:space-between; align-items:center; gap:8px; margin-bottom:12px;">
    <span style="font-size:12px; color:var(--muted); font-weight:700;">📖 零跳转速读 · J/K 切条 · S 收藏 · ⌘K 速搜 · Esc 关闭</span>
    <button class="btn" id="closeReaderBtn" style="padding:3px 9px; font-size:12px;">✕ 关闭</button>
  </div>
  <div id="readerContent"></div>
</aside>

<!-- Global Command Palette (⌘K / /) -->
<div class="cmd-mask" id="cmdModal">
  <div class="cmd-box" role="dialog" aria-label="全局命令与搜索面板">
    <div class="cmd-head">
      <span style="font-size:15px;">⌘</span>
      <input class="cmd-input" id="cmdInput" type="text" autocomplete="off" placeholder="搜索新闻、热词实体，或输入指令（电报 / 海报 / 朗读 / 金融 / 大字号）..." />
      <span class="kbd-hint mono" id="cmdEscBtn">Esc</span>
    </div>
    <div class="cmd-list" id="cmdResults"></div>
    <div class="cmd-foot">
      <span>↑↓ 选择 · Enter 执行 · Esc 关闭</span>
      <span class="mono">⌘K / Ctrl+K / /</span>
    </div>
  </div>
</div>

<!-- Floating Commute Audio Bar (Studio MP3 Anchor + Web Speech TTS) -->
<audio id="briefAudioEl" preload="none"></audio>
<div class="audio-bar" id="audioBar">
  <div class="audio-top-row">
    <button class="btn accent" id="audioPlayPauseBtn" style="padding:5px 11px;">⏸ 暂停</button>
    <button class="btn" id="audioPrevBtn" style="padding:5px 8px;" title="后退15秒 / 上一条">⏮</button>
    <button class="btn" id="audioNextBtn" style="padding:5px 8px;" title="前进15秒 / 下一条">⏭</button>
    <div class="audio-info">
      <div class="audio-track" id="audioTrackTitle">准备播报今日早报...</div>
      <div class="audio-sub" id="audioTrackSub">通勤语音播客</div>
    </div>
    <button class="btn" id="audioModeBtn" style="padding:4px 8px; font-size:11.2px; display:none;" title="切换真人主播 MP3 或逐条朗读">📋 逐条</button>
    <button class="btn mono" id="audioRateBtn" style="padding:4px 8px; font-size:11.5px;">1.15×</button>
    <button class="btn" id="audioCloseBtn" style="padding:4px 8px; font-size:11.5px;">✕</button>
  </div>
  <div class="audio-prog-row" id="audioProgRow">
    <span class="mono" id="audioCurTime">00:00</span>
    <input type="range" class="audio-seek" id="audioSeek" min="0" max="100" value="0" step="0.5" />
    <span class="mono" id="audioDurTime">00:00</span>
  </div>
</div>

<!-- Poster Modal (Supports 5-Story Brief Poster & Single-Story 3:4 Social Card) -->
<div class="modal-mask" id="posterModal">
  <div class="modal-box">
    <div style="display:flex; justify-content:space-between; align-items:center; gap:8px;">
      <strong style="font-size:14px;" id="posterModalTitle">🖼️ 今日早报长图海报（保存发微信群 / 朋友圈）</strong>
      <button class="btn" id="closePosterBtn" style="padding:3px 9px; font-size:12px;">✕</button>
    </div>
    <img class="poster-preview" id="posterImg" alt="信号早报海报" />
    <div style="display:flex; gap:8px; justify-content:flex-end; flex-wrap:wrap;">
      <button class="btn" id="posterThemeToggleBtn">🌓 深浅切换</button>
      <a class="btn accent" id="posterDownloadLink" download="signal-brief-poster.png">⬇️ 下载高清卡片</a>
    </div>
  </div>
</div>

<!-- Multi-Channel Subscription Hub Modal (Email D1+Resend / Telegram / RSS / Podcast / SEO Daily) -->
<div class="modal-mask" id="subModal">
  <div class="modal-box" style="width:min(540px, 100%);">
    <div style="display:flex; justify-content:space-between; align-items:center; gap:8px;">
      <strong style="font-size:15px;">📬 订阅信号早报 · 不错过全球一手高信号</strong>
      <button class="btn" id="closeSubBtn" style="padding:3px 9px; font-size:12px;">✕</button>
    </div>
    <div class="sub-hub-tabs">
      <button type="button" class="sub-tab-btn active" data-subtab="email">✉️ 每日 08:00 邮件晨报</button>
      <button type="button" class="sub-tab-btn" data-subtab="channels">✈️ TG / RSS / 播客 / 🔌 MCP</button>
    </div>
    <div id="subPaneEmail">
      <div style="font-size:12.6px; color:var(--muted); line-height:1.58;">
        每天早上 08:00 (GMT+8) 准点发送：行情脉冲 + 60 秒全局总览 + 高信号双语精选 + 近期催化日程，随时一键退订。
      </div>
      <div style="font-size:12px; font-weight:800; color:var(--text); margin-top:10px;">🎯 选择你希望重点接收的板块（不选则默认全 13 频道综合）：</div>
      <div class="sub-topic-grid" id="subTopicGrid"></div>
      <form id="modalSubForm" style="display:flex; gap:8px; flex-wrap:wrap; margin-top:10px;">
        <input class="sub-inline-input" id="modalSubEmail" type="email" required placeholder="输入接收晨报的邮箱（如 name@domain.com）" style="padding:9px 11px; font-size:13.5px;" />
        <button type="submit" class="btn accent" id="modalSubBtn" style="padding:9px 16px;">免费订阅</button>
      </form>
      <div id="modalSubMsg" style="font-size:12.4px; color:var(--accent); margin-top:8px; line-height:1.5;"></div>
      <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:8px; margin-top:10px; padding-top:10px; border-top:1px dashed var(--border); font-size:12px;">
        <a class="act-btn" style="text-decoration:none;" href="https://signal-brief-subscribe.signal-brief-ctang.workers.dev/preview" target="_blank" rel="noopener noreferrer">👀 实时预览今日邮件样式 ↗</a>
        <span style="color:var(--muted);">零广告 · 随时一键退订</span>
      </div>
    </div>
    <div id="subPaneChannels" style="display:none; flex-direction:column; gap:9px;">
      <div class="sub-ch-card" id="subTgCard"></div>
      <div class="sub-ch-card">
        <div>
          <strong style="font-size:13px;">📡 全站 / 极简精选 / 单频道 RSS</strong>
          <div style="font-size:11.6px; color:var(--muted);">支持 Folo、Inoreader、Reeder；「精选流」仅推多源共振与高信号精华。</div>
        </div>
        <div style="display:flex; gap:6px; flex-wrap:wrap;">
          <a class="btn accent" href="./rss-featured.xml" target="_blank" rel="noopener noreferrer" style="padding:5px 10px; font-size:12px;">⭐ 精选 RSS ↗</a>
          <a class="btn" href="./rss.xml" target="_blank" rel="noopener noreferrer" style="padding:5px 10px; font-size:12px;">全站 RSS ↗</a>
          <a class="btn" id="subModalCurRss" href="./rss.xml" target="_blank" rel="noopener noreferrer" style="padding:5px 10px; font-size:12px; display:none;">当前频道 RSS ↗</a>
        </div>
      </div>
      <div class="sub-ch-card">
        <div>
          <strong style="font-size:13px;">🎙️ 双人对话 AI 语音播客 (Podcast)</strong>
          <div style="font-size:11.6px; color:var(--muted);">女主播晓晴 × 男分析师林远每日对谈，支持 Apple Podcasts / 小宇宙添加订阅。</div>
        </div>
        <a class="btn" href="./podcast.xml" target="_blank" rel="noopener noreferrer" style="padding:5px 10px; font-size:12px;">podcast.xml ↗</a>
      </div>
      <div class="sub-ch-card">
        <div>
          <strong style="font-size:13px;">🔌 Remote MCP Server（AI Agent 直连）</strong>
          <div style="font-size:11.6px; color:var(--muted);">一键接入 Claude / Cursor / OpenClaw / Cherry Studio，实时调用 116 源高信号库与 7 天脉络。</div>
        </div>
        <div style="display:flex; gap:6px; flex-wrap:wrap;">
          <button type="button" class="btn accent" id="copyMcpCfgBtn" style="padding:5px 10px; font-size:12px;">📋 复制 MCP 配置</button>
          <a class="btn" href="https://signal-brief-mcp.signal-brief-ctang.workers.dev/" target="_blank" rel="noopener noreferrer" style="padding:5px 10px; font-size:12px;">文档 ↗</a>
        </div>
      </div>
      <div class="sub-ch-card">
        <div>
          <strong style="font-size:13px;">📚 每日静态日刊 & 每周精选周刊</strong>
          <div style="font-size:11.6px; color:var(--muted);">免 JS 极速归档、每周 Top 15 里程碑复盘与 13 领域专题页。</div>
        </div>
        <div style="display:flex; gap:6px; flex-wrap:wrap;">
          <a class="btn" href="./weekly/index.html" target="_blank" rel="noopener noreferrer" style="padding:5px 10px; font-size:12px;">📰 每周周刊 ↗</a>
          <a class="btn" href="./daily/index.html" target="_blank" rel="noopener noreferrer" style="padding:5px 10px; font-size:12px;">📅 每日归档 ↗</a>
        </div>
      </div>
    </div>
  </div>
</div>

<!-- Mobile Fixed Bottom Navigation -->
<nav class="mobile-nav" id="mobileNav">
  <button class="mnav-btn active" data-mnav="home"><span class="ico">📰</span>头条</button>
  <button class="mnav-btn" data-mnav="wire"><span class="ico">⚡</span>电报</button>
  <button class="mnav-btn" data-mnav="saved"><span class="ico">⭐</span>收藏</button>
  <button class="mnav-btn" data-mnav="prefs"><span class="ico">🎯</span>总览/偏好</button>
</nav>

<div class="toast" id="toast"></div>

<script id="brief-data" type="application/json">__SAFE_JSON__</script>
<script>
const IS_STANDALONE_APP = __STANDALONE_BOOL__;
let D = JSON.parse(document.getElementById("brief-data").textContent);
const BASE_DOC_TITLE = D.title || "信号早报";

const SORT_KEY = "daily_brief_sort_v2";
const PREF_KEY = "daily_brief_prefs_v1";
const TRANS_KEY = "daily_brief_trans_v1";
const VIEW_KEY = "daily_brief_view_v2";
const MKT_KEY = "daily_brief_mkt_scheme_v1";
const SAVED_KEY = "daily_brief_saved_v1";
const LAST_VISIT_KEY = "daily_brief_last_visit_v1";
const PAT_KEY = "daily_brief_gh_pat_v1";
const FONT_KEY = "daily_brief_font_v1";
const THEME_KEY = "daily_brief_theme_v1";
const ONBOARD_KEY = "daily_brief_onboarded_v1";
const TK_PAUSE_KEY = "daily_brief_tk_paused_v1";
const STATS_KEY = "daily_brief_stats_v1";
const SITE_BASE_URL = "__SITE_BASE_URL__";
const SITE_HOST = "__SITE_HOST__";
const TELEGRAM_CHANNEL_URL = "__TG_CHANNEL_URL__";
const AI_WORKER_URL = "https://signal-brief-ai.signal-brief-ctang.workers.dev/ask";
const SUBSCRIBE_API_BASE = "https://signal-brief-subscribe.signal-brief-ctang.workers.dev";
const archiveCache = {};
let entityArcOpen = false;
let aiAbortCtrl = null;
let briefAiAbortCtrl = null;
let subSelectedTopics = [];
let lastExcludedCount = 0;

let activeCat = "all";
let activeEntity = "";
let query = "";
let multiOnly = false;
let depthFilter = "all";
let timeWinHours = 0;
let onlyNew = false;
let hideRead = false;
let displayLimit = 30;
let focusedIdx = -1;
let currentVisible = [];
let posterLightMode = false;
let forceGlobalDigest = false;
let pendingUpdatePayload = null;
let lastSilentPollMs = Date.now();

let viewMode = ["card", "wire", "bento"].includes(localStorage.getItem(VIEW_KEY)) ? localStorage.getItem(VIEW_KEY) : "card";
let sortMode = localStorage.getItem(SORT_KEY)
  ? (localStorage.getItem(SORT_KEY) === "time" ? "time" : "signal")
  : (viewMode === "wire" ? "time" : "signal");
let transMode = ["bi", "zh", "orig"].includes(localStorage.getItem(TRANS_KEY)) ? localStorage.getItem(TRANS_KEY) : "bi";
let mktScheme = localStorage.getItem(MKT_KEY) === "intl" ? "intl" : "cn";
let fontSize = localStorage.getItem(FONT_KEY) === "lg" ? "lg" : "std";
let themeMode = ["dark", "sepia", "light"].includes(localStorage.getItem(THEME_KEY)) ? localStorage.getItem(THEME_KEY) : "dark";
let tickerPaused = localStorage.getItem(TK_PAUSE_KEY) === "1";
let lastTickerSig = "";
let srcLang = "all";

document.documentElement.setAttribute("data-theme", themeMode);
document.documentElement.setAttribute("data-mkt-scheme", mktScheme);
document.documentElement.setAttribute("data-font", fontSize);
const readIds = new Set(JSON.parse(localStorage.getItem("daily_brief_read_v1") || "[]"));
const prevVisitTs = Number(localStorage.getItem(LAST_VISIT_KEY) || "0");
localStorage.setItem(LAST_VISIT_KEY, String(Math.floor(Date.now() / 1000)));

function loadSavedMap() {
  try { const o = JSON.parse(localStorage.getItem(SAVED_KEY) || "{}"); return (o && typeof o === "object") ? o : {}; }
  catch (_) { return {}; }
}
let savedMap = loadSavedMap();
function saveSavedMap() { localStorage.setItem(SAVED_KEY, JSON.stringify(savedMap)); }
function isEventNew(ev) { return prevVisitTs > 0 && (ev.published_ts || 0) > prevVisitTs; }

const TOPIC_ORDER = [
  "finance", "ai_tech", "ev_auto", "dev_sec", "startup", "world",
  "science", "crypto", "cn", "gadgets", "gaming", "health", "sports",
];
const CAT_META = {
  all:     { label: "🔥 全部", short: "全部" },
  finance: { label: "📈 金融宏观", short: "金融" },
  ai_tech: { label: "🤖 AI科技", short: "AI科技" },
  ev_auto: { label: "🚗 新能源智驾", short: "智驾" },
  dev_sec: { label: "🛠️ 开发安全", short: "开发" },
  startup: { label: "🚀 创投出海", short: "创投" },
  world:   { label: "🌍 全球要闻", short: "国际" },
  science: { label: "🧬 科学医药", short: "科学" },
  crypto:  { label: "🪙 Web3加密", short: "Web3" },
  cn:      { label: "🇨🇳 中文商业", short: "中文" },
  gadgets: { label: "📱 数码效率", short: "数码" },
  gaming:  { label: "🎮 游戏影音", short: "游戏" },
  health:  { label: "🩺 健康长寿", short: "健康" },
  sports:  { label: "🏀 体育焦点", short: "体育" },
};
const PRESETS = [
  { id: "all",     label: "✨ 综合全景", topics: [], primaryChannel: "" },
  { id: "finance", label: "💼 金融投研", topics: ["finance", "world", "cn", "ev_auto"], primaryChannel: "finance" },
  { id: "ai",      label: "🤖 AI硬科技", topics: ["ai_tech", "dev_sec", "science"], primaryChannel: "ai_tech" },
  { id: "ev",      label: "🚗 新能源智驾", topics: ["ev_auto", "ai_tech", "cn"], primaryChannel: "ev_auto" },
  { id: "dev",     label: "🛠️ 开发安全", topics: ["dev_sec", "ai_tech", "gadgets"], primaryChannel: "dev_sec" },
  { id: "startup", label: "🚀 创投出海", topics: ["startup", "ai_tech", "cn"], primaryChannel: "startup" },
  { id: "crypto",  label: "🪙 Web3加密", topics: ["crypto", "finance", "dev_sec"], primaryChannel: "crypto" },
  { id: "gadgets", label: "📱 数码效率", topics: ["gadgets", "ai_tech", "gaming"], primaryChannel: "gadgets" },
  { id: "gaming",  label: "🎮 游戏影音", topics: ["gaming", "gadgets", "ai_tech"], primaryChannel: "gaming" },
  { id: "health",  label: "🩺 健康长寿", topics: ["health", "science"], primaryChannel: "health" },
  { id: "sports",  label: "🏀 体育焦点", topics: ["sports", "world"], primaryChannel: "sports" },
  { id: "cn",      label: "🇨🇳 中文焦点", topics: ["cn", "finance", "ev_auto", "ai_tech"], primaryChannel: "cn" },
];
const CHANNEL_PACKS = {
  all:  { label: "全开 13 频道", hidden: [] },
  pro:  { label: "职场投研精选", hidden: ["gaming", "sports", "gadgets"] },
  geek: { label: "极客开发包",   hidden: ["sports", "health", "world"] },
  life: { label: "生活破圈包",   hidden: ["crypto", "dev_sec", "startup"] },
};
const TICKER_ENTITY_MAP = {
  "^GSPC": "美股", "^IXIC": "美股",
  "^HSI": "中国市场", "000001.SS": "中国市场",
  "GC=F": "黄金", "BZ=F": "原油能源",
  "CNH=X": "美联储",
  "BTC-USD": "比特币", "ETH-USD": "以太坊",
};

const SYNONYM_GROUPS = [
  ["英伟达", "nvidia", "nvda"], ["黄仁勋", "jensen huang", "jensen"],
  ["美联储", "fed", "federal reserve", "fomc"], ["鲍威尔", "powell"],
  ["降息", "rate cut", "cut rates", "easing"], ["加息", "rate hike", "hike rates"],
  ["通胀", "inflation", "cpi", "pce"], ["美股", "wall street", "s&p", "nasdaq", "dow", "stocks"],
  ["中国市场", "a股", "港股", "恒生", "上证", "人民币", "china", "chinese"],
  ["黄金", "gold"], ["原油", "原油能源", "石油", "oil", "crude", "opec"],
  ["美元", "dollar", "usd"], ["美债", "国债", "收益率", "treasury", "bond", "yield"],
  ["财报", "业绩", "营收", "earnings", "revenue"], ["关税", "贸易战", "tariff", "tariffs"],
  ["比特币", "bitcoin", "btc"], ["以太坊", "ethereum", "eth"],
  ["加密货币", "加密", "crypto", "cryptocurrency"], ["稳定币", "stablecoin", "usdt", "usdc"],
  ["币安", "binance"], ["人工智能", "ai", "artificial intelligence"],
  ["大模型", "llm", "gpt"], ["智能体", "agent", "agents"],
  ["芯片", "半导体", "算力", "ai芯片", "chip", "chips", "semiconductor", "gpu"],
  ["苹果", "apple"], ["微软", "microsoft"], ["谷歌", "google", "alphabet", "gemini"],
  ["特斯拉", "tesla"], ["马斯克", "musk", "elon musk"], ["亚马逊", "amazon", "aws"],
  ["脸书", "meta", "zuckerberg"], ["特朗普", "川普", "trump"],
  ["量子", "量子计算", "quantum"], ["癌症", "抗癌", "cancer"],
  ["医药", "制药", "fda医药", "pharma", "biotech", "fda"], ["太空", "spacex太空", "space", "nasa", "spacex"],
  ["网络安全", "加密", "encryption", "cryptography", "hack", "漏洞", "zero-day", "cve", "ransomware"],
  ["比亚迪", "byd"], ["小米", "xiaomi"],
  ["自动驾驶", "智驾", "robotaxi", "waymo", "fsd", "self-driving", "autonomous"],
  ["机器人", "具身智能", "robot", "robotics", "humanoid"],
  ["开源", "open source", "github", "linux", "rust"],
  ["任天堂", "nintendo", "switch"], ["游戏", "gaming", "steam", "ps5", "xbox"],
  ["睡眠", "睡眠健康", "sleep", "抗衰", "长寿", "longevity", "营养", "nutrition"],
  ["体育", "nba", "英超", "欧冠", "football", "f1", "f1赛车", "formula 1"],
];

function expandTerm(rawTerm) {
  const t = String(rawTerm || "").trim().toLowerCase();
  if (!t) return [];
  const out = new Set([t]);
  for (const grp of SYNONYM_GROUPS) {
    if (grp.some(w => w === t || (t.length >= 2 && w.includes(t)) || (w.length >= 2 && t.includes(w)))) {
      for (const w of grp) out.add(w);
    }
  }
  return [...out];
}
function parseWatchRules(raw) {
  const tokens = String(raw || "").split(/[,，、;；\n]+/).map(s => s.trim().toLowerCase()).filter(Boolean).slice(0, 20);
  const boosts = [], musts = [], excludes = [];
  for (const tok of tokens) {
    if ((tok.startsWith("!") || tok.startsWith("！") || tok.startsWith("-")) && tok.length > 1) {
      excludes.push(tok.slice(1).trim());
    } else if ((tok.startsWith("+") || tok.startsWith("＋")) && tok.length > 1) {
      musts.push(tok.slice(1).trim());
    } else {
      boosts.push(tok);
    }
  }
  return { boosts: boosts.filter(Boolean), musts: musts.filter(Boolean), excludes: excludes.filter(Boolean) };
}
function parseCustomKws(raw) {
  const r = parseWatchRules(raw);
  return [...r.boosts, ...r.musts];
}
function getSpotlightTerms() {
  const rules = parseWatchRules(prefs.customKwRaw);
  const qToks = query.trim() ? query.trim().split(/\s+/).filter(Boolean) : [];
  const raw = [...rules.boosts, ...rules.musts, ...qToks].filter(t => t.length >= 2);
  const expanded = new Set();
  for (const t of raw.slice(0, 8)) {
    expanded.add(t);
    for (const syn of expandTerm(t).slice(0, 3)) if (syn.length >= 2) expanded.add(syn);
  }
  return [...expanded].sort((a, b) => b.length - a.length).slice(0, 14);
}
function hlText(rawText, terms) {
  const safe = esc(rawText);
  if (!terms || !terms.length) return safe;
  try {
    const pat = terms.map(t => esc(t).replace(/[.*+?^${}()|[\]\\]/g, "\\$&")).filter(Boolean).join("|");
    if (!pat) return safe;
    return safe.replace(new RegExp(`(${pat})`, "gi"), `<mark class="spot-hl">$1</mark>`);
  } catch (_) {
    return safe;
  }
}
function matchKeyword(textLower, kw) {
  if (/^[a-z0-9_.\-&+]+$/i.test(kw) && kw.length <= 4) {
    const escaped = kw.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
    return new RegExp(`(?<![a-z0-9])${escaped}(?![a-z0-9])`, "i").test(textLower);
  }
  return textLower.includes(kw);
}
function matchExpandedTerm(textLower, term) {
  return expandTerm(term).some(v => matchKeyword(textLower, v));
}

function loadPrefs() {
  try {
    const p = JSON.parse(localStorage.getItem(PREF_KEY) || "{}");
    return {
      favTopics: Array.isArray(p.favTopics) ? p.favTopics.filter(t => TOPIC_ORDER.includes(t)) : [],
      hiddenCats: Array.isArray(p.hiddenCats) ? p.hiddenCats.filter(t => TOPIC_ORDER.includes(t)) : [],
      onlyFav: !!p.onlyFav,
      customKwRaw: typeof p.customKwRaw === "string" ? p.customKwRaw : "",
      preset: typeof p.preset === "string" ? p.preset : "all",
      notifyWatch: !!p.notifyWatch,
    };
  } catch (_) { return { favTopics: [], hiddenCats: [], onlyFav: false, customKwRaw: "", preset: "all", notifyWatch: false }; }
}
let prefs = loadPrefs();
function savePrefs() { localStorage.setItem(PREF_KEY, JSON.stringify(prefs)); }

function esc(s) { return String(s ?? "").replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'})[c]); }
function toast(msg) {
  const el = document.getElementById("toast"); el.textContent = msg; el.classList.add("show");
  clearTimeout(window._tt); window._tt = setTimeout(() => el.classList.remove("show"), 2800);
}
function pad2(n) { return String(n).padStart(2, "0"); }
function fmtExactTime(ts) {
  if (!ts) return "";
  const d = new Date(ts * 1000);
  return `${pad2(d.getMonth() + 1)}-${pad2(d.getDate())} ${pad2(d.getHours())}:${pad2(d.getMinutes())}`;
}
function fmtHHMM(ts) {
  if (!ts) return "--:--";
  const d = new Date(ts * 1000);
  return `${pad2(d.getHours())}:${pad2(d.getMinutes())}`;
}
function fmtHourBucket(ts) {
  if (!ts) return "时间未知";
  const d = new Date(ts * 1000);
  const now = new Date();
  const isToday = d.getFullYear() === now.getFullYear() && d.getMonth() === now.getMonth() && d.getDate() === now.getDate();
  const prefix = isToday ? "今日" : `${pad2(d.getMonth() + 1)}-${pad2(d.getDate())}`;
  return `${prefix} ${pad2(d.getHours())}:00`;
}
function fmtRelTime(ts) {
  if (!ts) return "时间未知";
  const nowSec = Math.max(Date.now() / 1000, D.generated_ts || 0);
  const diff = Math.max(0, Math.floor(nowSec - ts));
  if (diff < 60) return "刚刚";
  if (diff < 3600) return `${Math.floor(diff / 60)} 分钟前`;
  if (diff < 86400) return `${Math.floor(diff / 3600)} 小时前`;
  return `${Math.floor(diff / 86400)} 天前`;
}

function syncFontBtn() {
  document.documentElement.setAttribute("data-font", fontSize);
  const btn = document.getElementById("fontSizeBtn");
  if (btn) btn.textContent = fontSize === "lg" ? "🔤 切换标准字号（当前：舒适大字）" : "🔤 切换大字号（当前：标准）";
}
function toggleFontSize() {
  fontSize = fontSize === "lg" ? "std" : "lg";
  localStorage.setItem(FONT_KEY, fontSize);
  syncFontBtn();
  toast(fontSize === "lg" ? "🔤 已切换至舒适大字号" : "🔤 已恢复标准字号");
}

function getEventDisplay(ev) {
  const hasZh = ev.lang === "en" && !!(ev.title_zh && ev.title_zh.trim());
  const hasSnipZh = ev.lang === "en" && !!(ev.snippet_zh && ev.snippet_zh.trim());
  if (transMode === "orig" || !hasZh) {
    return { primaryTitle: ev.title, subTitle: "", snippet: (transMode !== "orig" && hasSnipZh) ? ev.snippet_zh : ev.snippet };
  }
  if (transMode === "zh") {
    return { primaryTitle: ev.title_zh, subTitle: "", snippet: hasSnipZh ? ev.snippet_zh : ev.snippet };
  }
  return { primaryTitle: ev.title_zh, subTitle: ev.title, snippet: hasSnipZh ? ev.snippet_zh : ev.snippet };
}

function syncThemeBtn() {
  document.documentElement.setAttribute("data-theme", themeMode);
  const btn = document.getElementById("themeBtn");
  const lbl = themeMode === "dark" ? "暗夜" : (themeMode === "sepia" ? "纸感护眼" : "浅色");
  if (btn) btn.textContent = `🌓 切换主题（当前：${lbl}）`;
}
function cycleTheme() {
  const order = ["dark", "sepia", "light"];
  themeMode = order[(order.indexOf(themeMode) + 1) % order.length];
  localStorage.setItem(THEME_KEY, themeMode);
  syncThemeBtn();
  const names = { dark: "🌙 已切换深空暗夜主题", sepia: "📜 已切换纸感护眼暖色调", light: "☀️ 已切换极简浅色主题" };
  toast(names[themeMode]);
}

const SOURCE_BRANDS = {
  "WSJ Markets": ["WSJ", "#b45309"], "CNBC Top News": ["CNBC", "#0369a1"], "CNBC Markets": ["CNBC", "#0284c7"],
  "CNBC Tech": ["CNBC", "#0284c7"], "BBC World": ["BBC", "#b91c1c"], "BBC中文": ["BBC", "#b91c1c"],
  "BBC Health": ["BBC", "#be123c"], "BBC Sport": ["BBC", "#ca8a04"], "BBC Football": ["BBC", "#ca8a04"],
  "NYT World": ["NYT", "#334155"], "纽约时报中文": ["NYT", "#334155"], "NYT Health": ["NYT", "#334155"],
  "FT中文网": ["FT", "#9a3412"], "Federal Reserve Press": ["FED", "#1e3a8a"],
  "华尔街见闻": ["华", "#1d4ed8"], "IT之家": ["IT", "#dc2626"], "量子位": ["量", "#7c3aed"],
  "The Block": ["TB", "#4338ca"], "PANews 中文": ["PA", "#0d9488"], "深潮 TechFlow": ["潮", "#0f766e"],
  "Hacker News Frontpage": ["HN", "#ea580c"], "TechCrunch AI": ["TC", "#15803d"], "OpenAI News": ["AI", "#0f766e"],
  "The Verge AI": ["VG", "#be185d"], "The Verge Tech": ["VG", "#be185d"], "MIT Tech Review": ["MIT", "#991b1b"],
  "IGN All": ["IGN", "#dc2626"], "游研社": ["游", "#059669"], "机核 GCORES": ["机", "#d97706"],
  "巴哈姆特 GNN": ["巴", "#0284c7"], "Autosport F1": ["F1", "#dc2626"], "Yahoo Sports": ["YS", "#6d28d9"],
  "Electrek": ["EV", "#16a34a"], "CarNewsChina": ["车", "#0284c7"], "BleepingComputer": ["BC", "#1e40af"],
  "GitHub Blog": ["GH", "#334155"], "GitHub Trending": ["GH", "#0f172a"], "HuggingFace Daily Papers": ["HF", "#d97706"], "OSCHINA 开源中国": ["OS", "#15803d"], "白鲸出海": ["鲸", "#0369a1"],
  "Product Hunt": ["PH", "#ea580c"], "9to5Mac": ["Mac", "#334155"], "少数派 (sspai)": ["少", "#dc2626"],
  "爱范儿 (ifanr)": ["范", "#0f172a"], "钛媒体": ["钛", "#1d4ed8"], "英为财情中文": ["英", "#0369a1"],
  "中新网财经": ["中", "#b91c1c"], "德国之声中文 DW": ["DW", "#0369a1"], "法广中文 RFI": ["RFI", "#dc2626"],
};
const CAT_BADGE_COLORS = {
  finance: "#0284c7", ai_tech: "#7c3aed", ev_auto: "#16a34a", dev_sec: "#1e40af",
  startup: "#ea580c", world: "#b91c1c", science: "#0d9488", crypto: "#d97706",
  cn: "#be123c", gadgets: "#475569", gaming: "#9333ea", health: "#059669", sports: "#ca8a04",
};
function sourceBadge(src, cat) {
  const hit = SOURCE_BRANDS[src];
  if (hit) return `<span class="src-badge mono" style="background:${hit[1]};">${esc(hit[0])}</span>`;
  const ch = Array.from(String(src || "N").trim())[0] || "N";
  const col = CAT_BADGE_COLORS[cat] || "#334155";
  return `<span class="src-badge" style="background:${col};">${esc(ch.toUpperCase())}</span>`;
}

function computeSignal(ev, customKws) {
  const nowSec = Math.max(Date.now() / 1000, D.generated_ts || 0);
  const ageH = ev.published_ts > 0 ? Math.max(0, (nowSec - ev.published_ts) / 3600) : 12;
  // Breaking freshness boost: stories < 2h get up to +35% lift so breaking news surfaces cleanly in ✨精选
  const breakingBoost = ageH < 2 ? (1.0 + 0.35 * (1.0 - ageH / 2.0)) : 1.0;
  const freshFactor = (0.65 + 0.35 / (1.0 + ageH / 24.0)) * breakingBoost;
  const resonance = ev.resonance || 1.0;
  const avgWeight = ev.avg_weight || 1.0;
  const baseKwFactor = 1.0 + Math.min(0.6, (ev.base_kw_hits || 0) * 0.12);

  const evTopics = (ev.topics && ev.topics.length) ? ev.topics : [ev.category];
  let topicFactor = 1.0, topicMatchType = "none";
  if (prefs.favTopics.length > 0) {
    if (prefs.favTopics.includes(ev.category)) { topicFactor = 2.20; topicMatchType = "primary"; }
    else if (evTopics.some(t => prefs.favTopics.includes(t))) { topicFactor = 1.60; topicMatchType = "cross"; }
    else { topicFactor = 0.40; }
  }
  const matchedKws = [];
  if (customKws.length > 0) {
    const hay = `${ev.title} ${ev.title_zh || ""} ${ev.snippet} ${ev.snippet_zh || ""}`.toLowerCase();
    for (const kw of customKws) if (matchExpandedTerm(hay, kw)) matchedKws.push(kw);
  }
  const userKwFactor = 1.0 + Math.min(2.0, matchedKws.length * 0.80);
  const seenFactor = (ev.seen_before && (ev.unique_sources || 1) < 3) ? 0.45 : 1.0;
  const score = resonance * avgWeight * baseKwFactor * topicFactor * userKwFactor * freshFactor * seenFactor;
  const parts = [`共振 ${resonance.toFixed(2)}`, `权威 ${avgWeight.toFixed(2)}`, `词权 ${baseKwFactor.toFixed(2)}`];
  if (prefs.favTopics.length > 0) parts.push(`主题 ${topicFactor.toFixed(2)}`);
  if (matchedKws.length > 0) parts.push(`关注词 ${userKwFactor.toFixed(2)}`);
  parts.push(`新鲜 ${freshFactor.toFixed(2)}`);
  return {
    score, topicMatchType, matchedKws,
    breakdown: `推荐分 ${score.toFixed(1)} = ${parts.join(" × ")}`,
    isPrefHit: topicMatchType !== "none" || matchedKws.length > 0,
  };
}

function getVisibleEvents(overrideSort = null, ignoreEntity = false) {
  const q = query.trim().toLowerCase();
  const qTokens = q ? q.split(/\s+/).filter(Boolean) : [];
  const rules = parseWatchRules(prefs.customKwRaw);
  const customKws = [...rules.boosts, ...rules.musts];
  const nowSec = Math.max(Date.now() / 1000, D.generated_ts || 0);
  const pool = activeCat === "saved" ? Object.values(savedMap) : D.events;
  const scored = [];
  let mutedCnt = 0;
  for (const ev of pool) {
    if (activeCat === "all" && (prefs.hiddenCats || []).includes(ev.category)) continue;
    if (activeCat !== "all" && activeCat !== "saved" && ev.category !== activeCat) continue;
    if (srcLang !== "all" && (ev.lang || "en") !== srcLang) continue;
    if (depthFilter !== "all" && (ev.content_type || "flash") !== depthFilter) continue;
    if (multiOnly && (ev.count || 1) < 2) continue;
    if (hideRead && readIds.has(ev.id)) continue;
    if (onlyNew && activeCat !== "saved" && !isEventNew(ev)) continue;
    if (timeWinHours > 0 && activeCat !== "saved") {
      const ts = ev.published_ts || 0;
      if (!ts || (nowSec - ts) > timeWinHours * 3600) continue;
    }
    const fullHay = (rules.excludes.length || rules.musts.length || qTokens.length)
      ? `${ev.title} ${ev.title_zh || ""} ${ev.snippet} ${ev.snippet_zh || ""} ${ev.impact_zh || ""} ${(ev.sources || []).join(" ")} ${(ev.entities || []).join(" ")}`.toLowerCase()
      : "";
    if (activeCat !== "saved" && rules.excludes.length && rules.excludes.some(ex => matchExpandedTerm(fullHay, ex))) {
      mutedCnt++;
      continue;
    }
    if (activeCat !== "saved" && rules.musts.length && !rules.musts.every(ms => matchExpandedTerm(fullHay, ms))) {
      continue;
    }
    if (!ignoreEntity && activeEntity) {
      const ents = ev.entities || [];
      const hay = `${ev.title} ${ev.title_zh || ""} ${ev.snippet_zh || ""}`.toLowerCase();
      if (!ents.includes(activeEntity) && !matchExpandedTerm(hay, activeEntity)) continue;
    }
    const sig = computeSignal(ev, customKws);
    if (activeCat !== "saved" && !activeEntity && prefs.onlyFav && prefs.favTopics.length > 0 && !sig.isPrefHit) continue;
    if (qTokens.length && !qTokens.every(tok => matchExpandedTerm(fullHay, tok))) continue;
    scored.push({ ev, sig });
  }
  if (!ignoreEntity) lastExcludedCount = mutedCnt;
  const mode = overrideSort || sortMode;
  scored.sort((a, b) => {
    if (mode === "time") {
      const ta = a.ev.published_ts || 0, tb = b.ev.published_ts || 0;
      if (tb !== ta) return tb - ta;
      return b.sig.score - a.sig.score;
    }
    if (Math.abs(b.sig.score - a.sig.score) > 1e-6) return b.sig.score - a.sig.score;
    return (b.ev.published_ts || 0) - (a.ev.published_ts || 0);
  });
  return scored;
}

function syncTickerState() {
  document.querySelectorAll("#tickerInner [data-tk-ent]").forEach(btn => {
    const ent = btn.dataset.tkEnt || "";
    btn.classList.toggle("active", !!(ent && activeEntity === ent));
  });
  const track = document.getElementById("tickerTrack");
  const vp = document.getElementById("tickerViewport");
  const pauseBtn = document.getElementById("tkPauseBtn");
  const schemeBtn = document.getElementById("mktSchemeBtn");
  if (track) track.classList.toggle("paused", tickerPaused);
  if (vp) vp.classList.toggle("manual-scroll", tickerPaused);
  if (pauseBtn) {
    pauseBtn.textContent = tickerPaused ? "▶ 滚动" : "⏸";
    pauseBtn.title = tickerPaused ? "恢复行情条自动滚动" : "暂停行情条滚动（悬停也会自动暂停）";
  }
  if (schemeBtn) schemeBtn.textContent = mktScheme === "cn" ? "红涨绿跌" : "绿涨红跌";
}

function renderTicker() {
  const mkt = D.market_ticker || [];
  const wrap = document.getElementById("tickerWrap");
  if (!mkt.length) { wrap.style.display = "none"; lastTickerSig = ""; return; }
  wrap.style.display = "block";
  const sig = JSON.stringify(mkt);
  if (sig === lastTickerSig && document.getElementById("tickerTrack")) {
    syncTickerState();
    return;
  }
  lastTickerSig = sig;
  const items = mkt.map(m => {
    const dir = m.pct >= 0 ? "up" : "down";
    const arrow = m.pct >= 0 ? "▲" : "▼";
    const px = Number(m.price).toLocaleString("en-US", { minimumFractionDigits: m.decimals || 0, maximumFractionDigits: m.decimals || 2 });
    const ent = TICKER_ENTITY_MAP[m.symbol] || "";
    const isAct = ent && activeEntity === ent;
    return `<button type="button" class="tk-item ${isAct ? "active" : ""}" data-tk-ent="${esc(ent)}" title="${ent ? `点击追踪「#${esc(ent)}」相关新闻（悬停自动暂停）` : esc(m.label)}"><span class="tk-lbl">${esc(m.label)}</span><span class="tk-px mono">${px}</span><span class="tk-pct mono ${dir}">${arrow}${Math.abs(m.pct).toFixed(2)}%</span></button>`;
  }).join("");
  document.getElementById("tickerInner").innerHTML = `
    <div class="tk-viewport ${tickerPaused ? "manual-scroll" : ""}" id="tickerViewport">
      <div class="tk-track ${tickerPaused ? "paused" : ""}" id="tickerTrack">
        <div class="tk-group">${items}</div>
        <div class="tk-group tk-group-dup" aria-hidden="true">${items}</div>
      </div>
    </div>
    <div class="tk-actions">
      <button type="button" class="tk-scheme-btn" id="tkPauseBtn" title="暂停/恢复滚动">${tickerPaused ? "▶ 滚动" : "⏸"}</button>
      <button type="button" class="tk-scheme-btn" id="mktSchemeBtn" title="切换涨跌色系">${mktScheme === "cn" ? "红涨绿跌" : "绿涨红跌"}</button>
    </div>
  `;
  document.querySelectorAll("#tickerInner [data-tk-ent]").forEach(btn => {
    btn.addEventListener("click", () => {
      const ent = btn.dataset.tkEnt;
      if (ent) {
        toggleEntity(ent);
        if (activeEntity === ent) toast(`📈 已联动追踪「#${ent}」相关新闻`);
      }
    });
  });
  document.getElementById("tkPauseBtn").addEventListener("click", () => {
    tickerPaused = !tickerPaused;
    localStorage.setItem(TK_PAUSE_KEY, tickerPaused ? "1" : "0");
    syncTickerState();
  });
  document.getElementById("mktSchemeBtn").addEventListener("click", () => {
    mktScheme = mktScheme === "cn" ? "intl" : "cn";
    localStorage.setItem(MKT_KEY, mktScheme);
    document.documentElement.setAttribute("data-mkt-scheme", mktScheme);
    syncTickerState();
  });
}

function getActiveDigest() {
  const dig = D.daily_digest || {};
  const chs = dig.channels || {};
  let chId = "";
  if (!forceGlobalDigest) {
    if (activeCat !== "all" && activeCat !== "saved" && chs[activeCat]) {
      chId = activeCat;
    } else if (activeCat === "all") {
      const curP = PRESETS.find(p => p.id === prefs.preset);
      if (curP && curP.primaryChannel && chs[curP.primaryChannel]) chId = curP.primaryChannel;
    }
  }
  if (chId && chs[chId]) {
    const meta = CAT_META[chId] || { label: chId, short: chId };
    return {
      isChannel: true,
      heading: `🧠 AI 频道精要 · ${meta.short}`,
      headline: `${meta.label} 今日核心脉络`,
      summary: chs[chId],
      themes: [],
    };
  }
  return {
    isChannel: false,
    heading: "🧠 AI 主编 60 秒总览",
    headline: dig.headline || "今日全球主线",
    summary: dig.summary || "",
    themes: dig.themes || [],
  };
}

function renderDigest() {
  const dPanel = document.getElementById("digestPanel");
  const cur = getActiveDigest();
  if (!cur.summary) { dPanel.style.display = "none"; return; }
  dPanel.style.display = "block";
  document.getElementById("digestHeading").textContent = cur.heading;
  document.getElementById("digestTitle").textContent = cur.headline;
  document.getElementById("digestBody").textContent = cur.summary;
  document.getElementById("digestThemes").innerHTML = (cur.themes || []).map(t => `<span class="tag-chip purple"># ${esc(t)}</span>`).join("");
  const scopeBtn = document.getElementById("digestScopeBtn");
  const dig = D.daily_digest || {};
  const hasChCtx = (activeCat !== "all" && activeCat !== "saved" && dig.channels && dig.channels[activeCat])
    || (activeCat === "all" && PRESETS.some(p => p.id === prefs.preset && p.primaryChannel && dig.channels && dig.channels[p.primaryChannel]));
  if (cur.isChannel) {
    scopeBtn.style.display = "inline-flex";
    scopeBtn.textContent = "🌐 看全局";
  } else if (hasChCtx && forceGlobalDigest) {
    scopeBtn.style.display = "inline-flex";
    scopeBtn.textContent = "📌 本频道";
  } else {
    scopeBtn.style.display = "none";
  }
}

function renderHeader() {
  document.getElementById("pageTitle").textContent = D.title || "信号早报";
  const newCnt = D.events.filter(isEventNew).length;
  document.getElementById("pageSub").innerHTML = `
    <span class="mono">${esc(D.generated_at)} (GMT+8)</span>
    <span>·</span>
    <button type="button" class="meta-btn" id="healthTogglePill">${D.feeds_ok}/${D.feeds_total} 源在线 ▾</button>
    ${prevVisitTs > 0 && newCnt > 0 ? `<span class="ev-new-dot">🆕 +${newCnt} 新</span>` : `<span>· 每30分准点更新</span>`}
  `;
  document.getElementById("healthTogglePill").addEventListener("click", () => document.getElementById("healthPanel").classList.toggle("open"));

  const fs = D.feed_status || [];
  const cached = fs.filter(x => x.cached).length;
  const failed = fs.filter(x => !x.ok).length;
  const cnOk = fs.filter(x => x.ok && x.lang === "zh").length;
  const enOk = fs.filter(x => x.ok && x.lang !== "zh").length;
  document.getElementById("healthTitle").textContent = `📡 订阅源实时状态（${D.feeds_ok}/${D.feeds_total} 可用 · 🇨🇳 ${cnOk} 中文源 + 🌐 ${enOk} 英文源${cached ? ` · ${cached} 兜底` : ""}${failed ? ` · ${failed} 异常` : ""}）`;
  document.getElementById("healthGrid").innerHTML = fs.map(x => `
    <div class="health-item ${x.ok ? "" : "bad"}">
      <span style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">${x.cached ? "🟡" : (x.ok ? "🟢" : "🔴")} ${x.lang === "zh" ? "🇨🇳" : "🌐"} ${esc(x.name)}</span>
      <span class="mono" style="color:var(--muted);">${x.cached ? `兜底${x.count}` : (x.ok ? `${x.count}条` : esc(x.err || "超时"))}</span>
    </div>
  `).join("");

  const st = D.stats || {};
  document.getElementById("kpiGrid").innerHTML = `
    <div class="kpi"><div class="kpi-lbl">原始抓取 Raw</div><div class="kpi-val mono">${st.raw_fetched || 0}</div><div class="kpi-sub">跨 ${D.feeds_ok} 个中英文实时源</div></div>
    <div class="kpi"><div class="kpi-lbl">刊出报道 Published</div><div class="kpi-val mono" style="color:var(--amber);">${st.published_reports ?? "—"}</div><div class="kpi-sub">未入选 ${st.unpublished_reports ?? "—"} · 合并展示 ${st.duplicates_collapsed || 0}</div></div>
    <div class="kpi"><div class="kpi-lbl">独立事件 Unique</div><div class="kpi-val mono" style="color:var(--green);">${st.unique_events || 0}</div><div class="kpi-sub">多家媒体 ${st.multi_source_events || 0} 组 · 去重 ${(D.dedup_ms || 0).toFixed(0)}ms</div></div>
    <div class="kpi"><div class="kpi-lbl">智能编译缓存效率</div><div class="kpi-val mono" style="color:var(--accent);">${D.cache_hits || 0} / ${(D.cache_hits || 0) + (D.llm_translated || 0)}</div><div class="kpi-sub">本轮仅新译 ${D.llm_translated || 0} 条</div></div>
  `;

  const dates = D.archive_dates || [];
  const slot = document.getElementById("dateMenuSlot");
  const sel = document.getElementById("dateSelect");
  if (IS_STANDALONE_APP && dates.length > 1) {
    slot.style.display = "block";
    const cur = D.date || dates[0];
    sel.innerHTML = dates.map((dt, i) => `<option value="${esc(dt)}" ${dt === cur ? "selected" : ""}>${i === 0 ? `📅 今日 (${dt})` : `📅 ${dt} 归档`}</option>`).join("");
  } else {
    slot.style.display = "none";
  }

  renderDigest();
  renderRadar();
  renderCalendar();
  renderRiskPulse();
}

function renderRiskPulse() {
  const bar = document.getElementById("riskPulseBar");
  if (!bar) return;
  const rp = D.risk_pulse;
  if (!rp || typeof rp.score !== "number") { bar.classList.remove("show"); return; }
  bar.classList.add("show");
  const pill = document.getElementById("riskPill");
  pill.className = `risk-pill ${rp.level || "neutral"}`;
  pill.textContent = `${rp.emoji || "🟡"} 全球风险温度：${rp.label || "中性"} ${rp.score}/100`;
  const needle = document.getElementById("riskNeedle");
  if (needle) needle.style.left = `${Math.max(4, Math.min(96, rp.score))}%`;
  const sumEl = document.getElementById("riskSummary");
  if (sumEl) sumEl.textContent = rp.summary || "";
  const convRow = document.getElementById("convRow");
  const convs = Array.isArray(rp.convergence) ? rp.convergence : [];
  if (convRow) {
    convRow.innerHTML = convs.length
      ? `<span style="font-size:11px;color:var(--muted);font-weight:700;">⚡ 跨领域共振：</span>` + convs.slice(0, 3).map(c =>
          `<button type="button" class="conv-pill" data-conv-ent="${esc(c.entity)}" title="跨 ${(c.cat_labels || []).join(" × ")} 共 ${c.count} 篇报道">#${esc(c.entity)} <span style="opacity:0.75;font-size:10.4px;">${esc((c.cat_labels || []).slice(0, 2).join("×"))}</span></button>`
        ).join("")
      : "";
    convRow.querySelectorAll("[data-conv-ent]").forEach(b => b.addEventListener("click", () => toggleEntity(b.dataset.convEnt)));
  }
}

function renderCalendar() {
  const panel = document.getElementById("calendarPanel");
  const listEl = document.getElementById("calendarList");
  if (!panel || !listEl) return;
  const items = Array.isArray(D.upcoming_calendar) ? D.upcoming_calendar : [];
  if (!items.length) { panel.style.display = "none"; return; }
  panel.style.display = "block";
  listEl.innerHTML = items.slice(0, 6).map((it, idx) => `
    <div class="cal-item ${it.importance === "high" ? "high" : ""}" data-cal-idx="${idx}">
      <div class="cal-date mono">${esc(it.date || "近期")}</div>
      <div style="min-width:0;flex:1;">
        <div class="cal-title"><span class="cal-tag">${esc(it.tag || "焦点")}</span>${esc(it.title || "")}</div>
        ${it.impact ? `<div class="cal-imp">${esc(it.impact)}</div>` : ""}
      </div>
    </div>
  `).join("");
  listEl.querySelectorAll("[data-cal-idx]").forEach(el => {
    el.addEventListener("click", () => {
      const it = items[Number(el.dataset.calIdx)];
      if (!it) return;
      if (it.event_id && findEventById(it.event_id)) { openReaderById(it.event_id); return; }
      const kw = String(it.title || "").slice(0, 8);
      if (kw) {
        query = kw;
        document.getElementById("searchBox").value = kw;
        renderList(true);
        toast(`🔍 已为您检索「${kw}」相关快讯`);
      }
    });
  });
}

function renderRadar() {
  const rPanel = document.getElementById("radarPanel");
  const titleEl = document.getElementById("radarTitle");
  let radar = [];
  if (activeCat !== "all" && activeCat !== "saved" && CAT_META[activeCat]) {
    const map = {};
    for (const ev of D.events) {
      if (ev.category !== activeCat) continue;
      for (const ent of (ev.entities || [])) {
        if (!map[ent]) map[ent] = { name: ent, count: 0, score: 0, bullish: 0, bearish: 0, risk: 0 };
        map[ent].count++;
        map[ent].score += Number(ev.signal_score || 1);
        if (ev.sentiment === "bullish" || ev.sentiment === "bearish" || ev.sentiment === "risk") map[ent][ev.sentiment]++;
      }
    }
    const chRadar = Object.values(map).sort((a, b) => (b.count - a.count) || (b.score - a.score)).slice(0, 10);
    if (chRadar.length >= 2) {
      radar = chRadar;
      if (titleEl) titleEl.textContent = `🔥 ${CAT_META[activeCat].short}热词雷达`;
    } else {
      radar = D.hot_entities || [];
      if (titleEl) titleEl.textContent = "🔥 今日热词雷达";
    }
  } else {
    radar = D.hot_entities || [];
    if (titleEl) titleEl.textContent = "🔥 今日热词雷达";
  }
  if (radar.length) {
    rPanel.style.display = "block";
    document.getElementById("radarWrap").innerHTML = radar.map(r => {
      const dom = r.risk >= Math.max(r.bullish, r.bearish) && r.risk > 0 ? "risk"
        : (r.bullish > r.bearish ? "bullish" : (r.bearish > r.bullish ? "bearish" : "neutral"));
      return `<button type="button" class="radar-pill ${activeEntity === r.name ? "active" : ""}" data-ent="${esc(r.name)}"><span class="sdot ${dom}"></span>${esc(r.name)}<span class="radar-cnt">${r.count}</span>${(r.delta || 0) >= 2 ? `<span class="radar-delta mono">↑+${r.delta}</span>` : ""}</button>`;
    }).join("");
    document.querySelectorAll("#radarWrap [data-ent]").forEach(b => b.addEventListener("click", () => toggleEntity(b.dataset.ent)));
  } else { rPanel.style.display = "none"; }
}

function closeEntityArc() {
  entityArcOpen = false;
  const panel = document.getElementById("entityArcPanel");
  const btn = document.getElementById("toggleArcBtn");
  if (panel) panel.classList.remove("open");
  if (btn) btn.textContent = "🕰️ 回溯近 7 天脉络 ▾";
}
async function toggleEntityArc() {
  if (!activeEntity) return;
  const panel = document.getElementById("entityArcPanel");
  const btn = document.getElementById("toggleArcBtn");
  if (!panel || !btn) return;
  if (entityArcOpen) { closeEntityArc(); return; }
  entityArcOpen = true;
  panel.classList.add("open");
  btn.textContent = "🕰️ 收起 7 天脉络 ▴";
  const ent = activeEntity;
  const curDate = D.date || new Date().toISOString().slice(0, 10);
  archiveCache[curDate] = D.events || [];
  const dates = (Array.isArray(D.archive_dates) && D.archive_dates.length ? D.archive_dates : [curDate]).slice(0, 7);
  if (!dates.includes(curDate)) dates.unshift(curDate);

  const toFetch = dates.filter(dt => dt !== curDate && !archiveCache[dt]);
  if (toFetch.length && IS_STANDALONE_APP && location.protocol.startsWith("http")) {
    panel.innerHTML = `<div style="font-size:12.4px;color:var(--muted);">⏳ 正在跨 ${dates.length} 天归档回溯「#${esc(ent)}」演进脉络...</div>`;
    await Promise.allSettled(toFetch.map(async dt => {
      try {
        const r = await fetch(`./data/archive/${encodeURIComponent(dt)}.json`);
        if (r.ok) {
          const j = await r.json();
          if (j && Array.isArray(j.events)) archiveCache[dt] = j.events;
        }
      } catch (_) {}
    }));
  }
  if (!entityArcOpen || activeEntity !== ent) return;

  const dayGroups = [];
  let totalHits = 0;
  const sortedDates = [...new Set(dates)].sort(); // chronological oldest -> newest
  for (const dt of sortedDates) {
    const evs = archiveCache[dt] || [];
    const hits = evs.filter(ev => {
      const ents = ev.entities || [];
      if (ents.includes(ent)) return true;
      const hay = `${ev.title} ${ev.title_zh || ""} ${ev.snippet_zh || ""}`.toLowerCase();
      return matchExpandedTerm(hay, ent);
    }).sort((a, b) => (a.published_ts || 0) - (b.published_ts || 0));
    if (hits.length) {
      totalHits += hits.length;
      dayGroups.push({ date: dt, items: hits.slice(0, 6) });
    }
  }

  if (!dayGroups.length) {
    panel.innerHTML = `<div style="font-size:12.4px;color:var(--muted);">近 7 天归档中暂未检索到「#${esc(ent)}」的跨日演进记录。</div>`;
    return;
  }
  const spanNote = sortedDates.length <= 1
    ? "（已展示今日演进，系统每日零点自动累积至 7 天连续剧时间轴）"
    : `（跨越 ${dayGroups.length} 个交易/新闻日 · 共 ${totalHits} 篇报道 · 从最早 → 最新）`;
  panel.innerHTML = `
    <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;">
      <strong style="font-size:13px;color:var(--text);">🕰️ 「#${esc(ent)}」7 天话题连续剧时间轴</strong>
      <span style="font-size:11.2px;color:var(--muted);">${esc(spanNote)}</span>
    </div>
    ${dayGroups.map(g => `
      <div class="arc-day-grp">
        <div class="arc-day-hd mono">📅 ${esc(g.date)}${g.date === curDate ? " · 今日" : ""} <span style="color:var(--muted);font-weight:600;">(${g.items.length} 条)</span></div>
        <ol class="arc-list">
          ${g.items.map(ev => {
            const disp = getEventDisplay(ev);
            return `<li class="arc-item ${ev.sentiment || "neutral"}"><span class="mono" style="font-size:11px;color:var(--muted);margin-right:6px;">${fmtHHMM(ev.published_ts)}</span><a class="arc-a" data-arc-open="${esc(ev.id)}">${esc(disp.primaryTitle)}</a> <span style="font-size:11px;color:var(--muted);">· ${esc(ev.source)}</span></li>`;
          }).join("")}
        </ol>
      </div>
    `).join("")}
  `;
  panel.querySelectorAll("[data-arc-open]").forEach(a => a.addEventListener("click", () => openReaderById(a.dataset.arcOpen)));
}

function toggleEntity(name) {
  closeEntityArc();
  activeEntity = activeEntity === name ? "" : name;
  renderTicker();
  renderHeader();
  renderList(true);
}

function renderTop5() {
  const top5 = getVisibleEvents("signal", true).slice(0, 5);
  const doneCnt = top5.filter(({ ev }) => readIds.has(ev.id)).length;
  const totalCnt = top5.length || 5;
  const progTxt = document.getElementById("top5ProgText");
  const progFill = document.getElementById("top5ProgFill");
  if (progTxt && progFill) {
    const allDone = top5.length > 0 && doneCnt >= top5.length;
    progTxt.className = `read-prog-meta ${allDone ? "done" : ""}`;
    progTxt.innerHTML = allDone
      ? `<span>🎉 今日核心信号已全部掌握！</span><span class="mono">${doneCnt} / ${totalCnt}</span>`
      : `<span>今日 3 分钟必读进度</span><span class="mono">${doneCnt} / ${totalCnt}</span>`;
    progFill.style.width = `${Math.round((doneCnt / Math.max(1, totalCnt)) * 100)}%`;
  }
  document.getElementById("top5List").innerHTML = top5.map(({ ev }, idx) => {
    const disp = getEventDisplay(ev);
    const meta = CAT_META[ev.category] || { short: ev.category };
    const isDone = readIds.has(ev.id);
    return `
      <li class="top5-item ${isDone ? "done" : ""}">
        <span class="top5-num mono">${isDone ? "✓" : (idx + 1)}</span>
        <div style="min-width:0;flex:1;">
          <a class="top5-a" data-open-id="${esc(ev.id)}">${esc(disp.primaryTitle)}</a>
          <div class="top5-sub">${meta.short} · ${esc(ev.source)} · ${fmtRelTime(ev.published_ts)}${(ev.unique_sources || 1) >= 2 ? ` · 🔥${ev.count}篇` : ""}</div>
        </div>
      </li>
    `;
  }).join("") || `<li style="font-size:12px;color:var(--muted);">暂无条目</li>`;
  document.querySelectorAll("#top5List [data-open-id]").forEach(a => a.addEventListener("click", () => openReaderById(a.dataset.openId)));
}

function applyPresetById(presetId, silent = false) {
  const p = PRESETS.find(x => x.id === presetId);
  if (!p) return;
  prefs.preset = p.id;
  prefs.favTopics = [...p.topics];
  // Auto-unhide channels included in the chosen preset so content is always visible
  if (p.topics.length) {
    prefs.hiddenCats = (prefs.hiddenCats || []).filter(c => !p.topics.includes(c));
  }
  forceGlobalDigest = false;
  if (p.id === "all") prefs.onlyFav = false;
  else {
    sortMode = "signal";
    localStorage.setItem(SORT_KEY, sortMode);
    if (!silent) toast(`🎯 已切换「${p.label}」并置顶相关频道`);
  }
  savePrefs();
  renderPrefs();
  renderTabs();
  renderDigest();
  renderList(true);
}

function renderPrefs() {
  document.getElementById("presetGroup").innerHTML = PRESETS.map(p =>
    `<button type="button" class="preset-btn ${prefs.preset === p.id ? "active" : ""}" data-preset="${p.id}">${p.label}</button>`
  ).join("");
  document.getElementById("topicPrefGroup").innerHTML = TOPIC_ORDER.map(t => {
    const fav = prefs.favTopics.includes(t);
    return `<button type="button" class="topic-chip ${fav ? "fav" : ""}" data-topic="${t}">${fav ? "⭐ " : ""}${CAT_META[t].short}</button>`;
  }).join("");
  document.getElementById("onlyFavToggle").checked = prefs.onlyFav;
  document.getElementById("notifyWatchToggle").checked = prefs.notifyWatch;
  const kwEl = document.getElementById("customKwInput");
  if (kwEl.value !== prefs.customKwRaw) kwEl.value = prefs.customKwRaw;

  const wRules = parseWatchRules(prefs.customKwRaw);
  const kwCnt = wRules.boosts.length + wRules.musts.length;
  const extraParts = [];
  if (kwCnt > 0) extraParts.push(`${kwCnt} 关注词`);
  if (wRules.excludes.length > 0) extraParts.push(`${wRules.excludes.length} 屏蔽词`);
  if (prefs.onlyFav) extraParts.push("仅关注");
  if (prefs.notifyWatch) extraParts.push("🔔提醒开");
  document.getElementById("prefCustomLbl").textContent = extraParts.length
    ? `⚙️ 定制主题与关注词（${extraParts.join(" · ")}）`
    : "⚙️ 定制主题、关注词与突发提醒";

  document.querySelectorAll("#presetGroup .preset-btn").forEach(b => b.addEventListener("click", () => applyPresetById(b.dataset.preset)));
  document.querySelectorAll("#topicPrefGroup .topic-chip").forEach(b => b.addEventListener("click", () => {
    const t = b.dataset.topic, i = prefs.favTopics.indexOf(t);
    if (i >= 0) prefs.favTopics.splice(i, 1); else prefs.favTopics.push(t);
    prefs.preset = prefs.favTopics.length ? "custom" : "all";
    savePrefs(); renderPrefs(); renderTabs(); renderDigest(); renderList(true);
  }));
}

function renderTabs() {
  const hiddenSet = new Set(prefs.hiddenCats || []);
  const counts = { all: 0 };
  for (const t of TOPIC_ORDER) counts[t] = 0;
  for (const ev of D.events) {
    if (srcLang !== "all" && (ev.lang || "en") !== srcLang) continue;
    if (counts[ev.category] != null) counts[ev.category]++;
    if (!hiddenSet.has(ev.category)) counts.all++;
  }
  // Pin user's favorite topics to the front of the tab strip, followed by remaining subscribed channels
  const favPinned = (prefs.favTopics || []).filter(t => TOPIC_ORDER.includes(t) && !hiddenSet.has(t));
  const restVisible = TOPIC_ORDER.filter(t => !hiddenSet.has(t) && !favPinned.includes(t));
  const orderedTabs = ["all", ...favPinned, ...restVisible];
  if (activeCat !== "all" && activeCat !== "saved" && hiddenSet.has(activeCat)) activeCat = "all";

  const savedCnt = Object.keys(savedMap).length;
  document.getElementById("catTabs").innerHTML = orderedTabs.map(k =>
    `<button type="button" class="tab ${activeCat === k ? "active" : ""}" data-c="${k}">${CAT_META[k].label} <span class="mono" style="opacity:0.72;font-size:11px;">${counts[k]}</span></button>`
  ).join("") + `<button type="button" class="tab ${activeCat === "saved" ? "active" : ""}" data-c="saved">⭐ 收藏 <span class="mono" style="opacity:0.72;font-size:11px;">${savedCnt}</span></button>`;
  document.querySelectorAll("#catTabs .tab").forEach(b => b.addEventListener("click", () => {
    activeCat = b.dataset.c;
    forceGlobalDigest = false;
    renderTabs();
    renderDigest();
    renderRadar();
    renderList(true);
  }));

  // Sync dynamic per-channel RSS link in Channel Manager & More Menu
  const chRss = document.getElementById("curChRssLink");
  if (chRss) {
    if (IS_STANDALONE_APP) {
      chRss.style.display = "inline-flex";
      const isSpecific = activeCat !== "all" && activeCat !== "saved" && CAT_META[activeCat];
      chRss.href = isSpecific ? `./rss-${activeCat}.xml` : "./rss.xml";
      chRss.textContent = isSpecific ? `📡 订阅「${CAT_META[activeCat].short}」RSS` : "📡 订阅全站 RSS";
    } else {
      chRss.style.display = "none";
    }
  }

  // Update Channel Manager button & grid
  const visibleChCnt = TOPIC_ORDER.length - hiddenSet.size;
  const mgrBtn = document.getElementById("chMgrBtn");
  mgrBtn.textContent = hiddenSet.size > 0 ? `⚙️ 频道 (${visibleChCnt}/${TOPIC_ORDER.length})` : "⚙️ 频道";
  mgrBtn.classList.toggle("has-hidden", hiddenSet.size > 0);
  const grid = document.getElementById("chMgrGrid");
  if (grid) {
    grid.innerHTML = TOPIC_ORDER.map(k => {
      const off = hiddenSet.has(k);
      return `<button type="button" class="ch-toggle-pill ${off ? "off" : ""}" data-ch-toggle="${k}">${off ? "＋" : "✓"} ${CAT_META[k].label} <span class="mono" style="opacity:0.75;font-size:11px;">${counts[k]}</span></button>`;
    }).join("");
    grid.querySelectorAll("[data-ch-toggle]").forEach(btn => btn.addEventListener("click", () => {
      const cid = btn.dataset.chToggle;
      const idx = prefs.hiddenCats.indexOf(cid);
      if (idx >= 0) {
        prefs.hiddenCats.splice(idx, 1);
      } else {
        if (TOPIC_ORDER.length - prefs.hiddenCats.length <= 1) { toast("至少保留 1 个频道"); return; }
        prefs.hiddenCats.push(cid);
        if (activeCat === cid) activeCat = "all";
      }
      savePrefs();
      renderTabs();
      renderDigest();
      renderList(true);
    }));
  }
}

function sentBadge(sent) {
  if (sent === "bullish") return `<span class="ev-sent bullish">📈 偏利好</span>`;
  if (sent === "bearish") return `<span class="ev-sent bearish">📉 偏利空</span>`;
  if (sent === "risk") return `<span class="ev-sent risk">⚠️ 风险警示</span>`;
  return "";
}
function trendBadge(ev) {
  const t = ev.trend_tag || "";
  if (t === "rising" && (ev.trend_delta || 0) > 0) return `<span class="trend-badge rising">📈 升温 +${ev.trend_delta}</span>`;
  if (t === "burst") return `<span class="trend-badge burst">🆕 刚爆发</span>`;
  if (t === "sustained") return `<span class="trend-badge sustained">🔥 持续发酵</span>`;
  return "";
}

function syncToolbar() {
  document.querySelectorAll("#viewGroup button").forEach(b => b.classList.toggle("active", b.dataset.view === viewMode));
  document.querySelectorAll("#sortGroup button").forEach(b => b.classList.toggle("active", b.dataset.sort === sortMode));
  document.querySelectorAll("#depthGroup button").forEach(b => b.classList.toggle("active", b.dataset.depth === depthFilter));
  document.getElementById("transSel").value = transMode;
  document.getElementById("srcLangSel").value = srcLang;
  document.getElementById("timeWinSel").value = String(timeWinHours);
  document.getElementById("onlyNewToggle").checked = onlyNew;
  document.getElementById("hideReadToggle").checked = hideRead;
  document.getElementById("multiOnly").checked = multiOnly;
  const newCnt = D.events.filter(isEventNew).length;
  document.getElementById("onlyNewLbl").textContent = prevVisitTs > 0 ? `🆕新增(${newCnt})` : "🆕新增";

  let activeCnt = 0;
  if (depthFilter !== "all") activeCnt++;
  if (transMode !== "bi") activeCnt++;
  if (srcLang !== "all") activeCnt++;
  if (timeWinHours > 0) activeCnt++;
  if (onlyNew) activeCnt++;
  if (hideRead) activeCnt++;
  if (multiOnly) activeCnt++;
  const badge = document.getElementById("filterBadge");
  const tBtn = document.getElementById("filterToggleBtn");
  const clrBtn = document.getElementById("clearFiltersBtn");
  badge.style.display = activeCnt > 0 ? "inline-block" : "none";
  badge.textContent = String(activeCnt);
  tBtn.classList.toggle("has-active", activeCnt > 0);
  clrBtn.style.display = activeCnt > 0 ? "inline-flex" : "none";
}

function renderList(resetPage = false) {
  if (resetPage) { displayLimit = viewMode === "wire" ? 50 : 30; focusedIdx = -1; }
  syncToolbar();
  renderTop5();

  const visible = getVisibleEvents();
  currentVisible = visible;
  const listEl = document.getElementById("eventList");
  const moreWrap = document.getElementById("loadMoreWrap");
  const nrEl = document.querySelector(".newsroom");
  if (nrEl) nrEl.classList.toggle("bento-wide", viewMode === "bento");
  const spotTerms = getSpotlightTerms();

  const eb = document.getElementById("entityBanner");
  if (activeEntity) {
    const bull = visible.filter(x => x.ev.sentiment === "bullish").length;
    const bear = visible.filter(x => x.ev.sentiment === "bearish").length;
    const risk = visible.filter(x => x.ev.sentiment === "risk").length;
    document.getElementById("entityBannerText").textContent =
      `🎯 实体追踪「#${activeEntity}」· 命中 ${visible.length} 篇报道（📈偏利好 ${bull} · 📉偏利空 ${bear} · ⚠️警示 ${risk}）`;
    eb.classList.add("show");
  } else { eb.classList.remove("show"); }

  listEl.className = viewMode === "wire" ? "list wire-mode" : (viewMode === "bento" ? "list bento-mode" : "list");
  if (!visible.length) {
    listEl.className = "list";
    listEl.innerHTML = `<div class="ev-card" style="color:var(--muted);">${activeCat === "saved" ? "暂无收藏，点击卡片「☆」即可跨天保留并支持导出 Markdown。" : "当前筛选条件下暂无匹配事件，请放宽筛选、检查 +必含/!屏蔽 词或退出实体追踪。"}</div>`;
    moreWrap.innerHTML = "";
    return;
  }

  const shown = visible.slice(0, displayLimit);
  const remaining = Math.max(0, visible.length - shown.length);

  if (viewMode === "bento") {
    const hiddenSet = new Set(prefs.hiddenCats || []);
    const favPinned = (prefs.favTopics || []).filter(t => TOPIC_ORDER.includes(t) && !hiddenSet.has(t));
    const restVisible = TOPIC_ORDER.filter(t => !hiddenSet.has(t) && !favPinned.includes(t));
    const catsToShow = (activeCat !== "all" && activeCat !== "saved" && CAT_META[activeCat])
      ? [activeCat]
      : [...favPinned, ...restVisible];
    const byCat = {};
    for (const item of visible) {
      const c = item.ev.category || "world";
      if (!byCat[c]) byCat[c] = [];
      byCat[c].push(item);
    }
    const cardsHtml = catsToShow
      .filter(c => byCat[c] && byCat[c].length)
      .map(c => {
        const items = byCat[c].slice(0, 6);
        const accentCol = CAT_BADGE_COLORS[c] || "#38bdf8";
        return `
          <section class="bento-card" style="border-top:3px solid ${accentCol};">
            <div class="bento-head">
              <span class="bento-head-title">${CAT_META[c].label} <span class="mono" style="font-size:11px;color:var(--muted);font-weight:700;">${byCat[c].length}</span></span>
              <button type="button" class="act-btn" data-bento-cat="${c}">进入频道 →</button>
            </div>
            <ul class="bento-list">
              ${items.map(({ ev }, i) => {
                const disp = getEventDisplay(ev);
                const isRead = readIds.has(ev.id);
                return `
                  <li class="bento-row ${isRead ? "read" : ""}" data-open-id="${esc(ev.id)}">
                    <span class="bento-num mono">${i + 1}</span>
                    <div style="min-width:0;flex:1;">
                      <div class="bento-title">${hlText(disp.primaryTitle, spotTerms)}</div>
                      <div class="bento-meta">
                        <span class="sdot ${ev.sentiment || "neutral"}"></span>
                        <span>${esc(ev.source)}</span>
                        <span>· ${fmtRelTime(ev.published_ts)}</span>
                        ${(ev.unique_sources || 1) >= 2 ? `<span style="color:var(--amber);font-weight:800;">🔥${ev.count}</span>` : ""}
                        ${trendBadge(ev)}
                      </div>
                    </div>
                  </li>
                `;
              }).join("")}
            </ul>
          </section>
        `;
      }).join("");
    listEl.innerHTML = cardsHtml || `<div class="ev-card" style="color:var(--muted);">当前筛选下暂无可展示的板块卡片。</div>`;
    listEl.querySelectorAll("[data-bento-cat]").forEach(btn => btn.addEventListener("click", () => {
      activeCat = btn.dataset.bentoCat;
      viewMode = "card";
      localStorage.setItem(VIEW_KEY, viewMode);
      forceGlobalDigest = false;
      renderTabs(); renderDigest(); renderRadar(); renderList(true);
    }));
  } else if (viewMode === "wire") {
    let lastBucket = "";
    const parts = [];
    shown.forEach(({ ev, sig }, idx) => {
      const disp = getEventDisplay(ev);
      const isRead = readIds.has(ev.id);
      const bucket = fmtHourBucket(ev.published_ts);
      if (sortMode === "time" && bucket !== lastBucket) {
        lastBucket = bucket;
        parts.push(`<div class="wire-hour-hd mono">🕒 ${esc(bucket)}</div>`);
      }
      parts.push(`
        <div class="wire-row ${isRead ? "read" : ""} ${idx === focusedIdx ? "kbd-focus" : ""}" data-open-id="${esc(ev.id)}">
          <span class="wire-time mono">${fmtHHMM(ev.published_ts)}</span>
          <span class="wire-rail"><span class="wire-dot ${ev.sentiment || "neutral"}"></span></span>
          <div style="min-width:0;">
            <div class="wire-title">${hlText(disp.primaryTitle, spotTerms)} ${trendBadge(ev)}</div>
            ${ev.impact_zh ? `<div class="wire-sub">💡 ${esc(ev.impact_zh)}</div>` : ""}
          </div>
          <div class="wire-right">
            <span>${esc(ev.source)}</span>
            ${(ev.unique_sources || 1) >= 2 ? `<span style="color:var(--amber);font-weight:800;">🔥${ev.count}</span>` : ""}
            <span class="mono">${sig.score.toFixed(1)}</span>
          </div>
        </div>
      `);
    });
    listEl.innerHTML = parts.join("");
  } else {
    const showHero = (sortMode === "signal" && !query.trim() && !activeEntity && activeCat !== "saved");
    listEl.innerHTML = shown.map(({ ev, sig }, idx) => {
      const isHero = showHero && idx === 0;
      const disp = getEventDisplay(ev);
      const isHot = (ev.unique_sources || 1) >= 2;
      const isRead = readIds.has(ev.id);
      const isSaved = !!savedMap[ev.id];
      const isNew = activeCat !== "saved" && isEventNew(ev);
      const meta = CAT_META[ev.category] || { short: ev.category };
      const nowSec = Math.max(Date.now() / 1000, D.generated_ts || 0);
      const freshCls = (ev.published_ts && (nowSec - ev.published_ts) <= 3600) ? "ev-fresh" : "";
      const showSnip = !!(disp.snippet && disp.snippet.trim() && disp.snippet.trim() !== disp.primaryTitle.trim() && disp.snippet.trim() !== ev.title.trim());
      const ents = (ev.entities || []).slice(0, 4);
      const hasMoreDetail = (ev.bullets_zh && ev.bullets_zh.length) || (ev.others && ev.others.length);
      const heroBullets = (isHero && ev.bullets_zh && ev.bullets_zh.length)
        ? `<ul class="hero-bullets">${ev.bullets_zh.slice(0, 3).map(b => `<li>${esc(b)}</li>`).join("")}</ul>`
        : "";
      const heroSources = (isHero && ev.sources && ev.sources.length >= 2)
        ? `<div class="hero-src-pills">${ev.sources.slice(0, 6).map(s => `<span class="hero-src-pill">${esc(s)}</span>`).join("")}${ev.sources.length > 6 ? `<span class="hero-src-pill">+${ev.sources.length - 6} 源</span>` : ""}</div>`
        : "";
      const snipCls = isHero ? "ev-snip clamp-3" : (ev.impact_zh ? "ev-snip clamp-2" : "ev-snip clamp-3");
      return `
        <article class="ev-card ${isHero ? "hero-lead" : (isHot ? "hot" : "")} ${sig.isPrefHit ? "pref-hit" : ""} ${isRead ? "read" : ""} ${idx === focusedIdx ? "kbd-focus" : ""}">
          ${isHero ? `<div class="hero-kicker">⚡ 头版头条 · ${activeCat !== "all" && CAT_META[activeCat] ? `${CAT_META[activeCat].short}最高信号` : "全网高信号焦点"}</div>` : ""}
          <div class="ev-meta-row">
            <div class="ev-meta-left">
              ${isNew ? `<span class="ev-new-dot">新</span>` : ""}
              ${sourceBadge(ev.source, ev.category)}
              <span class="ev-src">${esc(ev.source)}</span>
              <span>·</span>
              <span class="${freshCls} js-time" data-ts="${ev.published_ts || 0}">${fmtRelTime(ev.published_ts)}</span>
              <span>· ${meta.short}</span>
              ${isHot ? `<span class="ev-hot-txt">· 🔥 ${ev.count} 篇 (${ev.unique_sources} 源)</span>` : ""}
              ${trendBadge(ev)}
              ${sig.matchedKws.length ? `<span style="color:var(--green);font-weight:800;">· 🎯 ${esc(sig.matchedKws[0])}</span>` : ""}
            </div>
            <div style="display:flex;align-items:center;gap:6px;">
              ${sentBadge(ev.sentiment)}
              <button type="button" class="sig-chip mono ${sig.score >= 6 ? "high" : ""}" data-sig-help="1" title="${esc(sig.breakdown)}">${sig.score.toFixed(1)} ⓘ</button>
            </div>
          </div>
          <h3 class="ev-title"><a href="${esc(ev.url)}" target="_blank" rel="noopener noreferrer" data-ext-read="${esc(ev.id)}">${hlText(disp.primaryTitle, spotTerms)} ↗</a></h3>
          ${disp.subTitle ? `<div class="ev-orig">${esc(disp.subTitle)}</div>` : ""}
          ${ev.impact_zh ? `<div class="impact-strip"><strong>💡 核心影响：</strong>${esc(ev.impact_zh)}</div>` : ""}
          ${ev.angles_zh ? `<div class="angle-strip"><strong>⚖️ 多源视角对比：</strong>${esc(ev.angles_zh)}</div>` : ""}
          ${heroBullets}
          ${!heroBullets && showSnip ? `<p class="${snipCls}">${esc(disp.snippet)}</p>` : ""}
          ${heroSources}
          <div class="ev-foot">
            <div class="ent-row">
              <span class="depth-badge">${ev.content_type === "deep" ? "📚深文" : "⚡快讯"}</span>
              ${ents.map(e => `<button type="button" class="ent-tag" data-ent="${esc(e)}">#${esc(e)}</button>`).join("")}
            </div>
            <div class="act-row">
              <button type="button" class="act-btn" data-open-id="${esc(ev.id)}">📖 速读${hasMoreDetail ? ` (${(ev.bullets_zh||[]).length ? "要点" : `${(ev.others||[]).length+1}源`})` : ""}</button>
              <button type="button" class="act-btn" data-card-poster="${esc(ev.id)}" title="生成 3:4 小红书/朋友圈精美单条卡片海报">🖼️</button>
              <button type="button" class="act-btn ${isSaved ? "on" : ""}" data-save="${esc(ev.id)}">${isSaved ? "★" : "☆"}</button>
              <button type="button" class="act-btn" data-read="${esc(ev.id)}">${isRead ? "↺" : "✓"}</button>
            </div>
          </div>
        </article>
      `;
    }).join("");
  }

  listEl.querySelectorAll("[data-open-id]").forEach(el => el.addEventListener("click", () => openReaderById(el.dataset.openId)));
  listEl.querySelectorAll("[data-ext-read]").forEach(el => el.addEventListener("click", () => markAsRead(el.dataset.extRead, false)));
  listEl.querySelectorAll("[data-card-poster]").forEach(el => el.addEventListener("click", () => openSingleCardPoster(el.dataset.cardPoster)));
  listEl.querySelectorAll("[data-ent]").forEach(el => el.addEventListener("click", () => toggleEntity(el.dataset.ent)));
  listEl.querySelectorAll("[data-save]").forEach(btn => btn.addEventListener("click", () => toggleSave(btn.dataset.save)));
  listEl.querySelectorAll("[data-read]").forEach(btn => btn.addEventListener("click", () => toggleRead(btn.dataset.read)));
  listEl.querySelectorAll("[data-sig-help]").forEach(btn => btn.addEventListener("click", () => {
    const p = document.getElementById("signalInfoPanel"); p.classList.add("open"); p.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }));

  const muteNote = lastExcludedCount > 0 ? ` · 🚫 已屏蔽 ${lastExcludedCount} 条` : "";
  if (viewMode === "bento") {
    moreWrap.innerHTML = `<span style="font-size:11.8px;color:var(--muted);">🧩 看板模式已并行展示各订阅频道 Top 6（共 ${visible.length} 条可用${muteNote}）· 点任意标题即开速读与 AI 追问</span>`;
  } else if (remaining > 0) {
    moreWrap.innerHTML = `<button type="button" class="btn accent" id="loadMoreBtn">👇 加载更多（剩余 ${remaining} 条）</button><button type="button" class="btn" id="loadAllBtn">展开全部 ${visible.length} 条</button>`;
    document.getElementById("loadMoreBtn").addEventListener("click", () => { displayLimit += 30; renderList(false); });
    document.getElementById("loadAllBtn").addEventListener("click", () => { displayLimit = visible.length; renderList(false); });
  } else {
    moreWrap.innerHTML = `<span style="font-size:11.8px;color:var(--muted);">已展示全部 ${visible.length} 条事件${muteNote} · 快捷键 ⌘K 速搜 · J/K 切条 · Enter 速读</span>`;
  }
}

function findEventById(id) {
  const hit = D.events.find(e => e.id === id) || savedMap[id];
  if (hit) return hit;
  for (const evs of Object.values(archiveCache)) {
    const found = (evs || []).find(e => e.id === id);
    if (found) return found;
  }
  return null;
}
function loadReadStats() {
  try {
    const arr = JSON.parse(localStorage.getItem(STATS_KEY) || "[]");
    if (!Array.isArray(arr)) return [];
    const cutoff = Date.now() - 7 * 86400000;
    return arr.filter(x => x && x.id && (Number(x.ts || 0) >= cutoff));
  } catch (_) { return []; }
}
function recordReadStat(ev) {
  if (!ev || !ev.id) return;
  try {
    const arr = loadReadStats();
    if (arr.some(x => x.id === ev.id)) return;
    arr.push({
      id: ev.id,
      ts: Date.now(),
      d: D.date || new Date().toISOString().slice(0, 10),
      cat: ev.category || "world",
      noise: Math.max(2, (ev.count || 1) * 3),
    });
    localStorage.setItem(STATS_KEY, JSON.stringify(arr.slice(-300)));
  } catch (_) {}
}
function toggleSave(id) {
  if (savedMap[id]) { delete savedMap[id]; toast("已取消收藏"); }
  else { const ev = findEventById(id); if (ev) savedMap[id] = ev; toast("⭐ 已加入收藏（支持导出 Markdown）"); }
  saveSavedMap(); renderTabs(); renderList(false);
}
function markAsRead(id, rerenderList = true) {
  if (!id) return;
  const ev = findEventById(id);
  if (ev) recordReadStat(ev);
  if (readIds.has(id)) return;
  readIds.add(id);
  localStorage.setItem("daily_brief_read_v1", JSON.stringify([...readIds]));
  renderTop5();
  if (rerenderList) renderList(false);
}
function toggleRead(id) {
  if (readIds.has(id)) readIds.delete(id);
  else { readIds.add(id); const ev = findEventById(id); if (ev) recordReadStat(ev); }
  localStorage.setItem("daily_brief_read_v1", JSON.stringify([...readIds]));
  renderTop5();
  renderList(false);
}

/* ---- Enhanced Slide-Over Quick-Reader Drawer (Evolution Timeline + Ask AI) ---- */
let openReaderId = null;
function buildAskAiPrompt(ev) {
  const disp = getEventDisplay(ev);
  const lines = [
    "请结合最新市场与行业背景，帮我深度拆解以下热点事件的前因后果、核心受益/受损方，以及未来 1-3 个月最值得跟踪的关键指标：",
    "",
    `标题：${disp.primaryTitle}${ev.lang === "en" && ev.title_zh ? ` (${ev.title})` : ""}`,
    `来源：${ev.source}（${fmtExactTime(ev.published_ts)}）`,
  ];
  if (ev.impact_zh) lines.push(`核心影响：${ev.impact_zh}`);
  if (disp.snippet && disp.snippet !== disp.primaryTitle) lines.push(`摘要：${disp.snippet}`);
  if (ev.bullets_zh && ev.bullets_zh.length) lines.push(`核心要点：\n- ${ev.bullets_zh.join("\n- ")}`);
  if (ev.sources && ev.sources.length > 1) lines.push(`交叉报道源：${ev.sources.join(" / ")}`);
  lines.push(`原文链接：${ev.url}`);
  return lines.join("\n");
}

async function askInlineAi(ev, question) {
  const q = String(question || "").trim();
  if (!q) { toast("请输入追问内容"); return; }
  if (aiAbortCtrl) { try { aiAbortCtrl.abort(); } catch (_) {} }
  aiAbortCtrl = new AbortController();
  const ctrl = aiAbortCtrl;

  const outBox = document.getElementById("inlineAiOut");
  const statusEl = document.getElementById("inlineAiStatus");
  const bodyEl = document.getElementById("inlineAiBody");
  const copyBtn = document.getElementById("inlineAiCopyBtn");
  if (!outBox || !statusEl || !bodyEl) return;

  outBox.classList.add("show");
  statusEl.textContent = "⚡ AI 分析师实时推演中...";
  bodyEl.textContent = "";
  if (copyBtn) copyBtn.style.display = "none";

  document.querySelectorAll("#readerContent [data-ai-q]").forEach(b => {
    b.classList.toggle("active", b.dataset.aiQ === q);
  });

  const disp = getEventDisplay(ev);
  let acc = "";
  try {
    const resp = await fetch(AI_WORKER_URL, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      signal: ctrl.signal,
      body: JSON.stringify({
        eventId: ev.id,
        title: disp.primaryTitle,
        titleOrig: ev.title,
        source: ev.source,
        impact: ev.impact_zh || "",
        snippet: disp.snippet || "",
        bullets: (ev.bullets_zh || []).slice(0, 3),
        question: q,
      }),
    });
    if (!resp.ok) {
      let errMsg = `服务响应异常 (${resp.status})`;
      try { const j = await resp.json(); if (j && j.error) errMsg = j.error; } catch (_) {}
      statusEl.textContent = "⚠️ 暂无法完成实时推演";
      bodyEl.textContent = errMsg;
      return;
    }
    const isHit = resp.headers.get("X-Cache") === "HIT";
    if (!resp.body) {
      const txt = await resp.text();
      bodyEl.textContent = txt.trim() || "暂无输出";
      statusEl.textContent = "✅ 深度解析完成";
      return;
    }
    const reader = resp.body.getReader();
    const dec = new TextDecoder();
    let buf = "";
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      buf += dec.decode(value, { stream: true });
      const lines = buf.split("\n");
      buf = lines.pop() || "";
      for (const raw of lines) {
        const line = raw.trim();
        if (!line.startsWith("data:")) continue;
        const dataStr = line.slice(5).trim();
        if (!dataStr || dataStr === "[DONE]") continue;
        try {
          const parsed = JSON.parse(dataStr);
          if (parsed && typeof parsed.delta === "string") {
            acc += parsed.delta;
            bodyEl.textContent = acc;
          }
        } catch (_) {}
      }
    }
    if (acc.trim()) {
      statusEl.textContent = isHit ? "⚡ 边缘缓存秒答 · 深度解析" : "✅ AI 分析师深度推演完成";
      if (copyBtn) {
        copyBtn.style.display = "inline-flex";
        copyBtn.onclick = async () => {
          try { await navigator.clipboard.writeText(`【${disp.primaryTitle}】\n追问：${q}\n\n${acc.trim()}`); toast("📋 已复制 AI 深度解析！"); } catch (_) {}
        };
      }
    } else {
      statusEl.textContent = "⚠️ 本次未返回有效内容，请换个问法重试";
    }
  } catch (err) {
    if (err && err.name === "AbortError") return;
    statusEl.textContent = "⚠️ 网络连接暂不可达";
    bodyEl.textContent = "无法连接站内 AI 分析通道，你可点击下方「复制词」或外链一键提问。";
  }
}

function openReaderById(id) {
  const ev = findEventById(id);
  if (!ev) return;
  if (aiAbortCtrl) { try { aiAbortCtrl.abort(); } catch (_) {} aiAbortCtrl = null; }
  openReaderId = id;
  markAsRead(id, false);
  const sig = computeSignal(ev, parseCustomKws(prefs.customKwRaw));
  const disp = getEventDisplay(ev);
  const isSaved = !!savedMap[id];
  const meta = CAT_META[ev.category] || { short: ev.category };
  const bullets = (ev.bullets_zh && ev.bullets_zh.length)
    ? `<div class="reader-bullets"><strong style="font-size:12.6px;color:var(--green);">📖 30 秒核心事实要点（免翻墙速读）</strong><ul>${ev.bullets_zh.map(b => `<li>${esc(b)}</li>`).join("")}</ul></div>`
    : "";

  let timelineHtml = "";
  if (ev.others && ev.others.length) {
    const allItems = [
      { title: ev.title, title_zh: ev.title_zh, source: ev.source, url: ev.url, published_ts: ev.published_ts, isMain: true },
      ...ev.others.map(o => ({ ...o, isMain: false })),
    ].sort((a, b) => (a.published_ts || 0) - (b.published_ts || 0));
    timelineHtml = `
      <div style="margin-top:15px;padding-top:12px;border-top:1px dashed var(--border);">
        <strong style="font-size:12.8px;color:var(--accent);">🧭 同事件多源演进时间轴（共 ${ev.count} 篇 · ${ev.unique_sources} 源 · 按首发→最新排序）</strong>
        <ol class="evo-timeline">
          ${allItems.map((it, idx) => {
            const isFirst = idx === 0;
            const isLast = idx === allItems.length - 1;
            const cls = isFirst ? "first" : (isLast ? "latest" : "");
            const role = isFirst ? `<span class="evo-role first">首发</span>` : (isLast ? `<span class="evo-role latest">最新跟进</span>` : `<span class="evo-role">同步报道</span>`);
            const labelTitle = (transMode !== "orig" && it.title_zh) ? it.title_zh : it.title;
            return `<li class="evo-item ${cls}"><div style="font-size:11.2px;color:var(--muted);margin-bottom:2px;"><span class="mono">${fmtExactTime(it.published_ts)}</span> · <strong>${esc(it.source)}</strong>${role}${it.isMain ? `<span class="evo-role">当前</span>` : ""}</div><a href="${esc(it.url)}" target="_blank" rel="noopener noreferrer">${esc(labelTitle)} ↗</a></li>`;
          }).join("")}
        </ol>
      </div>
    `;
  }

  const pplxUrl = `https://www.perplexity.ai/search?q=${encodeURIComponent(`请深度分析新闻事件的影响与后续关注点：${disp.primaryTitle}`)}`;
  document.getElementById("readerContent").innerHTML = `
    <div style="display:flex;gap:7px;flex-wrap:wrap;align-items:center;margin-bottom:8px;font-size:12px;color:var(--muted);">
      <span class="tag-chip accent">${meta.short}</span>
      <strong>${esc(ev.source)}</strong>
      <span>· ${fmtRelTime(ev.published_ts)} (${fmtExactTime(ev.published_ts)})</span>
      ${sentBadge(ev.sentiment)}
    </div>
    <h2 style="margin:4px 0 8px;font-size:19px;font-weight:900;line-height:1.38;">${esc(disp.primaryTitle)}</h2>
    ${ev.lang === "en" && ev.title_zh ? `<div style="font-size:12.8px;color:var(--muted);margin-bottom:10px;">${esc(ev.title)}</div>` : ""}
    ${ev.impact_zh ? `<div class="impact-strip" style="font-size:13.2px;"><strong>💡 核心影响：</strong>${esc(ev.impact_zh)}</div>` : ""}
    ${ev.angles_zh ? `<div class="angle-strip" style="font-size:12.8px;"><strong>⚖️ 多源视角对比：</strong>${esc(ev.angles_zh)}</div>` : ""}
    ${bullets}
    ${disp.snippet && disp.snippet !== disp.primaryTitle ? `<p style="font-size:14px;line-height:1.7;color:var(--text);margin:12px 0;">${esc(disp.snippet)}</p>` : ""}
    <div style="font-size:11.8px;color:var(--muted);padding:8px 10px;border-radius:8px;background:var(--code-bg);margin:10px 0;">📐 ${esc(sig.breakdown)}</div>
    <div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:12px;">
      <a class="btn accent" href="${esc(ev.url)}" target="_blank" rel="noopener noreferrer">↗ 阅读原文</a>
      <button type="button" class="btn share" id="rdrPosterBtn">🖼️ 分享卡片</button>
      <button type="button" class="btn ${isSaved ? "saved-on" : ""}" id="rdrSaveBtn">${isSaved ? "★ 已收藏" : "☆ 收藏"}</button>
      <button type="button" class="btn" id="rdrObsidianBtn" title="将本条新闻、要点与 AI 追问结论一键写入 Obsidian">🟣 存 Obsidian</button>
      <button type="button" class="btn" id="rdrSpeakBtn">🎧 朗读本条</button>
    </div>
    <div class="ask-ai-box">
      <div style="font-size:12.6px;font-weight:900;color:var(--text);">🧠 站内 AI 深度追问（免跳转 · 实时流式推演）</div>
      <div class="ai-preset-row">
        <button type="button" class="ai-preset-btn" data-ai-q="这件事对相关产业链、核心公司与市场情绪有什么影响？">📊 产业链与市场影响</button>
        <button type="button" class="ai-preset-btn" data-ai-q="请用通俗大白话讲清楚这件事的前因后果和底层逻辑。">💡 大白话讲清背景</button>
        <button type="button" class="ai-preset-btn" data-ai-q="未来 1-3 个月围绕这件事最值得盯紧哪 3 个风向标或风险点？">🔭 后续 3 大观察点</button>
      </div>
      <div class="ai-q-row">
        <input type="text" class="ai-q-input" id="inlineAiInput" placeholder="输入自定义追问（如：对美股/A股或竞争对手有何影响？）" />
        <button type="button" class="btn accent" id="inlineAiSendBtn" style="padding:6px 12px;">提问</button>
      </div>
      <div class="ai-answer-box" id="inlineAiOut">
        <div class="ai-answer-hd">
          <span id="inlineAiStatus">⚡ AI 分析师实时推演中...</span>
          <button type="button" class="act-btn" id="inlineAiCopyBtn" style="display:none;">📋 复制</button>
        </div>
        <div class="ai-answer-body" id="inlineAiBody"></div>
      </div>
      <div class="ai-fallback-row">
        <span>外链深聊：</span>
        <button type="button" class="act-btn" id="askCopyBtn">📋 复制词</button>
        <button type="button" class="act-btn" id="askDeepSeekBtn">🐋 DeepSeek ↗</button>
        <button type="button" class="act-btn" id="askKimiBtn">🌙 Kimi ↗</button>
        <a class="act-btn" style="text-decoration:none;" href="${pplxUrl}" target="_blank" rel="noopener noreferrer">🔎 Perplexity ↗</a>
      </div>
    </div>
    ${timelineHtml}
  `;
  const aiPrompt = buildAskAiPrompt(ev);
  document.querySelectorAll("#readerContent [data-ai-q]").forEach(b => {
    b.addEventListener("click", () => askInlineAi(ev, b.dataset.aiQ));
  });
  const aiInput = document.getElementById("inlineAiInput");
  document.getElementById("inlineAiSendBtn").addEventListener("click", () => askInlineAi(ev, aiInput.value));
  aiInput.addEventListener("keydown", e => { if (e.key === "Enter") { e.preventDefault(); askInlineAi(ev, aiInput.value); } });
  document.getElementById("rdrPosterBtn").addEventListener("click", () => openSingleCardPoster(id));
  document.getElementById("rdrSaveBtn").addEventListener("click", () => { toggleSave(id); openReaderById(id); });
  document.getElementById("rdrObsidianBtn").addEventListener("click", () => sendEventToObsidian(ev));
  document.getElementById("rdrSpeakBtn").addEventListener("click", () => startAudioPlaylist([{ title: disp.primaryTitle, text: `${disp.primaryTitle}。${ev.impact_zh ? "核心影响：" + ev.impact_zh + "。" : ""}${disp.snippet || ""}` }]));
  document.getElementById("askCopyBtn").addEventListener("click", async () => {
    try { await navigator.clipboard.writeText(aiPrompt); toast("📋 已复制完整上下文追问提示词！"); } catch (_) {}
  });
  document.getElementById("askDeepSeekBtn").addEventListener("click", async () => {
    try { await navigator.clipboard.writeText(aiPrompt); } catch (_) {}
    toast("🐋 已复制上下文，请在 DeepSeek 直接粘贴发送！");
    window.open("https://chat.deepseek.com/", "_blank", "noopener,noreferrer");
  });
  document.getElementById("askKimiBtn").addEventListener("click", async () => {
    try { await navigator.clipboard.writeText(aiPrompt); } catch (_) {}
    toast("🌙 已复制上下文，请在 Kimi 直接粘贴发送！");
    window.open("https://kimi.moonshot.cn/", "_blank", "noopener,noreferrer");
  });
  document.getElementById("readerMask").classList.add("open");
  document.getElementById("readerPanel").classList.add("open");
}
function closeReader() {
  if (aiAbortCtrl) { try { aiAbortCtrl.abort(); } catch (_) {} aiAbortCtrl = null; }
  openReaderId = null;
  document.getElementById("readerMask").classList.remove("open");
  document.getElementById("readerPanel").classList.remove("open");
}
document.getElementById("readerMask").addEventListener("click", closeReader);
document.getElementById("closeReaderBtn").addEventListener("click", closeReader);

/* ---- Global Command Palette (⌘K / /) ---- */
let cmdOpen = false, cmdItems = [], cmdSelIdx = 0;
function openCmdPalette() {
  cmdOpen = true;
  const m = document.getElementById("cmdModal");
  const inp = document.getElementById("cmdInput");
  m.classList.add("open");
  inp.value = "";
  renderCmdResults("");
  setTimeout(() => inp.focus(), 20);
}
function closeCmdPalette() {
  cmdOpen = false;
  document.getElementById("cmdModal").classList.remove("open");
}
function buildCmdCommands() {
  const cmds = [
    { group: "⚡ 快捷操作", label: "🎧 语音播报今日双人对谈早报", sub: hasStudioMp3() ? "双人AI播客" : "通勤播客", kw: "audio mp3 听 播客 双人 对谈 朗读 语音", run: () => hasStudioMp3() ? startStudioMp3() : startAudioPlaylist(buildBriefPlaylist()) },
    { group: "⚡ 快捷操作", label: "💬 问 AI 总编（对话今日全局 / 当前频道）", sub: "AI总编", kw: "chat ai editor 总编 对话 总结 趋势", run: openBriefEditorChat },
    { group: "⚡ 快捷操作", label: "🧩 切换至多板块 Bento 看板视图", sub: viewMode === "bento" ? "当前" : "视图", kw: "bento grid 看板 多栏 仪表盘 视图", run: () => { viewMode = "bento"; localStorage.setItem(VIEW_KEY, viewMode); sortMode = "signal"; localStorage.setItem(SORT_KEY, sortMode); renderList(true); } },
    { group: "⚡ 快捷操作", label: viewMode === "wire" ? "📰 切换至杂志卡片视图" : "⚡ 切换至 7×24 电报时间轴视图", sub: "视图", kw: "wire card 电报 杂志 视图", run: () => { viewMode = viewMode === "wire" ? "card" : "wire"; localStorage.setItem(VIEW_KEY, viewMode); renderList(true); } },
    { group: "⚡ 快捷操作", label: "🖼️ 生成今日早报高清长图海报", sub: "分享", kw: "poster 海报 长图 微信", run: () => { posterMode = "brief"; posterLightMode = themeMode !== "dark"; renderActivePoster(); document.getElementById("posterModal").classList.add("open"); } },
    { group: "⚡ 快捷操作", label: "🏆 生成我的本周信息提纯战绩卡", sub: "战绩", kw: "stats card 战绩 提纯 阅读 报告 海报", run: openStatsPosterModal },
    { group: "⚡ 快捷操作", label: "📬 订阅每日 08:00 邮件晨报 / Telegram / RSS", sub: "订阅", kw: "subscribe email newsletter telegram rss 订阅 邮件 晨报", run: () => openSubModal("email") },
    { group: "⚡ 快捷操作", label: "📚 浏览每日静态日刊归档（SEO 版）", sub: "日刊", kw: "daily archive seo 日刊 归档", run: () => window.open("./daily/index.html", "_blank", "noopener,noreferrer") },
    { group: "⚡ 快捷操作", label: "📰 浏览《本周信号精选周刊》", sub: "周刊", kw: "weekly digest 周刊 复盘 总结", run: () => window.open("./weekly/index.html", "_blank", "noopener,noreferrer") },
    { group: "⚡ 快捷操作", label: "🔌 复制 Remote MCP Server 配置（Claude / Cursor）", sub: "MCP", kw: "mcp agent claude cursor openclaw api 开发者", run: copyMcpConfig },
    { group: "⚡ 快捷操作", label: "🔤 切换标准 / 舒适大字号", sub: fontSize === "lg" ? "当前大字" : "当前标准", kw: "font 大字 字号 阅读", run: toggleFontSize },
    { group: "⚡ 快捷操作", label: "🌓 切换暗夜 / 纸感护眼 / 浅色主题", sub: "外观", kw: "theme dark light sepia 主题 深色 浅色 护眼 纸感", run: cycleTheme },
    { group: "⚡ 快捷操作", label: "📋 导出收藏夹 Markdown", sub: `${Object.keys(savedMap).length} 条`, kw: "export markdown 收藏 notion obsidian", run: () => document.getElementById("exportSavedMdBtn").click() },
    { group: "⚡ 快捷操作", label: "🔄 检查云端最新早报", sub: "刷新", kw: "refresh 刷新 更新", run: () => document.getElementById("refreshNowBtn").click() },
  ];
  for (const k of ["all", ...TOPIC_ORDER]) {
    cmds.push({
      group: "📂 切换频道", label: CAT_META[k].label, sub: "频道", kw: `${k} ${CAT_META[k].label} ${CAT_META[k].short} 频道`,
      run: () => { activeCat = k; forceGlobalDigest = false; renderTabs(); renderDigest(); renderRadar(); renderList(true); },
    });
  }
  cmds.push({
    group: "📂 切换频道", label: "⭐ 我的收藏夹", sub: `${Object.keys(savedMap).length} 条`, kw: "saved 收藏 书签",
    run: () => { activeCat = "saved"; renderTabs(); renderDigest(); renderList(true); },
  });
  (D.hot_entities || []).slice(0, 8).forEach(r => {
    cmds.push({
      group: "🔥 追踪热词实体", label: `#${r.name}`, sub: `${r.count} 篇报道`, kw: `${r.name} 热词 实体 追踪`,
      run: () => { closeEntityArc(); activeEntity = r.name; renderTicker(); renderHeader(); renderList(true); },
    });
  });
  return cmds;
}
function renderCmdResults(rawQ) {
  const q = String(rawQ || "").trim().toLowerCase();
  const allCmds = buildCmdCommands();
  const matchedCmds = q
    ? allCmds.filter(c => matchExpandedTerm(`${c.label} ${c.kw}`.toLowerCase(), q))
    : allCmds.slice(0, 12);
  const matchedNews = [];
  if (q) {
    for (const ev of D.events) {
      const hay = `${ev.title} ${ev.title_zh || ""} ${ev.impact_zh || ""} ${ev.source} ${(ev.entities || []).join(" ")}`.toLowerCase();
      if (matchExpandedTerm(hay, q)) {
        const disp = getEventDisplay(ev);
        matchedNews.push({
          group: "📰 实时新闻速搜（回车速读）",
          label: disp.primaryTitle,
          sub: `${ev.source} · ${fmtRelTime(ev.published_ts)}`,
          run: () => openReaderById(ev.id),
        });
        if (matchedNews.length >= 8) break;
      }
    }
  }
  cmdItems = [...matchedNews, ...matchedCmds];
  cmdSelIdx = 0;
  const box = document.getElementById("cmdResults");
  if (!cmdItems.length) {
    box.innerHTML = `<div style="padding:18px;text-align:center;font-size:13px;color:var(--muted);">未找到匹配的指令或新闻，试试输入“英伟达 / 美联储 / 电报 / 海报”</div>`;
    return;
  }
  let curGroup = "";
  const htmlParts = [];
  cmdItems.forEach((it, i) => {
    if (it.group !== curGroup) {
      curGroup = it.group;
      htmlParts.push(`<div class="cmd-group-lbl">${esc(curGroup)}</div>`);
    }
    htmlParts.push(`<button type="button" class="cmd-item ${i === cmdSelIdx ? "active" : ""}" data-cmd-idx="${i}"><span style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">${esc(it.label)}</span><span class="cmd-item-sub">${esc(it.sub)}</span></button>`);
  });
  box.innerHTML = htmlParts.join("");
  box.querySelectorAll("[data-cmd-idx]").forEach(btn => {
    btn.addEventListener("click", () => {
      const idx = Number(btn.dataset.cmdIdx);
      const item = cmdItems[idx];
      closeCmdPalette();
      if (item) item.run();
    });
  });
}
function syncCmdActive() {
  document.querySelectorAll("#cmdResults .cmd-item").forEach((el, i) => {
    const on = i === cmdSelIdx;
    el.classList.toggle("active", on);
    if (on) el.scrollIntoView({ block: "nearest" });
  });
}
document.getElementById("openCmdBtn").addEventListener("click", openCmdPalette);
document.getElementById("cmdMenuBtn").addEventListener("click", openCmdPalette);
document.getElementById("cmdEscBtn").addEventListener("click", closeCmdPalette);
document.getElementById("cmdModal").addEventListener("click", e => { if (e.target.id === "cmdModal") closeCmdPalette(); });
document.getElementById("cmdInput").addEventListener("input", e => renderCmdResults(e.target.value));
document.getElementById("cmdInput").addEventListener("keydown", e => {
  if (e.key === "ArrowDown") { e.preventDefault(); if (cmdItems.length) { cmdSelIdx = (cmdSelIdx + 1) % cmdItems.length; syncCmdActive(); } }
  else if (e.key === "ArrowUp") { e.preventDefault(); if (cmdItems.length) { cmdSelIdx = (cmdSelIdx - 1 + cmdItems.length) % cmdItems.length; syncCmdActive(); } }
  else if (e.key === "Enter") { e.preventDefault(); const it = cmdItems[cmdSelIdx]; closeCmdPalette(); if (it) it.run(); }
  else if (e.key === "Escape") { e.preventDefault(); closeCmdPalette(); }
});

/* ---- Dual-Mode Commute Audio Player (Studio Microsoft Neural MP3 + Web Speech TTS) ---- */
const audioEl = document.getElementById("briefAudioEl");
let audioMode = "tts"; // "mp3" | "tts"
let audioQueue = [], audioIdx = 0, audioPlaying = false, audioRate = 1.15;
const RATES = [1.0, 1.15, 1.35, 1.5];

function fmtMMSS(sec) {
  const s = Math.max(0, Math.floor(Number(sec || 0)));
  return `${pad2(Math.floor(s / 60))}:${pad2(s % 60)}`;
}
function hasStudioMp3() {
  return !!(IS_STANDALONE_APP && D.audio_mp3 && location.protocol.startsWith("http"));
}
function buildBriefPlaylist() {
  const list = [];
  const dig = getActiveDigest();
  if (dig.summary) {
    list.push({ title: `${dig.heading}：${dig.headline}`, text: `欢迎收听信号早报。${dig.headline}。${dig.summary}` });
  }
  getVisibleEvents("signal").slice(0, 8).forEach(({ ev }, i) => {
    const t = (ev.lang === "en" && ev.title_zh) ? ev.title_zh : ev.title;
    const imp = ev.impact_zh ? `核心影响：${ev.impact_zh}。` : "";
    list.push({ title: `${i + 1}. ${t}`, text: `第${i + 1}条，来自${ev.source}。${t}。${imp}` });
  });
  return list;
}
function setupMediaSession() {
  if (!("mediaSession" in navigator)) return;
  try {
    navigator.mediaSession.metadata = new MediaMetadata({
      title: `信号早报 · ${(D.daily_digest && D.daily_digest.headline) || "今日 3 分钟语音早报"}`,
      artist: D.audio_voice || "信号早报 AI 主播",
      album: `${D.generated_at || ""} · 信号早报`,
      artwork: [{ src: "./og-cover.png", sizes: "600x315", type: "image/png" }],
    });
    navigator.mediaSession.setActionHandler("play", () => { audioEl.play().catch(() => {}); });
    navigator.mediaSession.setActionHandler("pause", () => { audioEl.pause(); });
    navigator.mediaSession.setActionHandler("seekbackward", () => { audioEl.currentTime = Math.max(0, (audioEl.currentTime || 0) - 15); });
    navigator.mediaSession.setActionHandler("seekforward", () => { audioEl.currentTime = Math.min(audioEl.duration || 0, (audioEl.currentTime || 0) + 15); });
  } catch (_) {}
}
function startStudioMp3() {
  if (!hasStudioMp3()) { startAudioPlaylist(buildBriefPlaylist()); return; }
  if ("speechSynthesis" in window) window.speechSynthesis.cancel();
  audioMode = "mp3";
  audioQueue = [];
  const srcUrl = D.audio_url || `${D.audio_mp3}?v=${encodeURIComponent(D.audio_hash || String(D.generated_ts || 1))}`;
  if (!audioEl.dataset.loadedSrc || audioEl.dataset.loadedSrc !== srcUrl) {
    audioEl.src = srcUrl;
    audioEl.dataset.loadedSrc = srcUrl;
  }
  audioEl.playbackRate = audioRate;
  setupMediaSession();
  audioEl.play().then(() => {
    audioPlaying = true;
    syncAudioUI();
  }).catch(() => {
    toast("⚠️ 音频加载中或被拦截，已切换浏览器本地朗读");
    startAudioPlaylist(buildBriefPlaylist());
  });
  syncAudioUI();
}
function speakCurrent() {
  if (!("speechSynthesis" in window)) { toast("⚠️ 当前浏览器不支持语音播报"); return; }
  audioEl.pause();
  audioMode = "tts";
  window.speechSynthesis.cancel();
  if (audioIdx < 0 || audioIdx >= audioQueue.length) { stopAudio(); return; }
  const item = audioQueue[audioIdx];
  const u = new SpeechSynthesisUtterance(item.text);
  u.lang = "zh-CN";
  u.rate = audioRate;
  u.onend = () => { if (audioMode === "tts" && audioPlaying && audioIdx + 1 < audioQueue.length) { audioIdx++; speakCurrent(); } else if (audioMode === "tts" && audioPlaying) { stopAudio(); toast("✅ 今日早报语音播报完毕"); } };
  u.onerror = () => { audioPlaying = false; syncAudioUI(); };
  audioPlaying = true;
  syncAudioUI();
  window.speechSynthesis.speak(u);
}
function syncAudioUI() {
  const bar = document.getElementById("audioBar");
  const btn = document.getElementById("audioBtn");
  const progRow = document.getElementById("audioProgRow");
  const modeBtn = document.getElementById("audioModeBtn");
  const isOpen = (audioMode === "mp3" && (audioPlaying || !!audioEl.dataset.loadedSrc)) || audioQueue.length > 0;
  bar.classList.toggle("open", isOpen);
  btn.classList.toggle("audio-on", audioPlaying);
  btn.textContent = audioPlaying ? "🔊 播报中" : "🎧 听早报";
  document.getElementById("audioPlayPauseBtn").textContent = audioPlaying ? "⏸ 暂停" : "▶ 继续";
  document.getElementById("audioRateBtn").textContent = `${audioRate}×`;
  modeBtn.style.display = hasStudioMp3() ? "inline-flex" : "none";

  if (audioMode === "mp3") {
    progRow.classList.add("show");
    modeBtn.textContent = "📋 逐条";
    const hl = (D.daily_digest && D.daily_digest.headline) ? D.daily_digest.headline : "今日 3 分钟全局早报";
    document.getElementById("audioTrackTitle").textContent = `🎙️ ${hl}`;
    document.getElementById("audioTrackSub").textContent = `${D.audio_voice || "信号早报 AI 主播"} · 支持手机锁屏后台播放`;
    const dur = isFinite(audioEl.duration) && audioEl.duration > 0 ? audioEl.duration : (D.audio_duration_sec || 120);
    const cur = audioEl.currentTime || 0;
    document.getElementById("audioCurTime").textContent = fmtMMSS(cur);
    document.getElementById("audioDurTime").textContent = fmtMMSS(dur);
    document.getElementById("audioSeek").value = dur > 0 ? String((cur / dur) * 100) : "0";
  } else {
    progRow.classList.remove("show");
    modeBtn.textContent = "🎙️ 主播";
    const item = audioQueue[audioIdx];
    if (item) {
      document.getElementById("audioTrackTitle").textContent = item.title;
      document.getElementById("audioTrackSub").textContent = `逐条朗读 · 第 ${audioIdx + 1} / ${audioQueue.length} 段`;
    }
  }
}
function startAudioPlaylist(list) {
  if (!list.length) { toast("暂无可播报内容"); return; }
  audioEl.pause();
  audioMode = "tts";
  audioQueue = list; audioIdx = 0; speakCurrent();
}
function stopAudio() {
  if ("speechSynthesis" in window) window.speechSynthesis.cancel();
  audioEl.pause();
  audioEl.currentTime = 0;
  delete audioEl.dataset.loadedSrc;
  audioPlaying = false; audioQueue = []; audioIdx = 0; syncAudioUI();
}

audioEl.addEventListener("timeupdate", () => { if (audioMode === "mp3") syncAudioUI(); });
audioEl.addEventListener("play", () => { if (audioMode === "mp3") { audioPlaying = true; syncAudioUI(); } });
audioEl.addEventListener("pause", () => { if (audioMode === "mp3") { audioPlaying = false; syncAudioUI(); } });
audioEl.addEventListener("ended", () => { if (audioMode === "mp3") { audioPlaying = false; syncAudioUI(); toast("✅ 今日 AI 语音早报播报完毕"); } });
document.getElementById("audioSeek").addEventListener("input", e => {
  if (audioMode === "mp3" && isFinite(audioEl.duration) && audioEl.duration > 0) {
    audioEl.currentTime = (Number(e.target.value) / 100) * audioEl.duration;
  }
});
document.getElementById("audioModeBtn").addEventListener("click", () => {
  if (audioMode === "mp3") startAudioPlaylist(buildBriefPlaylist());
  else startStudioMp3();
});
document.getElementById("audioBtn").addEventListener("click", () => {
  if (audioPlaying) { document.getElementById("audioBar").classList.add("open"); return; }
  if (hasStudioMp3()) startStudioMp3();
  else startAudioPlaylist(buildBriefPlaylist());
});
document.getElementById("playDigestBtn").addEventListener("click", () => {
  const dig = getActiveDigest();
  if (dig.summary) startAudioPlaylist([{ title: `${dig.heading}`, text: `${dig.headline}。${dig.summary}` }]);
});
document.getElementById("digestScopeBtn").addEventListener("click", () => {
  forceGlobalDigest = !forceGlobalDigest;
  renderDigest();
});
document.getElementById("audioPlayPauseBtn").addEventListener("click", () => {
  if (audioMode === "mp3") {
    if (audioEl.paused) audioEl.play().catch(() => {}); else audioEl.pause();
    return;
  }
  if (!("speechSynthesis" in window)) return;
  if (audioPlaying) { window.speechSynthesis.pause(); audioPlaying = false; syncAudioUI(); }
  else if (window.speechSynthesis.paused) { window.speechSynthesis.resume(); audioPlaying = true; syncAudioUI(); }
  else { speakCurrent(); }
});
document.getElementById("audioPrevBtn").addEventListener("click", () => {
  if (audioMode === "mp3") { audioEl.currentTime = Math.max(0, (audioEl.currentTime || 0) - 15); syncAudioUI(); return; }
  if (audioIdx > 0) { audioIdx--; speakCurrent(); }
});
document.getElementById("audioNextBtn").addEventListener("click", () => {
  if (audioMode === "mp3") { audioEl.currentTime = Math.min(audioEl.duration || 0, (audioEl.currentTime || 0) + 15); syncAudioUI(); return; }
  if (audioIdx + 1 < audioQueue.length) { audioIdx++; speakCurrent(); }
});
document.getElementById("audioRateBtn").addEventListener("click", () => {
  audioRate = RATES[(RATES.indexOf(audioRate) + 1) % RATES.length];
  if (audioMode === "mp3") { audioEl.playbackRate = audioRate; syncAudioUI(); }
  else if (audioPlaying) speakCurrent();
  else syncAudioUI();
});
document.getElementById("audioCloseBtn").addEventListener("click", stopAudio);

/* ---- Canvas High-Res Poster Generator (5-Story Brief + 3:4 Single-Story Social Card) ---- */
let posterMode = "brief"; // "brief" | "card"
let posterCardEventId = null;

function wrapCanvasText(ctx, text, maxW, maxLines = 3) {
  const chars = Array.from(String(text || ""));
  const lines = []; let cur = "";
  for (const ch of chars) {
    if (ctx.measureText(cur + ch).width > maxW && cur) {
      lines.push(cur); cur = ch;
      if (lines.length >= maxLines) break;
    } else cur += ch;
  }
  if (cur && lines.length < maxLines) lines.push(cur);
  if (lines.length === maxLines && chars.length > lines.join("").length) lines[maxLines - 1] = lines[maxLines - 1].slice(0, -1) + "…";
  return lines;
}
function renderSingleCardPosterPng(ev) {
  const disp = getEventDisplay(ev);
  const sig = computeSignal(ev, parseCustomKws(prefs.customKwRaw));
  const meta = CAT_META[ev.category] || { label: ev.category, short: ev.category };
  const W = 900, H = 1200, pad = 54, innerW = W - pad * 2;
  const light = posterLightMode;
  const C = light
    ? { bg: "#f4f7fb", surface: "#ffffff", border: "#d7e2ef", text: "#0f172a", muted: "#52637d", accent: "#0284c7", purple: "#7e22ce", amber: "#b45309", soft: "#e0f2fe", up: "#dc2626", down: "#15803d" }
    : { bg: "#070b14", surface: "#0f172a", border: "#233152", text: "#eef3fb", muted: "#8b9ec0", accent: "#38bdf8", purple: "#a855f7", amber: "#f59e0b", soft: "rgba(56,189,248,0.13)", up: "#f43f5e", down: "#22c55e" };
  const fb = '-apple-system, BlinkMacSystemFont, "PingFang SC", "Hiragino Sans GB", sans-serif';
  const canvas = document.createElement("canvas"); canvas.width = W; canvas.height = H;
  const ctx = canvas.getContext("2d");

  ctx.fillStyle = C.bg; ctx.fillRect(0, 0, W, H);
  // Top brand gradient ribbon
  const grad = ctx.createLinearGradient(0, 0, W, 0);
  grad.addColorStop(0, C.accent); grad.addColorStop(1, C.purple);
  ctx.fillStyle = grad; ctx.fillRect(0, 0, W, 12);

  // Main editorial card frame
  ctx.fillStyle = C.surface; ctx.strokeStyle = C.border; ctx.lineWidth = 2;
  ctx.beginPath(); ctx.roundRect(pad, 48, innerW, H - 180, 24); ctx.fill(); ctx.stroke();

  let y = 104;
  // Category + Sentiment + Time pill row
  ctx.fillStyle = C.accent; ctx.font = `800 22px ${fb}`;
  const sentTxt = ev.sentiment === "bullish" ? "  ·  📈 偏利好" : (ev.sentiment === "bearish" ? "  ·  📉 偏利空" : (ev.sentiment === "risk" ? "  ·  ⚠️ 风险警示" : ""));
  ctx.fillText(`⚡ 信号早报  ·  ${meta.label}${sentTxt}`, pad + 40, y);
  y += 38;
  ctx.fillStyle = C.muted; ctx.font = `600 20px ${fb}`;
  ctx.fillText(`${ev.source}  ·  ${fmtExactTime(ev.published_ts) || D.generated_at} (GMT+8)${(ev.unique_sources || 1) >= 2 ? `  ·  🔥 ${ev.count} 篇跨源交叉验证` : ""}`, pad + 40, y);

  y += 56;
  // Bold headline (up to 3 lines)
  ctx.fillStyle = C.text; ctx.font = `900 40px ${fb}`;
  const titleLines = wrapCanvasText(ctx, disp.primaryTitle, innerW - 80, 3);
  titleLines.forEach(ln => { ctx.fillText(ln, pad + 40, y); y += 56; });

  // Original EN subtitle if available
  if (ev.lang === "en" && ev.title_zh && ev.title) {
    y += 4;
    ctx.fillStyle = C.muted; ctx.font = `500 21px ${fb}`;
    const enLines = wrapCanvasText(ctx, ev.title, innerW - 80, 2);
    enLines.forEach(ln => { ctx.fillText(ln, pad + 40, y); y += 30; });
  }

  // Highlighted Impact Callout Box
  if (ev.impact_zh) {
    y += 22;
    ctx.font = `700 25px ${fb}`;
    const impLines = wrapCanvasText(ctx, ev.impact_zh, innerW - 120, 3);
    const boxH = 54 + impLines.length * 36 + 18;
    ctx.fillStyle = C.soft; ctx.strokeStyle = C.accent; ctx.lineWidth = 2;
    ctx.beginPath(); ctx.roundRect(pad + 36, y, innerW - 72, boxH, 16); ctx.fill(); ctx.stroke();
    ctx.fillStyle = C.accent; ctx.font = `800 21px ${fb}`;
    ctx.fillText("💡 核心影响", pad + 60, y + 36);
    ctx.fillStyle = C.text; ctx.font = `700 25px ${fb}`;
    impLines.forEach((ln, k) => ctx.fillText(ln, pad + 60, y + 76 + k * 36));
    y += boxH + 26;
  } else {
    y += 24;
  }

  // Bullets or Editorial Snippet
  if (ev.bullets_zh && ev.bullets_zh.length) {
    ctx.fillStyle = C.accent; ctx.font = `800 21px ${fb}`;
    ctx.fillText("📖 30 秒核心事实要点", pad + 40, y);
    y += 38;
    ctx.fillStyle = C.text; ctx.font = `500 24px ${fb}`;
    ev.bullets_zh.slice(0, 3).forEach((b, idx) => {
      const bLines = wrapCanvasText(ctx, `${idx + 1}. ${b}`, innerW - 88, 2);
      bLines.forEach(ln => { if (y < H - 210) { ctx.fillText(ln, pad + 44, y); y += 36; } });
      y += 10;
    });
  } else if (disp.snippet && disp.snippet !== disp.primaryTitle) {
    ctx.fillStyle = C.muted; ctx.font = `500 24px ${fb}`;
    const sLines = wrapCanvasText(ctx, disp.snippet, innerW - 84, 6);
    sLines.forEach(ln => { if (y < H - 210) { ctx.fillText(ln, pad + 40, y); y += 38; } });
  }

  // Bottom tags inside card
  const ents = (ev.entities || []).slice(0, 4).map(e => `#${e}`).join("   ");
  ctx.fillStyle = C.muted; ctx.font = `700 20px ${fb}`;
  ctx.fillText(`${ents ? ents + "   ·   " : ""}推荐分 Signal ${sig.score.toFixed(1)}`, pad + 40, H - 165);

  // Brand footer outside card
  ctx.fillStyle = C.accent; ctx.font = `900 24px ${fb}`;
  ctx.fillText("⚡ 信号早报 · 全球 116 源 13 板块实时双语精译", pad, H - 78);
  ctx.fillStyle = C.muted; ctx.font = `600 20px ${fb}`;
  ctx.fillText(`完整原文与 AI 语音早报 👉 ${SITE_HOST}`, pad, H - 42);

  const url = canvas.toDataURL("image/png");
  document.getElementById("posterModalTitle").textContent = "🃏 单条热点 3:4 社交卡片（保存发小红书 / 朋友圈 / 微信群）";
  document.getElementById("posterImg").src = url;
  const dl = document.getElementById("posterDownloadLink");
  dl.href = url; dl.download = `signal-card-${ev.id}.png`;
}
function openSingleCardPoster(id) {
  const ev = findEventById(id);
  if (!ev) return;
  posterMode = "card";
  posterCardEventId = id;
  posterLightMode = themeMode !== "dark";
  renderSingleCardPosterPng(ev);
  document.getElementById("posterModal").classList.add("open");
}
function renderStatsCardPosterPng() {
  const logs = loadReadStats();
  const st = D.stats || {};
  const todayNoise = (st.ads_filtered || 0) + (st.duplicates_collapsed || 0);
  const readCount = logs.length || readIds.size;
  const personalNoise = logs.reduce((s, x) => s + Number(x.noise || 3), 0);
  const totalNoiseBlocked = Math.max(todayNoise, personalNoise + todayNoise);
  const minsSaved = Math.max(15, Math.round(totalNoiseBlocked * 0.16 + readCount * 2.5));
  const savedCnt = Object.keys(savedMap).length;
  const top5 = getVisibleEvents("signal", true).slice(0, 5);
  const top5Done = top5.filter(({ ev }) => readIds.has(ev.id)).length;

  // Build top 4 category distribution (from user's 7-day read log, or fallback to user's subscribed / top channels)
  const catCounts = {};
  for (const row of logs) catCounts[row.cat] = (catCounts[row.cat] || 0) + 1;
  let catEntries = Object.entries(catCounts).sort((a, b) => b[1] - a[1]).slice(0, 4);
  if (!catEntries.length) {
    const fallbackCats = (prefs.favTopics && prefs.favTopics.length) ? prefs.favTopics.slice(0, 4) : ["finance", "ai_tech", "ev_auto", "world"];
    catEntries = fallbackCats.map(c => [c, (D.events || []).filter(e => e.category === c).length || 12]);
  }
  const topCat = catEntries[0] ? catEntries[0][0] : "finance";
  const PERSONA_MAP = {
    finance: ["宏观资本捕手", "紧盯利率、汇率与全球核心资产定价权"],
    ai_tech: ["AI 前沿哨兵", "抢先一步穿透算力、大模型与智能体浪潮"],
    ev_auto: ["智驾硬核观察家", "聚焦新能源出海、电池迭代与端到端自动驾驶"],
    dev_sec: ["全栈极客猎手", "一手掌握开源生态、架构演进与安全告警"],
    startup: ["创投趋势捕手", "追踪全球独角兽融资与高增长出海航道"],
    crypto: ["链上周期猎手", "用跨源信号过滤市场杂音与情绪波动"],
    world: ["地缘战略观察家", "站在全球视野穿透宏大叙事与博弈脉络"],
    science: ["硬核科学探索者", "跨越生命科学、深空探测与前沿突破"],
    cn: ["中国商业洞察家", "把握产业链核心动向与一线商业变局"],
    gadgets: ["效率数码玩家", "只关注真正能提升生产力的硬核好物"],
    gaming: ["互动娱乐鉴赏家", "第一时间锁定大作动向与游戏产业风向"],
    health: ["主动健康践行者", "基于循证研究迭代睡眠、营养与长寿策略"],
    sports: ["焦点赛事资深粉", "一屏直击全球顶级联赛与关键战报"],
  };
  const [personaTitle, personaSub] = PERSONA_MAP[topCat] || ["高信号信息捕手", "拒绝算法投喂，用 3 分钟掌控全球核心动态"];

  const W = 900, H = 1200, pad = 54, innerW = W - pad * 2;
  const light = posterLightMode;
  const C = light
    ? { bg: "#f4f7fb", surface: "#ffffff", card2: "#f1f5f9", border: "#d7e2ef", text: "#0f172a", muted: "#52637d", accent: "#0284c7", purple: "#7e22ce", green: "#15803d", amber: "#b45309" }
    : { bg: "#070b14", surface: "#0f172a", card2: "#162038", border: "#233152", text: "#eef3fb", muted: "#8b9ec0", accent: "#38bdf8", purple: "#a855f7", green: "#22c55e", amber: "#f59e0b" };
  const fb = '-apple-system, BlinkMacSystemFont, "PingFang SC", "Hiragino Sans GB", sans-serif';
  const canvas = document.createElement("canvas"); canvas.width = W; canvas.height = H;
  const ctx = canvas.getContext("2d");

  ctx.fillStyle = C.bg; ctx.fillRect(0, 0, W, H);
  const grad = ctx.createLinearGradient(0, 0, W, 0);
  grad.addColorStop(0, C.accent); grad.addColorStop(0.55, C.purple); grad.addColorStop(1, C.amber);
  ctx.fillStyle = grad; ctx.fillRect(0, 0, W, 14);

  // Main Card Container
  ctx.fillStyle = C.surface; ctx.strokeStyle = C.border; ctx.lineWidth = 2;
  ctx.beginPath(); ctx.roundRect(pad, 48, innerW, H - 178, 24); ctx.fill(); ctx.stroke();

  let y = 104;
  ctx.fillStyle = C.accent; ctx.font = `800 22px ${fb}`;
  ctx.fillText("⚡ SIGNAL BRIEF  ·  个人每周信息提纯战绩卡", pad + 40, y);
  y += 36;
  ctx.fillStyle = C.muted; ctx.font = `600 19px ${fb}`;
  ctx.fillText(`统计周期：近 7 天  ·  截至 ${D.date || new Date().toISOString().slice(0, 10)}  ·  今日必读 ${top5Done}/${top5.length || 5}`, pad + 40, y);

  // Persona Banner
  y += 42;
  ctx.fillStyle = C.card2; ctx.strokeStyle = C.accent; ctx.lineWidth = 2;
  ctx.beginPath(); ctx.roundRect(pad + 36, y, innerW - 72, 134, 18); ctx.fill(); ctx.stroke();
  ctx.fillStyle = C.amber; ctx.font = `800 20px ${fb}`;
  ctx.fillText("🏆 我的信息雷达画像", pad + 62, y + 38);
  ctx.fillStyle = C.text; ctx.font = `900 42px ${fb}`;
  ctx.fillText(personaTitle, pad + 62, y + 88);
  ctx.fillStyle = C.muted; ctx.font = `600 20px ${fb}`;
  ctx.fillText(personaSub, pad + 62, y + 118);

  // 3 KPI Boxes
  y += 164;
  const kpiW = (innerW - 72 - 28) / 3;
  const kpis = [
    { lbl: "近 7 天精读信号", val: `${readCount}`, unit: "篇", col: C.accent },
    { lbl: "累计拦截重复/广告", val: `${totalNoiseBlocked}`, unit: "条", col: C.amber },
    { lbl: "估算省下刷屏时间", val: `${minsSaved}`, unit: "分钟", col: C.green },
  ];
  kpis.forEach((k, i) => {
    const x = pad + 36 + i * (kpiW + 14);
    ctx.fillStyle = C.card2; ctx.strokeStyle = C.border; ctx.lineWidth = 1.5;
    ctx.beginPath(); ctx.roundRect(x, y, kpiW, 136, 16); ctx.fill(); ctx.stroke();
    ctx.fillStyle = C.muted; ctx.font = `700 18px ${fb}`;
    ctx.fillText(k.lbl, x + 20, y + 38);
    ctx.fillStyle = k.col; ctx.font = `900 46px ${fb}`;
    ctx.fillText(k.val, x + 20, y + 96);
    const valW = ctx.measureText(k.val).width;
    ctx.fillStyle = C.muted; ctx.font = `700 20px ${fb}`;
    ctx.fillText(k.unit, x + 26 + valW, y + 94);
  });

  // Top 4 Category Radar Bars
  y += 174;
  ctx.fillStyle = C.text; ctx.font = `800 24px ${fb}`;
  ctx.fillText(logs.length ? "📊 你的核心关注领域分布" : "📊 你的订阅频道信号分布", pad + 40, y);
  y += 38;
  const maxVal = Math.max(1, ...catEntries.map(x => x[1]));
  const barColors = [C.accent, C.purple, C.green, C.amber];
  catEntries.forEach(([cat, val], idx) => {
    const label = (CAT_META[cat] && CAT_META[cat].label) || cat;
    const barX = pad + 210;
    const barMaxW = innerW - 320;
    const fillW = Math.max(36, Math.round((val / maxVal) * barMaxW));
    ctx.fillStyle = C.text; ctx.font = `700 20px ${fb}`;
    ctx.fillText(label, pad + 40, y + 24);
    ctx.fillStyle = C.card2;
    ctx.beginPath(); ctx.roundRect(barX, y + 4, barMaxW, 28, 14); ctx.fill();
    ctx.fillStyle = barColors[idx % barColors.length];
    ctx.beginPath(); ctx.roundRect(barX, y + 4, fillW, 28, 14); ctx.fill();
    ctx.fillStyle = C.muted; ctx.font = `700 19px ${fb}`;
    ctx.fillText(`${val} ${logs.length ? "篇" : "条"}`, barX + barMaxW + 14, y + 25);
    y += 52;
  });

  // Bottom editorial quote inside card
  y = Math.max(y + 24, H - 275);
  ctx.fillStyle = C.card2; ctx.strokeStyle = C.border; ctx.lineWidth = 1.5;
  ctx.beginPath(); ctx.roundRect(pad + 36, y, innerW - 72, 104, 16); ctx.fill(); ctx.stroke();
  ctx.fillStyle = C.text; ctx.font = `600 22px ${fb}`;
  const quote = `“本轮已从 ${D.feeds_ok || 102} 个全球信源中汇集 ${st.unique_events || 0} 个事件 · 收藏夹已沉淀 ${savedCnt} 条高价值情报。”`;
  const qLines = wrapCanvasText(ctx, quote, innerW - 124, 2);
  qLines.forEach((ln, k) => ctx.fillText(ln, pad + 60, y + 42 + k * 34));

  // Brand footer outside card
  ctx.fillStyle = C.accent; ctx.font = `900 24px ${fb}`;
  ctx.fillText("⚡ 信号早报 · 全球 116 源 13 板块实时双语精译", pad, H - 78);
  ctx.fillStyle = C.muted; ctx.font = `600 20px ${fb}`;
  ctx.fillText(`每天 3 分钟掌握高信号全球情报 👉 ${SITE_HOST}`, pad, H - 42);

  const url = canvas.toDataURL("image/png");
  document.getElementById("posterModalTitle").textContent = "🏆 我的每周信息提纯战绩卡（保存发朋友圈 / 小红书）";
  document.getElementById("posterImg").src = url;
  const dl = document.getElementById("posterDownloadLink");
  dl.href = url; dl.download = `signal-stats-${D.date || "weekly"}.png`;
}
function openStatsPosterModal() {
  posterMode = "stats";
  posterLightMode = themeMode !== "dark";
  renderStatsCardPosterPng();
  document.getElementById("posterModal").classList.add("open");
}
function renderActivePoster() {
  if (posterMode === "stats") {
    renderStatsCardPosterPng();
    return;
  }
  if (posterMode === "card" && posterCardEventId) {
    const ev = findEventById(posterCardEventId);
    if (ev) { renderSingleCardPosterPng(ev); return; }
  }
  posterMode = "brief";
  document.getElementById("posterModalTitle").textContent = "🖼️ 今日早报长图海报（保存发微信群 / 朋友圈）";
  renderPosterPng();
}
function renderPosterPng() {
  const top5 = getVisibleEvents("signal").slice(0, 5);
  const dig = getActiveDigest();
  const mkt = (D.market_ticker || []).slice(0, 6);
  const W = 900, pad = 46, cardW = W - pad * 2;
  const light = posterLightMode;
  const C = light
    ? { bg: "#f4f7fb", surface: "#ffffff", border: "#d7e2ef", text: "#0f172a", muted: "#52637d", accent: "#0284c7", amber: "#b45309", soft: "#e0f2fe", up: "#dc2626", down: "#15803d" }
    : { bg: "#070b14", surface: "#0f172a", border: "#233152", text: "#eef3fb", muted: "#8b9ec0", accent: "#38bdf8", amber: "#f59e0b", soft: "rgba(56,189,248,0.13)", up: "#f43f5e", down: "#22c55e" };

  const tmp = document.createElement("canvas").getContext("2d");
  const fb = '-apple-system, BlinkMacSystemFont, "PingFang SC", "Hiragino Sans GB", sans-serif';
  let y = mkt.length ? 236 : 172;
  let digLines = [];
  if (dig.summary) { tmp.font = `500 22px ${fb}`; digLines = wrapCanvasText(tmp, dig.summary, cardW - 44, 5); y += 72 + digLines.length * 32 + 24; }
  const layouts = top5.map(({ ev, sig }) => {
    const title = (ev.lang === "en" && ev.title_zh) ? ev.title_zh : ev.title;
    tmp.font = `800 24px ${fb}`; const tLines = wrapCanvasText(tmp, title, cardW - 68, 2);
    tmp.font = `500 19px ${fb}`; const iLines = ev.impact_zh ? wrapCanvasText(tmp, "💡 " + ev.impact_zh, cardW - 68, 2) : [];
    const h = 34 + tLines.length * 34 + (iLines.length ? iLines.length * 27 + 8 : 0) + 32;
    y += h + 14; return { ev, sig, tLines, iLines, h };
  });
  const H = Math.max(840, y + 110);
  const canvas = document.createElement("canvas"); canvas.width = W; canvas.height = H;
  const ctx = canvas.getContext("2d");
  ctx.fillStyle = C.bg; ctx.fillRect(0, 0, W, H);

  ctx.fillStyle = C.accent; ctx.font = `800 19px ${fb}`; ctx.fillText("⚡ SIGNAL BRIEF · 全球多主题实时中文早报", pad, 60);
  ctx.fillStyle = C.text; ctx.font = `900 38px ${fb}`; ctx.fillText(dig.headline ? dig.headline.slice(0, 20) : "今日高信号早报速览", pad, 108);
  ctx.fillStyle = C.muted; ctx.font = `600 19px ${fb}`; ctx.fillText(`${D.generated_at} (GMT+8)  ·  ${D.feeds_ok} 实时源  ·  13 板块双语`, pad, 142);

  let curY = 166;
  if (mkt.length) {
    ctx.fillStyle = C.surface; ctx.strokeStyle = C.border; ctx.lineWidth = 1.5;
    ctx.beginPath(); ctx.roundRect(pad, curY, cardW, 52, 12); ctx.fill(); ctx.stroke();
    const step = cardW / mkt.length;
    mkt.forEach((m, i) => {
      const mx = pad + i * step + 12;
      ctx.fillStyle = C.muted; ctx.font = `700 14px ${fb}`; ctx.fillText(m.label, mx, curY + 21);
      ctx.fillStyle = m.pct >= 0 ? C.up : C.down; ctx.font = `800 16px ${fb}`;
      ctx.fillText(`${m.pct >= 0 ? "▲" : "▼"}${Math.abs(m.pct).toFixed(2)}%`, mx, curY + 42);
    });
    curY += 68;
  }
  if (digLines.length) {
    const bh = 54 + digLines.length * 32 + 14;
    ctx.fillStyle = C.soft; ctx.strokeStyle = C.accent; ctx.lineWidth = 1.8;
    ctx.beginPath(); ctx.roundRect(pad, curY, cardW, bh, 15); ctx.fill(); ctx.stroke();
    ctx.fillStyle = C.accent; ctx.font = `800 19px ${fb}`; ctx.fillText(dig.heading, pad + 20, curY + 33);
    ctx.fillStyle = C.text; ctx.font = `500 22px ${fb}`;
    digLines.forEach((ln, k) => ctx.fillText(ln, pad + 20, curY + 66 + k * 32));
    curY += bh + 20;
  }
  layouts.forEach((it, idx) => {
    ctx.fillStyle = C.surface; ctx.strokeStyle = C.border; ctx.lineWidth = 1.5;
    ctx.beginPath(); ctx.roundRect(pad, curY, cardW, it.h, 14); ctx.fill(); ctx.stroke();
    ctx.fillStyle = C.amber; ctx.font = `900 24px ${fb}`; ctx.fillText(String(idx + 1).padStart(2, "0"), pad + 18, curY + 40);
    ctx.fillStyle = C.text; ctx.font = `800 24px ${fb}`;
    it.tLines.forEach((ln, k) => ctx.fillText(ln, pad + 56, curY + 40 + k * 34));
    let sy = curY + 40 + it.tLines.length * 34 + 3;
    if (it.iLines.length) {
      ctx.fillStyle = C.accent; ctx.font = `600 19px ${fb}`;
      it.iLines.forEach((ln, k) => ctx.fillText(ln, pad + 56, sy + k * 27));
      sy += it.iLines.length * 27 + 5;
    }
    ctx.fillStyle = C.muted; ctx.font = `600 17px ${fb}`;
    const meta = CAT_META[it.ev.category] || { short: it.ev.category };
    ctx.fillText(`${meta.short} · ${it.ev.source}${(it.ev.count || 1) >= 2 ? ` · 🔥${it.ev.count}篇` : ""} · 推荐分 ${it.sig.score.toFixed(1)}`, pad + 56, sy + 12);
    curY += it.h + 14;
  });
  ctx.fillStyle = C.border; ctx.fillRect(pad, curY + 10, cardW, 1.5);
  ctx.fillStyle = C.accent; ctx.font = `800 21px ${fb}`; ctx.fillText(`👉 实时双语交互版：${SITE_HOST}`, pad, curY + 48);
  ctx.fillStyle = C.muted; ctx.font = `500 17px ${fb}`; ctx.fillText("每 30 分钟准点更新 · 支持语音播报 & 手机添加主屏幕", pad, curY + 78);

  const url = canvas.toDataURL("image/png");
  document.getElementById("posterImg").src = url;
  const dl = document.getElementById("posterDownloadLink");
  dl.href = url; dl.download = `signal-brief-${D.date || "today"}.png`;
}

/* ---- Share, Export, Filter Tray & Menu Events ---- */
function buildWechatShareText(items, heading) {
  const dig = getActiveDigest();
  const lines = [`📰 ${heading}（${D.generated_at}）`, `━━━━━━━━━━━━━━━━`];
  if (dig.summary) lines.push(`${dig.heading}：${dig.summary}`, ``);
  items.forEach(({ ev }, i) => {
    const meta = CAT_META[ev.category] || { short: ev.category };
    const t = (ev.lang === "en" && ev.title_zh) ? ev.title_zh : ev.title;
    lines.push(`${i + 1}. 【${meta.short}】${t}${(ev.unique_sources || 1) >= 2 ? ` 🔥${ev.count}篇` : ""}`);
    if (ev.impact_zh) lines.push(`   💡 ${ev.impact_zh}`);
    lines.push(`   来源：${ev.source} | ${ev.url}`);
  });
  lines.push(`━━━━━━━━━━━━━━━━`, `👉 完整双语版：${SITE_BASE_URL}/`);
  return lines.join("\n");
}

const moreMenu = document.getElementById("moreMenu");
document.getElementById("moreBtn").addEventListener("click", e => { e.stopPropagation(); moreMenu.classList.toggle("open"); });
document.addEventListener("click", () => moreMenu.classList.remove("open"));
moreMenu.addEventListener("click", e => { if (e.target.tagName !== "SELECT") moreMenu.classList.remove("open"); });

document.getElementById("filterToggleBtn").addEventListener("click", () => {
  const tray = document.getElementById("filterTray");
  const open = tray.classList.toggle("open");
  const btn = document.getElementById("filterToggleBtn");
  btn.classList.toggle("open", open);
  btn.setAttribute("aria-expanded", String(open));
});
document.getElementById("clearFiltersBtn").addEventListener("click", () => {
  depthFilter = "all"; transMode = "bi"; srcLang = "all"; timeWinHours = 0; onlyNew = false; hideRead = false; multiOnly = false;
  localStorage.setItem(TRANS_KEY, transMode);
  renderTabs(); renderList(true); toast("↺ 已清空全部筛选");
});
document.getElementById("prefCustomToggle").addEventListener("click", () => {
  const body = document.getElementById("prefCustomBody");
  const open = body.classList.toggle("open");
  document.getElementById("prefCustomArrow").textContent = open ? "▴" : "▾";
});

document.getElementById("posterBtn").addEventListener("click", () => {
  posterMode = "brief";
  posterLightMode = themeMode !== "dark";
  renderActivePoster(); document.getElementById("posterModal").classList.add("open");
});
document.getElementById("closePosterBtn").addEventListener("click", () => document.getElementById("posterModal").classList.remove("open"));
document.getElementById("posterModal").addEventListener("click", e => { if (e.target.id === "posterModal") e.target.classList.remove("open"); });
document.getElementById("posterThemeToggleBtn").addEventListener("click", () => { posterLightMode = !posterLightMode; renderActivePoster(); });

/* ---- Multi-Channel Subscription Hub (Cloudflare D1 + Resend / Telegram / RSS / Podcast) ---- */
function renderSubTopicGrid() {
  const grid = document.getElementById("subTopicGrid");
  if (!grid) return;
  const allOn = subSelectedTopics.length === 0;
  grid.innerHTML = `<button type="button" class="topic-chip ${allOn ? "fav" : ""}" data-sub-t="all">${allOn ? "✓ " : ""}🌐 全 13 频道综合</button>` +
    TOPIC_ORDER.map(t => {
      const on = subSelectedTopics.includes(t);
      return `<button type="button" class="topic-chip ${on ? "fav" : ""}" data-sub-t="${t}">${on ? "✓ " : ""}${CAT_META[t].short}</button>`;
    }).join("");
  grid.querySelectorAll("[data-sub-t]").forEach(btn => btn.addEventListener("click", () => {
    const t = btn.dataset.subT;
    if (t === "all") subSelectedTopics = [];
    else {
      const idx = subSelectedTopics.indexOf(t);
      if (idx >= 0) subSelectedTopics.splice(idx, 1); else subSelectedTopics.push(t);
    }
    renderSubTopicGrid();
  }));
}
function renderSubTgCard() {
  const card = document.getElementById("subTgCard");
  if (!card) return;
  if (TELEGRAM_CHANNEL_URL) {
    card.innerHTML = `
      <div>
        <strong style="font-size:13px;">✈️ Telegram 实时快讯与语音频道</strong>
        <div style="font-size:11.6px;color:var(--muted);">每 30 分钟多源突发快讯 + 每日 08:30 图文晨报与 3 分钟 MP3 语音播报。</div>
      </div>
      <a class="btn accent" href="${esc(TELEGRAM_CHANNEL_URL)}" target="_blank" rel="noopener noreferrer" style="padding:5px 12px;font-size:12px;">加入频道 ↗</a>
    `;
  } else {
    card.innerHTML = `
      <div>
        <strong style="font-size:13px;">✈️ Telegram 频道实时推送（就绪）</strong>
        <div style="font-size:11.6px;color:var(--muted);">支持每 30 分钟多源突发快讯 + 每日 08:30 图文及 MP3 语音早报推送（配置公开频道链接后此处自动点亮直达按钮）。</div>
      </div>
      <span class="tag-chip accent">已接入引擎</span>
    `;
  }
  const curRss = document.getElementById("subModalCurRss");
  if (curRss) {
    if (activeCat !== "all" && activeCat !== "saved" && CAT_META[activeCat]) {
      curRss.style.display = "inline-flex";
      curRss.href = `./rss-${activeCat}.xml`;
      curRss.textContent = `${CAT_META[activeCat].short} RSS ↗`;
    } else {
      curRss.style.display = "none";
    }
  }
}
function switchSubTab(tab) {
  document.querySelectorAll("#subModal [data-subtab]").forEach(b => b.classList.toggle("active", b.dataset.subtab === tab));
  document.getElementById("subPaneEmail").style.display = tab === "email" ? "block" : "none";
  document.getElementById("subPaneChannels").style.display = tab === "channels" ? "flex" : "none";
}
function openSubModal(tab = "email") {
  subSelectedTopics = [...(prefs.favTopics || [])];
  renderSubTopicGrid();
  renderSubTgCard();
  switchSubTab(tab);
  document.getElementById("modalSubMsg").textContent = "";
  document.getElementById("subModal").classList.add("open");
}
function closeSubModal() {
  document.getElementById("subModal").classList.remove("open");
}
async function submitEmailSubscription(email, topicsArr, source, msgEl, btnEl) {
  const clean = String(email || "").trim();
  if (!clean || !clean.includes("@")) {
    if (msgEl) msgEl.textContent = "⚠️ 请输入有效的电子邮箱地址";
    return;
  }
  if (btnEl) btnEl.disabled = true;
  if (msgEl) msgEl.textContent = "⏳ 正在安全登记订阅...";
  try {
    const resp = await fetch(`${SUBSCRIBE_API_BASE}/subscribe`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        email: clean,
        topics: (topicsArr && topicsArr.length) ? topicsArr : "all",
        lang: transMode,
        source,
      }),
    });
    const j = await resp.json().catch(() => ({}));
    if (resp.ok && j.ok) {
      if (msgEl) msgEl.textContent = j.message || "✅ 订阅成功！";
      toast("📬 订阅成功！每日 08:00 准点送达");
      if (Number(j.active_subscribers || 0) > 0) {
        const badge = document.getElementById("subCountBadge");
        if (badge) badge.textContent = `${j.active_subscribers} 位读者已订`;
      }
    } else {
      if (msgEl) msgEl.textContent = `⚠️ ${j.error || "订阅暂不可用，请稍后重试"}`;
    }
  } catch (_) {
    if (msgEl) msgEl.textContent = "⚠️ 网络暂不可达，请稍后再试";
  } finally {
    if (btnEl) btnEl.disabled = false;
  }
}
document.getElementById("openSubBtn").addEventListener("click", () => openSubModal("email"));
document.getElementById("subMenuBtn").addEventListener("click", () => openSubModal("email"));
document.getElementById("openSubMoreBtn").addEventListener("click", () => openSubModal("channels"));
document.getElementById("closeSubBtn").addEventListener("click", closeSubModal);
document.getElementById("subModal").addEventListener("click", e => { if (e.target.id === "subModal") closeSubModal(); });
document.querySelectorAll("#subModal [data-subtab]").forEach(b => b.addEventListener("click", () => switchSubTab(b.dataset.subtab)));
document.getElementById("sideSubForm").addEventListener("submit", e => {
  e.preventDefault();
  submitEmailSubscription(
    document.getElementById("sideSubEmail").value,
    prefs.favTopics || [],
    "sidebar",
    document.getElementById("sideSubMsg"),
    document.getElementById("sideSubBtn")
  );
});
document.getElementById("modalSubForm").addEventListener("submit", e => {
  e.preventDefault();
  submitEmailSubscription(
    document.getElementById("modalSubEmail").value,
    subSelectedTopics,
    "modal",
    document.getElementById("modalSubMsg"),
    document.getElementById("modalSubBtn")
  );
});
if (IS_STANDALONE_APP && location.protocol.startsWith("http")) {
  fetch(`${SUBSCRIBE_API_BASE}/health`)
    .then(r => r.ok ? r.json() : null)
    .then(j => {
      if (j && Number(j.active_subscribers || 0) > 0) {
        const badge = document.getElementById("subCountBadge");
        if (badge) badge.textContent = `${j.active_subscribers} 位读者已订`;
      }
    })
    .catch(() => {});
}

document.getElementById("copyTop5Btn").addEventListener("click", async () => {
  try { await navigator.clipboard.writeText(buildWechatShareText(getVisibleEvents("signal", true).slice(0, 5), "今日 5 大必看早报")); toast("📤 已复制 5 大必看，直接粘贴发群！"); } catch (_) {}
});
document.getElementById("copyWechatBtn").addEventListener("click", async () => {
  try { await navigator.clipboard.writeText(buildWechatShareText(getVisibleEvents().slice(0, 10), "信号早报精选 Top 10")); toast("📤 已复制微信/飞书群早报 Top 10！"); } catch (_) {}
});
document.getElementById("copyLlmBtn").addEventListener("click", async () => {
  const top15 = getVisibleEvents().slice(0, 15).map(({ ev, sig }, i) => {
    const t = (ev.lang === "en" && ev.title_zh) ? `${ev.title_zh} (${ev.title})` : ev.title;
    return `${i + 1}. [${ev.source} | ${sig.score.toFixed(1)}] ${t}\n   ${ev.impact_zh || ev.snippet_zh || ev.snippet}`;
  }).join("\n");
  try { await navigator.clipboard.writeText("请基于以下去重后的今日 Top 15 高信号事件，生成一份 300 字以内的核心投资与行业观察：\n\n" + top15); toast("🤖 已复制 Top 15 提示词，发给 AI 省 95% Token！"); } catch (_) {}
});
async function copyMcpConfig() {
  const cfg = JSON.stringify({ mcpServers: { "signal-brief": { url: "https://signal-brief-mcp.signal-brief-ctang.workers.dev/mcp" } } }, null, 2);
  try { await navigator.clipboard.writeText(cfg); toast("🔌 已复制 Remote MCP 配置，可直接粘贴至 Claude / Cursor / OpenClaw！"); } catch (_) {}
}
function sendEventToObsidian(ev) {
  const disp = getEventDisplay(ev);
  const dt = D.date || new Date().toISOString().slice(0, 10);
  const tags = (ev.entities || []).slice(0, 5).map(e => `#${e.replace(/\s+/g, "_")}`).join(" ");
  const aiAns = (document.getElementById("inlineAiBody") && document.getElementById("inlineAiBody").textContent || "").trim();
  const lines = [
    "---",
    `source: "${String(ev.source || "").replace(/"/g, "'")}"`,
    `date: ${dt}`,
    `url: ${ev.url || ""}`,
    `signal_score: ${Number(ev.signal_score || 0).toFixed(1)}`,
    `category: ${ev.category || ""}`,
    "---",
    "",
    `# ${disp.primaryTitle}`,
    "",
    ev.lang === "en" && ev.title_zh ? `> Original: ${ev.title}` : "",
    tags ? `**标签**：${tags}` : "",
    ev.impact_zh ? `\n## 💡 核心影响\n${ev.impact_zh}` : "",
    ev.angles_zh ? `\n## ⚖️ 多源视角对比\n${ev.angles_zh}` : "",
    (ev.bullets_zh && ev.bullets_zh.length) ? `\n## 📖 核心事实要点\n${ev.bullets_zh.map(b => `- ${b}`).join("\n")}` : "",
    (disp.snippet && disp.snippet !== disp.primaryTitle) ? `\n## 摘要\n${disp.snippet}` : "",
    aiAns ? `\n## 🧠 AI 深度追问结论\n${aiAns}` : "",
    `\n---\n来源：[${ev.source}](${ev.url}) · 摘自 [信号早报](${SITE_BASE_URL}/)`,
  ].filter(Boolean).join("\n");
  const noteName = `信号早报-${dt}-${disp.primaryTitle.replace(/[\\/:*?"<>|]/g, "").slice(0, 32)}`;
  try { navigator.clipboard.writeText(lines).catch(() => {}); } catch (_) {}
  window.location.href = `obsidian://new?name=${encodeURIComponent(noteName)}&content=${encodeURIComponent(lines)}`;
  toast("🟣 已唤起 Obsidian 新建笔记（同时已复制 Markdown 备份）！");
}
document.getElementById("copyMcpCfgBtn").addEventListener("click", copyMcpConfig);
document.getElementById("exportObsidianSavedBtn").addEventListener("click", () => {
  const items = Object.values(savedMap);
  if (!items.length) { toast("收藏夹目前为空，先点卡片上的 ☆ 收藏吧"); return; }
  const dt = new Date().toISOString().slice(0, 10);
  const md = [`# 信号早报 · 收藏精选 (${dt})`, ""].concat(
    items.map((ev, i) => `${i + 1}. **[${ev.source}] [${ev.title_zh || ev.title}](${ev.url})**` + (ev.impact_zh ? `\n   - 💡 ${ev.impact_zh}` : "") + (ev.angles_zh ? `\n   - ⚖️ ${ev.angles_zh}` : ""))
  ).join("\n");
  try { navigator.clipboard.writeText(md).catch(() => {}); } catch (_) {}
  window.location.href = `obsidian://new?name=${encodeURIComponent(`信号早报-收藏-${dt}`)}&content=${encodeURIComponent(md)}`;
  toast(`🟣 已唤起 Obsidian 写入 ${items.length} 条收藏（同时已复制 Markdown）！`);
});

document.getElementById("exportSavedMdBtn").addEventListener("click", async () => {
  const items = Object.values(savedMap);
  if (!items.length) { toast("收藏夹目前为空，先点卡片上的 ☆ 收藏吧"); return; }
  const md = [`# 信号早报 · 我的收藏 (${new Date().toISOString().slice(0, 10)})`, ""].concat(
    items.map((ev, i) => `${i + 1}. **[${ev.source}] [${ev.title_zh || ev.title}](${ev.url})**` + (ev.impact_zh ? `\n   - 💡 ${ev.impact_zh}` : ""))
  ).join("\n");
  try { await navigator.clipboard.writeText(md); toast(`📋 已导出 ${items.length} 条收藏为 Markdown，可直接贴进 Notion / Obsidian！`); } catch (_) {}
});

document.getElementById("fontSizeBtn").addEventListener("click", toggleFontSize);
document.getElementById("statsToggleBtn").addEventListener("click", () => document.getElementById("statsDrawer").classList.toggle("open"));
document.getElementById("closeStatsBtn").addEventListener("click", () => document.getElementById("statsDrawer").classList.remove("open"));
document.getElementById("closeHealthBtn").addEventListener("click", () => document.getElementById("healthPanel").classList.remove("open"));
document.getElementById("signalInfoBtn").addEventListener("click", () => document.getElementById("signalInfoPanel").classList.toggle("open"));
document.getElementById("closeInfoBtn").addEventListener("click", () => document.getElementById("signalInfoPanel").classList.remove("open"));
document.getElementById("refreshCfgBtn").addEventListener("click", () => document.getElementById("refreshPanel").classList.toggle("open"));
document.getElementById("closePanelBtn").addEventListener("click", () => document.getElementById("refreshPanel").classList.remove("open"));
document.getElementById("themeBtn").addEventListener("click", cycleTheme);

/* ---- Chief Editor Timeline / Channel Streaming AI Chat (mode: "brief") ---- */
function openBriefEditorChat() {
  const panel = document.getElementById("digestPanel");
  const box = document.getElementById("briefChatBox");
  if (!panel || !box) return;
  panel.style.display = "block";
  box.classList.add("open");
  const scopeName = activeEntity
    ? `实体「#${activeEntity}」专题`
    : (activeCat !== "all" && activeCat !== "saved" && CAT_META[activeCat] ? `「${CAT_META[activeCat].short}」频道` : "今日全站高信号早报");
  const lbl = document.getElementById("briefChatScopeLbl");
  if (lbl) lbl.textContent = `💬 向 AI 总编追问：${scopeName}（实时流式串联）`;
  panel.scrollIntoView({ behavior: "smooth", block: "nearest" });
  setTimeout(() => { const inp = document.getElementById("briefAiInput"); if (inp) inp.focus(); }, 80);
}
async function askBriefTimelineAi(question) {
  const q = String(question || "").trim();
  if (!q) { toast("请输入想问总编的问题"); return; }
  if (briefAiAbortCtrl) { try { briefAiAbortCtrl.abort(); } catch (_) {} }
  briefAiAbortCtrl = new AbortController();
  const ctrl = briefAiAbortCtrl;

  const outBox = document.getElementById("briefAiOut");
  const statusEl = document.getElementById("briefAiStatus");
  const bodyEl = document.getElementById("briefAiBody");
  const copyBtn = document.getElementById("briefAiCopyBtn");
  if (!outBox || !statusEl || !bodyEl) return;

  outBox.classList.add("show");
  statusEl.textContent = "⚡ AI 总编跨事件串联推演中...";
  bodyEl.textContent = "";
  if (copyBtn) copyBtn.style.display = "none";

  document.querySelectorAll("#briefChatBox [data-brief-q]").forEach(b => {
    b.classList.toggle("active", b.dataset.briefQ === q);
  });

  const topItems = getVisibleEvents("signal").slice(0, 12);
  const contextList = topItems.map(({ ev }) => {
    const t = (ev.lang === "en" && ev.title_zh) ? ev.title_zh : ev.title;
    return `[${ev.source}] ${t}${ev.impact_zh ? `｜${ev.impact_zh}` : ""}`;
  });
  const dig = getActiveDigest();
  const scopeName = activeEntity
    ? `实体 #${activeEntity}`
    : (activeCat !== "all" && activeCat !== "saved" && CAT_META[activeCat] ? `${CAT_META[activeCat].short}频道` : "全站全局早报");
  const cacheTag = `brief_${D.generated_ts || D.date || "today"}_${activeCat}_${activeEntity || "all"}`;

  let acc = "";
  try {
    const resp = await fetch(AI_WORKER_URL, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      signal: ctrl.signal,
      body: JSON.stringify({
        mode: "brief",
        eventId: cacheTag,
        scope: scopeName,
        digestSummary: dig.summary || "",
        contextList,
        question: q,
      }),
    });
    if (!resp.ok) {
      let errMsg = `服务响应异常 (${resp.status})`;
      try { const j = await resp.json(); if (j && j.error) errMsg = j.error; } catch (_) {}
      statusEl.textContent = "⚠️ 暂无法完成总编推演";
      bodyEl.textContent = errMsg;
      return;
    }
    const isHit = resp.headers.get("X-Cache") === "HIT";
    const reader = resp.body.getReader();
    const dec = new TextDecoder();
    let buf = "";
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      buf += dec.decode(value, { stream: true });
      const lines = buf.split("\n");
      buf = lines.pop() || "";
      for (const raw of lines) {
        const line = raw.trim();
        if (!line.startsWith("data:")) continue;
        const dataStr = line.slice(5).trim();
        if (!dataStr || dataStr === "[DONE]") continue;
        try {
          const parsed = JSON.parse(dataStr);
          if (parsed && typeof parsed.delta === "string") {
            acc += parsed.delta;
            bodyEl.textContent = acc;
          }
        } catch (_) {}
      }
    }
    if (acc.trim()) {
      statusEl.textContent = isHit ? "⚡ 边缘缓存秒答 · 总编串联" : "✅ AI 总编串联推演完成";
      if (copyBtn) {
        copyBtn.style.display = "inline-flex";
        copyBtn.onclick = async () => {
          try { await navigator.clipboard.writeText(`【信号早报 AI 总编 · ${scopeName}】\n问题：${q}\n\n${acc.trim()}`); toast("📋 已复制 AI 总编分析！"); } catch (_) {}
        };
      }
    } else {
      statusEl.textContent = "⚠️ 本次未返回有效内容，请换个问法重试";
    }
  } catch (err) {
    if (err && err.name === "AbortError") return;
    statusEl.textContent = "⚠️ 网络连接暂不可达，请稍后重试";
  }
}
document.getElementById("briefChatToggleBtn").addEventListener("click", () => {
  const box = document.getElementById("briefChatBox");
  if (!box) return;
  if (box.classList.contains("open")) { box.classList.remove("open"); return; }
  openBriefEditorChat();
});
document.querySelectorAll("#briefChatBox [data-brief-q]").forEach(b => {
  b.addEventListener("click", () => askBriefTimelineAi(b.dataset.briefQ));
});
document.getElementById("briefAiSendBtn").addEventListener("click", () => askBriefTimelineAi(document.getElementById("briefAiInput").value));
document.getElementById("briefAiInput").addEventListener("keydown", e => {
  if (e.key === "Enter") { e.preventDefault(); askBriefTimelineAi(e.target.value); }
});

document.getElementById("statsCardBtn").addEventListener("click", openStatsPosterModal);
document.getElementById("top5StatsBtn").addEventListener("click", openStatsPosterModal);
document.getElementById("toggleArcBtn").addEventListener("click", toggleEntityArc);
document.getElementById("clearEntityBtn").addEventListener("click", () => toggleEntity(""));
document.querySelectorAll("#viewGroup button").forEach(b => b.addEventListener("click", () => {
  viewMode = b.dataset.view;
  localStorage.setItem(VIEW_KEY, viewMode);
  // Smart ergonomic default: Wire uses newest timeline, Magazine uses curated signal
  sortMode = viewMode === "wire" ? "time" : "signal";
  localStorage.setItem(SORT_KEY, sortMode);
  renderList(true);
}));
document.querySelectorAll("#sortGroup button").forEach(b => b.addEventListener("click", () => {
  sortMode = b.dataset.sort; localStorage.setItem(SORT_KEY, sortMode); renderList(true);
}));
document.querySelectorAll("#depthGroup button").forEach(b => b.addEventListener("click", () => {
  depthFilter = b.dataset.depth; renderList(true);
}));
document.getElementById("transSel").addEventListener("change", e => { transMode = e.target.value; localStorage.setItem(TRANS_KEY, transMode); renderList(false); });
document.getElementById("srcLangSel").addEventListener("change", e => { srcLang = e.target.value; renderTabs(); renderList(true); });
document.getElementById("timeWinSel").addEventListener("change", e => { timeWinHours = Number(e.target.value || 0); renderList(true); });
document.getElementById("onlyNewToggle").addEventListener("change", e => { onlyNew = e.target.checked; renderList(true); });
document.getElementById("hideReadToggle").addEventListener("change", e => { hideRead = e.target.checked; renderList(true); });
document.getElementById("multiOnly").addEventListener("change", e => { multiOnly = e.target.checked; renderList(true); });
document.getElementById("searchBox").addEventListener("input", e => { query = e.target.value; renderList(true); });

document.getElementById("onlyFavToggle").addEventListener("change", e => { prefs.onlyFav = e.target.checked; savePrefs(); renderPrefs(); renderList(true); });
document.getElementById("customKwInput").addEventListener("input", e => { prefs.customKwRaw = e.target.value; savePrefs(); renderPrefs(); renderList(true); });
document.getElementById("notifyWatchToggle").addEventListener("change", async e => {
  if (e.target.checked && "Notification" in window) {
    if (Notification.permission === "default") {
      try { await Notification.requestPermission(); } catch (_) {}
    }
    if (Notification.permission === "denied") {
      e.target.checked = false;
      toast("⚠️ 浏览器已禁用通知权限，请在地址栏左侧开启");
      return;
    }
    toast("🔔 已开启关注词突发提醒（每 10 分钟静默巡检）");
  }
  prefs.notifyWatch = e.target.checked;
  savePrefs();
  renderPrefs();
});
document.getElementById("resetPrefBtn").addEventListener("click", () => {
  prefs = { favTopics: [], hiddenCats: [], onlyFav: false, customKwRaw: "", preset: "all", notifyWatch: false };
  forceGlobalDigest = false;
  savePrefs(); renderPrefs(); renderTabs(); renderDigest(); renderList(true); toast("↺ 已恢复 13 频道综合全景");
});
function buildCurrentShareUrl() {
  const u = new URL(location.href.split("?")[0]);
  if (activeCat !== "all" && activeCat !== "saved") u.searchParams.set("cat", activeCat);
  if (prefs.preset !== "all") u.searchParams.set("preset", prefs.preset);
  if (prefs.favTopics.length) u.searchParams.set("topics", prefs.favTopics.join(","));
  if (prefs.onlyFav) u.searchParams.set("onlyFav", "1");
  if (prefs.customKwRaw.trim()) u.searchParams.set("kw", prefs.customKwRaw.trim());
  if (sortMode !== "time") u.searchParams.set("sort", sortMode);
  return u.toString();
}
document.getElementById("copyPrefLinkBtn").addEventListener("click", async () => {
  try { await navigator.clipboard.writeText(buildCurrentShareUrl()); toast("🔗 已复制专属频道链接，发群即开定制版！"); } catch (_) {}
});
document.getElementById("chMgrBtn").addEventListener("click", () => {
  const p = document.getElementById("chMgrPanel");
  const open = p.classList.toggle("open");
  document.getElementById("chMgrBtn").classList.toggle("open", open);
});
document.getElementById("shareCurChBtn").addEventListener("click", async () => {
  try {
    await navigator.clipboard.writeText(buildCurrentShareUrl());
    const name = activeCat !== "all" && CAT_META[activeCat] ? CAT_META[activeCat].label : "定制早报";
    toast(`🔗 已复制「${name}」专属链接！`);
  } catch (_) {}
});
document.querySelectorAll("[data-chpack]").forEach(btn => btn.addEventListener("click", () => {
  const pk = CHANNEL_PACKS[btn.dataset.chpack];
  if (!pk) return;
  prefs.hiddenCats = [...pk.hidden];
  if (prefs.hiddenCats.includes(activeCat)) activeCat = "all";
  savePrefs(); renderTabs(); renderDigest(); renderList(true);
  toast(`📡 已切换「${pk.label}」频道组合`);
}));
document.getElementById("dateSelect").addEventListener("change", async e => {
  const dt = e.target.value, dates = D.archive_dates || [];
  const url = dt === dates[0] ? `./data/latest.json?_t=${Date.now()}` : `./data/archive/${dt}.json`;
  try {
    const r = await fetch(url, { cache: "no-store" }); if (!r.ok) throw new Error();
    const nxt = await r.json(); nxt.archive_dates = dates; D = nxt;
    renderTicker(); renderHeader(); renderTabs(); renderList(true);
    toast(`📅 已切换至 ${dt} 归档`);
  } catch (_) { toast("⚠️ 暂无法加载该日期归档"); }
});

/* ---- 3-Second New-Visitor Onboarding Banner ---- */
function initOnboarding() {
  const bar = document.getElementById("onboardBar");
  if (localStorage.getItem(ONBOARD_KEY) || location.search.includes("preset=") || location.search.includes("topics=") || location.search.includes("cat=")) return;
  bar.classList.add("show");
  bar.querySelectorAll("[data-ob]").forEach(btn => {
    btn.addEventListener("click", () => {
      localStorage.setItem(ONBOARD_KEY, "1");
      bar.classList.remove("show");
      applyPresetById(btn.dataset.ob, false);
      if (btn.dataset.ob === "all") toast("✨ 已为您展示全领域实时热点");
    });
  });
  document.getElementById("dismissOnboardBtn").addEventListener("click", () => {
    localStorage.setItem(ONBOARD_KEY, "1");
    bar.classList.remove("show");
  });
}

/* ---- Background Silent Polling (10 min) + Watchlist Breaking Alerts ---- */
async function silentCheckUpdate() {
  if (!IS_STANDALONE_APP || !location.protocol.startsWith("http")) return;
  lastSilentPollMs = Date.now();
  try {
    const r = await fetch(`./data/latest.json?_chk=${Date.now()}`, { cache: "no-store" });
    if (!r.ok) return;
    const nxt = await r.json();
    if (!nxt || Number(nxt.generated_ts || 0) <= Number(D.generated_ts || 0) + 5) return;

    const oldIds = new Set((D.events || []).map(e => e.id));
    const newEvs = (nxt.events || []).filter(e => !oldIds.has(e.id));
    const customKws = parseCustomKws(prefs.customKwRaw);
    const watchHits = customKws.length
      ? newEvs.filter(ev => {
          const hay = `${ev.title} ${ev.title_zh || ""} ${ev.snippet_zh || ""}`.toLowerCase();
          return customKws.some(kw => matchExpandedTerm(hay, kw));
        })
      : [];

    pendingUpdatePayload = nxt;
    const bar = document.getElementById("liveUpdateBar");
    const txt = document.getElementById("liveUpdateText");
    const cnt = Math.max(1, newEvs.length);
    if (watchHits.length > 0) {
      bar.classList.add("alert");
      txt.textContent = `🚨 你的关注词有 ${watchHits.length} 条突发新资讯（本轮共更新 ${cnt} 条 · ${nxt.generated_at}）`;
      document.title = `(${watchHits.length} 突发) ${BASE_DOC_TITLE}`;
      if (prefs.notifyWatch && "Notification" in window && Notification.permission === "granted") {
        const firstT = watchHits[0].title_zh || watchHits[0].title;
        new Notification("⚡ 信号早报 · 关注词突发提醒", {
          body: watchHits.length > 1 ? `${firstT} 等 ${watchHits.length} 条新动态` : firstT,
        });
      }
    } else {
      bar.classList.remove("alert");
      txt.textContent = `🆕 云端刚更新 ${cnt} 条新资讯（${nxt.generated_at}）· 点击无刷新加载`;
      document.title = `(+${cnt}) ${BASE_DOC_TITLE}`;
    }
    bar.classList.add("show");
  } catch (_) {}
}
function applyPendingUpdate() {
  if (!pendingUpdatePayload) return;
  const dates = D.archive_dates || pendingUpdatePayload.archive_dates || [];
  D = pendingUpdatePayload;
  if (dates.length && (!D.archive_dates || !D.archive_dates.length)) D.archive_dates = dates;
  pendingUpdatePayload = null;
  document.title = BASE_DOC_TITLE;
  document.getElementById("liveUpdateBar").classList.remove("show", "alert");
  renderTicker(); renderHeader(); renderTabs(); renderList(false);
  toast(`✅ 已无刷新加载最新早报（${D.generated_at}）`);
}
document.getElementById("liveUpdateBar").addEventListener("click", applyPendingUpdate);
if (IS_STANDALONE_APP && location.protocol.startsWith("http")) {
  setInterval(silentCheckUpdate, 600000);
  document.addEventListener("visibilitychange", () => {
    if (!document.hidden && (Date.now() - lastSilentPollMs) > 600000) silentCheckUpdate();
  });
}

/* ---- Mobile Native Bottom Tab Navigation (with Above-the-Fold Diet) ---- */
document.querySelectorAll("#mobileNav .mnav-btn").forEach(btn => btn.addEventListener("click", () => {
  document.querySelectorAll("#mobileNav .mnav-btn").forEach(x => x.classList.remove("active"));
  btn.classList.add("active");
  const target = btn.dataset.mnav;
  const side = document.getElementById("sideCol");
  if (target === "home") {
    activeCat = "all"; viewMode = "card"; sortMode = "signal"; side.classList.remove("m-hide", "m-show-all");
    renderTabs(); renderDigest(); renderList(true); window.scrollTo({ top: 0, behavior: "smooth" });
  } else if (target === "wire") {
    activeCat = "all"; viewMode = "wire"; sortMode = "time"; side.classList.add("m-hide"); side.classList.remove("m-show-all");
    renderTabs(); renderList(true); window.scrollTo({ top: 0, behavior: "smooth" });
  } else if (target === "saved") {
    activeCat = "saved"; viewMode = "card"; side.classList.add("m-hide"); side.classList.remove("m-show-all");
    renderTabs(); renderList(true); window.scrollTo({ top: 0, behavior: "smooth" });
  } else if (target === "prefs") {
    side.classList.remove("m-hide"); side.classList.add("m-show-all");
    side.scrollIntoView({ behavior: "smooth", block: "start" });
  }
}));

/* ---- Desktop Keyboard Shortcuts (⌘K / / palette, J/K navigate, Enter read, S bookmark, Esc close) ---- */
document.addEventListener("keydown", e => {
  if ((e.metaKey || e.ctrlKey) && (e.key === "k" || e.key === "K")) {
    e.preventDefault();
    if (cmdOpen) closeCmdPalette(); else openCmdPalette();
    return;
  }
  const inInput = ["INPUT", "TEXTAREA", "SELECT"].includes(document.activeElement?.tagName);
  if (e.key === "/" && !inInput && !cmdOpen) {
    e.preventDefault();
    openCmdPalette();
    return;
  }
  if (inInput) return;
  if (e.key === "Escape") {
    if (cmdOpen) { closeCmdPalette(); return; }
    closeReader();
    closeSubModal();
    document.getElementById("posterModal").classList.remove("open");
    moreMenu.classList.remove("open");
    return;
  }
  if (cmdOpen || !currentVisible.length) return;
  if (e.key === "j" || e.key === "J") {
    focusedIdx = Math.min(Math.min(displayLimit, currentVisible.length) - 1, focusedIdx + 1);
    renderList(false);
    document.querySelector(".kbd-focus")?.scrollIntoView({ behavior: "smooth", block: "center" });
  } else if (e.key === "k" || e.key === "K") {
    focusedIdx = Math.max(0, focusedIdx - 1);
    renderList(false);
    document.querySelector(".kbd-focus")?.scrollIntoView({ behavior: "smooth", block: "center" });
  } else if (e.key === "Enter" && focusedIdx >= 0 && currentVisible[focusedIdx]) {
    openReaderById(currentVisible[focusedIdx].ev.id);
  } else if ((e.key === "s" || e.key === "S") && focusedIdx >= 0 && currentVisible[focusedIdx]) {
    toggleSave(currentVisible[focusedIdx].ev.id);
  }
});

/* ---- Refresh & Admin Cloud Trigger ---- */
const GH_OWNER = "ChengTang1205", GH_REPO = "dark-factory-showcase", GH_WORKFLOW = "update-brief.yml";
const RUNS_API = `https://api.github.com/repos/${GH_OWNER}/${GH_REPO}/actions/workflows/${GH_WORKFLOW}/runs?per_page=1`;
const DISPATCH_API = `https://api.github.com/repos/${GH_OWNER}/${GH_REPO}/actions/workflows/${GH_WORKFLOW}/dispatches`;
function setRefreshStatus(msg, show = true) {
  document.getElementById("refreshStatusText").textContent = msg;
  document.getElementById("refreshStatusBar").classList.toggle("show", show);
}
async function getLatestRun(pat) {
  const h = { Accept: "application/vnd.github+json" }; if (pat) h.Authorization = `Bearer ${pat}`;
  const r = await fetch(`${RUNS_API}&_t=${Date.now()}`, { headers: h, cache: "no-store" });
  if (!r.ok) return null; const d = await r.json(); return d.workflow_runs?.[0] || null;
}
async function triggerCloudRefresh(pat) {
  const btn = document.getElementById("refreshNowBtn"); btn.disabled = true;
  setRefreshStatus("🚀 正在触发云端实时抓取与双语更新...");
  try {
    const prev = await getLatestRun(pat), prevId = prev ? prev.id : null;
    const resp = await fetch(DISPATCH_API, {
      method: "POST",
      headers: { Accept: "application/vnd.github+json", Authorization: `Bearer ${pat}`, "Content-Type": "application/json" },
      body: JSON.stringify({ ref: "main" }),
    });
    if (resp.status === 204 || resp.ok) {
      document.getElementById("refreshPanel").classList.remove("open");
      toast("🚀 已触发云端刷新，约 40 秒后自动更新！");
      const startMs = Date.now();
      const tid = setInterval(() => { document.getElementById("refreshTimer").textContent = `${Math.floor((Date.now() - startMs) / 1000)}s`; }, 1000);
      let targetId = null;
      try {
        for (let i = 0; i < 45; i++) {
          await new Promise(r => setTimeout(r, 3000));
          const run = await getLatestRun(pat); if (!run) continue;
          if (!targetId && run.id !== prevId) targetId = run.id;
          if (targetId && run.id === targetId && run.status === "completed") {
            clearInterval(tid);
            if (run.conclusion === "success") { location.replace(`${location.href.split("?")[0]}?_r=${Date.now()}`); return; }
            setRefreshStatus(`⚠️ 任务状态：${run.conclusion}`); return;
          }
        }
      } finally { clearInterval(tid); }
    } else {
      setRefreshStatus(`❌ 触发失败 (HTTP ${resp.status})，请检查管理员 Token 权限。`);
      document.getElementById("refreshPanel").classList.add("open");
    }
  } catch (e) { setRefreshStatus(`⚠️ 网络失败：${e.message}`); }
  finally { btn.disabled = false; }
}
async function checkVisitorLatest() {
  const btn = document.getElementById("refreshNowBtn"); btn.disabled = true;
  setRefreshStatus("🔄 正在检查线上最新早报...");
  try {
    const base = location.href.split("?")[0];
    if (location.protocol.startsWith("http")) {
      const checkUrl = IS_STANDALONE_APP ? `./data/latest.json?_chk=${Date.now()}` : `${base}?_chk=${Date.now()}`;
      const r = await fetch(checkUrl, { cache: "no-store" });
      if (r.ok) {
        if (IS_STANDALONE_APP) {
          const nxt = await r.json();
          if (nxt && Number(nxt.generated_ts || 0) > Number(D.generated_ts || 0) + 5) {
            pendingUpdatePayload = nxt; applyPendingUpdate(); setRefreshStatus("", false); return;
          }
        } else {
          const txt = await r.text();
          const m = txt.match(/"generated_ts"\s*:\s*([0-9.]+)/);
          if (m && Number(m[1]) > (D.generated_ts || 0) + 5) { location.replace(`${base}?_r=${Date.now()}`); return; }
        }
      }
    }
    const mins = Math.max(0, Math.floor((Date.now() / 1000 - (D.generated_ts || 0)) / 60));
    setRefreshStatus(`✅ 当前已是最新早报（${D.generated_at} · 距下次准点更新约 ${Math.max(1, 30 - (mins % 30))} 分钟）`);
    toast("✅ 已是最新早报");
  } catch (_) { setRefreshStatus(`✅ 早报生成于 ${D.generated_at}（每 30 分钟准点更新）`); }
  finally { btn.disabled = false; }
}

document.getElementById("refreshNowBtn").addEventListener("click", () => {
  const pat = (localStorage.getItem(PAT_KEY) || "").trim();
  if (pat) triggerCloudRefresh(pat); else checkVisitorLatest();
});
document.getElementById("saveAndRunBtn").addEventListener("click", () => {
  const pat = document.getElementById("patInput").value.trim();
  if (!pat) { toast("请粘贴 GitHub Token"); return; }
  localStorage.setItem(PAT_KEY, pat); triggerCloudRefresh(pat);
});
document.getElementById("clearPatBtn").addEventListener("click", () => { localStorage.removeItem(PAT_KEY); document.getElementById("patInput").value = ""; toast("已清除本地 Token"); });
document.getElementById("hardReloadBtn").addEventListener("click", () => location.replace(`${location.href.split("?")[0]}?_r=${Date.now()}`));
document.getElementById("patInput").value = localStorage.getItem(PAT_KEY) || "";

function applyUrlParams() {
  const sp = new URLSearchParams(location.search);
  let changed = false;
  if (sp.has("preset")) {
    const p = PRESETS.find(x => x.id === sp.get("preset"));
    if (p) {
      prefs.preset = p.id;
      prefs.favTopics = [...p.topics];
      prefs.hiddenCats = (prefs.hiddenCats || []).filter(c => !p.topics.includes(c));
      changed = true;
    }
  }
  if (sp.has("topics")) {
    prefs.favTopics = sp.get("topics").split(",").filter(t => TOPIC_ORDER.includes(t));
    prefs.preset = prefs.favTopics.length ? "custom" : "all";
    changed = true;
  }
  if (sp.has("cat")) {
    const c = sp.get("cat");
    if (TOPIC_ORDER.includes(c)) {
      activeCat = c;
      prefs.hiddenCats = (prefs.hiddenCats || []).filter(x => x !== c);
      changed = true;
    }
  }
  if (sp.get("onlyFav") === "1") { prefs.onlyFav = true; changed = true; }
  if (sp.has("kw")) { prefs.customKwRaw = sp.get("kw"); changed = true; }
  if (["signal", "time"].includes(sp.get("sort"))) sortMode = sp.get("sort");
  if (["card", "wire", "bento"].includes(sp.get("view"))) viewMode = sp.get("view");
  if (changed) savePrefs();
}
applyUrlParams();
syncFontBtn();
syncThemeBtn();
initOnboarding();

setInterval(() => {
  document.querySelectorAll(".js-time").forEach(el => { const ts = Number(el.dataset.ts || 0); if (ts) el.textContent = fmtRelTime(ts); });
}, 60000);
if (IS_STANDALONE_APP && "serviceWorker" in navigator && location.protocol.startsWith("http")) {
  navigator.serviceWorker.register("./sw.js").catch(() => {});
}

renderTicker();
renderHeader();
renderPrefs();
renderTabs();
renderList(true);

/* ---- Fast-Boot Slim Hydration (loads full 570+ events silently right after instant first paint) ---- */
if (IS_STANDALONE_APP && D._partial && location.protocol.startsWith("http")) {
  fetch(`./data/latest.json?v=${encodeURIComponent(String(D.generated_ts || Date.now()))}`)
    .then(r => r.ok ? r.json() : null)
    .then(full => {
      if (!full || !Array.isArray(full.events) || full.events.length <= (D.events || []).length) return;
      D = full;
      renderTabs();
      renderRadar();
      renderCalendar();
      renderRiskPulse();
      renderList(false);
    })
    .catch(() => {});
}
</script>
</body>
</html>"""


def _build_slim_bootstrap_payload(payload: dict) -> dict:
    """Create a ~90 KB bootstrap payload (top 3 per channel + global top 30) for instant mobile first paint."""
    evs = payload.get("events") or []
    if len(evs) <= 65:
        return payload
    picked: list[dict] = []
    seen: set[str] = set()
    cat_cnt: dict[str, int] = {}
    for ev in evs:
        c = ev.get("category", "")
        if cat_cnt.get(c, 0) < 3:
            picked.append(ev)
            seen.add(ev["id"])
            cat_cnt[c] = cat_cnt.get(c, 0) + 1
    for ev in evs:
        if len(picked) >= 65:
            break
        if ev["id"] not in seen:
            picked.append(ev)
            seen.add(ev["id"])
    picked.sort(key=lambda e: (-float(e.get("signal_score", 0)), -float(e.get("published_ts", 0))))
    slim = dict(payload)
    slim["events"] = picked
    slim["_partial"] = True
    return slim


def render_brief_html(payload: dict, *, show_hub_nav: bool = False, standalone_app: bool = False) -> str:
    embed = _build_slim_bootstrap_payload(payload) if standalone_app else payload
    safe_json = json.dumps(embed, ensure_ascii=False).replace("</", "<\\/")
    title_esc = html.escape(payload.get("title", "信号早报 · 全球多主题实时中文智能早报"))
    dig = payload.get("daily_digest") or {}
    og_title = html.escape(
        f"信号早报 · {dig['headline']}" if dig.get("headline") else payload.get("title", "信号早报 · 全球多主题实时中文智能早报")
    )
    og_desc = html.escape(
        (dig.get("summary") or "每30分钟自动聚合全球13大领域中英文一手信源，去重降噪与实时双语精译。")[:180]
    )
    og_ver = html.escape(str(payload.get("date") or payload.get("generated_ts") or "v10"))
    site_base = get_site_base_url()
    site_host = urlparse(site_base).netloc or "signal-brief-e8i.pages.dev"
    tg_channel_url = os.environ.get("TELEGRAM_CHANNEL_URL", "").strip()
    og_head = (
        f'<meta name="description" content="{og_desc}" />\n'
        f'<link rel="canonical" href="{html.escape(site_base)}/" />\n'
        f'<meta property="og:type" content="website" />\n'
        f'<meta property="og:title" content="{og_title}" />\n'
        f'<meta property="og:description" content="{og_desc}" />\n'
        f'<meta property="og:image" content="{html.escape(site_base)}/og-cover.png?v={og_ver}" />\n'
        f'<meta property="og:image:width" content="1200" />\n'
        f'<meta property="og:image:height" content="630" />\n'
        f'<meta property="og:url" content="{html.escape(site_base)}/" />\n'
        f'<meta name="twitter:card" content="summary_large_image" />\n'
        f'<meta name="twitter:title" content="{og_title}" />\n'
        f'<meta name="twitter:description" content="{og_desc}" />\n'
        f'<meta name="twitter:image" content="{html.escape(site_base)}/og-cover.png?v={og_ver}" />\n'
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
    cf_token = __import__("os").environ.get("CF_WEB_ANALYTICS_TOKEN", "").strip()
    cf_beacon = (
        '<script defer src="https://static.cloudflareinsights.com/beacon.min.js" '
        f'data-cf-beacon=\'{{"token": "{cf_token}"}}\'></script>\n'
        if standalone_app and cf_token
        else ""
    )
    app_link_item = (
        '<a class="menu-item" href="./weekly/index.html" target="_blank" rel="noopener noreferrer">📰 每周精选周刊 (Weekly)</a>\n'
        '          <a class="menu-item" href="./daily/index.html" target="_blank" rel="noopener noreferrer">📚 静态日刊归档（SEO）</a>\n'
        '          <a class="menu-item" href="./rss-featured.xml" target="_blank" rel="noopener noreferrer">⭐ 极简精选 RSS (Featured)</a>\n'
        '          <a class="menu-item" href="./rss.xml" target="_blank" rel="noopener noreferrer">📡 全站 RSS 订阅源</a>\n'
        '          <a class="menu-item" href="./podcast.xml" target="_blank" rel="noopener noreferrer">🎙️ 双人播客订阅 (podcast.xml)</a>\n'
        '          <a class="menu-item" href="https://signal-brief-mcp.signal-brief-ctang.workers.dev/" target="_blank" rel="noopener noreferrer">🔌 Remote MCP 开发者接口</a>'
        if standalone_app
        else '<a class="menu-item" href="app/index.html">📱 打开纯净独立 App 版</a>'
    )

    return (
        _HTML_TEMPLATE.replace("__TITLE_ESC__", title_esc)
        .replace("__OG_HEAD__", og_head)
        .replace("__PWA_HEAD__", pwa_head)
        .replace("__CF_BEACON__", cf_beacon)
        .replace("__HUB_NAV_DISPLAY__", "flex" if show_hub_nav else "none")
        .replace("__APP_LINK_ITEM__", app_link_item)
        .replace("__STANDALONE_BOOL__", "true" if standalone_app else "false")
        .replace("__SITE_BASE_URL__", site_base.replace('"', ""))
        .replace("__SITE_HOST__", site_host.replace('"', ""))
        .replace("__TG_CHANNEL_URL__", tg_channel_url.replace('"', ""))
        .replace("__SAFE_JSON__", safe_json)
    )
