#!/usr/bin/env python3
"""S09 reference implementation. SYNTHETIC inputs only; no real patient data.

Part 1: the deterministic modality-fit rule table and its safety invariants.
Part 2: the class-conditional (Mondrian) split-conformal rule for mechanism sets.
Standard library only.  Run:  python3 -I modality_fit.py
Research use only.  The table is a draft for expert review, not a clinical rule set.
"""
import math
from itertools import combinations

CLASSES = ("LoF", "GoF", "DN")
SIGN = {"LoF": "increase", "GoF": "decrease", "DN": "decrease"}

# '+' indicated subject to conditions, 'x' blocked, '-' no rule (not offered, not blocked)
TABLE = {
    "augment_or_replace":              {"LoF": "+", "GoF": "x", "DN": "x"},
    "potentiate_correct_readthrough":  {"LoF": "+", "GoF": "x", "DN": "x"},
    "redirect_splicing":               {"LoF": "+", "GoF": "-", "DN": "-"},
    "allele_selective_reduction":      {"LoF": "x", "GoF": "+", "DN": "+"},
    "total_reduction":                 {"LoF": "x", "GoF": "+", "DN": "+"},
    "substrate_or_pathway_offset":     {"LoF": "+", "GoF": "+", "DN": "-"},
}
CONDITIONS = {
    "augment_or_replace":             ["delivery_feasible", "coding_sequence_fits_vector"],
    "potentiate_correct_readthrough": ["residual_protein_or_premature_stop"],
    "redirect_splicing":              ["variant_alters_splicing_with_evidence", "frame_preserved_if_skipping"],
    "allele_selective_reduction":     ["heterozygous", "mutant_allele_distinguishable"],
    "total_reduction":                ["partial_loss_tolerated"],
    "substrate_or_pathway_offset":    ["pathway_context_available"],
}


def fit(mech_set, facts=None):
    """mech_set: subset of CLASSES.  facts: {condition: True|False|None}; missing means unknown."""
    facts = facts or {}
    s = set(mech_set)
    if not s:
        return {"decision": "abstain", "code": "MECHANISM_UNKNOWN"}
    if len({SIGN[c] for c in s}) > 1:
        return {"decision": "abstain", "code": "MECHANISM_CONFLICT"}
    out = {"direction": SIGN[next(iter(s))], "supported": [], "conditional": [], "not_applicable": [],
           "blocked": [], "not_offered": []}
    for row, by_class in TABLE.items():
        syms = {by_class[c] for c in s}
        if "x" in syms:                                  # blocked if ANY admissible mechanism blocks it
            out["blocked"].append(row)
        elif syms == {"+"}:                              # offered only if EVERY admissible mechanism indicates it
            vals = [facts.get(k) for k in CONDITIONS[row]]
            if any(v is False for v in vals):
                out["not_applicable"].append(row)
            elif all(v is True for v in vals):
                out["supported"].append(row)
            else:
                out["conditional"].append({"id": row, "unmet": [k for k, v in zip(CONDITIONS[row], vals) if v is not True]})
        else:
            out["not_offered"].append(row)
    out["decision"] = "proceed" if (out["supported"] or out["conditional"]) else "no_modality_fit"
    return out


def all_sets():
    for r in range(0, len(CLASSES) + 1):
        for c in combinations(CLASSES, r):
            yield frozenset(c)


def check_invariants():
    n = 0
    results = {s: fit(s, {k: True for ks in CONDITIONS.values() for k in ks}) for s in all_sets()}
    for s, r in results.items():
        n += 1
        if not s:
            assert r["code"] == "MECHANISM_UNKNOWN"
        elif "LoF" in s and s & {"GoF", "DN"}:
            assert r["decision"] == "abstain" and r["code"] == "MECHANISM_CONFLICT", s
        else:
            offered = set(r["supported"]) | {c["id"] for c in r["conditional"]}
            assert not (offered & set(r["blocked"])), s                                   # I1
            if s == {"LoF"}:                                                              # I2
                assert {"allele_selective_reduction", "total_reduction"} <= set(r["blocked"]), s
                assert not (offered & {"allele_selective_reduction", "total_reduction"}), s
            if s <= {"GoF", "DN"}:                                                        # I3
                assert {"augment_or_replace", "potentiate_correct_readthrough"} <= set(r["blocked"]), s
                assert not (offered & {"augment_or_replace", "potentiate_correct_readthrough"}), s
    for a in results:                                                                     # I5 monotonicity
        for b in results:
            if a and b and a <= b and results[a]["decision"] != "abstain" and results[b]["decision"] != "abstain":
                assert set(results[a]["blocked"]) <= set(results[b]["blocked"]), (a, b)
                assert set(results[b]["supported"]) <= set(results[a]["supported"]), (a, b)
    return n


# ---- Part 2: class-conditional split conformal for the mechanism set --------------------------
def quantile_index(n, alpha):
    return math.ceil((n + 1) * (1 - alpha))


def qhat(scores, alpha):
    """scores: calibration nonconformity scores of ONE true class.  inf if too few points."""
    n = len(scores)
    k = quantile_index(n, alpha)
    return math.inf if k > n else sorted(scores)[k - 1]


def min_calibration_n(alpha):
    return math.ceil(1 / alpha - 1)


def prediction_set(p_hat, q):
    """p_hat: {class: prob}; q: {class: qhat}.  Class kept if 1 - p <= q[class]."""
    return {c for c in CLASSES if 1 - p_hat[c] <= q[c]}


if __name__ == "__main__":
    print("subsets checked:", check_invariants(), "; invariants I1-I5 hold")
    for a in (0.05, 0.10, 0.20):
        brute = min(n for n in range(1, 200) if quantile_index(n, a) <= n)
        assert brute == min_calibration_n(a)
        print(f"alpha={a}: smallest calibration n per class with a finite threshold = {brute}")
    print(fit({"LoF"}, {"delivery_feasible": True}))
    print(fit({"GoF", "DN"}, {"heterozygous": True, "mutant_allele_distinguishable": None}))
    print(fit({"LoF", "GoF"}))
