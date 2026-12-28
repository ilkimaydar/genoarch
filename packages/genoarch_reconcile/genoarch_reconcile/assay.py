"""6a functional assay data intake: does an assay result held for a variant meet the ClinGen functional-evidence rules (Brnich 2019), and at what
maximum strength? The result is an unconfirmed draft for S04's `user_evidence` (SB5 sections 1, 4 and 5).

Rules, not statistics: no strength without plate-level controls, replicates and independently classified variant controls unless a person attests
the dynamic range; the best-validated consistent assay sets the strength and strengths are never summed; a draft needs a person's attestation that
every held result was entered, and is never confirmed here. It never specifies, plans or runs an experiment.
"""
from __future__ import annotations

import math
from collections.abc import Sequence
from datetime import date
from typing import Any, Optional

from . import constants as C
from .models_sb5 import AssayControls, Assessment, OddsPath, S04UserEvidenceDraft, S6aAssay, S6aInput, S6aOutput
from .reconcile import _slot

MESSAGES = {  # wording of the synthetic SB5 examples (SB5 section 5 gives the first in full); owner wording review is pending (SB5-04)
    "NO_VALIDATED_CONTROLS": "This assay result cannot be turned into an evidence strength: it lacks {what}. Without validated controls it is shown as "
                             "context only. Evidence that could resolve it: variant controls classified independently of this assay, with replicates.",
    "MECHANISM_MISMATCH": "The assay does not model the disease mechanism recorded for {gene}, so no strength is given.",
    "ASSAY_CLASS_NOT_APPLICABLE": "The assay class is not marked applicable to this variant type, so no strength is given.",
    "VARIANT_NOT_MAPPABLE": "The patient variant could not be mapped to the assay's coordinate frame ({basis}), so the result was not attached to it.",
    "CIRCULAR_CONTROLS": "The control variants were not shown to be classified independently of this assay, so no strength is given.",
    "LICENCE_GATE": "The licence of this data set ({licence}) does not allow a hosted copy; use a local copy or a licence that permits it.",
    "RESULT_AFTER_ASOF": "The result is dated {date}, after the knowledge date of this run, so it is not used.",
    "ODDSPATH_MISMATCH": "The supplied OddsPath differs from the value recomputed from the control counts ({plain}).",
    "AWAITING_ATTESTATION": "A person has not yet confirmed the mechanism, assay class and control independence; no draft is produced.",
}


def oddspath_band(x: float) -> tuple[Optional[str], str]:
    """Brnich 2019 Table 3 as written in SB5 section 4: (direction, strength). Equality at each edge is the spec's own pick: BS3 edges are strict
    below, the indeterminate range is closed at 0.48 and 2.1, PS3 edges are strict above."""
    e = C.ODDSPATH_EDGES
    if x < e["BS3_strong"]:
        return "BS3", "Strong"
    if x < e["BS3_moderate"]:
        return "BS3", "Moderate"
    if x < e["BS3_supporting"]:
        return "BS3", "Supporting"
    if x <= e["indeterminate_high"]:
        return None, "none"
    if x > e["PS3_very_strong"]:
        return "PS3", "Very Strong"
    if x > e["PS3_strong"]:
        return "PS3", "Strong"
    if x > e["PS3_moderate"]:
        return "PS3", "Moderate"
    return "PS3", "Supporting"


def band_text(direction: Optional[str], strength: str) -> str:
    return "indeterminate" if direction is None else f"{direction} {strength}"


def _odds(p2: float, p1: float) -> float:
    if p2 >= 1.0:
        return math.inf
    if p2 <= 0.0:
        return 0.0
    return p2 * (1 - p1) / ((1 - p2) * p1)


def oddspath_values(c: AssayControls, result: str, p1: Optional[float] = None) -> tuple[Optional[float], Optional[float]]:
    """(plain, conservative) OddsPath = P2(1-P1)/((1-P2)P1) for the result class. P1 is the share of pathogenic controls unless supplied; P2 is the
    share of pathogenic controls among those scoring like this result. Conservative adds one misclassified control to that class. Brnich's exact
    +1 convention sits in an additional file that was not read (UNVERIFIED), so this is the spec's reading."""
    n_path = c.n_p_abnormal + c.n_p_normal
    n_ben = c.n_b_abnormal + c.n_b_normal
    if n_path == 0 or n_ben == 0 or result == "indeterminate":
        return None, None
    prior = n_path / (n_path + n_ben) if p1 is None else p1
    if result == "abnormal":
        a, b = c.n_p_abnormal, c.n_b_abnormal
        if a + b == 0:
            return None, None
        return _odds(a / (a + b), prior), _odds(a / (a + b + 1), prior)
    a, b = c.n_p_normal, c.n_b_normal
    if a + b == 0:
        return None, None
    return _odds(a / (a + b), prior), _odds((a + 1) / (a + b + 1), prior)


def _abstain(a: S6aAssay, code: str, **kw: Any) -> Assessment:
    return Assessment(assay_id=a.assay_id, abstained=True, code=code, message=MESSAGES[code].format(**kw))


def assess_assay(a: S6aAssay, asof: date, hosted_copy: bool = False) -> Assessment:
    """One assay against the rules, in a fixed order: date, licence, mapping, attestations, controls, circularity, then the strength."""
    c = a.controls
    if a.result_date > asof:
        return _abstain(a, "RESULT_AFTER_ASOF", date=a.result_date.isoformat())
    if hosted_copy and a.licence not in C.HOSTED_LICENCES:
        return _abstain(a, "LICENCE_GATE", licence=a.licence)
    if a.mapping.status != "exact":
        return _abstain(a, "VARIANT_NOT_MAPPABLE", basis=a.mapping.basis)
    if not a.attest.human_confirmed:
        return _abstain(a, "AWAITING_ATTESTATION")
    if not a.attest.mechanism_match:
        return _abstain(a, "MECHANISM_MISMATCH", gene=_slot(a.gene, "gene from the input"))
    if not a.attest.assay_class_applicable:
        return _abstain(a, "ASSAY_CLASS_NOT_APPLICABLE")
    n_var = c.n_p_abnormal + c.n_p_normal + c.n_b_abnormal + c.n_b_normal
    missing = [name for name, ok in (("plate-level negative control", c.plate_negative), ("plate-level positive control", c.plate_positive),
                                      ("replicates", c.replicates), ("variant controls", n_var > 0)) if not ok]
    if missing and not c.dynamic_range_attested:
        return _abstain(a, "NO_VALIDATED_CONTROLS", what=", ".join(missing))
    if not a.attest.controls_independent:
        return _abstain(a, "CIRCULAR_CONTROLS")
    if a.result == "indeterminate":
        return Assessment(assay_id=a.assay_id, abstained=False, flags=["INDETERMINATE_RESULT"])
    direction = "PS3" if a.result == "abnormal" else "BS3"
    plain, conservative = oddspath_values(c, a.result, a.p1_prior)
    concordance = (c.n_p_abnormal + c.n_b_normal) / n_var if n_var else None
    flags: list[str] = []
    odds = None
    if plain is not None and conservative is not None:
        odds = OddsPath(plain=None if math.isinf(plain) else round(plain, 4), conservative=None if math.isinf(conservative) else round(conservative, 4),
                        band_plain=band_text(*oddspath_band(plain)), band_conservative=band_text(*oddspath_band(conservative)))
    if a.route == "oddspath":
        if plain is None or conservative is None:
            return _abstain(a, "NO_VALIDATED_CONTROLS", what="control counts for the OddsPath calculation")
        if a.oddspath_supplied is not None and not math.isinf(plain) and abs(a.oddspath_supplied - plain) > C.ODDSPATH_MISMATCH_TOLERANCE * plain:
            return _abstain(a, "ODDSPATH_MISMATCH", plain=f"{plain:.3g}")
        d1, s1 = oddspath_band(plain)
        d2, s2 = oddspath_band(conservative)
        pick = (d1, s1) if C.STRENGTH_RANK[s1] <= C.STRENGTH_RANK[s2] else (d2, s2)  # the lower band is kept
        if pick[0] != direction:
            strength = "none"
            flags.append("ODDSPATH_DIRECTION_MISMATCH")
        else:
            strength = pick[1]
        route = "oddspath"
    else:
        strength = "Supporting" if n_var <= C.CONTROL_COUNT_SUPPORTING_MAX else "Moderate"
        if strength == "Moderate" and (concordance is None or concordance < C.CONCORDANCE_CAP):
            strength = "Supporting"
            flags.append("LOW_CONCORDANCE_CAP")
        route = "control_count"
    shown = None if concordance is None else round(concordance, 4)
    if strength == "none":
        return Assessment(assay_id=a.assay_id, abstained=False, strength="none", route=route, oddspath=odds, concordance=shown, flags=flags)
    return Assessment(assay_id=a.assay_id, abstained=False, direction=direction, strength=strength, route=route, oddspath=odds, concordance=shown,
                      flags=flags)


def stack(assessments: Sequence[Assessment]) -> dict[str, Any]:
    """No summing across assays (SB5 section 4, 6a item 3): the best-validated consistent assay sets the strength; an equal-strength conflict is
    unusable; a weaker contradicting assay raises a review flag."""
    live = [x for x in assessments if not x.abstained and x.direction is not None]
    if not live:
        return {"direction": None, "strength": "none", "assay_ids": [], "flags": []}
    top = max(C.STRENGTH_RANK[x.strength] for x in live)
    best = [x for x in live if C.STRENGTH_RANK[x.strength] == top]
    if len({x.direction for x in best}) > 1:
        return {"direction": None, "strength": "none", "assay_ids": [x.assay_id for x in best], "flags": ["CONFLICTING_ASSAYS"]}
    flags = ["NO_ADDITIVE_STACKING"] if len(live) > 1 else []
    if len({x.direction for x in live}) > 1:
        flags.append("OVERRIDES_WEAKER_CONFLICT_NEEDS_REVIEW")
    return {"direction": best[0].direction, "strength": best[0].strength, "assay_ids": [x.assay_id for x in best], "flags": flags}


def run_6a(inp: S6aInput) -> S6aOutput:
    """All assays of one case, the stacked verdict and at most one unconfirmed draft. Without the human attestation that every held result was
    entered there is no draft (SB5 section 4, 6a item 5)."""
    assessments = [assess_assay(a, inp.knowledge_asof, inp.hosted_copy) for a in inp.assays]
    stacked = stack(assessments)
    drafts: list[S04UserEvidenceDraft] = []
    if not inp.all_results_entered:
        stacked = {**stacked, "flags": [*stacked["flags"], "RESULTS_NOT_ALL_ENTERED"]}
    elif stacked["direction"] is not None:
        first = next(a for a in inp.assays if a.assay_id == stacked["assay_ids"][0])
        drafts.append(S04UserEvidenceDraft(variant=first.variant, code=stacked["direction"], strength=stacked["strength"], citation=first.citation))
    return S6aOutput(assessments=assessments, stacked=stacked, drafts=drafts)
