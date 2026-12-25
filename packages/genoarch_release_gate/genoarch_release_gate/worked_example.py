"""The worked example: one invented release candidate through every part of the package, from `examples/release_candidate.synthetic.json` to a printed
report.

Run it (the sibling packages are put on the path by the tests; from the repository root without installing anything):

    PYTHONPATH=packages/genoarch_release_gate:packages/genoarch_schema:packages/genoarch_dag:packages/genoarch_qa:packages/genoarch_resources \\
      python -m genoarch_release_gate.worked_example packages/genoarch_release_gate/examples/release_candidate.synthetic.json

The replay in the example is a stand-in that hands back the recorded output of each case (no replay engine runs), so the T3 cases reproduce by
construction; the tests change one output to show a mismatch. Every case, number and id is SYNTHETIC. Research use only: the printed verdict says
which registered checks had measurements, not that an output is right.
"""

from __future__ import annotations

import json
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any, Optional

from genoarch_qa import (
    GoldenCase,
    GoldenManifest,
    Measurement,
    NumbersRegister,
    compare_case,
    evaluate,
    golden_diff,
    golden_measurement,
    leakage_measurement,
    load_registry,
)
from genoarch_qa.models import FieldRule
from genoarch_qa.notes import notes_measurement, render_numbers_moved
from genoarch_qa.wording import lint_measurement

from ._base import SYNTHETIC_NOTICE
from .approval import approve_update, changes_approved
from .constants import DECISIONS, DEFAULT_SETTINGS, GateSettings
from .coverage import coverage_report, registry_for_gate
from .model_registry import FIRST_ENTRY_NAME, GoldenAcceptance, LicenceRow, Lineage, ModelRegistry, RegistryError, seed_first_entry
from .overlap import (
    CaseRow,
    IndexRow,
    build_leakage_record,
    declared_from,
    deletion_units,
    mantel_haenszel_difference,
    overlap_flags,
    overlap_share,
    quote_decision,
    stratum_rates,
)
from .phase_b import PHASE_B_ROWS, EventRecord, LabelSource, build_corpus, readiness_table, rejection_counts
from .release_notes import EarlierRelease, NotesInput, lint_notes, render_release_notes
from .t3 import attribute_cases, r0_integrity, run_t3, synthetic_t3_case, t3_measurement

DEFAULT_INPUT = Path(__file__).resolve().parents[1] / "examples" / "release_candidate.synthetic.json"
PACKAGE_NOTICE = "Research use only. Every number below is invented; nothing was sent anywhere and no real person is described."


def r0_manifest_from(rows: Sequence[Mapping[str, Any]]) -> GoldenManifest:
    """The frozen R0 manifest of the example: one SYNTHETIC T3 case per row, with the digest of its stored output as the expected hash."""
    cases = [synthetic_t3_case(r["case_id"], r["asof"], r["stored_output"]) for r in rows]
    return GoldenManifest.model_validate(
        {
            "_label": "SYNTHETIC R0 manifest of the worked example; every case is invented",
            "manifest_version": "synthetic-r0",
            "pins": {"phenopacket_store": {"tag": "0.1.27", "sha256": "SYNTHETIC-HASH-STORE"}},
            "tiers": {"T3": "invented as-of replays"},
            "cases": cases,
        }
    )


def _pct(share: Optional[float]) -> str:
    return "n/a" if share is None else f"{share:.3f}"


def run(data: Mapping[str, Any], settings: GateSettings = DEFAULT_SETTINGS) -> str:
    """Run the whole example on parsed input data and return the report text (byte-stable)."""
    if data.get("synthetic_notice") != SYNTHETIC_NOTICE:
        raise ValueError("the input must carry the synthetic_notice field: " + SYNTHETIC_NOTICE)
    out: list[str] = [SYNTHETIC_NOTICE, "Input: release_candidate.synthetic.json. " + PACKAGE_NOTICE, ""]
    release, pins_before, pins_after = data["release"], data["pins_before"], data["pins_after"]

    out.append("[1] Owner decisions built as their recommended default (label DEFAULT_ASSUMED)")
    for decision_id, topic, built, _, tasks in DECISIONS:
        out.append(f"  {decision_id}  {topic}: {built} (used by task {tasks})")
    out.append(
        f"  settings in use: min_approvers {settings.min_approvers}, accuracy_before_e0b {settings.accuracy_before_e0b}, reference_date_rule "
        f"{settings.reference_date_rule}, r1_without_test {settings.r1_without_test}"
    )

    # ---- golden comparison, attribution, approval (tasks 1 and 2) and T3 with the R0 check (task 5)
    gdata, tdata = data["golden"], data["t3"]
    old_cases = [GoldenCase.model_validate(c) for c in gdata["cases"]]
    stored = {r["case_id"]: r["stored_output"] for r in tdata["cases"]}
    r0 = r0_manifest_from(tdata["cases"])
    replay = lambda case: stored[case.case_id]  # noqa: E731  (the stand-in replay: the recorded output)
    integrity = r0_integrity(r0, tdata["r0_frozen_digest"], replay)
    results = [compare_case(c, gdata["actual_outputs"][c.case_id]) for c in old_cases]
    changed = [r.case_id for r in results if not r.identical]
    causes = attribute_cases(changed, gdata["delta"], integrity, gdata["resource_kinds"])
    diff = golden_diff(results, causes)
    out += ["", "[2] Golden comparison, attribution and approval (tasks 1, 2, 5)", f"  R0 integrity (S08 4.4 f): {integrity}"]
    for r in results:
        how = "identical" + (" (hash differs, field rules pass)" if r.hash_match is False else "") if r.identical else f"changed, cause {causes[r.case_id]}"
        out.append(f"  {r.case_id}: {how}")
    out.append(f"  golden diff: identical {diff.identical}, attributed {diff.changed_attributed}, unattributed {diff.changed_unattributed}")
    upd = gdata["update"]
    target_case = next(c for c in old_cases if c.case_id == upd["case_id"])
    new_fields = [FieldRule.model_validate(f) for f in upd["new_fields"]]
    new_cases = {c.case_id: c for c in old_cases}
    outcomes = []
    for label, approvers in (("one approver", upd["one_approver"]), ("two approvers", upd["approvers"])):
        updated, outcome = approve_update(
            target_case, None, new_fields, approvers, upd["reason"], upd["approved_on"], upd["update_commit"], upd["code_commit"], settings
        )
        out.append(f"  update {upd['case_id']} with {label}: {outcome.status}" + (f" ({outcome.resolved_by})" if outcome.resolved_by else ""))
        if updated is not None:
            new_cases[updated.case_id] = updated
            outcomes.append(outcome)
    golden_row = golden_measurement(diff, True, changes_approved(outcomes), pins_after)
    t3_row = t3_measurement(run_t3(r0.cases, replay), pins_after)
    out.append(f"  SL10-GOLDEN: {golden_row.status}; S08-a: {t3_row.status} ({t3_row.measured})")

    # ---- leakage guard (task 8)
    ldata = data["leakage"]
    rows = [CaseRow.model_validate(c) for c in ldata["cases"]]
    index = [IndexRow.model_validate(r) for r in ldata["index_rows"]]
    flags = overlap_flags(rows, index)
    declared = declared_from(ldata["pins"], ldata["split_unit"], ldata["label_type"], ldata["date_granularity"], settings)
    record = build_leakage_record(ldata["record_id"], declared, rows, index, ldata["metrics"])
    cal, n_cal, u_cal = overlap_share(rows, flags, "calibration")
    ev, n_ev, u_ev = overlap_share(rows, flags, "evaluation")
    out += [
        "",
        "[3] Leakage guard (task 8)",
        f"  own-source overlap: calibration {_pct(cal)} ({n_cal} known, {u_cal} unknown), evaluation {_pct(ev)} ({n_ev} known, {u_ev} unknown)",
    ]
    for metric in ldata["metrics"]:
        a, b, n1, n0 = stratum_rates(rows, flags, metric)
        mh, used = mantel_haenszel_difference(rows, flags, metric)
        out.append(f"  {metric}: overlap {_pct(a)} (n {n1}), no overlap {_pct(b)} (n {n0}), within-disease difference {_pct(mh)} over {used} disease(s)")
    ece_row = next(m for m in record.stratified_metrics if m.metric == "ECE")
    out.append(f"  ECE, 15 bins: overlap {_pct(ece_row.overlap)}, no overlap {_pct(ece_row.no_overlap)}; deletion units {len(deletion_units(rows, flags))}")
    out.append(f"  guard: {record.guard_result.status}; publish: {record.guard_result.may_publish}")
    for policy in ("allow_labelled", "block"):
        q = quote_decision(record, GateSettings(accuracy_before_e0b=policy, min_approvers=settings.min_approvers))
        out.append(f"  D-SL10-4 {policy}: allowed {q.allowed}" + (f', label "{q.label}"' if q.label else "") + f" ({q.label_status})")
    leak_row = leakage_measurement(new_cases.values(), [record], pins_after)
    out.append(f"  EVAL-LEAKAGE: {leak_row.status} ({leak_row.measured})")

    # ---- model registry (task 10)
    rdata = data["registry"]
    registry = ModelRegistry(settings)
    acceptance = GoldenAcceptance(diff, tuple(upd["approvers"]))
    shas, rows_l = rdata["revisions"], rdata["licence_rows"]
    out += ["", "[4] Model registry (task 10; licence rows come from a fixture and stay UNVERIFIED)"]
    for step in rdata["steps"]:
        op, _, arg = step.partition(":")
        try:
            if op == "seed":
                v = seed_first_entry(registry, shas[0], LicenceRow.model_validate(rows_l["v1"]), "EVAL-RUN-001", release["date"], record.record_id)
                line = f"registered {v.name} version {v.version}"
            elif op == "register":
                n = int(arg)
                v = registry.register(
                    FIRST_ENTRY_NAME,
                    shas[n - 1],
                    LicenceRow.model_validate(rows_l[f"v{n}"]),
                    Lineage(evaluation_run_id=f"EVAL-RUN-{n:03d}", leakage_record_id=record.record_id),
                    release["date"],
                )
                line = f"registered version {v.version}"
            elif op == "promote":
                result = registry.promote(FIRST_ENTRY_NAME, int(arg), acceptance, record, release["date"])
                line = (
                    f"version {result.version} is current (replaced {result.replaced}); "
                    f"licence status {result.licence_status}; {result.label} {result.decision_id}"
                )
            else:
                line = f"rolled back; version {registry.rollback(FIRST_ENTRY_NAME, release['date'])} is current again"
        except RegistryError as exc:
            line = f"refused: {exc.code}"
        out.append(f"  {step}: {line}")
    out.append(
        "  aliases: "
        + ", ".join(f"{a} {registry.alias(FIRST_ENTRY_NAME, a)}" for a in ("candidate", "current", "deprecated"))
        + f"; events {len(registry.events)}"
    )

    # ---- Phase B (task 13)
    pdata = data["phase_b"]
    corpus = build_corpus([EventRecord.model_validate(r) for r in pdata["records"]])
    sources = {s["source_id"]: LabelSource.model_validate(s) for s in pdata["label_sources"]}
    table = readiness_table(corpus, sources, pdata["sources_by_row"], PHASE_B_ROWS, pdata["s13_inventory_known"])
    out += ["", "[5] Phase B targets and event corpus (task 13; label licences UNVERIFIED, so no claim is allowed)"]
    for rd in table:
        block = next((b for b in corpus.rows if b.row_id == rd.row_id), None)
        counts = (
            "no records"
            if block is None
            else f"{block.observable} observable of {block.outputs} outputs, coverage {_pct(block.coverage)}, {block.positives} positive"
        )
        out.append(f"  {rd.row_id}: {rd.count_status}; licence {rd.licence_status}; claims allowed {rd.claims_allowed}; {counts}")
    out.append("  refused records: " + (", ".join(f"{k} {v}" for k, v in rejection_counts(corpus).items()) or "none"))

    # ---- the verdict and the notes (tasks 1 and 6); the notes rows are measured on a first pass of the notes
    full = load_registry()
    subset = full.model_copy(update={"criteria": [c for c in full.criteria if c.criterion_id in set(data["registry_rows"])]})
    gate_registry = registry_for_gate(subset, settings)
    base = [
        Measurement(criterion_id="S01-A1", status="PASS", measured="all 20 parity patients match (synthetic)", pins=pins_after),
        Measurement(criterion_id="S01-A5", status="FALLBACK", measured=0.47, note="margin-threshold gate ships", pins=pins_after),
        Measurement(criterion_id="S05-A2", status="PASS", measured="risk 0.11 (synthetic)", pins=pins_before),
        t3_row,
        golden_row,
        leak_row,
    ]
    notes_in = dict(
        release_id=release["release_id"],
        date=release["date"],
        pins_before=pins_before,
        pins_after=pins_after,
        ruo_notice=data["ruo_notice"],
        hpo_version=data["hpo"]["version"],
        hpo_date=data["hpo"]["date"],
        synthetic=True,
        changes=data["changes"],
        leakage=record,
        earlier=[EarlierRelease(**e) for e in data["earlier_releases"]],
    )
    old_manifest = GoldenManifest.model_validate(
        {"_label": "SYNTHETIC manifest before the update", "manifest_version": "synthetic-1", "pins": r0.pins, "tiers": {"T1": "invented"}, "cases": old_cases}
    )
    new_manifest = old_manifest.model_copy(update={"cases": [new_cases[c.case_id] for c in old_cases], "manifest_version": "synthetic-2"})
    register = NumbersRegister.model_validate(gdata["register"])
    notes_in.update(old_manifest=old_manifest, new_manifest=new_manifest, register=register, causes=causes)
    first = evaluate(gate_registry, release["target"], release["release_id"], pins_after, base, diff)
    text = render_release_notes(NotesInput(verdict=first, **notes_in), settings)
    findings = lint_notes(text, NotesInput(verdict=first, **notes_in))
    extra = [notes_measurement(render_numbers_moved(old_manifest, new_manifest, register, causes), pins_after), lint_measurement(findings, pins_after)]
    extra[0] = extra[0].model_copy(update={"criterion_id": "SL10-NOTES"})
    verdict = evaluate(gate_registry, release["target"], release["release_id"], pins_after, base + extra, diff)
    final_text = render_release_notes(NotesInput(verdict=verdict, **notes_in), settings)
    final_findings = lint_notes(final_text, NotesInput(verdict=verdict, **notes_in))
    cov = coverage_report(full, release["target"], settings)
    out += ["", "[6] Gate verdict (task 1)"]
    out += [f"  {r.criterion_id}: {r.class_} {r.status}" + (f" ({r.reason_code})" if r.reason_code else "") for r in verdict.rows]
    out += [
        f"  verdict: {verdict.verdict}",
        f"  {verdict.message}" if verdict.message else "  (no abstention message)",
        f"  full R1 registry: {cov.with_test} of {cov.total} criteria have an acceptance test; {len(cov.without_test)} have none (D-SL10-8, {cov.label})",
    ]
    out += [
        "",
        "[7] Release notes (task 6), lint: " + (", ".join(f"{f.code}" for f in final_findings) or "no finding"),
        "-----",
        final_text.rstrip("\n"),
        "-----",
    ]
    return "\n".join(out) + "\n"


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Command line: `python -m genoarch_release_gate.worked_example [INPUT.json]`; prints the report."""
    args = list(sys.argv[1:] if argv is None else argv)
    path = Path(args[0]) if args else DEFAULT_INPUT
    sys.stdout.write(run(json.loads(path.read_text(encoding="utf-8"))))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
