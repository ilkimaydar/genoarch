"""Assembling the report (S17 sections 4 and 5): no clock, no network, no language model, no random value.

Text comes from fixed statements, stage messages passed through verbatim and templates filled by rule. The report never abstains: it carries every upstream
abstention and limit, and it refuses (`ReportRefused`) rather than emit a report that would hide a limit, print an unvalidated name, show a classification no
person recorded, cite evidence that does not resolve, or read as a clinical report. The same input always gives the same bytes.
"""

from __future__ import annotations

from typing import Any, Mapping, Optional, Sequence

from pydantic import ValidationError

from .compose import compose_verdict, s06_view, s07_view, top_hypothesis, verdict_message
from .constants import (
    ASSEMBLER_NAME,
    ASSEMBLER_VERSION,
    FIXED,
    PROFILES,
    REQUIRED_FIXED,
    RULE_ID,
    RUO_NOTICE,
    SECTION_ORDER,
)
from .coverage import coverage_map, gene_coverage, modality_rows, printable_nomenclature
from .errors import Refusal, ReportRefused, refusal
from .inputs import check_inputs, error_pointers, parse_date, parse_views, stage_map, validate_input
from .ledger import adapter_entries, walk
from .model import Report
from .provenance import ProvenanceIndex, evidence_sort_key
from .signoff import evidence_hash, signoff_states
from .templates import TEMPLATE_VERSION, TemplateError, TemplateSet, get_template_set
from .trace import body_of, build_trace, stage_evidence, wrap_evidence
from .verify import check_report, content_hash

AUTHOR_ONLY_ITEMS = ["study design and participants", "ethics and consent statement", "funding and conflicts", "AI-use declaration", "conclusions"]
PHENOPACKET_STATUS = {"candidate": "CANDIDATE", "rejected": "REJECTED", "unknown": "UNKNOWN_STATUS", "contributory": "CONTRIBUTORY", "causative": "CAUSATIVE"}


def measured(value: Any, unit: str, prov: Sequence[str], label: str = "reported_by_source") -> dict[str, Any]:
    """A `Measured` value: the number, its unit, the sorted evidence ids it cites and what kind of number it is."""
    return {"value": value, "unit": unit, "prov": sorted(set(prov), key=evidence_sort_key), "label": label}


def _calibration_label(guarantee: Any, withheld_because: Optional[str] = None) -> str:
    """The label of the top posterior. A gate withheld for `calibration_void` means the certificate no longer matches the run's pins (S05 sections 5 and 7,
    fail closed), so the number is `uncalibrated` even where the stage's risk ledger still names a guarantee (VER14-F08)."""
    if withheld_because == "calibration_void":
        return "uncalibrated"
    return {"marginal": "calibrated_marginal", "stratum": "calibrated_stratum"}.get(str(guarantee), "reported_by_source")


def assemble_or_refuse(
    raw: Any,
    *,
    provenance_log: Optional[Sequence[Mapping[str, Any]]] = None,
    template_version: str = TEMPLATE_VERSION,
    card_refs: Sequence[Mapping[str, str]] = (),
    card_gaps: Sequence[Mapping[str, str]] = (),
) -> tuple[Optional[Report], list[Refusal]]:
    """Assemble a report from a parsed input (a dictionary or an `S17Input`). Returns (report, []) or (None, refusals).

    `provenance_log` (optional) is a list of events of a hash-chained log; when given, every event id the stages list must be an event of that verified log.
    `card_refs` lists the method cards (17e) the report appendix carries, as `{"card_id", "card_sha256"}` records (see `cards.card_refs`).
    `card_gaps` lists stages whose card was not built, as `{"stage", "message"}` records (see `cards.card_gaps`); each becomes a `card_incomplete` limit.
    """
    inp, refs = validate_input(raw)
    if inp is None:
        return None, refs
    refs = check_inputs(inp, raw if isinstance(raw, Mapping) else None)
    if refs:
        return None, refs
    try:
        templates = get_template_set(template_version)
    except TemplateError:
        return None, [refusal("TEMPLATE", "the template set version is not released.", "methods/template_set")]
    by = stage_map(inp)
    views, refs = parse_views(by)
    assert views is not None  # check_inputs already parsed the views
    try:
        index = ProvenanceIndex.from_input(inp) if provenance_log is None else ProvenanceIndex.from_chain(inp, provenance_log)
    except ReportRefused as error:
        return None, list(error.refusals)
    comp = compose_verdict(views)
    cov = coverage_map(inp)
    s04_pins = by["S04"].pins
    states, log, refs = signoff_states(inp, views.s04.variants, s04_pins, cov)
    if refs:
        return None, refs

    ledger = list(adapter_entries(views, templates).values())
    own: list[dict[str, Any]] = []

    def own_add(kind: str, code: str, message: str, pointer: str, resolves: Optional[str] = None, subject: Optional[str] = None) -> None:
        own.append({"stage": "S17", "kind": kind, "code": code, "message": message, "resolves_with": resolves, "source_pointer": pointer, "subject": subject})

    guarantee = by["S05"].risk_ledger.get("guarantee")
    withheld_because = views.s05.gate.withheld_because if views.s05.gate is not None else None
    top = top_hypothesis(views)
    hypotheses = []
    for hyp in sorted(views.s05.hypotheses, key=lambda h: h.rank):
        label = _calibration_label(guarantee, withheld_because) if top is not None and hyp.rank == top.rank else "reported_by_source"
        hypotheses.append(
            {
                "rank": hyp.rank,
                "disease_id": hyp.disease_id,
                "gene_symbol": hyp.gene_symbol,
                "variants": list(hyp.variants),
                "posterior": measured(hyp.posterior, "probability", hyp.evidence_ids or stage_evidence(by["S05"]), label),
                "s06": s06_view(views, hyp.gene_symbol),
                "s07": s07_view(views, hyp.rank),
            }
        )
    variant_rows, n_live, n_stale, n_none = [], 0, 0, 0
    for variant in views.s04.variants:
        printed, status = printable_nomenclature(variant, inp.hgvs_checks)
        if status != "validated":
            own_add(
                "limit",
                "hgvs_unvalidated",
                templates.render("limit.hgvs_unvalidated", variant=variant.id),
                f"S17/variants/{variant.id}/nomenclature",
                "hgvs_validation",
                variant.id,
            )
        state = states[variant.id]
        statement = FIXED["signoff_note"]
        if state["state"] == "live":
            record = state["record"]
            n_live += 1
            review = {
                "state": "live",
                "decision": record.decision,
                "acmg_class": record.acmg_class,
                "reason_code": record.reason_code,
                "reviewer_display": record.reviewer.display_name,
                "decided_at": record.decided_at,
                "signoff_id": record.signoff_id,
                "statement": statement,
            }
        else:
            review = {"state": state["state"], "statement": statement}
            pointer = f"S17/signoffs/{state['record'].signoff_id}" if "record" in state else f"S17/variants/{variant.id}/investigator_review"
            if state["state"] == "stale":
                n_stale += 1
                own_add("limit", "stale_signoff", templates.render("limit.stale_signoff", variant=variant.id), pointer, "investigator_review", variant.id)
            elif state["state"] == "needs_second_review":
                n_none += 1
                own_add(
                    "limit",
                    "needs_second_review",
                    templates.render("limit.needs_second_review", variant=variant.id),
                    pointer,
                    "investigator_review",
                    variant.id,
                )
            else:
                n_none += 1
                own_add("limit", "no_review", templates.render("limit.no_review", variant=variant.id), pointer, "investigator_review", variant.id)
        variant_rows.append(
            {
                "variant_id": variant.id,
                "gene": variant.gene,
                "coordinates": variant.id,
                "nomenclature": {"printed": printed, "status": status},
                "platform_assessment": {
                    "label": templates.get("review.platform_label"),
                    "points_tier": variant.call.tier,
                    "call_status": variant.call.status,
                    "points_total": measured(variant.points.total, "points", stage_evidence(by["S04"]), "derived"),
                },
                "investigator_review": review,
                "evidence_sha256": evidence_hash(variant, s04_pins, cov.get(variant.gene), inp.hgvs_checks),
            }
        )
    genes = gene_coverage(sorted(views.s05.hypotheses, key=lambda h: h.rank), cov, templates)
    for entry in genes:
        if entry["state"] != "assessed_adequately":
            own_add(
                "limit",
                entry["state"],
                templates.render("limit.coverage_state", gene=entry["gene"], state=entry["state"]),
                f"S17/coverage/{entry['gene']}",
                "coverage_report",
                entry["gene"],
            )
    modalities = modality_rows(by)
    for row in modalities:
        if row["state"] == "not_assessed":
            own_add(
                "limit",
                "not_assessed",
                templates.render("limit.modality_not_assessed", modality=row["modality"]),
                f"S17/modalities/{row['modality']}",
                None,
                row["modality"],
            )
    for gap in sorted(card_gaps, key=lambda g: g["stage"]):
        own_add("limit", "card_incomplete", gap["message"], f"S17/method_cards/{gap['stage']}", "method_card", gap["stage"])
    if comp.status != "answered" or comp.downgraded_by:
        own_add("limit", "answer_withheld", templates.get("limit.answer_withheld"), "S17/verdict")
    if views.s08.cascade_status == "ANSWERED" and comp.status != "answered":
        own_add("limit", "s08_reads_s05_only", templates.get("limit.s08_reads_s05_only"), "S17/verdict")
    ledger += own

    fixed_ids = list(REQUIRED_FIXED) + (["fewer3"] if len(hypotheses) < 3 else [])
    resolving = [wrap_evidence(x, "S05", by["S05"]) for x in views.s05.next_evidence] + [wrap_evidence(x, "S07", by["S07"]) for x in views.s07.next_evidence]
    if not cov:
        resolving.append({"kind": "coverage_report", "source": "S17", "detail": templates.get("evidence.coverage_report"), "gain": None})
    if n_none or n_stale:
        resolving.append(
            {
                "kind": "investigator_review",
                "source": "S17",
                "detail": templates.render("evidence.investigator_review", n_none=n_none, n_stale=n_stale),
                "gain": None,
            }
        )
    unverified = _unverified(by, inp, cov, templates)
    asof = parse_date(inp.knowledge_asof)
    assert asof is not None
    down = {"stage": comp.downgraded_by[0], "label": comp.downgraded_by[1]} if comp.downgraded_by else None
    report: dict[str, Any] = {
        "header": {
            "ruo_notice": RUO_NOTICE,
            "report_kind": "research_findings_report",
            "fixed": [{"id": k, "text": FIXED[k]} for k in fixed_ids],
            "case_id": inp.case_id,
            "run_id": inp.run_id,
            "knowledge_asof": inp.knowledge_asof,
            "assembled_at": inp.assembled_at,
            "assembler_version": ASSEMBLER_VERSION,
            "layout": list(SECTION_ORDER),
            "content_sha256": "sha256:" + "0" * 64,
        },
        "verdict": {
            "status": comp.status,
            "answer_withheld": comp.answer_withheld,
            "rule": RULE_ID,
            "message": verdict_message(views, comp, templates),
            "downgraded_by": down,
            "supports": [{"stage": s, "label": label} for s, label in comp.supports],
            "caveats": [{"stage": s, "label": label} for s, label in comp.caveats],
            "carry_forward": list(comp.carry_forward),
            "s08_routing_status": views.s08.cascade_status,
            "composed_guarantee": "none_claimed",
            "resolving_evidence": resolving,
        },
        "hypotheses": hypotheses,
        "variants": variant_rows,
        "investigator_review_summary": {"n_total": len(variant_rows), "n_reviewed": n_live, "n_stale": n_stale, "n_not_reviewed": n_none},
        "signoff_log": log,
        "coverage": {"genes": genes, "modalities": modalities, "default_state": "coverage_unknown"},
        "secondary_findings": {"policy": inp.config.secondary_findings, "list_version": None, "statement": FIXED["secondary_not_sought"]},
        "cascade": {
            "stage_ledger": [
                {
                    "stage": stage,
                    "guarantee": by[stage].risk_ledger.get("guarantee"),
                    "stratum": by[stage].risk_ledger.get("stratum"),
                    "n_cal": by[stage].risk_ledger.get("n_cal"),
                }
                for stage in PROFILES[inp.profile]
            ],
            "end_to_end_guarantee": "none_claimed",
        },
        "abstention_ledger": ledger,
        "unverified_register": unverified,
        "methods": _methods(by, inp, templates, card_refs),
        "pins": [
            {
                "pin_id": p.pin_id,
                "resource": p.resource,
                "version_label": p.version_label,
                "published_at": p.published_at,
                "age_days_at_asof": measured((asof - parse_date(p.published_at)).days, "days", [f"pin:{p.pin_id}"], "derived"),  # type: ignore[operator]
                "licence_class": p.licence_class,
                "attribution": p.attribution_req,
            }
            for p in sorted(inp.pins, key=lambda x: x.pin_id)
        ],
        "exports": _exports(inp, variant_rows, n_live),
        "trace": {"claims": [], "evidence_index": []},
    }
    typed, refs = _validate(report)
    if typed is None:
        return None, refs
    normalised = typed.model_dump(mode="json")
    own_index = index.with_own_ledger(len(own))
    normalised["trace"] = build_trace(body_of(normalised), views, own_index).model_dump(mode="json")
    normalised["header"]["content_sha256"] = content_hash(normalised)
    typed, refs = _validate(normalised)
    if typed is None:
        return None, refs
    dumped = typed.model_dump(mode="json")
    problems = check_report(dumped, inp, views, own_index, templates)
    if problems:
        return None, problems
    return typed, []


def _validate(report: Mapping[str, Any]) -> tuple[Optional[Report], list[Refusal]]:
    try:
        return Report.model_validate(report), []
    except ValidationError as error:
        return None, [refusal("INPUT", f"the assembled report does not fit the typed contract (field {p}).", p) for p in error_pointers(error)[:20]]


def build_report(raw: Any, **options: Any) -> Report:
    """Assemble a report or raise `ReportRefused` (its `refusals` list every reason)."""
    report, refusals = assemble_or_refuse(raw, **options)
    if report is None:
        raise ReportRefused(refusals)
    return report


def _methods(by: Mapping[str, Any], inp: Any, templates: TemplateSet, card_refs: Sequence[Mapping[str, str]]) -> dict[str, Any]:
    validators = sorted({(c.validator.name, c.validator.version, c.validator.run_on) for c in inp.hgvs_checks})
    return {
        "stages": [{"stage": s, "status": by[s].status, "model_version": by[s].model_version} for s in PROFILES[inp.profile]],
        "assembler": f"{ASSEMBLER_NAME} {ASSEMBLER_VERSION}",
        "rule": RULE_ID,
        "author_only_items": list(AUTHOR_ONLY_ITEMS),
        "validators": [{"name": n, "version": v, "run_on": d} for n, v, d in validators],
        "template_set": templates.describe(),
        "method_cards": [{"card_id": c["card_id"], "card_sha256": c["card_sha256"]} for c in sorted(card_refs, key=lambda c: c["card_id"])],
    }


def _exports(inp: Any, variant_rows: Sequence[Mapping[str, Any]], n_live: int) -> dict[str, Any]:
    """The Phenopacket fragment (S17 section 4.4): status from a live decision else UNKNOWN_STATUS, class NOT_PROVIDED unless live, actionability always
    UNKNOWN_ACTIONABILITY, progress never SOLVED, no disease asserted."""
    items = []
    for row in variant_rows:
        review = row["investigator_review"]
        live = review["state"] == "live"
        items.append(
            {
                "subjectOrBiosampleId": inp.case_id,
                "interpretationStatus": PHENOPACKET_STATUS[review["decision"]] if live else "UNKNOWN_STATUS",
                "variantInterpretation": {
                    "acmgPathogenicityClassification": (review["acmg_class"] if live else "not_provided").upper(),
                    "therapeuticActionability": "UNKNOWN_ACTIONABILITY",
                    "variationDescriptor": {"id": row["variant_id"]},
                },
            }
        )
    return {"phenopacket_interpretations": items, "progressStatus": "IN_PROGRESS" if n_live else "UNKNOWN_PROGRESS"}


def _unverified(by: Mapping[str, Any], inp: Any, cov: Mapping[str, Any], templates: TemplateSet) -> list[dict[str, str]]:
    out: list[dict[str, str]] = []
    for stage, env in by.items():
        for pointer, node in walk(env.model_dump(mode="json")):
            if isinstance(node, str) and "UNVERIFIED" in node:
                out.append({"pointer": f"{stage}{pointer}", "reason": templates.get("unverified.stage_flag")})
            if isinstance(node, dict) and node.get("verified") is False:
                out.append({"pointer": f"{stage}{pointer}", "reason": templates.get("unverified.verified_false")})
    if any(c.validator.name.startswith("SYNTHETIC") for c in inp.hgvs_checks):
        out.append({"pointer": "S17/hgvs_checks", "reason": templates.get("unverified.synthetic_validator")})
    if not cov:
        out.append({"pointer": "S17/coverage", "reason": templates.get("unverified.no_coverage_source")})
    out.append({"pointer": "S07/payload/candidates", "reason": templates.get("unverified.s07_rank_link")})
    return out
