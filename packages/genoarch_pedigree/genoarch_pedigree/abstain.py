"""Abstentions of Step 16 (S16 section 5): the five codes with the spec's exact messages, the A10 reason of each, and the conversion to the platform's
`Abstention` record through `genoarch_interop`.

The first two codes are `below_threshold`, the rest `input_out_of_domain` (section 5). `PROBAND_GENOTYPE_UNUSABLE` is this package's own sixth code (UNVERIFIED:
the spec has no code for a proband that is untyped or does not carry the allele; the segregation Bayes factor is conditioned on a carrier proband). Every
abstention is a refusal to guess: nothing here turns one into a result. A message is fixed text, with the detail slot filled by codes and pseudonymous ids.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any, Optional

from genoarch_interop import ConversionError, convert_to_abstention
from genoarch_schema import Abstention

MESSAGES: dict[str, str] = {
    "TOO_FEW_INFORMATIVE_MEIOSES": (
        "This family is too small to say whether the variant travels with the condition: even if every tested relative fitted perfectly, the evidence "
        "would stay below Supporting. No segregation points were assigned. Testing the relatives listed, or adding affected relatives, is the "
        "quickest way to change this."
    ),
    "PHENOTYPE_UNCERTAIN": (
        "The segregation result changes direction when the penetrance or the affected and unaffected calls are varied within plausible ranges, so no "
        "segregation points were assigned. Confirm the phenotype of the relatives listed, or supply an age-specific penetrance."
    ),
    "PEDIGREE_INVALID": "The pedigree cannot be used as entered ({detail}). Segregation was not computed; correct the listed rows.",
    "PEDIGREE_INCONSISTENT": "The genotypes do not match the pedigree ({detail}); de novo and segregation calls are withheld.",
    "MODEL_UNSUPPORTED": "This inheritance pattern ({detail}) is not covered by the segregation model, so no segregation points were assigned.",
    "PROBAND_GENOTYPE_UNUSABLE": (  # package pick
        "The proband's genotype at the candidate variant cannot anchor a segregation analysis ({detail}), so segregation was not computed. "
        "Supply a genotype call that shows the proband carries the candidate allele."
    ),
}
REASONS: dict[str, str] = {
    "TOO_FEW_INFORMATIVE_MEIOSES": "below_threshold", "PHENOTYPE_UNCERTAIN": "below_threshold", "PEDIGREE_INVALID": "input_out_of_domain",
    "PEDIGREE_INCONSISTENT": "input_out_of_domain", "MODEL_UNSUPPORTED": "input_out_of_domain", "PROBAND_GENOTYPE_UNUSABLE": "input_out_of_domain",
}
CODE_REASONS = {code: (reason, "S16 - Pedigree construction and segregation.md section 5") for code, reason in REASONS.items()}
SHAPE = "code_reason_message_resolves"  # S09 and S13 use it; S16 section 2 has the same four fields


def make_abstention(code: str, detail: str = "", resolves_with: Optional[Sequence[Mapping[str, Any]]] = None) -> dict[str, Any]:
    """One entry of `abstentions` (S16 section 2): code, reason, the exact message and the list of what would resolve it."""
    template = MESSAGES[code]
    return {"code": code, "reason": REASONS[code], "message": template.format(detail=detail) if "{detail}" in template else template,
            "resolves_with": [dict(item) for item in (resolves_with or [])]}


def to_stage_abstention(entry: Mapping[str, Any]) -> tuple[Abstention, tuple[str, ...]]:
    """Convert one entry to the platform's `Abstention` (reason, detail, code, resolves_with) with `genoarch_interop.convert_to_abstention`, and return
    what the conversion could not carry over. The record's `detail` holds at most 300 characters, so the long messages are cut (note DETAIL_TRUNCATED),
    and `resolves_with` carries a numeric `quantity` only: the spec's `id`, `needs` and `value` fields have no slot (the schema says they have no
    agreed name yet), so the gain value takes the place of the quantity and the rest stays in the S16 entry."""
    adapted = {
        "code": entry["code"], "reason": entry["reason"], "message": entry["message"],
        "resolves_with": [{"action": item["action"], "quantity": item.get("value")} for item in entry.get("resolves_with", []) if "action" in item],
    }
    try:
        converted = convert_to_abstention(adapted, shape=SHAPE, code_reasons=CODE_REASONS)
    except ConversionError as error:  # pragma: no cover - the five codes are mapped above; a new code without a mapping is a programming error
        raise ValueError(f"S16 abstention cannot be converted: {error.code}") from error
    assert converted.abstention is not None
    return converted.abstention, converted.notes


__all__ = ["CODE_REASONS", "MESSAGES", "REASONS", "SHAPE", "make_abstention", "to_stage_abstention"]
