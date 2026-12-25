"""Shared constants and helpers: the research-use notice, the synthetic notice, canonical dumping and the A10-shaped abstention dict."""

from __future__ import annotations

import json
from typing import Any, Optional

from genoarch_schema import sha256_hex

RUO_NOTICE_EXT = "Research use only. Not medical advice. Output is triage for research and says nothing about a person."
SYNTHETIC_NOTICE = "SYNTHETIC, not a real person"


def digest(obj: Any) -> str:
    """Bare hex SHA-256 of the canonical JSON of `obj` (the field name that holds it ends in `_digest`, `_hash` or `sha256`)."""
    return sha256_hex(obj)


def dump_json(obj: Any) -> str:
    """Byte-stable text: sorted keys, two-space indent, UTF-8, one final newline (the form of `genoarch_prov.dump_json`)."""
    return json.dumps(obj, sort_keys=True, indent=2, ensure_ascii=False) + "\n"


def abstention(code: str, reason: str, detail: str, next_action: Optional[str] = None) -> dict[str, Any]:
    """An A10-shaped abstention (`reason`, `detail`, `statistic`, `next_action`) with a stable `code`. `detail` is static text: it never echoes input."""
    return {"code": code, "reason": reason, "detail": detail, "statistic": None, "next_action": next_action}
