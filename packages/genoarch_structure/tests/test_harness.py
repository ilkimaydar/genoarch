"""Task 14 (offline part): the self-check harness, the canary, the case loader's SYNTHETIC guard and the reproducibility of the examples."""

import json
from pathlib import Path

import pytest
from genoarch_structure import cli
from genoarch_structure.evidence import NotSyntheticError, parse_ca_tsv
from genoarch_structure.harness import (
    HEADER,
    case_files,
    exit_code,
    format_rows,
    golden_text,
    load_case,
    run_case,
    selfcheck,
    strip_ligand_identity,
)

from ._helpers import BUILDER, EXAMPLES


def test_the_self_check_passes_every_offline_check_and_reports_the_reference_targets_as_not_run():
    rows = selfcheck(EXAMPLES)
    failed = [r for r in rows if not r[0] and not r[1].startswith("N")]
    assert failed == []
    assert exit_code(rows) == 0
    not_run = [r for r in rows if r[1].startswith("N")]
    assert len(not_run) == 1 and "NOT RUN" in not_run[0][2] and "real reference data" in not_run[0][3]


def test_the_self_check_output_shipped_with_the_examples_is_what_the_harness_prints_now():
    assert (EXAMPLES / "selfcheck.out.txt").read_text(encoding="utf-8") == format_rows(selfcheck(EXAMPLES))


def test_the_printed_summary_counts_pass_and_fail():
    text = format_rows(selfcheck(EXAMPLES))
    lines = text.splitlines()
    assert lines[-1].startswith("SUMMARY pass=") and lines[-1].endswith(" fail=0")
    assert sum(1 for ln in lines if ln.startswith("PASS ")) == int(lines[-1].split("pass=")[1].split()[0])
    assert sum(1 for ln in lines if ln.startswith("NOTRUN ")) == 1


def test_a_failed_check_is_printed_as_fail_and_gives_a_nonzero_exit_code():
    rows = [(True, "A0", "ok", "x"), (False, "A1", "broken", "y"), (False, "N1", "not run", "z")]
    assert format_rows(rows).splitlines() == ["PASS A0 ok [x]", "FAIL A1 broken [y]", "NOTRUN N1 not run [z]", "SUMMARY pass=1 fail=1"]
    assert exit_code(rows) == 1 and exit_code(rows[:1] + rows[2:]) == 0


def test_a_mismatching_golden_file_makes_the_self_check_fail(tmp_path):
    target = tmp_path / "examples"
    BUILDER.build(target)
    golden = target / "golden" / "case01_answered_experimental.golden.json"
    golden.write_text(golden.read_text(encoding="utf-8").replace("E1", "E2", 1), encoding="utf-8")
    rows = selfcheck(target)
    assert exit_code(rows) == 1 and any(r[1] == "A1" and not r[0] for r in rows)


def test_the_canary_renaming_every_ligand_id_changes_no_number_and_no_order():
    from genoarch_structure.harness import _numeric_view

    case = load_case(EXAMPLES / "case01_answered_experimental.synthetic.json")
    ids = sorted({c.ligand_id for c in case.ev.ligand_contacts})
    assert ids
    renamed = strip_ligand_identity(case, {i: f"CNR{n:02d}" for n, i in enumerate(ids)})
    base, other = run_case(case).output, run_case(renamed).output
    assert _numeric_view(base) == _numeric_view(other)
    assert [s.ligands_seen for s in base.sites] != [s.ligands_seen for s in other.sites]  # the ids themselves do change; nothing else does


def test_a_case_without_the_synthetic_header_or_flag_is_refused(tmp_path):
    raw = json.loads((EXAMPLES / "case01_answered_experimental.synthetic.json").read_text(encoding="utf-8"))
    for broken in ({**raw, "header": "a real case"}, {k: v for k, v in raw.items() if k != "synthetic"}, {**raw, "synthetic": False}):
        path = tmp_path / "x.synthetic.json"
        path.write_text(json.dumps(broken), encoding="utf-8")
        with pytest.raises(NotSyntheticError, match="SYNTHETIC"):
            load_case(path)


def test_a_coordinate_file_without_the_synthetic_header_is_refused():
    with pytest.raises(NotSyntheticError):
        parse_ca_tsv("position\taa\tx\ty\tz\tplddt\n1\tA\t0\t0\t0\t90\n")


def test_every_example_file_carries_its_synthetic_marker():
    for path in case_files(EXAMPLES):
        doc = json.loads(path.read_text(encoding="utf-8"))
        assert doc["header"] == HEADER and doc["synthetic"] is True
    for path in sorted((EXAMPLES / "coords").glob("*.tsv")):
        assert path.read_text(encoding="utf-8").startswith("# SYNTHETIC")
    for path in sorted((EXAMPLES / "calibrators").glob("*.json")):
        assert json.loads(path.read_text(encoding="utf-8"))["synthetic"] is True


def test_the_generator_reproduces_every_shipped_example_byte_for_byte(tmp_path):
    target = tmp_path / "examples"
    BUILDER.build(target)
    shipped = sorted(
        p.relative_to(EXAMPLES).as_posix() for p in EXAMPLES.rglob("*") if p.is_file() and "__pycache__" not in p.parts and p.name != "build_examples.py"
    )
    built = sorted(p.relative_to(target).as_posix() for p in target.rglob("*") if p.is_file())
    assert built == shipped
    for name in shipped:
        assert (target / name).read_bytes() == (EXAMPLES / name).read_bytes(), name


def test_the_command_line_runs_a_case_prints_the_self_check_and_prints_the_schemas(capsys):
    case = EXAMPLES / "case04_stop_no_structure.synthetic.json"
    assert cli.main(["run", str(case)]) == 0
    assert capsys.readouterr().out == golden_text(run_case(load_case(case)))
    assert cli.main(["selfcheck"]) == 0
    assert capsys.readouterr().out.splitlines()[-1].startswith("SUMMARY pass=")
    assert cli.main(["schemas"]) == 0
    assert set(json.loads(capsys.readouterr().out)) == {"s10_input", "s10_output"}


def test_the_default_examples_directory_is_the_one_shipped_with_the_package():
    from genoarch_structure.harness import EXAMPLES_DIR

    assert Path(EXAMPLES_DIR).resolve() == EXAMPLES.resolve()


def test_the_disorder_check_fails_when_a_weak_window_is_answered(monkeypatch):
    """Negative control for check A10: a result that answers although a residue's window-mean pLDDT is 38.5 must be reported as a failure."""
    from genoarch_structure import harness
    from genoarch_structure.contract import Gate

    real = harness.run_case

    def lying(case):
        result = real(case)
        if case.name != "case02_stop_low_confidence_model":
            return result
        return harness.S10Result(result.output.model_copy(update={"gate": Gate(answered=True)}), result.trace, result.calibrators_used)

    monkeypatch.setattr(harness, "run_case", lying)
    rows = selfcheck(EXAMPLES)
    assert any(r[1] == "A10" and not r[0] and "case02" in r[2] for r in rows) and exit_code(rows) == 1
