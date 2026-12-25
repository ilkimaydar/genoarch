"""The worked example end to end: raw SYNTHETIC files, ingested here, run through the R12 engine; golden outputs; one test per decision value
(DEFAULT_ASSUMED)."""

import json
from pathlib import Path

import pytest
from genoarch_landscape.engine import run_landscape, run_population
from genoarch_landscape.sources import ReplaySources
from genoarch_landscape_ext import synthetic
from genoarch_landscape_ext.defaults import Settings
from genoarch_landscape_ext.files import SYNTHETIC_HEADER, ExampleFileError, strip_synthetic_header
from genoarch_landscape_ext.pipeline import dump_report, load_input, run_pipeline, summary_lines
from genoarch_landscape_ext.stopgate import Acknowledgement

from .helpers import EXAMPLES, base, r12_fixture

INPUT = EXAMPLES / "input.synthetic.json"
R12_SUMMARY = Path(__file__).resolve().parents[2] / "genoarch_landscape" / "examples" / "golden" / "summary.golden.txt"


def _run(settings=None, acknowledgements=()):
    return run_pipeline(INPUT, settings, acknowledgements)


def test_the_summary_equals_the_golden_file_byte_for_byte():
    assert "\n".join(summary_lines(_run())) + "\n" == (EXAMPLES / "golden" / "summary.golden.txt").read_text(encoding="utf-8")


def test_the_report_equals_the_golden_file_byte_for_byte():
    assert dump_report(_run()) == (EXAMPLES / "golden" / "report.golden.json").read_text(encoding="utf-8")


def test_two_runs_give_identical_bytes():
    assert dump_report(_run()) == dump_report(_run())


@pytest.mark.skipif(not R12_SUMMARY.exists(), reason="the R12 package golden file is not in this checkout")
def test_the_answers_of_both_nodes_equal_the_golden_summary_of_the_r12_package():
    mine = "\n".join(summary_lines(_run())).split("\n")
    assert mine[0] == SYNTHETIC_HEADER
    assert mine[1:8] == R12_SUMMARY.read_text(encoding="utf-8").rstrip("\n").split("\n")


def _paths(a, b, path=""):
    if isinstance(a, dict) and isinstance(b, dict):
        return [p for k in sorted(set(a) | set(b)) for p in (_paths(a.get(k), b.get(k), f"{path}/{k}") if k in a and k in b else [f"{path}/{k}"])]
    if isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
        return [p for i, (x, y) in enumerate(zip(a, b)) for p in _paths(x, y, f"{path}[{i}]")]
    return [] if a == b else [path]


def test_ingested_outputs_differ_from_the_r12_replay_in_exactly_two_explained_fields():
    """The digest of the real export bytes (the R12 fixture holds a placeholder) and the as-of support of the Orphadata pin (spec 6 says approximate,
    the R12 example says exact)."""
    result = _run()
    r12_l = run_landscape(base.landscape_input(), ReplaySources(r12_fixture()))
    r12_p = run_population(base.population_input(), ReplaySources(r12_fixture()))
    found = {p for m, r in zip(result.landscape.outputs, r12_l.outputs) for p in _paths(m.to_plain(), r.to_plain())}
    assert found == {"/designations/us/snapshot/sha256", "/resources[0]/asof_support"}
    assert [o.to_plain() for o in result.population.outputs] == [o.to_plain() for o in r12_p.outputs]


def test_the_request_audit_finds_nothing_and_uses_two_requests_per_gene():
    report = _run().report["clinvar"]
    assert report["request_audit_findings"] == [] and report["n_requests_sent"] == 6
    assert all(f["n_requests"] <= 2 for f in report["fetches"])


def test_the_default_settings_are_the_ones_of_the_input_file_and_are_all_default_assumed():
    report = _run().report
    assert {d["label"] for d in report["decisions"]} == {"DEFAULT_ASSUMED"}
    assert {d["label"] for g in report["gate"] for d in g["decisions"]} == {"DEFAULT_ASSUMED"}


def test_a_scripted_acquisition_value_changes_the_designation_component_and_the_stratum():
    result = _run(Settings().with_values(oopd_acquisition="scripted_after_terms_read"))
    b = result.landscape.outputs[1]
    assert (b.designations.us.status, b.maturity.stratum, b.maturity.floor_only) == ("NOT_ASSESSED_LICENCE", "K2", True)
    assert result.report["oopd"]["status"] == "NOT_ASSESSED_LICENCE"


def test_dropping_the_seed_removes_the_therapy_record_and_shows_the_false_none_risk():
    """Under `drop_seed` disease A has no seed record, so the answer is a scoped none (the false-none risk of spec test T2), and the stratum falls from
    K4 to K1."""
    a = _run(Settings().with_values(seed_policy="drop_seed")).landscape.outputs[0]
    assert (a.therapy_triage.status, a.maturity.stratum) == ("NO_THERAPY_FOUND_IN_SCOPE", "K1")


def test_a_hard_stop_blocks_step_9_for_the_ambiguous_candidate_until_it_is_acknowledged():
    hard = Settings().with_values(stop_mode="hard")
    assert [d.step9_may_run for d in _run(hard).gate] == [True, True, False]
    ack = Acknowledgement(3, "SYNTH:DIS_C_GROUP", ("AMBIGUOUS_MAPPING",), "2026-12-24T09:00:00Z")
    assert [d.step9_may_run for d in _run(hard, [ack]).gate] == [True, True, True]


def test_another_cutoff_changes_the_frame_of_the_report_but_not_the_engine_output():
    result = _run(Settings().with_values(cluster_max=3))
    assert [f["frame"]["label"] for f in result.report["frames"]] == ["broader", "broader", "individualized"]
    assert [t.frame.label for t in result.population.outputs] == [
        "cluster",
        "broader",
        "individualized",
    ]  # the R12 engine keeps its own constants (PATCH_NOTES)


def test_the_frames_of_the_default_settings_equal_the_engine_labels():
    result = _run()
    assert [f["frame"]["label"] for f in result.report["frames"]] == [t.frame.label for t in result.population.outputs]


def test_the_orphadata_report_names_the_release_the_contract_and_the_diff():
    orph = _run().report["orphadata"]
    assert orph["contract_ok"] == [True, True] and orph["used_version"] == "SYNTHETIC-2026-12" and orph["fell_back"] is False
    assert orph["diff_first_to_last"]["epidemiology_changed"] == ["SYNTH:ORPHA_2001"]
    assert "UNVERIFIED" in orph["licence_note"]


def test_the_seed_report_shows_the_checks_and_the_licence_flag():
    seed_report = _run().report["seed"]
    assert (
        seed_report["second_keying_agrees"]
        and seed_report["held_out"]["missing_from_seed"] == ["SYNTH:ORPHA_5555"]
        and seed_report["completeness"]["complete"] is False
    )
    assert "UNVERIFIED" in seed_report["licence_note"]


# ----- the example files ----------------------------------------------------------------------------------------------------------------
def test_the_generator_reproduces_every_example_file_byte_for_byte(tmp_path):
    synthetic.write_examples(tmp_path)
    for relative, data in synthetic.example_files().items():
        assert (tmp_path / relative).read_bytes() == data == (EXAMPLES / relative).read_bytes()


def test_every_text_example_starts_with_the_synthetic_line_and_the_json_has_the_notice():
    for path in sorted((EXAMPLES / "raw").iterdir()):
        assert path.read_bytes().split(b"\n")[0].decode("utf-8") == SYNTHETIC_HEADER, path.name
    assert load_input(INPUT)["synthetic_notice"] == SYNTHETIC_HEADER


def test_a_file_without_the_header_and_an_input_without_the_notice_are_refused(tmp_path):
    with pytest.raises(ExampleFileError):
        strip_synthetic_header(b"orpha_id\nSYNTH:ORPHA_1\n")
    broken = tmp_path / "input.json"
    broken.write_text(json.dumps({"retrieved_date": "2026-12-23"}), encoding="utf-8")
    with pytest.raises(ExampleFileError):
        load_input(broken)


def test_a_raw_file_without_the_header_stops_the_run(tmp_path):
    synthetic.write_examples(tmp_path)
    (tmp_path / "raw" / "oopd_export.synthetic.tsv").write_bytes(b"row_id\tdesignation_text\tdesignated_on\tapproved_on\n")
    with pytest.raises(ExampleFileError):
        run_pipeline(tmp_path / "input.synthetic.json")
