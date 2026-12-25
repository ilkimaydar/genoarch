"""The validator job plan: digests, refusals, the abstention without a runner, and the GPL boundary (no import, no vendored copy)."""
import ast
import hashlib
from pathlib import Path

import pytest
from genoarch_intake_ext import AdapterPolicy
from genoarch_intake_ext.ci_job import plan_job, run_job

FILES = {"b.phenopacket.json": b'{"id": "b"}', "a.phenopacket.json": b'{"id": "a"}'}
PACKAGE = Path(__file__).resolve().parent.parent / "genoarch_intake_ext"


def test_the_plan_is_sorted_and_carries_a_digest_of_each_file():
    plan = plan_job(FILES)
    assert plan.placement == "CI_ONLY" and [f.name for f in plan.files] == ["a.phenopacket.json", "b.phenopacket.json"]
    assert plan.files[0].sha256 == hashlib.sha256(FILES["a.phenopacket.json"]).hexdigest()


@pytest.mark.parametrize("name", ["../a.json", "dir/a.json", "a.txt", "a.json.exe", "", "a b.json", "x" * 90 + ".json"])
def test_a_name_with_a_path_or_a_wrong_extension_is_refused(name):
    with pytest.raises(ValueError):
        plan_job({name: b"{}"})


def test_without_a_runner_the_job_abstains_and_checks_nothing():
    report = run_job(plan_job(FILES), FILES)
    assert report.verdicts == [] and report.abstention is not None and report.abstention.code == "ADAPT_VALIDATOR_NOT_WIRED"


def test_a_runner_result_of_zero_passes_and_anything_else_fails():
    plan = plan_job(FILES)
    report = run_job(plan, FILES, lambda name, content: 0 if name.startswith("a.") else 3)
    assert [(v.name, v.exit_code, v.status) for v in report.verdicts] == [("a.phenopacket.json", 0, "PASSED"), ("b.phenopacket.json", 3, "FAILED")]
    assert report.counts == {"FAILED": 1, "PASSED": 1} and report.abstention is None


def test_a_file_that_changed_after_planning_is_refused():
    plan = plan_job(FILES)
    with pytest.raises(ValueError):
        run_job(plan, {**FILES, "a.phenopacket.json": b'{"id": "changed"}'}, lambda name, content: 0)
    with pytest.raises(ValueError):
        run_job(plan, {"a.phenopacket.json": FILES["a.phenopacket.json"]}, lambda name, content: 0)


def test_the_other_placement_value_plans_nothing():
    plan = plan_job(FILES, AdapterPolicy(validator_placement="NOT_USED"))
    assert plan.files == [] and plan.placement == "NOT_USED" and plan.abstention is not None and plan.abstention.code == "ADAPT_VALIDATOR_NOT_USED"
    report = run_job(plan, FILES, lambda name, content: 0)
    assert report.verdicts == [] and report.abstention == plan.abstention


def test_the_runner_is_called_once_per_file_and_nothing_else_runs():
    seen = []
    run_job(plan_job(FILES), FILES, lambda name, content: seen.append(name) or 0)
    assert seen == ["a.phenopacket.json", "b.phenopacket.json"]


def test_the_gpl_tool_is_never_imported_and_no_jar_or_java_file_is_in_the_package():
    for path in sorted(PACKAGE.glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        names = {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
        names |= {(n.module or "") for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
        assert not {n for n in names if n.split(".")[0] in {"phenopackettools", "phenopackets", "subprocess", "jpype", "py4j"}}, path.name
    assert not [p for p in PACKAGE.parent.rglob("*") if p.suffix in {".jar", ".java", ".class"}]
