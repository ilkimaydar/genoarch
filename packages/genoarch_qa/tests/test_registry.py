"""The criterion registry: its shape, the rows the specs state, and the sync check against a spec directory."""
from __future__ import annotations

import json
from pathlib import Path

import pytest
from genoarch_qa import registry
from genoarch_qa.registry import Criterion, RegistryFile, load_registry
from pydantic import ValidationError

REG = load_registry()
BY_ID = REG.by_id()


def doc(**over):
    base = {"criterion_id": "C-1", "stage": "S01", "target": "R1", "class": "blocker", "alpha": None,
            "threshold_ref": {"spec": "S01", "section": "8", "text": "invented threshold"}, "threshold_status": "SET", "threshold_basis": None,
            "id_source": "spec", "test_exists": True, "class_basis": "invented"}
    base.update(over)
    return base


def test_the_packaged_registry_loads_and_has_the_expected_size():
    assert len(REG.criteria) == 132
    assert len({c.criterion_id for c in REG.criteria}) == 132


def test_every_stage_s01_to_s15_has_rows():
    stages = {c.stage for c in REG.criteria}
    assert {f"S{n:02d}" for n in range(1, 16)} <= stages and "SL10" in stages


def test_row_counts_per_stage():
    counts = {}
    for c in REG.criteria:
        counts[c.stage] = counts.get(c.stage, 0) + 1
    assert {k: counts[k] for k in ("S01", "S02", "S03", "S04", "S05", "S06", "S07", "S08", "S09", "S10", "S11", "S12", "S13", "S14", "S15")} == {
        "S01": 6, "S02": 6, "S03": 7, "S04": 8, "S05": 5, "S06": 7, "S07": 10, "S08": 5, "S09": 7, "S10": 8, "S11": 7, "S12": 6, "S13": 5, "S14": 7, "S15": 4}


@pytest.mark.parametrize(("cid", "cls", "alpha", "target"), [
    ("S01-A1", "blocker", None, "R1"), ("S01-A5", "fail_closed", 0.1, "R1"), ("S01-A6", "report_only", None, "R1"), ("S03-A3", "blocker", 0.05, "R1"),
    ("S05-A2", "fail_closed", 0.1, "R1"), ("S05-A4", "fail_closed", None, "R1"), ("S05-A3", "blocker", 0.1, "R1"), ("S06-E1", "fail_closed", None, "R1"),
    ("S06-E2", "blocker", None, "R1"), ("S07-AT1", "blocked_allowed", None, "R2"), ("S07-AT2", "blocker", None, "R2"), ("S08-a", "blocker", None, "R1"),
    ("S08-e", "report_only", None, "R2"), ("S09-AT2", "blocker", 0.1, "R1"), ("S09-SINGLETON", "report_only", None, "R1"), ("S10-C1", "blocker", None, "R1"),
    ("S10-C2", "report_only", None, "R2"), ("S10-SITE", "report_only", None, "R2"), ("S12-1", "blocker", None, "R2"), ("S13-1", "fail_closed", None, "R2"),
    ("S14-AT1", "blocker", None, "R1"), ("S14-REPLAY", "report_only", None, "R1"), ("S15-ACC2", "blocker", None, "R1"), ("EVAL-LEAKAGE", "blocker", None, "R1"),
    ("EVAL-HEADLINE-PAIR", "blocker", None, "R1")])
def test_class_alpha_and_target_of_known_rows(cid, cls, alpha, target):
    c = BY_ID[cid]
    assert (c.class_, c.alpha, c.target) == (cls, alpha, target)


def test_the_sl10_example_row_ids_exist():
    for cid in ("S01-A1", "S01-A5", "S01-A6", "S05-A2", "S06-E1", "S07-AT1", "S12-1", "EVAL-LEAKAGE"):
        assert cid in BY_ID


def test_threshold_numbers_are_copied_from_the_specs():
    assert "0.479" in BY_ID["S01-A5"].threshold_ref.text and "0.344" in BY_ID["S01-A5"].threshold_ref.text
    assert "0.12" in BY_ID["S05-A2"].threshold_ref.text
    assert "0.55" in BY_ID["S06-E1"].threshold_ref.text
    assert "22/26" in BY_ID["S07-AT1"].threshold_ref.text and "24/26" in BY_ID["S07-AT1"].threshold_ref.text
    assert "842 and 1,102" in BY_ID["S12-1"].threshold_ref.text
    assert "299 or more" in BY_ID["S04-A8"].threshold_ref.text
    assert "98%" in BY_ID["S08-b"].threshold_ref.text


def test_thresholds_the_specs_leave_open_are_unset():
    unset = {c.criterion_id for c in REG.criteria if c.threshold_status == "UNSET"}
    assert {"S09-SINGLETON", "S14-REPLAY"} <= unset
    assert all(c.threshold_basis for c in REG.criteria if c.threshold_status == "UNSET")


def test_steps_with_no_test_are_listed_and_not_run():
    steps = [c for c in REG.criteria if c.criterion_id.startswith("STEP-")]
    assert len(steps) == 27
    assert not any(c.test_exists for c in steps)
    assert {c.criterion_id for c in steps} >= {"STEP-F1a", "STEP-2a", "STEP-8d", "STEP-17d", "STEP-F1", "STEP-F6", "STEP-16", "STEP-17"}
    assert all(c.threshold_status == "UNSET" and c.class_ == "blocker" for c in steps)


def test_only_report_only_rows_may_have_no_threshold():
    assert all(c.class_ == "report_only" for c in REG.criteria if c.threshold_status == "NOT_APPLICABLE")


def test_derived_ids_are_flagged():
    assert BY_ID["S02-BUILD"].id_source == "derived" and BY_ID["S15-ACC1"].id_source == "derived"
    assert BY_ID["S01-A1"].id_source == "spec" and BY_ID["S08-a"].id_source == "spec"


def test_every_row_says_where_its_class_comes_from():
    assert all(len(c.class_basis) > 10 for c in REG.criteria)
    assert "reading" in BY_ID["S13-1"].class_basis and "reading" in BY_ID["S02-CONF"].class_basis


def test_a_threshold_text_is_a_quote_not_a_summary():
    for c in REG.criteria:
        assert 1 <= len(c.threshold_ref.text) <= 2000 and "\n" not in c.threshold_ref.text


# ---- model rules ------------------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize(("change", "rule_id"), [
    ({"threshold_status": "NOT_APPLICABLE"}, "REG-01"), ({"threshold_status": "UNSET"}, "REG-02"),
    ({"test_exists": False}, "REG-04"), ({"test_exists": False, "threshold_status": "SET"}, "REG-04")])
def test_criterion_rules(change, rule_id):
    with pytest.raises(ValidationError) as caught:
        Criterion.model_validate(doc(**change))
    assert rule_id in {e["type"] for e in caught.value.errors()}


def test_a_report_only_row_may_have_no_threshold():
    Criterion.model_validate(doc(**{"class": "report_only", "threshold_status": "NOT_APPLICABLE"}))


def test_reg03_ids_are_distinct_and_reg05_sources_exist():
    data = json.loads(registry.DATA_FILE.read_text(encoding="utf-8"))
    dup = {**data, "criteria": data["criteria"] + [data["criteria"][0]]}
    with pytest.raises(ValidationError) as caught:
        RegistryFile.model_validate(dup)
    assert "REG-03" in {e["type"] for e in caught.value.errors()}
    missing = {**data, "sources": {k: v for k, v in data["sources"].items() if k != "S01"}}
    with pytest.raises(ValidationError) as caught:
        RegistryFile.model_validate(missing)
    assert "REG-05" in {e["type"] for e in caught.value.errors()}


# ---- sync against a spec directory --------------------------------------------------------------------------------------------------------------
def tiny_registry(tmp_path: Path, quote="the invented threshold"):
    text = "# Spec\n\n## 7. Other\n\nnot here\n\n## 8. Evaluation\n\n- A1 " + quote + ".\n\n## 9. Next\n\nlater\n"
    path = tmp_path / "S01 - invented.md"
    path.write_text(text, encoding="utf-8")
    import hashlib
    sha = hashlib.sha256(text.encode()).hexdigest()
    reg = RegistryFile.model_validate({"registry_version": "t", "read_on": "2026-12-23", "note": "invented", "sources": {"S01": {"file": path.name,
    "sha256": sha}},
                                       "criteria": [doc(threshold_ref={"spec": "S01", "section": "8", "text": "A1 " + quote + "."})]})
    return reg, path


def test_sync_passes_on_a_matching_spec(tmp_path):
    reg, _ = tiny_registry(tmp_path)
    report = registry.registry_sync(reg, tmp_path)
    assert report.ok and report.changed_specs == []


def test_sync_finds_a_missing_quote_after_the_spec_changes(tmp_path):
    reg, path = tiny_registry(tmp_path)
    path.write_text(path.read_text(encoding="utf-8").replace("invented threshold", "invented limit"), encoding="utf-8")
    report = registry.registry_sync(reg, tmp_path)
    assert not report.ok and report.missing_quotes == ["C-1"] and report.changed_specs == ["S01"]


def test_sync_reports_a_changed_hash_without_failing_when_the_quote_holds(tmp_path):
    reg, path = tiny_registry(tmp_path)
    path.write_text(path.read_text(encoding="utf-8") + "\nan unrelated line\n", encoding="utf-8")
    report = registry.registry_sync(reg, tmp_path)
    assert report.ok and report.changed_specs == ["S01"]


def test_sync_reads_only_the_named_section(tmp_path):
    reg, path = tiny_registry(tmp_path)
    text = path.read_text(encoding="utf-8").replace("## 8. Evaluation", "## 8. Evaluation\n\nnothing").replace("- A1 the invented threshold.", "")
    text = text.replace("not here", "- A1 the invented threshold.")
    path.write_text(text, encoding="utf-8")
    assert registry.registry_sync(reg, tmp_path).missing_quotes == ["C-1"]


def test_sync_reports_a_missing_file(tmp_path):
    reg, path = tiny_registry(tmp_path)
    path.unlink()
    assert registry.registry_sync(reg, tmp_path).missing_files == ["S01"]


def test_sync_against_the_real_specs(spec_root):
    report = registry.registry_sync(REG, spec_root)
    assert report.missing_files == [] and report.missing_quotes == []


def test_the_generator_reproduces_the_data_file(spec_root, tmp_path):
    import importlib.util
    spec = importlib.util.spec_from_file_location("build_registry", Path(__file__).resolve().parents[1] / "tools" / "build_registry.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    built = module.build(spec_root)
    assert built["criteria"] == json.loads(registry.DATA_FILE.read_text(encoding="utf-8"))["criteria"]


# ---- threshold change detection -----------------------------------------------------------------------------------------------------------------
def test_threshold_changes_names_edited_rows():
    data = json.loads(registry.DATA_FILE.read_text(encoding="utf-8"))
    edited = json.loads(json.dumps(data))
    edited["criteria"][0]["threshold_ref"]["text"] += " (edited)"
    edited["criteria"][1]["class"] = "report_only"
    edited["criteria"][1]["threshold_status"] = "NOT_APPLICABLE"
    new = RegistryFile.model_validate(edited)
    assert registry.threshold_changes(REG, new) == sorted([data["criteria"][0]["criterion_id"], data["criteria"][1]["criterion_id"]])
    assert registry.threshold_changes(REG, REG) == []


def test_threshold_changes_sees_added_and_removed_rows():
    data = json.loads(registry.DATA_FILE.read_text(encoding="utf-8"))
    removed = RegistryFile.model_validate({**data, "criteria": data["criteria"][1:]})
    assert registry.threshold_changes(REG, removed) == [data["criteria"][0]["criterion_id"]]
