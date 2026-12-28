"""Tests for the licence register document: golden output, determinism, escaping, UNVERIFIED marking and the drift check."""

import re
import shutil
from pathlib import Path
from typing import Callable, List, Tuple

import pytest
from genoarch_resources import (
    Register,
    Resource,
    Status,
    check_licence_register,
    load_rules,
    render_licence_register,
    write_licence_register,
)
from genoarch_resources.docs import LICENCE_TEXT_LIMIT, MARKER, class_counts_by_source, class_label, count_rows, md_table, status_label, text_table
from genoarch_resources.enums import Cost, LicenceClass
from genoarch_resources.hygiene import scan_text
from hypothesis import given, settings
from hypothesis import strategies as st

GOLDEN_DIR = Path(__file__).resolve().parent / "golden"
FIXTURES = Path(__file__).resolve().parent / "fixtures"
UNESCAPED_PIPE = re.compile(r"(?<!\\)\|")


@pytest.fixture
def register10(example_path: Path) -> Register:
    return Register.from_files([example_path], rules_path=FIXTURES / "empty_rules.tsv")


@pytest.fixture
def register_with_rules(example_path: Path) -> Register:
    return Register.from_files([FIXTURES / "SYNTHETIC_l02a_mini.tsv", example_path], rules_path=FIXTURES / "SYNTHETIC_rules_mini.tsv")


def cells(line: str) -> List[str]:
    """Split a Markdown table line into cells at pipes that are not escaped."""
    return [part.strip() for part in UNESCAPED_PIPE.split(line.strip())[1:-1]]


def section(document: str, heading: str) -> List[str]:
    """The lines of one ``## heading`` section."""
    lines = document.split("\n")
    start = lines.index(f"## {heading}") + 1
    end = next((i for i in range(start, len(lines)) if lines[i].startswith("## ")), len(lines))
    return lines[start:end]


def table(document: str, heading: str) -> Tuple[List[str], List[List[str]]]:
    """Header cells and body rows (as cells) of the first table in a section."""
    lines = [line for line in section(document, heading) if line.startswith("|")]
    return cells(lines[0]), [cells(line) for line in lines[2:]]


# golden documents


def test_golden_document_for_the_10_row_synthetic_register(register10: Register) -> None:
    """To regenerate after an intended change: render with ``render_licence_register`` and review the diff by eye before committing."""
    expected = (GOLDEN_DIR / "LICENCE_REGISTER.synthetic10.md").read_bytes().decode("utf-8")
    assert render_licence_register(register10) == expected
    assert len(register10) == 10


def test_golden_document_with_curated_rules_and_an_inactive_rule(register_with_rules: Register) -> None:
    expected = (GOLDEN_DIR / "LICENCE_REGISTER.synthetic_rules.md").read_bytes().decode("utf-8")
    assert render_licence_register(register_with_rules) == expected


def test_the_document_does_not_depend_on_where_the_files_are(tmp_path: Path, example_path: Path) -> None:
    copy = tmp_path / "somewhere" / "else" / example_path.name
    copy.parent.mkdir(parents=True)
    shutil.copyfile(example_path, copy)
    register = Register.from_files([copy], rules_path=FIXTURES / "empty_rules.tsv")
    document = render_licence_register(register)
    assert str(tmp_path) not in document
    assert document == (GOLDEN_DIR / "LICENCE_REGISTER.synthetic10.md").read_text(encoding="utf-8")


def test_the_document_is_the_same_whatever_the_order_of_the_input_files(example_path: Path) -> None:
    mini = FIXTURES / "SYNTHETIC_l02a_mini.tsv"
    rules = FIXTURES / "SYNTHETIC_rules_mini.tsv"
    first = render_licence_register(Register.from_files([mini, example_path], rules_path=rules))
    second = render_licence_register(Register.from_files([example_path, mini], rules_path=rules))
    assert first == second


def test_rendering_twice_gives_the_same_bytes(register10: Register) -> None:
    assert render_licence_register(register10) == render_licence_register(register10)


def test_the_document_has_no_timestamp_or_clock_reading(register10: Register) -> None:
    document = render_licence_register(register10)
    assert not re.search(r"\d{2}:\d{2}:\d{2}", document)
    assert "generated on" not in document.lower() and "generated at" not in document.lower()


# shape of the document


def test_the_document_starts_with_the_do_not_edit_marker_and_ends_with_one_newline(register10: Register) -> None:
    document = render_licence_register(register10)
    assert document.startswith(MARKER + "\n\n# Licence register\n")
    assert document.endswith("\n") and not document.endswith("\n\n")


def test_the_document_is_plain_lf_text_without_tabs_or_trailing_spaces(register10: Register) -> None:
    document = render_licence_register(register10)
    assert "\r" not in document and "\t" not in document
    assert all(line == line.rstrip() for line in document.split("\n"))


def test_the_document_says_research_use_only_and_not_legal_advice(register10: Register) -> None:
    document = render_licence_register(register10)
    assert "research use only" in document
    assert "not legal advice" in document


def test_the_sections_come_in_the_documented_order(register10: Register) -> None:
    headings = [line for line in render_licence_register(register10).split("\n") if line.startswith("## ")]
    assert headings == ["## Sources", "## Summary", "## Rows marked UNVERIFIED", "## Owner actions", "## Register", "## Conflict rules"]


def test_every_row_has_its_evidence_url_and_verified_on_date(register10: Register) -> None:
    header, body = table(render_licence_register(register10), "Register")
    assert header[0] == "Id" and "Verified on" in header and "Evidence URL" in header
    by_id = {row[0]: dict(zip(header, row)) for row in body}
    assert sorted(by_id) == sorted(r.id for r in register10)
    for resource in register10:
        row = by_id[resource.id]
        assert row["Evidence URL"] == (f"<{resource.evidence_url}>" if resource.evidence_url else "not recorded")
        assert row["Verified on"] == (resource.verified_on.isoformat() if resource.verified_on else "not recorded")


def test_unverified_rows_are_marked_and_verified_rows_are_not(register10: Register) -> None:
    document = render_licence_register(register10)
    _, body = table(document, "Register")
    marked = {row[0] for row in body if "**UNVERIFIED**" in row[6]}
    assert marked == {r.id for r in register10 if r.status is Status.CANDIDATE} == {"SYN-003", "SYN-008"}
    assert document.count("**UNVERIFIED**") == 1 + len(marked)  # the legend in the introduction and one mark per CANDIDATE row
    listed = {row[0] for row in table(document, "Rows marked UNVERIFIED")[1]}
    assert listed == marked


def test_a_register_without_unverified_rows_says_none(make_resource: Callable[..., Resource]) -> None:
    register = Register.from_resources([make_resource(id="V-1", status=Status.VERIFIED_OPEN, licence_class=LicenceClass.OPEN_CC0)])
    document = render_licence_register(register)
    assert section(document, "Rows marked UNVERIFIED")[:2] == ["", "None."]
    assert section(document, "Owner actions")[-2:] == ["None.", ""]
    assert section(document, "Conflict rules")[-2:] == ["None.", ""]


def test_rows_are_in_natural_id_order(make_resource: Callable[..., Resource]) -> None:
    ids = ["A-10", "A-2", "B-1", "A-1", "A-100"]
    register = Register.from_resources([make_resource(id=i) for i in ids])
    rows = [row[0] for row in table(render_licence_register(register), "Register")[1]]
    assert rows == ["A-1", "A-2", "A-10", "A-100", "B-1"]


def test_the_input_order_of_rows_does_not_change_the_document(make_resource: Callable[..., Resource]) -> None:
    rows = [make_resource(id=i) for i in ("Z-1", "A-1", "M-3", "M-20")]
    forward = render_licence_register(Register.from_resources(rows))
    backward = render_licence_register(Register.from_resources(list(reversed(rows))))
    assert forward == backward


def test_the_source_table_lists_each_file_with_its_row_count_and_hash(register_with_rules: Register) -> None:
    lines = section(render_licence_register(register_with_rules), "Sources")
    body = [cells(line) for line in lines[3:] if line.startswith("|")]
    assert [row[0] for row in body] == ["SYNTHETIC_l02a_mini.tsv", "SYNTHETIC_register_10.tsv"]
    assert [row[2] for row in body] == ["3", "10"]
    assert all(re.fullmatch(r"`[0-9a-f]{64}`", row[3]) for row in body)


def test_the_document_names_the_inactive_rules(register_with_rules: Register) -> None:
    document = render_licence_register(register_with_rules)
    assert "Inactive rules (their source row is not in these register files): 1." in document
    assert "SYN-R03" not in document


def test_shipped_rules_without_their_source_rows_are_all_reported_inactive(example_path: Path) -> None:
    document = render_licence_register(Register.from_files([example_path]))
    count = len(load_rules()[0])
    assert count > 0
    assert not any(line.startswith("|") for line in section(document, "Conflict rules"))
    assert f"Inactive rules (their source row is not in these register files): {count}." in document


def test_count_rows_is_singular_for_one() -> None:
    assert [count_rows(n) for n in (0, 1, 2)] == ["0 rows", "1 row", "2 rows"]


def test_the_document_carries_no_email_token_or_proxy_name(register10: Register, register_with_rules: Register) -> None:
    assert scan_text(render_licence_register(register10)) == []
    assert scan_text(render_licence_register(register_with_rules)) == []


# escaping and shortening


def register_line(document: str, resource_id: str) -> str:
    """The raw line of one row in the Register table."""
    prefix = f"| {resource_id} |"
    return next(line for line in section(document, "Register") if line.startswith(prefix))


def test_pipes_in_text_are_escaped_and_do_not_split_the_row(make_resource: Callable[..., Resource]) -> None:
    row = make_resource(id="P-1", name="Set A | B", licence="CC BY | or later")
    line = register_line(render_licence_register(Register.from_resources([row])), "P-1")
    assert "Set A \\| B" in line and "CC BY \\| or later" in line
    assert len(cells(line)) == 10


def test_line_breaks_and_runs_of_spaces_in_text_become_single_spaces(make_resource: Callable[..., Resource]) -> None:
    row = make_resource(id="W-1", name="Line one\nline   two\ttabbed", licence="a\r\nb")
    line = register_line(render_licence_register(Register.from_resources([row])), "W-1")
    assert "Line one line two tabbed" in line and cells(line)[-1] == "a b"


def test_long_licence_text_is_shortened_with_an_ellipsis(make_resource: Callable[..., Resource]) -> None:
    long_text = "word " * 100
    line = register_line(render_licence_register(Register.from_resources([make_resource(id="L-1", licence=long_text)])), "L-1")
    shown = cells(line)[-1]
    assert shown.endswith("...") and len(shown) <= LICENCE_TEXT_LIMIT


def test_licence_text_at_the_limit_is_kept_whole(make_resource: Callable[..., Resource]) -> None:
    exact = "x" * LICENCE_TEXT_LIMIT
    line = register_line(render_licence_register(Register.from_resources([make_resource(id="L-2", licence=exact)])), "L-2")
    assert cells(line)[-1] == exact


def test_licence_text_one_over_the_limit_is_shortened(make_resource: Callable[..., Resource]) -> None:
    line = register_line(render_licence_register(Register.from_resources([make_resource(id="L-3", licence="x" * (LICENCE_TEXT_LIMIT + 1))])), "L-3")
    assert cells(line)[-1] == "x" * (LICENCE_TEXT_LIMIT - 3) + "..."


_text = st.text(alphabet=st.characters(blacklist_categories=("Cs",), blacklist_characters="\x00"), min_size=1, max_size=40).map(str.strip).filter(bool)


@given(st.lists(st.tuples(_text, _text), min_size=1, max_size=6))
@settings(max_examples=60, deadline=None)
def test_property_whatever_the_text_every_register_row_has_ten_cells(texts: List[tuple]) -> None:
    rows = [Resource(id=f"H-{i}", name=name, licence=licence) for i, (name, licence) in enumerate(texts)]
    document = render_licence_register(Register.from_resources(rows))
    body = table(document, "Register")[1]
    assert len(body) == len(rows)
    assert all(len(row) == 10 for row in body)
    assert document.endswith("\n")


# the drift check


def test_check_passes_for_a_freshly_written_document(tmp_path: Path, register10: Register) -> None:
    target = tmp_path / "docs" / "LICENCE_REGISTER.md"
    write_licence_register(register10, target)
    ok, message = check_licence_register(register10, target)
    assert ok is True
    assert "is current (10 rows)" in message


def test_write_creates_missing_folders_and_always_uses_lf(tmp_path: Path, register10: Register) -> None:
    target = tmp_path / "a" / "b" / "doc.md"
    write_licence_register(register10, target)
    data = target.read_bytes()
    assert b"\r" not in data and data.endswith(b"\n")
    assert data.decode("utf-8") == render_licence_register(register10)


def test_check_fails_when_the_document_is_missing_and_says_how_to_make_it(tmp_path: Path, register10: Register) -> None:
    ok, message = check_licence_register(register10, tmp_path / "nothing.md")
    assert ok is False
    assert "does not exist" in message and "gen-docs" in message


def test_check_fails_when_one_cell_was_edited_and_shows_the_difference(tmp_path: Path, register10: Register) -> None:
    target = tmp_path / "doc.md"
    write_licence_register(register10, target)
    target.write_text(target.read_text(encoding="utf-8").replace("| SYN-004 |", "| SYN-004-edited |"), encoding="utf-8")
    ok, message = check_licence_register(register10, target)
    assert ok is False
    assert "out of date" in message and "gen-docs" in message
    assert "-| SYN-004-edited |" in message and "+| SYN-004 |" in message


def test_check_fails_when_the_register_changed_but_the_document_did_not(tmp_path: Path, example_path: Path, register10: Register) -> None:
    target = tmp_path / "doc.md"
    write_licence_register(register10, target)
    changed = tmp_path / example_path.name
    changed.write_text(example_path.read_text(encoding="utf-8").replace("SYNTHETIC rejected set", "SYNTHETIC renamed set"), encoding="utf-8")
    ok, message = check_licence_register(Register.from_files([changed], rules_path=FIXTURES / "empty_rules.tsv"), target)
    assert ok is False
    assert "renamed" in message


def test_check_ignores_windows_line_endings_in_the_committed_copy(tmp_path: Path, register10: Register) -> None:
    target = tmp_path / "doc.md"
    target.write_bytes(render_licence_register(register10).replace("\n", "\r\n").encode("utf-8"))
    assert check_licence_register(register10, target)[0] is True


def test_check_cuts_a_long_diff_and_says_how_much_was_left_out(tmp_path: Path, register10: Register) -> None:
    target = tmp_path / "doc.md"
    target.write_text("\n".join(f"line {i}" for i in range(200)) + "\n", encoding="utf-8")
    ok, message = check_licence_register(register10, target, context_lines=5)
    assert ok is False
    assert "more diff lines" in message
    assert message.count("\n") <= 8


def test_check_notices_one_trailing_character(tmp_path: Path, register10: Register) -> None:
    target = tmp_path / "doc.md"
    write_licence_register(register10, target)
    target.write_text(target.read_text(encoding="utf-8") + "x", encoding="utf-8")
    assert check_licence_register(register10, target)[0] is False


# helpers


def test_md_table_has_a_header_a_separator_and_one_line_per_row() -> None:
    assert md_table(["A", "B"], [["1", "2"], ["3", "4"]]) == ["| A | B |", "|---|---|", "| 1 | 2 |", "| 3 | 4 |"]


def test_md_table_without_rows_keeps_the_header() -> None:
    assert md_table(["A"], []) == ["| A |", "|---|"]


def test_text_table_pads_to_the_widest_cell_and_strips_trailing_space() -> None:
    lines = text_table(["Id", "Name"], [["a", "long name"], ["bb", "x"]])
    assert lines == ["Id  Name", "--  ---------", "a   long name", "bb  x"]
    assert all(line == line.rstrip() for line in lines)


def test_class_label_and_status_label(make_resource: Callable[..., Resource]) -> None:
    row = make_resource(licence_class=LicenceClass.OPEN_SHAREALIKE, status=Status.VERIFIED_OPEN)
    assert class_label(row) == "OPEN_SHAREALIKE (C)"
    assert status_label(row) == "VERIFIED_OPEN"
    assert status_label(make_resource(status=Status.CANDIDATE)) == "**UNVERIFIED** (CANDIDATE)"


def test_class_counts_add_up_per_file_and_in_total(register_with_rules: Register) -> None:
    headers, rows = class_counts_by_source(register_with_rules)
    assert headers == ["Licence class", "Platform class", "SYNTHETIC_l02a_mini.tsv", "SYNTHETIC_register_10.tsv", "All"]
    body, total = rows[:-1], rows[-1]
    assert [int(sum(int(row[i]) for row in body)) for i in (2, 3, 4)] == [int(total[2]), int(total[3]), int(total[4])] == [3, 10, 13]
    assert all(int(row[2]) + int(row[3]) == int(row[4]) for row in body)
    assert [row[0] for row in body] == [str(member) for member in LicenceClass]


def test_class_counts_label_rows_that_came_from_no_file(make_resource: Callable[..., Resource]) -> None:
    headers, rows = class_counts_by_source(Register.from_resources([make_resource(id="N-1"), make_resource(id="N-2", cost=Cost.FREE)]))
    assert headers[2] == "(no file)"
    assert rows[-1][-1] == "2"
