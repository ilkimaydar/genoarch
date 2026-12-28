"""The package against the specification's own examples folder (copied unchanged into tests/reference/, SYNTHETIC headers kept)."""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest
from genoarch_safety import S14Input, S14Output, rules

from .helpers import worked_result

REFERENCE = Path(__file__).resolve().parent / "reference"


def load_reference_rules():
    spec = importlib.util.spec_from_file_location("s14_reference_rules", REFERENCE / "s14_rules.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


REF = load_reference_rules()
EXAMPLE = json.loads((REFERENCE / "S14_worked_example.synthetic.json").read_text(encoding="utf-8"))


def test_the_copied_example_is_still_marked_synthetic():
    assert EXAMPLE["synthetic"] is True and "invented" in EXAMPLE["note"]
    assert "SYNTHETIC" in (REFERENCE / "s14_rules.py").read_text(encoding="utf-8")[:200]


REFERENCE_SHA256 = {
    "S14_worked_example.synthetic.json": "e499af5a0ef9c24152acef839d17fd1e565a02ad148fa4388ae10193615adecf",
    "s14_input.schema.json": "ecc427e6a96c9cdc7dc6511382dfe8c80904be72f4d62f781f0f7f15e5f038aa",
    "s14_output.schema.json": "e4faa1cda5274bf4041cf9a820eae1c0feaae074ea947692d5f60e6ba6a3f376",
    "s14_rules.py": "19d8b889976a9054fa4db3c3fd6dbaf9e861cda83e694a35b6df5075779dfe87",
    "validate_examples.py.txt": "c0920de09c2d34b0125c8a760ca2d2aaadf5e74b676aeee794ce32735fbac18a",
}


def test_the_copies_are_the_bytes_that_were_copied_from_the_specification_folder():
    """The five files were copied unchanged. The validator is stored with a text suffix because ruff only reads .py files and its one-line style would
    otherwise have to be rewritten (the validator runs as a script, whatever its suffix)."""
    import hashlib

    assert sorted(p.name for p in REFERENCE.iterdir() if p.is_file()) == sorted(REFERENCE_SHA256)
    for name, expected in REFERENCE_SHA256.items():
        assert hashlib.sha256((REFERENCE / name).read_bytes()).hexdigest() == expected, name


def test_the_reference_self_check_still_passes_on_the_copies():
    done = subprocess.run([sys.executable, "-I", str(REFERENCE / "validate_examples.py.txt")], capture_output=True, text=True, check=False)
    assert done.returncode == 0, done.stdout[-400:]
    assert "ALL CHECKS PASSED" in done.stdout


def test_kind_table_equals_the_reference_table():
    assert set(rules.KINDS) == set(REF.KINDS)
    for kind, (level, direction) in REF.KINDS.items():
        assert rules.KINDS[kind].level == level and rules.KINDS[kind].applies_to == direction, kind


def test_fixed_wording_equals_the_reference_wording():
    assert rules.NOTICE == REF.NOTICE
    assert rules.NONE_FOUND == REF.NONE_FOUND and rules.SOME_FOUND == REF.SOME_FOUND and rules.GAP == REF.GAP
    assert rules.CONTEXT_SUFFIX == REF.CONTEXT_SUFFIX and rules.UNDETERMINED == REF.UNDETERMINED
    assert rules.OT_DIRECTION == REF.OT_DIRECTION


def test_the_input_of_the_example_validates():
    inp = S14Input.model_validate({k: v for k, v in EXAMPLE["input"].items()})
    assert [s.kind for s in inp.subjects] == ["target", "compound", "target"]


@pytest.mark.parametrize("index", [0, 1, 2])
def test_each_reference_output_validates_against_the_models(index):
    S14Output.model_validate(EXAMPLE["cases"][index]["output"])


@pytest.mark.parametrize("index", [0, 1, 2])
def test_my_outputs_validate_against_the_reference_json_schema(index):
    jsonschema = pytest.importorskip("jsonschema")
    schema = json.loads((REFERENCE / "s14_output.schema.json").read_text(encoding="utf-8"))
    errors = list(jsonschema.Draft202012Validator(schema).iter_errors(worked_result().outputs[index].to_dict()))
    assert not errors, [e.message[:100] for e in errors[:3]]


@pytest.mark.parametrize("index", [0, 1, 2])
def test_my_flags_match_the_reference_flags_by_kind_and_wording(index):
    mine = worked_result().outputs[index]
    ref = EXAMPLE["cases"][index]["output"]
    assert [(f["kind"], f["evidence_level"], f["applies_to"], f["licence_class"], f["persist"]) for f in ref["flags"]] == [
        (f.kind, f.evidence_level, f.applies_to, f.licence_class, f.persist) for f in mine.flags
    ]
    for ref_flag, flag in zip(ref["flags"], mine.flags):
        assert flag.statement.startswith(ref_flag["statement"].rstrip(".")[:55]), (ref_flag["statement"], flag.statement)
    assert [n["kind"] for n in ref["not_applicable_flags"]] == [n.kind for n in mine.not_applicable_flags]


def test_the_reference_coverage_rows_are_all_present_with_the_same_status():
    for index in range(3):
        mine = {c.source: c.status for c in worked_result().outputs[index].coverage}
        for row in EXAMPLE["cases"][index]["output"]["coverage"]:
            assert mine[row["source"]] == row["status"], row["source"]


def test_the_extra_coverage_rows_are_the_documented_could_not_check_rows():
    extra = {c.source for c in worked_result().outputs[0].coverage} - {r["source"] for r in EXAMPLE["cases"][0]["output"]["coverage"]}
    assert extra == {"Mendelian-randomisation safety atlas (Ferolito26)", "SE-GPS directional score (Duffy25)"}
