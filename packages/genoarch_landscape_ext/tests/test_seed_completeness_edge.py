"""VER23-012: the table is complete only at exactly the 116 rows the spec reports; 115 and 117 rows are both reported as not complete."""

from genoarch_landscape_ext.seed import SPEC_SEED_SIZE, completeness, parse_seed

from .test_seed import BODY


def rows_of(n):
    base = parse_seed(BODY)
    return [base[i % len(base)] for i in range(n)]


def test_116_rows_are_complete_and_115_and_117_are_not():
    assert SPEC_SEED_SIZE == 116
    assert completeness(rows_of(116)) == {"n": 116, "spec_n": 116, "complete": True}
    assert completeness(rows_of(115)) == {"n": 115, "spec_n": 116, "complete": False}
    assert completeness(rows_of(117)) == {"n": 117, "spec_n": 116, "complete": False}
    assert completeness([]) == {"n": 0, "spec_n": 116, "complete": False}
