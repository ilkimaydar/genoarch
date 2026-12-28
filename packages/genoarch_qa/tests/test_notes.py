"""The numbers-moved generator: sentences, causes, ordering, byte stability."""
from __future__ import annotations

import random

import pytest
from genoarch_qa import notes
from genoarch_qa.models import GoldenManifest
from genoarch_qa.notes import NumbersRegister

from . import _helpers as h


def case(case_id, fields):
    return h.case(case_id=case_id, expected={"fields": fields})


def old_manifest():
    return GoldenManifest.model_validate(h.manifest([
        case("SYN-014", [{"path": "genes[0:3]", "rule": "rank_set", "value": ["G1", "G2", "G3"]}]),
        case("SYN-021", [{"path": "diseases[0]", "rule": "exact", "value": "D4"}]),
        case("SYN-030", [{"path": "share", "rule": "abs_tol", "value": 0.49, "abs_tol": 0.001}]),
        case("SYN-040", [{"path": "same", "rule": "exact", "value": 1}])]))


def new_manifest():
    return GoldenManifest.model_validate(h.manifest([
        case("SYN-014", [{"path": "genes[0:3]", "rule": "rank_set", "value": ["G1", "G3", "G2"]}]),
        case("SYN-021", [{"path": "diseases[0]", "rule": "exact", "value": "D7"}]),
        case("SYN-030", [{"path": "share", "rule": "abs_tol", "value": 0.47, "abs_tol": 0.001}]),
        case("SYN-040", [{"path": "same", "rule": "exact", "value": 1}])]))


def register(order=None):
    entries = [
        {"number_id": "N-GENES", "description": "Ranking of genes for reference case SYN-014", "case_id": "SYN-014", "path": "genes[0:3]",
        "quoted_in": ["README"],
         "as_of_label": "latest release"},
        {"number_id": "N-DISEASE", "description": "Top disease for reference case SYN-021", "case_id": "SYN-021", "path": "diseases[0]", "quoted_in": ["notes"],
         "as_of_label": "latest release"},
        {"number_id": "N-SHARE", "description": "Share of cases passing the gate", "case_id": "SYN-030", "path": "share", "quoted_in": ["paper"],
         "as_of_label": "ontology A"},
        {"number_id": "N-SAME", "description": "A number that did not move", "case_id": "SYN-040", "path": "same", "quoted_in": ["README"],
        "as_of_label": "latest release"}]
    if order:
        entries = [entries[i] for i in order]
    return NumbersRegister.model_validate({"label": "SYNTHETIC register", "entries": entries})


CAUSES = {"SYN-014": "data pin", "SYN-021": "data pin", "SYN-030": "code"}


def test_only_moved_numbers_are_listed_in_sorted_order():
    moved = notes.moved_numbers(old_manifest(), new_manifest(), register(), CAUSES)
    assert [m.number_id for m in moved] == ["N-GENES", "N-SHARE", "N-DISEASE"]  # sorted by description


def test_the_rank_set_change_may_still_be_quoted():
    moved = {m.number_id: m for m in notes.moved_numbers(old_manifest(), new_manifest(), register(), CAUSES)}
    assert moved["N-GENES"].may_quote_old.startswith("yes")
    assert moved["N-DISEASE"].may_quote_old == "only with its as-of label"
    assert moved["N-SHARE"].may_quote_old == "no"


def test_unknown_cause_defaults_to_unattributable_and_no_quote():
    moved = {m.number_id: m for m in notes.moved_numbers(old_manifest(), new_manifest(), register(), {})}
    assert moved["N-DISEASE"].cause == "unattributable" and moved["N-DISEASE"].may_quote_old == "no"


def test_a_cause_outside_the_list_is_refused():
    with pytest.raises(ValueError):
        notes.moved_numbers(old_manifest(), new_manifest(), register(), {"SYN-021": "weather"})


def test_the_section_text_is_exact():
    text = notes.render_numbers_moved(old_manifest(), new_manifest(), register(), CAUSES)
    assert text == (
        "## Numbers that moved\n\n"
        "- Ranking of genes for reference case SYN-014 moved from G1, G2, G3 to G1, G3, G2 (as-of label: latest release; cause: data pin); "
        "the old number may still be quoted because it is the same under rule rank_set.\n"
        "- Share of cases passing the gate moved from 0.49 to 0.47 (as-of label: ontology A; cause: code); the old number may not be quoted.\n"
        "- Top disease for reference case SYN-021 moved from D4 to D7 (as-of label: latest release; cause: data pin); "
        "the old number may be quoted only with its as-of label (latest release).\n")


def test_one_sentence_per_moved_number():
    text = notes.render_numbers_moved(old_manifest(), new_manifest(), register(), CAUSES)
    bullets = [line for line in text.splitlines() if line.startswith("- ")]
    assert len(bullets) == 3 and all(b.count(". ") == 0 and b.endswith(".") for b in bullets)


def test_nothing_moved_says_none():
    assert notes.render_numbers_moved(old_manifest(), old_manifest(), register()) == "## Numbers that moved\n\n- None.\n"


def test_output_does_not_depend_on_register_order():
    base = notes.render_numbers_moved(old_manifest(), new_manifest(), register(), CAUSES)
    for seed in range(5):
        order = list(range(4))
        random.Random(seed).shuffle(order)
        assert notes.render_numbers_moved(old_manifest(), new_manifest(), register(order), CAUSES) == base


def test_repeated_runs_are_byte_identical():
    runs = {notes.render_numbers_moved(old_manifest(), new_manifest(), register(), CAUSES).encode("utf-8") for _ in range(3)}
    assert len(runs) == 1


def test_register_gaps_lists_numbers_that_cannot_be_compared():
    gappy = NumbersRegister.model_validate({"label": "x", "entries": [{"number_id": "N-X", "description": "d", "case_id": "NO-SUCH", "path": "a",
    "quoted_in": ["r"],
                                                                      "as_of_label": "latest release"}]})
    assert notes.register_gaps(old_manifest(), new_manifest(), gappy) == ["N-X"]
    assert notes.register_gaps(old_manifest(), new_manifest(), register()) == []
    assert notes.moved_numbers(old_manifest(), new_manifest(), gappy) == []


@pytest.mark.parametrize(("value", "text"), [("D4", "D4"), (0.49, "0.49"), (1.0, "1"), (3, "3"), (True, "true"), (None, "null"), (["a", 1, 0.5], "a, 1, 0.5"),
                                             ({"b": 1, "a": 2}, '{"a":2,"b":1}')])
def test_render_value(value, text):
    assert notes.render_value(value) == text


def test_notes_measurement():
    assert notes.notes_measurement(None).status == "NOT_RUN"
    section = notes.render_numbers_moved(old_manifest(), new_manifest(), register(), CAUSES)
    m = notes.notes_measurement(section, {"p": "1"})
    assert (m.criterion_id, m.status, m.measured, m.pins) == ("SL10-NOTES", "PASS", "3 moved number(s) written", {"p": "1"})
    assert notes.notes_measurement("## Numbers that moved\n\n- None.\n").measured == "0 moved number(s) written"
