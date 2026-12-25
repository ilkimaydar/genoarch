"""genoarch_safety: Step 14, the safety and liability screen (research use only).

For a target from Step 9 and any compounds from Step 11, this package assembles flags from published-source records: which liability, from which source,
at which evidence level, for which direction of modulation, as of which date. It returns flags, not a verdict, and a typed list of what it could not
check, because absence of a record is never reported as safety. It is not a toxicology prediction and not medical advice; it designs no compound and
gives no dose. Sources are read through an injected transport; the tests and the worked example replay SYNTHETIC fixtures and use no network.
"""

from __future__ import annotations

from .assemble import STAGE_NAME, STAGE_VERSION, ScreenResult, SourceCall, screen, to_stage_result
from .models import (
    Coverage,
    Flag,
    NotApplicableFlag,
    Params,
    S14Input,
    S14Output,
    Subject,
)
from .render import RenderRefused, next_action, render_step15, render_text, resolves_with
from .rules import KINDS, NOTICE, lint, safe_term
from .sources import DailyQuota, ReplayReader, SourceOutcome, SourceReader, SourceReading, SourceSpec, licence_crosscheck

__version__ = "0.1.0"

__all__ = [
    "KINDS",
    "NOTICE",
    "STAGE_NAME",
    "STAGE_VERSION",
    "Coverage",
    "DailyQuota",
    "Flag",
    "NotApplicableFlag",
    "Params",
    "RenderRefused",
    "ReplayReader",
    "S14Input",
    "S14Output",
    "ScreenResult",
    "SourceCall",
    "SourceOutcome",
    "SourceReader",
    "SourceReading",
    "SourceSpec",
    "Subject",
    "__version__",
    "licence_crosscheck",
    "lint",
    "next_action",
    "render_step15",
    "render_text",
    "resolves_with",
    "safe_term",
    "screen",
    "to_stage_result",
]
