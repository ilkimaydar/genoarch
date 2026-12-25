"""Public API, package layout, and the gap-check evidence: what `genoarch_qa` already does for tasks 1, 2 and 3, probed by running it on the spec's own
examples."""

from __future__ import annotations

import ast
import inspect
import json
import re

import genoarch_release_gate as package
import pytest
from genoarch_qa import (
    GateVerdictFile,
    GoldenManifest,
    LeakageRecordFile,
    Measurement,
    compare_case,
    compare_manifest,
    evaluate,
    golden_diff,
    load_map,
    load_registry,
    normalise_abstention,
)
from genoarch_qa import t1 as qa_t1
from genoarch_qa.abstain import AbstentionMapError
from genoarch_qa.models import GoldenDiff

from ._helpers import FIXTURES, PACKAGE


def _fixture(name):
    data = json.loads((FIXTURES / name).read_text(encoding="utf-8"))
    data.pop("synthetic_notice")
    return data


def test_every_exported_name_resolves_and_the_version_matches_pyproject():
    assert all(hasattr(package, name) for name in package.__all__) and len(set(package.__all__)) == len(package.__all__)
    pyproject = (PACKAGE / "pyproject.toml").read_text(encoding="utf-8")
    assert re.search(r'^version = "%s"$' % re.escape(package.__version__), pyproject, re.M) and package.__version__ == "0.1.0"


def test_pyproject_holds_name_version_and_dependencies_only_with_no_script_or_tool_table():
    pyproject = (PACKAGE / "pyproject.toml").read_text(encoding="utf-8")
    assert 'name = "genoarch-release-gate"' in pyproject and "[tool.pytest" not in pyproject and "[project.scripts]" not in pyproject
    assert re.search(r"^dependencies = \[", pyproject, re.M)


def test_every_module_has_a_docstring_and_imports_only_siblings_pydantic_and_the_standard_library():
    allowed = {"genoarch_qa", "genoarch_schema", "genoarch_dag", "genoarch_resources", "genoarch_release_gate", "pydantic"}
    stdlib = set(__import__("sys").stdlib_module_names)
    for path in sorted((PACKAGE / "genoarch_release_gate").glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        assert ast.get_docstring(tree), path.name
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                roots = {a.name.split(".")[0] for a in node.names}
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                roots = {node.module.split(".")[0]}
            else:
                continue
            assert roots <= allowed | stdlib | {"__future__"}, (path.name, roots)


def test_public_functions_have_type_hints_and_docstrings():
    for name in package.__all__:
        obj = getattr(package, name)
        if inspect.isfunction(obj):
            assert inspect.getdoc(obj), name
            sig = inspect.signature(obj)
            assert sig.return_annotation is not inspect.Signature.empty and all(p.annotation is not inspect.Parameter.empty for p in sig.parameters.values()), (
                name
            )


# ------------------------------------------------------------------------------------------------------ gap check: tasks 1, 2 and 3
def test_task_1_the_registry_covers_s01_to_s15_and_the_gate_rows_and_the_spec_example_verdict_reproduces():
    registry = load_registry()
    stages = {c.stage for c in registry.criteria}
    assert {f"S{n:02d}" for n in range(1, 16)} <= stages and "SL10" in stages and len(registry.criteria) == 132
    assert sum(1 for c in registry.criteria if c.criterion_id.startswith("STEP-")) == 27 and all(
        not c.test_exists for c in registry.criteria if c.criterion_id.startswith("STEP-")
    )
    # SL10 section 2 worked example: a fallback and a measurement on earlier pins give ABSTAINED_NO_DECISION with the exact message
    sub = registry.model_copy(update={"criteria": [c for c in registry.criteria if c.criterion_id in ("S01-A1", "S01-A5", "S05-A2")]})
    pins = {"hpo": "B"}
    verdict = evaluate(
        sub,
        "R1",
        "R1-x",
        pins,
        [
            Measurement(criterion_id="S01-A1", status="PASS", measured="ok", pins=pins),
            Measurement(criterion_id="S01-A5", status="FALLBACK", measured=0.47, pins=pins),
            Measurement(criterion_id="S05-A2", status="PASS", measured="x", pins={"hpo": "A"}),
        ],
    )
    assert verdict.verdict == "ABSTAINED_NO_DECISION" and "criterion S05-A2" in verdict.message and "(PIN_DRIFT)" in verdict.message
    assert verdict.message.endswith("This is not a test failure.")


def test_task_2_the_spec_golden_manifest_validates_and_the_worked_example_cases_compare_as_the_spec_says():
    manifest = GoldenManifest.model_validate(_fixture("golden_manifest_synthetic.json"))
    cases = {c.case_id: c for c in manifest.cases}
    same_set = compare_case(cases["SYN-014"], {"genes": ["G1", "G3", "G2"], "calibrated_confidence": 0.5})
    assert same_set.identical and same_set.hash_match is False  # rank_set equal, bytes differ
    moved = compare_case(cases["SYN-021"], {"diseases": ["D7"]})
    assert not moved.identical
    assert golden_diff([same_set, moved], {"SYN-021": "data pin"}) == GoldenDiff(identical=1, changed_attributed=1, changed_unattributed=0)
    assert [r.case_id for r in compare_manifest(manifest, {})] == [c.case_id for c in manifest.cases]


def test_task_2_the_other_spec_examples_validate_and_the_abstention_map_is_partial_as_reported():
    assert GateVerdictFile.model_validate(_fixture("gate_verdict_synthetic.json")).verdicts
    assert LeakageRecordFile.model_validate(_fixture("leakage_record_synthetic.json")).records
    mapping = load_map()
    assert len(mapping.entries) == 12  # the twelve pairings a source gives (IMP18 report); V01 F15 and theme TH13 stay open
    with pytest.raises(AbstentionMapError) as info:
        normalise_abstention("S99", {"code": "NOT_A_KNOWN_CODE"}, mapping)
    assert "UNMAPPED" in str(info.value)  # every other stage code is unmapped


def test_task_3_the_t1_runner_exists_and_needs_the_spec_directory_and_the_default_seed_is_fixed():
    parameters = inspect.signature(qa_t1.run_t1).parameters
    assert list(parameters)[:1] == ["spec_dir"] and parameters["seed"].default == 20261223 and parameters["property_cases"].default == 100000


def test_the_spec_copies_equal_the_spec_examples_apart_from_the_added_notice(spec_root):
    folder = spec_root / "SL10_examples"
    for name in ("gate_verdict_synthetic.json", "golden_manifest_synthetic.json", "leakage_record_synthetic.json"):
        assert json.loads((folder / name).read_text(encoding="utf-8")) == _fixture(name)
    assert (folder / "release_notes_synthetic.md").read_text(encoding="utf-8") == (FIXTURES / "release_notes_synthetic.md").read_text(encoding="utf-8").split(
        "\n\n", 1
    )[1]
