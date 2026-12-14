"""Resolve optional services for the official site and independent installations."""

import json
import os
from pathlib import Path
from urllib.parse import urlparse

OFFICIAL_SITE = "https://signal-brief-e8i.pages.dev"
WORKER_ROOT = "signal-brief-ctang.workers.dev"
SERVICES = {
    "AI_URL": f"https://signal-brief-ai.{WORKER_ROOT}/ask",
    "QUOTES_BASE": f"https://signal-brief-quotes.{WORKER_ROOT}",
    "MCP_URL": f"https://signal-brief-mcp.{WORKER_ROOT}/mcp",
    "SUBSCRIBE_URL": f"https://signal-brief-subscribe.{WORKER_ROOT}/subscribe",
    "PULSE_URL": f"https://signal-brief-subscribe.{WORKER_ROOT}/pulse",
}


def service_urls(site_base: str) -> dict[str, str]:
    result = {}
    for key, default in SERVICES.items():
        value = os.getenv("SIGNAL_" + key, "").strip().rstrip("/")
        if not value and site_base.rstrip("/") == OFFICIAL_SITE:
            value = default
        parsed = urlparse(value)
        if value and (parsed.scheme != "https" or not parsed.hostname or parsed.username
                      or any(ch in value for ch in '"<>\'\\') or parsed.query or parsed.fragment):
            raise ValueError(f"SIGNAL_{key} requires a public HTTPS URL without credentials or query")
        result[key] = value
    return result


def inject_page_services(app_dir: Path, services: dict[str, str]) -> None:
    """Link analytics by relative path, including restored copies of older editions."""
    pulse = services["PULSE_URL"]
    for page in app_dir.rglob("*.html"):
        source = page.read_text(encoding="utf-8")
        updated = source
        if page == app_dir / "tools/dca-calculator/index.html":
            config = f'<script>window.SIGNAL_QUOTES_BASE={json.dumps(services["QUOTES_BASE"])}</script>'
            updated = updated.replace("</head>", config + "</head>", 1)
        # Legacy archived pages may already contain an inline beacon.
        if pulse and "sb_owner_mute" not in source and 'src="./pulse.js"' not in source and 'data-endpoint="' not in source:
            prefix = "../" * (len(page.relative_to(app_dir).parts) - 1)
            tag = f'<script defer src="{prefix}pulse.js" data-endpoint="{pulse}"></script>'
            updated = updated.replace("</head>", tag + "</head>", 1)
        if updated != source:
            page.write_text(updated, encoding="utf-8")
