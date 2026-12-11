"""Fast zero-dependency 1200x630 Open Graph PNG generator for Signal Brief pages.

Generates dedicated social preview PNGs (Telegram / Slack / X / Discord / WeChat):
  - og/asset/<slug>.png   (Per-asset card with symbol, English name, live price, % badge & sparkline)
  - og/daily/<date>.png   (Per-daily edition card with date, feeds/signals count & 4 market tiles)

Uses slice-based bytearray drawing so all ~50 PNGs render in under 1.5 seconds in pure Python.
"""

from __future__ import annotations

import struct
import zlib
from pathlib import Path
from urllib.parse import urlparse

OG_W = 1200
OG_H = 630

_FONT5X7: dict[str, tuple[str, ...]] = {
    "A": ("01110", "10001", "10001", "11111", "10001", "10001", "10001"),
    "B": ("11110", "10001", "10001", "11110", "10001", "10001", "11110"),
    "C": ("01110", "10001", "10000", "10000", "10000", "10001", "01110"),
    "D": ("11110", "10001", "10001", "10001", "10001", "10001", "11110"),
    "E": ("11111", "10000", "10000", "11110", "10000", "10000", "11111"),
    "F": ("11111", "10000", "10000", "11110", "10000", "10000", "10000"),
    "G": ("01110", "10001", "10000", "10111", "10001", "10001", "01110"),
    "H": ("10001", "10001", "10001", "11111", "10001", "10001", "10001"),
    "I": ("11111", "00100", "00100", "00100", "00100", "00100", "11111"),
    "J": ("00111", "00010", "00010", "00010", "10010", "10010", "01100"),
    "K": ("10001", "10010", "10100", "11000", "10100", "10010", "10001"),
    "L": ("10000", "10000", "10000", "10000", "10000", "10000", "11111"),
    "M": ("10001", "11011", "10101", "10101", "10001", "10001", "10001"),
    "N": ("10001", "11001", "10101", "10011", "10001", "10001", "10001"),
    "O": ("01110", "10001", "10001", "10001", "10001", "10001", "01110"),
    "P": ("11110", "10001", "10001", "11110", "10000", "10000", "10000"),
    "Q": ("01110", "10001", "10001", "10001", "10101", "10010", "01101"),
    "R": ("11110", "10001", "10001", "11110", "10100", "10010", "10001"),
    "S": ("01111", "10000", "10000", "01110", "00001", "00001", "11110"),
    "T": ("11111", "00100", "00100", "00100", "00100", "00100", "00100"),
    "U": ("10001", "10001", "10001", "10001", "10001", "10001", "01110"),
    "V": ("10001", "10001", "10001", "10001", "10001", "01010", "00100"),
    "W": ("10001", "10001", "10001", "10101", "10101", "11011", "10001"),
    "X": ("10001", "10001", "01010", "00100", "01010", "10001", "10001"),
    "Y": ("10001", "10001", "01010", "00100", "00100", "00100", "00100"),
    "Z": ("11111", "00001", "00010", "00100", "01000", "10000", "11111"),
    "0": ("01110", "10011", "10101", "10101", "11001", "10001", "01110"),
    "1": ("00100", "01100", "00100", "00100", "00100", "00100", "01110"),
    "2": ("01110", "10001", "00001", "00110", "01000", "10000", "11111"),
    "3": ("11110", "00001", "00001", "01110", "00001", "00001", "11110"),
    "4": ("00010", "00110", "01010", "10010", "11111", "00010", "00010"),
    "5": ("11111", "10000", "11110", "00001", "00001", "10001", "01110"),
    "6": ("01110", "10000", "11110", "10001", "10001", "10001", "01110"),
    "7": ("11111", "00001", "00010", "00100", "01000", "01000", "01000"),
    "8": ("01110", "10001", "10001", "01110", "10001", "10001", "01110"),
    "9": ("01110", "10001", "10001", "01111", "00001", "00001", "01110"),
    "-": ("00000", "00000", "00000", "11111", "00000", "00000", "00000"),
    "+": ("00000", "00100", "00100", "11111", "00100", "00100", "00000"),
    ":": ("00000", "00100", "00100", "00000", "00100", "00100", "00000"),
    ".": ("00000", "00000", "00000", "00000", "00000", "01100", "01100"),
    ",": ("00000", "00000", "00000", "00000", "00100", "00100", "01000"),
    "%": ("11001", "11010", "00100", "00100", "01011", "10011", "00000"),
    "/": ("00001", "00010", "00100", "00100", "01000", "10000", "00000"),
    "|": ("00100", "00100", "00100", "00100", "00100", "00100", "00100"),
    "&": ("01100", "10010", "10100", "01000", "10101", "10010", "01101"),
    "(": ("00010", "00100", "01000", "01000", "01000", "00100", "00010"),
    ")": ("01000", "00100", "00010", "00010", "00010", "00100", "01000"),
    "=": ("00000", "00000", "11111", "00000", "11111", "00000", "00000"),
    "^": ("00100", "01010", "10001", "00000", "00000", "00000", "00000"),
    "$": ("00100", "01111", "10100", "01110", "00101", "11110", "00100"),
    " ": ("00000", "00000", "00000", "00000", "00000", "00000", "00000"),
}

_BG_CACHE: bytes | None = None


def _get_bg_template() -> bytes:
    """Build a 1200x630 scanline-prefixed RGB buffer once (filter byte 0 per row)."""
    global _BG_CACHE
    if _BG_CACHE is not None:
        return _BG_CACHE
    stride = 1 + OG_W * 3
    buf = bytearray(stride * OG_H)
    # Top 10px brand gradient ribbon (cyan -> blue -> indigo)
    ribbon_row = bytearray(1 + OG_W * 3)
    ribbon_row[0] = 0
    for x in range(OG_W):
        fx = x / OG_W
        p = 1 + x * 3
        ribbon_row[p] = int(14 + 92 * fx)
        ribbon_row[p + 1] = int(165 - 65 * fx)
        ribbon_row[p + 2] = int(233 + 10 * fx)
    ribbon_bytes = bytes(ribbon_row)
    for y in range(10):
        buf[y * stride : (y + 1) * stride] = ribbon_bytes
    # Deep editorial navy vertical gradient
    for y in range(10, OG_H):
        fy = y / OG_H
        r = int(9 + 9 * fy)
        g = int(14 + 13 * fy)
        b = int(26 + 22 * fy)
        row = b"\x00" + bytes((r, g, b)) * OG_W
        buf[y * stride : (y + 1) * stride] = row
    _BG_CACHE = bytes(buf)
    return _BG_CACHE


class _FastCanvas:
    """Slice-accelerated 1200x630 RGB canvas operating directly on PNG scanlines."""

    __slots__ = ("buf", "stride")

    def __init__(self) -> None:
        self.stride = 1 + OG_W * 3
        self.buf = bytearray(_get_bg_template())

    def fill_rect(self, x0: int, y0: int, w: int, h: int, col: tuple[int, int, int]) -> None:
        xs = max(0, int(x0))
        xe = min(OG_W, int(x0 + w))
        ys = max(0, int(y0))
        ye = min(OG_H, int(y0 + h))
        if xs >= xe or ys >= ye:
            return
        span = bytes(col) * (xe - xs)
        x_off = 1 + xs * 3
        span_len = len(span)
        buf = self.buf
        stride = self.stride
        for yy in range(ys, ye):
            off = yy * stride + x_off
            buf[off : off + span_len] = span

    def draw_line(self, x0: int, y0: int, x1: int, y1: int, col: tuple[int, int, int], thickness: int = 4) -> None:
        steps = max(abs(x1 - x0), abs(y1 - y0), 1)
        half = thickness // 2
        for i in range(steps + 1):
            t = i / steps
            px = int(x0 + (x1 - x0) * t)
            py = int(y0 + (y1 - y0) * t)
            self.fill_rect(px - half, py - half, thickness, thickness, col)

    def draw_text(self, text: str, x0: int, y0: int, scale: int, col: tuple[int, int, int], max_chars: int = 42) -> int:
        cx = x0
        for ch in str(text or "").upper()[:max_chars]:
            glyph = _FONT5X7.get(ch, _FONT5X7[" "])
            for gy, row_str in enumerate(glyph):
                # Merge horizontal runs in glyph row for speed
                gx = 0
                while gx < 5:
                    if row_str[gx] == "1":
                        run = 1
                        while gx + run < 5 and row_str[gx + run] == "1":
                            run += 1
                        self.fill_rect(cx + gx * scale, y0 + gy * scale, run * scale, scale, col)
                        gx += run
                    else:
                        gx += 1
            cx += 6 * scale
        return cx

    def save_png(self, path: Path) -> None:
        def chunk(ctype: bytes, data: bytes) -> bytes:
            return struct.pack(">I", len(data)) + ctype + data + struct.pack(">I", zlib.crc32(ctype + data) & 0xFFFFFFFF)

        ihdr = struct.pack(">IIBBBBB", OG_W, OG_H, 8, 2, 0, 0, 0)
        idat = zlib.compress(bytes(self.buf), 1)
        png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", idat) + chunk(b"IEND", b"")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(png)


def write_asset_og_png(
    path: Path,
    asset: dict,
    *,
    en_name: str,
    kind_en: str,
    site_base: str,
    date_str: str,
    price_str: str,
) -> None:
    """Write a dedicated 1200x630 OG preview PNG for an individual financial asset."""
    cv = _FastCanvas()
    sym = str(asset.get("symbol") or "").strip().upper()
    pct = float(asset.get("pct") or 0.0)
    is_up = pct >= 0
    accent = (34, 197, 94) if is_up else (244, 63, 94)
    pct_bg = (16, 56, 36) if is_up else (68, 22, 34)
    pct_txt = f"{'+' if is_up else '-'}{abs(pct):.2f}%"

    # Top masthead
    cv.fill_rect(64, 54, 8, 34, (56, 189, 248))
    cv.draw_text("SIGNAL BRIEF", 86, 58, 4, (238, 243, 251))
    cv.draw_text(f"{kind_en}  |  {date_str}", 420, 62, 3, (148, 178, 218), max_chars=36)
    cv.fill_rect(64, 106, OG_W - 128, 2, (35, 49, 82))

    # Left column: Big Ticker + Name + Live Price + % Pill
    sym_scale = 12 if len(sym) <= 6 else (9 if len(sym) <= 9 else 7)
    cv.draw_text(sym, 64, 144, sym_scale, (248, 250, 252), max_chars=14)
    display_name = (en_name or sym).upper()
    cv.draw_text(display_name, 64, 246, 5, (148, 178, 218), max_chars=24)

    px_scale = 10 if len(price_str) <= 8 else 8
    cv.draw_text(price_str, 64, 326, px_scale, (255, 255, 255), max_chars=14)

    # % change badge
    pill_w = max(210, len(pct_txt) * 6 * 6 + 44)
    cv.fill_rect(64, 422, pill_w, 64, pct_bg)
    cv.fill_rect(64, 422, 8, 64, accent)
    cv.draw_text(pct_txt, 90, 434, 6, accent, max_chars=12)

    # Right panel: Real sparkline chart box
    bx, by, bw, bh = 640, 144, 496, 342
    cv.fill_rect(bx, by, bw, bh, (15, 23, 42))
    cv.fill_rect(bx, by, bw, 4, (35, 49, 82))
    cv.fill_rect(bx, by + bh - 6, bw, 6, accent)
    cv.draw_text("RECENT TREND", bx + 22, by + 22, 3, (148, 178, 218))

    # Subtle horizontal grid lines
    for frac in (0.32, 0.54, 0.76):
        gy = by + int(bh * frac)
        cv.fill_rect(bx + 20, gy, bw - 40, 1, (30, 41, 68))

    spark_raw = [float(v) for v in (asset.get("spark") or []) if isinstance(v, (int, float))]
    if len(spark_raw) >= 2:
        mn, mx = min(spark_raw), max(spark_raw)
        span = (mx - mn) or 1.0
        pad_x, pad_top, pad_bot = 28, 74, 42
        plot_w = bw - pad_x * 2
        plot_h = bh - pad_top - pad_bot
        pts: list[tuple[int, int]] = []
        n = len(spark_raw)
        for i, val in enumerate(spark_raw):
            px = bx + pad_x + int((i / (n - 1)) * plot_w)
            py = by + pad_top + int((1.0 - (val - mn) / span) * plot_h)
            pts.append((px, py))
        for p0, p1 in zip(pts, pts[1:]):
            cv.draw_line(p0[0], p0[1], p1[0], p1[1], accent, thickness=5)
        # End dot highlight
        ex, ey = pts[-1]
        cv.fill_rect(ex - 6, ey - 6, 12, 12, (248, 250, 252))
    else:
        # Fallback clean directional slope bar
        y_a, y_b = (by + 250, by + 130) if is_up else (by + 130, by + 250)
        cv.draw_line(bx + 36, y_a, bx + bw - 36, y_b, accent, thickness=6)

    # Bottom footer strip
    cv.fill_rect(64, 526, OG_W - 128, 2, (35, 49, 82))
    cv.draw_text("1M-MAX CHART | MA / RSI / MACD | 116 FEEDS", 64, 552, 3, (148, 178, 218), max_chars=44)
    host = (urlparse(site_base).netloc or "signal-brief-e8i.pages.dev").upper()
    cv.draw_text(host, OG_W - 64 - len(host) * 18, 552, 3, (56, 189, 248), max_chars=32)
    cv.save_png(path)


def write_daily_og_png(path: Path, payload: dict, *, site_base: str) -> None:
    """Write a dedicated 1200x630 OG preview PNG for a specific daily edition."""
    cv = _FastCanvas()
    date_str = str(payload.get("date") or "")
    feeds_ok = int(payload.get("feeds_ok") or payload.get("feeds_total") or 116)
    uniq = len(payload.get("events") or [])
    rp = payload.get("risk_pulse") if isinstance(payload.get("risk_pulse"), dict) else {}
    risk_score = rp.get("score")

    cv.fill_rect(64, 54, 10, 48, (56, 189, 248))
    cv.draw_text("SIGNAL BRIEF", 92, 58, 7, (248, 250, 252))
    cv.draw_text(f"DAILY EDITION  |  {date_str}", 92, 134, 5, (56, 189, 248), max_chars=32)
    meta_line = f"{feeds_ok} GLOBAL FEEDS  |  {uniq} SIGNALS"
    if isinstance(risk_score, (int, float)):
        meta_line += f"  |  RISK {int(risk_score)}/100"
    cv.draw_text(meta_line, 92, 198, 4, (148, 178, 218), max_chars=46)
    cv.fill_rect(64, 258, OG_W - 128, 2, (35, 49, 82))

    # 4 Key Market Cards
    mkt = payload.get("market_ticker") or []
    wanted = [("^GSPC", "S&P 500"), ("^IXIC", "NASDAQ"), ("NVDA", "NVIDIA"), ("BTC-USD", "BITCOIN")]
    cards: list[tuple[str, float]] = []
    for sym, lbl in wanted:
        hit = next((m for m in mkt if isinstance(m, dict) and m.get("symbol") == sym), None)
        if hit:
            cards.append((lbl, float(hit.get("pct") or 0.0)))
    while len(cards) < 4:
        cards.append((wanted[len(cards)][1], 0.0))

    card_w, gap, start_x, card_y = 250, 24, 64, 298
    for idx, (lbl, pct) in enumerate(cards[:4]):
        bx = start_x + idx * (card_w + gap)
        col = (34, 197, 94) if pct >= 0 else (244, 63, 94)
        cv.fill_rect(bx, card_y, card_w, 170, (15, 23, 42))
        cv.fill_rect(bx, card_y, card_w, 4, (35, 49, 82))
        cv.fill_rect(bx, card_y + 162, card_w, 8, col)
        cv.draw_text(lbl, bx + 22, card_y + 28, 4, (148, 178, 218), max_chars=10)
        sign = "+" if pct >= 0 else "-"
        cv.draw_text(f"{sign}{abs(pct):.2f}%", bx + 22, card_y + 84, 5, col, max_chars=10)

    cv.fill_rect(64, 514, OG_W - 128, 2, (35, 49, 82))
    host = (urlparse(site_base).netloc or "signal-brief-e8i.pages.dev").upper()
    cv.draw_text("BILINGUAL CN/EN BRIEF  |  45 ASSETS  |  REMOTE MCP", 64, 546, 3, (148, 178, 218), max_chars=52)
    cv.draw_text(host, OG_W - 64 - len(host) * 18, 546, 3, (56, 189, 248), max_chars=32)
    cv.save_png(path)
