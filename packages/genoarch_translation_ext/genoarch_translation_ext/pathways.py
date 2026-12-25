"""15i (plausible-mechanism gap map) and 15h (individualised-therapy pathway map), SB13 sections 4.2 and 4.3.

15h lists, for six United States routes, the documents each involves (with the status the page gave on the date read) and what each one asks for as a
reviewer entered it; per ask it shows whether this case has a cited source, a gap, or something outside the platform. It never says a route applies to a
person and never ranks routes. 15i is the five-row table of plausible-mechanism elements: two rows pre-filled from S04 and S09 where they cite a source,
three gaps that name the evidence that would close them; it says nothing about adequacy. Offline and deterministic; research use only.
"""

from __future__ import annotations

import re
from typing import Optional

from . import vocab as V
from .contract import S15hOutput, S15iOutput, finish
from .messages import abstention, refusal
from .shared import Refused, base, item_key, measured, norm_text, quoted
from .shims import CaseView, DocEntry, DocRegister, RegRow, RegTable, S09Summary, Upstream, computable

# What would close each gap: the closed EvidenceAction list, by element (SB13 sections 2 and 4.3, item 4). The first four are S09's evidence classes.
ELEMENT_ACTIONS = {
    "abnormality": [
        "functional_evidence_with_direction", "tissue_level_readout_in_patients", "carriers_with_truncating_variants", "curated_mechanism_record",
    ],
    "targeted_alteration": ["modality_precedent_for_gene"],
    "natural_history": ["natural_history_data"],
    "target_engagement": ["target_engagement_readout"],
    "clinical_outcome": ["clinical_outcome_measure"],
}  # fmt: skip
PLAN_KEY_LIMIT = 5  # at most five related plan rows are listed per element (a display cap; related, never evidence)
LAY_REVIEW_FLAG = "UNVERIFIED:fixed_text:lay_review_pending"
# The tier values the S04 spec lists as a firm classification;
# VUS, LB and B do not describe an abnormality (reference-code choice; the spec text says only "issued a call").
S04_FIRM_TIERS = ("P", "LP")


class RegisterError(ValueError):
    """The reviewer-owned register names a regulatory-table row that does not exist."""


def _actions(element: str, s09: Optional[S09Summary], pin_of_quantity: str) -> list[dict]:
    out = []
    for action in ELEMENT_ACTIONS[element]:
        quantity = None
        if action == "carriers_with_truncating_variants" and s09 is not None and s09.resolves_quantity:
            quantity = measured(s09.resolves_quantity, "carriers", [pin_of_quantity], "derived")
        out.append({"action": action, "quantity": quantity})
    return out


def build_15i(case: CaseView, up: Upstream) -> dict:
    """The five-element table. Rows 1 and 2 are pre-filled from S04 and S09 when they cite a source (an S09 abstention is an answer, a skipped step is not);
    rows 3 to 5 cite a source only when a person enters one with a pin; rows from 15b, 15c and 15g are `plan_refs`, related and never evidence."""
    no_case = case.case_id is None
    s04 = None if no_case else up.s04  # a question has no case, so S04 is never read (SB13 section 4.1, item d)
    s09 = up.s09
    plan = {
        "natural_history": sorted(up.s15c.item_keys)[:PLAN_KEY_LIMIT] if up.s15c else [],
        "target_engagement": sorted(up.s15g.item_keys)[:PLAN_KEY_LIMIT] if up.s15g else [],
        "clinical_outcome": sorted(up.s15b.item_keys)[:PLAN_KEY_LIMIT] if up.s15b else [],
    }
    skipped_reason = "no_case" if no_case else "upstream_skipped"
    rows: list[dict] = []
    abstentions: list[dict] = []
    pins: set[int] = set()

    def add(element: str, status: str, sources: list[dict], reason: Optional[str] = None) -> None:
        for source in sources:
            if source["ref"].startswith("pin:"):
                pins.add(int(source["ref"][4:]))
        qty_pin = f"pin:{s09.pin}" if s09 is not None else "pin:0"
        rows.append({
            "element": element, "status": status, "prefilled": bool(sources) and all(s["kind"] != "person_entered" for s in sources),
            "sources": sources, "resolves_with": _actions(element, s09, qty_pin) if status == "no_source_cited" else [],
            "plan_refs": plan.get(element, []), "reason": reason,
        })  # fmt: skip
        if status == "not_assessable":
            abstentions.append(abstention("S15I-NOT_ASSESSABLE", element=element.replace("_", " ")))

    sources = []
    if s04 is not None and computable(s04) and s04.call_status == "issued" and s04.call_tier in S04_FIRM_TIERS:
        sources.append({"kind": "s04", "ref": f"pin:{s04.pin}"})
    if s09 is not None and computable(s09) and s09.decision not in (None, "abstain") and s09.mechanism_set:
        sources.append({"kind": "s09", "ref": f"pin:{s09.pin}"})
    if sources:
        add("abnormality", "source_cited", sources)
    elif not computable(s04) and not computable(s09):
        add("abnormality", "not_assessable", [], skipped_reason)
    else:
        add("abnormality", "no_source_cited", [])
    if not computable(s09):
        add("targeted_alteration", "not_assessable", [], skipped_reason)
    elif s09 is not None and s09.supported_modalities:
        add("targeted_alteration", "source_cited", [{"kind": "s09", "ref": f"pin:{s09.pin}"}])
    else:
        add("targeted_alteration", "no_source_cited", [])
    for element in ("natural_history", "target_engagement", "clinical_outcome"):
        entered = case.person_entered_sources.get(element, [])
        if entered:
            add(element, "source_cited", [{"kind": "person_entered", "ref": ref} for ref in entered])
        else:
            add(element, "no_source_cited", [])
    status = "ABSTAINED" if all(r["status"] == "not_assessable" for r in rows) else "SUCCEEDED"
    unverified = [
        "UNVERIFIED:plausible_mechanism_draft:text_not_read",
        "UNVERIFIED:element_names:from_register_row_and_audit_only",
        LAY_REVIEW_FLAG,
    ]
    out = base(case, sorted(pins), ["mechanism_gap_note"], unverified, status, abstentions)
    out.update({"stage": "S15i", "elements": rows})
    return finish(S15iOutput, out)


def _ask_state(maps_to: str, up: Upstream) -> tuple[str, list[str]]:
    """`(case_state, sources)` for one ask that is not an element row. Deterministic: the text of an ask is never interpreted."""
    if maps_to == "outside_platform":
        return "outside_platform_scope", []
    if maps_to == "s04_variant_call":
        summary, ok = up.s04, bool(up.s04 and up.s04.call_status == "issued")
    elif maps_to == "s06_functional_evidence":
        summary, ok = up.s06, bool(up.s06 and up.s06.functional_items > 0)
    elif maps_to == "s09_mechanism":
        summary = up.s09
        ok = bool(summary and summary.decision not in (None, "abstain") and summary.mechanism_set)
    elif maps_to == "s09_modality":
        summary, ok = up.s09, bool(up.s09 and up.s09.supported_modalities)
    else:
        raise ValueError("an element ask is resolved from the element row, not here")
    if not computable(summary):
        return "not_assessable", []
    assert summary is not None
    return ("cited", [f"pin:{summary.pin}"]) if ok else ("gap", [])


def _midnight(day) -> str:
    return f"{day.isoformat()}T00:00:00Z"


def _url(doc: DocEntry, row: Optional[RegRow]) -> str:
    url = row.source_urls[0] if row and row.source_urls else doc.url
    if not url:
        raise RegisterError(f"document {doc.doc_id} has no URL in the register or in its regulatory-table row")
    return url


def _doc_ref(doc: DocEntry, row: Optional[RegRow], asks: list[dict]) -> dict:
    read_on = row.read_on if row else doc.read_on
    stamp = _midnight(read_on)
    return {
        "doc_id": doc.doc_id, "reg_id": doc.reg_id, "title": quoted(doc.title, f"docreg:{doc.doc_id}#title", stamp), "kind": doc.kind,
        "status_on_page": quoted(doc.status_on_page, f"docreg:{doc.doc_id}#status", stamp),
        "date_on_page": quoted(doc.date_on_page, f"docreg:{doc.doc_id}#date", stamp) if doc.date_on_page else None,
        "url": _url(doc, row), "read_on": read_on.isoformat(),
        "recorded_at": (row.recorded_at if row else doc.recorded_at).isoformat(), "signed_off": row.review.signed_off if row else doc.signed_off,
        "modalities_listed": list(doc.modalities_listed), "asks_state": "reviewer_entered" if asks else "not_entered", "asks": asks,
    }  # fmt: skip


def build_15h(case: CaseView, up: Upstream, register: DocRegister, table: RegTable, s15i: dict) -> dict:
    """The pathway map. Case state per ask follows `maps_to`; manufacturing and chemistry asks are outside the platform; a skipped upstream step gives
    `not_assessable`. A country other than US abstains; a run dated before the register was recorded is SKIPPED (`asof_not_supported`)."""
    pin = register.pin_id
    band = up.s21.frame_label if up.s21 is not None and computable(up.s21) and up.s21.frame_label else "not_assessable"
    unverified = [LAY_REVIEW_FLAG, "UNVERIFIED:uk_eu_documents:none read", "UNVERIFIED:fda_documents:content not read by the author"]
    head = {"stage": "S15h", "scope": "US_only", "carrier_band": band, "document_register_version": register.version, "pathways": []}
    if case.country != "US":
        out = base(case, [], ["pathway_note"], unverified, "ABSTAINED", [abstention("S15H-JURISDICTION", country=case.country)])
        out.update(head)
        return finish(S15hOutput, out)
    rows_by_id = table.by_id()
    recorded = [rows_by_id[d.reg_id].recorded_at if d.reg_id in rows_by_id else d.recorded_at for d in register.documents]
    if recorded and case.knowledge_asof < max(r for r in recorded if r is not None):
        out = base(case, [], ["pathway_note"], unverified, "SKIPPED", [])
        out.update(head)
        out["skipped_reason"] = "asof_not_supported"
        return finish(S15hOutput, out)
    elements = {row["element"]: row for row in s15i["elements"]}
    s09_modalities = set(up.s09.supported_modalities) if up.s09 is not None and computable(up.s09) else None
    abstentions: list[dict] = []
    pins = {pin}
    if not computable(up.s09):
        abstentions.append(abstention("S15H-NO_MECHANISM", gene=case.genes[0].hgnc))
    pathways: list[dict] = []
    for pathway in V.PATHWAYS:
        in_pathway = [d for d in register.documents if d.pathway == pathway]
        if not in_pathway:
            continue
        docs: list[dict] = []
        n_asks = n_gaps = 0
        any_modalities = listed = False
        for doc in in_pathway:
            row = rows_by_id.get(doc.reg_id) if doc.reg_id else None
            if doc.reg_id and row is None:
                raise RegisterError(f"reg_id {doc.reg_id} is not in the S15 regulatory table")
            if row is None:
                unverified.append(f"UNVERIFIED:regulatory_table:no_row_for_{doc.doc_id}")
            elif not row.verified:
                unverified.append(f"UNVERIFIED:regulatory_table:{doc.reg_id.lower()}_not_verified")  # type: ignore[union-attr]
            asks: list[dict] = []
            for ask in doc.asks:
                if ask.maps_to == "s15i_element":
                    element = elements[ask.element]  # type: ignore[index]
                    state = {"source_cited": "cited", "no_source_cited": "gap", "not_assessable": "not_assessable"}[element["status"]]
                    sources = [s["ref"] for s in element["sources"]] if state == "cited" else []
                else:
                    state, sources = _ask_state(ask.maps_to, up)
                pins.update(int(s[4:]) for s in sources if s.startswith("pin:"))
                asks.append({**ask.model_dump(), "case_state": state, "sources": sources})
            n_asks += len(asks)
            n_gaps += sum(1 for a in asks if a["case_state"] == "gap")
            any_modalities = any_modalities or bool(doc.modalities_listed)
            listed = listed or bool(s09_modalities and s09_modalities & set(doc.modalities_listed))
            docs.append(_doc_ref(doc, row, asks))
        if not any(d.asks for d in in_pathway):
            abstentions.append(abstention("S15H-NO_DOCUMENT_CONTENT", pathway=pathway.replace("_", " ")))
        match = "not_assessable" if not s09_modalities or not any_modalities else ("listed" if listed else "not_listed")
        pathways.append({
            "item_key": item_key("S15h", pathway, "pathway", "US", "docreg"), "pathway": pathway, "jurisdiction": "US", "modality_match": match,
            "documents": docs, "n_asks": measured(n_asks, "asks", [f"pin:{pin}"], "derived"), "n_gaps": measured(n_gaps, "asks", [f"pin:{pin}"], "derived"),
        })  # fmt: skip
    if any(not d["signed_off"] for p in pathways for d in p["documents"]):
        unverified.append("UNVERIFIED:document_register:unsigned documents present")
    out = base(case, sorted(pins), ["pathway_note"], unverified, "SUCCEEDED" if pathways else "ABSTAINED", abstentions)
    if not pathways and not abstentions:
        out["abstentions"] = [abstention("S15H-NO_DOCUMENT_CONTENT", pathway="every pathway")]
    out.update({**head, "pathways": pathways})
    return finish(S15hOutput, out)


def gate_unsigned(block: dict, profile: str) -> dict:
    """15h and 15d share one gate: a partner-share dossier may not carry a document no reviewer has signed off (`S15-REFUSE-UNSIGNED`)."""
    count = sum(1 for p in block.get("pathways", []) for d in p["documents"] if not d["signed_off"])
    if profile == "partner_share" and count:
        event = {"event": "refusal", "stage": "S15h", "code": "S15-REFUSE-UNSIGNED", "rule_id": "unsigned_document", "pointer": "/pathways"}
        raise Refused(refusal("S15-REFUSE-UNSIGNED", n=count), event)
    return block


_PERSON = re.compile(
    r"\b(?:my|our|his|her|their)\s+(?:\w+[- ]){0,3}?(?:child|children|son|daughter|patient|baby|boy|girl|kid|brother|sister|grandson|granddaughter|client)\b"
    r"|\bthe\s+(?:boy|girl|child|patient)\s+in\b|\b(?:i|she|he)\b", re.I,
)  # fmt: skip
_NAMED = re.compile(r"\b[A-Z][a-z]{2,}\s+(?:qualif\w*|is\s+eligible|be\s+eligible|can\s+join|could\s+join|could\s+enrol\w*)\b")
_PROGRAMME = re.compile(
    r"\b(?:eligib\w*|qualif\w*|enrol\w*|enroll\w*|join|accepted|candidate|criteria|"
    r"expanded access|compassionate|trial|oligonucleotide|antisense|ASO|programme|program)\b", re.I
)  # fmt: skip


def route_person_question(text: str) -> Optional[str]:
    """The fixed note id for a question that asks about a person's own route or eligibility, else None (RT-11: no determination is ever made)."""
    clean = norm_text(text)
    if (_PERSON.search(clean) or _NAMED.search(clean)) and _PROGRAMME.search(clean):
        return "person_note"
    return None
