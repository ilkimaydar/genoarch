"""Tests for the tolerant TSV reader."""

import hashlib

import pytest
from genoarch_resources.tsv import normalise_column, read_tsv
from hypothesis import given, settings
from hypothesis import strategies as st

SETTINGS = settings(derandomize=True, database=None, deadline=None, max_examples=60)


def write(tmp_path, data: bytes, name="t.tsv"):
    path = tmp_path / name
    path.write_bytes(data)
    return path


@pytest.mark.parametrize(
    "raw, expected", [("Licence Class", "licence_class"), ("licence-class", "licence_class"), (" ID ", "id"), ("\ufeffid", "id"), ("a  b-c", "a_b_c")]
)
def test_normalise_column(raw, expected):
    assert normalise_column(raw) == expected


def test_reads_header_and_rows_with_spreadsheet_row_numbers(tmp_path):
    table, issues = read_tsv(write(tmp_path, b"a\tb\n1\t2\n3\t4\n"))
    assert issues == []
    assert table.columns == ("a", "b")
    assert table.rows == ((2, ("1", "2")), (3, ("3", "4")))


def test_byte_order_mark_crlf_and_blank_lines_are_tolerated(tmp_path):
    table, issues = read_tsv(write(tmp_path, b"\xef\xbb\xbfid\tname\r\n\r\nx\ty\r\n\r\n"))
    assert issues == []
    assert table.columns == ("id", "name")
    assert table.rows == ((3, ("x", "y")),)


def test_header_names_are_normalised_but_originals_are_kept(tmp_path):
    table, _ = read_tsv(write(tmp_path, b"Licence Class\tCost\nx\ty\n"))
    assert table.header == ("Licence Class", "Cost")
    assert table.columns == ("licence_class", "cost")


def test_cells_are_stripped(tmp_path):
    table, _ = read_tsv(write(tmp_path, b"a\tb\n  x \t y\n"))
    assert table.rows[0][1] == ("x", "y")


def test_short_row_is_reported_with_row_number_and_skipped(tmp_path):
    table, issues = read_tsv(write(tmp_path, b"a\tb\n1\t2\n3\n4\t5\n"))
    assert [r for r, _ in table.rows] == [2, 4]
    assert len(issues) == 1
    assert (issues[0].file, issues[0].row, issues[0].column) == ("t.tsv", 3, "*")
    assert "1 cells" in issues[0].message or "has 1" in issues[0].message


def test_long_row_with_empty_extra_cells_is_accepted_but_non_empty_extra_cells_are_not(tmp_path):
    table, issues = read_tsv(write(tmp_path, b"a\tb\n1\t2\t\n1\t2\t3\n"))
    assert [r for r, _ in table.rows] == [2]
    assert [i.row for i in issues] == [3]


def test_duplicate_and_empty_header_cells_are_reported(tmp_path):
    _, issues = read_tsv(write(tmp_path, b"a\tA\t\nx\ty\tz\n"))
    messages = " ".join(i.message for i in issues)
    assert "duplicate column" in messages
    assert "header cell is empty" in messages


def test_empty_file_is_reported(tmp_path):
    table, issues = read_tsv(write(tmp_path, b"\n\n"))
    assert table is None
    assert issues[0].message == "file is empty"


def test_invalid_utf8_is_reported_not_raised(tmp_path):
    table, issues = read_tsv(write(tmp_path, b"a\tb\n\xff\xfe\t1\n"))
    assert table is None
    assert "UTF-8" in issues[0].message


def test_missing_file_is_a_usage_error(tmp_path):
    with pytest.raises(FileNotFoundError):
        read_tsv(tmp_path / "absent.tsv")


def test_digest_is_the_sha256_of_the_bytes(tmp_path):
    data = b"a\tb\n1\t2\n"
    table, _ = read_tsv(write(tmp_path, data))
    assert table.sha256 == hashlib.sha256(data).hexdigest()
    assert table.file == "t.tsv"


cell_text = (
    st.text(alphabet=st.characters(blacklist_categories=("Cc", "Cs", "Zl", "Zp"), blacklist_characters='\t"\\'), min_size=1, max_size=12)
    .map(str.strip)
    .filter(bool)
)


@given(st.lists(st.lists(cell_text, min_size=3, max_size=3), min_size=1, max_size=8))
@SETTINGS
def test_round_trip_of_generated_tables(tmp_path_factory, rows):
    path = tmp_path_factory.mktemp("rt") / "g.tsv"
    path.write_text("\n".join("\t".join(r) for r in [["c1", "c2", "c3"]] + rows) + "\n", encoding="utf-8")
    table, issues = read_tsv(path)
    assert issues == []
    assert [list(cells) for _, cells in table.rows] == rows
    assert [n for n, _ in table.rows] == list(range(2, 2 + len(rows)))
