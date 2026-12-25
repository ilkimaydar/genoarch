"""The command line and the README walk-through: the worked example gives the golden output byte for byte."""

from __future__ import annotations

import json
import re

import pytest
from genoarch_training.cli import main

from ._helpers import DEMO_DIR, EXAMPLES, PACKAGE_DIR, copy_gallery

SPEC_HASH = "sha256:" + "d" * 64


def run(capsys, *argv):
    code = main([str(a) for a in argv])
    captured = capsys.readouterr()
    return code, captured.out, captured.err


def test_lint_reports_ok_and_names_the_rule_of_a_bad_file(capsys, tmp_path):
    good = DEMO_DIR / "demo_case_SYNTH-0001.synthetic.json"
    bad_data = json.loads(good.read_text(encoding="utf-8"))
    bad_data["accuracy_claims_allowed"] = True
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps(bad_data), encoding="utf-8")
    code, out, _ = run(capsys, "lint", good)
    assert code == 0 and out.startswith("OK ")
    code, out, _ = run(capsys, "lint", good, bad)
    assert code == 1 and "FAIL" in out and "DC-08" in out


def test_gallery_is_ok_for_the_shipped_folder_and_fails_for_a_tampered_one(capsys, tmp_path):
    assert run(capsys, "gallery")[:2] == (0, "gallery: OK\n")
    folder = copy_gallery(tmp_path)
    (folder / "demo_case_SYNTH-0002.synthetic.json").unlink()
    code, out, _ = run(capsys, "gallery", folder)
    assert code == 1 and "DM-02" in out


def test_check_prints_the_golden_report_and_exits_one_on_a_mismatch(capsys):
    code, out, _ = run(capsys, "check", EXAMPLES / "stage_outputs.synthetic.json")
    assert code == 1 and out == (EXAMPLES / "check_report.golden.txt").read_text(encoding="utf-8")


def test_check_exits_zero_when_everything_matches_and_strict_fails_a_missing_output(capsys, tmp_path):
    from genoarch_training import check_outputs

    from .test_manifest_runner import expected_outputs

    outputs = expected_outputs()
    full = tmp_path / "full.json"
    full.write_text(json.dumps({"_label": "SYNTHETIC, not a real person. Test outputs.", **outputs}), encoding="utf-8")
    assert run(capsys, "check", full)[0] == 0
    partial = tmp_path / "partial.json"
    del outputs["SYNTH-0003.phenotype_rank"]
    partial.write_text(json.dumps(outputs), encoding="utf-8")
    assert run(capsys, "check", partial)[0] == 0
    code, out, _ = run(capsys, "check", partial, "--strict")
    assert code == 1 and "NOT_RUN SYNTH-0003" in out and len(check_outputs(outputs)) == 3


def test_check_refuses_an_outputs_file_whose_label_is_not_synthetic_and_a_stray_key(capsys, tmp_path):
    path = tmp_path / "o.json"
    path.write_text(json.dumps({"_label": "Real data", "SYNTH-0001.phenotype_rank": {}}), encoding="utf-8")
    code, out, err = run(capsys, "check", path)
    assert code == 2 and "SYNTHETIC" in err and out == ""
    path.write_text(json.dumps({"SYNTH-0099.phenotype_rank": {}}), encoding="utf-8")
    code, _, err = run(capsys, "check", path)
    assert code == 2 and "no expectation" in err
    code, _, err = run(capsys, "check", tmp_path / "missing.json")
    assert code == 2 and "error:" in err


def test_cards_writes_the_pages_and_the_toy_card_equals_its_golden(capsys, tmp_path):
    code, out, _ = run(capsys, "cards", tmp_path / "out", "--registry", EXAMPLES / "registry.synthetic.json")
    assert code == 0 and "wrote 5 page(s)" in out
    assert (tmp_path / "out" / "method_card_toy_rank.md").read_text(encoding="utf-8") == (EXAMPLES / "method_card_toy_rank.golden.md").read_text(
        encoding="utf-8"
    )
    assert (tmp_path / "out" / "known_limitations.md").is_file() and (tmp_path / "out" / "index.md").is_file()


def test_cards_fails_the_build_for_the_incomplete_shipped_mirror_unless_a_draft_is_asked_for(capsys, tmp_path):
    code, out, err = run(capsys, "cards", tmp_path / "strict")
    assert code == 1 and "build failed" in err
    assert not list((tmp_path / "strict").glob("*.md"))  # nothing is written when the build fails
    code, out, _ = run(capsys, "cards", tmp_path / "draft", "--draft")
    assert code == 0 and "wrote 14 page(s)" in out
    assert "UNVERIFIED" in (tmp_path / "draft" / "method_card_phenotype_rank.md").read_text(encoding="utf-8")


def test_cite_prints_the_golden_block(capsys):
    code, out, _ = run(
        capsys,
        "cite",
        EXAMPLES / "run_record.synthetic.json",
        "--citations",
        EXAMPLES / "citations.synthetic.json",
        "--spec-hash",
        SPEC_HASH,
        "--case-id",
        "SYNTH-0001",
        "--synthetic",
    )
    assert code == 0 and out == (EXAMPLES / "cite_this_run.golden.txt").read_text(encoding="utf-8")


def test_cite_without_citations_says_unverified_and_a_bad_record_is_a_usage_error(capsys, tmp_path):
    code, out, _ = run(capsys, "cite", EXAMPLES / "run_record.synthetic.json")
    assert code == 0 and "UNVERIFIED" in out
    bad = tmp_path / "r.json"
    bad.write_text(json.dumps({"label": "SYNTHETIC"}), encoding="utf-8")
    code, _, err = run(capsys, "cite", bad)
    assert code == 2 and "CiteError" in err


def test_the_readme_walk_through_matches_the_files_it_names():
    readme = (PACKAGE_DIR / "README.md").read_text(encoding="utf-8")
    for name in (
        "stage_outputs.synthetic.json",
        "check_report.golden.txt",
        "registry.synthetic.json",
        "method_card_toy_rank.golden.md",
        "run_record.synthetic.json",
        "citations.synthetic.json",
        "cite_this_run.golden.txt",
    ):
        assert name in readme and (EXAMPLES / name).is_file()
    golden = (EXAMPLES / "check_report.golden.txt").read_text(encoding="utf-8")
    assert golden.strip() in readme  # the README prints the golden check report in full
    cite = (EXAMPLES / "cite_this_run.golden.txt").read_text(encoding="utf-8")
    assert cite.splitlines()[0] in readme and "SYNTHETIC" in readme[:600]


def test_the_readme_names_every_command_every_backlog_task_and_the_integration_shims():
    readme = (PACKAGE_DIR / "README.md").read_text(encoding="utf-8")
    for command in ("lint", "gallery", "check", "cards", "cite"):
        assert f"python -m genoarch_training {command}" in readme
    for n in range(1, 19):
        assert re.search(rf"\bB{n}\b", readme), f"B{n}"
    for shim in ("A10CaseSpecV1", "ResourceCitation", "Step1Expected", "ReliabilityBin"):
        assert shim in readme
    assert "integration shim" in readme and "spec conflict" in readme.lower() and "register" in readme.lower()


@pytest.mark.parametrize("args", [[], ["nonsense"]])
def test_usage_errors_exit_with_status_two(args):
    with pytest.raises(SystemExit) as info:
        main(args)
    assert info.value.code == 2
