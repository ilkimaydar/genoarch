"""The README must not drift from the code: the state table, the command, the API list and the honesty sections."""
import re
from pathlib import Path

import genoarch_dag as dag
from genoarch_dag import transitions_markdown

PACKAGE_DIR = Path(__file__).resolve().parents[1]
README = (PACKAGE_DIR / "README.md").read_text(encoding="utf-8")
COMMAND = "PYTHONPATH=packages/genoarch_dag:packages/genoarch_prov python3 -m genoarch_dag.worked_example --out /tmp/udp_worked_example"


def section(title):
    match = re.search(rf"^## {re.escape(title)}\n(.*?)(?=^## |\Z)", README, re.S | re.M)
    assert match, f"README has no section {title!r}"
    return match.group(1)


def test_the_state_table_is_the_generated_one():
    match = re.search(r"<!-- state-table:start -->\n(.*?)\n<!-- state-table:end -->", README, re.S)
    assert match and match.group(1) == transitions_markdown()


def test_the_worked_example_command_is_documented_exactly_and_its_paths_exist():
    assert COMMAND in README
    assert (PACKAGE_DIR / "genoarch_dag" / "worked_example.py").is_file() and (PACKAGE_DIR.parent / "genoarch_prov").is_dir()
    assert "python -m pytest packages/genoarch_dag packages/genoarch_prov" in README


def test_every_name_in_the_api_table_is_exported():
    table = section("Public API")
    names = set(re.findall(r"`([A-Za-z_][A-Za-z0-9_]*)(?:\(\))?`", table))
    names -= {"name", "version", "requires", "produces", "determinism_class", "to_dict"}
    assert names and names <= set(dag.__all__), sorted(names - set(dag.__all__))


def test_the_readme_lists_what_is_not_built_and_marks_what_is_unverified():
    not_built = section("What this does not do")
    assert len(re.findall(r"^- ", not_built, re.M)) >= 5 and "No network access" in not_built
    assert "UNVERIFIED" in section("Decisions and open points (UNVERIFIED unless a plan file is cited)") and "SYNTHETIC" in README


def test_the_readme_maps_the_types_to_the_schema_package():
    mapping = section("Mapping to `genoarch_schema` (IMP01)")
    for name in ("Abstention", "StageResult", "StageRun", "RunRequest", "RunRecord", "ResourcePin", "Denial"):
        assert f"`{name}`" in mapping


def test_the_readme_names_every_failure_row_and_verdict():
    text = section("How a run behaves") + section("Determinism classes and replay")
    for word in ("infrastructure", "preempted", "timeout", "stage_error", "identical", "within_tolerance", "stored_output_reread", "mismatch",
                 "replay_impossible", "not_replayed", "insufficient_credits", "ASOF_NO_SNAPSHOT", "GOV_GATE_ERROR"):
        assert word in text, word


def test_the_readme_holds_no_email_address_token_or_proxy_address():
    assert not re.search(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+\.[A-Za-z]{2,}", README)
    assert not re.search(r"(?i)(ghp_|github_pat_|hf_[A-Za-z0-9]{20}|sk-[A-Za-z0-9]{20}|AKIA[0-9A-Z]{16}|bearer )", README)
    assert "proxy" not in README.lower()


def test_the_golden_directory_named_in_the_readme_holds_the_example_output():
    assert "tests/golden/" in README
    assert {p.name for p in (PACKAGE_DIR / "tests" / "golden").iterdir()} >= {"worked_example_run_record.json", "worked_example_events.jsonl"}
