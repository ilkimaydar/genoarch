"""Golden tests: the synthetic SF1 records must give the decisions SF1 section 2 and gate_checks.out.txt document.

The acceptance harness is a port of SF1's gate_checks.py; each of its 126 rows is one test here. A second test module compares the gate with
the reference gate when GENOARCH_SPEC_DIR points at the SF1 examples (skipped otherwise).
"""
from __future__ import annotations

import json
import os
from pathlib import Path

import genoarch_gov as gov
import pytest
from genoarch_gov import acceptance
from genoarch_schema.governance import gov_code_info

from ._helpers import EXAMPLES, GOLDEN, NAMES, NOW, all_examples, code_of, decide, invalid_cases, load_example, mutate

GOLDEN_IDS = (GOLDEN / "gate_checks_ids.txt").read_text(encoding="utf-8").split()
SPEC_DIR = os.environ.get("GENOARCH_SPEC_DIR")


@pytest.fixture(scope="module")
def report():
    return acceptance.run(schema_checks=True)


# ---- the worked example of SF1 section 2 (C1 de-identified) -------------------------------------------------------------------------


def test_c1_e2_to_a_listed_processor_allows_with_the_publication_condition():
    d = decide(load_example("cgr_c1_deidentified"), "egress", {"level": "E2", "processor": "gnomad"})
    assert d.verdict is gov.Verdict.ALLOW_WITH_CONDITIONS
    assert d.code is None
    assert d.conditions == ("obligation:publication_required",)
    assert d.governance_hash == load_example("cgr_c1_deidentified")["audit"]["entry_hash"]
    assert d.action is gov.Action.EGRESS
    assert "publication required" in d.message


def test_c1_e3_is_denied_by_the_ceiling():
    d = decide(load_example("cgr_c1_deidentified"), "egress", {"level": "E3", "processor": "gnomad"})
    assert (d.verdict, code_of(d)) == (gov.Verdict.DENY, "GOV_EGRESS_CEILING")
    assert d.resolves_with == gov_code_info(d.code).resolves_with


def test_c1_server_save_for_45_days_is_denied_by_the_retention_limit():
    d = decide(load_example("cgr_c1_deidentified"), "persistence", {"where": "server", "ttl_days": 45})
    assert (d.verdict, code_of(d)) == (gov.Verdict.DENY, "GOV_RETENTION")
    assert d.resolves_with == gov_code_info(d.code).resolves_with
    assert "45" in d.reason and "30" in d.reason


def test_c1_hosted_model_is_denied():
    d = decide(load_example("cgr_c1_deidentified"), "model_call", {"kind": "platform_hosted"})
    assert (d.verdict, code_of(d)) == (gov.Verdict.DENY, "GOV_MODEL_BLOCKED")


def test_c1_with_a_charging_operator_is_denied_by_the_non_commercial_use_limit():
    record = mutate(load_example("cgr_c1_deidentified"), lambda x: (x["operator"].update(charged=True), x["licence"].update(licence_mode="open_only")))
    d = decide(record, "purpose", {"purpose": "research"})
    assert (d.verdict, code_of(d)) == (gov.Verdict.DENY, "GOV_DUO_NONCOMMERCIAL")


@pytest.mark.parametrize("code", ["GOV_EGRESS_CEILING", "GOV_RETENTION", "GOV_MODEL_BLOCKED", "GOV_DUO_NONCOMMERCIAL"])
def test_the_message_of_a_denial_starts_with_the_sf1_stem_of_its_group(code):
    scenarios = {
        "GOV_EGRESS_CEILING": ("cgr_c1_deidentified", "egress", {"level": "E3", "processor": "gnomad"}),
        "GOV_RETENTION": ("cgr_c1_deidentified", "persistence", {"where": "server", "ttl_days": 45}),
        "GOV_MODEL_BLOCKED": ("cgr_c1_deidentified", "model_call", {"kind": "platform_hosted"}),
    }
    if code == "GOV_DUO_NONCOMMERCIAL":
        record = mutate(load_example("cgr_c1_deidentified"), lambda x: (x["operator"].update(charged=True), x["licence"].update(licence_mode="open_only")))
        d = decide(record, "purpose", {"purpose": "research"})
    else:
        name, action, ctx = scenarios[code]
        d = decide(load_example(name), action, ctx)
    stem = gov_code_info(d.code).message_stem
    assert stem and d.message.startswith(stem)
    assert d.message.endswith(".")


def test_the_same_request_gives_the_same_json_every_time():
    args = (load_example("cgr_c1_deidentified"), "egress", {"level": "E2", "processor": "gnomad"})
    assert decide(*args).to_json() == decide(*args).to_json()
    json.loads(decide(*args).to_json())


# ---- the harness ----------------------------------------------------------------------------------------------------------------------


def test_the_port_runs_the_original_number_of_rows(report):
    assert len(report.rows) == acceptance.ORIGINAL_CHECK_COUNT == 126


def test_the_port_keeps_the_original_row_ids_in_order(report):
    assert [row.id for row in report.rows] == GOLDEN_IDS


def test_the_port_passes_every_row_with_the_counts_the_original_prints(report):
    assert report.counts()["passed"] == 126
    assert report.counts()["failed"] == 0
    assert "126 checks, 126 passed, 0 failed" in report.render()


@pytest.mark.parametrize("row_id", GOLDEN_IDS)
def test_acceptance_row(report, row_id):
    row = next(r for r in report.rows if r.id == row_id)
    assert row.ok, (row.description, row.detail)


def test_the_package_rows_pass(report):
    assert report.extra and all(row.ok for row in report.extra), [r for r in report.extra if not r.ok]


def test_the_report_text_has_no_date_and_no_interpreter_version(report):
    text = report.render()
    assert "python 3" not in text and "run date" not in text
    assert text == acceptance.run(schema_checks=True).render()
    assert text.startswith("SF1 gate_checks, port in genoarch_gov  SYNTHETIC EXAMPLES ONLY\n")


def test_the_harness_runs_as_a_module(capsys):
    assert acceptance.main([]) == 0
    out = capsys.readouterr().out
    assert "126 checks, 126 passed, 0 failed" in out and "PASS  H02" in out


def test_the_harness_reports_a_failing_row_as_a_failure(tmp_path):
    for name in NAMES:
        (tmp_path / (name + ".synthetic.json")).write_text((EXAMPLES / (name + ".synthetic.json")).read_text(encoding="utf-8"), encoding="utf-8")
    (tmp_path / "cgr_invalid_cases.synthetic.json").write_text((EXAMPLES / "cgr_invalid_cases.synthetic.json").read_text(encoding="utf-8"), encoding="utf-8")
    broken = json.loads((tmp_path / "cgr_c1_deidentified.synthetic.json").read_text(encoding="utf-8"))
    broken["egress_ceiling"] = "E0"  # the stored hash no longer matches
    (tmp_path / "cgr_c1_deidentified.synthetic.json").write_text(json.dumps(broken, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    report = acceptance.run(tmp_path, schema_checks=False)
    assert not report.ok and report.failed >= 1
    assert "A01" in report.skipped


def test_the_harness_without_jsonschema_skips_only_a01(monkeypatch):
    import builtins

    real_import = builtins.__import__

    def refuse(name, *args, **kwargs):
        if name == "jsonschema" or name.startswith("jsonschema."):
            raise ImportError("not installed")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", refuse)
    report = acceptance.run()
    assert report.skipped == ("A01",)
    assert len(report.rows) == 125 and report.failed == 0
    assert "A01 skipped" in report.render()


# ---- the fixtures -----------------------------------------------------------------------------------------------------------------------


def test_there_are_six_valid_records_and_thirty_invalid_cases():
    assert len(NAMES) == 6 and all((EXAMPLES / (n + ".synthetic.json")).is_file() for n in NAMES)
    cases = invalid_cases()
    assert len(cases) == 30
    assert len({case["name"] for case in cases}) == 30


def test_every_example_is_marked_synthetic():
    for name, rec in all_examples().items():
        assert rec["example_marker"] == "SYNTHETIC_EXAMPLE_NOT_REAL_DATA", name
    for case in invalid_cases():
        assert case["record"]["example_marker"] == "SYNTHETIC_EXAMPLE_NOT_REAL_DATA", case["name"]


@pytest.mark.parametrize("name", NAMES)
def test_every_valid_record_loads_and_its_hash_matches(name):
    record, rejection = gov.load_record(load_example(name))
    assert rejection is None and record is not None and record.verify_entry_hash()


@pytest.mark.parametrize("name", NAMES)
def test_every_valid_record_gives_a_stage_view_with_its_hash(name):
    rec = load_example(name)
    assert gov.project(rec).governance_hash == rec["audit"]["entry_hash"]


def _skip_unless_spec_file(file_name):
    """Skip with one sentence that names the folder the variable must point at (SF1_examples) when it is unset or lacks `file_name`."""
    if not SPEC_DIR:
        pytest.skip("GENOARCH_SPEC_DIR is not set: set it to the SF1_examples folder of the specification")
    if not (Path(SPEC_DIR) / file_name).is_file():
        pytest.skip(f"GENOARCH_SPEC_DIR does not name the SF1_examples folder of the specification: there is no {file_name} in it")


@pytest.mark.parametrize("name", [*NAMES, "cgr_invalid_cases"])
def test_the_fixtures_equal_the_plan_files_byte_for_byte(name):
    _skip_unless_spec_file(name + ".synthetic.json")
    assert (EXAMPLES / (name + ".synthetic.json")).read_bytes() == (Path(SPEC_DIR) / (name + ".synthetic.json")).read_bytes()


def test_the_golden_row_ids_equal_the_ids_in_the_plan_output():
    _skip_unless_spec_file("gate_checks.out.txt")
    lines = (Path(SPEC_DIR) / "gate_checks.out.txt").read_text(encoding="utf-8").splitlines()
    ids = [line.split()[1] for line in lines if line.startswith(("PASS", "FAIL"))]
    assert ids == GOLDEN_IDS
    assert "126 checks, 126 passed, 0 failed" in lines[-1]


def test_a_decision_stamped_with_the_hash_of_the_record_in_force():
    rec = load_example("cgr_c0_public_case")
    assert decide(rec, "egress", {"level": "E0"}).governance_hash == rec["audit"]["entry_hash"]
    assert decide(None, "egress", {"level": "E0"}).governance_hash is None
    assert decide(rec, "egress", {"level": "E0"}, now=NOW).allowed
