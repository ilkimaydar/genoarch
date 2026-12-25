"""The worked example: one synthetic case run through every part of the package, in an order a reader can follow. Used by the command line and by the tests.

Every input is a file under `examples/` (each carries the synthetic notice); every output is a plain dictionary of strings, numbers and lists, so the
golden file is byte-stable.
The person-only acts are not performed: no plan is signed, and the attestations of the 6a rows are read from a stand-in file that says it stands in
for a person.
"""

from __future__ import annotations

import json
import random
from datetime import date
from pathlib import Path
from typing import Any, Optional

from genoarch_omics.outputs import NextEvidence as S07NextEvidence
from genoarch_reconcile import S05Input, S05Resources, S5bInput, reconcile
from genoarch_reconcile.calibration import CalibrationCase
from genoarch_reconcile.models_s05 import CalibrationCertificate
from genoarch_reconcile.models_sb5 import Attestations
from genoarch_schema.intake import TriageRequest

from . import amendments, contract, gateplan, handoff, intake6a, looks, mavedb, pins, producers, sidecar, wording
from ._base import SYNTHETIC_NOTICE, dump
from .defaults import DECISIONS, DEFAULT_SETTINGS, ExtSettings, assumed_all

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"
GOLDEN = EXAMPLES / "golden"


def load_json(path: Path) -> dict[str, Any]:
    """A JSON object from an example file; the synthetic notice must be present and is removed from the returned copy."""
    doc = json.loads(path.read_text(encoding="utf-8"))
    if doc.pop("synthetic_notice", None) != SYNTHETIC_NOTICE:
        raise ValueError(f"{path.name}: the synthetic notice is missing")
    return doc


def synthetic_cases(n_articles: int = 600, per_article: int = 2, seed: int = 7) -> list[CalibrationCase]:
    """Invented calibration cases: confidence between 0.6 and 1.0, a wrong top-1 more often at low confidence. Numbers are placeholders, not a measurement."""
    rng = random.Random(seed)
    out = []
    for a in range(n_articles):
        for _ in range(per_article):
            conf = round(0.6 + 0.4 * rng.random(), 4)
            out.append(CalibrationCase(article=f"SYNTH-ART-{a:04d}", confidence=conf, wrong=rng.random() > conf))
    return out


def _step_contract(settings: ExtSettings) -> dict[str, Any]:
    reg = contract.a10_registration(settings)
    return {
        "freeze_problems": contract.check_freeze(contract.load_frozen()),
        "n_frozen_models": len(contract.contract_table()),
        "registration_stage": reg.stage.stage_id,
        "registration_status": reg.status,
        "proposed_new_reasons": reg.proposed_new_reasons,
        "registration_conflicts": sorted(reg.conflicts),
        "default_assumed": assumed_all(("S05-T1",), settings),
    }


def _step_pins(case: dict[str, Any], settings: ExtSettings, folder: Path) -> tuple[dict[str, Any], Any]:
    pinned = [
        pins.pin_bytes(p["resource"], p["release"], date.fromisoformat(p["release_date"]), p["file"], (folder / p["file"]).read_bytes()) for p in case["pins"]
    ]
    choices = pins.resolve_asof(pinned, date.fromisoformat(case["knowledge_asof"]))
    xw = pins.build_crosswalk(case["mondo_terms"])
    return (
        {
            "as_of": {k: dump(v) for k, v in sorted(choices.items())},
            "certificate_pins": pins.resource_pins(choices),
            "crosswalk_mapping": dict(sorted(xw.mapping.items())),
            "crosswalk_ambiguous": {k: sorted(v) for k, v in sorted(xw.ambiguous.items())},
            "crosswalk_flags": sorted(xw.flags),
            "licence_status": "UNVERIFIED",
            "default_assumed": assumed_all(("S05-T2",), settings),
        },
        choices,
    )


def _step_sidecar(folder: Path, settings: ExtSettings) -> dict[str, Any]:
    rows = sidecar.parse_hpoa((folder / "hpoa_slice.synthetic.tsv").read_text(encoding="utf-8"))
    local = sidecar.build_sidecar(rows, annotation_release="SYNTH-2026-09-01", hosted=False, settings=settings)
    hosted = sidecar.build_sidecar(rows, annotation_release="SYNTH-2026-09-01", hosted=True, settings=settings)
    return {
        "local": {"policy": local.iea_policy_applied, "counts": local.counts, "flags": local.flags},
        "hosted": {"policy": hosted.iea_policy_applied, "counts": hosted.counts, "flags": hosted.flags},
        "annotated_absent": local.annotated_absent,
        "iea_effect": sidecar.iea_effect(local),
        "default_assumed": local.default_assumed,
    }


def _step_plan(settings: ExtSettings) -> dict[str, Any]:
    plan = gateplan.default_plan(settings)
    empty = gateplan.PlanLedger()
    sealed = empty.seal(plan)
    status = gateplan.plan_status(plan, sealed)
    result = gateplan.resplit_check(synthetic_cases(), 0.1, [0.7, 0.8, 0.9, 0.95, 0.97], settings=settings)
    decision = gateplan.a2_decision(result, plan, status)
    return {
        "plan_digest": gateplan.plan_digest(plan),
        "status_before_seal": gateplan.plan_status(plan, empty),
        "status_after_seal": status,
        "ledger_problems": sealed.problems(),
        "resplit": dump(result),
        "a2": dump(decision),
    }


def _step_wording(settings: ExtSettings) -> dict[str, Any]:
    review = wording.wording_review(settings)
    probes = ["Start treatment with 50 mg daily.", "This list is not a diagnosis.", "Ranked list of candidate diseases."]
    return {
        "n_rows": len(review.rows),
        "n_hit": review.n_hit,
        "n_unreviewed": review.n_unreviewed,
        "probe_verdicts": [wording.lint(p).verdict for p in probes],
        "default_assumed": review.default_assumed,
    }


def _step_producers(case: dict[str, Any], folder: Path, settings: ExtSettings) -> dict[str, Any]:
    s07 = [S07NextEvidence(**i) for i in case["s07_items"]]
    s19 = [TriageRequest(**i) for i in case["s19_items"]]
    cands = producers.candidates_from_s07(s07, kind_map=producers.PROPOSED_S07_KIND_MAP) + producers.candidates_from_s19(s19)
    base = load_json(folder / "s5b.input.synthetic.json")
    base["candidates"] = list(base["candidates"]) + [c.model_dump(mode="json") for c in cands]
    ranked = handoff.rank_with_defaults(S5bInput(**base), settings)
    rows = amendments.from_5b(ranked.output, settings)
    return {
        "order": [r.id for r in ranked.output.ranked],
        "ordering_setting": settings.ordering,
        "gain_rows": [{"kind": r.kind, "source": r.source, "gain": None if r.gain is None else round(r.gain, 6), "gain_basis": r.gain_basis} for r in rows][:8],
        "n_candidates": len(cands),
        "default_assumed": ranked.default_assumed,
    }


def _step_looks(case: dict[str, Any], settings: ExtSettings, s05_gate: Any) -> dict[str, Any]:
    ledger = looks.new_ledger(case["case_id"], settings)
    for label in case["reruns"]:
        ledger = looks.record_run(ledger, s05_gate, label)
    rep = looks.looks_report(ledger, settings)
    return {
        "n_looks": rep.n_looks,
        "n_reruns": rep.n_reruns,
        "warning": rep.warning,
        "alpha_spending": rep.alpha_spending,
        "default_assumed": rep.default_assumed,
    }


def _step_intake(case: dict[str, Any], folder: Path, settings: ExtSettings) -> dict[str, Any]:
    rows, flags = intake6a.parse_upload((folder / "assay_upload.synthetic.csv").read_text(encoding="utf-8"))
    att = {k: Attestations(**v) for k, v in load_json(folder / "attestations.synthetic.json")["by_assay"].items()}
    cv = case["case_variant"]
    inp = intake6a.build_input(
        rows,
        case_id=case["case_id"],
        knowledge_asof=date.fromisoformat(case["knowledge_asof"]),
        case_transcript=cv["transcript"],
        case_hgvs_p=cv["protein"],
        attestations=att,
        all_results_entered=bool(case["all_results_entered"]),
    )
    res = intake6a.run_intake(inp, settings, flags=flags, known_4d=[(cv["id"], intake6a.citation_ref("SYNTH report, doi:10.0000/synth.0001"))])
    return {
        "mapping": {a.assay_id: a.mapping.status for a in inp.assays},
        "flags": res.flags,
        "n_drafts": len(res.output.drafts),
        "pending": [
            {
                "variant": p.draft.variant,
                "code": p.draft.code,
                "strength": p.draft.strength,
                "lane": p.lane,
                "duplicate_of_4d": p.duplicate_of_4d,
                "citation_ref": p.citation_ref,
                "confirmed": p.draft.confirmed,
            }
            for p in res.pending
        ],
        "assessments": [
            {"assay_id": a.assay_id, "abstained": a.abstained, "code": a.code, "direction": a.direction, "strength": a.strength} for a in res.output.assessments
        ],
        "stacked": res.output.stacked,
        "default_assumed": res.default_assumed,
    }


def _step_snapshot(case: dict[str, Any], folder: Path, settings: ExtSettings) -> dict[str, Any]:
    snap = mavedb.parse_snapshot((folder / "score_snapshot.synthetic.json").read_text(encoding="utf-8"))
    choice, chosen = mavedb.select_snapshot([snap], date.fromisoformat(case["knowledge_asof"]))
    g_default = mavedb.gate(snap, settings)
    g_snap = mavedb.gate(snap, settings.model_copy(update={"mavedb_path": "snapshot"}))
    found = mavedb.lookup(snap.sets[0], case["case_variant"]["protein"])
    return {
        "choice": dump(choice),
        "gate_default": {"allowed": g_default.allowed, "reasons": g_default.reasons},
        "gate_snapshot_setting": {"allowed": g_snap.allowed, "reasons": g_snap.reasons},
        "lookup": dump(found),
        "default_assumed": g_default.default_assumed,
    }


def _step_route(folder: Path, settings: ExtSettings, result: Any) -> dict[str, Any]:
    out = wording.with_vcf_ask(result, settings)
    ho = handoff.route_to_s08(result, None, None, settings)
    return {
        "answered": result.output.gate.answered,
        "withheld_because": result.output.gate.withheld_because,
        "message_verdict": out.verdict,
        "message_has_vcf_ask": wording.VCF_ASK in out.text,
        "flags": sorted(result.flags),
        "mapping_problems": wording.mapping_problems(result),
        "s08": {"cascade_status": ho.cascade_status, "n_routes": ho.n_routes, "reanalysis_requested": ho.reanalysis_requested},
        "default_assumed": ho.default_assumed,
    }


def run(settings: ExtSettings = DEFAULT_SETTINGS, folder: Optional[Path] = None) -> dict[str, Any]:
    """The whole walkthrough as one dictionary (step name -> what it shows). Same inputs and settings give the same dictionary."""
    folder = folder or EXAMPLES
    case = load_json(folder / "worked_case.synthetic.json")
    pin_step, _ = _step_pins(case, settings, folder)
    result = reconcile(
        S05Input(**load_json(folder / "s05.input.synthetic.json")),
        S05Resources(**load_json(folder / "s05_resources.synthetic.json")),
        CalibrationCertificate(**load_json(folder / "s05_certificate.synthetic.json")),
    )
    return {
        "synthetic_notice": SYNTHETIC_NOTICE,
        "case_id": case["case_id"],
        "research_use_only": True,
        "1_contract": _step_contract(settings),
        "2_pins": pin_step,
        "3_sidecar": _step_sidecar(folder, settings),
        "4_plan": _step_plan(settings),
        "5_wording": _step_wording(settings),
        "6_producers": _step_producers(case, folder, settings),
        "7_looks": _step_looks(case, settings, result.output.gate),
        "8_intake": _step_intake(case, folder, settings),
        "9_snapshot": _step_snapshot(case, folder, settings),
        "10_route": _step_route(folder, settings, result),
        "all_default_assumed": assumed_all(tuple(d.decision_id for d in DECISIONS), settings),
    }


def to_json(out: dict[str, Any]) -> str:
    """The golden form: sorted keys, one space of indent, a final newline."""
    return json.dumps(out, indent=1, sort_keys=True, ensure_ascii=False) + "\n"


def to_text(out: dict[str, Any]) -> str:
    """A short reading of the walkthrough, one block per step. It starts with the synthetic notice."""
    c, p, s, pl, w = out["1_contract"], out["2_pins"], out["3_sidecar"], out["4_plan"], out["5_wording"]
    pr, lk, it, sn, rt = out["6_producers"], out["7_looks"], out["8_intake"], out["9_snapshot"], out["10_route"]
    modes = ", ".join(k + "=" + v["mode"] for k, v in p["as_of"].items())
    maps = ", ".join(k + "=" + v for k, v in it["mapping"].items())
    lines = [
        SYNTHETIC_NOTICE,
        f"case {out['case_id']} (research use only)",
        "",
        f"1 contract    {c['n_frozen_models']} frozen models, freeze problems {len(c['freeze_problems'])}; registration {c['registration_status']} as "
        f"stage {c['registration_stage']}",
        f"2 pins        as-of modes {modes}; ambiguous crosswalk ids {', '.join(p['crosswalk_ambiguous']) or 'none'}; licence {p['licence_status']}",
        f"3 sidecar     local keeps {s['local']['counts']['kept']} rows, hosted keeps {s['hosted']['counts']['kept']} (IEA left out: "
        f"{s['hosted']['counts']['iea_rows_dropped']})",
        f"4 plan        {pl['status_before_seal']} -> {pl['status_after_seal']}; pooled risk {pl['resplit']['pooled_risk']}, answering resplits "
        f"{pl['resplit']['n_answering']} of "
        f"{pl['resplit']['n_resplits']}; ship {pl['a2']['ship']}",
        f"5 wording     {w['n_rows']} messages in the register, {w['n_hit']} lexical hits, {w['n_unreviewed']} awaiting a person's review; probes "
        f"{', '.join(w['probe_verdicts'])}",
        f"6 producers   {pr['n_candidates']} rule items added; likelihood items in order {', '.join(pr['order'])} ({pr['ordering_setting']})",
        f"7 looks       {lk['n_looks']} looks recorded; alpha spending {lk['alpha_spending']}",
        f"8 intake      mapping {maps}; pending drafts {len(it['pending'])}; duplicates of a 4d candidate {sum(x['duplicate_of_4d'] for x in it['pending'])}",
        f"9 snapshot    default gate allowed={sn['gate_default']['allowed']}; with the snapshot setting "
        f"allowed={sn['gate_snapshot_setting']['allowed']}; read as {sn['lookup']['result']}",
        f"10 route      S05 answered={rt['answered']}; S08 routes {rt['s08']['n_routes']}; message {rt['message_verdict']}",
        "",
        f"{len(out['all_default_assumed'])} DEFAULT_ASSUMED entries in the table of decisions (see the README).",
    ]
    return "\n".join(lines) + "\n"


__all__ = ["EXAMPLES", "GOLDEN", "load_json", "run", "synthetic_cases", "to_json", "to_text"]
