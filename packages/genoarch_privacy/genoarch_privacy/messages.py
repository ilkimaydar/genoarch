"""The abstention texts of SF3 section 5, word for word, and the `resolves_with` lists.

Every message ends with the sentence `Nothing was sent off your device.` (constants.SUFFIX). Numbers are written without locale or exponent
formatting so that the text is the same on every machine.
"""
from __future__ import annotations

from typing import Optional

from .constants import SUFFIX

CODES = (
    "PRIV_IDENTIFIERS_REMAIN",
    "PRIV_CLASS_CONTRADICTION",
    "PRIV_RISK_ABOVE_TAU",
    "PRIV_PROFILE_UNCOVERED",
    "PRIV_PUBLIC_MATCH",
    "PRIV_BLOCKED",
)
MAX_MESSAGE_CHARS = 600


def fmt_num(value: float) -> str:
    """0.05 -> `0.05`, 0.0526 -> `0.0526`, 1.0 -> `1`; at most four decimals."""
    text = f"{value:.4f}".rstrip("0").rstrip(".")
    return text if text else "0"


def identifiers_remain(n: int, kinds: list[str]) -> str:
    return f"{n} item(s) in your text could still identify someone and could not be resolved ({', '.join(kinds)})." + SUFFIX


def class_contradiction(recorded_class: str, n: int) -> str:
    return f"This case is recorded as {recorded_class}, but {n} identifiers were found. It is treated as C3 until the record is corrected." + SUFFIX


def risk_above_tau(k: int, risk: float, tau: float) -> str:
    return f"{k} public records match this profile (risk {fmt_num(risk)}; this case's limit is {fmt_num(tau)})." + SUFFIX


def profile_uncovered(corpus_id: str) -> str:
    return f"No record in reference set {corpus_id} matches this profile, so its risk cannot be estimated and is treated as unique." + SUFFIX


def public_match(record_id: str) -> str:
    return f"This phenotype and gene match published case {record_id}; anyone who knows that report could link them." + SUFFIX


def blocked(reason: str) -> str:
    return f"{reason}." + SUFFIX


RESOLVES_IDENTIFIERS_REMAIN = ["review the highlighted item", "delete it", "keep this case on the device"]
RESOLVES_CLASS_CONTRADICTION = ["F1 re-attestation of the class and contains flags", "remove the free text and run again"]
RESOLVES_PUBLIC_MATCH = ["generalise: drop the gene (ladder g1)", "generalise: organ-system terms only (ladder g3)", "keep this case on the device"]
RESOLVES_BLOCKED = ["counsel review of the provider terms", "enter the phenotype terms by hand (HPO entry)", "keep this case on the device"]


def resolves_uncovered(passing_level: Optional[str]) -> list[str]:
    """`generalise` steps that clear the limit for a profile no reference record matches, then the larger-reference-set option."""
    steps = []
    if passing_level == "g1":
        steps.append("generalise: drop the gene (ladder g1)")
    elif passing_level == "g3":
        steps.append("generalise: organ-system terms only (ladder g3)")
    steps.append("use a larger reference set")
    return steps


def resolves_risk_above_tau(passing_level: Optional[str]) -> list[str]:
    steps = []
    if passing_level == "g1":
        steps.append("generalise: drop the gene (ladder g1)")
    elif passing_level == "g3":
        steps.append("generalise: organ-system terms only (ladder g3)")
    steps += ["S08 diff: ask for a reviewed generalisation", "an attested higher limit on the governance record (F1)"]
    return steps
