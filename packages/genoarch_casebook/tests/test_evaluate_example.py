"""Tests of the evaluation skeleton (evaluate.py) and of the worked example (worked_example.py, the command line, the golden files)."""

from __future__ import annotations

import json
import re
import shutil
from contextlib import redirect_stdout
from io import StringIO

import pytest
from genoarch_casebook import (
    STRATA,
    QueryEval,
    acceptance,
    calibrate_floors,
    cluster_bootstrap_interval,
    evaluate_queries,
    held_out_report,
    nearest_rank_quantile,
    split_publications,
)
from genoarch_casebook.__main__ import main
from genoarch_casebook.worked_example import (
    EXAMPLES_DIR,
    FILES_5C,
    FILES_8I,
    FILES_17F,
    GOLDEN_DIR,
    MANIFEST,
    SYNTHETIC_HEADER,
    dump_json,
    load_5c,
    read_json,
    run_demo,
    strip_label,
)

from .helpers import PACKAGE_DIR, SPEC_DIR_VARIABLE, TEST_GOLDEN, rename_key

# ---------------------------------------------------------------- evaluation harness


def test_nearest_rank_quantile():
    assert nearest_rank_quantile([5, 1, 4, 2, 3], 0.95) == 5 and nearest_rank_quantile([5, 1, 4, 2, 3], 0.5) == 3 and nearest_rank_quantile([7.5], 0.95) == 7.5
    assert nearest_rank_quantile([1, 2, 3, 4], 0.0) == 1 and nearest_rank_quantile(list(range(1, 101)), 0.95) == 95
    with pytest.raises(ValueError):
        nearest_rank_quantile([], 0.95)


def test_split_publications_is_a_seeded_disjoint_halving():
    pubs = ["p3", "p1", "p2", "p1", "p4", "p5"]
    calibration, held_out = split_publications(pubs, seed=11)
    assert sorted(calibration + held_out) == ["p1", "p2", "p3", "p4", "p5"] and not set(calibration) & set(held_out) and len(calibration) == 2
    assert split_publications(pubs, seed=11) == (calibration, held_out) and split_publications(reversed(list(pubs)), seed=11) == (calibration, held_out)  # type: ignore[arg-type]


def test_evaluation_on_the_synthetic_corpus_runs_and_every_number_is_labelled_synthetic():
    index, ontology, _, _ = load_5c()
    evals = evaluate_queries(index, ontology)
    assert evals and all(isinstance(item, QueryEval) and item.stratum in STRATA for item in evals)
    assert all(item.pub in {case.pub for case in index.cases} for item in evals)
    calibration, held_out = split_publications([case.pub for case in index.cases], seed=3)
    floors = calibrate_floors(evals, calibration)
    assert set(floors) == set(STRATA)
    report = held_out_report(evals, held_out, floors)
    assert set(report) == {"n_queries", "n_listed", "n_no_match", "n_answerable_listed", "false_listing", "list_rate", "recall_at_10_listed"}
    assert report["n_listed"] <= report["n_queries"]


def test_floor_is_the_95th_percentile_of_no_match_best_scores_of_the_calibration_publications():
    def make(case_id, pub, best, no_match=True):
        return QueryEval(
            case_id, pub, "4-5", answerable=not no_match, no_match=no_match, best_score=best, gene_hit_at={1: False, 3: False, 10: False, 20: False}
        )

    evals = [make(f"c{i}", "p1", float(i)) for i in range(1, 21)] + [make("x", "p9", 99.0), make("y", "p1", 50.0, no_match=False)]
    floors = calibrate_floors(evals, ["p1"])
    assert floors["4-5"] == 19.0 and floors["6-8"] is None  # 95th percentile of 1..20 by the nearest-rank rule; a stratum with no query has no floor
    report = held_out_report(evals, ["p1", "p9"], floors)
    assert report["n_queries"] == 22 and report["n_listed"] == 4 and report["n_no_match"] == 21 and report["false_listing"] == pytest.approx(3 / 21)


def test_held_out_report_skips_strata_without_a_floor_and_rates_are_none_without_a_denominator():
    item = QueryEval("c1", "p1", "4-5", True, False, 3.0, {1: True, 3: True, 10: True, 20: True})
    assert held_out_report([item], ["p1"], {stratum: None for stratum in STRATA}) == {
        "n_queries": 0,
        "n_listed": 0,
        "n_no_match": 0,
        "n_answerable_listed": 0,
        "false_listing": None,
        "list_rate": None,
        "recall_at_10_listed": None,
    }
    report = held_out_report([item], ["p1"], {"4-5": 1.0, "6-8": None, "9-12": None, "13+": None})
    assert report["recall_at_10_listed"] == 1.0 and report["false_listing"] is None and report["list_rate"] == 1.0


def test_cluster_bootstrap_resamples_whole_publications_and_is_seeded():
    values = {"a": [1.0, 1.0], "b": [0.0, 0.0], "c": [1.0]}
    first = cluster_bootstrap_interval(values, draws=200, seed=5)
    assert first == cluster_bootstrap_interval(values, draws=200, seed=5) and 0.0 <= first[0] <= first[1] <= 1.0
    assert cluster_bootstrap_interval({"a": [0.5]}, draws=10, seed=1) == (0.5, 0.5)
    with pytest.raises(ValueError):
        cluster_bootstrap_interval({}, draws=10, seed=1)


def test_acceptance_never_turns_a_missing_figure_into_a_pass():
    assert acceptance({"false_listing": 0.05, "recall_at_10_listed": 0.8}, random_recall_at_10=0.05) == {
        "false_listing": "pass",
        "recall_at_10": "pass",
        "times_random_at_10": "pass",
    }
    assert acceptance({"false_listing": 0.2, "recall_at_10_listed": 0.5}, random_recall_at_10=0.1)["times_random_at_10"] == "fail"
    assert acceptance({"false_listing": None, "recall_at_10_listed": None}) == {
        "false_listing": "not_measured",
        "recall_at_10": "not_measured",
        "times_random_at_10": "not_measured",
    }
    assert acceptance({"false_listing": 0.1, "recall_at_10_listed": 0.7})["false_listing"] == "pass"  # the limits themselves pass (at most 0.10, at least 0.70)
    assert acceptance({"false_listing": 0.11, "recall_at_10_listed": 0.69})["recall_at_10"] == "fail"


# ---------------------------------------------------------------- the worked example and its golden files


def test_demo_lines_equal_the_golden_stdout():
    result = run_demo()
    assert "\n".join(result["lines"]) + "\n" == (GOLDEN_DIR / "demo_stdout.txt").read_text(encoding="utf-8")
    assert len(result["lines"]) == 11


def test_demo_output_files_equal_the_golden_files_byte_for_byte(tmp_path):
    run_demo(out=tmp_path)
    produced = sorted(path.name for path in tmp_path.iterdir())
    golden = sorted(path.name for path in GOLDEN_DIR.iterdir() if path.name != "SYNTHETIC.txt")
    assert produced == golden
    for name in produced:
        assert (tmp_path / name).read_bytes() == (GOLDEN_DIR / name).read_bytes(), name


def test_golden_json_files_carry_the_synthetic_header_and_the_demo_matches_them_in_memory():
    result = run_demo()
    expected = {
        "5c_output.json": {"outputs": result["5c"]},
        "17f_view.json": result["17f"]["view"],
        "17f_view_nocard.json": result["17f"]["nocard"],
        "17f_view_refused.json": result["17f"]["refused"],
        "8i_summary.json": result["8i_summary"],
        "8i_refused.json": result["8i_refused"],
    }
    for name, body in expected.items():
        stored = read_json(GOLDEN_DIR / name)
        assert stored["_label"].startswith(SYNTHETIC_HEADER), name
        assert strip_label(stored) == json.loads(json.dumps(body)), name
    assert (GOLDEN_DIR / "SYNTHETIC.txt").read_text(encoding="utf-8").startswith(SYNTHETIC_HEADER)


def test_golden_ledger_replays_to_the_same_head_and_the_audit_chain_verifies():
    from genoarch_casebook import Ledger, trail_issues
    from genoarch_casebook.worked_example import ledger_pin
    from genoarch_prov import read_events, verify_chain

    entries = [json.loads(line) for line in (GOLDEN_DIR / "8i_ledger.jsonl").read_text(encoding="utf-8").splitlines()]
    known = read_json(EXAMPLES_DIR / FILES_8I)["known_dossiers"]
    ledger = Ledger(known, ledger_pin=ledger_pin(), entries=entries)
    assert len(ledger) == 44 and ledger.verify() == [] and ledger.head_hash == entries[-1]["entry_hash"]
    assert verify_chain(GOLDEN_DIR / "audit.jsonl").ok
    assert trail_issues(read_events(GOLDEN_DIR / "audit.jsonl"), ledger_entries=ledger.entries) == []


def test_demo_refuses_an_output_folder_that_already_holds_an_audit_log(tmp_path):
    run_demo(out=tmp_path)
    with pytest.raises(ValueError):
        run_demo(out=tmp_path)


def test_demo_refuses_a_manifest_that_is_not_labelled_synthetic_or_has_another_asof(tmp_path):
    copy = tmp_path / "examples"
    shutil.copytree(EXAMPLES_DIR, copy, ignore=shutil.ignore_patterns("golden"))
    manifest = read_json(copy / MANIFEST)
    (copy / MANIFEST).write_text(json.dumps(dict(manifest, _label="real data")), encoding="utf-8")
    with pytest.raises(ValueError):
        run_demo(copy)
    (copy / MANIFEST).write_text(json.dumps(dict(manifest, knowledge_asof="2030-01-01")), encoding="utf-8")
    with pytest.raises(ValueError):
        run_demo(copy)


def test_command_line_prints_one_line_per_output_and_writes_files(tmp_path, capsys):
    assert main(["demo"]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert len(lines) == 11 and lines[0].startswith("5c Q-A: ANSWERED") and lines[-1].startswith("audit: events=54")
    assert main(["demo", "--out", str(tmp_path / "out")]) == 0
    assert (tmp_path / "out" / "8i_ledger.jsonl").exists()
    capsys.readouterr()


def test_the_example_inputs_carry_the_synthetic_header():
    for name in (FILES_5C, FILES_17F, FILES_8I):
        raw = read_json(EXAMPLES_DIR / name)
        assert raw["_header"] == SYNTHETIC_HEADER and raw["_label"].startswith("SYNTHETIC EXAMPLE"), name
    assert read_json(EXAMPLES_DIR / MANIFEST)["_label"] == SYNTHETIC_HEADER


def test_example_inputs_equal_the_specification_originals_apart_from_the_two_documented_changes():
    import os
    from pathlib import Path

    folder = os.environ.get(SPEC_DIR_VARIABLE)
    if not folder:
        pytest.skip(f"set {SPEC_DIR_VARIABLE} to the specification's SX3_examples folder to compare the copies with the originals")
    absent = [name for name in (FILES_5C, FILES_17F, FILES_8I) if not (Path(folder) / name).is_file()]
    if absent:
        pytest.skip(f"{SPEC_DIR_VARIABLE} must name the specification's SX3_examples folder, which holds the originals; this folder lacks {absent[0]}")
    for name in (FILES_5C, FILES_17F, FILES_8I):
        mine = {key: value for key, value in read_json(EXAMPLES_DIR / name).items() if key not in ("_header", "_changes")}
        original = read_json(Path(folder) / name)
        assert rename_key(mine, "hypothesis_hash", "hypothesis_key") == original, name


def test_dump_json_is_sorted_ascii_and_label_is_optional():
    assert dump_json({"b": 1, "a": "\u00e9"}) == '{\n "a": "\\u00e9",\n "b": 1\n}\n'
    assert dump_json({"a": 1}, "note.").startswith('{\n "_label": "SYNTHETIC, not a real person. note.",')


# ---------------------------------------------------------------- the README example runs and prints what the README says


def fenced_blocks(text: str):
    return re.findall(r"```(\w*)\n(.*?)```", text, flags=re.S)


def test_readme_worked_example_runs_and_prints_the_documented_output():
    text = (PACKAGE_DIR / "README.md").read_text(encoding="utf-8")
    blocks = fenced_blocks(text)
    index = next(i for i, (lang, body) in enumerate(blocks) if lang == "python" and "run_demo" in body)
    code, expected = blocks[index][1], blocks[index + 1]
    assert expected[0] == "text"
    buffer = StringIO()
    with redirect_stdout(buffer):
        exec(compile(code, "README.md", "exec"), {"__name__": "readme_example"})
    assert buffer.getvalue() == expected[1]


def test_readme_names_the_limits_and_the_paired_headline_figures():
    text = (PACKAGE_DIR / "README.md").read_text(encoding="utf-8")
    assert "What this does not do" in text and "Research use only" in text and "SYNTHETIC, not a real person" in text
    for number in ("0.613", "0.658"):  # a headline figure never stands alone: the strict figures sit beside it (the package quotes none of its own)
        if number in text:
            assert "0.232" in text and "0.305" in text
    assert TEST_GOLDEN.exists()
