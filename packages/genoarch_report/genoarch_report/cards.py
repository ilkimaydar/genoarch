"""17e: per-step method and validation cards (SX1 sections 2, 4 and 5; task rows SX1-22 to SX1-26).

A card is generated from the registry row of a stage, its gate rows, the leakage records and two authored lists (failure classes and limits). A figure prints
only with its label: the latest-release overlap percentage or the as-of date. A headline figure prints only beside its strict sibling (D-130, OD-063; both
provisional). An unmeasured criterion reads "not measured on this release". A stage with no failure class or no applicability limit gets no card
(`CARD_INCOMPLETE`), and the coverage gate then says HOLD. One block with its hash goes to the step page, the report appendix and the methods text; the three
surfaces carry the same bytes (the HTML step page escapes them and `extract_block` undoes the escaping).

Texts are the proposals of `sx1_messages.json` (PROPOSED_TEXT_PENDING_COUNSEL_REVIEW_OD-013). Leakage records come from `genoarch_qa.LeakageRecord` through
`leakage_summary_from_qa`; the gate rows are a local shape (integration shim for SL10's gate rows, whose layout SX1 gives only by example).
"""

from __future__ import annotations

import html
import re
from dataclasses import dataclass
from typing import Any, Literal, Mapping, Optional, Union

from genoarch_qa import LeakageRecord
from genoarch_schema import sha256_hex

from .lint import scan_text
from .model import Strict

NOT_MEASURED = "not measured on this release"
LEAKAGE_UNSTRATIFIED = "Figure withheld: no record shows how much of the test material shares a source with its answers."
CARD_INCOMPLETE = "Method card not built: {stage} lacks a failure class or an applicability limit."
LABEL_LATEST = "latest-release, {pct}% own-source overlap"
LABEL_STRICT = "with the case's own source withheld (strict, provisional)"
LABEL_ASOF = "as-of {date}"
RUO_CARD = "Research use only. This card describes a method; it is not a clinical validation."
STRICT_MISSING = "Figure withheld: the matching figure with the case's own source removed is missing."
GUARD_REFUSED = (
    "Output withheld: it failed the shared output check (rule {rule}). Nothing from it was shown or stored. This is a platform fault to fix, not a "
    "finding about "
    "your case. Research use only; not a treatment recommendation."
)
UNMEASURED_STATUSES = frozenset({"NOT_RUN", "BLOCKED"})
BLOCK_OPEN, BLOCK_CLOSE = "<<CARD\n", "\nCARD>>"


class CardPin(Strict):
    resource_id: str
    release_id: str
    released_at: str
    sha256_12: str


class RegistryRow(Strict):
    """What the stage registry says about one stage (SX1 section 2, `MethodCard` sources)."""

    stage_version: str
    registry_sha256_input: str
    intended_use_id: str
    inputs: list[str]
    pins: list[CardPin]
    release_class: str
    failure_class_ids: list[str]
    limit_ids: list[str]


class FigureRow(Strict):
    """One gate row that may print a figure. INTEGRATION SHIM for SL10's gate rows (layout read from the SX1 example only)."""

    criterion_id: str
    stage: str
    status: str
    metric: str
    kind: Literal["headline", "strict", "asof", "count"]
    value: Union[float, int, None] = None
    set_id: Optional[str] = None
    set_date: Optional[str] = None
    label_type: Literal["latest_release", "as_of"]
    leakage_record_id: Optional[str] = None
    reason_code: Optional[str] = None


class LeakageSummary(Strict):
    """What a card needs of a leakage record: whether the strata are present, the own-source overlap in percent and the label type."""

    strata_present: bool
    overlap_pct: float
    unit: str
    label_type: Literal["latest_release", "as_of"]


class CardInputs(Strict):
    """Everything the cards of one release are built from."""

    example_marker: Optional[str] = None
    note: Optional[str] = None
    release_id: str
    registry: dict[str, RegistryRow]
    texts: dict[str, str]
    gate_rows: list[FigureRow]
    leakage_records: dict[str, LeakageSummary]


class ValidationItem(Strict):
    criterion_id: str
    value: Union[float, int, None]
    strict: Union[float, int, None] = None
    leakage_record_id: Optional[str]


class NotMeasured(Strict):
    criterion_id: str
    reason: str


class MethodCard(Strict):
    """One card (SX1 section 2). `card_sha256` is the bare digest of every other field in canonical JSON."""

    card_id: str
    stage: str
    validation: list[ValidationItem]
    not_measured: list[NotMeasured]
    failure_class_ids: list[str]
    limit_ids: list[str]
    text: str
    card_sha256: str

    def hash_ok(self) -> bool:
        """True when the stored hash equals the hash of the card's own content."""
        return self.card_sha256 == card_hash(self)


@dataclass(frozen=True)
class CardResult:
    """A card, or the fixed sentence that says why none was built."""

    card: Optional[MethodCard]
    error: Optional[str]


def leakage_summary_from_qa(record: LeakageRecord, unit: str) -> LeakageSummary:
    """Read a card's leakage summary from a `genoarch_qa.LeakageRecord`: strata are present when the record misses none of SL10 section 8.2 items 1 to 4."""
    share = record.own_source_overlap.evaluation_share if record.own_source_overlap else 0.0
    label = "as_of" if record.declared.label_type == "as-of" else "latest_release"
    return LeakageSummary(strata_present=not record.missing_items(), overlap_pct=round(share * 100, 6), unit=unit, label_type=label)


def card_hash(card: Union[MethodCard, Mapping[str, Any]]) -> str:
    """Bare hex digest of a card without its own hash field."""
    data = card.model_dump(mode="json") if isinstance(card, MethodCard) else dict(card)
    return sha256_hex({k: v for k, v in data.items() if k != "card_sha256"})


def fmt_num(value: Union[float, int, None]) -> str:
    """Two decimals for a float, the plain integer otherwise."""
    return "%.2f" % value if isinstance(value, float) else str(value)


def _label(row: FigureRow, leakage: Optional[LeakageSummary]) -> str:
    if row.label_type == "as_of":
        return LABEL_ASOF.format(date=row.set_date)
    assert leakage is not None  # a latest-release figure without a leakage record was withheld before this point
    return LABEL_LATEST.format(pct="%g" % leakage.overlap_pct)


def build_card(stage: str, inputs: CardInputs) -> CardResult:
    """Build one stage's card, or return the fixed sentence that says why not."""
    reg = inputs.registry[stage]
    if not reg.failure_class_ids or not reg.limit_ids:
        return CardResult(None, CARD_INCOMPLETE.format(stage=stage))
    rows = [r for r in inputs.gate_rows if r.stage == stage]
    lines: list[str] = []
    not_measured: list[dict[str, str]] = []
    validation: list[dict[str, Any]] = []
    for row in rows:
        if row.status in UNMEASURED_STATUSES:
            not_measured.append({"criterion_id": row.criterion_id, "reason": row.reason_code or row.status})
            lines.append(f"{row.metric}: {NOT_MEASURED}")
            continue
        if row.kind == "strict":
            continue  # a strict figure prints only beside its headline
        leakage = inputs.leakage_records.get(row.leakage_record_id) if row.leakage_record_id else None
        if (row.kind != "count" or row.label_type == "latest_release") and (leakage is None or not leakage.strata_present):
            lines.append(f"{row.metric}: {LEAKAGE_UNSTRATIFIED}")
            not_measured.append({"criterion_id": row.criterion_id, "reason": "LEAKAGE_UNSTRATIFIED"})
            continue
        if row.kind == "headline":
            sibling = [
                x
                for x in rows
                if x.kind == "strict" and x.status not in UNMEASURED_STATUSES and x.metric == row.metric and x.leakage_record_id == row.leakage_record_id
            ]
            if not sibling:
                lines.append(f"{row.metric}: {STRICT_MISSING}")
                not_measured.append({"criterion_id": row.criterion_id, "reason": "STRICT_PAIR_MISSING"})
                continue
            lines.append(f"{row.metric}: {fmt_num(row.value)} ({_label(row, leakage)}); {fmt_num(sibling[0].value)} {LABEL_STRICT}")
            validation.append({"criterion_id": row.criterion_id, "value": row.value, "strict": sibling[0].value, "leakage_record_id": row.leakage_record_id})
        else:
            lines.append(f"{row.metric}: {fmt_num(row.value)} ({_label(row, leakage)})")
            validation.append({"criterion_id": row.criterion_id, "value": row.value, "strict": None, "leakage_record_id": row.leakage_record_id})
    pins = ", ".join(f"{p.resource_id} {p.release_id} {p.sha256_12}" for p in reg.pins) or "none"
    body = [
        f"Method card: {stage} (version {reg.stage_version})",
        "Intended use: " + inputs.texts[reg.intended_use_id],
        "Inputs: " + ", ".join(reg.inputs),
        "Pins: " + pins,
        "Validation:",
        *["  " + x for x in lines],
        "Known failure classes:",
        *["  " + inputs.texts[i] for i in reg.failure_class_ids],
        "Applicability limits:",
        *["  " + inputs.texts[i] for i in reg.limit_ids],
        RUO_CARD,
    ]
    text = "\n".join(body)
    for marker in (BLOCK_OPEN.strip(), BLOCK_CLOSE.strip()):
        if marker in text:
            return CardResult(None, GUARD_REFUSED.format(rule="card_marker"))
    hits = scan_text(text)
    if hits:
        return CardResult(None, GUARD_REFUSED.format(rule=hits[0].rule))
    card = {
        "card_id": f"{stage}@{reg.stage_version}",
        "stage": stage,
        "validation": validation,
        "not_measured": not_measured,
        "failure_class_ids": list(reg.failure_class_ids),
        "limit_ids": list(reg.limit_ids),
        "text": text,
    }
    card["card_sha256"] = card_hash(MethodCard.model_validate({**card, "card_sha256": "0" * 64}))
    return CardResult(MethodCard.model_validate(card), None)


def build_cards(inputs: CardInputs) -> dict[str, CardResult]:
    """One result per registered stage, in stage order."""
    return {stage: build_card(stage, inputs) for stage in sorted(inputs.registry)}


def coverage_gate(inputs: CardInputs, cards: Mapping[str, Optional[MethodCard]]) -> tuple[str, list[str]]:
    """SL10-style coverage row: every R1 stage needs a card; a missing card is a blocker, so the gate says HOLD."""
    missing = sorted(stage for stage, row in inputs.registry.items() if row.release_class == "R1" and cards.get(stage) is None)
    return ("HOLD" if missing else "RELEASE"), missing


# ------------------------------------------------------------------------------------------------------------------------------------ surfaces
def surface_report_appendix(card: MethodCard) -> str:
    """The report appendix form (Markdown)."""
    return f"## Appendix: method and validation card for {card.stage}\n{BLOCK_OPEN}{card.text}{BLOCK_CLOSE}\nsha256:{card.card_sha256}\n"


def surface_methods_text(card: MethodCard) -> str:
    """The 17c methods-text form (plain text)."""
    return f"Methods. The following card was generated from the stage registry.\n{BLOCK_OPEN}{card.text}{BLOCK_CLOSE}\nsha256:{card.card_sha256}"


def surface_step_view(card: MethodCard) -> str:
    """The step-page form (HTML). The text is escaped; `extract_block` undoes it, so the block is the same bytes as on the other two surfaces."""
    return f"<section class='method-card'>\n{BLOCK_OPEN}{html.escape(card.text, quote=False)}{BLOCK_CLOSE}\nsha256:{card.card_sha256}\n</section>"


def extract_block(surface: str) -> Optional[str]:
    """The card text of a surface (unescaped when the surface is HTML), or None when the surface has no block."""
    found = re.search(r"<<CARD\n(.*?)\nCARD>>", surface, re.S)
    if found:
        return html.unescape(found.group(1)) if surface.lstrip().startswith("<section") else found.group(1)
    escaped = re.search(r"&lt;&lt;CARD\n(.*?)\nCARD&gt;&gt;", surface, re.S)  # the whole block escaped, as in the HTML report
    return html.unescape(escaped.group(1)) if escaped else None


def verify_surface(surface: str, card: MethodCard) -> bool:
    """True when the surface carries exactly the card's text and its hash, and the hash matches the content."""
    return extract_block(surface) == card.text and f"sha256:{card.card_sha256}" in surface and card.hash_ok()


def parse_card_inputs(raw: Mapping[str, Any]) -> CardInputs:
    """Validate a parsed card-inputs file against the contract (underscore keys are notes)."""
    return CardInputs.model_validate({k: v for k, v in raw.items() if not str(k).startswith("_")})


def card_refs(cards: Mapping[str, CardResult]) -> list[dict[str, str]]:
    """The `{card_id, card_sha256}` records of the cards that were built, in card-id order, for `assemble_or_refuse(card_refs=...)`."""
    return sorted(({"card_id": r.card.card_id, "card_sha256": r.card.card_sha256} for r in cards.values() if r.card is not None), key=lambda c: c["card_id"])


def card_gaps(cards: Mapping[str, CardResult]) -> list[dict[str, str]]:
    """The `{stage, message}` records of the stages whose card was not built, for `assemble_or_refuse(card_gaps=...)`."""
    return sorted(({"stage": stage, "message": r.error or ""} for stage, r in cards.items() if r.card is None), key=lambda g: g["stage"])


def built_cards(cards: Mapping[str, CardResult]) -> list[MethodCard]:
    """The cards that were built, in card-id order (what the renderers take)."""
    return sorted((r.card for r in cards.values() if r.card is not None), key=lambda c: c.card_id)


def cards_bundle(inputs: CardInputs) -> dict[str, Any]:
    """Everything 17e produces for one input as plain data: each built card with its three surfaces, the stages without a card, and the coverage gate."""
    results = build_cards(inputs)
    state, held = coverage_gate(inputs, {stage: r.card for stage, r in results.items()})
    return {
        "cards": [
            {
                "stage": stage,
                "card": r.card.model_dump(mode="json"),
                "surfaces": {
                    "report_appendix": surface_report_appendix(r.card),
                    "methods_text": surface_methods_text(r.card),
                    "step_view": surface_step_view(r.card),
                },
            }
            for stage, r in sorted(results.items())
            if r.card is not None
        ],
        "stages_without_card": card_gaps(results),
        "coverage_gate": {"state": state, "held_stages": held},
    }


def input_label(raw: Mapping[str, Any]) -> Optional[str]:
    """The synthetic label of a card inputs file (its `example_marker` and `note`), or None for a file that has none."""
    marker = raw.get("example_marker")
    if not marker:
        return None
    note = raw.get("note")
    return f"{marker}: {note}" if note else str(marker)
