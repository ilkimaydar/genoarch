"""Backlog S4-12: person-entry forms, conflict rules and abstention templates for S04 section 4.4, built under the wording-review flag (DEFAULT_ASSUMED).

The sibling package `genoarch_evidence` holds the screen that accepts or refuses a person-entered item (`screen_user_evidence`) and the six abstention
sentences of S04 section 5. What it lacks, and what this module adds without touching it:

* Forms. A form is data, not a screen: for each criterion that only a person can assert, the fields the person fills, the closed lists they choose from and the
  fixed sentence for what must still be supplied. A browser page can draw it; this module draws nothing. `submit` turns the values of a form into a raw item
  (origin `person`: a form is a person's own entry) and hands it to the sibling screen, so the two cannot disagree.
* Conflict rules. Two rules that act on entered items before the engine runs: opposed evidence of Strong or more on both sides (the engine's own threshold of
  4 points, imported, so the two agree), and PS2 or PM6 entered together with PP1 for one variant (S16 section 4.5 gives a de novo candidate no PP1; SB4 section
  12 names the double count as a risk). A conflict is shown to a reviewer and never resolved here.
* Abstention templates. Every code of the section 5 table and the two conflict codes, each as a record
  `{code, message, detail, resolves_with, reason}` in the shape of the interface theme TH12 (an action token, and the sentence as `detail` cut at 300
  characters), with the wording status of the review decision.

The wording is a draft until the owner has reviewed it (decision S04:WORDING_REVIEW, default `pending_owner_review`); every record says so.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping, Optional, Sequence

from genoarch_evidence import Strength, screen_user_evidence
from genoarch_evidence.codes import ENTERED, ENTERED_BY_CODE
from genoarch_evidence.engine import CONFLICT_POINTS
from genoarch_evidence.entered import AcceptedItem
from genoarch_evidence.wording import ABSTENTION_MESSAGES, ABSTENTION_RESOLVES, NEEDS, abstention_message
from genoarch_interop import convert_to_abstention

from .settings import DEFAULT_SETTINGS, ExtSettings
from .wording import RUO_NOTICE, render

DETAIL_MAX = 300  # interface theme TH12, option (a): the sentence moves to `detail`, cut at 300 characters
ACTION_FORM = "^[a-z][a-z0-9_]{1,47}$"
STRENGTH_CHOICES = tuple(s.value for s in Strength)

# Codes added by this module and the A10 abstention reason of each (this package's pick, UNVERIFIED; theme TH13 option (a) asks each owner for such a column).
NEW_REASONS: Mapping[str, str] = {"OPPOSED_STRONG": "evidence_conflict", "DENOVO_PP1_OVERLAP": "evidence_conflict"}
NEW_RESOLVES: Mapping[str, tuple[str, ...]] = {"OPPOSED_STRONG": ("ask_reviewer",), "DENOVO_PP1_OVERLAP": ("ask_reviewer",)}
# Reasons of the section 5 codes follow the sibling package's own table where it has one; the rest are this package's pick (UNVERIFIED).
SECTION5_REASONS: Mapping[str, str] = {
    "NO_EVIDENCE": "no_evidence_found",
    "NO_PREDICTOR_IN_DOMAIN": "input_out_of_domain",
    "PREDICTOR_DISCORDANT": "evidence_conflict",
    "CRITERIA_CONFLICT": "evidence_conflict",
    "CALIBRATION_GATE": "below_threshold",
    "LICENCE_DENIED": "below_threshold",
    "ASOF_BEFORE_TABLE": "input_out_of_domain",
    "PREDICTOR_NOT_SUPPLIED": "no_evidence_found",
    "ASOF_NO_VERSION": "input_out_of_domain",
}


@dataclass(frozen=True)
class FormField:
    """One field of a form: its name, its kind (`choice`, `citation`, `date`, `variant_key` or `reference`), whether it is required and its fixed label."""

    name: str
    kind: str
    required: bool
    label: str
    choices: tuple[str, ...] = ()


@dataclass(frozen=True)
class EvidenceForm:
    """The form for one criterion that only a person can assert."""

    code: str
    direction: str
    group: str
    nominal_strength: str
    fields: tuple[FormField, ...]
    needs: str
    wording_status: str
    decisions: tuple[Mapping[str, Any], ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "direction": self.direction,
            "group": self.group,
            "nominal_strength": self.nominal_strength,
            "fields": [{"name": f.name, "kind": f.kind, "required": f.required, "label": f.label, "choices": list(f.choices)} for f in self.fields],
            "needs": self.needs,
            "wording_status": self.wording_status,
            "decisions": [dict(d) for d in self.decisions],
            "notice": RUO_NOTICE,
        }


def wording_status(settings: ExtSettings) -> str:
    """`DRAFT_PENDING_REVIEW` while decision S04:WORDING_REVIEW is at its default, `REVIEWED_BY_OWNER` when the caller states it."""
    return "DRAFT_PENDING_REVIEW" if settings.value("S04:WORDING_REVIEW") == "pending_owner_review" else "REVIEWED_BY_OWNER"


def form_for(code: str, settings: ExtSettings = DEFAULT_SETTINGS) -> EvidenceForm:
    """The form of one enterable criterion. An automated, withheld or unknown code has no form (KeyError)."""
    entry = ENTERED_BY_CODE[code]
    fields = (
        FormField("variant", "variant_key", True, render("FORM_VARIANT")),
        FormField("code", "choice", True, render("FORM_CRITERION"), (code,)),
        FormField("strength", "choice", True, render("FORM_STRENGTH"), STRENGTH_CHOICES),
        FormField("citation", "citation", True, render("FORM_CITATION")),
        FormField("as_of", "date", True, render("FORM_AS_OF")),
        FormField("asserted_by_ref", "reference", True, render("FORM_REVIEWER")),
    )
    return EvidenceForm(
        code,
        entry.direction,
        entry.group,
        entry.nominal,
        fields,
        render("FORM_NEEDS", needs=NEEDS[entry.needs_key].replace("/", " or ")),
        wording_status(settings),
        tuple(settings.stamps("S04:WORDING_REVIEW")),
    )


def all_forms(settings: ExtSettings = DEFAULT_SETTINGS) -> dict[str, EvidenceForm]:
    """One form per enterable criterion, in the order of the sibling table."""
    return {entry.code: form_for(entry.code, settings) for entry in ENTERED}


def find_conflicts(accepted: Sequence[AcceptedItem], settings: ExtSettings = DEFAULT_SETTINGS) -> list[dict[str, Any]]:
    """Conflicts among accepted person-entered items, per variant, sorted by variant then code. Shown to a reviewer; nothing is resolved here."""
    by_variant: dict[str, list[Any]] = {}
    for entry in accepted:
        by_variant.setdefault(entry.variant, []).append(entry.item)
    found: list[dict[str, Any]] = []
    for variant in sorted(by_variant):
        items = by_variant[variant]
        pathogenic = sum(i.points for i in items if i.points > 0)
        benign = -sum(i.points for i in items if i.points < 0)
        if pathogenic >= CONFLICT_POINTS and benign >= CONFLICT_POINTS:
            codes = ", ".join(sorted(i.code for i in items))
            found.append(abstention_record("OPPOSED_STRONG", settings, variant=variant, codes=codes))
        present = {i.code for i in items}
        if present & {"PS2", "PM6"} and "PP1" in present:
            found.append(abstention_record("DENOVO_PP1_OVERLAP", settings, variant=variant))
    return found


def abstention_record(code: str, settings: ExtSettings = DEFAULT_SETTINGS, *, variant: Optional[str] = None, **values: Any) -> dict[str, Any]:
    """One abstention template filled in. Handles the codes of S04 section 5 (sentences from the sibling package) and the two conflict codes of this module.
    `detail` is the sentence cut at 300 characters; `resolves_with` holds action tokens only."""
    if code in NEW_REASONS:
        message = render(code, **values)
        resolves, reason = list(NEW_RESOLVES[code]), NEW_REASONS[code]
    elif code in ABSTENTION_MESSAGES:
        message = abstention_message(code, **values)
        resolves, reason = list(ABSTENTION_RESOLVES[code]), SECTION5_REASONS[code]
    else:
        raise KeyError("unknown abstention code")
    record: dict[str, Any] = {
        "code": code,
        "message": message,
        "detail": message[:DETAIL_MAX],
        "resolves_with": resolves,
        "reason": reason,
        "wording_status": wording_status(settings),
        "decisions": settings.stamps("S04:WORDING_REVIEW"),
    }
    if variant is not None:
        record["variant"] = variant
    return record


def to_abstention_object(record: Mapping[str, Any]) -> Any:
    """The `genoarch_schema` abstention object of a record, through the interop converter (a licence refusal comes back as a denial)."""
    shape = {"code": record["code"], "message": record["message"], "resolves_with": list(record["resolves_with"])}
    reasons = {record["code"]: (record["reason"], "this package's pick (UNVERIFIED)")}
    result = convert_to_abstention(shape, stage="S04", code_reasons=reasons, allow_inferred=True)
    return result.abstention if result.abstention is not None else result.denial


def submit(values: Mapping[str, Any], *, variant_ids: set[str], run_as_of: Optional[str] = None, settings: ExtSettings = DEFAULT_SETTINGS) -> dict[str, Any]:
    """Turn the values of one filled form into an item, screen it with the sibling package's screen and report accepted items, refusals and conflicts.

    The origin is set to `person` here: a form is a person's own entry. A value that is not in the form's fields is dropped, so nothing else reaches the screen.
    """
    allowed = ("variant", "code", "strength", "citation", "as_of", "asserted_by_ref")
    raw = {k: values[k] for k in allowed if k in values}
    raw["origin"] = "person"
    result = screen_user_evidence([raw], variant_ids=variant_ids, run_as_of=run_as_of)
    return {
        "accepted": [{"variant": a.variant, "code": a.item.code, "strength": a.item.strength.value, "points": a.item.points} for a in result.accepted],
        "refused": [r.to_dict() for r in result.refused],
        "conflicts": find_conflicts(result.accepted, settings),
        "wording_status": wording_status(settings),
        "decisions": settings.stamps("S04:WORDING_REVIEW"),
        "notice": RUO_NOTICE,
    }


def submit_many(
    forms: Sequence[Mapping[str, Any]], *, variant_ids: set[str], run_as_of: Optional[str] = None, settings: ExtSettings = DEFAULT_SETTINGS
) -> dict[str, Any]:
    """Several filled forms screened together (one item per test group and variant, across all of them), with the conflicts of the accepted set."""
    allowed = ("variant", "code", "strength", "citation", "as_of", "asserted_by_ref")
    raws = [dict({k: v[k] for k in allowed if k in v}, origin="person") for v in forms]
    result = screen_user_evidence(raws, variant_ids=variant_ids, run_as_of=run_as_of)
    return {
        "accepted": [{"variant": a.variant, "code": a.item.code, "strength": a.item.strength.value, "points": a.item.points} for a in result.accepted],
        "refused": [r.to_dict() for r in result.refused],
        "conflicts": find_conflicts(result.accepted, settings),
        "wording_status": wording_status(settings),
        "decisions": settings.stamps("S04:WORDING_REVIEW"),
        "notice": RUO_NOTICE,
    }
