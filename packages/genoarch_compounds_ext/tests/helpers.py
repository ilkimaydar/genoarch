"""Shared helpers of the tests: fixture loading and the inputs of the reference scenarios (SYNTHETIC data only)."""

import copy
import json
from dataclasses import replace
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from genoarch_compounds_ext import defaults, exposure, profile

TESTS = Path(__file__).resolve().parent
PACKAGE = TESTS.parent
FIXTURES = TESTS / "fixtures"
EXAMPLES = PACKAGE / "examples"
NOTICE = "SYNTHETIC, not a real person"
PINS = {"label_snapshot": "SYN-LABEL-SNAPSHOT-1", "chembl_release": "SYN-CHEMBL-RELEASE-1", "retrieved": "2026-12-23"}
ON = replace(defaults.DEFAULTS, share_alike_panel=True)
FULL = replace(ON, prediction_lane=True)


def load(name: str) -> Dict[str, Any]:
    with open(FIXTURES / name, encoding="utf-8") as handle:
        return json.load(handle)


def without_assumed(out: Dict[str, Any]) -> Dict[str, Any]:
    """An output without the `default_assumed` rows (the reference outputs of the spec examples do not carry them)."""
    return {k: v for k, v in out.items() if k != "default_assumed"}


def same(a: Any, b: Any) -> bool:
    return json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True)


def profile_input() -> profile.ProfileInput:
    return profile.validate_input(load("sb10_12b_profile.synthetic.json"))


def exposure_case(scenario: Optional[str] = None) -> Tuple[exposure.ExposureInput, List[str], Optional[str], bool]:
    """The input, the compounds, the as-of date and the lane flag of one scenario of the exposure fixture."""
    doc = copy.deepcopy(load("sb10_14a_12a_exposure.synthetic.json"))
    sc = doc["scenarios"].get(scenario, {}) if scenario else {}
    if "use" in sc:
        doc["audit"] = doc[sc["use"]]
    if "tissue" in sc:
        doc["tissue"] = sc["tissue"]
    compounds = sorted(sc.get("compounds", doc["compounds"]))
    asof = sc.get("asof") or doc["run"].get("asof")
    lane = sc.get("share_alike_panel", doc["run"].get("share_alike_panel", True))
    return exposure.ExposureInput.model_validate(doc), compounds, asof, lane


def leak_strings() -> List[str]:
    """The strings that no output may carry: held-back names and ids, the deny-listed id and the canary toxicity values (the list of the reference engine)."""
    adm = load("sb10_admission_cases.synthetic.json")
    reports = load("sb10_11e_reports.synthetic.json")
    exp = load("sb10_14a_12a_exposure.synthetic.json")
    return sorted(set(reports["s11"]["withheld_names"]) | set(adm["hazard_withheld"]) | set(adm["deny_list"]) | set(exp["canary_values"]))
