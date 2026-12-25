"""The documentation gate (B16, offline rows): fifteen rows, the ones that can run offline run, the rest say NOT_RUN, and the L10 engine decides."""

from __future__ import annotations

import copy
import json

from genoarch_dag.worked_example import build_registry
from genoarch_training import (
    DocsGateInputs,
    DocsRegistry,
    check_outputs,
    demo_cases_dir,
    docs_gate_registry,
    evaluate_docs_gate,
    gate_sync_problems,
    load_catalogue,
    load_gate,
    load_registry,
    run_docs_gate,
)
from genoarch_training.gate import NOT_BUILT

from ._helpers import EXAMPLES, copy_gallery
from .test_manifest_runner import expected_outputs, rewrite
from .test_registry_docs import filled, registry_of

PINS = {"hpo": "synthetic-1", "docs": "synthetic-2"}
NOTICE = "Research use only. Not for clinical use."
IDS = [f"DG{n:02d}" for n in range(1, 16)]


def full_inputs(tmp_path=None, **changes) -> DocsGateInputs:
    reports = check_outputs(expected_outputs())
    base = dict(
        registry=load_registry(EXAMPLES / "registry.synthetic.json"),
        replay_reports=reports,
        catalogue=load_catalogue(),
        shown_licences={"hpo": "custom"},
        register_licences={"hpo": "custom"},
        ruo_notice=NOTICE,
        surfaces={"readme": f"Intro. {NOTICE}", "site": NOTICE},
        network_log=["https://docs.example.invalid/a"],
        docs_origin="https://docs.example.invalid",
        gallery_dir=demo_cases_dir(),
        release_notes="Changed output: SYNTH-0001.phenotype_rank.",
        changed_golden_ids=["SYNTH-0001.phenotype_rank"],
        unverified_register_supplied=True,
        abstention_ledger_supplied=True,
    )
    base.update(changes)
    return DocsGateInputs(**base)


def by_id(measurements):
    return {m.criterion_id: m for m in measurements}


def test_the_gate_file_has_fifteen_rows_six_manual_tasks_and_the_classes_of_the_spec():
    gate = load_gate()
    assert [c["id"] for c in gate["checks"]] == IDS and len(gate["manual_tasks"]) == 6
    assert {c["id"] for c in gate["checks"] if c["class"] == "report_only"} == {"DG11"}
    assert gate["_label"].startswith("DRAFT") or "sketch" in gate["_label"].lower() or "design" in gate["_label"].lower()


def test_the_registry_has_a_row_per_check_and_marks_the_rows_without_a_test():
    reg = docs_gate_registry()
    assert [c.criterion_id for c in reg.criteria] == IDS and {c.target for c in reg.criteria} == {"R1"} and reg.read_on == "2026-12-25"
    untested = {c.criterion_id for c in reg.criteria if not c.test_exists}
    assert untested == set(NOT_BUILT) == {"DG08", "DG09", "DG10", "DG12", "DG15"}
    for c in reg.criteria:
        assert (c.threshold_status == "UNSET") == (not c.test_exists) and c.threshold_ref.spec == "SL11"
    assert "UNVERIFIED" in reg.criteria[0].class_basis and reg.sources["SL11"].file.endswith("docs_release_gate.example.json")


def test_the_gate_file_equals_the_spec_example_when_the_spec_dir_is_given(spec_root):
    assert gate_sync_problems(spec_root) == []
    assert load_gate() == json.loads((spec_root / "SL11_examples" / "docs_release_gate.example.json").read_text(encoding="utf-8"))


def test_the_sync_check_reports_a_changed_row_a_row_only_in_the_spec_and_a_missing_file(tmp_path):
    spec = load_gate()
    (tmp_path / "SL11_examples").mkdir()
    theirs = copy.deepcopy(spec)
    theirs["checks"][2]["how"] += " (changed)"
    theirs["checks"][4]["class"] = "report_only"
    theirs["checks"].append({"id": "DG16", "name": "extra", "how": "x", "class": "blocker", "rows": []})
    (tmp_path / "SL11_examples" / "docs_release_gate.example.json").write_text(json.dumps(theirs), encoding="utf-8")
    assert gate_sync_problems(tmp_path) == [
        "DG03 differs from the spec example file",
        "DG05 differs from the spec example file",
        "DG16 is in the spec example file only",
    ]
    assert "not found" in gate_sync_problems(tmp_path / "nowhere")[0]


def test_with_nothing_supplied_every_row_is_not_run_except_the_report_only_row():
    measurements = run_docs_gate(DocsGateInputs())
    assert [m.criterion_id for m in measurements] == IDS and all(
        m.status == "NOT_RUN" for m in measurements
    )  # DG11 reads the catalogue, so it is NOT_RUN as well
    assert all(m.note for m in measurements) and by_id(measurements)["DG05"].reason_code == "OWNER_INPUT_MISSING"


def test_the_rows_that_need_a_browser_a_person_or_the_network_are_never_a_pass():
    measurements = by_id(run_docs_gate(full_inputs()))
    for cid, why in NOT_BUILT.items():
        assert measurements[cid].status == "NOT_RUN" and why in measurements[cid].note


def test_dg01_fails_on_the_shipped_mirror_passes_on_a_complete_synced_registry_and_is_not_run_without_the_sync():
    mirror = by_id(run_docs_gate(full_inputs(registry=load_registry(), dag_registry=build_registry())))["DG01"]
    assert mirror.status == "FAIL" and "finding" in mirror.measured
    dag = build_registry()
    cards = [
        filled(
            s.name,
            version=s.version,
            inputs=list(s.requires) or ["the case summary"],
            outputs=list(s.produces),
            resources=list(s.resources),
            licences=[{"resource": r, "licence": "SYNTHETIC licence"} for r in s.resources],
            no_external_resources=not s.resources,
        )
        for s in dag
    ]
    synced = registry_of(*cards)
    assert by_id(run_docs_gate(full_inputs(registry=synced, dag_registry=dag)))["DG01"].status == "PASS"
    without_sync = by_id(run_docs_gate(full_inputs(registry=synced, dag_registry=None)))["DG01"]
    assert without_sync.status == "NOT_RUN" and "sync with the stage code was not run" in without_sync.note
    lagging = registry_of(*[c.model_copy(update={"version": "0.0.1"}) if c.name == "toy_gpu_predict" else c for c in cards])
    stale = by_id(run_docs_gate(full_inputs(registry=lagging, dag_registry=dag)))["DG01"]
    assert stale.status == "FAIL" and "RG-03" in stale.note
    assert by_id(run_docs_gate(full_inputs(registry=None)))["DG01"].status == "NOT_RUN"


def test_dg02_follows_the_replay_reports():
    ok = check_outputs(expected_outputs())
    assert by_id(run_docs_gate(full_inputs(replay_reports=ok)))["DG02"].status == "PASS"
    outputs = expected_outputs()
    outputs["SYNTH-0002.phenotype_rank"]["top5"][0]["id"] = "ORPHA:SYN-X"
    failed = by_id(run_docs_gate(full_inputs(replay_reports=check_outputs(outputs))))["DG02"]
    assert failed.status == "FAIL" and "SYNTH-0002" in failed.note
    del outputs["SYNTH-0002.phenotype_rank"]
    outputs["SYNTH-0001.phenotype_rank"] = expected_outputs()["SYNTH-0001.phenotype_rank"]
    assert by_id(run_docs_gate(full_inputs(replay_reports=check_outputs(outputs))))["DG02"].status == "NOT_RUN"
    assert by_id(run_docs_gate(full_inputs(replay_reports=[])))["DG02"].status == "NOT_RUN"


def test_dg03_and_dg11_read_the_catalogue(tmp_path):
    gate = by_id(run_docs_gate(full_inputs()))
    assert gate["DG03"].status == "NOT_RUN" and "verbatim sync" in gate["DG03"].note  # no spec directory supplied
    cat = load_catalogue()
    files: dict[str, list[str]] = {}
    for card in cat.cards:
        if card.get("source_kind") == "spec_exact":
            files.setdefault(card["verbatim_source"]["file"], []).extend(card["verbatim_parts"])
    for name, parts in files.items():
        (tmp_path / name).write_text("\n".join(parts), encoding="utf-8")
    synced = by_id(run_docs_gate(full_inputs(stages_dir=tmp_path)))
    assert synced["DG03"].status == "PASS" and synced["DG11"].status == "REPORTED" and "max grade 8.9" in synced["DG11"].measured
    broken = copy.deepcopy(cat.data)
    broken["cards"] = [c for c in broken["cards"] if c["key"]["code"] != "below_threshold" or c["key"]["stage"] != "*"]
    assert by_id(run_docs_gate(full_inputs(catalogue=type(cat)(broken), stages_dir=tmp_path)))["DG03"].status == "FAIL"
    hard = copy.deepcopy(cat.data)
    hard["cards"][0]["plain"]["what_happened"] = (
        "Notwithstanding methodological considerations, multidimensional operationalisation precludes straightforward interpretation."
    )
    over = by_id(run_docs_gate(full_inputs(catalogue=type(cat)(hard), stages_dir=tmp_path)))["DG11"]
    assert over.status == "REPORTED" and "1 part(s) above 9.0" in over.measured  # report-only: never a fail


def test_dg04_compares_the_licence_strings_with_the_register():
    assert by_id(run_docs_gate(full_inputs()))["DG04"].status == "PASS"
    different = by_id(run_docs_gate(full_inputs(shown_licences={"hpo": "custom", "x": "CC0"}, register_licences={"hpo": "custom", "x": "CC BY 4.0"})))["DG04"]
    assert different.status == "FAIL" and "x" in different.note
    assert by_id(run_docs_gate(full_inputs(shown_licences={"x": "CC0"}, register_licences={})))["DG04"].status == "FAIL"  # shown but not in the register
    assert by_id(run_docs_gate(full_inputs(register_licences=None)))["DG04"].status == "NOT_RUN"


def test_dg05_wants_the_approved_notice_verbatim_and_no_other_research_use_wording():
    assert by_id(run_docs_gate(full_inputs()))["DG05"].status == "PASS"
    assert by_id(run_docs_gate(full_inputs(surfaces={"site": "No notice here."})))["DG05"].status == "FAIL"
    variant = by_id(run_docs_gate(full_inputs(surfaces={"site": f"{NOTICE} Also: for research purposes only."})))["DG05"]
    assert variant.status == "FAIL" and "site" in variant.note
    assert by_id(run_docs_gate(full_inputs(ruo_notice=None)))["DG05"].status == "NOT_RUN"
    assert by_id(run_docs_gate(full_inputs(surfaces={})))["DG05"].status == "NOT_RUN"


def test_dg06_allows_only_the_docs_origin_in_the_network_log():
    assert by_id(run_docs_gate(full_inputs()))["DG06"].status == "PASS"
    foreign = by_id(run_docs_gate(full_inputs(network_log=["https://docs.example.invalid/a", "https://cdn.example.invalid/lib.js"])))["DG06"]
    assert foreign.status == "FAIL" and "cdn.example.invalid" in foreign.note
    assert by_id(run_docs_gate(full_inputs(network_log=None)))["DG06"].status == "NOT_RUN"
    assert by_id(run_docs_gate(full_inputs(docs_origin="")))["DG06"].status == "NOT_RUN"


def test_dg07_runs_the_gallery_check(tmp_path):
    assert by_id(run_docs_gate(full_inputs()))["DG07"].status == "PASS"
    folder = copy_gallery(tmp_path)
    rewrite(folder / "demo_case_SYNTH-0002.synthetic.json", lambda d: d.update({"accuracy_claims_allowed": True}))
    assert by_id(run_docs_gate(full_inputs(gallery_dir=folder)))["DG07"].status == "FAIL"
    assert by_id(run_docs_gate(full_inputs(gallery_dir=None)))["DG07"].status == "NOT_RUN"


def test_dg13_fails_for_a_stage_without_limits_and_is_otherwise_only_as_good_as_its_inputs():
    reg = load_registry(EXAMPLES / "registry.synthetic.json")
    both = by_id(run_docs_gate(full_inputs(registry=reg)))["DG13"]
    assert both.status == "PASS"
    one_missing = by_id(run_docs_gate(full_inputs(registry=reg, abstention_ledger_supplied=False)))["DG13"]
    assert one_missing.status == "NOT_RUN" and "abstention ledger" in one_missing.note and "UNVERIFIED register" not in one_missing.note
    no_limit = DocsRegistry.model_validate({**reg.model_dump(by_alias=True), "stages": [{**reg.stages[0].model_dump(), "limitations": []}]})
    assert by_id(run_docs_gate(full_inputs(registry=no_limit)))["DG13"].status == "FAIL"


def test_dg14_fails_when_a_changed_output_is_not_named_and_never_passes_without_the_deprecation_input():
    named = by_id(run_docs_gate(full_inputs()))["DG14"]
    assert named.status == "NOT_RUN" and "deprecations" in named.note
    missing = by_id(run_docs_gate(full_inputs(release_notes="Nothing changed.")))["DG14"]
    assert missing.status == "FAIL" and "SYNTH-0001.phenotype_rank" in missing.note
    no_list = by_id(run_docs_gate(full_inputs(changed_golden_ids=None)))["DG14"]
    assert no_list.status == "NOT_RUN" and "list of changed golden cases" in no_list.note
    assert by_id(run_docs_gate(full_inputs(release_notes=None)))["DG14"].status == "NOT_RUN"


def test_the_verdict_abstains_while_blocker_rows_cannot_be_measured_and_never_releases_here():
    measurements = run_docs_gate(full_inputs(), PINS)
    verdict = evaluate_docs_gate(measurements, PINS)
    assert verdict.verdict == "ABSTAINED_NO_DECISION" and verdict.target == "R1" and verdict.message and "not a test failure" in verdict.message
    assert [r.criterion_id for r in verdict.rows] == IDS
    rows = {r.criterion_id: r for r in verdict.rows}
    assert rows["DG08"].status == "NOT_RUN" and rows["DG08"].note and "no acceptance test exists" in rows["DG08"].note and rows["DG11"].status == "REPORTED"


def test_a_failing_blocker_row_gives_hold():
    verdict = evaluate_docs_gate(run_docs_gate(full_inputs(shown_licences={"x": "CC0"}, register_licences={"x": "CC BY 4.0"}), PINS), PINS)
    assert verdict.verdict == "HOLD" and {r.criterion_id for r in verdict.rows if r.status == "FAIL"} == {"DG04"}


def test_a_measurement_taken_on_other_pins_does_not_count_as_a_pass():
    measurements = run_docs_gate(full_inputs(), PINS)
    drifted = evaluate_docs_gate(measurements, {**PINS, "hpo": "synthetic-3"})
    assert {r.criterion_id: r.status for r in drifted.rows}["DG02"] != "PASS"
    assert {r.criterion_id: r.status for r in evaluate_docs_gate(measurements, PINS).rows}["DG02"] == "PASS"
