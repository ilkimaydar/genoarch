"""The assumed defaults of this package: one settings object and one decision table (R13 brief, item 9).

S14 leaves some choices to a person (the owner decisions O1, O2, O3 and D1 of section 10) and several licence readings are open (the register and
the specification disagree for four sources, and the terms of others were never read). The tasks that wait on those choices are built here under a
stated default, and every output says so: each row carries its decision id and the label DEFAULT_ASSUMED. The choice sits in `Settings`; a test
for each field shows that another value changes the output. Nothing here records a decision for the owner: a sign-off is data that a person
supplies, bound to the digest of the table it covers, and this package never creates one.

Research use only. These settings change what is read and how it is labelled; none of them changes what a flag means.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Optional

from genoarch_safety import Params, S14Input

ASSUMED_LABEL = "DEFAULT_ASSUMED"
SET_LABEL = "SET_BY_CALLER"
LICENCE_AUTHORITIES = ("register", "spec", "fail_closed")
UNRESOLVED_POLICIES = ("fail_closed", "as_class_d")
SYNTHETIC_NOTICE = "SYNTHETIC, not a real person"

_DATE = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")
_DIGEST = re.compile(r"^[0-9a-f]{64}$")


@dataclass(frozen=True)
class SignOff:
    """A person's recorded review of the kind table (decision S14:O1). The reviewer is named by role only, never by name.

    This package checks the binding (the digest must equal the digest of the table in use) and nothing else: it cannot tell whether the review
    happened. A table changed after a review makes the record stale, and the default applies again.
    """

    reviewer_role: str
    reviewed_on: str
    table_digest: str

    def __post_init__(self) -> None:
        if not self.reviewer_role.strip() or len(self.reviewer_role) > 80:
            raise ValueError("a sign-off names the reviewer by role, 1 to 80 characters")
        if not _DATE.match(self.reviewed_on):
            raise ValueError("a sign-off carries a date of the form YYYY-MM-DD")
        if not _DIGEST.match(self.table_digest):
            raise ValueError("a sign-off carries the 64-character digest of the table it covers")


@dataclass(frozen=True)
class Settings:
    """Every assumed choice of the package, in one object. The defaults are the recommended ones; each field names the decision it stands for."""

    kind_table_signoff: Optional[SignOff] = None  # S14:O1, B2
    vital_panel: str = "v1"  # S14:O1, B7: the panel name that S14 4 gives; its contents stay a pick until O1
    openfda_platform_key: bool = False  # S14:O2, B4
    wording_reviewed: bool = False  # S14:O3, B13
    licence_authority: str = "register"  # IFC04:TH09, B14 (and B5, B6, B10, B12)
    unresolved_class: str = "fail_closed"  # IFC04:TH08, B14

    def __post_init__(self) -> None:
        if self.licence_authority not in LICENCE_AUTHORITIES:
            raise ValueError("licence_authority must be one of " + ", ".join(LICENCE_AUTHORITIES))
        if self.unresolved_class not in UNRESOLVED_POLICIES:
            raise ValueError("unresolved_class must be one of " + ", ".join(UNRESOLVED_POLICIES))
        if not self.vital_panel.strip():
            raise ValueError("vital_panel must name a panel")

    def apply_to(self, inp: S14Input) -> S14Input:
        """The input with this object's panel name in its params, so the settings object is the one place that holds the choice."""
        data = inp.params.model_dump()
        data["vital_panel"] = self.vital_panel
        return inp.model_copy(update={"params": Params(**data)})

    def signoff_state(self, current_table_digest: str) -> str:
        """`none` (no record), `bound` (the record covers the table in use) or `stale` (the table changed after the review)."""
        if self.kind_table_signoff is None:
            return "none"
        return "bound" if self.kind_table_signoff.table_digest == current_table_digest else "stale"


DEFAULTS = Settings()


@dataclass(frozen=True)
class Decision:
    """One open decision: what is assumed, what else could be chosen, where the default comes from, and which tasks depend on it."""

    decision_id: str
    topic: str
    assumed: str
    alternatives: tuple[str, ...]
    source: str
    tasks: tuple[str, ...]


DECISIONS: tuple[Decision, ...] = (
    Decision(
        "IFC04:TH07",
        "Name and type of the as-of fields",
        "The full, partial or not_reproducible value of S14 travels in a separate completeness field beside the case date.",
        ("The case model's own date field only.",),
        "IFC04 theme TH07, default option (a)",
        ("B12",),
    ),
    Decision(
        "IFC04:TH08",
        "Licence class U (unresolved)",
        "Class U fails closed: the source is not read and its coverage row says why.",
        ("Class U is read as class D, request-scoped and never persisted.",),
        "IFC04 theme TH08, default option (a)",
        ("B14",),
    ),
    Decision(
        "IFC04:TH09",
        "Licence class where S14 3 and the register disagree",
        "The register wins until the owner decides; a source whose register row is class U or missing is not read.",
        ("The class of S14 3 stands.", "Every disputed source is handled as unresolved."),
        "IFC04 theme TH09, default option (a)",
        ("B5", "B6", "B10", "B12", "B14"),
    ),
    Decision(
        "S14:D1",
        "Share-alike panel",
        "The share-alike panel is off, as the input parameter defaults to false; ChEMBL rows are not read.",
        ("The panel is on: share-alike rows are shown beside the flags and never inside them.",),
        "S14 3 and S14 7 (class C); S14 10 B14",
        ("B14",),
    ),
    Decision(
        "S14:O1",
        "Sign-off of the evidence levels and of the vital-organ panel",
        "The levels and directions are those printed in S14 4 and the panel is v1; no sign-off by a pharmacologist is on record.",
        ("A recorded sign-off bound to the digest of the table.",),
        "S14 4 and S14 10 (flag O1 on B2 and B7)",
        ("B2", "B7"),
    ),
    Decision(
        "S14:O2",
        "openFDA platform key",
        "No platform key is configured, so the unkeyed daily cap of S14 3 applies.",
        ("A key held by the server, which raises the daily cap (S14 3 and S14 7).",),
        "S14 3, S14 7 and S14 10 (flag O2 on B4)",
        ("B4",),
    ),
    Decision(
        "S14:O3",
        "Wording review of the fixed messages",
        "The fixed templates of S14 5 stand as written; no reviewer edit is on record.",
        ("A reviewed wording list recorded by the owner.",),
        "S14 5 and S14 10 (flag O3 on B13)",
        ("B13",),
    ),
)

UNVERIFIED_ITEMS: tuple[str, ...] = (
    "B4: the openFDA query text and the wire format of a date window were not read; "
    "the request parameters of the label, raw-search and event reads are this package's own.",
    "B5: the column names and the header-date line of the official ClinGen table were not read; "
    "the reader takes a column map whose defaults are the synthetic header.",
    "B6: S14 gives no organ table, so none ships; the GWAS Catalog and FinnGen hosts and terms are unread.",
    "B10: the stop-reason keyword table is the one of genoarch_safety (its own pick); no reviewed sample exists, so none is reported as reviewed.",
    "B12: the DailyMed history response shape and terms are unread, and the SrLC source is manual and not built.",
    "B14: the terms of ToxCast, AOP-Wiki, ClinPGx, DepMap and GTEx are unread; the register decides until the owner does.",
)


def _o1_value(settings: Settings, state: str) -> tuple[bool, str]:
    if state == "bound":
        signoff = settings.kind_table_signoff
        assert signoff is not None
        return False, f"A sign-off by role '{signoff.reviewer_role}' dated {signoff.reviewed_on} is recorded for this table; not verified here."
    if state == "stale":
        return True, "A recorded sign-off covers an earlier table, so it does not apply; the default stands."
    return True, DECISIONS_BY_ID["S14:O1"].assumed


def assumption_rows(settings: Settings, *, share_alike_panel: bool, table_digest: str) -> list[dict[str, Any]]:
    """One row per decision, in a fixed order, each labelled DEFAULT_ASSUMED while the default stands and SET_BY_CALLER when a field was changed."""
    state = settings.signoff_state(table_digest)
    rows: list[dict[str, Any]] = []
    for decision in DECISIONS:
        is_default, value = True, decision.assumed
        if decision.decision_id == "S14:O1":
            is_default, value = _o1_value(settings, state)
            if settings.vital_panel != DEFAULTS.vital_panel:
                is_default, value = False, f"Panel '{settings.vital_panel}' was chosen by the caller; its contents are not signed off."
        elif decision.decision_id == "S14:O2" and settings.openfda_platform_key:
            is_default, value = False, "The caller states that a key is held by the server, so the keyed daily cap of S14 3 is used."
        elif decision.decision_id == "S14:O3" and settings.wording_reviewed:
            is_default, value = False, "The caller states that the wording was reviewed; this package cannot check that."
        elif decision.decision_id == "S14:D1" and share_alike_panel:
            is_default, value = False, "The share-alike panel is on; its rows stay outside the flags and the headline."
        elif decision.decision_id == "IFC04:TH09" and settings.licence_authority != DEFAULTS.licence_authority:
            is_default, value = (
                False,
                {"spec": "The class of S14 3 stands.", "fail_closed": "Every disputed source is handled as unresolved."}[settings.licence_authority],
            )
        elif decision.decision_id == "IFC04:TH08" and settings.unresolved_class != DEFAULTS.unresolved_class:
            is_default, value = False, "Class U is read as class D: request-scoped, never persisted."
        rows.append(
            {
                "decision_id": decision.decision_id,
                "label": ASSUMED_LABEL if is_default else SET_LABEL,
                "topic": decision.topic,
                "value": value,
                "alternatives": list(decision.alternatives),
                "source": decision.source,
                "tasks": list(decision.tasks),
            }
        )
    return rows


DECISIONS_BY_ID = {d.decision_id: d for d in DECISIONS}
