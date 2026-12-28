"""Message text and abstention records (backlog B13): the S09 section 5 template, the 24 SB9 texts, typed `resolves_with`, the RUO notice.

Every text ends with, or sits beside, the research-use-only notice. Nothing here names a compound, gives a dose or tells a person what to do.
"""

from __future__ import annotations

from typing import Any, Sequence

from .lint import lint_text
from .vocab import ABSTENTION_TEMPLATE, NOT_REPLAYABLE_CODE, NOTICE, REASON_OF_CODE, RESOLVE_ACTIONS, TEMPLATES


def render(text_id: str, **fields: Any) -> str:
    """Fill a fixed SB9 template. Raises KeyError for an unknown id or a missing field (a template is never half filled)."""
    return str(TEMPLATES[text_id]["text"]).format(**fields)


def s09_message(symbol: str, disease: str, why: str) -> str:
    """S09 section 5, "Exact message"."""
    return ABSTENTION_TEMPLATE.format(sym=symbol, dis=disease, why=why)


def _resolution(action: str, quantity: float | None = None) -> dict[str, Any]:
    text, separates = RESOLVE_ACTIONS[action]
    item: dict[str, Any] = {"action": action, "text": text, "separates": separates}
    if quantity is not None:
        item["quantity"] = quantity
    return item


def resolves_with_for(code: str, mech_set: Sequence[str] = ()) -> list[dict[str, Any]]:
    """The typed list of evidence that would resolve an abstention. The affected-carrier count is not given by any spec, so no quantity is written."""
    if code in ("MECHANISM_UNKNOWN", "MECHANISM_CONFLICT", "CALIBRATION_TOO_SMALL"):
        # S09 section 10 types each item by the class pairs it separates; the worked example lists three items for a LoF versus GoF conflict, and SB9
        # caps the list at three.
        # Which pair each item separates is in `vocab.RESOLVE_ACTIONS`; choosing the items by the classes in play is my pick (UNVERIFIED).
        names = ["functional_evidence_with_direction"]
        if not mech_set or "LoF" in mech_set:
            names.append("affected_truncating_carriers")
        names.append("curated_mechanism_record")
        return [_resolution(a) for a in names]
    if code == "MECHANISM_INCONSISTENT_WITH_S04":
        return [_resolution(a) for a in ("functional_evidence_with_direction", "patient_tissue_transcript_or_protein_level", "curated_mechanism_record")]
    if code in TEMPLATES:
        return [_resolution(a) for a in TEMPLATES[code]["resolves_with"]]  # type: ignore[union-attr]
    return []


def s09_abstention(code: str, *, symbol: str, disease: str, classes: Sequence[str] = ()) -> dict[str, Any]:
    """One `abstentions[]` item for an S09 code (S09 section 5). MECHANISM_UNKNOWN reads "is absent"; the others read "conflicts (classes)"
    when there are classes to name, and "is absent" otherwise (a reading of the template, which has only these two forms)."""
    why = (
        "is absent"
        if code in ("MECHANISM_UNKNOWN", "AMBIGUOUS_GENE_MAPPING", "OUT_OF_DOMAIN_VARIANT_CLASS") or not classes
        else f"conflicts ({', '.join(classes)})"
    )
    return {"code": code, "reason": REASON_OF_CODE[code], "message": s09_message(symbol, disease, why), "resolves_with": resolves_with_for(code, classes)}


def validity_abstention(code: str, **fields: Any) -> dict[str, Any]:
    """One `abstentions[]` item for 9d: VALIDITY_CONFLICT, VALIDITY_LIMITED_OR_BELOW or S09D-NOT_REPLAYABLE."""
    return {"code": code, "reason": REASON_OF_CODE[code], "message": render(code, **fields), "resolves_with": resolves_with_for(code)}


def all_template_texts() -> dict[str, str]:
    """Every fixed text by id (the 24 SB9 texts), for the lint and the golden tests."""
    return {key: str(value["text"]) for key, value in TEMPLATES.items()}


def check_texts() -> list[tuple[str, list[str]]]:
    """Run the stand-in lint over every fixed text and the S09 template: (id, hit families) for each text that fails (none should)."""
    bad = [(key, lint_text(text)) for key, text in all_template_texts().items() if lint_text(text)]
    if lint_text(ABSTENTION_TEMPLATE):
        bad.append(("S09_ABSTENTION_TEMPLATE", lint_text(ABSTENTION_TEMPLATE)))
    return bad


def ruo_banner() -> dict[str, str]:
    """The banner every rendered output carries (S09 section 12)."""
    return {
        "notice": NOTICE,
        "scope": "Research use only. This output informs research questions; it recommends no therapy, gives no dose and designs no compound.",
    }


__all__ = ["render", "s09_abstention", "validity_abstention", "resolves_with_for", "check_texts", "ruo_banner", "all_template_texts", "NOT_REPLAYABLE_CODE"]
