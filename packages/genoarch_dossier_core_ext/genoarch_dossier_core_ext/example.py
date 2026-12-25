"""The worked example: one run over the SYNTHETIC overlay file ``examples/core_ext_case.synthetic.json`` (read it with its golden beside it).

Part A runs the stage adapters over the golden outputs of the stage packages (nine stages) and three small invented records, and shows the move log,
the abstention ledger check and the pin conversion. Part B takes the dossier input of ``genoarch_translation``, replaces its trial lookup by a replayed
ClinicalTrials.gov-shaped snapshot, its matchmaking panel by one built from an S08-shaped output, runs the redaction profiles, assembles the dossiers
and labels the questions. Everything is read from files; nothing reaches a network or a clock. The result is one summary document that is
byte-stable (sorted keys, two-space indent, final newline).
"""

from __future__ import annotations

import json
from datetime import date, datetime
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Tuple

from genoarch_translation import assemble_from_dict
from genoarch_translation.keys import digest

from . import __version__, options, orphan
from .adapters import adapt_run, to_dossier_pins, uncovered_pointers
from .assumptions import DEFAULTS, Assumptions, table
from .ctgov import PageReplay, apply_first_posted_filter, fetch_snapshot
from .flags import adoption_table, build_register
from .redaction import has_variant_text, redact_input, share_attestation_from_s08
from .review import STATES, check_templates, label_questions, load_reviews

NOTICE = "SYNTHETIC, not a real person"
RESEARCH_USE_NOTICE = "Research use only. Triage material for people who work on this case; it states nothing about care."
PIN_EVIDENCE_NOTE = "example only: the digest is made from the pin key; a real run supplies register evidence"


def _day(value: Any) -> Optional[str]:
    return value.isoformat() if isinstance(value, (date, datetime)) else None


def _stage_rows(run: Any) -> List[Dict[str, Any]]:
    return [
        {
            "stage": env.stage,
            "status": env.status,
            "knowledge_asof": _day(env.knowledge_asof),
            "guarantee": env.risk_ledger.guarantee,
            "n_abstentions": len(env.abstentions),
            "n_pins": len(env.pins),
            "uncovered_pointers": uncovered_pointers(env),
        }
        for env in run.envelopes
    ]


def _part_a(case: Mapping[str, Any], packages: Path, assumptions: Assumptions) -> Dict[str, Any]:
    asof = date.fromisoformat(case["case_asof"])
    records: Dict[str, Any] = {}
    for stage, relative in sorted(case["stage_sources"].items()):
        records[stage] = json.loads((packages / relative).read_text(encoding="utf-8"))
    records.update(case["stage_records"])
    run = adapt_run(records, case_asof=asof, assumptions=assumptions)
    with_time = [d for d in run.pins if d.retrieved_at is not None]
    evidence = {f"{d.resource}|{d.version_label}": {"digest": digest(f"{d.resource}|{d.version_label}"), "version_kind": "synthetic_label"} for d in with_time}
    converted = to_dossier_pins(with_time, evidence)
    try:
        to_dossier_pins(run.pins[:1], {})
        no_evidence = "accepted"
    except Exception as exc:  # the refusal names a code and a pin number, never a value
        no_evidence = getattr(exc, "code", type(exc).__name__)
    trees = {env.stage: env.model_dump(mode="json") for env in run.envelopes}
    register = build_register(trees)
    adoption = adoption_table(trees, assumptions)
    return {
        "stages": _stage_rows(run),
        "plan": dict(sorted(run.plan.items())),
        "ledger_gap": None if run.ledger_gap is None else list(run.ledger_gap),
        "moves": len(run.moves),
        "move_reasons": sorted({m["reason"] for m in run.moves}),
        "notes": len(run.notes),
        "pins": {
            "drafts": len(run.pins),
            "with_retrieval_time": len(with_time),
            "converted": len(converted),
            "pin_evidence": PIN_EVIDENCE_NOTE,
            "without_evidence": no_evidence,
        },
        "unverified_register": {
            "rows": len(register),
            "flag_rows": sum(1 for r in register if r.grammar == "flag"),
            "prose_rows": sum(1 for r in register if r.grammar == "prose"),
            "stages_adopted": [row["stage"] for row in adoption if row["adopted"]],
            "stages_not_adopted": [row["stage"] for row in adoption if not row["adopted"]],
        },
        "assumed": run.assumed,
    }


def _ctgov(case: Mapping[str, Any], base: Mapping[str, Any], asof: date, assumptions: Assumptions) -> Dict[str, Any]:
    spec = case["ctgov"]
    clock_value = datetime.fromisoformat(spec["clock"].replace("Z", "+00:00"))
    slept: List[float] = []
    ticks = {"t": 0.0}

    def sleep(seconds: float) -> None:
        slept.append(round(seconds, 3))
        ticks["t"] += seconds

    replay = PageReplay(spec["pages"])
    result = fetch_snapshot(
        replay,
        clock=lambda: clock_value,
        pin_id=int(base["trial_lookup"]["pin_id"]),
        gene_symbols=spec["gene_symbols"],
        disease_terms=spec["disease_terms"],
        seed_ids=base["s11_seed_ids"],
        assumptions=assumptions,
        sleep=sleep,
        monotonic=lambda: ticks["t"],
    )
    assert result.snapshot is not None
    snapshot, dropped = apply_first_posted_filter(result.snapshot, asof)
    return {
        "snapshot": snapshot,
        "summary": {
            "status": result.status,
            "mode": snapshot.mode,
            "requests": result.requests,
            "pauses_s": slept,
            "studies_kept": [s.id for s in snapshot.studies],
            "dropped_first_posted_after_asof": list(dropped),
            "fields_left_out": list(result.left_out),
            "api_docs_verified": snapshot.api_docs_verified,
            "unverified": list(result.unverified),
            "assumed": result.assumed,
        },
    }


def _dossier_row(inp: Mapping[str, Any], label: str, attestation: Any, on: date, assumptions: Assumptions) -> Tuple[Dict[str, Any], Any]:
    redacted = redact_input(inp, attestation=attestation, on=on, assumptions=assumptions)
    dossier = assemble_from_dict(redacted.document)
    return {
        "name": label,
        "profile": redacted.profile,
        "level2_live": redacted.level2_live,
        "redaction_counts": redacted.counts(),
        "variant_text_left": has_variant_text(json.loads(dossier.model_dump_json())),
        "fixed_ids": [f.id for f in dossier.header.fixed],
        "content_sha256": dossier.header.content_sha256,
        "n_evidence_rows": len(redacted.document["evidence"]),
        "n_retrieval_rows": len(redacted.document["retrieval"]),
    }, dossier


def _part_b(case: Mapping[str, Any], packages: Path, assumptions: Assumptions) -> Dict[str, Any]:
    asof = date.fromisoformat(case["case_asof"])
    run_date = date.fromisoformat(case["run_date"])
    base = json.loads((packages / case["base_input"]).read_text(encoding="utf-8"))
    trial = _ctgov(case, base, asof, assumptions)
    live = share_attestation_from_s08(case["attestation"], run_date)
    panel = options.matchmaking_panel(case["stage_records"]["S08"], level2_attested=bool(live and live["live"]))
    base["trial_lookup"] = trial["snapshot"].model_dump(mode="json")
    base["matchmaking"] = [o.model_dump(mode="json") for o in panel]

    lookups = [orphan.read_orphan_fixture(f, asof=asof, run_date=run_date, assumptions=assumptions) for f in case["orphan"]]
    block = orphan.combine(lookups)
    centres = options.read_expert_centres(case["expert_centres"], pin_id=91, assumptions=assumptions)

    internal_row, internal = _dossier_row(base, "internal", None, run_date, assumptions)
    partner = dict(base, profile="partner_share", sub_blocks=[])
    plain_row, _ = _dossier_row(partner, "partner_share_without_attestation", None, run_date, assumptions)
    live_row, _ = _dossier_row(partner, "partner_share_with_live_level2", case["attestation"], run_date, assumptions)

    reviews = load_reviews(case["reviews"])
    labelled = label_questions(internal.partner_questions, profile="internal", reviews=reviews, assumptions=assumptions)
    return {
        "ctgov": trial["summary"],
        "orphan": {
            "status": block["status"],
            "sources": [
                {"source": s["source"], "status": s["status"], "licence_class": s["licence_class"], "n_rows": len(s["rows"])} for s in block["sources"]
            ],
            "row_text_kept": any(r.get("title") for s in block["sources"] for r in s["rows"]),
        },
        "expert_centres": {
            "release": centres["file"].release,
            "licence_class": centres["licence_class"],
            "centres_for_disease_1": [c.id for c in options.centres_for(centres["file"], ["SYNTH:DIS_1"])],
        },
        "matchmaking": [{"kind": o.kind, "status": o.status, "requires": list(o.requires)} for o in panel],
        "dossiers": [internal_row, plain_row, live_row],
        "questions": {
            "n": len(labelled["questions"]),
            "by_state": labelled["by_state"],
            "n_unsigned_templates": len(labelled["unsigned_templates"]),
            "template_set_checks": check_templates(),
        },
    }


def run_example(case: Mapping[str, Any], packages_dir: Path, assumptions: Assumptions = DEFAULTS) -> Dict[str, Any]:
    """The summary document of the worked example. ``packages_dir`` is the folder that holds the sibling packages (``packages`` in the repository)."""
    return {
        "synthetic_notice": NOTICE,
        "research_use_notice": RESEARCH_USE_NOTICE,
        "package": "genoarch_dossier_core_ext",
        "version": __version__,
        "case_asof": case["case_asof"],
        "assumptions": table(),
        "states": list(STATES),
        "part_a_adapters": _part_a(case, packages_dir, assumptions),
        "part_b_assembly": _part_b(case, packages_dir, assumptions),
    }


def to_text(summary: Mapping[str, Any]) -> str:
    return json.dumps(summary, indent=2, sort_keys=True, ensure_ascii=True) + "\n"


__all__ = ["NOTICE", "RESEARCH_USE_NOTICE", "run_example", "to_text"]
