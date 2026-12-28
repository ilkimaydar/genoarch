"""Stop rule for Step 9 (task B9, spec 4.7). Soft stop only: a banner, and Step 9 still runs. A hard stop needs researcher acknowledgement and an A10
change (D-S21-2)."""

from __future__ import annotations

from typing import Optional


def stop_rule(mapping_status: str, therapy_status: Optional[str]) -> tuple[str, list[str]]:
    """`stop_for_review` for an ambiguous or absent mapping; `proceed_with_context` for a therapy record or a non-exact mapping; otherwise `proceed`.

    Both context reasons can apply together and are listed in the fixed order THERAPY_RECORDED, MAPPING_NOT_EXACT (the reference `s21_rules.stop_rule`).
    Gene-disease validity is not judged here (spec 4.7: it is the gate in G02-048).
    """
    if mapping_status in ("ambiguous", "none"):
        return "stop_for_review", ["AMBIGUOUS_MAPPING" if mapping_status == "ambiguous" else "OUT_OF_DOMAIN"]
    outcome, reasons = "proceed", []
    if therapy_status == "THERAPY_FOUND":
        outcome, reasons = "proceed_with_context", reasons + ["THERAPY_RECORDED"]
    if mapping_status in ("broader", "narrower"):
        outcome, reasons = "proceed_with_context", reasons + ["MAPPING_NOT_EXACT"]
    return outcome, reasons
