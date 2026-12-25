"""Owner decisions that the specs leave open, built here under their recommended defaults (brief item 9 of the R13 wave).

Every decision sits in one frozen settings object, `DecisionSettings`; `DEFAULT_SETTINGS` holds the defaults. A module that behaves differently under a
decision reads the field and stamps its output with `DecisionSettings.stamp(...)`, which gives each decision id, the setting, its value and the label
`DEFAULT_ASSUMED` (value equals the default) or `NON_DEFAULT_ASSUMED` (it does not). Neither label is an owner record: no owner has answered any of these.

Where each default comes from (files named, no path):
* D-S20-3, D-S20-4, D-S20-5, D-S20-6, SX3-D3, SX3-D4, SX3-D6: the spec's own wording of the decision or of its default (S20 §3 and §10, SX3 §10 and
  `DEC01_decision_map.tsv`, whose recommended-default column repeats the SX3 defaults).
* D-S20-1, O3: `DEC01_decision_pack.md` 3.1 (OD-031: option A, class D until a person records the class) and 3.7 (OD-018: option A with C, no derived table
  redistributed, nothing derived stored). The map lists D-S20-1 under OD-018, OD-027 and OD-031 and `S04-O3` under OD-018.
* D-S20-2: the spec states no default. Read from S20 §3 "Default rule" (the platform ingests tool outputs; users run the tools locally) and `DEC01`
  OD-027 option A (user-side tools and separate processes only, no bundling). UNVERIFIED as the owner's choice.
* OD-031: option A of `DEC01_decision_pack.md` 3.1; it governs the gene-model source (MANE terms UNVERIFIED, S20 §3).
"""

from __future__ import annotations

from dataclasses import dataclass, fields, replace
from typing import Any

from .constants import DEFAULT_ASSUMED, NON_DEFAULT_ASSUMED


@dataclass(frozen=True)
class DecisionSpec:
    """One open decision: its id, the settings field that holds it, the default, the other values the code understands and where the default comes from."""

    decision_id: str
    field: str
    question: str
    default: str
    alternatives: tuple[str, ...]
    basis: str


DECISION_SPECS: tuple[DecisionSpec, ...] = (
    DecisionSpec(
        "D-S20-1",
        "snapshot_storage",
        "How is a snapshot of a restricted or unread source kept (ClinGen dosage, gnomAD-SV)?",
        "digest_only",
        ("body_kept",),
        "DEC01 pack 3.1 OD-031 option A (class D, request-scoped, never persisted) and 3.7 OD-018 option A with C (nothing derived stored)",
    ),
    DecisionSpec(
        "O3",
        "redistribution",
        "May a thinned gnomAD-SV track be redistributed?",
        "none",
        ("thinned_track",),
        "S20 §3 (class C, O3) and DEC01 pack 3.7 OD-018 option A with C: redistribute no derived tables",
    ),
    DecisionSpec(
        "D-S20-2",
        "annotsv_route",
        "May an E3 upload run through AnnotSV on a worker?",
        "import_only",
        ("worker_e3",),
        "S20 §3 Default rule (users run the tools locally, the platform ingests outputs) and DEC01 pack OD-027 option A; "
        "the spec states no default (UNVERIFIED)",
    ),
    DecisionSpec(
        "D-S20-3",
        "svanna_route",
        "Is the platform non-commercial, so that SvAnna may run on a worker?",
        "import_only",
        ("worker_non_commercial",),
        "S20 §10 D-S20-3 (default no)",
    ),
    DecisionSpec(
        "D-S20-4",
        "expansionhunter_route",
        "Import-only ExpansionHunter, or a v5.0.0 worker?",
        "import_only",
        ("worker_v5",),
        "S20 §3 tool table (import output files; a v5.0.0 worker needs counsel) and DEC01 pack OD-027 option A",
    ),
    DecisionSpec(
        "D-S20-5",
        "decipher",
        "Does DECIPHER stay excluded, or does a human sign its agreement?",
        "excluded",
        ("agreement_signed",),
        "S20 §3 source table (excluded; deep links) and DEC01 pack OD-024 option A (exclude from v1)",
    ),
    DecisionSpec(
        "D-S20-6",
        "contract_edits",
        "Are the edits to the S02 to S06 contracts approved?",
        "approved_one_amendment",
        ("not_approved",),
        "S20 §2 'Minimal changes to existing specs' and DEC01 pack OD-044 option A (one consolidated amendment signed once)",
    ),
    DecisionSpec(
        "OD-031",
        "unread_terms",
        "What applies to a source whose primary terms nobody has read (the MANE gene models)?",
        "class_d_until_read",
        ("block_until_read",),
        "DEC01 pack 3.1 OD-031 option A (treat as class D until a person records the class)",
    ),
    DecisionSpec(
        "SX3-D3",
        "corpus_handling",
        "Ship a derived case index, build it in the browser from the pinned release, or look it up on a server?",
        "browser_local",
        ("derived_index_shipped", "server_lookup"),
        "SX3 §10 SX3-D3 default (b) until counsel reads the case-data terms",
    ),
    DecisionSpec(
        "SX3-D4",
        "resolves_with_enum",
        "Add the four new resolves_with members to the closed list now, or defer to OD-044?",
        "add_now",
        ("defer",),
        "SX3 §10 SX3-D4 default: add now",
    ),
    DecisionSpec(
        "SX3-D6",
        "withdrawal",
        "On consent withdrawal: tombstone keeping month and outcome class, delete all, or keep?",
        "tombstone_keep_month_and_outcome_class",
        ("delete_all", "keep"),
        "SX3 §10 SX3-D6 default (a), counsel to confirm",
    ),
)
SPEC_BY_ID = {spec.decision_id: spec for spec in DECISION_SPECS}
SPEC_BY_FIELD = {spec.field: spec for spec in DECISION_SPECS}


@dataclass(frozen=True)
class DecisionSettings:
    """The value of every open decision; the defaults are the specs' recommended ones. Build another with `with_value`."""

    snapshot_storage: str = "digest_only"
    redistribution: str = "none"
    annotsv_route: str = "import_only"
    svanna_route: str = "import_only"
    expansionhunter_route: str = "import_only"
    decipher: str = "excluded"
    contract_edits: str = "approved_one_amendment"
    unread_terms: str = "class_d_until_read"
    corpus_handling: str = "browser_local"
    resolves_with_enum: str = "add_now"
    withdrawal: str = "tombstone_keep_month_and_outcome_class"

    def __post_init__(self) -> None:
        for spec in DECISION_SPECS:
            value = getattr(self, spec.field)
            if value != spec.default and value not in spec.alternatives:
                raise ValueError(f"{spec.decision_id}: the value is not one of the values this package understands")

    def with_value(self, decision_id: str, value: str) -> "DecisionSettings":
        """A copy with one decision set to another value (a hypothetical choice, never an owner record)."""
        spec = SPEC_BY_ID[decision_id]
        return replace(self, **{spec.field: value})

    def value_of(self, decision_id: str) -> str:
        """The current value of one decision."""
        return getattr(self, SPEC_BY_ID[decision_id].field)

    def label_of(self, decision_id: str) -> str:
        """`DEFAULT_ASSUMED` when the value equals the spec's default, otherwise `NON_DEFAULT_ASSUMED`."""
        spec = SPEC_BY_ID[decision_id]
        return DEFAULT_ASSUMED if getattr(self, spec.field) == spec.default else NON_DEFAULT_ASSUMED

    def stamp(self, *decision_ids: str) -> list[dict[str, Any]]:
        """The label rows an output carries for the decisions it was built under, sorted by decision id."""
        rows = []
        for decision_id in sorted(set(decision_ids)):
            spec = SPEC_BY_ID[decision_id]
            rows.append(
                {
                    "decision": decision_id,
                    "setting": spec.field,
                    "value": getattr(self, spec.field),
                    "default": spec.default,
                    "label": self.label_of(decision_id),
                    "owner_record": None,
                    "basis": spec.basis,
                }
            )
        return rows


DEFAULT_SETTINGS = DecisionSettings()


def stamp_output(output: dict[str, Any], settings: DecisionSettings, *decision_ids: str) -> dict[str, Any]:
    """Return a copy of `output` with the label rows under the key `default_assumed` (a list, one row per decision)."""
    labelled = dict(output)
    labelled["default_assumed"] = settings.stamp(*decision_ids)
    return labelled


def settings_fields() -> list[str]:
    """The names of the settings fields (for tests and docs)."""
    return [item.name for item in fields(DecisionSettings)]
