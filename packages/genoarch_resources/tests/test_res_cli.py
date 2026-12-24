"""Tests for the command line: exit codes, exact table output on the SYNTHETIC register, error messages and the module entry point."""

import subprocess
import sys
import types
from pathlib import Path
from typing import Callable, List, Tuple

import pytest
from genoarch_resources import Register, render_licence_register
from genoarch_resources import cli as cli_module
from genoarch_resources.cli import main, run

FIXTURES = Path(__file__).resolve().parent / "fixtures"

LIST_FREE_COMMERCIAL = """\
Id       Resource                             Kind  Class                Cost  Commercial  Status         Release date
-------  -----------------------------------  ----  -------------------  ----  ----------  -------------  ------------
SYN-001  SYNTHETIC variant frequencies v1     data  OPEN_CC0 (A)         FREE  YES         VERIFIED_OPEN  2024-01-15
SYN-002  SYNTHETIC variant frequencies v2     data  OPEN_CC0 (A)         FREE  YES         VERIFIED_OPEN  2025-03-01
SYN-004  SYNTHETIC phenotype ontology         data  OPEN_CC_BY (B)       FREE  YES         VERIFIED_OPEN  2025-05-06
SYN-005  SYNTHETIC share-alike chemistry set  data  OPEN_SHAREALIKE (C)  FREE  YES         VERIFIED_OPEN  -
4 of 10 rows
"""


@pytest.fixture
def cli(capsys: pytest.CaptureFixture, example_path: Path) -> Callable[..., Tuple[int, str, str]]:
    """Run ``main`` with the SYNTHETIC register as the default input and return ``(exit code, stdout, stderr)``."""

    def call(*argv: str, register: bool = True) -> Tuple[int, str, str]:
        args = list(argv) + (["--register", str(example_path)] if register else [])
        code = main(args)
        captured = capsys.readouterr()
        return code, captured.out, captured.err

    return call


def ids_in(output: str) -> List[str]:
    return [line.split()[0] for line in output.splitlines() if line.startswith("SYN-")]


# list


def test_list_free_commercial_prints_the_expected_table(cli: Callable[..., Tuple[int, str, str]]) -> None:
    code, out, err = cli("list", "--free", "--commercial")
    assert code == 0
    assert out == LIST_FREE_COMMERCIAL
    assert err == "note: rows with an UNKNOWN cost never pass a cost ceiling (here: 1)\n"


def test_list_without_filters_leaves_out_unverified_and_rejected_rows(cli: Callable[..., Tuple[int, str, str]]) -> None:
    _, out, _ = cli("list")
    assert ids_in(out) == ["SYN-001", "SYN-002", "SYN-004", "SYN-005", "SYN-006", "SYN-007", "SYN-009"]
    assert out.splitlines()[-1] == "7 of 10 rows"


def test_list_include_unverified_adds_candidates_but_not_rejected_rows(cli: Callable[..., Tuple[int, str, str]]) -> None:
    _, out, _ = cli("list", "--include-unverified")
    assert {"SYN-003", "SYN-008"} <= set(ids_in(out))
    assert "SYN-010" not in ids_in(out)


def test_list_status_can_name_rejected_rows_explicitly(cli: Callable[..., Tuple[int, str, str]]) -> None:
    _, out, _ = cli("list", "--status", "REJECTED")
    assert ids_in(out) == ["SYN-010"]


def test_list_status_is_repeatable(cli: Callable[..., Tuple[int, str, str]]) -> None:
    _, out, _ = cli("list", "--status", "REJECTED", "--status", "CANDIDATE")
    assert ids_in(out) == ["SYN-003", "SYN-008", "SYN-010"]


def test_list_asof_keeps_the_newest_release_of_each_series_and_withholds_undated_rows(cli: Callable[..., Tuple[int, str, str]]) -> None:
    code, out, err = cli("list", "--asof", "2025-06-01")
    assert code == 0
    assert ids_in(out) == ["SYN-002", "SYN-004"]
    assert "rows without a release date are withheld by --asof (here: 6)" in err


def test_list_asof_on_the_release_day_depends_on_the_rule(cli: Callable[..., Tuple[int, str, str]]) -> None:
    assert ids_in(cli("list", "--asof", "2025-03-01")[1]) == ["SYN-002"]
    assert ids_in(cli("list", "--asof", "2025-03-01", "--asof-rule", "strictly_before")[1]) == ["SYN-001"]


def test_list_asof_before_every_release_prints_no_rows(cli: Callable[..., Tuple[int, str, str]]) -> None:
    code, out, _ = cli("list", "--asof", "2020-01-01")
    assert code == 0 and ids_in(out) == []
    assert out.splitlines()[-1] == "0 of 10 rows"


def test_list_asof_with_a_bad_date_is_a_usage_error(cli: Callable[..., Tuple[int, str, str]]) -> None:
    code, out, err = cli("list", "--asof", "2025-13-45")
    assert (code, out) == (2, "")
    assert "2025-13-45" in err and "calendar date" in err


@pytest.mark.parametrize("bad", ["25-06-01", "2025/06/01", "June 2025", "20250601", "2025-6-1", "2025-02-30"])
def test_list_asof_accepts_only_iso_dates(cli: Callable[..., Tuple[int, str, str]], bad: str) -> None:
    assert cli("list", "--asof", bad)[0] == 2


@pytest.mark.parametrize("option", [("list", "--asof"), ("check", "--doc"), ("gen-docs", "--output")])
@pytest.mark.parametrize("empty", ["", "   "])
def test_an_empty_option_value_is_a_usage_error_not_a_silently_dropped_option(
    cli: Callable[..., Tuple[int, str, str]], capsys: pytest.CaptureFixture, option: Tuple[str, str], empty: str
) -> None:
    """``--asof "$UNSET"`` must not quietly turn the as-of filter off and return every release."""
    with pytest.raises(SystemExit) as info:
        cli(option[0], option[1], empty)
    assert info.value.code == 2
    assert "must not be empty" in capsys.readouterr().err


def test_an_empty_register_path_is_a_usage_error(cli: Callable[..., Tuple[int, str, str]], capsys: pytest.CaptureFixture) -> None:
    with pytest.raises(SystemExit) as info:
        cli("summary", "--register", "", register=False)
    assert info.value.code == 2
    assert "must not be empty" in capsys.readouterr().err


def test_list_asof_rule_must_be_one_of_the_two(cli: Callable[..., Tuple[int, str, str]]) -> None:
    with pytest.raises(SystemExit) as info:
        cli("list", "--asof", "2025-06-01", "--asof-rule", "whenever")
    assert info.value.code == 2


def test_list_free_and_max_cost_together_is_a_usage_error(cli: Callable[..., Tuple[int, str, str]]) -> None:
    code, out, err = cli("list", "--free", "--max-cost", "PAID")
    assert (code, out) == (2, "")
    assert "either --free or --max-cost" in err


def test_list_max_cost_orders_the_ceiling(cli: Callable[..., Tuple[int, str, str]]) -> None:
    assert ids_in(cli("list", "--max-cost", "FREE_REGISTRATION")[1]) == ["SYN-001", "SYN-002", "SYN-004", "SYN-005", "SYN-007"]
    assert ids_in(cli("list", "--max-cost", "FREE_ACADEMIC")[1]) == ["SYN-001", "SYN-002", "SYN-004", "SYN-005", "SYN-006", "SYN-007"]
    assert "SYN-009" in ids_in(cli("list", "--max-cost", "PAID")[1])


def test_list_max_cost_unknown_is_not_a_choice(cli: Callable[..., Tuple[int, str, str]]) -> None:
    with pytest.raises(SystemExit) as info:
        cli("list", "--max-cost", "UNKNOWN")
    assert info.value.code == 2


def test_list_filters_by_class_kind_and_commercial_use(cli: Callable[..., Tuple[int, str, str]]) -> None:
    assert ids_in(cli("list", "--class", "OPEN_CC0")[1]) == ["SYN-001", "SYN-002"]
    assert ids_in(cli("list", "--class", "OPEN_CC0", "--class", "OPEN_CC_BY")[1]) == ["SYN-001", "SYN-002", "SYN-004"]
    assert ids_in(cli("list", "--kind", "service")[1]) == ["SYN-009"]
    assert "SYN-006" not in ids_in(cli("list", "--commercial")[1])


def test_list_tsv_format_has_a_header_and_tab_separated_cells(cli: Callable[..., Tuple[int, str, str]]) -> None:
    code, out, _ = cli("list", "--free", "--commercial", "--format", "tsv")
    lines = out.splitlines()
    assert code == 0
    assert lines[0] == "Id\tResource\tKind\tClass\tCost\tCommercial\tStatus\tRelease date"
    assert lines[1].split("\t") == ["SYN-001", "SYNTHETIC variant frequencies v1", "data", "OPEN_CC0 (A)", "FREE", "YES", "VERIFIED_OPEN", "2024-01-15"]
    assert len(lines) == 5 and all(line.count("\t") == 7 for line in lines)


def test_list_with_an_ambiguous_as_of_choice_is_reported_not_guessed(tmp_path: Path, ds_table: object) -> None:
    header = list(ds_table.header) + ["series", "release_date"]  # type: ignore[attr-defined]
    rows = [ds_table.row(dataset_id=f"T-{n}") + ["same", "2025-01-01"] for n in (1, 2)]  # type: ignore[attr-defined]
    path = ds_table.write(tmp_path / "tie.tsv", rows, header=header)  # type: ignore[attr-defined]
    code = main(["list", "--register", str(path), "--asof", "2025-06-01"])
    assert code == 2


def test_list_names_are_cut_to_fit_and_never_break_the_table(tmp_path: Path, ds_table: object) -> None:
    row = ds_table.row(dataset_id="T-1", name="Very long name " * 10)  # type: ignore[attr-defined]
    path = ds_table.write(tmp_path / "long.tsv", [row])  # type: ignore[attr-defined]
    assert main(["list", "--register", str(path)]) == 0


# summary, owner actions, conflicts


def test_summary_reports_rows_files_and_counts(cli: Callable[..., Tuple[int, str, str]]) -> None:
    code, out, _ = cli("summary")
    assert code == 0
    assert out.startswith("Rows loaded: 10\n  SYNTHETIC_register_10.tsv: 10 rows (register layout, sha256 ")
    assert "Total" in out and "VERIFIED_OPEN" in out and "service" in out
    assert [line.split()[-1] for line in out.splitlines() if line.startswith("OPEN_CC0 ")] == ["3"]


def test_owner_actions_lists_the_waiting_rows_and_says_nothing_is_accepted(cli: Callable[..., Tuple[int, str, str]]) -> None:
    code, out, _ = cli("owner-actions")
    assert code == 0
    assert ids_in(out) == ["SYN-007", "SYN-008"]
    assert "DECIDE_OR_AGREE" in out and "READ_AND_RECORD_TERMS" in out
    assert out.splitlines()[-1] == "Rows waiting for a person: 2. This tool accepts no terms and requests no access."


def test_conflicts_exit_one_when_something_blocks(cli: Callable[..., Tuple[int, str, str]]) -> None:
    code, out, _ = cli("conflicts", "--use", "COMMERCIAL_SERVICE", "SYN-006", "SYN-099")
    assert code == 1
    assert "BLOCK  SYN-006  COMMERCIAL_USE_BARRED" in out
    assert "BLOCK  SYN-099  UNREGISTERED_RESOURCE  [FIELD:UNREGISTERED_RESOURCE; source none]" in out
    assert out.splitlines()[-1] == "Findings: 2, blocking: 2, for use COMMERCIAL_SERVICE"


def test_conflicts_exit_zero_when_nothing_blocks(cli: Callable[..., Tuple[int, str, str]]) -> None:
    code, out, _ = cli("conflicts", "--use", "RESEARCH", "SYN-001", "SYN-004")
    assert code == 0
    assert out == "Findings: 0, blocking: 0, for use RESEARCH\n"


def test_conflicts_use_is_required_and_must_be_known(cli: Callable[..., Tuple[int, str, str]]) -> None:
    for argv in (("conflicts", "SYN-001"), ("conflicts", "--use", "FUN", "SYN-001"), ("conflicts", "--use", "RESEARCH")):
        with pytest.raises(SystemExit) as info:
            cli(*argv)
        assert info.value.code == 2


def test_conflicts_message_lines_are_indented_under_their_finding(cli: Callable[..., Tuple[int, str, str]]) -> None:
    _, out, _ = cli("conflicts", "--use", "REDISTRIBUTE", "SYN-005")
    lines = out.splitlines()
    assert lines[0].startswith("OWNER_DECISION  SYN-005  SHARE_ALIKE_DUTY")
    assert lines[1].startswith("    ")


# gen-docs and check


def test_gen_docs_writes_the_document_for_the_register(cli: Callable[..., Tuple[int, str, str]], tmp_path: Path, example_path: Path) -> None:
    target = tmp_path / "out" / "LICENCE_REGISTER.md"
    code, out, _ = cli("gen-docs", "--output", str(target))
    assert code == 0
    assert out == f"wrote 10 rows to {target}\n"
    assert target.read_text(encoding="utf-8") == render_licence_register(Register.from_files([example_path]))


def test_gen_docs_default_target_is_the_repository_document(cli: Callable[..., Tuple[int, str, str]], tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    target = tmp_path / "docs" / "LICENCE_REGISTER.md"
    monkeypatch.setattr(cli_module, "DEFAULT_DOC", target)
    assert cli("gen-docs")[0] == 0
    assert target.is_file()


def test_the_default_document_path_is_docs_licence_register_in_the_repository(package_dir: Path) -> None:
    assert cli_module.DEFAULT_DOC == package_dir.parent.parent / "docs" / "LICENCE_REGISTER.md"
    assert cli_module.DEFAULT_SEED_DIR == package_dir / "seed"


def test_check_exits_zero_for_a_current_document_and_one_after_an_edit(cli: Callable[..., Tuple[int, str, str]], tmp_path: Path) -> None:
    target = tmp_path / "doc.md"
    cli("gen-docs", "--output", str(target))
    code, out, _ = cli("check", "--doc", str(target))
    assert (code, out) == (0, f"{target} is current (10 rows)\n")
    target.write_text(target.read_text(encoding="utf-8").replace("SYN-004", "SYN-0044"), encoding="utf-8")
    code, out, _ = cli("check", "--doc", str(target))
    assert code == 1
    assert "out of date" in out and "gen-docs" in out


def test_check_exits_one_when_the_document_is_missing(cli: Callable[..., Tuple[int, str, str]], tmp_path: Path) -> None:
    code, out, _ = cli("check", "--doc", str(tmp_path / "missing.md"))
    assert code == 1
    assert "does not exist" in out


def test_check_defaults_to_the_repository_document(cli: Callable[..., Tuple[int, str, str]], tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    target = tmp_path / "LICENCE_REGISTER.md"
    monkeypatch.setattr(cli_module, "DEFAULT_DOC", target)
    assert cli("check")[0] == 1
    cli("gen-docs")
    assert cli("check")[0] == 0


# input problems


def test_a_missing_register_file_is_a_usage_error(cli: Callable[..., Tuple[int, str, str]], tmp_path: Path) -> None:
    code, out, err = cli("summary", "--register", str(tmp_path / "nope.tsv"), register=False)
    assert (code, out) == (2, "")
    assert "register file not found" in err and "nope.tsv" in err


def test_no_register_files_anywhere_is_a_usage_error(cli: Callable[..., Tuple[int, str, str]], tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cli_module, "DEFAULT_SEED_DIR", tmp_path / "empty")
    code, _, err = cli("summary", register=False)
    assert code == 2
    assert "no register files" in err and "--register" in err


def test_a_register_with_errors_fails_and_names_file_row_and_column(cli: Callable[..., Tuple[int, str, str]], tmp_path: Path, ds_table: object) -> None:
    row = ds_table.row(dataset_id="T-1", cost="CHEAP")  # type: ignore[attr-defined]
    path = ds_table.write(tmp_path / "bad.tsv", [row])  # type: ignore[attr-defined]
    code, out, err = cli("summary", "--register", str(path), register=False)
    assert (code, out) == (2, "")
    assert "bad.tsv:2:cost" in err


@pytest.mark.parametrize(
    "command",
    [
        ["gen-docs", "--output", "OUT"],
        ["check", "--doc", "OUT"],
        ["list"],
        ["summary"],
        ["owner-actions"],
        ["conflicts", "T-1", "--use", "RESEARCH"],
    ],
    ids=lambda c: c[0],
)
def test_every_command_stops_with_exit_two_on_a_register_with_errors(
    cli: Callable[..., Tuple[int, str, str]], tmp_path: Path, ds_table: object, command: List[str]
) -> None:
    path = ds_table.write(tmp_path / "bad.tsv", [ds_table.row(dataset_id="T-1", cost="CHEAP")])  # type: ignore[attr-defined]
    argv = [str(tmp_path / "out.md") if part == "OUT" else part for part in command]
    code, out, err = cli(*argv, "--register", str(path), register=False)
    assert (code, out) == (2, "")
    assert "bad.tsv:2:cost" in err
    assert not (tmp_path / "out.md").exists()


def test_lenient_mode_skips_bad_rows_reports_them_and_carries_on(cli: Callable[..., Tuple[int, str, str]], tmp_path: Path, ds_table: object) -> None:
    rows = [ds_table.row(dataset_id="T-1"), ds_table.row(dataset_id="T-2", cost="CHEAP")]  # type: ignore[attr-defined]
    path = ds_table.write(tmp_path / "mixed.tsv", rows)  # type: ignore[attr-defined]
    code, out, err = cli("list", "--register", str(path), "--lenient", register=False)
    assert code == 0
    assert ids_in(out) == [] and "T-1" in out and "T-2" not in out
    assert "mixed.tsv:3:cost" in err


def test_several_register_files_can_be_given(cli: Callable[..., Tuple[int, str, str]], example_path: Path) -> None:
    mini = FIXTURES / "SYNTHETIC_l02a_mini.tsv"
    code, out, _ = cli("summary", "--register", str(mini), "--register", str(example_path), register=False)
    assert code == 0
    assert out.startswith("Rows loaded: 13\n")


def test_a_duplicate_id_across_files_is_reported_as_an_error(cli: Callable[..., Tuple[int, str, str]], example_path: Path) -> None:
    code, _, err = cli("summary", "--register", str(example_path), "--register", str(example_path), register=False)
    assert code == 2
    assert "SYN-001" in err


# entry points


def test_run_returns_the_exit_code(example_path: Path, capsys: pytest.CaptureFixture) -> None:
    assert run(["summary", "--register", str(example_path)]) == 0
    assert capsys.readouterr().out.startswith("Rows loaded: 10")


def test_run_ends_quietly_when_the_reader_closes_the_pipe(monkeypatch: pytest.MonkeyPatch) -> None:
    def broken(argv: object = None) -> int:
        raise BrokenPipeError()

    monkeypatch.setattr(cli_module, "main", broken)
    assert run(["list"]) == 1


def test_run_still_ends_quietly_when_the_standard_output_cannot_be_redirected(monkeypatch: pytest.MonkeyPatch) -> None:
    def broken(argv: object = None) -> int:
        raise BrokenPipeError()

    def refuse(*args: object) -> None:
        raise OSError("no redirect")

    shim = types.SimpleNamespace(dup2=refuse, open=lambda path, flags: 99, devnull="/dev/null", O_WRONLY=1)
    monkeypatch.setattr(cli_module, "main", broken)
    monkeypatch.setattr(cli_module, "os", shim)  # a stand-in module, so the test runner's own file-descriptor handling is untouched
    assert run(["list"]) == 1


def test_the_module_entry_point_runs_in_a_separate_process(package_dir: Path, example_path: Path) -> None:
    done = subprocess.run(
        [sys.executable, "-m", "genoarch_resources", "list", "--free", "--commercial", "--register", str(example_path)],
        cwd=package_dir,
        capture_output=True,
        text=True,
        timeout=120,
        env={"PATH": "/usr/bin:/bin", "PYTHONDONTWRITEBYTECODE": "1"},
    )
    assert done.returncode == 0, done.stderr
    assert done.stdout == LIST_FREE_COMMERCIAL


def test_the_entry_point_returns_exit_code_one_for_a_blocking_conflict(package_dir: Path, example_path: Path) -> None:
    done = subprocess.run(
        [sys.executable, "-m", "genoarch_resources", "conflicts", "--use", "COMMERCIAL_SERVICE", "SYN-006", "--register", str(example_path)],
        cwd=package_dir,
        capture_output=True,
        text=True,
        timeout=120,
        env={"PATH": "/usr/bin:/bin", "PYTHONDONTWRITEBYTECODE": "1"},
    )
    assert done.returncode == 1
    assert "COMMERCIAL_USE_BARRED" in done.stdout


def test_the_entry_point_without_a_command_is_a_usage_error(package_dir: Path) -> None:
    done = subprocess.run(
        [sys.executable, "-m", "genoarch_resources"],
        cwd=package_dir,
        capture_output=True,
        text=True,
        timeout=120,
        env={"PATH": "/usr/bin:/bin", "PYTHONDONTWRITEBYTECODE": "1"},
    )
    assert done.returncode == 2
    assert "usage" in done.stderr.lower()
