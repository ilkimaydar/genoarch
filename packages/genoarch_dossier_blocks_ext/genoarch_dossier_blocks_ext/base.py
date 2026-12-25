"""Shared pieces of the extension package: the closed model base, the synthetic notice and the UNVERIFIED flag helper.

Every model forbids extra fields and is frozen, as in ``genoarch_translation`` (S15 section 2): a field that is not written here cannot exist.
"""

from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any, Callable, Dict

from pydantic import BaseModel, ConfigDict

SYNTHETIC_NOTICE = "SYNTHETIC, not a real person"
RUO_LINE = "Research use only."
UNVERIFIED_RE = re.compile(r"^UNVERIFIED:[a-z0-9_]+:[a-z0-9_ ,.()-]+$")  # the flag shape of genoarch_translation.models.UnverifiedFlag

Clock = Callable[[], datetime]
Sleeper = Callable[[float], None]


class Ext(BaseModel):
    """Base of every model of this package: frozen, no extra fields."""

    model_config = ConfigDict(extra="forbid", frozen=True)


def unverified(scope: str, reason: str) -> str:
    """Build ``UNVERIFIED:<scope>:<reason>`` and check it against the flag shape; a bad shape raises ValueError."""
    flag = f"UNVERIFIED:{scope}:{reason}"
    if not UNVERIFIED_RE.fullmatch(flag):
        raise ValueError("an UNVERIFIED flag is UNVERIFIED:<scope>:<reason> with lower-case words")
    return flag


def fixed_clock(iso: str) -> Clock:
    """A clock that always returns the given UTC instant (tests and the worked example; nothing here reads the machine's time)."""
    moment = datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone(timezone.utc)
    return lambda: moment


def strip_notice(document: Dict[str, Any]) -> Dict[str, Any]:
    """A copy of a synthetic JSON document without its ``synthetic_notice`` field (the closed input models of the sibling package refuse it)."""
    return {key: value for key, value in document.items() if key != "synthetic_notice"}
