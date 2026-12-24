"""Screens for text that must never reach a registry file, a fixture or a log: secrets, e-mail addresses and endpoint URLs.

The registry loader runs `scan_text` on every string it reads and the hygiene tests run it over every file of the package. A hit is reported by
pattern name only, never by the matching text.
"""
from __future__ import annotations

import re
from typing import Dict, List

# Shapes of credentials seen in the wild. A match is a reason to stop, not proof of a real secret; the fixtures use plainly synthetic values.
SECRET_PATTERNS: Dict[str, "re.Pattern[str]"] = {
    "hub_token": re.compile(r"\bhf_[A-Za-z0-9]{20,}\b"),
    "google_api_key": re.compile(r"\bAIza[0-9A-Za-z_-]{20,}\b"),
    "openai_style_key": re.compile(r"\bsk-[A-Za-z0-9_-]{16,}\b"),
    "github_token": re.compile(r"\b(?:ghp|gho|ghs|ghu|github_pat)_[A-Za-z0-9_]{20,}\b"),
    "bearer_header": re.compile(r"\bBearer\s+[A-Za-z0-9._~+/=-]{16,}"),
    "private_key_block": re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    "aws_access_key": re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    "email_address": re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"),
    "url_with_credentials": re.compile(r"://[^/\s:@]+:[^/\s@]+@"),
}

# Endpoint URLs are not recorded: no plan file gives an endpoint this layer may call (UNVERIFIED), so any URL in data is a mistake.
URL_PATTERN = re.compile(r"\b[a-z][a-z0-9+.-]*://", re.IGNORECASE)


def scan_text(text: str, *, allow_urls: bool = False) -> List[str]:
    """Names of the screens `text` trips (sorted, no matching text)."""
    hits = [name for name, pattern in SECRET_PATTERNS.items() if pattern.search(text)]
    if not allow_urls and URL_PATTERN.search(text):
        hits.append("endpoint_url")
    return sorted(hits)
