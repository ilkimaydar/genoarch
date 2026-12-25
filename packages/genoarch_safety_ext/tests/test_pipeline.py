"""The pipeline and the worked example: byte-stable goldens, regenerated examples, determinism, the extension blocks, and the command line."""

from __future__ import annotations

import contextlib
import io
import json

import pytest
from genoarch_safety import NOTICE
from genoarch_safety_ext import (
    ASSUMED_LABEL,
    DECISIONS,
    DEFAULTS,
    SET_LABEL,
    Settings,
    WiringError,
    pipeline,
    render_ext_text,
)
from genoarch_safety_ext import fixtures as F
from genoarch_safety_ext.__main__ import main
from genoarch_safety_ext.defaults import SYNTHETIC_NOTICE

from .helpers import EXAMPLES, GOLDEN, SYNTHETIC_LINE, coverage_status, example_input, flag_ids, run, subject

GOLDEN_FILES = {"ext_default.golden.json", "ext_default.golden.txt", "ext_spec_classes.golden.json", "ext_spec_classes.golden.txt"}
FORBIDDEN_KEYS = {"score", "probability", "rate", "rank", "ranking", "confidence", "composite", "percentile", "risk_score"}


def cli(*extra: str) -> str:
    args = [
        str(EXAMPLES / "s14_ext_input.synthetic.json"),
        "--fixtures",
        str(EXAMPLES / "fixtures"),
        "--clingen-table",
        str(EXAMPLES / "clingen_table.synthetic.tsv"),
        "--organ-table",
        str(EXAMPLES / "organ_table.synthetic.json"),
        *extra,
    ]
    buffer = io.StringIO()
    with contextlib.redirect_stdout(buffer):
        assert main(args) == 0
    return buffer.getvalue()


def walk(node):
    """Every (key, value) pair and every string of a JSON-like tree."""
    if isinstance(node, dict):
        for key, value in node.items():
            yield key, value
            yield from walk(value)
    elif isinstance(node, list):
        for value in node:
            yield from walk(value)


# --------------------------------------------------------------------------------------------------------------------------------------- goldens


@pytest.mark.parametrize(
    ("extra", "name"),
    [
        (("--format", "text"), "ext_default.golden.txt"),
        (("--format", "json"), "ext_default.golden.json"),
        (("--licence-authority", "spec", "--format", "text"), "ext_spec_classes.golden.txt"),
        (("--licence-authority", "spec", "--format", "json"), "ext_spec_classes.golden.json"),
    ],
)
def test_the_command_line_output_equals_the_golden_file_byte_for_byte(extra, name):
    assert cli(*extra).encode("utf-8") == (GOLDEN / name).read_bytes()


def test_the_golden_folder_holds_exactly_the_four_files_and_no_stray_copy():
    assert {p.name for p in GOLDEN.iterdir()} == GOLDEN_FILES


def test_two_runs_give_the_same_bytes_for_the_default_and_for_every_setting_change():
    for settings in (DEFAULTS, Settings(licence_authority="spec")):
        first = json.dumps(run(settings).to_dict(), sort_keys=True)
        assert first == json.dumps(run(settings).to_dict(), sort_keys=True)
    assert json.dumps(run(Settings()).to_dict(), sort_keys=True) == json.dumps(run(DEFAULTS).to_dict(), sort_keys=True)


def test_the_json_golden_has_the_fixed_top_level_fields_and_the_label_on_every_open_decision():
    default = json.loads((GOLDEN / "ext_default.golden.json").read_text(encoding="utf-8"))
    assert default["synthetic_notice"] == SYNTHETIC_NOTICE and default["research_use_only"] is True
    assert [r["decision_id"] for r in default["assumptions"]] == [d.decision_id for d in DECISIONS]
    assert {r["label"] for r in default["assumptions"]} == {ASSUMED_LABEL}
    assert all(r["alternatives"] and r["source"] and r["tasks"] for r in default["assumptions"])
    spec = json.loads((GOLDEN / "ext_spec_classes.golden.json").read_text(encoding="utf-8"))
    labels = {r["decision_id"]: r["label"] for r in spec["assumptions"]}
    assert labels["IFC04:TH09"] == SET_LABEL and labels["S14:O2"] == ASSUMED_LABEL
    assert len(default["unverified"]) == len(spec["unverified"]) >= 6


def test_every_subject_of_the_goldens_carries_the_notice_a_ledger_without_a_guarantee_and_no_score_style_key():
    for name in ("ext_default.golden.json", "ext_spec_classes.golden.json"):
        data = json.loads((GOLDEN / name).read_text(encoding="utf-8"))
        assert len(data["subjects"]) == 4
        for item in data["subjects"]:
            out = item["s14_output"]
            assert out["notice"] == NOTICE and out["status"] == "COMPLETED"
            assert out["risk_ledger"] == {"stage": "S14", "guarantee": "none", "alpha_spent": None}
            assert "abstain" not in json.dumps(out).lower()
        assert not {key for key, _ in walk(data) if str(key).lower() in FORBIDDEN_KEYS}


def test_a_subject_with_no_flag_says_it_does_not_show_safety_and_points_to_coverage():
    default = json.loads((GOLDEN / "ext_default.golden.json").read_text(encoding="utf-8"))
    quiet = next(s for s in default["subjects"] if s["name"] == "GENE_D")["s14_output"]
    assert quiet["flags"] == [] and quiet["summary"]["headline"].startswith("No liability flags were found in the sources checked")
    assert "does not show that GENE_D is" in quiet["summary"]["headline"] and "listed under coverage" in quiet["summary"]["headline"]
    assert any(c["status"] != "ASSESSED" for c in quiet["coverage"])


# --------------------------------------------------------------------------------------------------------------------------------------- examples


def test_the_example_files_are_the_bytes_that_the_generators_write(tmp_path):
    for name, text in F.example_files().items():
        assert (EXAMPLES / name).read_bytes() == text.encode("utf-8"), name
    written = F.write_fixtures(example_input(), tmp_path)
    committed = sorted((EXAMPLES / "fixtures" / "synthetic").glob("*.json"))
    assert [p.name for p in sorted(written)] == [p.name for p in committed]
    for new, old in zip(sorted(written), committed):
        assert new.read_bytes() == old.read_bytes(), old.name


def test_every_example_file_declares_that_it_is_synthetic():
    seen = 0
    for path in sorted(p for p in EXAMPLES.rglob("*") if p.is_file()):
        text = path.read_text(encoding="utf-8")
        if path.suffix == ".json":
            assert json.loads(text)["synthetic_notice"] == SYNTHETIC_LINE, path.name
        else:
            assert text.splitlines()[0] == SYNTHETIC_LINE, path.name
        seen += 1
    assert seen == 3 + 4 + 17


def test_an_example_input_without_the_notice_or_with_another_text_is_refused(tmp_path):
    data = F.example_input_dict()
    for value in (None, "not a real person"):
        bad = dict(data)
        if value is None:
            del bad["synthetic_notice"]
        else:
            bad["synthetic_notice"] = value
        path = tmp_path / "bad.json"
        path.write_text(json.dumps(bad), encoding="utf-8")
        with pytest.raises(ValueError):
            F.load_input(path)


def test_the_organ_table_of_the_command_line_must_carry_the_notice_too(tmp_path):
    path = tmp_path / "organs.json"
    path.write_text(json.dumps({"pairs": {"synthetic endpoint B": "liver"}}), encoding="utf-8")
    with pytest.raises(SystemExit):
        main([str(EXAMPLES / "s14_ext_input.synthetic.json"), "--organ-table", str(path)])


# ---------------------------------------------------------------------------------------------------------------------------------- the pipeline


def test_the_default_run_fails_closed_on_the_three_sources_whose_class_is_open_and_still_reports_the_flags_it_can():
    result = run()
    assert flag_ids(result, "GENE_C") == ["F01", "F02", "F03", "F04"] and flag_ids(result, "GENE_D") == []
    assert coverage_status(result, "GENE_C")["ClinGen dosage sensitivity"] == "NOT_ASSESSED_LICENCE"
    assert coverage_status(result, "SYNTHAMIDE")["DailyMed label history"] == "NOT_ASSESSED_LICENCE"
    blocks = subject(result, "GENE_C").blocks
    assert blocks["clingen_table"]["read"] is False and blocks["clingen_table"]["reason"] == "gated by the licence wiring"


def test_the_spec_authority_reads_the_table_the_history_and_the_second_catalogue_and_says_so():
    result = run(Settings(licence_authority="spec"))
    assert coverage_status(result, "GENE_E")["ClinGen dosage sensitivity"] == "ASSESSED"
    assert subject(result, "GENE_E").blocks["clingen_table"]["record_found"] is True
    assert any(f.kind == "label_change" and f.persist is False and f.licence_class == "D" for f in subject(result, "SYNTHAMIDE").output.flags)
    assert {r["decision_id"]: r["label"] for r in result.assumptions}["IFC04:TH09"] == SET_LABEL


def test_a_run_without_a_register_reads_no_source_and_returns_no_flag():
    result = run(register=None)
    for s in result.subjects:
        assert s.output.flags == []
        assert "ASSESSED" not in coverage_status(result, s.name).values()


def test_the_review_sample_size_and_salt_arguments_change_the_trial_block_and_nothing_else():
    base = subject(run(), "SYNTHAMIDE").blocks
    small = subject(run(review_sample_size=1), "SYNTHAMIDE").blocks
    assert len(base["review_sample"]["items"]) == 3 and len(small["review_sample"]["items"]) == 1
    assert base["stop_reasons"] == small["stop_reasons"]
    orders = {tuple(i["nct"] for i in subject(run(review_salt=s), "SYNTHAMIDE").blocks["review_sample"]["items"]) for s in ("a", "b", "c", "d", "e", "f")}
    assert len(orders) > 1


def test_the_locus_context_of_a_target_lists_what_the_flag_rule_set_aside():
    context = subject(run(), "GENE_E").blocks["locus_context"]
    assert {(r["variant"], r["reason"]) for r in context} == {("SYNTH:VAR_12", "outside_gene"), ("SYNTH:VAR_13", "below_threshold")}
    assert all("not a flag" in r["note"] for r in context)
    assert flag_ids(run(), "GENE_E") == ["F01"]  # the strong, in-gene row of the other catalogue is gated in the default run


def test_the_organ_table_adds_an_organ_to_a_row_and_its_absence_adds_none():
    with_table = run(Settings(licence_authority="spec"))
    without = run(Settings(licence_authority="spec"), organs=False)

    def labels(result):
        return [f.organ.label for f in subject(result, "GENE_E").output.flags if f.organ is not None]

    assert labels(with_table) == ["liver", "liver"] and "liver" not in labels(without)


def test_a_licence_violation_found_after_the_wiring_stops_the_run_instead_of_returning_the_output(monkeypatch):
    monkeypatch.setattr(pipeline, "taint_violations", lambda *a, **k: ["a constructed violation"])
    with pytest.raises(WiringError, match="constructed violation"):
        run()


def test_every_block_and_the_assumption_rows_pass_through_the_wording_guard(monkeypatch):
    seen = []
    real = pipeline.check_tree
    monkeypatch.setattr(pipeline, "check_tree", lambda node: (seen.append(node), real(node))[1])
    result = run()
    assert len(seen) == len(result.subjects) + 1


def test_the_text_render_has_the_notice_first_the_assumption_rows_and_a_draft_statement():
    text = render_ext_text(run(), synthetic_notice=SYNTHETIC_NOTICE)
    lines = text.splitlines()
    assert lines[0] == SYNTHETIC_LINE and "research use only" in lines[2] and "local draft; nothing is sent or filed" in lines[2]
    assert all(f"{d.decision_id} [{ASSUMED_LABEL}]" in text for d in DECISIONS)
    assert text.count("=== ") == 4 and text.endswith("\n")


# ----------------------------------------------------------------------------------------------------------------------------- command line


def test_the_platform_key_flag_and_the_unresolved_policy_change_the_text_output():
    base = cli("--format", "text")
    keyed = cli("--format", "text", "--platform-key")
    assert "S14:O2 [DEFAULT_ASSUMED]" in base and "S14:O2 [SET_BY_CALLER]" in keyed
    as_d = cli("--format", "text", "--unresolved-class", "as_class_d")
    assert as_d != base and "IFC04:TH08 [SET_BY_CALLER]" in as_d


def test_the_command_line_refuses_a_choice_that_is_not_listed():
    with pytest.raises(SystemExit):
        main([str(EXAMPLES / "s14_ext_input.synthetic.json"), "--licence-authority", "anything"])
