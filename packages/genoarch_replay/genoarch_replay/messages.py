"""Refusal and notice texts (SX2 section 5, exact wording) and the rounding rule for a displayed need.

Every cohort refusal says that nothing was started and nothing was charged (acceptance test G04). The F5 codes ASOF_NO_SNAPSHOT and
REPLAY_IMPOSSIBLE pass through unchanged (section 5, "unchanged, SF5 section 5"): this module holds only the REPLAY_IMPOSSIBLE template that the
SX2 fixture ``messages.synthetic.json`` carries, for use by a pin resolver that has no text of its own; the text of ``genoarch_resources`` differs
(see the README, spec conflicts). Codes of F6d (``LOCAL_*``) belong to the sibling build IMP32 and are not defined here.
"""
from __future__ import annotations

import math
import re
from typing import Any

TEMPLATES = {
    "COHORT_COST_EXCEEDS_CREDITS": (
        "This cohort will not start: about {credits_needed} credits needed, {credits_available} available. Nothing was started and nothing was charged."
    ),
    "COHORT_COST_EXCEEDS_CAP": (
        "This cohort will not start: about {credits_needed} credits needed, {cap_remaining} left under your monthly cap. "
        "Nothing was started and nothing was charged."
    ),
    "COHORT_STAGE_NOT_BATCHABLE": (
        "Stage {stage} is not available in a cohort batch. Remove it from the manifest. Nothing was started and nothing was charged."
    ),
    "COHORT_TIER_LIMIT": (
        "This plan allows {limit} cases in one cohort and the manifest has {n}. Split the manifest. Nothing was started and nothing was charged."
    ),
    "COHORT_CASE_NOT_ALLOWED": (
        "{k} cases need data handling this deployment does not allow. Nothing was started and nothing was charged. "
        "Remove them from the manifest or run them locally."
    ),
    "COHORT_MANIFEST_INVALID": "The manifest was not accepted ({reason}). Nothing was started and nothing was charged.",
    "REPLAY_CASE_UNAVAILABLE": "This run used a case you do not have. Verify the record, or replay on a public or synthetic input.",
    "REPLAY_QUOTA": "Replay limit reached for today ({limit} per day). Try again after {reset}.",
    "USAGE_NOT_ADMIN": "Usage reports are available to workspace admins only.",
    "USAGE_EMPTY": "No usage was recorded in {period}.",
    # SF5's text as the SX2 fixture carries it; a pin resolver may use it when F5 gives none. Passed through, never reworded.
    "REPLAY_IMPOSSIBLE": (
        "This stored run cannot be re-run exactly. {resource} release {release} is no longer available from its publisher and no copy is held. "
        "The stored result is unchanged. Supply a file whose SHA-256 starts {prefix}, or accept a new run on the nearest release, labelled approximate."
    ),
}
CODES = tuple(sorted(TEMPLATES))
F5_OWNED = ("REPLAY_IMPOSSIBLE",)  # text owned by SF5; passed through, so the SX2 message lint (G03) does not apply to it
SX2_OWNED = tuple(code for code in CODES if code not in F5_OWNED)
COHORT_REFUSALS = tuple(code for code in CODES if code.startswith("COHORT_"))
NOTHING_STARTED = "Nothing was started and nothing was charged"
FOOTER = "Reproduced is not valid: a match shows the run can be repeated, not that its result is right."  # SX2 section 5, closing line of every replay report

# Stand-in for F2b's message lint (acceptance test G03): the real guard is F2b's; this one holds the line in this package's own tests.
_BANNED = re.compile(r"diagnos|pathogenic|treat|dose|dosing|cure|recommend|guarantee", re.IGNORECASE)
MAX_WORDS = 40


def render(code: str, **fields: Any) -> str:
    """Fill the template of ``code``; an unknown code or a missing field raises. The error for an unknown code has a fixed text and does not repeat it."""
    template = TEMPLATES.get(code) if isinstance(code, str) else None
    if template is None:
        raise KeyError("no fixed text for this code")
    return template.format(**fields)


def fmt_int(value: int) -> str:
    """A whole number with thousands separators, as the messages show credits."""
    return "{:,}".format(int(value))


def ceil2(value: float) -> int:
    """Round UP to two significant figures (SX2 section 4, F6b step 1): a refused cohort never shows a need at or below what is available."""
    n = int(math.ceil(value))
    if n < 100:
        return n
    step = 10 ** (len(str(n)) - 2)
    return int(math.ceil(n / step) * step)


def lint_message(text: str) -> list[str]:
    """Problems found in a message by the stand-in lint: a clinical or promissory word, or more than 40 words. Empty when clean."""
    problems = []
    if _BANNED.search(text):
        problems.append("banned_word")
    if len(text.split()) > MAX_WORDS:
        problems.append("too_long")
    return problems
