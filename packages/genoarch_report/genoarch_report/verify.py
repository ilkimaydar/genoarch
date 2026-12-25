"""Report-level checks: the lint of the S17 reference assembler, plus the traceability, template and hash checks of this package.

`check_report` runs on a freshly assembled report and on a stored one (`verify_report`): the assembler's own output must pass the same checks a
reader would run.
Each failure is a refusal with a code of S17 section 5 (`RUO`, `FORBIDDEN`, `LEDGER`, `PROVENANCE`, `LABEL`, `LICENCE`, `HYPOTHESES`, `SIGNOFF`, `STALE`,
`NEGATIVE`, `HGVS`, `VERDICT`) or one of this package's two additions (`TEMPLATE`, `HASH`).
"""

from __future__ import annotations

from typing import Any, Mapping, Optional, Sequence

from pydantic import ValidationError

from .compose import compose_verdict
from .constants import FIXED, FORBIDDEN_HEADINGS, OWN_STAGE, REQUIRED_FIXED, RUO_NOTICE, SECTION_ORDER
from .coverage import negative_statement
from .errors import Refusal, refusal
from .hashing import sha_obj
from .inputs import Views, check_inputs, error_pointers, parse_views, stage_map, validate_input
from .ledger import adapter_entries, blind_pointers, ledger_agrees, walk
from .lint import hgvs_strings, is_forbidden_key, scan_text
from .model import Report
from .provenance import ProvenanceIndex
from .templates import TemplateError, TemplateSet, get_template_set
from .trace import body_of, check_traceability


def content_hash(report: Mapping[str, Any]) -> str:
    """The hash of the report content: everything, with the header's own hash and the assembly time left out (S17 section 4.1)."""
    body = dict(report)
    body["header"] = {k: v for k, v in report["header"].items() if k not in ("content_sha256", "assembled_at")}
    return sha_obj(body)


def _template_set_of(report: Mapping[str, Any]) -> tuple[Optional[TemplateSet], list[Refusal]]:
    record = (report.get("methods") or {}).get("template_set") or {}
    try:
        templates = get_template_set(str(record.get("version")))
    except TemplateError:
        return None, [refusal("TEMPLATE", "the report names a template set version that is not released.", "methods/template_set")]
    if record != templates.describe():
        return None, [refusal("TEMPLATE", "the template set recorded in the report differs from the released set of that version.", "methods/template_set")]
    return templates, []


def check_report(report: Mapping[str, Any], inp: Any, views: Views, index: ProvenanceIndex, templates: Optional[TemplateSet] = None) -> list[Refusal]:
    """All report-level checks. `report` is the plain dictionary form; `inp` is the validated `S17Input`."""
    out: list[Refusal] = []
    header = report["header"]
    if header.get("ruo_notice") != RUO_NOTICE:
        out.append(refusal("RUO", "the research-use-only notice is missing or altered. Nothing was exported."))
    for item in header.get("fixed", []):
        if FIXED.get(item["id"]) != item["text"]:
            out.append(refusal("RUO", f"fixed statement '{item['id']}' is altered. Nothing was exported.", "header/fixed"))
    if not set(REQUIRED_FIXED) <= {item["id"] for item in header.get("fixed", [])}:
        out.append(refusal("RUO", "a required fixed statement is missing. Nothing was exported.", "header/fixed"))
    if tuple(header.get("layout", ())) != SECTION_ORDER or any(t.lower() in FORBIDDEN_HEADINGS for t in header.get("layout", ())):
        out.append(refusal("FORBIDDEN", "section titles or order differ from the allowed list.", "header/layout"))
    own_templates, template_refusals = _template_set_of(report)
    out.extend(template_refusals)
    templates = templates or own_templates or get_template_set()
    out.extend(_check_ledger(report, views, templates))
    body = body_of(report)
    out.extend(check_traceability(body, report["trace"], views, index))
    out.extend(_check_wording(report, body, inp))
    out.extend(_check_coverage_statements(report, templates))
    out.extend(_check_review_display(report))
    out.extend(_check_verdict(report, views, header))
    if report["header"].get("content_sha256") != content_hash(report):
        out.append(refusal("HASH", "the content hash does not match the report content.", "header/content_sha256"))
    return out


def _check_ledger(report: Mapping[str, Any], views: Views, templates: TemplateSet) -> list[Refusal]:
    out: list[Refusal] = []
    adapter = adapter_entries(views, templates)
    blind = blind_pointers(views.by)
    entries = report["abstention_ledger"]
    listed = {e["source_pointer"] for e in entries if e["stage"] != "S17"}
    missing, extra = ledger_agrees(adapter, blind, listed)
    if missing or extra:
        first = (missing or extra)[0]
        out.append(
            refusal(
                "LEDGER",
                f"{len(missing)} upstream abstentions or limits are not listed in the abstention ledger and {len(extra)} ledger entries have no "
                "upstream source "
                f"(first: {first}). Nothing may be left out or invented.",
                first,
            )
        )
    own = [e["code"] for e in entries if e["stage"] == "S17"]
    cov_codes = ("coverage_unknown", "assessed_with_gaps", "not_assessed")
    n_mod = sum(1 for m in report["coverage"]["modalities"] if m["state"] == "not_assessed")
    n_cov = sum(1 for g in report["coverage"]["genes"] if g["state"] != "assessed_adequately")
    n_rev = sum(1 for v in report["variants"] if v["investigator_review"]["state"] != "live")
    n_hg = sum(1 for v in report["variants"] if v["nomenclature"]["status"] != "validated")
    got = (
        sum(own.count(c) for c in cov_codes) - n_mod,
        n_mod,
        sum(own.count(c) for c in ("no_review", "stale_signoff", "needs_second_review")),
        own.count("hgvs_unvalidated"),
    )
    if got != (n_cov, n_mod, n_rev, n_hg):
        out.append(
            refusal(
                "LEDGER",
                f"the ledger lists {got[0]} coverage limits, {got[1]} untested modalities, {got[2]} review gaps and {got[3]} unvalidated names; the "
                "report shows "
                f"{n_cov}, {n_mod}, {n_rev} and {n_hg}. Nothing may be left out or invented.",
                "abstention_ledger",
            )
        )
    return out


def _check_wording(report: Mapping[str, Any], body: Mapping[str, Any], inp: Any) -> list[Refusal]:
    out: list[Refusal] = []
    printed = {s for v in report["variants"] for s in v["nomenclature"]["printed"]}
    valid_inputs = {c.input for c in inp.hgvs_checks if c.status == "valid"}
    for v in report["variants"]:
        if not set(v["nomenclature"]["printed"]) <= valid_inputs:
            out.append(
                refusal(
                    "HGVS",
                    f"the nomenclature string at variants/{v['variant_id']} has no passing validation record. Print coordinates or run the validator.",
                    f"variants/{v['variant_id']}/nomenclature",
                )
            )
    for pointer, node in walk(dict(body)):
        key = pointer.rsplit("/", 1)[-1]
        if is_forbidden_key(key):
            out.append(
                refusal(
                    "FORBIDDEN",
                    f"content at {pointer} breaks the no-recommendation rule (key {key}). This report states no efficacy, dosing, eligibility or "
                    "treatment recommendation.",
                    pointer,
                )
            )
        if not isinstance(node, str):
            continue
        for found in hgvs_strings(node):
            if found not in printed:
                out.append(
                    refusal("HGVS", f"the nomenclature string at {pointer} has no passing validation record. Print coordinates or run the validator.", pointer)
                )
        for hit in scan_text(node):
            if hit.kind == "negative":
                out.append(
                    refusal(
                        "NEGATIVE",
                        f"the statement at {pointer} says nothing was found without stating its coverage state, or reads as an exclusion ({hit.rule}).",
                        pointer,
                    )
                )
            else:
                out.append(
                    refusal(
                        "FORBIDDEN",
                        f"content at {pointer} breaks the no-recommendation rule ({hit.rule}). This report states no efficacy, dosing, eligibility or "
                        "treatment recommendation.",
                        pointer,
                    )
                )
    return out


def _check_coverage_statements(report: Mapping[str, Any], templates: TemplateSet) -> list[Refusal]:
    out: list[Refusal] = []
    for gene in report["coverage"]["genes"]:
        statement = gene.get("statement")
        if statement is None:
            continue
        if gene["state"] not in ("assessed_adequately", "assessed_with_gaps", "not_assessed", "coverage_unknown"):
            out.append(refusal("NEGATIVE", f"the statement for {gene['gene']} has no valid coverage state.", f"coverage/{gene['gene']}"))
        elif statement != negative_statement(templates, gene["state"], gene["gene"], gene["ref"], gene["detail"]):
            out.append(
                refusal("NEGATIVE", f"the statement for {gene['gene']} does not follow the template for its coverage state.", f"coverage/{gene['gene']}")
            )
    return out


def _check_review_display(report: Mapping[str, Any]) -> list[Refusal]:
    out: list[Refusal] = []
    live = {row["subject"]["id"] for row in report["signoff_log"] if row["state"] == "live"}
    stale = {row["subject"]["id"] for row in report["signoff_log"] if row["state"] == "stale"}
    for variant in report["variants"]:
        review = variant["investigator_review"]
        if review.get("acmg_class") is not None or review.get("decision") is not None:
            if variant["variant_id"] not in live or review["state"] != "live":
                if variant["variant_id"] in stale:
                    out.append(
                        refusal(
                            "STALE",
                            f"the sign-off at variants/{variant['variant_id']} was recorded on evidence that has since changed. Show it as stale or "
                            "have the reviewer decide again.",
                            f"variants/{variant['variant_id']}",
                        )
                    )
                else:
                    out.append(
                        refusal(
                            "SIGNOFF",
                            f"the variant at variants/{variant['variant_id']} carries an investigator classification without a live sign-off record. "
                            "Only a named person can record a classification.",
                            f"variants/{variant['variant_id']}",
                        )
                    )
    return out


def _check_verdict(report: Mapping[str, Any], views: Views, header: Mapping[str, Any]) -> list[Refusal]:
    out: list[Refusal] = []
    comp = compose_verdict(views)
    verdict = report["verdict"]
    down = {"stage": comp.downgraded_by[0], "label": comp.downgraded_by[1]} if comp.downgraded_by else None
    if verdict["status"] != comp.status or verdict["downgraded_by"] != down:
        out.append(
            refusal(
                "VERDICT",
                f"the verdict does not follow the composition rule from the stage envelopes (report says {verdict['status']}, rule gives {comp.status}).",
                "verdict",
            )
        )
    if verdict["composed_guarantee"] != "none_claimed" or report["cascade"]["end_to_end_guarantee"] != "none_claimed":
        out.append(refusal("VERDICT", "the verdict claims a composed guarantee. None is claimed.", "verdict"))
    if len(report["hypotheses"]) < 3 and "fewer3" not in {item["id"] for item in header.get("fixed", [])}:
        out.append(refusal("HYPOTHESES", "fewer than three hypotheses are listed and the required statement is missing.", "hypotheses"))
    return out


def _contract_refusal(pointer: str) -> Refusal:
    """A stored report that does not fit the typed contract: inside the verdict it is a `VERDICT` refusal (a changed status vocabulary, a composed guarantee),
    anywhere else `INPUT`."""
    if pointer.startswith("/verdict"):
        return refusal("VERDICT", f"the verdict does not fit the typed contract (field {pointer}).", pointer)
    return refusal("INPUT", f"the report does not fit the typed contract (field {pointer}).", pointer)


def verify_report(report: Any, raw_input: Any, *, provenance_log: Optional[Sequence[Mapping[str, Any]]] = None) -> list[Refusal]:
    """Check a stored report against the input it was built from. Returns the refusals; an empty list means it passes every check."""
    inp, problems = validate_input(raw_input)
    if inp is None:
        return problems
    problems = check_inputs(inp, raw_input if isinstance(raw_input, Mapping) else None)
    if problems:
        return problems
    if not isinstance(report, Mapping):
        return [refusal("INPUT", "the report is not a JSON object.")]
    report = {key: value for key, value in report.items() if not str(key).startswith("_")}  # `_label` and other underscore keys are notes, not data
    try:
        typed = Report.model_validate(report)
    except ValidationError as error:
        extra = [e for e in error.errors() if e["type"] == "extra_forbidden"]
        if extra:
            return [
                refusal("FORBIDDEN", "content breaks the typed contract: a field that the contract does not have.", "/" + "/".join(str(p) for p in e["loc"]))
                for e in extra[:20]
            ]
        return [_contract_refusal(ptr) for ptr in error_pointers(error)[:20]]
    views, problems = parse_views(stage_map(inp))
    if views is None:
        return problems
    dumped = typed.model_dump(mode="json")
    index = ProvenanceIndex.from_input(inp)
    if provenance_log is not None:
        index = ProvenanceIndex.from_chain(inp, provenance_log)
    own = sum(1 for e in dumped["abstention_ledger"] if e["stage"] == "S17")
    problems = check_report(dumped, inp, views, index.with_own_ledger(own))
    return problems or _rebuild_check(dumped, raw_input, provenance_log)


def _rebuild_check(stored: Mapping[str, Any], raw_input: Any, provenance_log: Optional[Sequence[Mapping[str, Any]]]) -> list[Refusal]:
    """A stored report that passes every structural check must also be the report this input produces: the assembler is run again (same template set, same
    method cards and gaps) and the content hashes are compared. The assembly time is not part of the hash."""
    from .assemble import assemble_or_refuse  # local import: assemble imports this module

    methods = stored["methods"]
    gaps = [
        {"stage": e["subject"] or "", "message": e["message"]}
        for e in stored["abstention_ledger"]
        if e["stage"] == OWN_STAGE and e["code"] == "card_incomplete"
    ]
    rebuilt, problems = assemble_or_refuse(
        raw_input, provenance_log=provenance_log, template_version=methods["template_set"]["version"], card_refs=methods["method_cards"], card_gaps=gaps
    )
    if rebuilt is None:
        return problems
    if rebuilt.header.content_sha256 != stored["header"]["content_sha256"]:
        return [refusal("HASH", "the report is not the report this input produces: the content hash of a fresh assembly differs.", "header/content_sha256")]
    return []
