"""The Step 1 stage hook: how the stored expected output of a demo case is derived from the Step 1 engine's result (SL11 sections 2 and 4.2; backlog B7).

`project_step1` is the projection of `sl11_expected_output.py` (SL11_examples), ported: it keeps the top five diseases, the rank of the source disease and
of any id with the same name, the top-1 posterior and margin, the open-world result and the three best next findings, rounded as the stored file is.
It reads the engine's result dictionary and a demo case; it imports no engine, so a test or a tool passes the repository's `Engine` in.

`Step1Expected` is an **integration shim**: the stored record is the engine's output trimmed for replay, not an output model that the S01 spec defines
(S01 section 2 is built by `genoarch_phenotyping`, whose typed outputs describe the text-to-HPO steps, not the ranking).
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from .manifest import FieldRuleSpec

STAGE = "phenotype_rank"  # A10 section 2.2 stage name for Step 1
SPEC = "S01"
EXPECTED_SUFFIX = "expected_step1"

# Tolerances are the package's own pick (UNVERIFIED): two units of the last stored digit of each rounded value (4, 4 and 3 decimals).
POSTERIOR_TOL = 0.0002
EIG_TOL = 0.002


def step1_field_rules() -> list[FieldRuleSpec]:
    """The per-field comparison rules of a Step 1 expectation: ids, ranks, flags and settings exactly; rounded numbers within the tolerances above."""
    rules: list[FieldRuleSpec] = [
        FieldRuleSpec(path="case_id", rule="exact"),
        FieldRuleSpec(path="spec_hash", rule="exact"),
        FieldRuleSpec(path="index", rule="exact"),
        FieldRuleSpec(path="settings", rule="exact"),
    ]
    for i in range(5):
        rules.append(FieldRuleSpec(path=f"top5[{i}].id", rule="exact"))
        rules.append(FieldRuleSpec(path=f"top5[{i}].posterior", rule="abs_tol", abs_tol=POSTERIOR_TOL))
    rules += [
        FieldRuleSpec(path="source_disease_ranks_same_name_ids", rule="exact"),
        FieldRuleSpec(path="uncertainty.top1_posterior", rule="abs_tol", abs_tol=POSTERIOR_TOL),
        FieldRuleSpec(path="uncertainty.top1_margin", rule="abs_tol", abs_tol=POSTERIOR_TOL),
        FieldRuleSpec(path="uncertainty.open_world.abstain", rule="exact"),
        FieldRuleSpec(path="uncertainty.open_world.p_value", rule="abs_tol", abs_tol=POSTERIOR_TOL),
    ]
    for i in range(3):
        rules.append(FieldRuleSpec(path=f"next_phenotypes_top3[{i}].id", rule="exact"))
        rules.append(FieldRuleSpec(path=f"next_phenotypes_top3[{i}].eig_bits", rule="abs_tol", abs_tol=EIG_TOL))
    return rules


def project_step1(result: Mapping[str, Any], case: Mapping[str, Any], index_meta: Mapping[str, Any]) -> dict[str, Any]:
    """Trim and round a Step 1 engine result into the stored expectation shape. `case` is the demo-case dictionary; `index_meta` the index's `meta`."""
    label = str(case["known_answer"]["disease"]["label"]).strip().lower()
    ranks = {r["id"]: r["rank"] for r in result["diseases"] if str(r.get("name", "")).strip().lower() == label}
    open_world = result["uncertainty"]["open_world"]
    return {
        "_label": (
            f"ENGINE OUTPUT on the SYNTHETIC case {case['case_id']} (not a person). Stored as the expectation for tutorial replay. "
            "Values are rounded; the engine lists its top 20 diseases. Research use only."
        ),
        "case_id": case["case_id"],
        "spec_hash": case["spec_hash"],
        "engine": result["engine"],
        "index": {"hpo_release": index_meta["ontology_version"], "annotation_release": index_meta["annotation_header"]["version"]},
        "settings": {k: result["settings"][k] for k in ("mode", "universe", "alpha", "null_samples", "calibrated")},
        "top5": [{"rank": r["rank"], "id": r["id"], "name": r["name"], "posterior": round(r["posterior"], 4)} for r in result["diseases"][:5]],
        "source_disease_ranks_same_name_ids": ranks,
        "uncertainty": {
            "top1_posterior": round(result["uncertainty"]["top1_posterior"], 4),
            "top1_margin": round(result["uncertainty"]["top1_margin"], 4),
            "open_world": {
                "p_value": round(open_world["p_value"], 4),
                "alpha": open_world["alpha"],
                "samples": open_world["samples"],
                "abstain": open_world["abstain"],
            },
        },
        "next_phenotypes_top3": [{"id": n["id"], "name": n["name"], "eig_bits": round(n["eig_bits"], 3)} for n in result["next_phenotypes"][:3]],
    }
