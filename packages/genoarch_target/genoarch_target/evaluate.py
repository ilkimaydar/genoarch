"""Evaluation harness skeleton for S09 (backlog B12, S09 section 8, acceptance tests AT1 to AT6).

What runs here is arithmetic and checks on synthetic inputs, so the harness can be tested offline. What it does NOT do: it has no held-out gene set, no
family-disjoint or time-split folds and no label permutation source, so AT2 and AT3 can only be computed once a person supplies those labels (NOT
BUILT; the owner
supplies the labelled set in S09 backlog B8). Every function says what it measured; none turns a missing measurement into a pass.
"""

from __future__ import annotations

from typing import Any, Callable, Mapping, Sequence

from .conformal import coverage_floor
from .contract import check_output
from .modality import all_sets, check_invariants
from .resources import taint_findings
from .vocab import CLASSES

MIN_CLASS_N = 50  # S09 section 8, AT2: a class is scored from 50 held-out genes


def at1_rules() -> dict[str, Any]:
    """AT1 part one: zero rule violations over all 8 subsets of {LoF, GoF, DN} (the second part, rejection of broken outputs, is in the contract tests)."""
    checked = check_invariants()  # raises AssertionError on the first broken rule; it returns the number of subsets it checked
    return {"subsets": len(list(all_sets())), "subsets_checked": checked, "violations": 0}


def at2_band(alpha: float, held_out: Mapping[str, tuple[int, int]]) -> dict[str, Any]:
    """AT2: for each class with at least 50 held-out genes, coverage must be at least 1 - alpha - 2 sqrt(alpha (1 - alpha) / n).

    `held_out` maps a class to (genes, genes whose true class was inside the prediction set). A class below 50 genes is reported as `not_scored`,
    never as a pass.
    """
    rows: dict[str, Any] = {}
    for cls in CLASSES:
        n, covered = held_out.get(cls, (0, 0))
        if n < MIN_CLASS_N:
            rows[cls] = {"n": n, "status": "not_scored"}
            continue
        floor = coverage_floor(alpha, n)
        rows[cls] = {"n": n, "coverage": covered / n, "floor": floor, "status": "pass" if covered / n >= floor else "fail"}
    return {"alpha": alpha, "classes": rows, "failed": [c for c, r in rows.items() if r["status"] == "fail"]}


def at3_rates(real: Sequence[Mapping[str, Any]], permuted: Sequence[Mapping[str, Any]], min_abstain: float = 0.9) -> dict[str, Any]:
    """AT3: on label-permuted genes the abstain or conflict rate is at least 0.9 (my pick in the spec) and the singleton rate is below the real-data rate.
    The inputs are lists of outputs; an empty list is `not_scored`."""
    if not real or not permuted:
        return {"status": "not_scored"}

    def rates(items: Sequence[Mapping[str, Any]]) -> tuple[float, float]:
        abstained = sum(1 for o in items if o["decision"] == "abstain") / len(items)
        singles = sum(1 for o in items if o["decision"] != "abstain" and len(o["mechanism"]["set"]) == 1) / len(items)
        return abstained, singles

    abstain_real, single_real = rates(real)
    abstain_perm, single_perm = rates(permuted)
    ok = abstain_perm >= min_abstain and single_perm < single_real
    return {
        "status": "pass" if ok else "fail",
        "abstain_rate_permuted": abstain_perm,
        "singleton_rate_permuted": single_perm,
        "singleton_rate_real": single_real,
        "abstain_rate_real": abstain_real,
    }


def at4_fault_injection(
    run: Callable[[str], Mapping[str, Any]], faults: Sequence[str] = ("http_error", "empty_body", "probe_tractability_conflict")
) -> dict[str, Any]:
    """AT4: zero CONFIRMED_ABSENT in the fault-injection fixtures. `run(fault)` returns an output made with that fault injected."""
    confirmed = {f: sum(1 for n in run(f)["negative_evidence"] if n["status"] == "CONFIRMED_ABSENT") for f in faults}
    return {"faults": list(faults), "confirmed_absent": confirmed, "status": "pass" if not any(confirmed.values()) else "fail"}


def at5_determinism(run: Callable[[], Mapping[str, Any]], repeats: int = 2) -> dict[str, Any]:
    """AT5: the same input, as-of date and pins give byte-identical output."""
    from .cli import dump

    texts = {dump([run()]) for _ in range(repeats)}
    return {"repeats": repeats, "distinct_outputs": len(texts), "status": "pass" if len(texts) == 1 else "fail"}


def at6_taint(outputs: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """AT6: no class C field in features, verdict or ledger (the features list is checked by the S09 feature-name test)."""
    findings = [f for o in outputs for f in taint_findings(o)]
    return {"findings": findings, "status": "pass" if not findings else "fail"}


def direction_safety(outputs: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """The safety rate that matters most: outputs whose offered rows sit on the wrong side of the direction, or that offer anything while abstaining."""
    wrong = [o["target"]["gene"].get("symbol", "?") for o in outputs if check_output(o)]
    return {"outputs": len(outputs), "contract_violations": wrong, "status": "pass" if not wrong else "fail"}


def summary(outputs: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Counts a person reads first: decisions, abstention codes, singleton, set sizes. No accuracy claim is made here."""
    counts: dict[str, int] = {}
    codes: dict[str, int] = {}
    for o in outputs:
        counts[o["decision"]] = counts.get(o["decision"], 0) + 1
        for a in o["abstentions"]:
            codes[a["code"]] = codes.get(a["code"], 0) + 1
    sizes = sorted({len(o["mechanism"]["set"]) for o in outputs})
    return {"n": len(outputs), "decisions": dict(sorted(counts.items())), "abstention_codes": dict(sorted(codes.items())), "set_sizes": sizes}
