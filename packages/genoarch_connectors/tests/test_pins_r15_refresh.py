"""R15 pin for the default length of a refresh diff (row PIN15-connectors-025).

`DIFF_LIMIT` is how many difference lines the refresh script prints when the caller gives no limit; the docstring of `diff_json` says at most `limit` lines
then a count of the rest. The old suite always passes its own limit, so the default was never used. No source states the number 40; the tests pin the current
value through both diff paths (JSON and text), with synthetic bodies built here. A change is an owner decision, not a bug. Nothing reads a file or the network.
"""

from __future__ import annotations

from genoarch_connectors import refresh
from genoarch_connectors.refresh import diff_bodies, diff_json


def _keys(count: int) -> dict[str, int]:
    return {f"k{n:03d}": 1 for n in range(count)}


def test_a_json_diff_without_a_limit_shows_40_lines_and_counts_the_rest() -> None:
    """Forty added keys print as forty lines; the forty-first turns into a count of the rest."""
    assert refresh.DIFF_LIMIT == 40
    forty = diff_json({}, _keys(40))
    assert len(forty) == 40 and not any(line.startswith("...") for line in forty)
    more = diff_json({}, _keys(45))
    assert len(more) == 41 and more[:40] == diff_json({}, _keys(40)) and more[-1] == "... 5 more differences"


def test_a_text_diff_without_a_limit_shows_40_lines_and_counts_the_rest() -> None:
    """Two bodies that are not JSON are compared as text; the same default decides how many lines are kept, and the count names what was cut."""
    old = "\n".join(f"line {n}" for n in range(60)).encode()
    new = "\n".join(f"LINE {n}" for n in range(60)).encode()
    full = diff_bodies(old, new, limit=10_000)
    cut = diff_bodies(old, new)
    assert len(cut) == 41 and cut[:40] == full[:40] and cut[-1] == f"... {len(full) - 40} more lines"


def test_a_json_body_diff_without_a_limit_uses_the_same_default() -> None:
    """Bodies that parse as JSON go through `diff_json`, so the default is the same 40 lines and a count."""
    old, new = b"{}", ("{" + ",".join(f'"k{n:03d}":1' for n in range(45)) + "}").encode()
    lines = diff_bodies(old, new)
    assert len(lines) == 41 and lines[-1] == "... 5 more differences"
