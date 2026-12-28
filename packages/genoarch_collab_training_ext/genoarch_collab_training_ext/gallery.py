"""Gallery composition, review gate and completeness (SL11 backlog tasks B2 and B3; owner decision D-SL11-1).

The policy file, the envelope schema and the kind A lint were built in IMP49 (`genoarch_training`) and are used by import. This module adds the part that
D-SL11-1
decides: which kinds may enter the gallery and what review each needs. Default (label `DEFAULT_ASSUMED`): composition (a), kind A only; kinds B and C are
refused
until the setting allows them, and a case with no recorded person review is `held_unreviewed`, not shown as reviewed. `gallery_gaps` checks the set of five
reviewed
cases that B3 asks for (clear, ambiguous, abstaining): which role each case has is declared by the reviewing person, never computed here, and no threshold is
invented.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from typing import Any, Literal

from genoarch_training import lint_envelope
from pydantic import ValidationError

from ._base import StrictModel
from .kinds import KindBCase, ReviewRecord, lint_kind_c
from .settings import DefaultLabel, ExtSettings
from .text import WORDING

__all__ = ["COMPOSITION_KINDS", "ROLES", "TARGET_CASES", "Admission", "admit", "gallery_gaps"]

COMPOSITION_KINDS: dict[str, tuple[str, ...]] = {  # SL11 D-SL11-1 options (a), (b), (c)
    "A_only": ("A_profile_sample",),
    "A_plus_B": ("A_profile_sample", "B_published_phenopacket"),
    "A_plus_B_plus_C": ("A_profile_sample", "B_published_phenopacket", "C_spiked_genotype"),
}
ROLES = ("clear", "ambiguous", "abstaining")  # SL11 backlog B3: "five reviewed cases (clear, ambiguous, abstaining)"
TARGET_CASES = 5
KNOWN_KINDS = frozenset(kind for kinds in COMPOSITION_KINDS.values() for kind in kinds)
CASE_ID_FORMS = (re.compile(r"SYNTH-[0-9]{4}"), re.compile(r"PMID_0000000_[A-Za-z0-9]{1,20}"))  # kinds A and C; the stand-in of kind B (`KindBCase`)
UNPARSED = "unparsed"


class Admission(StrictModel):
    """The verdict on one envelope. `problems` are rule lines without values; `case_id` and `kind` are the envelope's own only when they have a known form,
    otherwise `unparsed`."""

    case_id: str
    kind: str
    verdict: Literal["admitted", "held_unreviewed", "refused"]
    problems: tuple[str, ...] = ()
    labels: tuple[DefaultLabel, ...] = ()


def _review(envelope: Mapping[str, Any]) -> ReviewRecord:
    raw = envelope.get("human_review")
    if raw is None and isinstance(envelope.get("generator"), Mapping):
        raw = envelope["generator"].get("human_review")
    try:
        return ReviewRecord.model_validate(dict(raw or {"status": "none"}))
    except (ValidationError, TypeError):
        return ReviewRecord(status="none")


def admit(envelope: Mapping[str, Any], settings: ExtSettings = ExtSettings()) -> Admission:
    """Decide whether an envelope may enter the gallery under the composition in the settings. A non-mapping input is refused, not raised on."""
    labels = settings.labels("D-SL11-1")
    if not isinstance(envelope, Mapping):
        return Admission(case_id=UNPARSED, kind=UNPARSED, verdict="refused", problems=("GA-03: the input is not a record of named fields",), labels=labels)
    kind = str(envelope.get("kind", ""))
    raw_id = envelope.get("case_id")
    case_id = raw_id if isinstance(raw_id, str) and any(form.fullmatch(raw_id) for form in CASE_ID_FORMS) else UNPARSED
    shown_kind = kind if kind in KNOWN_KINDS else UNPARSED
    if kind not in COMPOSITION_KINDS[settings.gallery_composition]:
        why = (
            WORDING["kind.B.excluded"].text
            if kind.startswith("B")
            else f"GA-01: this kind is not in the gallery under composition {settings.gallery_composition}"
        )
        return Admission(case_id=case_id, kind=shown_kind, verdict="refused", problems=(why,), labels=labels)
    if kind == "A_profile_sample":
        problems = tuple(str(p) for p in lint_envelope(dict(envelope)))
    elif kind == "C_spiked_genotype":
        problems = tuple(lint_kind_c(envelope, settings))
    else:
        try:
            KindBCase.model_validate({k: v for k, v in envelope.items() if k != "_label"})
            problems = ()
        except ValidationError:
            problems = ("GA-02: the record is not a stand-in of the allowed shape",)
    if problems:
        return Admission(case_id=case_id, kind=shown_kind, verdict="refused", problems=problems, labels=labels)
    signed = _review(envelope).status == "signed"
    return Admission(case_id=case_id, kind=shown_kind, verdict="admitted" if signed else "held_unreviewed", labels=labels)


def gallery_gaps(admissions: Sequence[Admission], roles: Mapping[str, str]) -> dict[str, Any]:
    """What the gallery still lacks: roles with no admitted case, cases without a declared role, and whether the target number is met. Roles come from the
    reviewer."""
    admitted = sorted(a.case_id for a in admissions if a.verdict == "admitted")
    declared = {cid: roles.get(cid) for cid in admitted}
    present = {r for r in declared.values() if r in ROLES}
    return {
        "target": TARGET_CASES,
        "admitted": len(admitted),
        "missing_roles": [r for r in ROLES if r not in present],
        "without_declared_role": sorted(cid for cid, r in declared.items() if r not in ROLES),
        "held_unreviewed": sorted(a.case_id for a in admissions if a.verdict == "held_unreviewed"),
        "complete": len(admitted) >= TARGET_CASES and present == set(ROLES),
    }
