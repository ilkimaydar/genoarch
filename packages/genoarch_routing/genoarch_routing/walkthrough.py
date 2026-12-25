"""A walk-through of the package on one SYNTHETIC case: `python -m genoarch_routing.walkthrough examples/walkthrough.synthetic.json`.

It runs the offline parts end to end and prints a plain-text report: the routing plan, the consent-gated export files, the informal dossier, a release
attribution on a toy replay, the deposit draft and the four cohort-level sub-steps on the copied SB7 fixtures. Every line is a draft for a person. Nothing is
sent, submitted or deposited, and the run opens no connection. The input file must say in its `_label` that it is synthetic; a file that does not is refused.
"""

from __future__ import annotations

import json
import sys
from datetime import date
from pathlib import Path
from typing import Any, Dict, List

from .attribution import attribute_release_delta
from .cohort import run_cohort
from .common import NOTICE, RoutingError
from .contract import S08Input
from .deposit import build_deposit_package
from .dossier import build_dossier
from .exports import run_export
from .matches import triage_matches
from .routing import RoutingState, route_case
from .triggers import run_triggers
from .yield_tracking import Ledger, run_yield

LABEL_START = "SYNTHETIC, not a real person"


def _ledger(raw: Dict[str, Any]) -> Ledger:
    ledger = Ledger(raw["closed_lists"])
    for row in raw["registry_cases"]:
        ledger.register_case(row["case_ref"], row["case_type"], row["client_label"], row["last_abstain_stage"])
    for entry in raw["ledger"]:
        ledger.add_entry(entry)
    return ledger


def _load(path: Path) -> Dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def run(data: Dict[str, Any], base: Path) -> str:
    """The report text for one walk-through input. `base` is the folder of the input file; the SB7 fixture folder is read relative to it."""
    if not str(data.get("_label", "")).startswith(LABEL_START):
        raise RoutingError("the walk-through only runs on an input whose _label starts with: " + LABEL_START)
    on = date.fromisoformat(data["on"])
    lines: List[str] = [data["_label"], NOTICE, ""]

    plan = route_case(RoutingState.model_validate(data["state"]))
    lines.append("1. Routing plan (" + str(len(plan["routes"])) + " routes; nothing runs by itself)")
    for route in plan["routes"]:
        lines.append("   " + route["rule"] + " " + route["kind"] + ": " + route["state"] + (" (" + route["blocked_by"] + ")" if "blocked_by" in route else ""))
    lines.append("   by state: " + ", ".join(k + "=" + str(v) for k, v in plan["route_counts"].items()))
    lines.append("")

    inp = S08Input.model_validate(data["case"])
    exported = run_export(inp, on=on, hpo_version=data["hpo_version"], created=data["created"], contact=data["contact"], submitter=data["submitter"])
    out = exported["output"]
    lines.append("2. Export files, level 1 (status " + out["status"] + "; files are for a person to review and submit in the node's own page)")
    for target, artefact in exported["artefacts"].items():
        lines.append("   " + target + ": " + artefact["export_id"] + " " + artefact["digest"][:19])
    diff = exported["diff"]
    lines.append(
        "   leaves: terms="
        + str(len(diff["leaves"]["hpo_terms"]))
        + " genes="
        + ",".join(diff["leaves"]["genes"])
        + " variants="
        + str(len(diff["leaves"]["variants"]))
    )
    lines.append("   held back by settings: " + "; ".join(diff["held_back_by_settings"]))
    fixtures = (base / data["sb7_fixtures"]).resolve()
    expired = dict(
        _load(fixtures / "8d_input.synthetic.json")["consent"], scope="level2_phenotype_variant", expires_at="2026-12-01"
    )  # an attestation that ran out
    level2 = S08Input.model_validate(dict(data["case"], share=dict(data["case"]["share"], scope="level2_phenotype_variant", consent=expired)))
    denied = run_export(level2, on=on, hpo_version=data["hpo_version"], created=data["created"], contact=data["contact"], submitter=data["submitter"])["output"]
    lines.append("   level 2 without a live attestation: " + denied["status"] + " (" + denied["abstention"]["reason"] + ")")
    lines.append("")

    dossier_out = build_dossier(
        [c.model_dump() for c in inp.candidates], data["evidence"], data["novelty_sources"], novel_at=on, cascade_status=out["cascade_status"]
    )
    lines.append("3. Evidence inventory (" + dossier_out["status"] + ")")
    dossier = dossier_out["dossier"]
    lines.append("   " + dossier["label"])
    lines.append("   gene " + dossier["gene_symbol"] + ", counts " + ", ".join(k + "=" + str(v) for k, v in dossier["counts"].items() if v))
    lines.extend("   gap: " + gap for gap in dossier["gaps"])
    lines.append("")

    delta = data["release_delta"]
    flips = [set(s) for s in delta["flips_when_applied_any_of"]]
    report = attribute_release_delta(
        delta["changed"],
        lambda applied: delta["new_verdict"] if any(s <= applied for s in flips) else delta["old_verdict"],
        old_verdict=delta["old_verdict"],
        new_verdict=delta["new_verdict"],
        run_from=delta["run_from"],
        run_to=delta["run_to"],
        transition=delta["transition"],
        code_replay=lambda: delta["old_verdict"],
    )
    lines.append("4. Release attribution on a toy replay (" + report["method"] + ", " + str(report["replays_run"]) + " replays)")
    lines.append(
        "   minimal sets "
        + str(report["minimal_sets"])
        + ", necessary "
        + str(report["necessary_pins"])
        + ", first flip "
        + str(report["chronological_flip_pin"])
    )
    lines.append("")

    deposit = build_deposit_package(_load(fixtures / "8d_input.synthetic.json"), on=on)
    package = deposit["output"]["package"]
    lines.append("5. Deposit draft (" + deposit["output"]["status"] + ")")
    lines.append(
        "   rows " + str(package["files"][0]["rows"]) + ", held back " + str(len(package["held_back"])) + ", submitted " + str(package["submitted"]).lower()
    )
    lines.append("   checklist owners: " + ", ".join(sorted({step["owner"] for step in package["checklist"]})))
    lines.append("")

    cohort = run_cohort(_load(fixtures / "8e_input.synthetic.json"))
    sig = [g["gene_symbol"] for g in cohort["genes"] if g["significant"]]
    lines.append(
        "6. Cohort test ("
        + cohort["status"]
        + ", "
        + str(cohort["cohort"]["families_in"])
        + " families in, "
        + str(cohort["cohort"]["excluded"]["no_linkage"])
        + " excluded)"
    )
    lines.append(
        "   significant after " + cohort["multiplicity"]["correction"] + " over " + str(cohort["multiplicity"]["tested_genes"]) + " genes: " + ", ".join(sig)
    )
    lines.append("")

    yield_out = run_yield(_ledger(_load(fixtures / "8f_ledger.synthetic.json")))["output"]
    overall = yield_out["counts"]["overall"]
    lines.append("7. Yield counts (" + yield_out["status"] + ")")
    lines.append("   " + ", ".join(k + "=" + str(v) for k, v in overall.items()) + "; " + yield_out["label"])
    lines.append("")

    matches = _load(fixtures / "8g_input.synthetic.json")
    triage = triage_matches(matches["export"], matches["matches"])["output"]
    lines.append("8. Match triage (" + triage["status"] + ", outbound calls " + str(triage["outbound_calls"]) + ")")
    lines.append("   order " + ", ".join(r["match_id"] + ":tier" + str(r["tier"]) for r in triage["rows"]))
    lines.append("")

    registry = run_triggers(_load(fixtures / "8h_input.synthetic.json"))
    lines.append("9. Trigger registry (" + registry["status"] + ")")
    lines.append("   proposals: " + ", ".join(p["case_id"] + "->" + p["restart_stage"] for p in registry["proposals"]) + " (all open; none started)")
    return "\n".join(lines) + "\n"


def main(argv: List[str]) -> int:
    if len(argv) != 2:
        sys.stderr.write("usage: python -m genoarch_routing.walkthrough <input.json>\n")
        return 2
    path = Path(argv[1]).resolve()
    sys.stdout.write(run(_load(path), path.parent))
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main(sys.argv))
