"""Claim-to-evidence traceability: every claim of the report resolves to an evidence id and a provenance record, or the build fails.

A claim is a number, a hypothesis, a platform assessment, a validated name, a live investigator review, a negative coverage statement or the verdict. Its
evidence ids are `prov_event:<n>`, `pin:<n>` or `ledger:S<nn>` (S17 section 2, `Measured.prov`). `derive_claims` computes the claim register from the report
body alone plus the stage records; the report stores it as `trace`, and `check_traceability` recomputes it, so a claim that was dropped, invented or re-pointed
is caught. An id that resolves to nothing, a claim with no id, a bare number outside a `Measured` value, a calibrated label on a stage that reports no
calibration, and a cited pin of licence class D or U each refuse the report (`PROVENANCE`, `LABEL`, `LICENCE`).
"""

from __future__ import annotations

from typing import Any, Iterable, Mapping, Optional

from .constants import CALIBRATING_GUARANTEES, STRUCT_KEYS, WITHHELD_LICENCE_CLASSES
from .errors import Refusal, refusal
from .inputs import Views
from .ledger import walk
from .model import Claim, Envelope, EvidenceRecord, Trace
from .provenance import ProvenanceIndex, evidence_sort_key

MEASURED_KEYS = frozenset({"value", "unit", "prov", "label"})
NUMBER_UNITS = {"gain": "as_reported", "power_model": "probability", "eig_bits": "bits"}


def is_measured(node: Any) -> bool:
    """True for a dictionary that has exactly the four fields of a `Measured` value; one with more fields is not a Measured value, so its numbers are bare."""
    return isinstance(node, dict) and set(node) == MEASURED_KEYS


def stage_evidence(env: Envelope) -> list[str]:
    """The evidence ids of one stage record: its provenance events, or its risk ledger when it listed none (the reference's `pe`)."""
    return [f"prov_event:{n}" for n in env.prov_events] or [f"ledger:{env.stage}"]


def body_of(report: Mapping[str, Any]) -> dict[str, Any]:
    """The part of a report that claims and numbers are drawn from: everything except the header, the export fragment and the trace itself."""
    return {k: v for k, v in report.items() if k not in ("header", "exports", "trace")}


def derive_claims(body: Mapping[str, Any], views: Views) -> list[tuple[str, str, list[str]]]:
    """(pointer, kind, evidence ids) for every claim of the report body, in pointer order."""
    out: dict[tuple[str, str], list[str]] = {}

    def add(pointer: str, kind: str, ids: Iterable[str]) -> None:
        out[(pointer, kind)] = sorted(set(ids), key=evidence_sort_key)

    for pointer, node in walk(dict(body)):
        if is_measured(node):
            add(pointer, "number", node["prov"])
    for i, hyp in enumerate(body["hypotheses"]):
        add(f"/hypotheses/{i}", "hypothesis", hyp["posterior"]["prov"])
    s04_ids = stage_evidence(views.by["S04"])
    for i, variant in enumerate(body["variants"]):
        add(f"/variants/{i}/platform_assessment", "assessment", variant["platform_assessment"]["points_total"]["prov"])
        if variant["nomenclature"]["status"] == "validated":
            add(f"/variants/{i}/nomenclature", "nomenclature", s04_ids)
        if variant["investigator_review"]["state"] == "live":
            add(f"/variants/{i}/investigator_review", "review", s04_ids)
    cover_ids = stage_evidence(views.by["S02"]) + s04_ids
    for i, gene in enumerate(body["coverage"]["genes"]):
        if gene.get("statement") is not None:
            add(f"/coverage/genes/{i}", "coverage", cover_ids + ([] if gene["state"] == "assessed_adequately" else ["ledger:S17"]))
    verdict = body["verdict"]
    cited = ["ledger:S05"] + stage_evidence(views.by["S05"])
    if verdict["downgraded_by"]:
        cited += stage_evidence(views.by[verdict["downgraded_by"]["stage"]])
    add("/verdict", "verdict", cited)
    for group in ("supports", "caveats"):
        for i, item in enumerate(verdict[group]):
            add(f"/verdict/{group}/{i}", "verdict", stage_evidence(views.by[item["stage"]]))
    return [(pointer, kind, ids) for (pointer, kind), ids in sorted(out.items())]


def build_trace(body: Mapping[str, Any], views: Views, index: ProvenanceIndex) -> Trace:
    """The claim register and the evidence index for a report body. Ids that do not resolve are left out of the index; `check_traceability` refuses them."""
    claims = [
        Claim(claim_id=f"clm-{n:04d}", kind=kind, pointer=pointer, evidence_ids=ids)
        for n, (pointer, kind, ids) in enumerate(derive_claims(body, views), start=1)
    ]
    return Trace(claims=claims, evidence_index=evidence_records({i for claim in claims for i in claim.evidence_ids}, index))


def evidence_records(ids: Iterable[str], index: ProvenanceIndex) -> list[EvidenceRecord]:
    """The resolved records of a set of evidence ids, in the fixed id order."""
    found = (index.resolve(i) for i in sorted(set(ids), key=evidence_sort_key))
    return [record for record in found if record is not None]


def wrap_evidence(item: Mapping[str, Any], stage: str, env: Envelope) -> dict[str, Any]:
    """Copy a next-evidence entry from a stage; its numbers become `Measured` values that cite the stage's own events."""
    out: dict[str, Any] = {}
    for key, value in item.items():
        if isinstance(value, (int, float)) and not isinstance(value, bool) and key not in STRUCT_KEYS:
            out[key] = {"value": value, "unit": NUMBER_UNITS.get(key, "as_reported"), "prov": sorted(set(stage_evidence(env))), "label": "reported_by_source"}
        else:
            out[key] = value
    out["source"] = stage
    return out


def bare_numbers(body: Mapping[str, Any]) -> list[str]:
    """Pointers of numbers that are neither inside a `Measured` value nor structural (a rank, a count, a pin id)."""
    found: list[str] = []

    def visit(node: Any, pointer: str, inside: bool) -> None:
        if isinstance(node, bool):
            return
        if isinstance(node, (int, float)):
            parts = pointer.split("/")
            if not inside and parts[-1] not in STRUCT_KEYS and not any(p in ("carry_forward", "ranks", "target_ranks") for p in parts):
                found.append(pointer)
        elif isinstance(node, dict):
            measured = is_measured(node)
            for key, value in node.items():
                visit(value, f"{pointer}/{key}", inside or measured)
        elif isinstance(node, list):
            for i, value in enumerate(node):
                visit(value, f"{pointer}/{i}", inside)

    visit(dict(body), "", False)
    return found


def check_traceability(body: Mapping[str, Any], trace: Mapping[str, Any], views: Views, index: ProvenanceIndex) -> list[Refusal]:
    """Every claim has evidence, every evidence id resolves, the register equals the one the report implies, and no bare number or restricted pin slips in."""
    out: list[Refusal] = []
    for pointer in bare_numbers(body):
        out.append(refusal("PROVENANCE", f"a number has no resolvable provenance at {pointer}. Every number must trace to a dated source.", pointer))
    stored = [(c["pointer"], c["kind"], list(c["evidence_ids"])) for c in trace.get("claims", [])]
    expected = derive_claims(body, views)
    if stored != expected:
        missing = len([c for c in expected if c not in stored])
        invented = len([c for c in stored if c not in expected])
        out.append(
            refusal(
                "PROVENANCE",
                f"the claim register differs from the report: {missing} claims are missing or changed and {invented} are not in the report.",
                "trace/claims",
            )
        )
    for pointer, _, ids in stored:
        if not ids:
            out.append(refusal("PROVENANCE", f"the claim at {pointer} cites no evidence.", pointer))
        for evidence_id in ids:
            if index.resolve(evidence_id) is None:
                out.append(refusal("PROVENANCE", f"the claim at {pointer} cites an evidence id that resolves to no provenance record.", pointer))
            elif not pointer.startswith("/pins") and index.licence_class(evidence_id) in WITHHELD_LICENCE_CLASSES:
                out.append(
                    refusal(
                        "LICENCE",
                        f"content at {pointer} is restricted or share-alike material that may not appear in this form (class D or unresolved source).",
                        pointer,
                    )
                )
    wanted = [r.model_dump(mode="json") for r in evidence_records({i for _, _, ids in stored for i in ids}, index)]
    if list(trace.get("evidence_index", [])) != wanted:
        out.append(refusal("PROVENANCE", "the evidence index does not list exactly the records the claims resolve to.", "trace/evidence_index"))
    guarantee = _s05_guarantee(views)
    for pointer, node in walk(dict(body)):
        if is_measured(node) and str(node["label"]).startswith("calibrated") and guarantee not in CALIBRATING_GUARANTEES:
            out.append(refusal("LABEL", f"the value at {pointer} is labelled calibrated, but stage S05 reports guarantee '{guarantee}'.", pointer))
    return out


def _s05_guarantee(views: Views) -> Optional[str]:
    return views.by["S05"].risk_ledger.get("guarantee")
