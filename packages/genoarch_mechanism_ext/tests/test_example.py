"""The worked example: golden bytes, the README block, the command line and the integration with IMP28 and IMP37."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys

import pytest
from genoarch_mechanism_ext import __version__
from genoarch_mechanism_ext.__main__ import main
from genoarch_mechanism_ext.example import render, run_example
from helpers import CASE, EXAMPLES, GOLDEN, PACKAGE, SIBLINGS, case

ENV_PATHS = os.pathsep.join(str(p) for p in [PACKAGE, *(PACKAGE.parent / name for name in SIBLINGS)])
README = (PACKAGE / "README.md").read_text(encoding="utf-8") if (PACKAGE / "README.md").exists() else ""


def test_the_golden_file_is_byte_stable():
    assert render(run_example(CASE, EXAMPLES)) == GOLDEN.read_text(encoding="utf-8")


def test_two_runs_give_the_same_bytes():
    assert render(run_example(CASE, EXAMPLES)) == render(run_example(CASE, EXAMPLES))


def test_the_case_file_and_golden_carry_the_synthetic_notice():
    for path in (CASE, GOLDEN):
        assert json.loads(path.read_text(encoding="utf-8"))["synthetic_notice"] == "SYNTHETIC, not a real person"


def test_every_json_example_has_the_notice():
    paths = list(EXAMPLES.rglob("*.json"))
    assert len(paths) >= 7
    for path in paths:
        assert json.loads(path.read_text(encoding="utf-8"))["synthetic_notice"] == "SYNTHETIC, not a real person", path.name


def test_the_golden_shows_the_main_behaviours():
    golden = json.loads(GOLDEN.read_text(encoding="utf-8"))
    assert golden["s06"]["gtex"]["rows_closed_after_scope"] is True and golden["s06"]["gtex"]["storable"]["values_stored"] is False
    assert golden["s06"]["affected"]["review_status"] == "UNREVIEWED_DRAFT"
    kinds = {a["code"]: a["kind"] for a in golden["s06"]["abstentions"]}
    assert kinds == {"TISSUE_NOT_COVERED": "abstention", "LICENCE_GATE": "denial"}
    assert golden["s07"]["prep"]["preregistration_problems"] == [] and golden["s07"]["privacy"]["scan_ok"] is True
    assert {c["resource"]: c.get("code") for c in golden["s07"]["reference_checks"]} == {
        "zenodo_4646823": None,
        "gtex_summaries": "CLASS_CLAIM_TOO_OPEN",
        "hmdb": "RESOURCE_EXCLUDED",
        "pride": "NO_DATABLE_PIN",
    }


def test_the_cli_prints_the_golden(capsys):
    assert main(["example", "--case", str(CASE), "--base", str(EXAMPLES)]) == 0
    assert capsys.readouterr().out == GOLDEN.read_text(encoding="utf-8")


def test_the_cli_writes_a_file(tmp_path):
    out = tmp_path / "out.json"
    assert main(["example", "--case", str(CASE), "--base", str(EXAMPLES), "--out", str(out)]) == 0
    assert out.read_text(encoding="utf-8") == GOLDEN.read_text(encoding="utf-8")


def test_s07_prep_from_the_command_line(tmp_path):
    record = tmp_path / "record.json"
    record.write_text(json.dumps(case()["s07"]["local"]), encoding="utf-8")
    bundle, manifest = tmp_path / "bundle.json", tmp_path / "manifest.json"
    assert main(["s07-prep", str(record), "--bundle-out", str(bundle), "--manifest-out", str(manifest)]) == 0
    assert json.loads(manifest.read_text(encoding="utf-8"))["mode"] == "results" and "lab_note" not in bundle.read_text(encoding="utf-8")


SENTINEL = "SENTINEL-9f3c-variant"


@pytest.mark.parametrize(
    "mutate, text",
    [
        (lambda r: r["candidates"][0].__setitem__("variant", SENTINEL), "bundle invalid"),
        (lambda r: r["lanes"][0]["rows"][0].__setitem__("bam", SENTINEL), "bundle invalid"),
        (lambda r: r.__setitem__("nota_prior", SENTINEL), "nota_prior"),
        (lambda r: r.__setitem__("knowledge_asof", SENTINEL), "knowledge_asof"),
    ],
)
def test_a_refusal_names_the_place_and_never_the_value(tmp_path, capsys, mutate, text):
    record = json.loads(json.dumps(case()["s07"]["local"]))
    mutate(record)
    path = tmp_path / "record.json"
    path.write_text(json.dumps(record), encoding="utf-8")
    status = main(["s07-prep", str(path), "--bundle-out", str(tmp_path / "b.json"), "--manifest-out", str(tmp_path / "m.json")])
    captured = capsys.readouterr()
    assert status == 2 and SENTINEL not in captured.err + captured.out and "Traceback" not in captured.err and text in captured.err


def test_a_file_that_is_not_json_is_refused_without_its_content(tmp_path, capsys):
    path = tmp_path / "bad.json"
    path.write_text("{" + SENTINEL, encoding="utf-8")
    assert main(["s07-prep", str(path), "--bundle-out", str(tmp_path / "b"), "--manifest-out", str(tmp_path / "m")]) == 2
    assert SENTINEL not in capsys.readouterr().err


def test_a_missing_file_is_refused(tmp_path, capsys):
    assert main(["s07-prep", str(tmp_path / "nope.json"), "--bundle-out", str(tmp_path / "b"), "--manifest-out", str(tmp_path / "m")]) == 2


def test_a_command_line_mistake_returns_64(capsys):
    assert main(["no-such-command"]) == 64


def test_hosted_pipeline_option_is_refused_by_code_only(tmp_path):
    from genoarch_mechanism_ext import ASSUMED, PrepRefused, prepare

    with pytest.raises(PrepRefused) as err:
        prepare(case()["s07"]["local"], ASSUMED.with_option("OD-054", "B"))
    assert err.value.code == "HOSTED_PIPELINE"


def block_after(marker):
    match = re.search(re.escape(marker) + r"\s*```[a-z]*\n(.*?)```", README, re.S)
    assert match, marker
    return match.group(1)


def test_the_readme_example_prints_what_the_readme_says():
    code, expected = block_after("<!-- readme-test:run -->"), block_after("<!-- readme-test:expect -->")
    env = {"PATH": os.environ.get("PATH", ""), "PYTHONPATH": ENV_PATHS, "PYTHONHASHSEED": "0"}
    result = subprocess.run([sys.executable, "-c", code], cwd=PACKAGE.parents[1], env=env, capture_output=True, text=True, timeout=60, check=False)
    assert result.returncode == 0, result.stderr[-1500:]
    assert result.stdout == expected


def test_the_readme_names_the_version_every_export_and_the_safety_lines():
    import genoarch_mechanism_ext as pkg

    assert f"Version {__version__}" in README
    for name in pkg.__all__:
        assert name.startswith("__") or name in README, name
    for phrase in (
        "Research use only",
        "SYNTHETIC, not a real person",
        "integration shim",
        "UNVERIFIED",
        "What this does not do",
        "Spec conflicts",
        "DEFAULT_ASSUMED",
    ):
        assert phrase.lower() in README.lower(), phrase


def test_the_readme_lists_every_pool_task():
    rows = re.findall(r"^\| (S0[67]/\d+) \| .+ \| (BUILT|PARTIAL|NOT BUILT|BUILT_IN_R12)", README, re.M)
    assert [r[0] for r in rows] == ["S06/2", "S06/3", "S06/4", "S06/7", "S06/11", "S07/2", "S07/3", "S07/7", "S07/8", "S07/16"]


def test_the_golden_hash_in_the_readme_matches_the_golden_file():
    golden = json.loads(GOLDEN.read_text(encoding="utf-8"))
    assert golden["s07"]["engine"]["output_hash"] in README
