"""The check command refuses a folder whose files do not match their manifest, as the gallery command does (V17-IMP49-006)."""

import json

from genoarch_training.cli import main

from ._helpers import EXAMPLES, copy_gallery

OUTPUTS = EXAMPLES / "stage_outputs.synthetic.json"


def run(capsys, *argv):
    code = main([str(a) for a in argv])
    captured = capsys.readouterr()
    return code, captured.out, captured.err


def test_an_expected_file_edited_after_the_manifest_was_written_is_noticed_by_check(capsys, tmp_path):
    folder = copy_gallery(tmp_path)
    target = folder / "demo_case_SYNTH-0001.expected_step1.json"
    data = json.loads(target.read_text(encoding="utf-8"))
    data["note_added_after_the_manifest"] = "edited"
    target.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    assert run(capsys, "gallery", folder)[0] == 1  # the gallery command already notices
    code, out, _ = run(capsys, "check", OUTPUTS, "--dir", folder)
    assert code == 1 and "DM-05" in out and "SYNTH-0001" in out and "PASS" not in out


def test_check_on_an_untouched_copy_prints_the_same_report_as_the_shipped_folder(capsys, tmp_path):
    shipped = run(capsys, "check", OUTPUTS)
    copied = run(capsys, "check", OUTPUTS, "--dir", copy_gallery(tmp_path))
    assert copied == shipped and shipped[1] == (EXAMPLES / "check_report.golden.txt").read_text(encoding="utf-8")
