"""The worked examples: the committed inputs and golden outputs are what the generator produces, the command line prints the golden text, and an input
without the SYNTHETIC header is refused."""

from __future__ import annotations

import contextlib
import importlib.util
import io
import json

import pytest
from genoarch_entry import cli
from genoarch_entry.cli import consent_report, question_report

from ._helpers import EXAMPLES, PACKAGE_DIR, load_json

GOLDEN = EXAMPLES / "golden"


def _generator():
    spec = importlib.util.spec_from_file_location("make_examples_for_test", PACKAGE_DIR / "scripts" / "make_examples.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_committed_examples_and_golden_files_are_exactly_what_the_generator_produces():
    generator = _generator()
    for rel, text in generator.build().items():
        assert (PACKAGE_DIR / rel).read_text(encoding="utf-8") == text, rel
    assert generator.main(["--check"]) == 0


def test_every_golden_file_has_a_generator_entry_and_no_stray_file_exists():
    produced = {rel.split("/")[-1] for rel in _generator().build() if rel.startswith("examples/golden/")}
    assert {p.name for p in GOLDEN.glob("*")} == produced


def _run_cli(*args):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = cli.main(list(args))
    return code, out.getvalue()


def test_the_question_command_prints_the_golden_text(monkeypatch):
    code, text = _run_cli("question", str(EXAMPLES / "question_run.input.synthetic.json"))
    assert code == 0 and text == (GOLDEN / "question_run.out.txt").read_text(encoding="utf-8")
    code, text = _run_cli("question", str(EXAMPLES / "question_run.input.synthetic.json"), "--purpose")
    assert code == 0 and text == (GOLDEN / "question_run_purpose.out.txt").read_text(encoding="utf-8")


def test_the_consent_command_prints_the_golden_text_and_exits_1_when_the_event_is_refused():
    path = str(EXAMPLES / "consent_run.input.synthetic.json")
    code, text = _run_cli("consent", path, "withdrawn")
    assert code == 0 and text == (GOLDEN / "consent_withdrawn.out.txt").read_text(encoding="utf-8")
    code, text = _run_cli("consent", path, "scope_sharing")
    assert code == 0 and text == (GOLDEN / "consent_scope_sharing.out.txt").read_text(encoding="utf-8")
    code, text = _run_cli("consent", path, "withdrawn", "--actor", "script")
    assert code == 1 and text == (GOLDEN / "consent_script_refused.out.txt").read_text(encoding="utf-8")


def test_the_golden_question_run_shows_the_designed_outcome():
    text = (GOLDEN / "question_run.out.txt").read_text(encoding="utf-8")
    assert "S11 DENIED GOV_USE_NOT_PERMITTED" in text and "S06 SUCCEEDED ok" in text and "sent 4 payloads, identifiers only: S06, S09, S14, 4c" in text
    assert "S10 SKIPPED not_offered" in text and "S01 SKIPPED no_case" in text and "No patient case was analysed." in text
    purpose = (GOLDEN / "question_run_purpose.out.txt").read_text(encoding="utf-8")
    assert "S11 SUCCEEDED ok" in purpose and "sent 5 payloads" in purpose


def test_the_golden_withdrawal_shows_eleven_receipts_a_seven_day_purge_and_a_marked_sent_export():
    text = (GOLDEN / "consent_withdrawn.out.txt").read_text(encoding="utf-8")
    assert "receipts 11" in text and "purge queued 5, due 2026-12-30T12:00:00Z" in text and "consent_void True, recipient_notice_due True" in text
    assert (
        "use run deny GOV_NOT_ACTIVE, use export deny GOV_NOT_ACTIVE" in text
        and "as-of replay replay_impossible" in text
        and "audit rows 11, chain problems 0" in text
    )


@pytest.mark.parametrize("name", ["question_run.input.synthetic.json", "consent_run.input.synthetic.json"])
def test_a_file_without_the_synthetic_header_is_refused(tmp_path, name):
    data = load_json(EXAMPLES / name)
    data["header"] = "A real person"
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps(data), encoding="utf-8")
    command = ["question", str(bad)] if name.startswith("question") else ["consent", str(bad), "withdrawn"]
    with pytest.raises(SystemExit) as caught:
        cli.main(command)
    assert "SYNTHETIC header" in str(caught.value)
    data.pop("example_marker")
    data["header"] = "SYNTHETIC, not a real person"
    bad.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(SystemExit):
        cli.main(command)


def test_the_report_functions_are_the_ones_the_golden_files_come_from():
    data = load_json(EXAMPLES / "question_run.input.synthetic.json")
    assert "\n".join(question_report(data)) + "\n" == (GOLDEN / "question_run.out.txt").read_text(encoding="utf-8")
    scenario = load_json(EXAMPLES / "consent_run.input.synthetic.json")
    assert "\n".join(consent_report(scenario, "withdrawn", "human_admin", None)) + "\n" == (GOLDEN / "consent_withdrawn.out.txt").read_text(encoding="utf-8")
