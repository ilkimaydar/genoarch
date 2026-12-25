"""The worked example: inputs and golden output are byte-stable, marked synthetic, and the README block prints what the README says."""

import json
import re
import subprocess
import sys

import pytest
from ext_helpers import PACKAGE, StandInCipher, sys_path_lines
from genoarch_variants_ext import Assumptions, dump, walkthrough

INPUTS = PACKAGE / "examples" / "inputs"
GOLDEN = PACKAGE / "examples" / "golden" / "worked_example.json"
NOTICE = "SYNTHETIC, not a real person"


def test_the_committed_inputs_are_what_the_generator_writes(tmp_path):
    names = walkthrough.build_inputs(tmp_path)
    assert names == sorted(p.name for p in INPUTS.iterdir())
    for name in names:
        assert (tmp_path / name).read_bytes() == (INPUTS / name).read_bytes(), name


def test_every_text_input_starts_with_the_notice_and_every_json_input_carries_it():
    for path in sorted(INPUTS.iterdir()):
        text = path.read_text(encoding="ascii")
        if path.suffix == ".json":
            assert json.loads(text)["synthetic_notice"] == NOTICE
        elif path.name != "register.tsv":  # the register format has a fixed first header line; its rows say SYNTHETIC in verified_by
            assert text.splitlines()[0] == NOTICE, path.name
    assert "SYNTHETIC" in (INPUTS / "register.tsv").read_text(encoding="ascii").splitlines()[1]


def test_the_golden_output_is_byte_stable_and_marked():
    first = dump(walkthrough.run(INPUTS))
    assert first == dump(walkthrough.run(INPUTS)) == GOLDEN.read_text(encoding="ascii")
    assert json.loads(first)["synthetic_notice"] == NOTICE
    assert first.endswith("}\n") and first.isascii()


def test_the_walkthrough_shows_the_failure_rule_and_the_recovery():
    out = json.loads(GOLDEN.read_text(encoding="ascii"))
    assert out["lift"]["status"] == "abstained" and out["lift"]["abstention"]["code"] == "LIFT_FAILURE"
    second = out["lift_without_gap_variant"]
    assert second["status"] == "lifted" and second["counts"]["swapped"] == 1 and second["unlifted"][0]["reason"] == "CHRM_HELD_OUT"
    assert out["sealed"]["status"].startswith("not run")
    assert out["panel"]["self_check"]["wrong"] == 0 and out["registry"]["unknown_platform"] == []


def test_the_sealed_step_of_the_walkthrough_runs_with_a_cipher_and_a_review_record():
    out = walkthrough.run(INPUTS, cipher=StandInCipher(), settings=Assumptions(legal_review_record="REVIEW-SYN-1"))
    assert out["sealed"]["manifest"]["n_variants"] == 1 and out["sealed"]["matches"]["n_match"] == 1


def test_the_readme_block_runs_and_prints_what_the_readme_says():
    readme = (PACKAGE / "README.md").read_text(encoding="utf-8")
    block = re.search(r"```python\n(.*?)```", readme, re.S).group(1)
    expected = re.search(r"```text\n(.*?)```", readme, re.S).group(1)
    code = sys_path_lines() + f"import os\nos.chdir({str(PACKAGE.parent.parent)!r})\n" + block
    out = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True, timeout=120)
    assert out.returncode == 0, out.stderr[-500:]
    assert out.stdout == expected


@pytest.mark.parametrize("name", ["exons.tsv", "register.tsv"])
def test_the_register_pin_in_the_inputs_matches_the_exon_table(name):
    import hashlib

    register = (INPUTS / "register.tsv").read_text(encoding="ascii").splitlines()[1]
    data = (INPUTS / "exons.tsv").read_bytes()
    assert f"exons.tsv|{hashlib.sha256(data).hexdigest()}|{len(data)}" in register
