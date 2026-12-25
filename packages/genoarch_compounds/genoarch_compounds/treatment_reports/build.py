"""The 11e reading-list builder (SB10 section 4 "Eligible and dated", "Order", sections 2 and 5; backlog SB10-07).

It lists published treatment attempts for a gene and disease as records. It never scores or ranks treatments: the order is the study design, then
the size band, then
the year, then the id, and never the outcome. A report is a record with fields that are `unconfirmed` and tied to offsets in the abstract; none of
them is an effect
estimate. A compound that the same run's S11 result holds back is counted and never named. One or two listed reports carry a fixed statement.
Nothing is listed after an
abstention, and an abstention is never turned into a list.

The builder returns a plain dictionary that has been checked by the `Out11e` model, so the emitted shape is exactly the spec's.
"""

import re
from typing import Dict, List, Optional, Tuple

from .. import scope, templates, vocab
from . import audit as audit_mod
from .extract import Extracted, extract_record
from .models import ExtractionAudit, LiteratureRecord, Out11e, ReportsInput, ResourceRef
from .queries import build_queries


def _abstention(code: str, **values: object) -> dict:
    kinds = list(vocab.RESOLVES_WITH_11E[code])
    return {"reason": vocab.A10_REASON_11E[code], "detail_code": code, "message": templates.render(f"messages.{code}", **values), "resolves_with": kinds}


def _status(inp: ReportsInput, record: LiteratureRecord, asof: Optional[str]) -> str:
    """clear, corrected or retracted from Crossref notices dated at or before the as-of date (SB10 section 4); `unchecked` if Crossref was not read."""
    if not inp.crossref_checked:
        return "unchecked"
    status = "clear"
    for update in inp.crossref_updates.get(record.id, []):
        if asof and update.date > asof:
            continue  # a notice dated after the as-of date is not applied
        if update.type == "retraction":
            status = "retracted"
        elif update.type == "correction" and status != "retracted":
            status = "corrected"
    return status


def _mentions(text: str, names: Dict[str, str]) -> bool:
    return any(re.search(r"\b" + re.escape(label) + r"\b", text, re.I) for label in names)


def _order_key(report: dict) -> tuple:
    band = report.get("n_reported", {}).get("size_band", "not_stated")
    return (vocab.DESIGN_ORDER.index(report["design"]), vocab.SIZE_ORDER.index(band), -int(report["first_pub"][:4]), report["id"])


def default_resources(inp: ReportsInput) -> List[ResourceRef]:
    """The resource pins to report. If the caller gave none, the output carries none (a pin is a fact about a retrieval, never invented here)."""
    return list(inp.resources)


def build_reading_list(inp: ReportsInput) -> dict:
    """Build the 11e reading list for one gene and disease. Offline and deterministic: the same input gives the same bytes."""
    case = inp.case
    asof = case.asof
    date_label = asof or case.now
    sources_label = "Europe PMC and PubMed"
    labels = list(inp.s11.names) + list(inp.s11.withheld_names)
    out: dict = {
        "stage": vocab.STAGE_NAME_11E,
        "verdict": "listed",
        "notice": templates.TEMPLATES["notices.treatment_reports"],
        "asof": {"mode": "exact", "date": asof} if asof else {"mode": "none"},
        "resources": [r.model_dump(mode="json") for r in default_resources(inp)],
        "risk_ledger": {"stage": vocab.STAGE_NAME_11E, "guarantee": "none", "alpha_spent": None},
        "abstentions": [],
        "queries": [],
        "reports": [],
        "excluded": [],
        "groups": [],
        "handoff": {"s15": {"report_ids": [], "trial_ids_opaque": []}},
    }
    # An alias that is also an ordinary word needs a disease term, else AMBIGUOUS_GENE_SYMBOL (SB10 section 4). Nothing is searched or listed.
    if case.alias_collides and not case.disease_terms:
        out["verdict"] = "abstained"
        out["abstentions"].append(_abstention("AMBIGUOUS_GENE_SYMBOL", symbol=case.gene))
        return _finish(out)
    out["queries"] = [q.model_dump(mode="json") for q in build_queries(case, labels)]
    gate = audit_mod.field_gate(inp.extraction_audit)
    excluded: List[dict] = []
    withheld = 0
    candidates: Dict[str, Tuple[dict, List[str]]] = {}
    for record in inp.records:
        if asof and (record.first_index > asof or record.first_pub > asof):
            excluded.append({"id": record.id, "reason": "after_cutoff"})
            continue
        if "Review" in record.pub_types:
            excluded.append({"id": record.id, "reason": "review"})
            continue
        status = _status(inp, record, asof)
        if status == "retracted":
            excluded.append({"id": record.id, "reason": "retracted"})
            continue
        if _mentions(record.abstract, inp.s11.withheld_names):
            withheld += 1  # counted, never named; checked on the whole abstract so a dose sentence cannot hide the name
            continue
        ext: Extracted = extract_record(record.abstract, record.pub_types, inp.s11.names, inp.class_lexicon)
        report: dict = {
            "id": record.id,
            "first_index": record.first_index,
            "first_pub": record.first_pub,
            "status": status,
            "design": ext.design if gate.passed["design"] else "unclassified",
            "interventions": ext.interventions if gate.passed["interventions"] else [],
            "fields_status": "unconfirmed",
            "licence_class": "B",
        }
        if ext.n_reported and gate.passed["n_reported"]:
            report["n_reported"] = ext.n_reported
        if ext.outcome and gate.passed["outcome"]:
            report["outcome"] = {k: v for k, v in ext.outcome.items() if v is not None}
        candidates[record.id] = (report, ext.trial_ids)
    # A preprint and its journal version form one group, counted once (SB10 section 4).
    groups: List[dict] = []
    grouped_preprints = set()
    for preprint, journal in sorted(inp.preprint_links.items()):
        if preprint in candidates and journal in candidates:
            group_id = "GRP-%03d" % (len(groups) + 1)
            candidates[journal][0]["group"] = group_id
            groups.append({"id": group_id, "members": sorted([preprint, journal]), "n_counted": candidates[journal][0].get("n_reported", {}).get("value", 0)})
            grouped_preprints.add(preprint)
    listed = sorted((v for k, v in candidates.items() if k not in grouped_preprints), key=lambda item: _order_key(item[0]))
    out["reports"] = [item[0] for item in listed]
    out["groups"] = groups
    out["excluded"] = sorted(excluded, key=lambda e: e["id"])
    out["handoff"]["s15"]["report_ids"] = [item[0]["id"] for item in listed]
    out["handoff"]["s15"]["trial_ids_opaque"] = sorted({t for item in listed for t in item[1]})
    if withheld:
        out["withheld"] = {"n": withheld, "code": "HAZARD_WITHHELD"}
    if not listed:
        out["verdict"] = "abstained"
        out["abstentions"].append(
            _abstention("NO_TREATMENT_REPORTS_FOUND", symbol=case.gene, disease=case.disease, sources=sources_label, date=date_label)
        )
    elif len(listed) < vocab.FEWER_THAN:
        out["statement"] = {"code": "FEWER_THAN_THREE", "text": templates.render("statements.FEWER_THAN_THREE", items="reports")}
    for field in vocab.EXTRACTED_FIELDS:
        if not gate.passed[field]:
            out["abstentions"].append(
                _abstention(
                    "EXTRACTION_NOT_VALIDATED",
                    n=len(listed), symbol=case.gene, disease=case.disease, field=field,
                    lb="%.2f" % gate.lower[field], m=gate.n, min="%.2f" % gate.min_lower_bound,
                )
            )
    return _finish(out)


def _finish(out: dict) -> dict:
    """Check the dictionary against the Out11e model and the scope scan, then return it unchanged."""
    Out11e.model_validate(out)
    scope.assert_clean(out)
    return out


def audit_from_counts(n: int, k: Dict[str, int], min_lower_bound: float = vocab.MIN_LOWER_BOUND) -> ExtractionAudit:
    """A small constructor for the audit input (counts are supplied by whoever ran the audit)."""
    return ExtractionAudit(n=n, k=k, min_lower_bound=min_lower_bound)
