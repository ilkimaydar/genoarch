"""SB9-16: variant mode (built, OFF until OD-014 (b)) and the assessor session record (OWNER OD-014; DEFAULT_ASSUMED).

IMP39 downgrades a request for variant mode to class mode and writes one audit event. What was left: the gate that decides when variant mode may run, the
`variant_release` record, and a record of the person who completes the assessor-only criteria (SB9 section 4: "in an SL08 session").

Under the default (OD-014 (a)) the gate ALWAYS refuses variant mode: class mode runs, `S09C-REFUSE-VARIANT_MODE` is raised and one audit event without
free text is written. Variant mode opens only when the caller chooses `od_014="b"` AND passes a complete `variant_release` (decision id, counsel reference,
confirming role) whose references are real, not drill references. The block it builds then carries `mode: variant`, the release record and the note that
only the internal profile may show it; it is still `prefill`, because only a person's assessor record can make a block `assessed` (C5), and category
`met` is reachable only through that record.

`AssessorSession` is an integration shim for the SL08 session (the review package of the platform binds to dossier versions and is not used here; an adapter is
a proposed diff in the patch notes). The platform never runs the calculator: the session holds a person's answers and hands them to the IMP39 merge function.
A session with a drill reference produces a block that is stamped `drill_only` and that the share gate treats as not assessed.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Mapping, Sequence

from genoarch_target.models import Variant
from genoarch_target.s9c_criteria import CriteriaTable, apply_assessor_record, asof_refused, build_context, eval_approach
from genoarch_target.vocab import APPROACHES, ASSESSOR_TOOLS

from .f2b_hook import refusal_event
from .settings import DEFAULT_SETTINGS, DecisionSettings, assumptions
from .signoff import is_drill_ref


@dataclass(frozen=True)
class VariantRelease:
    """SB9 section 2: `variant_release?: {od, counsel_ref, confirmed_by}`."""

    od: str
    counsel_ref: str
    confirmed_by: str


def release_problems(release: VariantRelease | None) -> list[str]:
    """Why a release record does not open variant mode (empty list: it does). The messages name the field, never its value."""
    if release is None:
        return ["no release record"]
    problems = []
    if release.od != "OD-014":
        problems.append("the release names another decision than OD-014")
    for name in ("counsel_ref", "confirmed_by"):
        value = getattr(release, name)
        if not value:
            problems.append(f"{name} is empty")
        elif is_drill_ref(value):
            problems.append(f"{name} is a drill reference")
    return problems


def variant_mode_gate(
    requested_mode: str,
    release: VariantRelease | None,
    settings: DecisionSettings = DEFAULT_SETTINGS,
    *,
    run_ref: str = "SYNTH-RUN-0000",
    run_utc: str = "1970-01-01T00:00:00Z",
) -> dict[str, Any]:
    """The mode that runs. Variant mode needs OD-014 (b) in the settings and a complete real release record; otherwise class mode runs with the refusal flag
    and exactly one audit event (SG-3, check C6)."""
    if requested_mode not in ("class", "variant"):
        raise ValueError("mode is class or variant")
    if requested_mode == "class":
        return {
            "mode": "class",
            "requested_mode": "class",
            "flags": ["S09C-CLASS_MODE"],
            "events": [],
            "reasons": [],
            "assumptions": assumptions(settings, "OD-014"),
        }
    reasons = ([] if settings.od_014 == "b" else ["OD-014 option (b) is not chosen"]) + release_problems(release)
    if reasons:
        return {
            "mode": "class",
            "requested_mode": "variant",
            "flags": ["S09C-CLASS_MODE", "S09C-REFUSE-VARIANT_MODE"],
            "events": [refusal_event("S09C-REFUSE-VARIANT_MODE", run_ref, run_utc)],
            "reasons": reasons,
            "assumptions": assumptions(settings, "OD-014"),
        }
    assert release is not None
    return {
        "mode": "variant",
        "requested_mode": "variant",
        "flags": [],
        "events": [],
        "reasons": [],
        "variant_release": {"od": release.od, "counsel_ref": release.counsel_ref, "confirmed_by": release.confirmed_by},
        "assumptions": assumptions(settings, "OD-014"),
    }


def build_variant_block(
    *,
    gate: Mapping[str, Any],
    table: CriteriaTable,
    variant: Variant,
    mech_set: Sequence[str],
    hi_state: str,
    as_of: str,
) -> dict[str, Any] | None:
    """The `oligo_criteria` block for ONE variant, only when the gate opened variant mode. Machine criteria read that variant; assessor-only criteria stay
    `unknown`; the state is `prefill`. Returns None when the gate did not open variant mode or the as-of date is refused (nothing is built off the gate)."""
    if gate["mode"] != "variant" or asof_refused(as_of):
        return None
    ctx = build_context([variant], mech_set, hi_state)
    return {
        "mode": "variant",
        "state": "prefill",
        "criteria_source": {"name": table.source.name, "version": table.source.version, "dated": table.source.dated},
        "variant_ref": variant.id,
        "approaches": [eval_approach(name, table.approaches[name], ctx) for name in APPROACHES],
        "assessor": None,
        "variant_release": gate["variant_release"],
        "note_id": "criteria_scope_note",
        "flags": [],
        "share_profiles": ["internal"],
    }


@dataclass
class AssessorSession:
    """Integration shim for the SL08 session: the person who completes the assessor-only criteria and what they answered. Never fills an answer itself."""

    session_ref: str
    role: str
    ref: str
    opened: str
    tool: str
    tool_version: str
    criteria_version: str
    answers: dict[str, str] = field(default_factory=dict)
    functional: dict[str, str] = field(default_factory=dict)
    state: str = "open"

    def __post_init__(self) -> None:
        if self.tool not in ASSESSOR_TOOLS:
            raise ValueError("the assessor tool is one of the closed list")
        if not (self.role and self.ref and self.tool_version):
            raise ValueError("role, reference and tool version are required")

    def answer(self, criterion_id: str, value: str) -> None:
        if self.state != "open":
            raise ValueError("the session is closed")
        if value not in ("met", "not_met"):
            raise ValueError("an answer is met or not_met")
        self.answers[criterion_id] = value

    def set_functional(self, approach: str, value: str) -> None:
        if self.state != "open":
            raise ValueError("the session is closed")
        if approach not in APPROACHES or value not in ("supports", "contradicts", "none"):
            raise ValueError("functional evidence is supports, contradicts or none, per approach")
        self.functional[approach] = value

    def submit(self) -> dict[str, Any]:
        """Close the session and return the record IMP39's merge function reads. The session never completes missing answers."""
        self.state = "submitted"
        return {
            "role": self.role,
            "ref": self.ref,
            "date": self.opened,
            "tool": self.tool,
            "tool_version": self.tool_version,
            "criteria_version": self.criteria_version,
            "criteria": dict(self.answers),
            "functional_evidence": dict(self.functional),
        }


def merge_session(block: Mapping[str, Any], session: AssessorSession, table: CriteriaTable) -> dict[str, Any]:
    """Merge a submitted session into a prefill block with the IMP39 function. A session with a drill reference gives a block stamped `drill_only`."""
    merged = apply_assessor_record(block, session.submit(), table)
    if is_drill_ref(session.ref):
        merged = {**merged, "drill_only": True}
    return merged


def criteria_state_for_share(block: Mapping[str, Any]) -> str:
    """The state that the share gate reads: `drill` for a drill-only block, otherwise the block's own state."""
    return "drill" if block.get("drill_only") else str(block["state"])


__all__ = [
    "AssessorSession",
    "VariantRelease",
    "build_variant_block",
    "criteria_state_for_share",
    "merge_session",
    "release_problems",
    "variant_mode_gate",
]
