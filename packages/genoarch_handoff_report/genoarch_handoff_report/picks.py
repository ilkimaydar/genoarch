"""Every choice that a specification leaves to the owner, in one settings object (research use only).

IFC04 settles several interface themes with a recommended default and says the owner confirms it. This package builds under those defaults and labels every
result that depends on one DEFAULT_ASSUMED with the theme id (`DECISIONS` below; the theme table is IFC04_themes.tsv). The tables sit in `Picks`; a caller who
holds a different owner decision passes `DEFAULT_PICKS.replace(...)` and the outputs change with it (`tests/test_picks.py`). The report-model choice (theme
TH22) is not defaulted at all: it stays an owner item and `pending.report_model_choice` raises until a value is supplied.

Entries marked "IFC02 pick" are the IFC02 analyst's own picks, not wording from any specification; they are UNVERIFIED as requirements.
"""

from __future__ import annotations

import dataclasses
from dataclasses import dataclass, field
from typing import Any, Callable, Mapping, TypeVar

DEFAULT_ASSUMED = "DEFAULT_ASSUMED"
OWNER_ITEM = "OWNER_ITEM"

# theme id -> (title, status, the default that is built, IFC02 rows). Titles and defaults are written in my own words from IFC04_themes.tsv.
DECISIONS: dict[str, dict[str, Any]] = {
    "TH01": {
        "title": "variant identity",
        "status": DEFAULT_ASSUMED,
        "default": "the canonical key is the one wire form; A10 HgvsG text is display only",
        "rows": ["IF02-002", "IF02-009", "IF02-010"],
    },
    "TH02": {
        "title": "case, question and demo id forms",
        "status": DEFAULT_ASSUMED,
        "default": "ids are minted once in the shipped shapes; SYNTH and q_ labels move to a label field",
        "rows": ["IF02-091", "IF02-092", "IF02-129"],
    },
    "TH04": {
        "title": "optional disease link",
        "status": DEFAULT_ASSUMED,
        "default": "a hypothesis may have no disease id; the report prints 'no disease linked' and never invents one",
        "rows": ["IF02-031"],
    },
    "TH08": {
        "title": "licence class letters",
        "status": DEFAULT_ASSUMED,
        "default": "the shipped letters A to D plus U; U fails closed like D",
        "rows": ["IF02-044", "IF02-066"],
    },
    "TH10": {
        "title": "pin shape",
        "status": DEFAULT_ASSUMED,
        "default": "PinRef at package boundaries; release maps to exact for the report pin",
        "rows": ["IF02-023", "IF02-050", "IF02-062", "IF02-072", "IF02-073", "IF02-105"],
    },
    "TH11": {
        "title": "hashes, provenance references and digest field names",
        "status": DEFAULT_ASSUMED,
        "default": (
            "one canonical hash function, prefix handled at the edge, references mapped to run and sequence, hash-valued fields named *_digest or *_hash"
        ),
        "rows": ["IF02-011", "IF02-012", "IF02-037", "IF02-045", "IF02-061", "IF02-098", "IF02-102", "IF02-116"],
    },
    "TH12": {
        "title": "abstention record shape and resolving tokens",
        "status": DEFAULT_ASSUMED,
        "default": "an action token plus a detail text of at most 300 characters",
        "rows": ["IF02-028", "IF02-042", "IF02-043", "IF02-048", "IF02-060", "IF02-084"],
    },
    "TH13": {
        "title": "abstention reason words for stage codes",
        "status": DEFAULT_ASSUMED,
        "default": "the IFC02 per-code table until each owner adds a reason column",
        "rows": ["IF02-041", "IF02-051", "IF02-058", "IF02-131"],
    },
    "TH14": {
        "title": "payload or abstention; denial versus abstention",
        "status": DEFAULT_ASSUMED,
        "default": "a denied stage carries a denial and no output hash; consent_missing is a denial",
        "rows": ["IF02-059", "IF02-065"],
    },
    "TH15": {
        "title": "stage status, verdict and skip words",
        "status": DEFAULT_ASSUMED,
        "default": "word tables map the specification words to the shipped ones; no change to the workflow engine",
        "rows": ["IF02-013", "IF02-033", "IF02-040", "IF02-056", "IF02-057", "IF02-100"],
    },
    "TH20": {
        "title": "what S05, S06 and S07 pass on",
        "status": DEFAULT_ASSUMED,
        "default": "mechanism per gene is unknown until S06 emits it; the S07 candidate carries the S05 rank",
        "rows": ["IF02-001", "IF02-049"],
    },
    "TH21": {
        "title": "next-evidence kinds and sources",
        "status": DEFAULT_ASSUMED,
        "default": "one shape, kinds only from the registered union, unknown kinds raise",
        "rows": ["IF02-022", "IF02-053", "IF02-111"],
    },
    "TH22": {
        "title": "report, dossier and S17 model alignment",
        "status": OWNER_ITEM,
        "default": "none built: the owner picks which of the three report models is the render model",
        "rows": ["IF02-067", "IF02-068", "IF02-069"],
    },
    "TH23": {
        "title": "shared value types (Measured)",
        "status": DEFAULT_ASSUMED,
        "default": "wrap a stage number as Measured at the boundary; a withheld calibration gives the label uncalibrated",
        "rows": ["IF02-029", "IF02-032"],
    },
    "TH24": {
        "title": "case, governance and run records versus closed models",
        "status": DEFAULT_ASSUMED,
        "default": "stored models stay; board and demo shapes are views converted by adapter",
        "rows": ["IF02-079", "IF02-082", "IF02-085", "IF02-097", "IF02-104", "IF02-127", "IF02-128"],
    },
    "TH25": {
        "title": "audit events and replay outcome words",
        "status": DEFAULT_ASSUMED,
        "default": "an audit sink outside the provenance chain; an outcome word table",
        "rows": ["IF02-101", "IF02-106", "IF02-110", "IF02-126"],
    },
    "TH26": {
        "title": "review and sign-off records",
        "status": DEFAULT_ASSUMED,
        "default": "the review decision carries the evidence and wording hashes apart; decision words mapped by table; a fail-closed gate shim",
        "rows": ["IF02-117", "IF02-118", "IF02-119", "IF02-121", "IF02-124", "IF02-125"],
    },
}

T = TypeVar("T", bound=Callable[..., Any])
REGISTRY: dict[str, tuple[str, ...]] = {}


def default_assumed(*theme_ids: str) -> Callable[[T], T]:
    """Mark an adapter as built under a recommended default. The decorator records the theme ids; a test checks each is in `DECISIONS`."""

    def mark(function: T) -> T:
        REGISTRY[f"{function.__module__.rsplit('.', 1)[-1]}.{function.__name__}"] = tuple(theme_ids)
        function.default_assumed = tuple(theme_ids)  # type: ignore[attr-defined]
        return function

    return mark


def labels_of(*functions: Callable[..., Any]) -> list[dict[str, str]]:
    """The DEFAULT_ASSUMED labels of the adapters that were called, sorted and distinct: `{"label", "decision"}` per theme id."""
    ids = sorted({theme for function in functions for theme in getattr(function, "default_assumed", ())})
    return [{"label": DECISIONS[theme]["status"], "decision": theme} for theme in ids]


def _abstention_reasons() -> dict[str, tuple[str, str]]:
    note = "IFC02 pick, owner to confirm"
    return {
        "TISSUE_NOT_COVERED": ("input_out_of_domain", note),
        "FAMILY_COVERAGE_LOW": ("no_evidence_found", note),
        "INCONCLUSIVE": ("below_threshold", note),
        "IMPLAUSIBLE_WITHHELD": ("below_threshold", note),
        "LICENCE_GATE": ("licence_forbids", note),  # a denial reason: the converter returns a Denial, never an Abstention
        "PREDICTOR_DISCORDANT": ("evidence_conflict", note),
        "S07-ABSTAIN-POWER": ("below_threshold", note),
        "no_nominated_candidate": ("no_evidence_found", note),
        "payload_below_minimum": ("input_out_of_domain", note),
        "identifier_detected": ("input_out_of_domain", note),
        "undatable_resource": ("input_out_of_domain", note),
        "integrity_mismatch": ("evidence_conflict", note),
    }


@dataclass(frozen=True)
class Picks:
    """The owner-confirmable tables, with the IFC02 and IFC04 defaults. `replace` returns a changed copy; nothing is mutated."""

    abstention_reasons: Mapping[str, tuple[str, str]] = field(
        default_factory=_abstention_reasons
    )  # TH13; consent_missing is absent on purpose, it is a denial (see abstentions.fix_denied)
    composed_status: Mapping[str, str] = field(default_factory=lambda: {"answered": "complete", "candidate": "partial", "abstained": "abstained"})  # TH15
    s06_stage_word: Mapping[str, str] = field(
        default_factory=lambda: {"all_unassessable": "abstained", "some_unassessable": "partial", "none_unassessable": "complete"}
    )  # TH15
    skip_codes: Mapping[str, str] = field(
        default_factory=lambda: {"no_case": "input_unavailable", "not_offered": "branch_not_taken", "not_requested": "branch_not_taken"}
    )  # TH15
    dossier_status: Mapping[str, str] = field(
        default_factory=lambda: {"answered": "REPORTED", "candidate": "REPORTED", "abstained": "ABSTAINED"}
    )  # TH22, not a model choice
    second_read: Mapping[str, str] = field(
        default_factory=lambda: {"agree": "live", "disagree": "needs_second_review", "not_assessed": "needs_second_review"}
    )  # TH26 (AD21): "live" gives a second sign-off
    review_decision: Mapping[str, str] = field(default_factory=lambda: {"retain": "candidate", "reject": "rejected", "unresolved": "unknown"})  # TH26
    signoff_reason: Mapping[str, str] = (
        field(  # TH26, IFC02 pick: the six S17 reason tokens pass as they are, one SL08 seed code is renamed, the rest have no entry
            default_factory=lambda: {
                "evidence_reviewed": "evidence_reviewed",
                "insufficient_evidence": "insufficient_evidence",
                "phenotype_mismatch": "phenotype_mismatch",
                "segregation_pending": "segregation_pending",
                "technical_artefact_suspected": "technical_artefact_suspected",
                "other_no_text": "other_no_text",
                "evidence_insufficient": "insufficient_evidence",
            }
        )
    )
    disease_none: str = "carry_none"  # TH04: carry_none (the recommended default) or refuse
    no_disease_text: str = "no disease linked"  # TH04
    destination_level: Mapping[str, int] = field(default_factory=lambda: {"self": 0, "collaborator": 1, "third_party_node": 2})  # TH26
    s04_mechanism: Mapping[str, str] = field(default_factory=lambda: {"LoF": "unknown", "GoF": "GoF_DN", "DN": "GoF_DN", "unknown": "unknown"})  # TH20
    resolve_tokens: Mapping[str, str] = field(  # TH12; sentence prefix to token, to be registered (OD-044)
        default_factory=lambda: {"RNA-seq from a clinically accessible tissue": "rna_seq_accessible_tissue", "more solved cases": "more_solved_cases"}
    )
    measured_label_default: str = "calibrated_marginal"  # TH23
    measured_label_void: str = "uncalibrated"  # TH23
    release_pin_quality: str = "exact"  # TH10: what a PinRef date quality of release becomes on the report pin
    digest_renames: Mapping[str, str] = field(default_factory=lambda: {"item_key": "item_digest", "hypothesis_key": "hypothesis_hash"})  # TH11

    def replace(self, **changes: Any) -> "Picks":
        """A copy with some tables changed."""
        return dataclasses.replace(self, **changes)


DEFAULT_PICKS = Picks()

__all__ = ["DECISIONS", "DEFAULT_ASSUMED", "DEFAULT_PICKS", "OWNER_ITEM", "REGISTRY", "Picks", "default_assumed", "labels_of"]
