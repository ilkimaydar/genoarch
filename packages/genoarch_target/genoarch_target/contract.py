"""Output contract of S09 and SB9 as executable rules (backlog B1): the checks of `s09_output.schema.json` plus the SB9 invariants, without a JSON
Schema library.

`check_output(output)` returns the ids and texts of every rule that fails; an empty list means the output obeys the contract. The tests also validate every
output against a copy of the JSON Schema with `jsonschema` (test dependency only). These rules are what keeps a wrong direction from reaching Step 11:
an abstention carries no offered row, a LoF-only set blocks both reduction rows, a GoF or DN set blocks both augmentation rows, a hold never lets a
modality through.
"""

from __future__ import annotations

from typing import Any, Mapping

from .lint import DESIGN_KEYS, FORBIDDEN_KEYS, walk
from .vocab import (
    ABSTENTION_CODES,
    DECISIONS,
    DIRECTIONS,
    EVIDENCE_LEVELS,
    GUARANTEES,
    LICENCE_CLASSES,
    NEG_CLAIMS,
    NEG_CONSEQUENCES,
    NEG_STATUSES,
    REASONS,
    RESOLVE_ACTIONS,
    RESOURCE_FIELDS,
    ROWS,
    SB9_BLOCKS,
    STRENGTHS,
)

WITH_EVIDENCE_LIST = (
    "MECHANISM_UNKNOWN",
    "MECHANISM_CONFLICT",
    "MECHANISM_INCONSISTENT_WITH_S04",
    "CALIBRATION_TOO_SMALL",
    "VALIDITY_CONFLICT",
    "VALIDITY_LIMITED_OR_BELOW",
    "S09D-NOT_REPLAYABLE",
)
REQUIRED = ("case_id", "target", "decision", "direction", "mechanism", "modalities", "negative_evidence", "abstentions", "resources", "risk_ledger", "handoff")


class ContractViolation(ValueError):
    """An output broke the contract; the message lists every failed rule."""


def _offered(modalities: Mapping[str, Any]) -> set[str]:
    return set(modalities["supported"]) | {c["id"] for c in modalities["conditional"]}


def check_output(out: Mapping[str, Any]) -> list[str]:
    """Every contract rule that the output breaks, as `id: text` strings."""
    bad: list[str] = []
    missing = [k for k in REQUIRED if k not in out]
    if missing:
        return [f"C-01: missing keys {missing}"]
    decision, direction, mech, mods = out["decision"], out["direction"], out["mechanism"], out["modalities"]
    mset = set(mech["set"])
    if decision not in DECISIONS or direction not in DIRECTIONS:
        bad.append("C-02: decision or direction outside the closed list")
    if decision == "abstain":
        if direction != "undetermined" or mods["supported"] or mods["conditional"] or mods["blocked"] or not out["abstentions"]:
            bad.append("C-03: an abstention needs direction undetermined, no offered or blocked row, and an abstention record")
        s11 = out["handoff"]["s11"]
        if s11["mode"] != "none" or s11["direction"] != "undetermined":
            bad.append("C-03: an abstention hands S11 mode none and direction undetermined")
        if "reach_map" in out or "oligo_criteria" in out:
            bad.append("C-15: reach_map and oligo_criteria are absent when S09 abstains (I6)")
    else:
        if direction not in ("increase", "decrease") or not mech["set"]:
            bad.append("C-04: a decision other than abstain needs a direction and a non-empty set")
        if out["handoff"]["s11"]["mode"] != "direction_conditioned":
            bad.append("C-04: the S11 hand-off is direction_conditioned")
        if "LoF" in mset and mset & {"GoF", "DN"}:
            bad.append("C-05: a set with LoF and GoF or DN must abstain")
        if mset == {"LoF"}:
            if (
                direction != "increase"
                or not {"allele_selective_reduction", "total_reduction"} <= set(mods["blocked"])
                or _offered(mods) & {"allele_selective_reduction", "total_reduction"}
            ):
                bad.append("C-06: a LoF-only set increases, blocks both reduction rows and offers neither")
        if mset and mset <= {"GoF", "DN"}:
            if (
                direction != "decrease"
                or not {"augment_or_replace", "potentiate_correct_readthrough"} <= set(mods["blocked"])
                or _offered(mods) & {"augment_or_replace", "potentiate_correct_readthrough"}
            ):
                bad.append("C-07: a GoF or DN set decreases, blocks both augmentation rows and offers neither")
        if decision == "no_modality_fit" and _offered(mods):
            bad.append("C-08: no_modality_fit offers no row")
        if decision in ("proceed", "proceed_with_flags") and not _offered(mods):
            bad.append("C-09: proceed needs a supported or conditional row")
    if _offered(mods) & set(mods["blocked"]):
        bad.append("C-06: an offered row is also blocked")
    for ev in mech["evidence"]:
        if ev["level"] not in EVIDENCE_LEVELS or ev["strength"] not in STRENGTHS:
            bad.append("C-10: evidence level or strength outside the closed list")
        if ev["level"] == "drug_precedent" and ev["used"]:
            bad.append("C-10: a drug-precedent row (class C) is never used")
    for neg in out["negative_evidence"]:
        if neg["claim"] not in NEG_CLAIMS or neg["status"] not in NEG_STATUSES or neg["consequence"] not in NEG_CONSEQUENCES:
            bad.append("C-19: negative evidence outside the closed lists")
        if neg["status"] in ("CONFIRMED_ABSENT", "CONFLICT") and not neg["scope"]["resources"]:
            bad.append("C-11: CONFIRMED_ABSENT and CONFLICT name at least one resource")
        if neg["status"] == "CONFIRMED_ABSENT" and any(r["pin"] in ("", "UNPINNED") for r in neg["scope"]["resources"]):
            bad.append("C-11: CONFIRMED_ABSENT needs every pin recorded")
    sap = out.get("share_alike_panel")
    if sap is not None and (sap.get("licence_class") != "C" or sap.get("excluded_from_verdict") is not True):
        bad.append("C-12: the share-alike panel is class C and excluded from the verdict")
    ledger = out["risk_ledger"]
    if ledger["stage"] != "S09" or ledger["guarantee"] not in GUARANTEES:
        bad.append("C-13: risk ledger stage or guarantee")
    if ledger["guarantee"] == "class_conditional" and (not isinstance(ledger.get("n_cal"), dict) or ledger.get("q_hat") is None):
        bad.append("C-13: a class-conditional guarantee carries n_cal and q_hat")
    if ledger["guarantee"] != "class_conditional" and ledger["alpha_spent"] is not None:
        bad.append("C-13: alpha_spent is null without a coverage guarantee")
    for res in out["resources"]:
        if set(res) != set(RESOURCE_FIELDS) or res["licence_class"] not in LICENCE_CLASSES:
            bad.append("C-14: a resource has the six fields and a class A to D")
    for ab in out["abstentions"]:
        if ab["code"] not in ABSTENTION_CODES or ab["reason"] not in REASONS:
            bad.append("C-17: abstention code or reason outside the closed list")
        if any(r["action"] not in RESOLVE_ACTIONS for r in ab["resolves_with"]):
            bad.append("C-17: resolves_with action outside the closed list (SG-7)")
        if len(ab["resolves_with"]) > 3 or (not ab["resolves_with"] and ab["code"] in WITH_EVIDENCE_LIST):
            bad.append("C-17: resolves_with holds one to three rows where the code has typed evidence (SB9 X3)")
    if mods.get("facts", {}).get("delivery_feasible") is False:
        bad.append("C-18: delivery_feasible is true or null, never false (I2)")
    for name in SB9_BLOCKS:
        if name in out and not isinstance(out[name], dict):
            bad.append(f"C-16: {name} is an object")
    for path, kind, item in walk(out):
        if kind == "key" and isinstance(item, str) and (item.lower() in FORBIDDEN_KEYS or item.lower() in DESIGN_KEYS):
            bad.append(f"C-20: forbidden key at {path}")
    for row in (mods["supported"], mods["not_applicable"], mods["blocked"], mods["not_offered"]):
        if any(r not in ROWS for r in row):
            bad.append("C-21: a modality row outside the table")
    return bad


def assert_valid(out: Mapping[str, Any]) -> None:
    """Raise `ContractViolation` listing every failed rule."""
    bad = check_output(out)
    if bad:
        raise ContractViolation("; ".join(bad))
