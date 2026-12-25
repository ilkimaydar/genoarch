"""The worked example: one SYNTHETIC input file in, one deterministic report out (README, "Worked example").

`run_example(path)` reads the input file (and the two files it names, beside it), runs each leftover task once under the default decisions, and returns one
dictionary. Nothing reads a clock, an environment variable or the network; every date comes from the input. `python -m genoarch_target_sub_ext <input>` prints
the summary lines; `--out FILE` writes the whole report (sorted keys, two-space indent) and `--json` prints it.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from pathlib import Path
from typing import Any, Sequence

from genoarch_target import resources as target_resources
from genoarch_target.models import ExpressionIn, MaveDataset, S4cOutput, Variant
from genoarch_target.s9a_sensitivity import find_gene
from genoarch_target.s9c_criteria import CriteriaTable, build_oligo_criteria

from . import contract, f2b_hook, golden_hook, licence_gate, mave, reach_seeds, signoff, transcription, variant_mode, wording_pack
from .annotation import lookup_cds, parse_mane_tsv, reach_with_annotation
from .settings import DEFAULT_SETTINGS, NOTICE, SYNTHETIC_NOTICE, DecisionSettings, assumptions

ALL_DECISIONS = ("S09-contract", "OD-002", "OD-013", "OD-014", "OD-018", "OD-031", "OD-055", "OD-056", "SB9-D1", "SB9-D2", "SB9-D3", "SB9-D4", "SB9-D5")


def _parse_utc(text: str) -> dt.datetime:
    return dt.datetime.strptime(text, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=dt.timezone.utc)


def _mave_section(doc: dict[str, Any], clock: Any, settings: DecisionSettings) -> list[dict[str, Any]]:
    transport = mave.synthetic_transport(doc["fixture"])
    registry = {gene: [MaveDataset(**d) for d in rows] for gene, rows in doc["registry"].items()}
    return [mave.mave_panel_ext(gene, mave.fetch_count(gene, transport, clock), registry, settings) for gene in doc["genes"]]


def _licence_section(doc: dict[str, Any], settings: DecisionSettings) -> dict[str, Any]:
    readings = licence_gate.load_readings(doc["readings"])
    gate = licence_gate.gate_resources(doc["resources"], readings, doc["key_of"], settings)
    plan = licence_gate.persistence_plan(doc["resources"], readings, doc["key_of"], [tuple(d) for d in doc["derived"]], settings)
    guard = licence_gate.EgressGuard()
    decisions = []
    for request in doc["egress"]:
        verdict = guard.check(request["host"], request["op"], request["vars"], request["t"])
        decisions.append(
            {
                "t": request["t"],
                "op": request["op"],
                "allowed": verdict.allowed,
                "reasons": list(verdict.reasons),
                "value_classes": list(verdict.variable_classes),
            }
        )
    return {"gate": gate, "persistence_plan": plan, "egress": decisions, "egress_log_problems": target_resources.check_egress(guard.log)}


def _reach_section(doc: dict[str, Any], mane_text: str, settings: DecisionSettings) -> dict[str, Any]:
    table = reach_seeds.seed_table(doc["seed"])
    pack = reach_seeds.build_reviewer_pack(table, settings)
    expression = {k: ExpressionIn(**v) for k, v in doc["expression"].items()}
    mane = parse_mane_tsv(mane_text, {"version": "SYN-MANE-0.1", "released": "2026-12-01"})
    lookup = lookup_cds(mane, doc["gene_ids"])
    reach = reach_with_annotation(
        considered=doc["considered"], tissues=doc["tissues"], rules=table, lookup=lookup, capacity=doc["capacity"], expression=expression, settings=settings
    )
    drill = signoff.run_drill(
        table,
        doc["drill"],
        signoff.Signature(signoff.ROLE_9B, "SYNTH-REVIEW-0001", "2026-12-25"),
        signoff.Signature(signoff.ROLE_DIFF, "SYNTH-REVIEW-0002", "2026-12-25"),
        settings=settings,
    )
    copy = signoff.signed_copy(table, signoff.Signature(signoff.ROLE_9B, "SYNTH-REVIEW-0001", "2026-12-25"))
    return {
        "seed_problems": reach_seeds.check_seed_table(table),
        "reviewer_pack": pack,
        "reviewer_pack_markdown": reach_seeds.render_pack_markdown(pack),
        "reach": reach,
        "drill": drill,
        "share": [
            signoff.share_gate("internal", table=table, criteria_state="prefill", settings=settings),
            signoff.share_gate("partner_share", table=table, criteria_state="prefill", settings=settings),
            signoff.share_gate("partner_share", table=copy, criteria_state="assessed", settings=settings),
        ],
    }


def _variant_section(
    table: CriteriaTable, oligo: dict[str, Any], as_of: str, run: dict[str, str], settings: DecisionSettings, questions: dict[str, Any]
) -> dict[str, Any]:
    variants = [Variant(**v) for v in oligo["variants"]]
    block, events = build_oligo_criteria(
        table=table, variants=variants, mech_set=oligo["mech_set"], hi_state=oligo["hi_state"], as_of=as_of, run_ref=run["run_ref"], run_utc=run["run_utc"]
    )
    assert block is not None
    default_gate = variant_mode.variant_mode_gate("variant", None, settings, run_ref=run["run_ref"], run_utc=run["run_utc"])
    drill_release = variant_mode.VariantRelease("OD-014", "SYNTH-COUNSEL-0001", "SYNTH-REVIEW-0001")
    drill_gate = variant_mode.variant_mode_gate("variant", drill_release, settings.with_values(od_014="b"), run_ref=run["run_ref"], run_utc=run["run_utc"])
    session = variant_mode.AssessorSession("SYNTH-SESSION-0001", "assessor", "SYNTH-REVIEW-0003", "2026-12-25", "manual", "none", table.source.version)
    for row in (r for rows in table.approaches.values() for r in rows if r.kind == "assessor_only"):
        session.answer(row.id, "met")
    merged = variant_mode.merge_session(block, session, table)
    return {
        "class_block_flags": block["flags"],
        "class_block_events": events,
        "default_gate": default_gate,
        "drill_release_gate": drill_gate,
        "drill_merge": {
            "state": merged["state"],
            "drill_only": merged.get("drill_only", False),
            "categories": {a["approach"]: a["category"] for a in merged["approaches"]},
        },
        "share_after_drill": signoff.share_gate("partner_share", table=None, criteria_state=variant_mode.criteria_state_for_share(merged), settings=settings),
        "external_view": transcription.external_view(block, settings),
        "wording_pack": wording_pack.build_wording_pack(table, questions, settings),
    }


def run_example(path: Path, settings: DecisionSettings = DEFAULT_SETTINGS) -> dict[str, Any]:
    """Run every task once over the SYNTHETIC input and return the report."""
    doc = json.loads(path.read_text(encoding="utf-8"))
    if doc.get("synthetic_notice") != SYNTHETIC_NOTICE:
        raise ValueError("the example input carries the synthetic notice")
    base = path.parent
    run = doc["run"]
    clock = lambda: _parse_utc(run["run_utc"])  # noqa: E731
    s4c = S4cOutput.model_validate(json.loads((base / doc["files"]["s4c"]).read_text(encoding="utf-8")))
    first, second = CriteriaTable(**doc["criteria_table_first"]), CriteriaTable(**doc["criteria_table_second"])
    reference = doc["reference_window_digests"]
    probe_text = next(r.text for rows in first.approaches.values() for r in rows if r.id == doc["lint_probe"]["text_id"])
    lint = f2b_hook.apply_lint_refusal(
        {doc["lint_probe"]["text_id"]: probe_text + f2b_hook.PLANTS[doc["lint_probe"]["plant"]]}, run_ref=run["run_ref"], run_utc=run["run_utc"]
    )
    report: dict[str, Any] = {
        "synthetic_notice": SYNTHETIC_NOTICE,
        "notice": NOTICE,
        "run_ref": run["run_ref"],
        "as_of": run["as_of"],
        "contract": {
            "catalogue_rows": len(contract.text_catalogue()),
            "catalogue_problems": contract.check_catalogue(),
            "closed_actions": contract.closed_actions(),
            "assumptions": assumptions(settings, "S09-contract"),
        },
        "f2b_hook": {**f2b_hook.hook_report(settings=settings), "lint_refusal": {"removed": lint.removed_ids, "flags": lint.flags, "events": lint.events}},
        "licence": _licence_section(doc["licence"], settings),
        "mave": _mave_section(doc["mave"], clock, settings),
        "golden": golden_hook.run_hook(golden_hook.load_golden_set(doc["golden_set"]), s4c, run["as_of"], settings),
        "reach": _reach_section(doc["reach"], (base / doc["files"]["mane"]).read_text(encoding="utf-8"), settings),
        "transcription": transcription.transcription_report(first, second=second, reference=reference, as_of=run["as_of"], settings=settings),
        "variant_mode": _variant_section(first, doc["oligo"], run["as_of"], run, settings, doc["questions"]),
    }
    report["wording_problems"] = wording_pack.check_pack(report["variant_mode"]["wording_pack"])
    report["decisions_used"] = assumptions(settings, *ALL_DECISIONS)
    report["hi_state_of_first_gene"] = find_gene(s4c, ["SYNTH:GENE_D"]).dosage.hi if find_gene(s4c, ["SYNTH:GENE_D"]) else None
    return report


def summary_lines(report: dict[str, Any]) -> list[str]:
    """The printed summary: one line per task group, then the notice. Counts only; nothing here is a result about a real gene."""
    lic, rch, tr, vm = report["licence"], report["reach"], report["transcription"], report["variant_mode"]
    con, hook, gold, wp = report["contract"], report["f2b_hook"], report["golden"], vm["wording_pack"]
    verdicts = [r["verdict"] for r in lic["gate"]["rows"]]
    mave_text = "; ".join(f"{p['gene']} datasets {p['available']} used {p['used']}" for p in report["mave"])
    drill = {s["step"]: s.get("reachable_cells") for s in rch["drill"]["steps"]}
    shares = ", ".join(f"{s['profile']} {'allowed' if s['allowed'] else 'refused'}" for s in rch["share"])
    egress_allowed = sum(1 for e in lic["egress"] if e["allowed"])
    mut, seeded, reach_map, route = hook["mutation"], hook["seeded"], rch["reach"]["reach_map"], wp["routing"]
    first_found = ",".join(tr["own_words"]["findings"]["first"]) or "none"
    second_found = ",".join(tr["own_words"]["findings"]["second"]) or "none"
    share_word = "allowed" if vm["share_after_drill"]["allowed"] else "refused"
    return [
        SYNTHETIC_NOTICE,
        "SB9 leftovers, worked example (SYNTHETIC input, default decisions, all labelled DEFAULT_ASSUMED)",
        f"contract       {con['catalogue_rows']} texts catalogued, {len(con['catalogue_problems'])} problems, {len(con['closed_actions'])} closed actions",
        f"f2b hook       {hook['register']['texts']} texts registered, planted {mut['planted_caught']} of {mut['texts']} caught, "
        f"seeded {seeded['seeded_caught']} of {seeded['seeded']}, wording {hook['wording_state']}, lint refusal removed {len(hook['lint_refusal']['removed'])}",
        f"licence gate   {lic['gate']['gate']} ({verdicts.count('ok')} ok, {verdicts.count('declared_looser_than_gate')} declared looser, "
        f"{verdicts.count('no_reading')} no reading); egress {egress_allowed} of {len(lic['egress'])} allowed",
        f"mave           {mave_text}",
        f"golden hook    {gold['rows']} rows, agreement {gold['agreement']['status']}, H1 share {gold['h1']['share']}, "
        f"holds {gold['h2_hold_rate']['holds']} of {gold['h2_hold_rate']['pairs']}",
        f"reach          lookup {rch['reach']['lookup']['status']} {reach_map['inputs']['cds_length_nt']} nt, flags {','.join(reach_map['flags'])}; "
        f"drill reachable draft {drill['draft_table']} copy {drill['drill_signed_copy']} effective {drill['effective_table']}",
        f"share gate     {shares}",
        f"transcription  {tr['criteria']} criteria, own-words findings first {first_found} second {second_found}, "
        f"diff {len(tr['second_person_diff']['differences'])}, status {tr['status']}",
        f"variant mode   default gate -> {vm['default_gate']['mode']} ({len(vm['default_gate']['events'])} event); "
        f"drill release -> {vm['drill_release_gate']['mode']}; drill merge drill_only {vm['drill_merge']['drill_only']}; share {share_word}",
        f"wording pack   {len(wp['items'])} items, routing {route['person_routed']} of {route['person_questions']}, "
        f"{len(report['wording_problems'])} problems, state {wp['wording_state']}",
        report["notice"],
    ]


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="genoarch_target_sub_ext", description="Run the SYNTHETIC worked example of the SB9 leftovers (research use only).")
    parser.add_argument("input", type=Path)
    parser.add_argument("--out", type=Path, default=None, help="write the full report (sorted keys, two-space indent) to this file")
    parser.add_argument("--json", action="store_true", help="print the full report instead of the summary")
    args = parser.parse_args(argv)
    report = run_example(args.input)
    text = json.dumps(report, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    if args.out is not None:
        args.out.write_text(text, encoding="utf-8")
    sys.stdout.write(text if args.json else "\n".join(summary_lines(report)) + "\n")
    return 0


__all__ = ["main", "run_example", "summary_lines"]
