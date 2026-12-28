"""The plain-language limits-and-unknowns view (17f): a template join of fixed strings, one card per kind of limit and counts. Never generation.

Spec section 4.7: the inputs are S17's coverage counts by state, the abstention ledger grouped by (stage, code) with counts, and the modalities not
assessed. Each group takes its card; five sections with fixed headings; S17's exact statements; the closing sentence; the research-use notice as
a byte-identical footer. The renderer reads allow-listed keys only, so no gene, feature or case id can enter. More than 12 kinds are grouped
under a fixed line. The wording lint runs on the joined page; a hit builds no page.

`S17Report` and the card catalogue are integration shims: no S17 or SL11 package exists, so `LimitsReport` and `Card` are local models of the
shapes in the synthetic example (`17f_input.synthetic.json`). The fixed strings are inputs (`LimitsTemplates`): their wording belongs to S17,
S15 and SI1 and is not decided here.
"""

from __future__ import annotations

import re
from typing import Any, Optional, Sequence

from pydantic import StrictInt, field_validator, model_validator

from .abstain import SX3Abstention, make_abstention
from .common import Pin, StrictModel, check_date, is_token, object_hash, output_hash_of, text_hash
from .errors import RuleViolation
from .lint import flesch_kincaid_grade, lint_families
from .vocab import CARD_A10_REASONS, MAX_FK_GRADE, MAX_GROUPS, MAX_PAGE_WORDS, SECTION_IDS, TITLE_SECTION_ID

RULE_LINT = "S17F-LINT"  # refusal rule ids as the examples write them
RULE_NOCARD = "S17F-NOCARD"
RULE_GRADE = "S17F-GRADE"  # this package's own id for the reading-grade gate (the examples have no such event): UNVERIFIED
_STAGE = re.compile(r"^S[0-9]{2}$")


class CardKey(StrictModel):
    """The (stage, code) a card belongs to."""

    stage: str
    code: str

    @field_validator("stage")
    @classmethod
    def _stage(cls, value: str) -> str:
        if not _STAGE.match(value):
            raise RuleViolation("LV-01", "a stage is S followed by two digits", "stage")
        return value

    @field_validator("code")
    @classmethod
    def _code(cls, value: str) -> str:
        if not is_token(value):
            raise RuleViolation("LV-02", "a code holds letters, digits and _ . : + / - only", "code")
        return value


class PlainCard(StrictModel):
    """SL11's five plain fields (spec F12 of the examples): headline, what happened, what it does not mean, what would change it, read more."""

    headline: str
    what_happened: str
    not_meaning: str
    what_would_change_it: str
    read_more: str


class Card(StrictModel):
    """One catalogue card: the kind of limit, its A10 reason and its plain-language text."""

    key: CardKey
    a10_reason: str
    plain: PlainCard

    @field_validator("a10_reason")
    @classmethod
    def _reason(cls, value: str) -> str:
        if value not in CARD_A10_REASONS:
            raise RuleViolation("LV-03", "the A10 reason of a card is not in the closed list", "a10_reason")
        return value

    def prose(self) -> str:
        """The four prose fields joined by a space (the text the reading grade is measured on)."""
        return " ".join((self.plain.headline, self.plain.what_happened, self.plain.not_meaning, self.plain.what_would_change_it))


class LedgerGroup(StrictModel):
    """One kind of limit in the abstention ledger of the report: stage, code, A10 reason and how many times it came up. Nothing else enters."""

    stage: str
    code: str
    a10_reason: str
    count: StrictInt

    @field_validator("stage")
    @classmethod
    def _stage(cls, value: str) -> str:
        return CardKey(stage=value, code="x").stage

    @field_validator("code")
    @classmethod
    def _code(cls, value: str) -> str:
        return CardKey(stage="S01", code=value).code

    @field_validator("a10_reason")
    @classmethod
    def _reason(cls, value: str) -> str:
        if value not in CARD_A10_REASONS:
            raise RuleViolation("LV-03", "the A10 reason of a group is not in the closed list", "a10_reason")
        return value

    @field_validator("count")
    @classmethod
    def _count(cls, value: int) -> int:
        if isinstance(value, bool) or value < 1:
            raise RuleViolation("LV-04", "a group count is a positive integer", "count")
        return value


class CoverageCounts(StrictModel):
    """S17 coverage counts by state (spec section 4.7). Non-negative integers."""

    assessed_adequately: StrictInt
    assessed_with_gaps: StrictInt
    not_assessed: StrictInt
    coverage_unknown: StrictInt

    @field_validator("*")
    @classmethod
    def _non_negative(cls, value: int) -> int:
        if isinstance(value, bool) or value < 0:
            raise RuleViolation("LV-05", "a coverage count is a non-negative integer", "coverage_counts")
        return value


class LimitsReport(StrictModel):
    """The allow-listed part of an S17 report that the limits view may read (integration shim `S17Report`): ids and counts only."""

    dossier_id: str
    ledger: list[LedgerGroup]
    coverage_counts: CoverageCounts
    modalities_not_assessed: list[str]

    @field_validator("dossier_id")
    @classmethod
    def _id(cls, value: str) -> str:
        if not is_token(value):
            raise RuleViolation("LV-06", "dossier_id holds letters, digits and _ . : + / - only", "dossier_id")
        return value

    @model_validator(mode="after")
    def _distinct_groups(self) -> "LimitsReport":
        keys = [(group.stage, group.code) for group in self.ledger]
        if len(keys) != len(set(keys)):
            raise RuleViolation("LV-07", "each (stage, code) group appears once in the ledger", "ledger")
        return self


class S17Fixed(StrictModel):
    """S17's exact fixed statements (spec section 4.7: `no_dx`, `reading_negative` and `reading_abstain`, used byte for byte)."""

    no_dx: str
    reading_negative: str
    reading_abstain: str


class LimitsStrings(StrictModel):
    """The fixed template strings of the page. Placeholders: `{n}`, `{date}`, `{k}`, `{stage}`, `{reason}`."""

    lv_title: str
    lv_intro: str
    lv_asof: str
    h1: str
    h2: str
    h3: str
    h4: str
    h5: str
    st_adequate: str
    st_gaps: str
    st_not: str
    st_unknown: str
    modality_text: dict[str, str]
    grp_count: str
    lv_more: str
    nocard_item: str
    nocard_change: str
    no_rec: str
    a10_plain: dict[str, str]

    @model_validator(mode="after")
    def _a10_complete(self) -> "LimitsStrings":
        if set(self.a10_plain) != set(CARD_A10_REASONS):
            raise RuleViolation("LV-08", "a10_plain holds one phrase for each A10 reason", "a10_plain")
        return self


class LimitsTemplates(StrictModel):
    """Everything fixed that the page is joined from, besides the cards: strings, S17's statements and the research-use notice."""

    strings: LimitsStrings
    s17_fixed: S17Fixed
    ruo_notice: str


class LimitsInput(StrictModel):
    """Spec `S17fInput = { report, catalogue, asof }` plus the fixed templates and the catalogue release."""

    asof: str
    catalogue_release: str
    catalogue_date: str
    catalogue_resource_id: str = "card_catalogue"
    templates: LimitsTemplates
    cards: list[Card]
    report: LimitsReport

    @field_validator("asof", "catalogue_date")
    @classmethod
    def _dates(cls, value: str) -> str:
        return check_date(value)


class ViewLine(StrictModel):
    """One line of the page and the section it belongs to."""

    sec: str
    text: str


class Footer(StrictModel):
    """The research-use notice, byte for byte, with its hash."""

    ruo_notice_sha256: str
    text: str


class LimitsView(StrictModel):
    """The page: lines, joined text and its hash, size, reading grade, group counts, card coverage, footer and the release flags."""

    profile: str
    audience: str
    asof: str
    lines: list[ViewLine]
    text: str
    text_sha256: str
    words: int
    fk_grade: float
    groups_total: int
    groups_shown: int
    more_kinds: int
    cards_used: list[str]
    card_coverage: float
    footer: Footer
    draft: bool
    release_blocked: bool
    defect_logged: bool


class RefusalEvent(StrictModel):
    """`{action, stage, rule_id, ids[]}` of registered tokens only (spec section 5: no text)."""

    action: str
    stage: str
    rule_id: str
    ids: list[str]

    @model_validator(mode="after")
    def _tokens(self) -> "RefusalEvent":
        if self.action != "refusal" or not all(is_token(item) for item in [self.stage, self.rule_id, *self.ids]):
            raise RuleViolation("LV-09", "a refusal event holds the action refusal and registered tokens only", "refusal_events")
        return self


class S17fOutput(StrictModel):
    """The limits-view envelope (spec section 2, `S17fOutput`)."""

    profile: str
    knowledge_asof: str
    pins: list[Pin]
    status: str
    abstention: Optional[SX3Abstention]
    view: Optional[LimitsView]
    refusal_events: list[RefusalEvent]
    output_hash: str


def _stage_number(stage: str) -> int:
    return int(stage[1:])


def _refusal(rule_id: str, ids: Sequence[str]) -> dict[str, Any]:
    return {"action": "refusal", "stage": "S17", "rule_id": rule_id, "ids": list(ids)}


def card_catalogue_hash(cards: Sequence[Card]) -> str:
    """Hash of the catalogue (the pin of the page): the cards in the order given."""
    return object_hash([card.model_dump(mode="json") for card in cards])


def catalogue_lint(cards: Sequence[Card]) -> dict[str, list[str]]:
    """Families found in each card's prose, by `stage/code`; an empty result means every card passes the stand-in lint (the build-time check)."""
    found = {}
    for card in cards:
        families = lint_families(card.prose())
        if families:
            found[f"{card.key.stage}/{card.key.code}"] = families
    return found


def reading_gate(page_text: str, cards: Sequence[Card], *, max_grade: float = MAX_FK_GRADE) -> dict[str, Any]:
    """The reading-grade gate of spec section 8: the joined page and each card must be at grade 9 or below.

    Returns `{passed, page_grade, failing}`; `failing` lists `page` and the `stage/code` of each card above the limit. An empty or blank page fails (it scores
    grade 0.0, which is not a reading result). Short strings score unreliably (spec section 8); the grade formula itself is UNVERIFIED
    (see `flesch_kincaid_grade`).
    """
    page_grade = flesch_kincaid_grade(page_text)
    failing = ["page"] if (not page_text.strip() or page_grade > max_grade) else []
    failing += [f"{card.key.stage}/{card.key.code}" for card in cards if flesch_kincaid_grade(card.prose()) > max_grade]
    return {"passed": not failing, "page_grade": round(page_grade, 1), "failing": failing}


def render_limits_view(inp: LimitsInput, *, max_groups: int = MAX_GROUPS) -> dict[str, Any]:
    """Join the page (spec 4.7) and return the S17fOutput as plain JSON values.

    A lint hit builds no page (status ABSTAINED, `lint_refused`, one refusal event naming only the families). A kind of limit with no card gets the
    fixed no-card line and the page becomes a draft with a blocked release (`card_missing`, SX3-D7 default (a)). A grade above 9 on the page or a
    card blocks the release and logs one refusal event; the page is still returned.
    """
    strings, fixed = inp.templates.strings, inp.templates.s17_fixed
    cards = {(card.key.stage, card.key.code): card for card in inp.cards}
    groups = sorted(inp.report.ledger, key=lambda group: (_stage_number(group.stage), group.code))
    shown, more = groups[:max_groups], max(0, len(groups) - max_groups)
    coverage = inp.report.coverage_counts
    lines: list[dict[str, str]] = []

    def section(sec: str, heading: str, items: Sequence[str]) -> None:
        lines.append({"sec": sec, "text": heading})
        lines.extend({"sec": sec, "text": item} for item in items)

    looked = [strings.st_adequate.format(n=coverage.assessed_adequately)] if coverage.assessed_adequately else []
    looked += [strings.st_gaps.format(n=coverage.assessed_with_gaps)] if coverage.assessed_with_gaps else []
    not_looked = [strings.st_not.format(n=coverage.not_assessed)] if coverage.not_assessed else []
    not_looked += [strings.st_unknown.format(n=coverage.coverage_unknown)] if coverage.coverage_unknown else []
    for modality in inp.report.modalities_not_assessed:
        if modality not in strings.modality_text:
            raise RuleViolation("LV-10", "a modality has no fixed sentence", "modalities_not_assessed")
        not_looked.append(strings.modality_text[modality])
    could_not, could_change, missing = [], [], []
    for position, group in enumerate(shown, 1):
        card = cards.get((group.stage, group.code))
        tail = (" " + strings.grp_count.format(n=group.count)) if group.count > 1 else ""
        if card is not None:
            plain = card.plain
            could_not.append(f"{position}. {plain.headline}. {plain.what_happened} {plain.not_meaning}{tail}")
            could_change.append(f"{position}. {plain.what_would_change_it}")
        else:
            missing.append(group)
            could_not.append(f"{position}. " + strings.nocard_item.format(stage=group.stage, reason=strings.a10_plain[group.a10_reason]) + tail)
            could_change.append(f"{position}. " + strings.nocard_change)
    if more:
        could_not.append(strings.lv_more.format(k=more))
    lines.append({"sec": TITLE_SECTION_ID, "text": strings.lv_title})
    lines.append({"sec": TITLE_SECTION_ID, "text": strings.lv_intro})
    lines.append({"sec": TITLE_SECTION_ID, "text": strings.lv_asof.format(date=inp.asof)})
    section(SECTION_IDS[0], strings.h1, looked)
    section(SECTION_IDS[1], strings.h2, not_looked)
    section(SECTION_IDS[2], strings.h3, could_not)
    section(SECTION_IDS[3], strings.h4, could_change)
    section(SECTION_IDS[4], strings.h5, [fixed.no_dx, fixed.reading_negative, fixed.reading_abstain, strings.no_rec])
    body = "\n".join(line["text"] for line in lines)
    base: dict[str, Any] = {
        "profile": "limits_view",
        "knowledge_asof": inp.asof,
        "pins": [
            {
                "resource_id": inp.catalogue_resource_id,
                "release_id": inp.catalogue_release,
                "released_at": inp.catalogue_date,
                "date_quality": "release",
                "sha256": card_catalogue_hash(inp.cards),
            }
        ],
    }
    hits = lint_families(body)
    if hits:
        return _finish(
            dict(
                base,
                status="ABSTAINED",
                abstention=make_abstention("lint_refused", {"families": len(hits)}).model_dump(mode="json"),
                view=None,
                refusal_events=[_refusal(RULE_LINT, hits)],
            )
        )
    grade = flesch_kincaid_grade(body)
    view: dict[str, Any] = {
        "profile": "limits_view",
        "audience": "staff_and_advocates",
        "asof": inp.asof,
        "lines": lines,
        "text": body,
        "text_sha256": text_hash(body),
        "words": len(body.split()),
        "fk_grade": round(grade, 1),
        "groups_total": len(groups),
        "groups_shown": len(shown),
        "more_kinds": more,
        "cards_used": [f"{group.stage}/{group.code}" for group in shown if (group.stage, group.code) in cards],
        "card_coverage": round((len(shown) - len(missing)) / len(shown), 2) if shown else 1.0,
        "footer": {"ruo_notice_sha256": text_hash(inp.templates.ruo_notice), "text": inp.templates.ruo_notice},
    }
    if missing:
        ids = [f"{group.stage}/{group.code}" for group in missing]
        abstention = make_abstention("card_missing", {"missing_kinds": len(missing)}, n=sum(group.count for group in missing))
        return _finish(
            dict(
                base,
                status="ABSTAINED",
                abstention=abstention.model_dump(mode="json"),
                view=dict(view, draft=True, release_blocked=True, defect_logged=True),
                refusal_events=[_refusal(RULE_NOCARD, ids)],
            )
        )
    gate = reading_gate(body, inp.cards)
    if not gate["passed"] or len(body.split()) > MAX_PAGE_WORDS:
        failing = gate["failing"] or ["page"]
        return _finish(
            dict(
                base,
                status="ANSWERED",
                abstention=None,
                view=dict(view, draft=True, release_blocked=True, defect_logged=True),
                refusal_events=[_refusal(RULE_GRADE, failing)],
            )
        )
    return _finish(dict(base, status="ANSWERED", abstention=None, view=dict(view, draft=False, release_blocked=False, defect_logged=False), refusal_events=[]))


def _finish(body: dict[str, Any]) -> dict[str, Any]:
    body["output_hash"] = output_hash_of(body)
    return S17fOutput.model_validate(body).model_dump(mode="json")


def printable_text(output: dict[str, Any]) -> str:
    """The text file of a built page: the page text, a blank line, a footer marker line and the notice, ended by a line feed."""
    view = output["view"]
    if view is None:
        raise RuleViolation("LV-11", "a refused page has no printable text", "view")
    return view["text"] + "\n\n--- footer ---\n" + view["footer"]["text"] + "\n"
