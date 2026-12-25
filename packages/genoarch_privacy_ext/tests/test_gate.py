"""F3-14: the acceptance suite AT-1 to AT-8 and the gate report. The report is a measurement of synthetic inputs, not a release decision."""

from __future__ import annotations

import json
import os
import re
from pathlib import Path

import pytest
from genoarch_privacy import load_fixture_corpus, make_context, synthetic_label_table
from genoarch_privacy_ext import gate, harness

IDS = ["AT-1", "AT-2", "AT-3", "AT-4", "AT-5", "AT-6", "AT-7", "AT-8"]


@pytest.fixture(scope="module")
def report():
    return gate.run_acceptance()


def row(report, at_id):
    return next(r for r in report.rows if r.id == at_id)


def test_one_row_per_acceptance_test_in_order_with_an_allowed_status(report):
    assert [r.id for r in report.rows] == IDS
    assert all(r.status in gate.STATUSES for r in report.rows)
    assert sum(report.counts.values()) == 8


def test_at4_is_not_run_without_the_linkage_simulator_and_says_why(report):
    r = row(report, "AT-4")
    assert r.status == "NOT_RUN"
    assert "F3-09" in r.note
    assert r.measured["uncovered_profile_abstains"] is True


def test_at4_computes_the_upper_bounds_when_simulator_counts_are_given():
    corpus, ctx = load_fixture_corpus(), make_context(table=synthetic_label_table())
    passing = gate._at4(corpus, ctx, {"g0": {"attempts": 299, "unique_correct": 0}})
    assert passing.status == "PASS"
    failing = gate._at4(corpus, ctx, {"g0": {"attempts": 20, "unique_correct": 5}})
    assert failing.status == "FAIL"
    assert failing.measured["upper_bounds_95"]["g0"] > 0.05


def test_the_upper_bound_matches_the_two_numbers_the_specification_quotes():
    assert gate.cp_upper(0, 299) == pytest.approx(1 - 0.990, abs=5e-4)
    assert gate.cp_upper(0, 59) == pytest.approx(1 - 0.950, abs=5e-4)
    assert gate.cp_upper(5, 20) > gate.cp_upper(0, 20)


def test_at1_status_follows_the_measured_bounds_against_the_unchanged_floor(report):
    r = row(report, "AT-1")
    assert r.floor == {"n": 299, "lower_bound_95": 0.99}
    expected = all(m["n"] >= 299 and m["lower_bound_95"] >= 0.99 for m in r.measured.values())
    assert (r.status == "PASS") == expected
    assert set(r.measured) == set(harness.PATTERN_CLASSES)


def test_at2_status_follows_the_measured_bounds_and_the_floor_is_not_lowered(report):
    r = row(report, "AT-2")
    assert r.floor["lower_bound_95"] == 0.95
    variants = r.measured["variants"]
    assert set(variants) == {"clean", "ocr_noise"}
    all_clear = all(g["lower_bound_95"] >= 0.95 for v in variants.values() for g in v.values())
    language_ok = r.measured["language"]["requests"] == r.measured["language"]["blocked_without_text"]
    assert (r.status == "PASS") == (all_clear and language_ok)
    if r.status == "FAIL":
        assert "Below the floor" in r.note or not language_ok


def test_at2_names_the_noise_rate_and_that_it_is_an_unverified_pick(report):
    r = row(report, "AT-2")
    assert r.measured["ocr_noise_rate"] == harness.OCR_NOISE_RATE
    assert "UNVERIFIED" in r.note


def test_at3_has_200_notes_and_no_kept_span_altered(report):
    r = row(report, "AT-3")
    assert r.status == "PASS"
    assert r.measured["notes"] == 200 and r.measured["kept_spans_altered"] == 0


def test_at5_runs_1000_canaries_and_finds_none(report):
    r = row(report, "AT-5")
    assert r.status == "PASS"
    assert r.measured["canaries"] == 1000 and r.measured["found"] == 0
    assert set(r.measured["by_sink"]) == {"rows", "logs", "traces", "caches", "reports", "exports"}


def test_at6_is_partial_because_the_browser_and_csp_part_is_not_run(report):
    r = row(report, "AT-6")
    assert r.status == "PARTIAL"
    assert r.measured["connection_attempts"] == 0
    assert r.measured["span_text_in_bodies"] == 0
    assert r.measured["modules_calling_send_outside_egress"] == []
    assert "NOT RUN" in r.note


def test_the_send_scan_names_a_module_that_calls_send_outside_egress(tmp_path, monkeypatch):
    (tmp_path / "egress.py").write_text("def f(s):\n    return s.send(1)\n", encoding="utf-8")
    (tmp_path / "other.py").write_text("def g(s):\n    return s.send(2)\n", encoding="utf-8")
    (tmp_path / "quiet.py").write_text("def h():\n    return 3\n", encoding="utf-8")
    monkeypatch.setattr(gate, "PACKAGE_DIR", tmp_path)
    assert gate._send_calls_outside_egress() == ["other.py"]


def test_the_socket_trap_counts_an_attempt_and_puts_the_functions_back():
    import socket

    before = (socket.create_connection, socket.getaddrinfo, socket.socket.connect)
    attempts: list[str] = []
    with gate._socket_trap(attempts):
        with pytest.raises(OSError):
            socket.create_connection(("192.0.2.1", 9), timeout=0.1)
    assert attempts == ["connection attempt"]
    assert (socket.create_connection, socket.getaddrinfo, socket.socket.connect) == before


def test_at7_passes_and_the_planted_values_are_gone(report):
    r = row(report, "AT-7")
    assert r.status == "PASS"
    assert r.measured["fields_planted"] == 8 and r.measured["fields_left"] == []
    assert r.measured["tokens_differ_across_accounts"] is True
    assert r.measured["effective_class"] == ["C3", "C3"] and r.measured["sent"] == 0


def test_at8_renders_each_message_exactly_and_an_injected_string_changes_no_verdict(report):
    r = row(report, "AT-8")
    assert r.status == "PASS"
    assert all(r.measured["exact_message"].values()) and len(r.measured["exact_message"]) == 6
    assert r.measured["quoted_form_verdict_unchanged"] == [True, True]
    assert r.measured["sentence_form_equals_neutral_control"] == [True, True]
    assert r.measured["sentence_form_never_more_permissive"] == [True, True]


def test_the_message_templates_are_the_ones_in_the_specification_when_the_plan_folder_is_given():
    spec_dir = os.environ.get("GENOARCH_SPEC_DIR")
    if not spec_dir or not (Path(spec_dir) / "SF3 - De-identification and privacy risk.md").is_file():
        pytest.skip("GENOARCH_SPEC_DIR must be the folder that holds the file SF3 - De-identification and privacy risk.md to compare the templates")
    text = (Path(spec_dir) / "SF3 - De-identification and privacy risk.md").read_text(encoding="utf-8")
    for code, template in gate.SPEC_MESSAGES.items():
        assert f'| {code} | "{template}' in text, code


GOLDEN = Path(__file__).resolve().parent / "golden" / "gate_report.synthetic.json"


def test_the_report_equals_its_golden_file_byte_for_byte(report):
    """The golden is the output of this run on the synthetic inputs; another interpreter, machine or day must give the same bytes."""
    assert report.to_json() == GOLDEN.read_text(encoding="utf-8")


def test_the_json_and_markdown_of_a_report_are_deterministic():
    rows = (gate.Row("AT-X", "claim", "PASS", {"b": 2, "a": 1}, {"n": 1}, "note"),)
    assert gate.GateReport(rows).to_json() == gate.GateReport(rows).to_json()
    assert gate.GateReport(rows).to_json().index('"a"') < gate.GateReport(rows).to_json().index('"b"')  # keys are sorted
    assert gate.GateReport(rows).to_markdown() == gate.GateReport(rows).to_markdown()


def test_the_report_holds_no_clock_no_path_and_no_secret_looking_value(report):
    text = report.to_json() + report.to_markdown()
    assert not re.search(r"\b20\d\d-\d\d-\d\dT\d\d:\d\d", text)  # no timestamp
    slash = "/"
    assert not re.search("(" + "|".join(slash + name + slash for name in ("home", "root", "tmp", "mnt")) + r"|[A-Za-z]:\\\\)", text)
    assert not re.search(r"\b[0-9a-f]{40,}\b", text)


def test_the_report_says_it_is_synthetic_and_not_a_release_decision_and_carries_the_decision_ids(report):
    text = report.to_markdown()
    assert gate.NOT_A_DECISION in text
    assert "not a release decision" in text
    assert report.to_dict()["assumed"]["label"] == "DEFAULT_ASSUMED"
    assert report.to_dict()["assumed"]["decisions"] == ["D-SF3-2", "D-SF3-6"]


def test_a_failed_row_stays_in_the_report_as_a_failure():
    r = gate.Row("AT-X", "claim", "FAIL", {"n": 1}, {"n": 2}, "note")
    rep = gate.GateReport((r,))
    assert rep.counts["FAIL"] == 1 and "| AT-X | FAIL |" in rep.to_markdown()
    assert json.loads(rep.to_json())["rows"][0]["status"] == "FAIL"
