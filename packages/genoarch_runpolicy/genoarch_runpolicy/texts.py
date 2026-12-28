"""Fixed texts. Every string a user can read from this package is one of these templates; none is built from input.

Source of the wording: SX1 section 5 (`sx1_messages.json`, groups F6a and F2b) and SX2 section 5 (`messages.synthetic.json`, the three LOCAL_* codes).
Both files mark their texts "proposed, pending counsel review" (OD-013); the wording here is a copy, not a legal reading. A test compares each text
with the example files when they are present, and runs every text through the shared output guard (F2b), as SX1 check F2B-6.05 asks.

Two texts are this package's own additions and are listed as UNVERIFIED in the README: POLICY_HASH_MISMATCH and the policy-name rule text.
"""
from typing import Dict

TEXTS: Dict[str, str] = {
    # F6a (SX1 section 5, sx1_messages.json group F6a)
    "POLICY_ALPHA_NOT_PRESET": "The error budget must be one of 0.05, 0.10 or 0.20, or the stage default.",
    "POLICY_ALPHA_FLOOR": (
        "An error budget of {alpha} cannot be certified with {n} past solved cases in this group; "
        "the smallest budget this group supports is {floor}. Choose a looser setting."
    ),
    "POLICY_ALPHA_UNAVAILABLE": "{stage} has no threshold table for an error budget of {alpha}. Choose another setting or use the stage default.",
    "POLICY_ASOF_MISMATCH": "The as-of date in the run request differs from the run policy. Nothing was run.",
    "ASOF_NO_SNAPSHOT_A": (
        "This run cannot be reproduced as of {date}: no release of {resource} dated {rule_text} that day is held, so nothing was substituted. "
        "The earliest held release is dated {earliest}; choose that date or later, or supply an archived copy of {resource} released before it."
    ),
    "ASOF_NO_SNAPSHOT_B": (
        "This run cannot be reproduced as of {date}: no release of {resource} dated {rule_text} that day is held, so nothing was substituted. "
        "{resource} keeps no dated history; use a resource that does, or run without an as-of date."
    ),
    "BUDGET_NA": "budget not applicable",
    "BUDGET_NOTE": "The error budget was set on past solved cases. It is not an error rate for this person.",
    "HEADER": "Run policy: {name}; error budget {alpha_text}; knowledge as of {asof_text}; excluded {excl_text}; carry-forward {cf_text}; policy {hash12}.",
    "TRIED_ONE": "{n} setting tried on this case version.",
    "TRIED_MANY": "{n} settings tried on this case version.",
    # F2b (SX1 section 5)
    "GUARD_REFUSED": (
        "Output withheld: it failed the shared output check (rule {rule}). Nothing from it was shown or stored. "
        "This is a platform fault to fix, not a finding about your case. Research use only; not a treatment recommendation."
    ),
    "REVIEW_REQUIRED": (
        "Access to compound and screening steps is paused for review after repeated blocked requests. A person must clear it. Other steps are not affected."
    ),
    # F6d (SX2 section 5)
    "LOCAL_NETWORK_REACHABLE": "This container can reach a network, so it will not start. Start it with networking turned off.",
    "LOCAL_BUNDLE_MISMATCH": (
        "The reference bundle does not match its manifest (files that differ: {n}). Nothing was run. Rebuild or re-download the bundle."
    ),
    "LOCAL_EXPORT_BLOCKED": (
        "Export stopped: a field that may hold genotype data was found. Nothing was written. The loss manifest lists what was left out."
    ),
    # This package's own additions (UNVERIFIED: not in the specifications)
    "POLICY_HASH_MISMATCH": "The run request names a different run policy than the one supplied. Nothing was run.",
}

# Origin line for an export that came from a local run and was imported (SX2 section 4, F6d item 5).
ORIGIN_LOCAL = "local, not platform-issued"

# Notice carried by every derived-only export (the string of the SX2 example `f6d_local_profile.synthetic.json`).
RUO_EXPORT_NOTICE = "Research use only. Derived data; no genotypes."


def render(code: str, **slots: object) -> str:
    """Return the fixed text for `code` with its slots filled; an unknown code or a missing slot is an error, never a guess. The error for an unknown code has
    a fixed text: it does not repeat the code (VER15-27)."""
    template = TEXTS.get(code) if isinstance(code, str) else None
    if template is None:
        raise KeyError("no fixed text for this code")
    return template.format(**slots)
