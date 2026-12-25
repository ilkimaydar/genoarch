"""VER23-012: the table is complete only at exactly the 116 rows the spec reports; 115 and 117 rows are both reported as not complete.

The 115-row half is the spec's number read as a floor. The 117-row half is a PICK, not a spec rule: no document says whether a longer table counts as
complete (UNVERIFIED; the open question is tracker row FIX06-T12). If an owner decides that a longer table is complete, change `==` to `>=` in `completeness`
and flip the 117-row assertion below together with the README row and the docstring (VER27-012).
"""

from pathlib import Path

from genoarch_landscape_ext.seed import SPEC_SEED_SIZE, completeness, parse_seed

from .test_seed import BODY

README = (Path(__file__).resolve().parent.parent / "README.md").read_text(encoding="utf-8")


def rows_of(n):
    base = parse_seed(BODY)
    return [base[i % len(base)] for i in range(n)]


def test_116_rows_are_complete_and_115_and_117_are_not():
    assert SPEC_SEED_SIZE == 116
    assert completeness(rows_of(116)) == {"n": 116, "spec_n": 116, "complete": True}
    assert completeness(rows_of(115)) == {"n": 115, "spec_n": 116, "complete": False}
    assert completeness(rows_of(117)) == {"n": 117, "spec_n": 116, "complete": False}
    assert completeness([]) == {"n": 0, "spec_n": 116, "complete": False}
    # The next line pins today's reading of a table that is longer than the spec's size. It is a pick (FIX06-T12), not a rule that a document states.
    assert completeness(rows_of(200))["complete"] is False


def test_the_117_row_reading_is_stated_as_a_pick_in_the_docstring_and_the_readme():
    assert "not a spec rule" in completeness.__doc__ and "UNVERIFIED" in completeness.__doc__
    assert "a table longer than 116 rows is reported as not complete" in README and "no document decides" in README
