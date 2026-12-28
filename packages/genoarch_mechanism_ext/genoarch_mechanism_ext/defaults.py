"""The owner decisions that the R13 pool tasks of S06 and S07 wait on, each with the recommended default of the decision register.

Every output of this package that depends on one of these choices says so: it carries a label `DEFAULT_ASSUMED` with the decision id and the option
letter (or `OWNER_CHOSEN` when a caller picked another option). The choices live in one object, `ASSUMED`; every function that depends on a choice takes
`settings` and defaults to it, and a test per decision shows that another option changes the output.

Source of the decision rows: the register's answer template and decision map (`DEC01_answer_template.tsv`, `DEC01_decision_map.tsv`), read in this work.
Status in both files: open, no owner answer recorded. Option texts below are paraphrases. Nothing here is a legal conclusion; where counsel or a clinician
must read something, the output says `UNVERIFIED` or `UNREVIEWED_DRAFT`.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import Any

DEFAULT_ASSUMED = "DEFAULT_ASSUMED"
OWNER_CHOSEN = "OWNER_CHOSEN"
REGISTER_STATUS = "open; no owner answer recorded in the register exports read (DEC01)"
SYNTHETIC_NOTICE = "SYNTHETIC, not a real person"
RUO_NOTICE = "Research use only. Not a clinical report and not medical advice. This output supports research triage and nothing else."


@dataclass(frozen=True)
class Decision:
    """One register row: id, the spec-local ids it also answers, a short question, the options (paraphrased) and the recommended default."""

    decision_id: str
    also_answers: tuple[str, ...]
    question: str
    options: dict[str, str]
    default: str
    tasks: tuple[str, ...]


DECISIONS: dict[str, Decision] = {
    d.decision_id: d
    for d in (
        Decision(
            "OD-001",
            ("S06-D1", "D23"),
            "Operator status and charging: is this deployment a non-commercial university vehicle that charges no credits?",
            {
                "A": "non-commercial vehicle, no credits charged, non-commercial modules allowed (one shared flag for S04, S06 and S13)",
                "B": "commercial profile: non-commercial modules switched off, open substitutes only",
                "C": "charge credits and buy commercial licences",
            },
            "A",
            ("S06/2", "S06/7"),
        ),
        Decision(
            "OD-002",
            ("S06-D2", "D46"),
            "May a value derived from class D data be persisted?",
            {
                "A": "never persist class D derived values; recompute per request",
                "B": "persist derived LLRs once a terms read allows derived values",
                "C": "persist with request-scoped expiry only",
            },
            "A",
            ("S06/2", "S06/4"),
        ),
        Decision(
            "OD-003",
            ("D20", "D49"),
            "Retention versus reanalysis",
            {"A": "process and discard, 30-day purge default, local-only watch", "B": "hosted watch (needs an IRB protocol first)"},
            "A",
            ("S07/16",),
        ),
        Decision(
            "OD-004",
            ("D114",),
            "Vendor no-PHI clauses versus what the platform stores",
            {
                "A": "design so that no PHI is stored (ids and hashes only); counsel says whether HPO terms plus variant ids count",
                "B": "sign a BAA where offered",
            },
            "A",
            ("S07/16",),
        ),
        Decision(
            "OD-005",
            ("D27", "D35"),
            "PHI and data-intake policy",
            {"A": "structured input by default; free text and VCF only behind a warned gate with identifier stripping", "C": "structured terms only"},
            "A",
            ("S07/16", "S07/2"),
        ),
        Decision(
            "OD-006",
            ("D34",),
            "Review of data leaving in third-party calls",
            {"A": "one consolidated data-flow review by counsel before the first release", "B": "per-stage reviews"},
            "A",
            ("S07/16",),
        ),
        Decision(
            "OD-011",
            ("D110",),
            "Counsel and research-office package",
            {"A": "send now and run owner-only until answered", "B": "send after the first prototype"},
            "A",
            ("S07/16",),
        ),
        Decision(
            "OD-017",
            ("D1", "D79", "A10-D1"),
            "Share-alike policy (CC BY-SA taint)",
            {
                "A": (
                    "opt-in 'include share-alike evidence', off for any charged tier, "
                    "class C rows in a separate attributed panel with a licence_taint watermark"
                ),
                "B": "accept share-alike on all reports",
                "C": "exclude class C sources",
            },
            "A",
            ("S06/2",),
        ),
        Decision(
            "OD-028",
            (),
            "RNA-seq and proteomics tool licences in S07",
            {
                "A": "academic non-commercial mode only and the user-run container (results mode) until each licence is re-read",
                "B": "replace the tools with permissive methods",
                "C": "drop the lane",
            },
            "A",
            ("S07/7", "S07/2"),
        ),
        Decision(
            "OD-031",
            ("D72", "D130", "D149"),
            "Primary terms reads still outstanding",
            {
                "A": "treat an unread source as class D (request-scoped, never persisted) until a human records its class",
                "B": "block each dependent task until the terms are read",
                "C": "exclude the source",
            },
            "A",
            ("S06/2", "S06/4", "S06/7", "S07/3", "S07/8"),
        ),
        Decision(
            "OD-054",
            ("D47",),
            "S07 prep container distribution",
            {
                "A": "open-source container run locally by the user, results mode only",
                "B": "hosted pipeline (conflicts with the PHI rule)",
                "C": "drop the RNA lane",
            },
            "A",
            ("S07/2",),
        ),
        Decision(
            "OD-055",
            ("D52",),
            "Clinical geneticist review of clinician-facing wording",
            {
                "A": "one clinical geneticist collaborator reviews all stages",
                "B": "one reviewer per stage",
                "C": "ship drafts labelled unreviewed until a reviewer is found",
            },
            "A",
            ("S06/3", "S06/11"),
        ),
    )
}
"""Option C of OD-055 is the interim label the register's default names ("A, with C as the interim label"); here the label is `UNREVIEWED_DRAFT`."""


@dataclass(frozen=True)
class AssumedDefaults:
    """The choices in force. The defaults are the register's recommended options; `with_option` returns a copy with one option changed."""

    options: tuple[tuple[str, str], ...] = field(default_factory=lambda: tuple(sorted((d.decision_id, d.default) for d in DECISIONS.values())))
    charged_tier: bool = False
    """Not a register decision: whether this run belongs to a paid tier. OD-001 option A says no paid tier until counsel confirms operator status."""

    def option(self, decision_id: str) -> str:
        """The option letter in force for a decision id."""
        return dict(self.options)[decision_id]

    def with_option(self, decision_id: str, letter: str) -> AssumedDefaults:
        """A copy with one option changed; an unknown decision or option raises ValueError."""
        if decision_id not in DECISIONS or letter not in DECISIONS[decision_id].options:
            raise ValueError("unknown decision or option")
        merged = dict(self.options)
        merged[decision_id] = letter
        return replace(self, options=tuple(sorted(merged.items())))

    def label(self, decision_id: str) -> dict[str, str]:
        """`{decision_id, option, label, register_status}`: DEFAULT_ASSUMED while the option is the register default, else OWNER_CHOSEN."""
        letter = self.option(decision_id)
        mark = DEFAULT_ASSUMED if letter == DECISIONS[decision_id].default else OWNER_CHOSEN
        return {"decision_id": decision_id, "option": letter, "label": mark, "register_status": REGISTER_STATUS}

    def labels(self, *decision_ids: str) -> list[dict[str, str]]:
        """Labels for several decisions, in the order given, without repeats."""
        seen: list[str] = []
        for decision_id in decision_ids:
            if decision_id not in seen:
                seen.append(decision_id)
        return [self.label(decision_id) for decision_id in seen]

    # --- what each option means for the code (the effect is tested per decision) -------------------------------------------------------------
    @property
    def non_commercial_vehicle(self) -> bool:
        """OD-001 A: the deployment is the non-commercial vehicle; with a paid tier in force it is not."""
        return self.option("OD-001") == "A" and not self.charged_tier

    @property
    def persist_class_d_derived(self) -> bool:
        """OD-002: only options B and C persist a value derived from class D content (C with a request-scoped expiry)."""
        return self.option("OD-002") in ("B", "C")

    @property
    def share_alike_mode(self) -> str:
        """OD-017: `opt_in` (A), `always` (B) or `never` (C)."""
        return {"A": "opt_in", "B": "always", "C": "never"}[self.option("OD-017")]

    @property
    def unread_policy(self) -> str:
        """OD-031: what happens to a source whose terms no human has read: `class_d` (A), `block` (B) or `exclude` (C)."""
        return {"A": "class_d", "B": "block", "C": "exclude"}[self.option("OD-031")]

    @property
    def retention_days(self) -> int:
        """OD-003 A: a 30-day purge default (the register's words); option B is a hosted watch that needs an IRB protocol first and is not built here."""
        if self.option("OD-003") != "A":
            raise ValueError("OD-003 option B needs an IRB protocol and is not built in this package")
        return 30


THEME_DEFAULTS: dict[str, tuple[str, str]] = {
    "TH08": ("a", "the shipped licence enum with U (unknown fails closed); the register is the licence authority"),
    "TH10": ("a", "PinRef at package boundaries"),
    "TH12": ("a", "token action plus detail text, the sentence cut at 300 characters"),
    "TH13": ("a", "each owner adds an A10 reason column to its code table"),
    "TH14": ("a", "keep the payload-or-abstention rule; licence and credit reasons become denials"),
    "TH01": ("a", "VariantKey is the one wire form of a variant"),
    "TH20": ("a", "S06 candidates carry a mechanism of S07's six values; until built, a shim takes it from the caller's map and sets unknown otherwise"),
}
"""Defaults of the interface themes of IFC04 (`IFC04_themes.tsv`, column recommended_default) that touch these tasks. They are builder defaults, not
owner answers."""


def theme_label(theme_id: str) -> dict[str, str]:
    """The label of an IFC04 theme default: `DEFAULT_ASSUMED`, the option letter and what the option says."""
    option, meaning = THEME_DEFAULTS[theme_id]
    return {
        "decision_id": theme_id,
        "option": option,
        "label": DEFAULT_ASSUMED,
        "register_status": f"IFC04 theme default, owner confirmation pending: {meaning}",
    }


ASSUMED = AssumedDefaults()
"""The one settings object: every decision at the register's recommended default."""


def as_jsonable(settings: AssumedDefaults) -> dict[str, Any]:
    """The choices in force as plain data, for the example output."""
    return {"options": dict(settings.options), "charged_tier": settings.charged_tier}
