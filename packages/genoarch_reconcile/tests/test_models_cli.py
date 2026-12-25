"""Closed models, id patterns and the command line."""
import json

import pytest
from _util import EXAMPLES, example
from genoarch_reconcile import S05Input
from genoarch_reconcile.__main__ import main
from genoarch_reconcile.models_sb5 import S5aInput, S5bInput, S6aInput
from pydantic import ValidationError


@pytest.mark.parametrize("name", ["s05_answered.input.json", "s05_abstained.input.json", "worked_case.input.json"])
def test_the_s05_inputs_validate(name):
    assert S05Input(**example(name)).case_id


def test_the_sb5_inputs_validate():
    assert S5aInput(**example("5a.input.json")) and S5bInput(**example("5b.input.json")) and S6aInput(**example("6a.input.json"))


@pytest.mark.parametrize("model,name", [(S05Input, "s05_answered.input.json"), (S5aInput, "5a.input.json"), (S5bInput, "5b.input.json"),
                                        (S6aInput, "6a.input.json")])
def test_models_are_closed_an_unknown_field_is_refused(model, name):
    with pytest.raises(ValidationError):
        model(**{**example(name), "surprise": 1})


def test_a_model_is_frozen():
    inp = S05Input(**example("s05_answered.input.json"))
    with pytest.raises(ValidationError):
        inp.alpha = 0.5


def test_bad_identifiers_and_ranges_are_refused():
    base = example("s05_answered.input.json")
    with pytest.raises(ValidationError):
        S05Input(**{**base, "alpha": 1.5})
    bad = json.loads(json.dumps(base))
    bad["variants"][0]["id"] = "chr1-100-A-C"
    with pytest.raises(ValidationError):
        S05Input(**bad)
    bad = json.loads(json.dumps(base))
    bad["phenotype"]["diseases"][0]["id"] = "not an id"
    with pytest.raises(ValidationError):
        S05Input(**bad)
    five = example("5a.input.json")
    five["recorded"][0]["hpo_id"] = "HP:12"
    with pytest.raises(ValidationError):
        S5aInput(**five)


def test_the_cli_reproduces_the_worked_case_golden(capsys):
    argv = ["reconcile", str(EXAMPLES / "worked_case.input.json"), "--resources", str(EXAMPLES / "s05_resources.synthetic.json"),
            "--certificate", str(EXAMPLES / "s05_certificate.synthetic.json")]
    assert main(argv) == 0
    assert capsys.readouterr().out == (EXAMPLES / "golden" / "worked_case.json").read_text(encoding="utf-8")


def test_the_cli_runs_5a_and_5b(capsys):
    assert main(["5a", str(EXAMPLES / "5a.input.json"), "--ontology", str(EXAMPLES / "hpo_slice_v2026-09-01.json")]) == 0
    assert capsys.readouterr().out == (EXAMPLES / "golden" / "5a.json").read_text(encoding="utf-8")
    assert main(["5b", str(EXAMPLES / "5b.input.json")]) == 0
    assert capsys.readouterr().out == (EXAMPLES / "golden" / "5b.json").read_text(encoding="utf-8")


def test_check_examples_fails_when_a_golden_file_is_changed(tmp_path, capsys):
    import shutil
    shutil.copytree(EXAMPLES, tmp_path / "ex")
    gold = tmp_path / "ex" / "golden" / "6a.json"
    gold.write_text(gold.read_text(encoding="utf-8").replace("Moderate", "Strong", 1), encoding="utf-8")
    assert main(["check-examples", "--dir", str(tmp_path / "ex")]) == 1
    assert "FAIL" in capsys.readouterr().out
