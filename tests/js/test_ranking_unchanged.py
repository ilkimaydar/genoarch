"""IMP10 changes how the page reads input and what it exports. It must not change one number or one rank.

tests/fixtures/ranking_before_imp10.json (synthetic mini fixture, eleven SYNTHETIC patients) and ranking_before_imp10_real.json (the committed
index, the three page examples and two more) hold the result of Engine.analyze as computed by web/js/engine.js of commit ecc0ac2, before this work:
the sha256 and byte length of JSON.stringify(result), the key list, and the top of both rankings with full-precision numbers. The tests recompute
them with the current engine and compare. The hash covers the whole result, so one changed digit anywhere (a score, a posterior, a p-value, a
next-phenotype gain, an evidence row) fails it, and the summary says where.

The page-level fields (format, schema_version, provenance, input) are added around the engine result by app.js, never inside Engine.analyze, so the
Python and JavaScript engines stay comparable key by key (scripts/parity_check.py).
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = ROOT / "tests" / "fixtures"
PAGE_KEYS = {"format", "schema_version", "provenance", "input", "data_notice"}


def recompute(pure, golden: dict, real: bool) -> dict:
    return pure("ranking_snapshot", real=real, patients=golden["patients"])


def compare(golden: dict, now: dict) -> None:
    assert sorted(now) == sorted(golden["expected"])
    for name, before in golden["expected"].items():
        after = now[name]
        # the readable parts first, so that a failure says what moved
        assert after["diseases"] == before["diseases"], f"{name}: disease ranking or scores changed"
        assert after["genes"] == before["genes"], f"{name}: gene ranking or probabilities changed"
        assert after["open_world"] == before["open_world"], f"{name}: open-world p or z changed"
        assert after["status"] == before["status"], f"{name}: status changed"
        assert after["keys"] == before["keys"], f"{name}: the keys of the engine result changed"
        # then the whole result, byte for byte
        assert (after["bytes"], after["sha256"]) == (before["bytes"], before["sha256"]), f"{name}: the engine result is not byte-identical"


def test_ranking_on_the_mini_fixture_is_byte_identical_to_the_one_before_imp10(pure):
    golden = json.loads((FIXTURES / "ranking_before_imp10.json").read_text())
    assert len(golden["patients"]) == 11
    compare(golden, recompute(pure, golden, real=False))


def test_ranking_on_the_committed_index_is_byte_identical_to_the_one_before_imp10(pure):
    index = ROOT / "web" / "data" / "index.json.gz"
    if not index.exists():
        pytest.skip("web/data/index.json.gz is not present")
    golden = json.loads((FIXTURES / "ranking_before_imp10_real.json").read_text())
    assert len(golden["patients"]) == 5
    compare(golden, recompute(pure, golden, real=True))


def test_the_engine_result_carries_no_page_level_key(pure):
    """The provenance block, the schema version and the input block are put around the result by the page. Engine.analyze, which the Python engine
    mirrors key by key, returns none of them."""
    golden = json.loads((FIXTURES / "ranking_before_imp10.json").read_text())
    now = recompute(pure, golden, real=False)
    for name, snap in now.items():
        assert not PAGE_KEYS & set(snap["keys"]), name
