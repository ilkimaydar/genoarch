"""The S18 engine: copy S09's six states, attach public evidence, own no verdict (S18 sections 1, 2 and 4, backlog tasks S18-01 and S18-03).

Rules kept here (S18 section 2): R1 rows are S09's six, in S09's order, each state and unmet list copied unchanged; R2 evidence is additive and shown on
`supported` and `conditional` rows only, so adding or removing it never changes a state; R3 no verdict, rank, score or recommendation key exists;
R4 a record that matches a blocked, not applicable or not offered row sets `relation_to_s09: inconsistent` and never support; R5 every note carries the
fixed lines; R6 a failed lookup is a typed gap, never zero.

The step does not run when S09 abstains: the note is SKIPPED, S09's code is carried unchanged, and no source is asked (the injected source is never called).
It does not run either when the S09 object does not match the digest the run recorded (REFUSED, rule `s09_unbound`) or does not name the six rows once each.

Not built here (see the README): the admission guard with purpose gate, quota and the other four refusal codes (S18-02, OWNER), the live PubMed and
registry clients (S18-06, S18-07), the as-of replay mode (S18-11). Research use only; synthetic data only.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any, Optional

from genoarch_schema import sha256_hex

from .documents import RegulatoryTable, document_pointers
from .lint import lint_obj
from .models import AuditEvent, EvidenceRow, Note, RunResult, S18Request, Target
from .precedent import PrecedentFixture, PrecedentSource, PubmedResult, RegistryResult, SourceError, build_ladder, row_precedent
from .s09_shim import S09ShapeError, row_states
from .vocab import (
    APPROACH_TO_ROWS,
    ASOF_PRECISION,
    CANDIDATE_STATES,
    DEFERRED_SLOTS,
    EGRESS_CEILINGS,
    MODALITY_FAMILY,
    MODALITY_ROWS,
    STANDING_UNVERIFIED,
    TEXTS,
    THERAPY_UNVERIFIED,
)

PUBMED_NAME = "PubMed (E-utilities)"
REGISTRY_NAME = "ClinicalTrials.gov shared snapshot"
OFF_BY_CEILING = "off_by_egress_ceiling"  # the typed state of a source that the egress ceiling switched off
_KIND_ORDER = (
    "gene_size",
    "tissue_reach",
    "sensitivity_warning",
    "criteria_category",
    "precedent_literature",
    "precedent_registered",
    "regulatory_pointer",
    "population_frame",
    "therapy_on_record",
)


def dump(model: Any) -> dict[str, Any]:
    """A model as plain JSON values with only the keys that were set (a key set to None stays, a key never set is left out)."""
    return model.model_dump(mode="json", exclude_unset=True)


def note_digest(note: Note) -> str:
    """SHA-256 of the note's canonical JSON (`genoarch_schema.sha256_hex`): what a provenance event records as the output hash."""
    return sha256_hex(dump(note))


def _iso_or_none(value: Any) -> Optional[str]:
    """A date string from an upstream object, or None when it is not a plain YYYY-MM-DD date (the register never carries a malformed date)."""
    return value if isinstance(value, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", value) else None


def binding_problem(request: S18Request, target: Target) -> Optional[str]:
    """None when the S09 object is the one this run recorded; otherwise the rule id that refuses it (S18 section 5, SG-2 and RT-06).

    The object must name this run, the run record must hold a digest for this target, the digest of the object as written must equal it,
    and the digest the object carries must equal it too.
    """
    recorded = request.run_record.s09_sha256.get(target.target_id)
    s09 = target.s09
    if s09.run_id != request.run_record.run_id or recorded is None or s09.digest() != recorded or s09.sha256 != recorded:
        return "s09_unbound"
    if s09.decision != "abstain":
        try:
            if s09.modalities is None:
                raise S09ShapeError("no modalities")
            row_states(s09.modalities)
        except S09ShapeError:
            return "s09_malformed"
    return None


def _base(request: S18Request, target: Target) -> dict[str, Any]:
    return {
        "stage": "S18",
        "status": "SUCCEEDED",
        "research_use_only": True,
        "profile": "internal",
        "knowledge_asof": request.asof,
        "abstentions": [],
        "unverified": list(STANDING_UNVERIFIED),
        "pins": [],
        "fixed": ["ending"],
        "outbound_queries": [],
        "risk_ledger": {"guarantee": "none"},
        "target_id": target.target_id,
        "gene_symbol": target.gene.symbol,
        "disease_id": target.disease.id,
        "deferred_slots": [],
        "gaps": [],
    }


def refusal_note(request: S18Request, target_id: str, code: str, rule_id: str) -> Note:
    """A REFUSED block: the fixed text for the code, no gene or disease echoed, nothing queried (S18 section 5)."""
    text_id = "refuse_" + code.split("REFUSE-")[1].lower()
    return Note.model_validate(
        {
            "stage": "S18",
            "status": "ABSTAINED",
            "research_use_only": True,
            "profile": "internal",
            "knowledge_asof": request.asof,
            "abstentions": [],
            "unverified": [],
            "pins": [],
            "fixed": ["ending"],
            "outbound_queries": [],
            "risk_ledger": {"guarantee": "none"},
            "target_id": target_id,
            "screen_state": "REFUSED",
            "gene_symbol": None,
            "disease_id": None,
            "deferred_slots": [],
            "gaps": [],
            "refusal": {"code": code, "rule_id": rule_id, "text_id": text_id, "text": TEXTS[text_id]},
        }
    )


class _Register:
    """Collects the evidence rows of one note (source, version and date for every public-evidence item it shows)."""

    def __init__(self) -> None:
        self.rows: list[EvidenceRow] = []

    def add(
        self, evidence_id: str, kind: str, source: str, version: Optional[str], date: Optional[str], precision: str, state: str, modality: Optional[str] = None
    ) -> None:
        values: dict[str, Any] = {"evidence_id": evidence_id, "kind": kind, "source": source, "asof_precision": precision, "state": state}
        if modality is not None:
            values["modality"] = modality
        if version is not None:
            values["version"] = version
        if _iso_or_none(date) is not None:
            values["date"] = date
        self.rows.append(EvidenceRow.model_validate(values))

    def sorted_rows(self) -> list[dict[str, Any]]:
        def order(row: EvidenceRow) -> tuple[int, int, str]:
            return (-1 if row.modality is None else MODALITY_ROWS.index(row.modality), _KIND_ORDER.index(row.kind), row.evidence_id)

        return [dump(row) for row in sorted(self.rows, key=order)]


def _gap(item: str, state: str, resolves_with: list[str]) -> dict[str, Any]:
    return {"item": item, "state": state, "resolves_with": resolves_with}


def _gene_facts_part(target: Target, register: _Register) -> tuple[Optional[dict[str, Any]], list[int]]:
    facts = target.gene_facts
    if facts is None:
        return None, []
    source = facts.source
    version = source.version if source.version is not None else (f"pin:{source.pin}" if source.pin is not None else None)
    register.add("gene_size", "gene_size", source.name, version, source.date, source.asof, "ok")
    return dump(facts), ([source.pin] if source.pin is not None else [])


def _s21_parts(target: Target, register: _Register, asof: str) -> tuple[Optional[dict[str, Any]], Optional[dict[str, Any]], list[str]]:
    """The S21 echoes. A therapy triage searched after the as-of date is not shown (it cannot be replayed as of that date) and is flagged, like a document."""
    if target.s21 is None:
        return None, None, []
    echo = dump(target.s21)
    population = {key: echo[key] for key in ("epidemiology", "population") if echo.get(key) is not None} or None
    therapy = echo.get("therapy_triage")
    hidden: list[str] = []
    if population is not None and echo.get("population") is not None:
        register.add("population_frame", "population_frame", "S21 population frame (echoed)", None, None, "not_dated", "ok")
    if therapy is not None:
        searched = (therapy.get("scope") or {}).get("searched_on") if isinstance(therapy, dict) else None
        if _iso_or_none(searched) and searched > asof:
            return population, None, [THERAPY_UNVERIFIED]
        register.add(
            "therapy_on_record", "therapy_on_record", "S21 therapy triage (echoed)", None, searched, "exact" if _iso_or_none(searched) else "not_dated", "ok"
        )
    return population, therapy, hidden


def _fetch(request: S18Request, target: Target, source: Optional[PrecedentSource], keys: tuple[str, ...]) -> PrecedentFixture:
    """Ask the injected source once. No source, or a failed source, gives typed statuses; the PubMed side is off when the ceiling allows no key."""
    if source is None:
        fixture = PrecedentFixture(pubmed=PubmedResult(status="not_run"), registry=RegistryResult(status="not_run"))
    else:
        try:
            fixture = source.fetch(target, keys, request.asof)
        except SourceError:
            fixture = PrecedentFixture(pubmed=PubmedResult(status="error"), registry=RegistryResult(status="error"))
    return fixture


def _queries(target: Target, keys: tuple[str, ...]) -> list[dict[str, Any]]:
    queries = []
    for key in keys:
        identity = {"gene_symbol": target.gene.symbol} if key == "gene" else {"disease_id": target.disease.id}
        queries.append({"source": "pubmed", "keys": dict(identity, keyword="tech_terms")})
    return queries


def _register_precedent(
    register: _Register, row: str, fixture: PrecedentFixture, sources: Mapping[str, str], ladder_row: Mapping[str, Any], asof: str, assessable: bool
) -> None:
    if not assessable:
        register.add(f"{row}:precedent_literature", "precedent_literature", PUBMED_NAME, None, None, "approximate", "not_assessable", row)
        register.add(f"{row}:precedent_registered", "precedent_registered", REGISTRY_NAME, None, None, "existence_only", "not_assessable", row)
        return
    states = {"error": "NOT_ASSESSED_ERROR", "off": OFF_BY_CEILING, "not_run": "not_run"}
    literature_found = bool(ladder_row["literature"] or ladder_row["individual_patient"])
    pubmed_state = "ok" if literature_found else "none_retrieved"
    registered_state = "ok" if sum(ladder_row["registered"].values()) else "none_retrieved"
    register.add(
        f"{row}:precedent_literature", "precedent_literature", PUBMED_NAME, fixture.pubmed.version, asof if sources["pubmed"] == "ok" else None, "approximate",
        pubmed_state if sources["pubmed"] == "ok" else states[sources["pubmed"]], row,
    )  # fmt: skip
    register.add(
        f"{row}:precedent_registered", "precedent_registered", REGISTRY_NAME, fixture.registry.version, asof if sources["registry"] == "ok" else None,
        "existence_only", registered_state if sources["registry"] == "ok" else states[sources["registry"]], row,
    )  # fmt: skip


def _candidate_evidence(row: str, family: str, target: Target, ladder: Mapping[str, Any], fixture: PrecedentFixture, request: S18Request, register: _Register,
                        gaps: list[dict[str, Any]]) -> dict[str, Any]:  # fmt: skip
    s09 = target.s09
    evidence: dict[str, Any] = {}
    # 9a: warning codes by `applies_to`
    if s09.mechanism_map is None:
        evidence["sensitivity"] = "not_run"
        gaps.append(_gap("mechanism_map", "not_run", ["run_upstream_step"]))
        register.add(f"{row}:sensitivity", "sensitivity_warning", "S09 9a mechanism_map", None, None, "not_dated", "not_run", row)
    else:
        codes = [warning.code for warning in s09.mechanism_map.warnings if row in warning.applies_to]
        evidence["sensitivity"] = codes
        for code in codes:
            register.add(f"{row}:sensitivity:{code}", "sensitivity_warning", "S09 9a mechanism_map", None, None, "not_dated", "ok", row)
    # 9b: reach cells by modality
    if s09.reach_map is None:
        evidence["reach"] = "not_run"
        gaps.append(_gap("reach_map", "not_run", ["run_upstream_step"]))
        register.add(f"{row}:reach", "tissue_reach", "S09 9b reach_map", None, None, "not_dated", "not_run", row)
    else:
        table = s09.reach_map.rule_table
        evidence["reach"] = []
        for cell in s09.reach_map.cells:
            if cell.modality != row:
                continue
            conditions = [{"id": item.id, "state": item.state, "strength": item.strength} for item in cell.conditions]
            evidence["reach"].append(
                {"tissue": cell.tissue, "family": cell.family, "reach_state": cell.verdict, "conditions": conditions, "flags": list(cell.flags)}
            )
            precision = "exact" if _iso_or_none(table.signed_on) else "not_dated"
            state = "not_assessable" if cell.verdict == "not_assessable" else "ok"
            register.add(f"{row}:reach:{cell.tissue}", "tissue_reach", "S09 9b reach_map", table.version, table.signed_on, precision, state, row)
    # 9c: criteria categories under 9c's own names, oligonucleotide rows only
    if family != "oligonucleotide":
        evidence["criteria"] = "not_applicable_family"
    elif s09.oligo_criteria is None:
        evidence["criteria"] = "not_run"
        gaps.append(_gap("oligo_criteria", "not_run", ["run_upstream_step"]))
        register.add(f"{row}:criteria", "criteria_category", "S09 9c oligo_criteria", None, None, "not_dated", "not_run", row)
    else:
        source = s09.oligo_criteria.criteria_source
        evidence["criteria"] = [
            {"approach": item.approach, "category": item.category} for item in s09.oligo_criteria.approaches if row in APPROACH_TO_ROWS[item.approach]
        ]
        precision = "exact" if _iso_or_none(source.dated) else "not_dated"
        for item in evidence["criteria"]:
            state = "not_assessable" if item["category"] == "cannot_assess" else "ok"
            register.add(f"{row}:criteria:{item['approach']}", "criteria_category", source.name, source.version, source.dated, precision, state, row)
    # precedent ladder (gene scope only; the substrate row has no technology term to match)
    if row == "substrate_or_pathway_offset":
        evidence["precedent"] = {"status": "not_assessable"}
        _register_precedent(register, row, fixture, ladder["sources"], ladder["rows"][row], request.asof, False)
    else:
        precedent = row_precedent(ladder["rows"][row], ladder["sources"])
        evidence["precedent"] = precedent
        if precedent["gaps"]:
            gaps.append(_gap(f"precedent:{row}", precedent["status"], ["search_another_source", "enable_trial_lookup"]))
        _register_precedent(register, row, fixture, ladder["sources"], ladder["rows"][row], request.asof, True)
    return evidence


def build_note(
    request: S18Request, target: Target, *, precedent_source: Optional[PrecedentSource] = None, regulatory_table: Optional[RegulatoryTable] = None
) -> Note:
    """The note for one target. Assumes the S09 object is bound to the run (`run` checks that first). Does not lint; `run` does."""
    s09 = target.s09
    note = _base(request, target)
    if s09.decision == "abstain":  # the step does not run: no source is asked, S09's code is carried unchanged
        note.update(
            status="SKIPPED", screen_state="SKIPPED", skipped_reason="upstream_abstained", upstream={"stage": "S09", "code": s09.abstentions[0].code},
            resolves_with=["run_upstream_step"], text_id="skipped_upstream", text=TEXTS["skipped_upstream"], unverified=[],
        )  # fmt: skip
        return Note.model_validate(note)
    if s09.modalities is None:
        raise S09ShapeError("the S09 object has no modalities")
    states = row_states(s09.modalities)
    register = _Register()
    gene_facts, pins = _gene_facts_part(target, register)
    if gene_facts is not None:
        note["gene_facts"] = gene_facts
    if not target.tissues:  # no affected tissue on record: abstain, keep the gene-level facts, ask nothing
        note.update(
            status="ABSTAINED", screen_state="ABSTAINED", pins=pins,
            abstentions=[
                {
                    "code": "NO_TISSUE",
                    "message": TEXTS["abstain_no_tissue"] + " " + TEXTS["ending"],
                    "resolves_with": ["provide_affected_tissue", "run_upstream_step"],
                }
            ],
        )  # fmt: skip
        note["evidence_rows"] = register.sorted_rows()
        return Note.model_validate(note)
    population, therapy, therapy_hidden = _s21_parts(target, register, request.asof)
    note["population"], note["therapy_on_record"] = population, therapy
    if therapy_hidden:
        note["unverified"] = sorted(set(note["unverified"]) | set(therapy_hidden))
    mechanism = s09.mechanism
    note["mechanism"] = {"set": list(mechanism.set), "tier": mechanism.tier, "moi": mechanism.moi} if mechanism is not None else None
    note["deferred_slots"] = [dict(slot, state="not_assessed_v1", text_id="deferred_slot") for slot in DEFERRED_SLOTS]
    note["asof_precision"] = dict(ASOF_PRECISION)
    rows = [{"modality": row, "family": MODALITY_FAMILY[row], "s09_state": states[row][0], "unmet": states[row][1]} for row in MODALITY_ROWS]
    note["rows"] = rows
    if s09.decision == "no_modality_fit":  # a finding of the table: six states, no evidence, no query
        note.update(
            screen_state="NOT_OFFERED", text_id="not_offered", text=TEXTS["not_offered"], documents=[], pins=pins,
            fixed=["not_offered", "genome_editing_not_assessed", "ending"], evidence_rows=register.sorted_rows(),
        )  # fmt: skip
        return Note.model_validate(note)
    ceiling = request.egress_ceiling
    keys = EGRESS_CEILINGS[ceiling]
    fixture = _fetch(request, target, precedent_source, keys)
    labels = target.person_labels or {}
    ladder = build_ladder(fixture, request.asof, labels, keys)
    note["egress_ceiling"] = ceiling
    note["outbound_queries"] = _queries(target, keys)
    note["precedent_sources"] = ladder["sources"]
    note["unattributed"], note["excluded"], note["linked_pairs"], note["classified"] = (
        ladder["unattributed"],
        ladder["excluded"],
        ladder["linked_pairs"],
        ladder["classified"],
    )
    pointers, table_rows, hidden = document_pointers(target.documents, request.asof, regulatory_table)
    note["documents"] = [dump(pointer) for pointer in pointers]
    note["unverified"] = sorted(set(note["unverified"]) | set(hidden))
    gaps: list[dict[str, Any]] = []
    if target.gene_facts is None:
        gaps.append(_gap("gene_facts", "not_run", ["search_another_source"]))
    if ceiling == "E1":
        gaps.append(_gap("disease_key", OFF_BY_CEILING, ["search_another_source"]))
    elif not keys:
        gaps.append(_gap("pubmed", OFF_BY_CEILING, ["search_another_source"]))
    for row in rows:
        name, state = row["modality"], row["s09_state"]
        entry = ladder["rows"][name]
        if state in CANDIDATE_STATES:
            row["evidence"] = _candidate_evidence(name, row["family"], target, ladder, fixture, request, register, gaps)
        elif entry["literature"] or entry["individual_patient"] or sum(entry["registered"].values()):
            row["relation_to_s09"] = "inconsistent"
            row["flag"] = {"text_id": "conflict_flag", "text": TEXTS["conflict_flag"], "record_ids": ladder["record_ids"][name]}
    if pointers and regulatory_table is not None:
        for pointer, table_row in zip(pointers, table_rows):
            register.add(
                f"document:{pointer.reg_id}", "regulatory_pointer", "S15 regulatory table", regulatory_table.table_version, table_row.recorded_at, "exact", "ok"
            )
        if regulatory_table.pin is not None:
            pins.append(regulatory_table.pin)
    if keys and fixture.pubmed.pin is not None:
        pins.append(fixture.pubmed.pin)
    if fixture.registry.pin is not None and ladder["sources"]["registry"] == "ok":
        pins.append(fixture.registry.pin)
    unique_gaps: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()
    for gap in gaps:
        key = (gap["item"], gap["state"])
        if key not in seen:
            seen.add(key)
            unique_gaps.append(gap)
    note["gaps"] = unique_gaps
    note["pins"] = sorted(set(pins))
    note["screen_state"] = "NOTE_WITH_GAPS" if unique_gaps else "NOTE_ISSUED"
    note["fixed"] = ["genome_editing_not_assessed", "handoff", "ending"]
    note["handoff"] = TEXTS["handoff"]
    note["evidence_rows"] = register.sorted_rows()
    return Note.model_validate(note)


def run(request: S18Request, *, precedent_source: Optional[PrecedentSource] = None, regulatory_table: Optional[RegulatoryTable] = None) -> RunResult:
    """One note per target, in request order, and one metadata-only audit event per refusal.

    Per target: check the S09 object against the digest the run recorded (REFUSED, S18-REFUSE-ADMISSION, plus a `scope_guard.deny` event), build the
    note, then lint every string it emits (a hit gives REFUSED, S18-REFUSE-FORBIDDEN, plus a `lint.refuse` event and nothing else from the note).
    """
    notes: list[Note] = []
    events: list[AuditEvent] = []
    for target in request.targets:
        problem = binding_problem(request, target)
        if problem is not None:
            events.append(AuditEvent(action="scope_guard.deny", stage="S18", rule_id=problem, target_id=target.target_id))
            notes.append(refusal_note(request, target.target_id, "S18-REFUSE-ADMISSION", problem))
            continue
        note = build_note(request, target, precedent_source=precedent_source, regulatory_table=regulatory_table)
        hits = lint_obj(dump(note))
        if hits:
            events.append(AuditEvent(action="lint.refuse", stage="S18", rule_id=hits[0][1], target_id=target.target_id))
            notes.append(refusal_note(request, target.target_id, "S18-REFUSE-FORBIDDEN", hits[0][1]))
            continue
        notes.append(note)
    return RunResult(notes=notes, audit_events=events)


__all__ = ["binding_problem", "build_note", "dump", "note_digest", "refusal_note", "run"]
