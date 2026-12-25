"""Checks that a note owns no verdict (S18 sections 2 and 8; the group A, B, D and E checks of `S18_examples/s18_checks.py`, restated as functions).

`check_note` takes a note as plain JSON values (what `render_json` writes) and, when given, the request target it was built from, and returns a list of
`Finding`. An empty list means every check held. The tests apply each check to the saved note, and again to the same note with one planted defect, to
prove that the check can fail. A note that passes is not a statement about any gene or disease: it only says the note kept the contract.
Research use only.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Callable, Optional

from .lint import forbidden_keys, lint_obj
from .models import Target
from .s09_shim import S09ShapeError, row_states
from .vocab import CANDIDATE_STATES, CONFLICT_STATES, MODALITY_ROWS, NOTE_STATES, TEXTS


@dataclass(frozen=True)
class Finding:
    """One broken check: its code, the rule of S18 section 2 it belongs to, where, and what."""

    code: str
    rule: str
    path: str
    detail: str


Check = Callable[[Mapping[str, Any], Optional[Target]], list[Finding]]


def _rows(note: Mapping[str, Any]) -> list[Mapping[str, Any]]:
    return list(note.get("rows") or [])


def n01_states_copied(note: Mapping[str, Any], target: Optional[Target]) -> list[Finding]:
    """R1: the six rows are S09's, in S09's order, with each state and unmet list unchanged."""
    rows = _rows(note)
    found: list[Finding] = []
    if rows and [row["modality"] for row in rows] != list(MODALITY_ROWS):
        found.append(Finding("N01", "R1", "/rows", "rows are not S09's six in S09's order"))
    if rows and target is not None and target.s09.modalities is not None:
        try:
            expected = row_states(target.s09.modalities)
        except S09ShapeError:
            return found + [Finding("N01", "R1", "/rows", "the S09 object does not name the six rows once each")]
        for index, row in enumerate(rows):
            if (row["s09_state"], list(row["unmet"])) != expected.get(row["modality"]):
                found.append(Finding("N01", "R1", f"/rows/{index}", "state or unmet list differs from S09"))
    return found


def n02_evidence_is_additive(note: Mapping[str, Any], target: Optional[Target]) -> list[Finding]:
    """R2 and R4: evidence only on supported and conditional rows; a conflict flag only on the other three states, never with evidence."""
    found: list[Finding] = []
    for index, row in enumerate(_rows(note)):
        if row.get("evidence") is not None and row["s09_state"] not in CANDIDATE_STATES:
            found.append(Finding("N02", "R2", f"/rows/{index}/evidence", "evidence on a row that is not supported or conditional"))
        if (row.get("relation_to_s09") or row.get("flag")) and (row["s09_state"] not in CONFLICT_STATES or row.get("evidence") is not None):
            found.append(Finding("N02", "R4", f"/rows/{index}", "a conflict flag on the wrong state, or beside evidence"))
        if row.get("relation_to_s09") not in (None, "inconsistent"):
            found.append(Finding("N02", "R4", f"/rows/{index}/relation_to_s09", "relation other than inconsistent"))
    return found


def n03_no_verdict_key(note: Mapping[str, Any], target: Optional[Target]) -> list[Finding]:
    """R3: no verdict, rank, score, probability, dose, sequence or design key at any depth, and the ledger guarantees nothing."""
    found = [Finding("N03", "R3", "/", f"forbidden key {key}") for key in forbidden_keys(note)]
    if note.get("risk_ledger") != {"guarantee": "none"}:
        found.append(Finding("N03", "R3", "/risk_ledger", "the ledger must be {guarantee: none}"))
    if note.get("stage") != "S18" or note.get("research_use_only") is not True or note.get("profile") != "internal":
        found.append(Finding("N03", "R3", "/", "stage, research-use-only flag or profile is wrong"))
    return found


def n04_fixed_lines(note: Mapping[str, Any], target: Optional[Target]) -> list[Finding]:
    """R5: the ending on every note; the hand-off statement on notes with candidate rows and nowhere else; the genome editing line on every note with rows."""
    fixed = list(note.get("fixed") or [])
    state = note.get("screen_state")
    found: list[Finding] = []
    if "ending" not in fixed:
        found.append(Finding("N04", "R5", "/fixed", "the fixed ending is missing"))
    if (state in NOTE_STATES) != ("handoff" in fixed):
        found.append(Finding("N04", "R5", "/fixed", "the hand-off statement must be on notes with candidate rows and on no other note"))
    if state in NOTE_STATES and note.get("handoff") != TEXTS["handoff"]:
        found.append(Finding("N04", "R5", "/handoff", "the hand-off statement is not the fixed text"))
    if state in (*NOTE_STATES, "NOT_OFFERED") and "genome_editing_not_assessed" not in fixed:
        found.append(Finding("N04", "R5", "/fixed", "the genome editing line is missing"))
    return found


def n05_typed_gaps(note: Mapping[str, Any], target: Optional[Target]) -> list[Finding]:
    """R6: a source that did not answer gives null counts and a typed gap, never zero and never 'none retrieved'."""
    found: list[Finding] = []
    sources = note.get("precedent_sources") or {}
    for index, row in enumerate(_rows(note)):
        precedent = (row.get("evidence") or {}).get("precedent")
        if not precedent or precedent["status"] == "not_assessable":
            continue
        if sources.get("pubmed", "ok") != "ok" and (precedent["literature"] is not None or precedent["individual_patient"] is not None):
            found.append(Finding("N05", "R6", f"/rows/{index}/evidence/precedent", "a failed or off literature source shows a count"))
        if sources.get("registry", "ok") != "ok" and precedent["registered"] is not None:
            found.append(Finding("N05", "R6", f"/rows/{index}/evidence/precedent", "a failed or off registry source shows a count"))
        failed = sources.get("pubmed", "ok") != "ok" or sources.get("registry", "ok") != "ok"
        if failed and (precedent["status"] in ("ok", "none_retrieved") or not precedent.get("gaps")):
            found.append(Finding("N05", "R6", f"/rows/{index}/evidence/precedent", "a failed source must give a typed status and gaps"))
        for key in ("literature", "individual_patient"):
            if precedent[key] is not None and (isinstance(precedent[key], bool) or not isinstance(precedent[key], int)):
                found.append(Finding("N05", "R6", f"/rows/{index}/evidence/precedent/{key}", "a count must be an integer or null"))
    return found


def n06_wording(note: Mapping[str, Any], target: Optional[Target]) -> list[Finding]:
    """Every string the note emits (keys and values, outside Quoted objects) passes the wording lint (directive, eligibility, claim, dose, sequence, design)."""
    return [Finding("N06", "R3", path, f"wording rule {rule}") for path, rule in lint_obj(note)]


def n07_no_query_without_a_run(note: Mapping[str, Any], target: Optional[Target]) -> list[Finding]:
    """The step asks no source when S09 abstained, when no tissue is on record, when the table offers no row, or when it refused."""
    if note.get("screen_state") in ("SKIPPED", "ABSTAINED", "NOT_OFFERED", "REFUSED") and note.get("outbound_queries"):
        return [Finding("N07", "R1", "/outbound_queries", "a query was recorded for a note that did not run")]
    return []


def n08_upstream_abstention_carried(note: Mapping[str, Any], target: Optional[Target]) -> list[Finding]:
    """When S09 abstained the note is SKIPPED, carries S09's code unchanged, and has no rows; an S09 no_modality_fit is NOT_OFFERED."""
    if target is None or note.get("screen_state") == "REFUSED":
        return []
    s09 = target.s09
    found: list[Finding] = []
    if s09.decision == "abstain":
        if note.get("screen_state") != "SKIPPED" or (note.get("upstream") or {}).get("code") != s09.abstentions[0].code or note.get("rows"):
            found.append(Finding("N08", "R1", "/screen_state", "S09 abstained, so the note must be SKIPPED with S09's code and no rows"))
    elif s09.decision == "no_modality_fit" and target.tissues and note.get("screen_state") != "NOT_OFFERED":
        found.append(Finding("N08", "R1", "/screen_state", "S09 offers no row, so the note must be NOT_OFFERED"))
    return found


def n09_dated(note: Mapping[str, Any], target: Optional[Target]) -> list[Finding]:
    """Dated knowledge: no evidence row is dated after the as-of date, and every row names a source."""
    asof = note.get("knowledge_asof", "")
    found: list[Finding] = []
    for index, row in enumerate(note.get("evidence_rows") or []):
        if not row.get("source"):
            found.append(Finding("N09", "R6", f"/evidence_rows/{index}", "an evidence row without a source"))
        if row.get("date") and row["date"] > asof:
            found.append(Finding("N09", "R6", f"/evidence_rows/{index}", "an evidence row dated after the as-of date"))
    return found


def n10_echoes(note: Mapping[str, Any], target: Optional[Target]) -> list[Finding]:
    """The mechanism, the gene facts and the S21 frame are echoes of the inputs, not derived values; documents are a subset of those requested."""
    if target is None or note.get("screen_state") in ("SKIPPED", "REFUSED"):
        return []
    found: list[Finding] = []
    mechanism = target.s09.mechanism
    if note.get("mechanism") is not None and (
        mechanism is None or note["mechanism"] != {"set": list(mechanism.set), "tier": mechanism.tier, "moi": mechanism.moi}
    ):
        found.append(Finding("N10", "R1", "/mechanism", "the mechanism differs from S09's own"))
    if note.get("gene_facts") is not None and (
        target.gene_facts is None or note["gene_facts"] != target.gene_facts.model_dump(mode="json", exclude_unset=True)
    ):
        found.append(Finding("N10", "R1", "/gene_facts", "the gene facts differ from the input"))
    if target.s21 is not None and note.get("therapy_on_record") is not None and note["therapy_on_record"] != target.s21.therapy_triage:
        found.append(Finding("N10", "R1", "/therapy_on_record", "the therapy triage is not S21's, verbatim"))
    shown = {pointer["reg_id"] for pointer in note.get("documents") or []}
    if not shown <= set(target.documents or []):
        found.append(Finding("N10", "R1", "/documents", "a pointer that was not requested"))
    return found


CHECKS: dict[str, Check] = {
    "N01": n01_states_copied,
    "N02": n02_evidence_is_additive,
    "N03": n03_no_verdict_key,
    "N04": n04_fixed_lines,
    "N05": n05_typed_gaps,
    "N06": n06_wording,
    "N07": n07_no_query_without_a_run,
    "N08": n08_upstream_abstention_carried,
    "N09": n09_dated,
    "N10": n10_echoes,
}


def check_note(note: Mapping[str, Any], target: Optional[Target] = None) -> list[Finding]:
    """Run every check. Pass the request target the note was built from to add the checks that compare the note with S09 and the other inputs."""
    findings: list[Finding] = []
    for code in sorted(CHECKS):
        findings.extend(CHECKS[code](note, target))
    return findings
