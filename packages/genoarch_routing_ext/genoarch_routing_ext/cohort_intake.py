"""SB7-07: cohort intake for 8e from the Step 3 and Step 4 outputs, with the consent and relatedness filters (SB7 section 4 8e and 7; backlog row 07; OWNER D4).

Built under DEFAULT_ASSUMED SB7-D4: a LOCAL, single-account cohort. Hosted pooling needs a consent registry (G01-002) and counsel and conflicts with the
process-and-discard stance (A9), so that value of the setting gives a SKIPPED output that says so.

Integration shims (marked in the README): a case's `hits` stand in for the S03 output and a kinship pair for the S16 and Step 2 relatedness rows. The
rule "a hit
qualifies when it is a de novo call that passed the S03 filters" is an IMP66 reading (the specification names the input `qualifying` without the rule).

Filters: a family whose `data_linkage` is not `yes` is left out and counted (consent, check E2). Pairs of included families whose kinship class (the
degree classes
of `genoarch_pedigree.kinship_class`) is in the setting's `related_classes` are FLAGGED, not removed: the specification says related families are
flagged (section 7).
The default classes are an IMP66 pick (UNVERIFIED). A case reference is an opaque token; no case id or date enters the output.
"""

from __future__ import annotations

from typing import Any, Dict, List, Mapping, Optional, Sequence

from genoarch_pedigree.kinship import kinship_class
from genoarch_routing.cohort import FAMILIES, LINKAGE, run_cohort
from genoarch_routing.common import RoutingError, seal

from .common_ext import ext_output
from .settings import DEFAULT_COHORT, CohortPolicy
from .shims import S03Hit, S16KinshipPair

SKIP_NOTE = "hosted pooling needs a consent registry (G01-002) and counsel and conflicts with A9; it is not built"


def qualifying_hits(hits: Sequence[S03Hit]) -> List[Dict[str, str]]:
    """The `qualifying` list of 8e for one case: hits that are de novo calls and passed the S03 filters (IMP66
    reading, UNVERIFIED), as `{gene_symbol, kind}`."""
    out = []
    for hit in hits:
        if not isinstance(hit.get("gene_symbol"), str) or not hit["gene_symbol"] or not isinstance(hit.get("kind"), str):
            raise RoutingError("a hit has no gene symbol or no kind")
        if hit.get("de_novo") is True and hit.get("filters_passed") is True:
            out.append({"gene_symbol": hit["gene_symbol"], "kind": hit["kind"]})
    return out


def related_pairs(pairs: Sequence[S16KinshipPair], included: Sequence[str], policy: CohortPolicy = DEFAULT_COHORT) -> List[Dict[str, Any]]:
    """Pairs of included cases whose kinship falls in one of the policy's degree classes: `{a, b, class}` sorted.

    A pair with a case that is not in the included list is ignored (a family that was left out is not flagged). A kinship that is not a number is refused.
    """
    known = set(included)
    flagged = []
    for pair in pairs:
        if pair["a"] not in known and pair["b"] not in known:
            continue
        if not (isinstance(pair.get("kinship"), (int, float)) and not isinstance(pair.get("kinship"), bool)):
            raise RoutingError("a kinship value is not a number")
        if pair["a"] in known and pair["b"] in known:
            degree = kinship_class(float(pair["kinship"]))
            if degree in policy.related_classes:
                a, b = sorted((pair["a"], pair["b"]))
                flagged.append({"a": a, "b": b, "class": degree})
    return sorted(flagged, key=lambda row: (row["a"], row["b"]))


def intake(
    cohort_id: str,
    cases: Sequence[Mapping[str, Any]],
    kinship_pairs: Sequence[S16KinshipPair],
    *,
    expected_per_family: Mapping[str, float],
    params: Mapping[str, Any],
    policy: CohortPolicy = DEFAULT_COHORT,
) -> Dict[str, Any]:
    """Filter the cases, flag related families and build the 8e input. Returns `{"output": sealed intake summary, "eight_e_input": dict or None}`.

    Case fields: `case_ref`, `family` (trio, duo, singleton), `data_linkage` (yes, no, unknown), `hits`. The `eight_e_input` is local working data
    (it holds case
    references) and is not part of the sealed output. Hosted pooling returns SKIPPED and no input.
    """
    notes = [policy.note("SB7-07")]
    if policy.locality != "local_single_account":
        return {"output": ext_output("SKIPPED", notes, intake=None, skipped_reason=SKIP_NOTE), "eight_e_input": None}
    refs = [case.get("case_ref") for case in cases]
    if len(set(refs)) != len(refs) or any(not isinstance(r, str) or not r.startswith("cr_") for r in refs):
        raise RoutingError("case references are missing, repeated or not opaque cr_ tokens")
    for case in cases:
        if case.get("family") not in FAMILIES or case.get("data_linkage") not in LINKAGE:
            raise RoutingError("a case has a family type or a data_linkage value outside the closed lists")
    included = [case for case in cases if case["data_linkage"] == "yes"]
    by_value = {value: sum(1 for case in cases if case["data_linkage"] == value) for value in LINKAGE}
    flagged = related_pairs(kinship_pairs, [case["case_ref"] for case in included], policy)
    summary = {
        "cohort_id": cohort_id,
        "locality": policy.locality,
        "cases_in": len(cases),
        "families_in": len(included),
        "excluded": {"no_linkage": len(cases) - len(included), "by_value": by_value},
        "related_pairs": flagged,
        "related_policy": "flag",
        "related_classes": list(policy.related_classes),
    }
    eight_e = {
        "cohort_id": cohort_id,
        "expected_per_family": dict(expected_per_family),
        "params": dict(params),
        "cases": [
            {"case_id": case["case_ref"], "family": case["family"], "data_linkage": case["data_linkage"], "qualifying": qualifying_hits(case.get("hits", []))}
            for case in cases
        ],
    }
    return {"output": ext_output("ANSWERED", notes, intake=summary), "eight_e_input": eight_e}


def run_intake_and_test(
    cohort_id: str,
    cases: Sequence[Mapping[str, Any]],
    kinship_pairs: Sequence[S16KinshipPair],
    *,
    expected_per_family: Mapping[str, float],
    params: Mapping[str, Any],
    pins: Sequence[Mapping[str, Any]] = (),
    knowledge_asof: Optional[str] = None,
    policy: CohortPolicy = DEFAULT_COHORT,
) -> Dict[str, Any]:
    """Intake, then the native 8e test of `genoarch_routing.run_cohort`. Returns the cohort output with the intake summary and the SB7-D4 label
    added, re-sealed.

    Hosted pooling returns the SKIPPED intake output unchanged. The related-family flags sit beside the gene results; they do not change them.
    """
    built = intake(cohort_id, cases, kinship_pairs, expected_per_family=expected_per_family, params=params, policy=policy)
    if built["eight_e_input"] is None:
        return built["output"]
    result = dict(run_cohort(built["eight_e_input"], pins=pins, knowledge_asof=knowledge_asof))
    result["intake"] = built["output"]["intake"]
    result["default_assumed"] = built["output"]["default_assumed"]
    return seal(result)
