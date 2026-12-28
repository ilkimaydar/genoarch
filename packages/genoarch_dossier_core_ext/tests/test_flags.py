"""S15 task 4: one flag grammar (UNVERIFIED:<scope>:<reason>), the register built from it, and the adoption table (decision D-S15-1)."""

from __future__ import annotations

import pytest
from genoarch_dossier_core_ext import flags
from genoarch_dossier_core_ext.assumptions import DEFAULTS, Assumptions
from genoarch_translation.models import UnverifiedFlag
from pydantic import TypeAdapter, ValidationError

SAMPLES = [
    "UNVERIFIED:ctgov_api:endpoint names read from secondary sources",
    "UNVERIFIED:a:b",
    "UNVERIFIED:scope_1:reason (with parts), more.",
    "UNVERIFIED::reason",
    "UNVERIFIED:Scope:reason",
    "UNVERIFIED:scope:Reason with capital",
    "UNVERIFIED:scope:",
    "UNVERIFIED:scope:reason:extra",
    "unverified:scope:reason",
    "UNVERIFIED scope reason",
    "text UNVERIFIED:scope:reason",
    "UNVERIFIED:scope:reason\n",
    "UNVERIFIED:scope:50 mg a day",
]


@pytest.mark.parametrize("text", SAMPLES)
def test_the_grammar_agrees_with_the_one_the_blocks_use(text):
    adapter = TypeAdapter(UnverifiedFlag)
    try:
        adapter.validate_python(text)
        theirs = True
    except ValidationError:
        theirs = False
    assert (flags.parse_flag(text) is not None) == theirs


def test_format_round_trips_and_refuses_what_the_grammar_refuses():
    text = flags.format_flag("ctgov_terms", "modern terms page not read")
    assert text == "UNVERIFIED:ctgov_terms:modern terms page not read"
    parsed = flags.parse_flag(text)
    assert parsed is not None and (parsed.scope, parsed.reason) == ("ctgov_terms", "modern terms page not read")
    for scope, reason in [("Bad", "x"), ("", "x"), ("a b", "x"), ("a", ""), ("a", "Upper"), ("a", "colon: inside"), ("a", "line\nbreak")]:
        with pytest.raises(flags.FlagError):
            flags.format_flag(scope, reason)


def test_a_prose_mention_is_not_a_flag_and_is_never_rewritten():
    tree = {"a": "UNVERIFIED:scope:reason", "b": ["this one is UNVERIFIED until read"], "c": {"d": "nothing here"}}
    found = flags.collect(tree, "S04")
    assert [(m.pointer, m.grammar) for m in found] == [("/a", "flag"), ("/b/0", "prose")]
    assert found[1].scope is None and found[1].text == "this one is UNVERIFIED until read"
    assert flags.is_prose_mention("this one is UNVERIFIED until read") and not flags.is_prose_mention("UNVERIFIED:scope:reason")


def test_register_rows_are_numbered_in_stage_then_tree_order():
    trees = {"S06": {"x": "UNVERIFIED:s:r"}, "S04": {"y": "plain UNVERIFIED words", "z": "UNVERIFIED:t:u"}}
    rows = flags.build_register(trees)
    assert [r.unverified_id for r in rows] == ["U001", "U002", "U003"]
    assert [r.pointer for r in rows] == ["S04:/y", "S04:/z", "S06:/x"]
    assert [r.grammar for r in rows] == ["prose", "flag", "flag"]
    assert rows[0].scope is None


def test_adoption_table_marks_a_stage_with_prose_as_not_adopted():
    rows = flags.adoption_table({"S04": {"y": "UNVERIFIED words"}, "S06": {"x": "UNVERIFIED:s:r"}}, DEFAULTS)
    by_stage = {r["stage"]: r for r in rows}
    assert by_stage["S04"]["adopted"] is False and by_stage["S06"]["adopted"] is True
    assert by_stage["S06"]["flags"] == 1 and by_stage["S04"]["prose"] == 1


def test_prose_only_accepts_any_mention_and_the_default_does_not():
    mentions = flags.collect({"y": "UNVERIFIED words"}, "S04")
    assert flags.conforms(mentions, DEFAULTS) is False
    assert flags.conforms(mentions, Assumptions(flag_grammar="prose_only")) is True


def test_spec_adoption_counts_tokens_and_flags_in_text():
    rows = flags.spec_adoption({"S99": "one UNVERIFIED:a:b flag and two prose UNVERIFIED mentions UNVERIFIED"})
    assert rows == [{"spec": "S99", "flags": 1, "token_mentions": 3, "prose_mentions": 2}]


WALK_TREES = [
    {"a": [1, "two", None, {"b": [], "c": {}}, [[], [3]]], "d/e": {"f~g": ("kept", "as", "a", "leaf")}, "0": [True, 1.5], "": {"": []}},
    {},
    [],
    "text",
    7,
    None,
    [[]],
    {"k": {"k": {"k": 1}}},
]


@pytest.mark.parametrize("tree", WALK_TREES)
def test_the_tree_walk_here_gives_what_the_two_copies_in_genoarch_translation_give(tree):
    # VER23-015: the same eight-line helper is copied here, in translation ledger.py and in translation checks.py; this pins that the copies agree.
    from genoarch_translation import checks, ledger

    here = list(flags._walk(tree))
    assert here == list(ledger._walk(tree)) == list(checks._walk(tree))
    assert here[0] == ("", tree)


def test_the_tree_walk_gives_parents_first_in_input_order_with_unescaped_pointers():
    assert [p for p, _ in flags._walk({"b": [10, {"c": 1}], "a": 2})] == ["", "/b", "/b/0", "/b/1", "/b/1/c", "/a"]
    assert [p for p, _ in flags._walk({"x/y": {"~": 1}})] == ["", "/x/y", "/x/y/~"]
