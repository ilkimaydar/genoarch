"""SX2-10: the item diff between two runs (acceptance tests C13 to C15)."""
from __future__ import annotations

import hashlib
import json

import pytest
from genoarch_replay import ItemInvalid, build_diff, diff_inputs, diff_items, inputs_of, item_hash, item_key, pins_of
from genoarch_replay.diff import CHANGES, counts
from genoarch_replay.synthetic import run_synthetic, synthetic_asof_items, synthetic_pins

from ._helpers import load_json

REFERENCE = load_json("f6c_replay_and_diff.synthetic.json")


def test_c13_two_dates_differ_in_exactly_the_planted_items():
    old, new, planted = synthetic_asof_items()
    report = build_diff(old, new)
    assert counts(report) == {"added": 2, "removed": 1, "changed": 1, "unchanged": 8} == {k: planted[k] for k in ("added", "removed", "changed", "unchanged")}
    assert [c["change"] for c in report.changes if c["change"] in CHANGES].count("changed") == 1
    assert {c["item_key"] for c in report.changes if c["change"] == "changed"} == {item_key(old[8])}  # the item whose status moved keeps its key
    changed = next(c for c in report.changes if c["change"] == "changed")
    assert changed["from_hash"] != changed["to_hash"] and None not in (changed["from_hash"], changed["to_hash"])


def test_c13_over_the_reference_items_the_changes_are_byte_equal_to_the_reference_model():
    old, new = REFERENCE["asof_items"]["2024-06-01"], REFERENCE["asof_items"]["2026-12-01"]
    result = diff_items(old, new)
    rows = [[c["change"], c["item_key"], c["from_hash"], c["to_hash"]] for c in result["changes"]]
    assert rows == REFERENCE["diff"]["changes_as_rows"] and result["unchanged_n"] == REFERENCE["diff"]["unchanged_n"] == 8
    planted = REFERENCE["planted"]
    by = {name: sorted(c["item_key"] for c in result["changes"] if c["change"] == name) for name in CHANGES}
    assert by == {"added": sorted(planted["added"]), "removed": sorted(planted["removed"]), "changed": sorted(planted["changed"])}
    assert [c["item_key"] for c in result["changes"]] == sorted(c["item_key"] for c in result["changes"])  # sorted by key


def test_c14_the_diff_is_order_independent_and_hashed():
    old, new, _ = synthetic_asof_items()
    base = build_diff(old, new, {"pins": {"a": "1", "b": "2"}}, {"pins": {"a": "1", "b": "3"}})
    shuffled = build_diff(old[5:] + old[:5], list(reversed(new)), {"pins": {"b": "2", "a": "1"}}, {"pins": {"b": "3", "a": "1"}})
    assert shuffled == base and shuffled.diff_hash == base.diff_hash and len(base.diff_hash) == 64
    assert build_diff(old, new).diff_hash != base.diff_hash  # the inputs are inside the hash
    assert build_diff(old, old).diff_hash != build_diff(old, new).diff_hash and build_diff(old, old).changes == ()


def test_c15_inputs_come_first_pins_then_case_hash_then_policy_hash():
    report = build_diff([], [], {"case_hash": "a", "policy_hash": "p1", "pins": {"synth_release_db": "v2024-04-26"}},
                        {"case_hash": "b", "policy_hash": "p2", "pins": {"synth_release_db": "v2026-11-30", "synth_extra": "v1"}})
    assert [i["kind"] for i in report.inputs] == ["pin", "pin", "case_hash", "policy_hash"]
    assert [i.get("resource") for i in report.inputs[:2]] == ["synth_extra", "synth_release_db"]
    assert report.inputs[1] == {"kind": "pin", "resource": "synth_release_db", "from": "v2024-04-26", "to": "v2026-11-30"}
    assert list(report.to_dict()) == ["inputs", "changes", "unchanged_n", "diff_hash"]  # inputs before items, as the type of SX2 section 2 reads
    reference_inputs = REFERENCE["inputs_first"]
    assert reference_inputs[0]["kind"] == "pin" and diff_inputs({"pins": {"synth_release_db": reference_inputs[0]["from"]}},
                                                              {"pins": {"synth_release_db": reference_inputs[0]["to"]}})[0]["resource"] == "synth_release_db"
    assert diff_inputs({"case_hash": "x", "policy_hash": "y", "pins": {"r": "1"}}, {"case_hash": "x", "policy_hash": "y", "pins": {"r": "1"}}) == []


def test_two_runs_of_the_same_record_family_differ_in_exactly_the_pin_that_moved():
    first = run_synthetic(pins=synthetic_pins(release="v2026-10-30")).record
    second = run_synthetic(pins=synthetic_pins(release="v2026-11-30")).record
    assert pins_of(first) == {"synth_release_db": "v2026-10-30", "synth_archive_old": "v2019-01-01"}
    assert inputs_of(first)["policy_hash"] == first["profile_hash"] and inputs_of(first)["case_hash"] == inputs_of(second)["case_hash"] is not None
    report = build_diff([], [], inputs_of(first), inputs_of(second))
    assert report.inputs == ({"kind": "pin", "resource": "synth_release_db", "from": "v2026-10-30", "to": "v2026-11-30"},)
    assert inputs_of(first, policy_hash="p9")["policy_hash"] == "p9"
    assert inputs_of({"request": {}, "resource_pins": []}) == {"case_hash": None, "policy_hash": None, "pins": {}}
    assert pins_of({"resource_pins": [{"resource": "r", "pin_kind": "latest"}]}) == {"r": "latest"}


def test_item_key_follows_sl08_and_ignores_what_a_rerun_changes():
    item = {"stage": "s", "subject": "g", "predicate": "p", "object": "o", "source": "src", "status": "asserted", "n": "1"}
    assert item_key(item) == hashlib.sha256(b"s|g|p|o|src").hexdigest()
    later = {**item, "status": "disputed", "n": "2", "label": "x"}
    assert item_key(later) == item_key(item) and item_hash(later) != item_hash(item)
    assert item_hash(item) == item_hash(dict(reversed(list(item.items())))) and item_hash(item) == hashlib.sha256(
        json.dumps(item, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")).hexdigest()


@pytest.mark.parametrize("bad", [
    {"stage": "s", "subject": "g", "predicate": "p", "object": "o"},                  # missing source
    {"stage": "s", "subject": "g|x", "predicate": "p", "object": "o", "source": "q"},  # the separator inside a field
    {"stage": "s", "subject": 7, "predicate": "p", "object": "o", "source": "q"},     # not text
])
def test_an_item_that_cannot_be_keyed_unambiguously_is_refused(bad):
    with pytest.raises(ItemInvalid):
        item_key(bad)
    with pytest.raises(ItemInvalid):
        diff_items([bad], [])


def test_two_items_with_one_key_in_one_list_are_refused_not_merged():
    item = {"stage": "s", "subject": "g", "predicate": "p", "object": "o", "source": "q"}
    with pytest.raises(ItemInvalid, match="share one item_key"):
        diff_items([item, {**item, "status": "x"}], [])


def test_the_unchanged_count_excludes_changed_items_and_counts_each_key_once():
    a = {"stage": "s", "subject": "g1", "predicate": "p", "object": "o", "source": "q", "v": "1"}
    b = {"stage": "s", "subject": "g2", "predicate": "p", "object": "o", "source": "q", "v": "1"}
    result = diff_items([a, b], [{**a, "v": "2"}, b])
    assert result["unchanged_n"] == 1 and [c["change"] for c in result["changes"]] == ["changed"]
    assert diff_items([], []) == {"changes": [], "unchanged_n": 0}
