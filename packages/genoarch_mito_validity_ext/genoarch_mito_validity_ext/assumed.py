"""Recorded defaults for the owner decisions of SB3 (section "Owner decisions"), in one settings object.

The task pool of this package holds tasks that the R12 Task selection rule left out because they depend on an owner decision (flag OWNER) or a licence reading
(flag LICENCE). They are built here under the default that SB3 recommends and every output says so: each output carries `assumptions`, one row per decision
that shaped it, labelled DEFAULT_ASSUMED while the setting equals the recommended default. Changing a value in `Settings` changes the output (tests show it) and
the row's label becomes NOT_DEFAULT. Nothing here records that an owner agreed.
"""

from __future__ import annotations

from typing import Any, Dict, Literal, Sequence, Tuple

from ._base import Strict

LABEL = "DEFAULT_ASSUMED"
NOT_DEFAULT = "NOT_DEFAULT"

# decision id -> (topic, the recommended default as SB3 words it, the setting that carries it)
DECISIONS: Dict[str, Tuple[str, str, str]] = {
    "SB3-D1": (
        "scope of 4a and edits to other specifications",
        "edits to other specifications stay proposals (PATCH_NOTES); 4a is retitled in the proposal only",
        "edits_applied",
    ),
    "SB3-D2": (
        "mtDNA frequency source",
        "gnomAD v3.1 with FREQ_SOURCE_DEVIATION only after O3 is settled; until then PM2, BA1 and BS1 are person-entered",
        "freq_source",
    ),
    "SB3-D3": ("ClinGen and PanelApp terms", "open_only runs drop PanelApp-submitted GenCC rows until counsel rules on L02A-13", "open_only"),
    "SB3-D4": ("gate semantics", "Step 4 flags only; 9d holds on CONFLICT and LIMITED_OR_BELOW and gives a notice on UNKNOWN", "gate_mapping"),
    "SB3-D5": ("placement of 4d", "a Step 4 sub-step with an interface that Steps 5 and 8 call; S05 gets the reading list, not counts", "s05_receives"),
    "SB3-D6": ("literature egress", "E1 for genes; E2 per run with a ledger row; no phenotype or free text ever", "variant_egress"),
    "SB3-D7": (
        "text-mining services",
        "PubTator 3 and LitVar 2 only after a person reads terms and endpoints; other portals are link-outs",
        "text_mining_terms_read",
    ),
    "SB3-D8": ("language models", "none in matching, counting or labels in v1", "language_model"),
    "SB3-D9": ("library gap", "the library owner adds the ten missing records; until then they are cited by DOI only", "library_gap"),
}


class Settings(Strict):
    """The recommended defaults, one field per decision. `Settings()` is the default; any other value is a caller's choice, not an owner's decision."""

    freq_source: Literal["none", "gnomad_v3.1"] = "none"  # SB3-D2
    open_only: bool = True  # SB3-D3
    restricted_submitter_markers: Tuple[str, ...] = ("panelapp",)  # SB3-D3: lower-case parts of a submitter name; the real strings are UNVERIFIED
    gate_mapping: Literal["flags_only", "hold_on_unknown"] = "flags_only"  # SB3-D4: the second value is the stricter reading SB3 advises against
    s05_receives: Literal["reading_list", "reading_list_and_counts"] = "reading_list"  # SB3-D5
    variant_egress: Literal["E2_per_run", "E1_only"] = "E2_per_run"  # SB3-D6
    text_mining_terms_read: bool = False  # SB3-D7
    language_model: Literal["none"] = "none"  # SB3-D8: no other value exists
    edits_applied: Literal["proposed_only"] = "proposed_only"  # SB3-D1
    library_gap: Literal["cite_by_doi"] = "cite_by_doi"  # SB3-D9


DEFAULT_SETTINGS = Settings()


class AssumptionRow(Strict):
    """One decision that shaped an output: its id, the label, the value used, the recommended default and where the default is written."""

    decision_id: str
    label: Literal["DEFAULT_ASSUMED", "NOT_DEFAULT"]
    topic: str
    value: str
    default: str
    source: str


def _text(value: Any) -> str:
    return ",".join(map(str, value)) if isinstance(value, (tuple, list)) else str(value)


def assumption_rows(settings: Settings, decision_ids: Sequence[str]) -> Tuple[AssumptionRow, ...]:
    """One row per requested decision, in id order. KeyError for an id that SB3 does not have."""
    rows = []
    for decision_id in sorted(set(decision_ids)):
        topic, recommended, field = DECISIONS[decision_id]
        value = getattr(settings, field)
        default = getattr(DEFAULT_SETTINGS, field)
        rows.append(
            AssumptionRow(
                decision_id=decision_id,
                label=LABEL if value == default else NOT_DEFAULT,
                topic=topic,
                value=_text(value),
                default=recommended,
                source="SB3 section Owner decisions",
            )
        )
    return tuple(rows)
