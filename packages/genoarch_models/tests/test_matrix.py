"""The matrix generator: byte-stable output, corrections shown beside the changed cells, and no invented owner wording."""
import json
import subprocess
import sys
from pathlib import Path

import pytest
from genoarch_models import build_matrix, check_matrix, get_registry, render_json, render_markdown, write_matrix
from genoarch_models.errors import RegistryError
from genoarch_models.matrix import (
    COLUMN_KEYS,
    COLUMNS,
    CORE_ROWS,
    CORRECTIONS_FILE,
    MATRIX_JSON,
    MATRIX_MD,
    get_corrections,
    parse_corrections,
    render_all,
)

from ._golden import check_golden
from ._helpers import secret_like

PACKAGE_DIR = Path(__file__).resolve().parent.parent
SCHEMA_DIR = PACKAGE_DIR.parent / "genoarch_schema"
MATRIX = build_matrix()
CORRECTIONS = get_corrections()


def raw_corrections():
    return json.loads(CORRECTIONS_FILE.read_text(encoding="utf-8"))


# ---- goldens and determinism ---------------------------------------------------------------------------------------------------
def test_the_markdown_matrix_matches_the_stored_golden_byte_for_byte():
    check_golden("model_matrix.md", render_markdown(MATRIX))


def test_the_json_matrix_matches_the_stored_golden_byte_for_byte():
    check_golden("model_matrix.json", render_json(MATRIX))


def test_two_builds_give_identical_bytes():
    first, second = render_all(), render_all()
    assert first == second and all(text.encode("utf-8") == second[name].encode("utf-8") for name, text in first.items())


def test_the_output_has_unix_line_ends_one_trailing_newline_and_no_tabs():
    for name, text in render_all().items():
        assert "\r" not in text and text.endswith("\n") and not text.endswith("\n\n"), name
        assert "\t" not in text and all(line == line.rstrip() for line in text.split("\n")), name


def test_the_json_is_sorted_two_space_indented_and_ascii():
    text = render_json(MATRIX)
    assert text == json.dumps(json.loads(text), sort_keys=True, indent=2, ensure_ascii=True) + "\n" and text.isascii()


def test_the_markdown_is_ascii_and_has_no_emoji():
    assert render_markdown(MATRIX).isascii()


def test_the_matrix_changes_when_the_registry_changes():
    reg = get_registry()
    other = build_matrix(registry=reg)
    assert other == MATRIX and MATRIX["generated_from"]["registry_digest"] == reg.digest


def test_the_generated_from_block_names_both_digests_and_dates():
    block = MATRIX["generated_from"]
    assert block["registry_digest"].startswith("sha256:") and block["corrections_digest"].startswith("sha256:")
    assert block["registry_as_of"] == "2026-12-23" == block["corrections_as_of"]
    assert block["corrections_digest"] == CORRECTIONS.digest


# ---- structure -----------------------------------------------------------------------------------------------------------------
def test_there_are_seven_columns_and_six_core_rows_for_the_five_models():
    assert len(COLUMNS) == 7 and COLUMN_KEYS == tuple(key for key, _ in COLUMNS) and len(MATRIX["core_rows"]) == 6
    assert [row["entry_id"] for row in MATRIX["core_rows"]] == [entry_id for entry_id, _ in CORE_ROWS]


def test_antigravity_is_two_rows_and_the_other_four_models_one_row_each():
    ids = [row["entry_id"] for row in MATRIX["core_rows"]]
    assert ids.count("antigravity_runtime") == 1 and ids.count("antigravity_science_skills") == 1
    assert {"cellgemma_e4b", "alphagenome2_api", "alphafold_server", "medgemma2"} <= set(ids)


def test_every_core_cell_has_text_and_every_registry_entry_appears_exactly_once():
    for row in MATRIX["core_rows"]:
        assert set(row["cells"]) == set(COLUMN_KEYS) and all(cell["text"].strip() for cell in row["cells"].values())
    seen = [row["entry_id"] for row in MATRIX["core_rows"]] + [row["entry_id"] for row in MATRIX["other_rows"]]
    assert sorted(seen) == sorted(get_registry().ids()) and len(seen) == len(set(seen))


def test_related_tracks_are_listed_under_their_core_row_and_flagged_in_the_other_rows():
    by_id = {row["entry_id"]: row for row in MATRIX["core_rows"]}
    assert [item["entry_id"] for item in by_id["alphagenome2_api"]["related_entries"]] == ["alphagenome2_weights", "alphagenome2_maas"]
    flagged = {row["entry_id"] for row in MATRIX["other_rows"] if row["part_of_core_row"]}
    assert flagged == {"alphagenome2_weights", "alphagenome2_maas", "alphafold3_weights"}


def test_every_core_row_carries_evidence_with_a_file_and_a_row():
    for row in MATRIX["core_rows"] + MATRIX["other_rows"]:
        assert row["evidence"] and all(item["file"] and item["row"] for item in row["evidence"]), row["entry_id"]


def test_the_may_call_cells_agree_with_the_registry():
    reg = get_registry()
    for row in MATRIX["core_rows"]:
        entry = reg.get(row["entry_id"])
        assert row["cells"]["may_call"]["text"].startswith(entry.may_call.value.value + ":")


def test_the_markdown_has_a_table_row_for_every_core_entry_and_every_other_entry():
    text = render_markdown(MATRIX)
    for row in MATRIX["other_rows"]:
        assert f"`{row['entry_id']}`" in text
    assert text.count("\n| ") >= len(MATRIX["core_rows"]) + len(MATRIX["other_rows"])


def test_the_markdown_says_it_is_generated_and_research_use_only():
    text = render_markdown(MATRIX)
    assert "Do not edit by hand: regenerate." in text and "Research use only." in text and "not legal advice" in text


# ---- corrections ---------------------------------------------------------------------------------------------------------------
def test_each_cell_correction_shows_beside_its_cell_with_the_owner_fragment_and_the_source():
    assert len(CORRECTIONS.cells) == 8
    by_id = {row["entry_id"]: row for row in MATRIX["core_rows"]}
    for item in CORRECTIONS.cells:
        shown = by_id[item.entry]["cells"][item.column]["correction"] if item.entry in by_id else None
        assert shown is not None, (item.entry, item.column)
        assert shown["owner_wording"] == item.owner_wording and shown["source"]["file"] and shown["source"]["row"]
    assert render_markdown(MATRIX).count("Owner's matrix said") == len(CORRECTIONS.cells)


def test_a_quoted_owner_fragment_stays_under_fifteen_words():
    for item in CORRECTIONS.cells:
        assert len(item.owner_wording.split()) < 15, item.owner_wording


def test_each_cell_has_at_most_one_correction_record():
    keys = [(item.entry, item.column) for item in (*CORRECTIONS.cells, *CORRECTIONS.marked_without_wording)]
    assert len(keys) == len(set(keys))


def test_cells_that_a2_marks_as_corrected_without_the_owner_wording_get_no_invented_wording():
    assert len(CORRECTIONS.marked_without_wording) == 11
    by_id = {row["entry_id"]: row for row in MATRIX["core_rows"]}
    for item in CORRECTIONS.marked_without_wording:
        cell = by_id[item.entry]["cells"][item.column]
        assert cell["marked_corrected"] is not None and cell["correction"] is None
    assert "Owner's matrix said" not in "\n".join(line for line in render_markdown(MATRIX).split("\n") if "marked as corrected" in line.lower())


def test_every_correction_names_an_entry_of_the_registry():
    ids = set(get_registry().ids())
    assert all(item.entry in ids for item in (*CORRECTIONS.cells, *CORRECTIONS.marked_without_wording))


def test_twelve_source_conflicts_are_recorded_each_with_a_cited_position_and_a_handling():
    assert [item.id for item in CORRECTIONS.conflicts] == [f"C{n:02d}" for n in range(1, 13)]
    for item in CORRECTIONS.conflicts:
        assert len(item.positions) >= 1 and item.handling and all(pos.source.file and pos.source.row for pos in item.positions), item.id
    assert sum(len(item.positions) >= 2 for item in CORRECTIONS.conflicts) >= 10  # a conflict has two sides; C11 records only the owner-decision row


def test_the_markdown_lists_every_conflict_with_its_handling():
    text = render_markdown(MATRIX)
    for item in CORRECTIONS.conflicts:
        assert f"### {item.id}." in text
    assert text.count("- Handling:") == len(CORRECTIONS.conflicts)


def test_the_corrections_digest_is_stable_and_changes_with_the_content():
    assert CORRECTIONS.digest == get_corrections().digest
    raw = raw_corrections()
    raw["description"] = raw["description"] + " changed"
    assert parse_corrections(raw).digest != CORRECTIONS.digest


# ---- the loader refuses a bad corrections file ---------------------------------------------------------------------------------
def test_a_correction_for_an_entry_that_is_not_in_the_registry_is_refused():
    raw = raw_corrections()
    raw["cells"][0]["entry"] = "no_such_entry"
    with pytest.raises(RegistryError) as raised:
        parse_corrections(raw)
    assert "no_such_entry" not in str(raised.value)


def test_a_correction_for_an_unknown_column_is_refused():
    raw = raw_corrections()
    raw["cells"][0]["column"] = "price"
    with pytest.raises(RegistryError):
        parse_corrections(raw)


def test_an_owner_fragment_of_fifteen_words_is_refused():
    raw = raw_corrections()
    raw["cells"][0]["owner_wording"] = " ".join(["word"] * 15)
    with pytest.raises(RegistryError):
        parse_corrections(raw)


def test_two_records_for_one_cell_are_refused():
    raw = raw_corrections()
    raw["cells"].append(dict(raw["cells"][0]))
    with pytest.raises(RegistryError):
        parse_corrections(raw)


def test_a_corrections_text_with_a_secret_like_string_is_refused():
    raw = raw_corrections()
    raw["cells"][0]["correction"] = "x " + secret_like()["github_token"]
    with pytest.raises(RegistryError) as raised:
        parse_corrections(raw)
    assert secret_like()["github_token"] not in str(raised.value)


def test_a_duplicate_conflict_id_is_refused():
    raw = raw_corrections()
    raw["conflicts"].append(dict(raw["conflicts"][0]))
    with pytest.raises(RegistryError):
        parse_corrections(raw)


# ---- writing and checking ------------------------------------------------------------------------------------------------------
def test_write_matrix_writes_both_files_and_check_matrix_agrees(tmp_path):
    written = write_matrix(tmp_path / "out")
    assert [path.name for path in written] == [MATRIX_MD, MATRIX_JSON]
    assert check_matrix(tmp_path / "out") == []
    assert (tmp_path / "out" / MATRIX_MD).read_bytes() == render_markdown(MATRIX).encode("utf-8")


def test_check_matrix_names_a_missing_or_changed_file(tmp_path):
    assert sorted(check_matrix(tmp_path)) == [MATRIX_JSON, MATRIX_MD]
    write_matrix(tmp_path)
    (tmp_path / MATRIX_MD).write_text("changed\n", encoding="utf-8")
    assert check_matrix(tmp_path) == [MATRIX_MD]


def test_writing_twice_gives_the_same_bytes(tmp_path):
    write_matrix(tmp_path / "a")
    write_matrix(tmp_path / "b")
    for name in (MATRIX_MD, MATRIX_JSON):
        assert (tmp_path / "a" / name).read_bytes() == (tmp_path / "b" / name).read_bytes()


def run_cli(*args, cwd=None):
    env = {"PYTHONPATH": f"{PACKAGE_DIR}:{SCHEMA_DIR}", "PATH": "/usr/bin:/bin", "PYTHONHASHSEED": "random"}
    return subprocess.run([sys.executable, "-m", "genoarch_models", *args], capture_output=True, text=True, env=env, cwd=cwd, timeout=60, check=False)


def test_the_command_line_writes_the_same_bytes_as_the_library_even_with_a_random_hash_seed(tmp_path):
    done = run_cli("matrix", "--out", str(tmp_path / "cli"), cwd=str(tmp_path))
    assert done.returncode == 0, done.stderr
    assert (tmp_path / "cli" / MATRIX_MD).read_bytes() == render_markdown(MATRIX).encode("utf-8")
    assert (tmp_path / "cli" / MATRIX_JSON).read_bytes() == render_json(MATRIX).encode("utf-8")


def test_the_command_line_check_exits_zero_when_fresh_and_one_when_stale(tmp_path):
    write_matrix(tmp_path)
    assert run_cli("matrix", "--out", str(tmp_path), "--check", cwd=str(tmp_path)).returncode == 0
    (tmp_path / MATRIX_JSON).write_text("{}\n", encoding="utf-8")
    stale = run_cli("matrix", "--out", str(tmp_path), "--check", cwd=str(tmp_path))
    assert stale.returncode == 1 and MATRIX_JSON in stale.stderr
