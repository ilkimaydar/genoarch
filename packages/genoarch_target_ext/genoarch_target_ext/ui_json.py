"""S09 backlog B13: the negative-evidence-first JSON for a display, with the abstention text and the research-use-only banner (data only, no screen).

`genoarch_target.messages` (IMP39) already holds the fixed texts and the banner. This module builds the one document a display would render from one S09
output: the banner first, then what was NOT found (typed, scoped, with the meaning of each status), then any abstention with the evidence that would
resolve it, and only then the decision, direction, modality rows, panels and sources. A missing item is shown as missing; no status is turned into a
statement that anything is absent or free of risk unless the claim is CONFIRMED_ABSENT, and then only for its named scope.

Two review findings are handled here. VER16-05: the spec-fixed abstention message copies a gene symbol and a disease label verbatim, so advice text in a
label would read as this platform's own sentence. The echo policy (decision VER16-D2, DEFAULT_ASSUMED `replace_by_identifier`) checks the echoed parts and
replaces them by the identifiers when a check fails; `quote_and_label` and `refuse_input` are the other values. VER16-16: a message that reads "absent"
beside a claim that could not be read gets a reading note. The fixed texts stay drafts until the A9 wording review (DEFAULT_ASSUMED A9-WORDING).
"""

from __future__ import annotations

import copy
import re
from collections.abc import Mapping, Sequence
from typing import Any

from genoarch_schema import sha256_hex
from genoarch_target import messages, vocab
from genoarch_target.lint import NUCLEOTIDE_RUN, NUMBER_UNIT, lint_text

from . import scopeguard
from .defaults import DEFAULT_SETTINGS, Settings
from .licence_wiring import taint_scan

UI_VERSION = "S09-UI-draft-1"  # this package's label: the spec gives no version string for the display JSON
SYMBOL_OK = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,39}$")
LABEL_OK = re.compile(r"^[A-Za-z][A-Za-z0-9 ,'()-]{0,79}$")
_TEMPLATE_HEAD = re.compile(
    r"^Direction of effect not established for (?P<sym>.+?) in (?P<dis>.+?)\. Public evidence (?P<why>is absent|conflicts \([^)]*\)), so "
)

CLAIM_TEXT = {
    "no_chemical_probe": "A chemical probe was not found",
    "no_experimental_structure": "An experimental structure was not found",
    "not_expressed_in_affected_tissue": "Expression in the affected tissue was not found",
    "no_mouse_phenotype_or_ortholog": "A mouse phenotype or ortholog was not found",
    "no_clinical_precedent": "A precedent from human drug studies was not found",
    "no_tractability_for_modality": "Tractability for a modality was not found",
    "no_safety_data": "Safety data were not found",
}
STATUS_TEXT = {
    "CONFIRMED_ABSENT": "Absent in the named resources on the as-of date, for the named scope only.",
    "PRESENT": "Present in the named resources.",
    "NOT_ASSESSABLE": "Not assessable: the resources gave no information. This is not a finding of absence.",
    "NOT_ASSESSED_LICENCE": "Not assessed: the source is switched off for licence reasons. This is not a finding of absence.",
    "NOT_ASSESSED_ERROR": "Not assessed: the source could not be read. This is not a finding of absence.",
    "CONFLICT": "Conflict: the resources disagree. Nothing is concluded from this claim.",
}
DECISION_TEXT = {
    "proceed": "Research triage: a direction and modality rows are shown for expert review.",
    "proceed_with_flags": "Research triage with flags: read the negative evidence above before the rows below.",
    "no_modality_fit": "The direction is established but no modality row is offered. This is a finding, not a gap.",
    "abstain": "No direction is stated. See the abstention and the evidence that would resolve it.",
}
GUARANTEE_TEXT = {
    "class_conditional": "Class-conditional coverage applies to the tier 3 mechanism set only.",
    "curated_assertion": "Curated assertion: no calibration claim is made.",
    "none": "No guarantee: this is a degraded run.",
}
MODALITY_TEXT = {
    "augment_or_replace": "gene or protein replacement, upregulation",
    "potentiate_correct_readthrough": "potentiation or read-through of a residual product",
    "redirect_splicing": "redirecting splicing",
    "allele_selective_reduction": "reduction of one allele",
    "total_reduction": "reduction of the gene product (knockdown, inhibitor or antibody families)",
    "substrate_or_pathway_offset": "offsetting a substrate or a pathway",
}
SECTION_ORDER = ("negative_evidence", "abstention", "decision", "modalities", "panels", "sources")
REPLACED_MESSAGE = (
    "Direction of effect not established for {sym} in {dis}. The text supplied with this result did not pass the wording check and was replaced; "
    "the abstention code and reason are unchanged. " + vocab.NOTICE
)


class UiInputRefused(ValueError):
    """The echo policy `refuse_input` is set and a gene symbol, disease label or message failed its check. The message names the field, not the text."""


def _echo_problems(text: str) -> list[str]:
    """Why a text may not be echoed: wording hits, a number with a unit, a long nucleotide run, or a hit of the sibling lint."""
    problems = [f"wording:{family}" for family, _ in scopeguard.scan_text(text)]
    problems += [f"lint:{name}" for name in lint_text(text)]
    if NUMBER_UNIT.search(text):
        problems.append("quantity_with_unit")
    if NUCLEOTIDE_RUN.search(text):
        problems.append("nucleotide_run")
    return sorted(set(problems))


def checked_symbol(symbol: str | None, fallback: str) -> tuple[str, bool]:
    """(text to show, withheld). A gene symbol is echoed only when it is one plain token and passes the wording check; otherwise the gene id is shown."""
    if symbol and SYMBOL_OK.match(symbol) and not _echo_problems(symbol):
        return symbol, False
    return fallback, True


def checked_label(label: str | None, fallback: str) -> tuple[str, bool]:
    """(text to show, withheld) for a disease label: short plain words only and no wording hit; otherwise the disease id is shown."""
    if label and LABEL_OK.match(label) and not _echo_problems(label):
        return label, False
    return fallback, True


def _message_for(abstention: Mapping[str, Any], ensembl: str, disease_id: str, settings: Settings) -> tuple[str, dict[str, Any]]:
    """The abstention message to show and an echo record. The fixed text is kept when its echoed parts pass; otherwise it is rebuilt from identifiers."""
    message = str(abstention.get("message", ""))
    head = _TEMPLATE_HEAD.match(message)
    record: dict[str, Any] = {"code": abstention.get("code"), "policy": settings.third_party_echo, "withheld": []}
    problems = _echo_problems(message)
    if head:
        sym, dis = head.group("sym"), head.group("dis")
        if not SYMBOL_OK.match(sym):
            problems.append("symbol_not_a_single_word")
        if not LABEL_OK.match(dis) and dis != disease_id:
            problems.append("label_not_plain_words")
    elif abstention.get("code") in vocab.S09_CODES:
        problems.append("not_the_fixed_template")
    if not problems:
        return message, record
    if settings.third_party_echo == "refuse_input":
        raise UiInputRefused("an echoed gene symbol, disease label or message failed the wording check; the input is refused")
    if settings.third_party_echo == "quote_and_label":
        record["withheld"] = []
        record["quoted_third_party_text"] = True
        record["problems"] = sorted(set(problems))
        return message, record
    record["withheld"] = ["message"]
    record["problems"] = sorted(set(problems))
    why = head.group("why") if head else "is absent"
    if head and _echo_problems(why):
        why = "is absent"
    if abstention.get("code") in vocab.S09_CODES and head:
        return messages.s09_message(ensembl, disease_id, why), record
    return REPLACED_MESSAGE.format(sym=ensembl, dis=disease_id), record


def negative_evidence_section(items: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """The claims in registry order, each with its status, the meaning of the status, its scope and as-of date; counts by status come first."""
    by_claim = {i["claim"]: i for i in items}
    rows = []
    for claim in vocab.NEG_CLAIMS:
        item = by_claim.get(claim)
        if item is None:
            rows.append(
                {
                    "claim": claim,
                    "label": CLAIM_TEXT[claim],
                    "status": "NOT_ASSESSABLE",
                    "reading": STATUS_TEXT["NOT_ASSESSABLE"],
                    "scope": {"resources": []},
                    "as_of": None,
                    "consequence": "info",
                    "affects": [],
                    "note": "No item for this claim was supplied.",
                }
            )
            continue
        rows.append(
            {
                "claim": claim,
                "label": CLAIM_TEXT[claim],
                "status": item["status"],
                "reading": STATUS_TEXT[item["status"]],
                "scope": copy.deepcopy(item.get("scope", {"resources": []})),
                "as_of": item.get("as_of"),
                "consequence": item.get("consequence", "info"),
                "affects": list(item.get("affects", [])),
                "note": item.get("note"),
            }
        )
    counts = {status: sum(1 for r in rows if r["status"] == status) for status in vocab.NEG_STATUSES}
    return {"id": "negative_evidence", "title": "What was not found, and why", "counts": counts, "items": rows}


def abstention_section(output: Mapping[str, Any], settings: Settings) -> dict[str, Any] | None:
    """The abstention items: the fixed message (or its replacement), the evidence that would resolve it, and a reading note when a source could not be read."""
    abstentions = output.get("abstentions") or []
    if not abstentions:
        return None
    ensembl = str(output["target"]["gene"]["ensembl"])
    disease_id = str(output["target"]["disease"]["id"])
    errored = any(i.get("status") == "NOT_ASSESSED_ERROR" for i in output.get("negative_evidence", []))
    items = []
    for ab in abstentions:
        message, echo = _message_for(ab, ensembl, disease_id, settings)
        item: dict[str, Any] = {
            "code": ab["code"],
            "reason": ab["reason"],
            "message": message,
            "resolves_with": [{"action": r["action"], "text": r.get("text", ""), "separates": r.get("separates", "")} for r in ab.get("resolves_with", [])],
            "echo": echo,
        }
        if errored and "is absent" in message:
            item["reading_note"] = (
                "A source could not be read, so 'absent' in the fixed message is not a finding of absence; see the claims above (review VER16-16)."
            )
        items.append(item)
    return {"id": "abstention", "title": "No direction is stated", "items": items}


def modalities_section(modalities: Mapping[str, Any]) -> dict[str, Any]:
    """The five row lists with a plain-words family for each row id. Rows are families only; no compound or sequence is named."""

    def label(row: str) -> str:
        return MODALITY_TEXT.get(row, "")

    return {
        "id": "modalities",
        "title": "Modality families (research triage, expert review pending)",
        "supported": [{"row": r, "family": label(r)} for r in modalities.get("supported", [])],
        "conditional": [{"row": c["id"], "family": label(c["id"]), "unmet": list(c.get("unmet", []))} for c in modalities.get("conditional", [])],
        "not_applicable": [{"row": r, "family": label(r)} for r in modalities.get("not_applicable", [])],
        "blocked": [{"row": r, "family": label(r)} for r in modalities.get("blocked", [])],
        "not_offered": [{"row": r, "family": label(r)} for r in modalities.get("not_offered", [])],
    }


def build_ui(output: Mapping[str, Any], settings: Settings = DEFAULT_SETTINGS) -> dict[str, Any]:
    """The display document for one S09 output. Deterministic; sections in the fixed order (negative evidence before any result)."""
    ensembl = str(output["target"]["gene"]["ensembl"])
    disease_id = str(output["target"]["disease"]["id"])
    symbol, symbol_withheld = checked_symbol(output["target"]["gene"].get("symbol"), ensembl)
    if symbol_withheld and settings.third_party_echo == "refuse_input":
        raise UiInputRefused("the gene symbol failed the wording check; the input is refused")
    sections: list[dict[str, Any]] = [negative_evidence_section(output.get("negative_evidence", []))]
    abstention = abstention_section(output, settings)
    if abstention:
        sections.append(abstention)
    mech = output.get("mechanism", {})
    ledger = output.get("risk_ledger", {})
    sections.append(
        {
            "id": "decision",
            "title": "Decision",
            "decision": output["decision"],
            "direction": output["direction"],
            "in_words": DECISION_TEXT[output["decision"]],
            "mechanism_set": list(mech.get("set", [])),
            "tier": mech.get("tier"),
            "guarantee": ledger.get("guarantee"),
            "guarantee_in_words": GUARANTEE_TEXT.get(ledger.get("guarantee", "none"), GUARANTEE_TEXT["none"]),
        }
    )
    sections.append(modalities_section(output.get("modalities", {})))
    sections.append({"id": "panels", "title": "Evidence panels", "panels": copy.deepcopy(output.get("panels", {}))})
    sections.append(
        {
            "id": "sources",
            "title": "Sources and licence classes",
            "resources": copy.deepcopy(output.get("resources", [])),
            "licence_check": taint_scan(output) if "mechanism" in output else ["not run: the output has no mechanism block"],
        }
    )
    ui: dict[str, Any] = {
        "ui_version": UI_VERSION,
        "banner": messages.ruo_banner(),
        "target": {"gene": symbol, "gene_id": ensembl, "disease_id": disease_id, "symbol_withheld": symbol_withheld},
        "sections": sections,
        "wording": {
            "review": settings.wording_review,
            "label": settings.label("wording_review"),
            "decision": "A9-WORDING",
            "note": "fixed texts are drafts until the A9 wording review",
        },
        "assumptions": settings.assumptions(["third_party_echo", "wording_review"]),
    }
    ui["ui_json_digest"] = sha256_hex(ui)
    return ui


def assert_ui_clean(ui: Mapping[str, Any]) -> None:
    """Raise AssertionError when any key or value of the document has a wording hit that is not negated, or when the section order is not the fixed one."""
    hits = scopeguard.scan_tree(ui)
    assert not hits, f"wording hits: {hits[:3]}"
    ids = tuple(s["id"] for s in ui["sections"])
    expected = tuple(s for s in SECTION_ORDER if s in ids)
    assert ids == expected, f"section order {ids} differs from {expected}"
