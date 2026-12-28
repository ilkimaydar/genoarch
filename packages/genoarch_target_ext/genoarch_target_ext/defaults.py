"""Owner decisions built under the specification's proposed default (R13 brief, item 9), and the licence readings that stay open.

Every output of this package that depends on a choice only the owner can make carries the label `DEFAULT_ASSUMED` and the decision id. The choice sits
in one object, `Settings`; a test per decision shows that another value changes the output. A value the caller changed reads `CALLER_SET`, never
`DEFAULT_ASSUMED`. Decision ids are the register's own where one exists (OD-056, OD-022) and the specification's local id otherwise.

Sources, by file name only: `decisions_needed_read.tsv` (proposed defaults D1, D3, D8), `DEC01_decision_map.tsv` (OD ids), `IFC04_themes.tsv`
(theme TH09), `S09 - Target assessment.md` (sections 2, 3, 4 and backlog), `S10 - Structure and binding site.md` (sections 3, 10).
Research use only. Nothing here signs, accepts terms or contacts anyone.
"""

from __future__ import annotations

from dataclasses import dataclass, fields, replace
from typing import Any

LABEL = "DEFAULT_ASSUMED"
CALLER_SET = "CALLER_SET"
UNVERIFIED_LABEL = "UNVERIFIED"


@dataclass(frozen=True)
class Decision:
    """One owner decision: its register id, the question, the default this package builds under, the other values it accepts, and the tasks it touches."""

    key: str
    decision_id: str
    spec_ids: tuple[str, ...]
    question: str
    default: str
    alternatives: tuple[str, ...]
    tasks: tuple[str, ...]
    source: str


DECISIONS: tuple[Decision, ...] = (
    Decision(
        "table_state",
        "OD-056",
        ("S09-O1",),
        "Who signs the modality-fit table (an expert reviewer for the S09 modality rules)?",
        "draft_unsigned",
        ("signed_by_expert_reviewer",),
        ("S09/B2",),
        "DEC01_decision_map.tsv; S09 section 4 (the table is a draft for expert sign-off)",
    ),
    Decision(
        "share_alike_panel",
        "A10-D1",
        ("S09-D1", "decisions_needed D1"),
        "Accept share-alike taint on reports that use class C evidence, or gate that evidence behind an opt-in?",
        "off_opt_in_gate",
        ("on_accept_share_alike",),
        ("S09/B7",),
        "decisions_needed_read.tsv (D1: gate behind an opt-in, off for paid tiers); S09 section 2 params share_alike_panel=false",
    ),
    Decision(
        "pharos",
        "S09-B7-PHAROS",
        ("S09 section 2 params", "S09 section 3"),
        "Is the Pharos development-level label fetched at all (class D, terms unread)?",
        "off",
        ("on_context_label_only",),
        ("S09/B7",),
        "S09 section 2 (params.pharos=false) and section 3 (class D, default off; keep label, URL, hash)",
    ),
    Decision(
        "licence_authority",
        "IFC04-TH09",
        ("TH09", "VER16-D4"),
        "When the specification and the resource register give different licence classes, which wins?",
        "register_wins",
        ("spec_wins", "fail_closed"),
        ("S09/B7", "S10/2"),
        "IFC04_themes.tsv (TH09 proposed default: the register wins until the owner decides); VER16_tracker_rows.tsv (VER16-D4: register wins)",
    ),
    Decision(
        "wording_review",
        "A9-WORDING",
        ("S09 backlog B13",),
        "Has the A9 wording review of the fixed texts been done?",
        "unreviewed_draft",
        ("reviewed",),
        ("S09/B13",),
        "S09 section 10 (B13 flag: A9 wording review); no numbered decision id exists for it",
    ),
    Decision(
        "afdb_terms",
        "S10-D3",
        ("A10-D3", "decisions_needed D3"),
        "Is the AlphaFold DB licence confirmed, so that coordinates may be stored and re-served?",
        "link_out_only",
        ("cc_by_confirmed",),
        ("S10/2",),
        "decisions_needed_read.tsv (D3: link out until the terms are read); S10 section 3",
    ),
    Decision(
        "user_prediction_upload",
        "S10-D8",
        ("OD-022", "decisions_needed D8"),
        "Accept user-supplied AlphaFold Server or AlphaFold 3 outputs at all?",
        "refuse",
        ("accept_class_d_tainted",),
        ("S10/12",),
        "decisions_needed_read.tsv (D8: refuse in the first release); DEC01_decision_map.tsv (OD-022); "
        "a refusal is a Denial with code licence_forbids (VER16-D1, SF6 4.1)",
    ),
    Decision(
        "third_party_echo",
        "VER16-D2",
        ("VER16-05", "VER16-06"),
        "How is third-party free text (a gene symbol, a disease label) marked when a spec-fixed message echoes it?",
        "replace_by_identifier",
        ("quote_and_label", "refuse_input"),
        ("S09/B13",),
        "VER16_tracker_rows.tsv (VER16-D2 proposed default: replace by the identifier when the label fails a conservative check)",
    ),
    Decision(
        "ligand_exclusion",
        "S10-T8-LIST",
        ("S10 backlog 8",),
        "The additive-ligand exclusion list is owner-reviewed; what happens until it is?",
        "withhold_until_reviewed",
        ("provisional_flagged",),
        ("S10/8",),
        "S10 section 4 step 6 and section 10 (task 8: the owner reviews the list); no numbered decision id exists for it",
    ),
)
DECISION_BY_KEY: dict[str, Decision] = {d.key: d for d in DECISIONS}

# Licence readings that stay open (R13 brief item 9: a LICENCE-flagged source is read from a fixture only and stays UNVERIFIED).
UNVERIFIED_READINGS: dict[str, str] = {
    "LIC-G2P": "Gene2Phenotype terms are unread; Open Targets lists EMBL-EBI terms, class D (S09 section 3).",
    "LIC-CLINGEN": (
        "ClinGen dosage files are CC0 per A4, the README was unreadable and the re-read is pending (S09 section 3); the register has no verified class."
    ),
    "LIC-DEPMAP": "DepMap terms page is bot-gated; A8 says CC BY 4.0; class D until read (S09 section 3).",
    "LIC-BADONYI-MARSH": "The Badonyi and Marsh label sets sit on OSF (osf.io/z4dcp); their terms are unread (S09 section 5).",
    "LIC-OT-RETENTION": "Whether Open Targets keeps older release folders is UNVERIFIED (S09 sections 3 and 6).",
    "LIC-GTEX": "GTEx class is unresolved: A10 says D, A4 says cacheable (S09 section 3).",
    "LIC-PROBES": "Probes and Drugs: the Open Targets page says CC-BY 4.0, its own site CC BY-SA 4.0; handled as share-alike (S09 section 3).",
    "LIC-PHAROS": "Pharos states no licence on its about page; limits UNVERIFIED (S09 section 3).",
}


@dataclass(frozen=True)
class Settings:
    """The one place where the owner's choices live. Defaults are the proposed defaults; any other accepted value is `CALLER_SET`."""

    table_state: str = DECISION_BY_KEY["table_state"].default
    share_alike_panel: str = DECISION_BY_KEY["share_alike_panel"].default
    pharos: str = DECISION_BY_KEY["pharos"].default
    licence_authority: str = DECISION_BY_KEY["licence_authority"].default
    wording_review: str = DECISION_BY_KEY["wording_review"].default
    third_party_echo: str = DECISION_BY_KEY["third_party_echo"].default
    afdb_terms: str = DECISION_BY_KEY["afdb_terms"].default
    user_prediction_upload: str = DECISION_BY_KEY["user_prediction_upload"].default
    ligand_exclusion: str = DECISION_BY_KEY["ligand_exclusion"].default

    def __post_init__(self) -> None:
        for decision in DECISIONS:
            value = getattr(self, decision.key)
            if value != decision.default and value not in decision.alternatives:
                raise ValueError(f"{decision.key}: {value!r} is not one of {(decision.default, *decision.alternatives)}")

    def changed(self, **values: str) -> Settings:
        """A copy with some choices replaced (validated again)."""
        unknown = set(values) - {f.name for f in fields(self)}
        if unknown:
            raise ValueError(f"unknown setting: {sorted(unknown)}")
        return replace(self, **values)

    def label(self, key: str) -> str:
        """`DEFAULT_ASSUMED` while the value is the proposed default, `CALLER_SET` once the caller chose another."""
        return LABEL if getattr(self, key) == DECISION_BY_KEY[key].default else CALLER_SET

    def assumption(self, key: str) -> dict[str, Any]:
        """One audit row for a decision: setting name, decision id, value, label."""
        decision = DECISION_BY_KEY[key]
        return {"setting": key, "decision": decision.decision_id, "value": getattr(self, key), "label": self.label(key)}

    def assumptions(self, keys: tuple[str, ...] | list[str]) -> list[dict[str, Any]]:
        """Audit rows for the decisions an output depends on, sorted by key."""
        return [self.assumption(k) for k in sorted(keys)]


DEFAULT_SETTINGS = Settings()


def decision_table() -> list[dict[str, Any]]:
    """Every decision as a plain row (for the README table and the tracker rows)."""
    return [
        {
            "setting": d.key,
            "decision": d.decision_id,
            "default": d.default,
            "alternatives": list(d.alternatives),
            "tasks": list(d.tasks),
            "source": d.source,
        }
        for d in DECISIONS
    ]
