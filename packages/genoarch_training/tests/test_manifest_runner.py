"""The demo-case manifest (B7) and the output checker (AT3): clean and tampered folders, pass / tolerance / mismatch / not-run, registering a new stage."""

from __future__ import annotations

import copy
import json

import pytest
from genoarch_qa import GoldenManifest
from genoarch_training import (
    CheckReport,
    DemoManifest,
    FieldRuleSpec,
    check_outputs,
    digest_of,
    expectation_from_output,
    golden_manifest,
    load_manifest,
    new_case_entry,
    project_step1,
    render_report,
    replay_case,
    step1_field_rules,
    verify_manifest,
    with_expectation,
    write_manifest,
)
from genoarch_training.manifest import MANIFEST_RULES, read_json
from genoarch_training.runner import MISMATCH, NOT_RUN, PASS, PASS_TOL, case_key, digest_matches
from genoarch_training.step1 import EIG_TOL, POSTERIOR_TOL, SPEC, STAGE

from ._helpers import CALIBRATION_FILE, DEMO_DIR, EXAMPLES, INDEX_FILE, REPO_ROOT, copy_gallery, load

CASE_IDS = ["SYNTH-0001", "SYNTH-0002", "SYNTH-0003"]


def expected_outputs(folder=DEMO_DIR) -> dict:
    manifest = load_manifest(folder)
    return {case_key(c.case_id, e.stage): read_json(folder, e.file) for c in manifest.cases for e in c.expected}


def rewrite(path, change) -> None:
    data = json.loads(path.read_text(encoding="utf-8"))
    change(data)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def test_the_shipped_gallery_is_clean_and_labelled():
    assert verify_manifest() == []
    manifest = load_manifest()
    assert manifest.label.startswith("SYNTHETIC") and manifest.synthetic_marker == "SYNTHETIC"
    assert [c.case_id for c in manifest.cases] == CASE_IDS
    for case in manifest.cases:
        assert case.purpose and case.review and [e.stage for e in case.expected] == [STAGE]
        assert case.expected[0].output_digest.startswith("sha256:") and case.expected[0].spec == SPEC


def test_every_rule_of_the_manifest_has_a_negative_test(tmp_path):
    seen: set[str] = set()
    cases = {
        "DM-01": lambda f: rewrite(f / "manifest.json", lambda d: d.update({"_label": "Example"})),
        "DM-02": lambda f: (f / "demo_case_SYNTH-0002.synthetic.json").unlink(),
        "DM-03": lambda f: rewrite(f / "demo_case_SYNTH-0003.synthetic.json", lambda d: d["generator"].update({"seed": 99})),
        "DM-04": lambda f: rewrite(f / "manifest.json", lambda d: d["cases"][0].update({"spec_hash": "sha256:" + "1" * 64})),
        "DM-05": lambda f: rewrite(f / "demo_case_SYNTH-0001.expected_step1.json", lambda d: d["top5"][0].update({"posterior": 0.5})),
        "DM-06": lambda f: rewrite(f / "manifest.json", lambda d: d["cases"].append(copy.deepcopy(d["cases"][0]))),
    }
    for rule, tamper in cases.items():
        folder = copy_gallery(tmp_path / rule)
        tamper(folder)
        assert rule in {p.rule for p in verify_manifest(folder)}, rule
        seen.add(rule)
    assert seen == set(MANIFEST_RULES)


def test_an_unlisted_file_and_a_missing_manifest_are_found(tmp_path):
    folder = copy_gallery(tmp_path / "a")
    (folder / "notes.txt").write_text("stray", encoding="utf-8")
    assert [p.path for p in verify_manifest(folder) if p.rule == "DM-02"] == ["/notes.txt"]
    empty = tmp_path / "empty"
    empty.mkdir()
    assert [p.rule for p in verify_manifest(empty)] == ["DM-02"]


def test_a_case_file_that_breaks_the_envelope_lint_is_found_even_when_its_digest_is_updated(tmp_path):
    folder = copy_gallery(tmp_path)
    path = folder / "demo_case_SYNTH-0002.synthetic.json"
    rewrite(path, lambda d: d.update({"accuracy_claims_allowed": True}))
    manifest = load_manifest(folder)
    patched = manifest.model_copy(
        update={
            "cases": [
                c.model_copy(update={"case_file_digest": digest_of(read_json(folder, c.case_file))}) if c.case_id == "SYNTH-0002" else c for c in manifest.cases
            ]
        }
    )
    write_manifest(patched, folder)
    assert any(p.rule == "DM-03" and "SYNTH-0002" in p.path for p in verify_manifest(folder))


def test_the_digest_does_not_depend_on_key_order_or_whitespace(tmp_path):
    folder = copy_gallery(tmp_path)
    path = folder / "demo_case_SYNTH-0001.expected_step1.json"
    data = read_json(folder, path.name)
    path.write_text(json.dumps(dict(reversed(list(data.items()))), indent=None, separators=(",", ":")), encoding="utf-8")
    assert verify_manifest(folder) == []
    assert digest_of({"a": 1, "b": 2}) == digest_of({"b": 2, "a": 1}) and digest_of({"a": 1}) != digest_of({"a": 2})


def test_writing_the_manifest_back_gives_the_same_bytes(tmp_path):
    folder = copy_gallery(tmp_path)
    original = (folder / "manifest.json").read_bytes()
    write_manifest(load_manifest(folder), folder)
    assert (folder / "manifest.json").read_bytes() == original


def test_the_golden_manifest_is_tier_t1_synthetic_and_regression_only():
    golden = golden_manifest()
    assert isinstance(golden, GoldenManifest) and [c.case_id for c in golden.cases] == [f"{c}.{STAGE}" for c in CASE_IDS]
    for case in golden.cases:
        assert case.tier == "T1" and case.synthetic is True and case.use == "regression_only" and case.approved_by[0].startswith("UNREVIEWED")
        assert case.expected.output_hash.startswith("sha256:") and len(case.expected.fields) == len(step1_field_rules())
    assert golden.label.startswith("SYNTHETIC")


def test_step1_field_rules_use_the_stated_tolerances():
    rules = {r.path: r for r in step1_field_rules()}
    assert len(rules) == 25 and rules["top5[0].posterior"].abs_tol == POSTERIOR_TOL == 0.0002 and rules["next_phenotypes_top3[2].eig_bits"].abs_tol == EIG_TOL
    assert rules["top5[0].id"].rule == "exact" and rules["top5[0].id"].abs_tol is None


def test_the_expected_outputs_check_clean():
    reports = check_outputs(expected_outputs())
    assert [r.status for r in reports] == [PASS] * 3 and all(r.ok for r in reports)
    assert [(r.case_id, r.stage) for r in reports] == [(c, STAGE) for c in CASE_IDS]
    assert all(r.actual_digest == r.expected_digest for r in reports)


def test_a_small_move_inside_the_tolerance_passes_within_tolerance_and_a_big_one_does_not():
    outputs = expected_outputs()
    small = copy.deepcopy(outputs)
    small["SYNTH-0002.phenotype_rank"]["top5"][0]["posterior"] += POSTERIOR_TOL / 2
    r_small = check_outputs(small)[1]
    assert r_small.status == PASS_TOL and r_small.ok and r_small.actual_digest != r_small.expected_digest and all(f.ok for f in r_small.fields)
    big = copy.deepcopy(outputs)
    big["SYNTH-0002.phenotype_rank"]["top5"][0]["posterior"] += 0.01
    r_big = check_outputs(big)[1]
    assert r_big.status == MISMATCH and not r_big.ok
    assert [(f.path, f.rule) for f in r_big.fields if not f.ok] == [("top5[0].posterior", "abs_tol")]
    exactly = copy.deepcopy(outputs)
    exactly["SYNTH-0001.phenotype_rank"]["top5"][1]["posterior"] += POSTERIOR_TOL * 2
    assert check_outputs(exactly)[0].status == MISMATCH  # twice the tolerance fails


def test_a_changed_id_and_a_removed_field_are_mismatches_with_the_field_named():
    outputs = expected_outputs()
    outputs["SYNTH-0001.phenotype_rank"]["top5"][2]["id"] = "ORPHA:SYN-X"
    del outputs["SYNTH-0003.phenotype_rank"]["uncertainty"]["open_world"]["abstain"]
    reports = check_outputs(outputs)
    assert reports[0].status == MISMATCH and [f.path for f in reports[0].fields if not f.ok] == ["top5[2].id"]
    failed = [f for f in reports[2].fields if not f.ok]
    assert reports[2].status == MISMATCH and [f.path for f in failed] == ["uncertainty.open_world.abstain"] and failed[0].actual == "(absent)"


def test_a_missing_output_is_not_run_and_never_a_pass():
    outputs = expected_outputs()
    del outputs["SYNTH-0002.phenotype_rank"]
    reports = check_outputs(outputs)
    assert [r.status for r in reports] == [PASS, NOT_RUN, PASS] and not reports[1].ok and reports[1].actual_digest == ""
    assert check_outputs({})[0].status == NOT_RUN and all(r.status == NOT_RUN for r in check_outputs({}))


def test_an_output_with_no_expectation_is_an_error_not_a_silent_skip():
    with pytest.raises(KeyError, match="SYNTH-0099.phenotype_rank"):
        check_outputs({"SYNTH-0099.phenotype_rank": {"case_id": "SYNTH-0099"}})


def test_the_report_is_plain_and_deterministic():
    outputs = expected_outputs()
    outputs["SYNTH-0002.phenotype_rank"]["top5"][0]["posterior"] += 0.01
    del outputs["SYNTH-0003.phenotype_rank"]
    text = render_report(check_outputs(outputs))
    assert text == render_report(check_outputs(copy.deepcopy(outputs)))
    lines = text.splitlines()
    assert lines[0].startswith("PASS SYNTH-0001 phenotype_rank") and lines[1].startswith(
        "MISMATCH SYNTH-0002 phenotype_rank (digest differs; 1 of 25 field rules fail)"
    )
    assert lines[2].startswith("  top5[0].posterior abs_tol:") and "expected" in lines[2] and "actual" in lines[2]
    assert lines[3].startswith("NOT_RUN SYNTH-0003") and lines[-1] == "SUMMARY 1 pass, 0 pass within tolerance, 1 mismatch, 1 not run" and text.endswith("\n")


def test_the_worked_example_report_equals_its_golden_file():
    outputs = load(EXAMPLES / "stage_outputs.synthetic.json")
    assert outputs.pop("_label").startswith("SYNTHETIC")
    assert render_report(check_outputs(outputs)) == (EXAMPLES / "check_report.golden.txt").read_text(encoding="utf-8")


def test_replay_runs_each_registered_function_and_marks_the_rest_not_run():
    expected = expected_outputs()
    reports = replay_case("SYNTH-0002", {STAGE: lambda case: expected[case_key(case["case_id"], STAGE)]})
    assert [(r.case_id, r.status) for r in reports] == [("SYNTH-0002", PASS)]
    assert [r.status for r in replay_case("SYNTH-0002", {})] == [NOT_RUN]
    seen = []
    replay_case("SYNTH-0003", {STAGE: lambda case: seen.append(case["case_id"]) or {}})
    assert seen == ["SYNTH-0003"]  # the function got the stored case dictionary
    with pytest.raises(KeyError):
        replay_case("SYNTH-0099", {})


def test_a_stage_package_registers_its_expected_output_and_the_gallery_stays_clean(tmp_path):
    folder = copy_gallery(tmp_path)
    manifest = load_manifest(folder)
    output = {"case_id": "SYNTH-0001", "toy": {"score": 0.5, "labels": ["a", "b"]}}
    rules = [FieldRuleSpec(path="toy.score", rule="abs_tol", abs_tol=0.01), FieldRuleSpec(path="toy.labels", rule="exact")]
    entry = expectation_from_output("SYNTH-0001", "toy_stage", "S99", output, "demo_case_SYNTH-0001.expected_toy.json", rules)
    (folder / entry.file).write_text(json.dumps(output, indent=2) + "\n", encoding="utf-8")
    updated = with_expectation(manifest, "SYNTH-0001", entry)
    write_manifest(updated, folder)
    assert (
        manifest.case("SYNTH-0001").expected != updated.case("SYNTH-0001").expected and len(manifest.case("SYNTH-0001").expected) == 1
    )  # the original is not changed
    assert verify_manifest(folder) == [] and [e.stage for e in load_manifest(folder).case("SYNTH-0001").expected] == [STAGE, "toy_stage"]
    outputs = expected_outputs(folder)
    assert "SYNTH-0001.toy_stage" in outputs
    reports = check_outputs(outputs, folder)
    assert [r.status for r in reports if r.stage == "toy_stage"] == [PASS]
    outputs["SYNTH-0001.toy_stage"] = {"case_id": "SYNTH-0001", "toy": {"score": 0.505, "labels": ["a", "b"]}}
    assert [r.status for r in check_outputs(outputs, folder) if r.stage == "toy_stage"] == [PASS_TOL]
    outputs["SYNTH-0001.toy_stage"] = {"case_id": "SYNTH-0001", "toy": {"score": 0.7, "labels": ["b", "a"]}}
    assert [r.status for r in check_outputs(outputs, folder) if r.stage == "toy_stage"] == [MISMATCH]
    replaced = with_expectation(updated, "SYNTH-0001", entry)  # registering the same stage again replaces it
    assert [e.stage for e in replaced.case("SYNTH-0001").expected].count("toy_stage") == 1


def test_registration_refuses_an_output_for_another_case_a_missing_path_and_an_unknown_case():
    rules = [FieldRuleSpec(path="x", rule="exact")]
    with pytest.raises(ValueError, match="case_id"):
        expectation_from_output("SYNTH-0001", "s", "S99", {"case_id": "SYNTH-0002", "x": 1}, "f.json", rules)
    with pytest.raises(ValueError, match="does not have"):
        expectation_from_output("SYNTH-0001", "s", "S99", {"case_id": "SYNTH-0001"}, "f.json", rules)
    entry = expectation_from_output(load_manifest().case("SYNTH-0001"), "s", "S99", {"case_id": "SYNTH-0001", "x": 1}, "f.json", rules)
    with pytest.raises(KeyError):
        with_expectation(load_manifest(), "SYNTH-0099", entry)


def test_a_new_case_entry_describes_a_case_file_and_the_manifest_rejects_bad_fields():
    from genoarch_training import load_demo_case

    case = load_demo_case(DEMO_DIR / "demo_case_SYNTH-0001.synthetic.json")
    entry = new_case_entry(case, "demo_case_SYNTH-0001.synthetic.json", "a purpose", "no review")
    assert entry.case_file_digest == digest_of(case.to_dict()) and entry.spec_hash == case.spec_hash and entry.expected == []
    data = load_manifest().to_dict()
    data["cases"][0]["kind"] = "B_published_phenopacket"
    with pytest.raises(ValueError):
        DemoManifest.model_validate(data)
    data = load_manifest().to_dict()
    data["synthetic_marker"] = "real"
    with pytest.raises(ValueError):
        DemoManifest.model_validate(data)


def test_digest_matches_and_check_report_ok_property():
    record = {"a": 1}
    assert digest_matches(record, digest_of(record)) and not digest_matches(record, "sha256:" + "0" * 64)
    assert CheckReport("SYNTH-0001", "s", PASS_TOL, "", "", ()).ok and not CheckReport("SYNTH-0001", "s", NOT_RUN, "", "", ()).ok


@pytest.mark.skipif(
    not (INDEX_FILE.is_file() and CALIBRATION_FILE.is_file() and (REPO_ROOT / "core" / "genoarch_core").is_dir()),
    reason="the repository engine or its index is not available",
)
def test_the_real_engine_reproduces_every_stored_expectation():
    """AT3 end to end: replay the three demo cases through the repository's Step 1 engine (about 2 s each) and check them against the stored values."""
    from genoarch_core.engine import Engine
    from genoarch_core.index_io import read_index
    from genoarch_training import load_index

    meta = load_index(INDEX_FILE)["meta"]
    engine = Engine(read_index(str(INDEX_FILE)), json.loads(CALIBRATION_FILE.read_text(encoding="utf-8")))

    def step1(case):
        spec = case["case_spec"]
        return project_step1(engine.analyze(spec["present_phenotypes"], absent=spec["absent_phenotypes"]), case, meta)

    reports = [r for case_id in CASE_IDS for r in replay_case(case_id, {STAGE: step1})]
    assert [r.status for r in reports] == [PASS] * 3, render_report(reports)
