"""One settings object for every choice that the specification leaves to the owner (R13 brief, item 9).

The seven tasks of this package were left out of the first build wave because they carry an OWNER or LICENCE flag. They are built here under the
default that the plan files state, and every output they make carries the label ``DEFAULT_ASSUMED`` with the decision id. The choice sits in one
frozen object (``Assumptions``); a test per field shows that another value changes the output. A source whose terms are unread stays UNVERIFIED and
is read from a labelled fixture only.

Decision ids are the ones the plan files name. Where the specification names none, the id says so; no id is invented.
"""

from __future__ import annotations

from dataclasses import dataclass, fields
from typing import Any, Dict, Iterable, List, Tuple

LABEL = "DEFAULT_ASSUMED"
OWNER_LABEL = "OWNER_VALUE"

# Decision ids. The first line of each comment says where the default comes from (file and section, by name).
D_STAGE_CONFLICTS = "S15-T2 (no id in the specification; interface themes TH15, TH28, TH30)"  # IFC04 themes, option (a)
D_FLAG_GRAMMAR = "D-S15-1"  # owner decision OD-044, option (a): one consolidated amendment, one flag grammar
D_QUESTION_REVIEW = "D-S15-3"  # owner decision OD-055: default (a), interim label (c): drafts labelled unreviewed
D_CLASS_C = "A10-D1"  # A10 owner decisions table, row D1; S15 section 4.8: share-alike rows carry the taint and a fixed statement
D_CLASS_D = "A10-D4"  # A10 owner decisions table, row D4; S15 section 3: class D keeps id, link and digest only
D_CTGOV = "S15-T8 (LICENCE; register row L02A-45; no decision id in the specification)"
D_ORPHAN = "S15-T10 (LICENCE; no register row found; no decision id in the specification)"
D_ORPHADATA = "S15-T12 (LICENCE; register rows L02A-05 and L02A-06; no decision id in the specification)"


@dataclass(frozen=True)
class Choice:
    """One owner choice: its key, the decision id, the default, the other allowed values and where the default comes from."""

    key: str
    decision_id: str
    default: Any
    allowed: Tuple[Any, ...]
    basis: str


CHOICES: Tuple[Choice, ...] = (
    Choice(
        "s12_skip_rule",
        D_STAGE_CONFLICTS,
        "never_skip_s15",
        ("never_skip_s15", "spec_s12_skips_s13_to_s15"),
        "S15 section 4.1 says the dossier is never skipped; S12 section 2 would skip steps 13 to 15 (theme TH30, option a)",
    ),
    Choice(
        "stub_status",
        D_STAGE_CONFLICTS,
        "SKIPPED",
        ("SKIPPED", "ABSTAINED"),
        "interface sketch A18: stub envelopes for the two stages that have no package stand in as SKIPPED",
    ),
    Choice(
        "no_modality_fit_status",
        D_STAGE_CONFLICTS,
        "SUCCEEDED",
        ("SUCCEEDED", "ABSTAINED"),
        "interface sketch A09 marks the S09 decision no_modality_fit as an owner decision; SUCCEEDED keeps the answer that S09 gave",
    ),
    Choice(
        "flag_grammar",
        D_FLAG_GRAMMAR,
        "scope_reason",
        ("scope_reason", "prose_only"),
        "S15 section 4.3 proposes UNVERIFIED:<scope>:<reason>; OD-044 option (a)",
    ),
    Choice(
        "question_review",
        D_QUESTION_REVIEW,
        "label_unreviewed",
        ("label_unreviewed", "refuse_partner_share_unreviewed"),
        "OD-055 interim label (c): drafts ship labelled unreviewed until a reviewer is found",
    ),
    Choice(
        "class_c",
        D_CLASS_C,
        "taint_and_statement",
        ("taint_and_statement", "gate_out"),
        "S15 section 4.8: class C rows carry the CC BY-SA 3.0 taint and a fixed statement",
    ),
    Choice(
        "class_d",
        D_CLASS_D,
        "id_link_digest_only",
        ("id_link_digest_only", "drop_rows"),
        "S15 section 3: class D keeps id, link and digest only",
    ),
    Choice(
        "ctgov_licence_class",
        D_CTGOV,
        "B",
        ("A", "B", "C", "D"),
        "register row L02A-45 has the verdict ATTRIBUTION; the terms page is script-rendered and unread (the register wins over the specification)",
    ),
    Choice(
        "ctgov_min_interval_s",
        D_CTGOV,
        0.5,
        (0.0, 0.5, 1.0, 2.0),
        "S15 section 3: calls are spaced 0.5 s (a pick of the specification)",
    ),
    Choice(
        "ctgov_max_requests",
        D_CTGOV,
        4,
        (1, 2, 3, 4),
        "S15 section 9: the lookup is one to four requests per case",
    ),
    Choice(
        "ctgov_page_size",
        D_CTGOV,
        50,
        (10, 25, 50, 100),
        "the specification names the page-size parameter and no value; 50 is a pick of this package (UNVERIFIED)",
    ),
    Choice(
        "orphan_licence_class",
        D_ORPHAN,
        "D",
        ("A", "B", "C", "D"),
        "S15 section 3: format and terms of the FDA orphan database were not read; unread terms fail closed to class D",
    ),
    Choice(
        "orphadata_licence_class",
        D_ORPHADATA,
        "B",
        ("A", "B", "C", "D"),
        "register row L02A-05: CC BY 4.0 for the downloads (attribution); row L02A-06 puts the API behind an agreement and is not used",
    ),
)
CHOICE_BY_KEY: Dict[str, Choice] = {c.key: c for c in CHOICES}


@dataclass(frozen=True)
class Assumptions:
    """Every owner choice of this package, with its default. Build a changed copy with ``dataclasses.replace``."""

    s12_skip_rule: str = "never_skip_s15"
    stub_status: str = "SKIPPED"
    no_modality_fit_status: str = "SUCCEEDED"
    flag_grammar: str = "scope_reason"
    question_review: str = "label_unreviewed"
    class_c: str = "taint_and_statement"
    class_d: str = "id_link_digest_only"
    ctgov_licence_class: str = "B"
    ctgov_min_interval_s: float = 0.5
    ctgov_max_requests: int = 4
    ctgov_page_size: int = 50
    orphan_licence_class: str = "D"
    orphadata_licence_class: str = "B"

    def __post_init__(self) -> None:
        for choice in CHOICES:
            value = getattr(self, choice.key)
            if value not in choice.allowed:
                raise ValueError(f"{choice.key}: {value!r} is not one of {choice.allowed!r}")

    def label_for(self, key: str) -> str:
        """``DEFAULT_ASSUMED`` while the value is the default of the plan files, ``OWNER_VALUE`` once someone changed it."""
        return LABEL if getattr(self, key) == CHOICE_BY_KEY[key].default else OWNER_LABEL

    def stamp(self, *keys: str) -> Dict[str, Any]:
        """The label block an output carries: the keys it used, each with decision id, value and label."""
        for key in keys:
            if key not in CHOICE_BY_KEY:
                raise KeyError(key)
        ordered = sorted(set(keys))
        return {
            "label": LABEL if all(self.label_for(k) == LABEL for k in ordered) else OWNER_LABEL,
            "choices": [{"choice": k, "decision_id": CHOICE_BY_KEY[k].decision_id, "value": getattr(self, k), "label": self.label_for(k)} for k in ordered],
        }


DEFAULTS = Assumptions()


def decision_ids(keys: Iterable[str]) -> List[str]:
    """The sorted, de-duplicated decision ids behind a list of choice keys."""
    return sorted({CHOICE_BY_KEY[k].decision_id for k in keys})


def table() -> List[Dict[str, Any]]:
    """The whole choice table as rows (key, decision id, default, allowed values, basis), for the README and the report."""
    names = {f.name for f in fields(Assumptions)}
    return [
        {"choice": c.key, "decision_id": c.decision_id, "default": c.default, "allowed": list(c.allowed), "basis": c.basis} for c in CHOICES if c.key in names
    ]
