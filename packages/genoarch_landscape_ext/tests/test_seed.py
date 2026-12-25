"""B6: treatable seed ingest, second-person check, held-out comparison and the policy of D-S21-5 (SYNTHETIC; the real tables were not read, UNVERIFIED)."""

import json

import pytest
from genoarch_landscape_ext import seed
from genoarch_landscape_ext.defaults import Settings
from genoarch_landscape_ext.orphadata import FormatError
from genoarch_landscape_ext.seed import completeness, held_out_comparison, parse_seed, second_person_check, to_replay_seed

from .helpers import r12_fixture, raw

BODY = raw("treatable_seed.synthetic.tsv")


def test_the_example_seed_parses_and_gives_the_r12_seed_block():
    rows = parse_seed(BODY)
    assert [r.orpha_id for r in rows] == ["SYNTH:ORPHA_1001", "SYNTH:ORPHA_9001"]
    assert to_replay_seed(rows) == r12_fixture()["seed"]


def test_the_evidence_level_is_kept_verbatim_and_the_therapy_text_is_not_passed_on():
    replay = to_replay_seed(parse_seed(BODY))
    assert [r["source_level"] for r in replay["rows"]] == ["SYNTH-2", "SYNTH-1"]
    assert "supplement" not in json.dumps(replay) and "diet" not in json.dumps(replay)


SEED_BAD = {
    "columns_changed": lambda b: b.replace(b"therapy", b"remedy", 1),
    "bad_row": lambda b: b + b"X\tSYNTH:ORPHA_5\tname\t\tlevel\t2\n",
    "bad_source_table": lambda b: b.replace(b"\t3\n", b"\t4\n"),
    "duplicate": lambda b: b + b"SYNTH:TID_ROW_09\tSYNTH:ORPHA_1001\tn\tt\tl\t2\n",
    "bad_identifier": lambda b: b.replace(b"SYNTH:ORPHA_9001", b"unknown-id"),
    "not_utf8": lambda b: b + b"\xff",
    "no_rows": lambda b: b.split(b"\n")[0] + b"\n",
}


@pytest.mark.parametrize("code", sorted(SEED_BAD))
def test_a_bad_table_is_refused_with_a_closed_code(code):
    with pytest.raises(FormatError) as err:
        parse_seed(SEED_BAD[code](BODY))
    assert err.value.code == code


def test_a_duplicate_row_id_is_refused():
    with pytest.raises(FormatError, match="duplicate"):
        parse_seed(BODY + b"SYNTH:TID_ROW_07\tSYNTH:ORPHA_5\tn\tt\tl\t2\n")


def test_two_equal_keyings_agree():
    check = second_person_check(parse_seed(BODY), parse_seed(BODY))
    assert check.agree and check.differences == () and check.only_first == check.only_second == ()


def test_differences_name_the_field_and_never_copy_the_values():
    other = BODY.replace(b"SYNTH-2", b"TYPO-LEVEL-9")
    check = second_person_check(parse_seed(BODY), parse_seed(other))
    assert not check.agree and check.differences == (("SYNTH:ORPHA_1001", "evidence_level"),)
    assert "TYPO" not in repr(check)


def test_a_row_that_only_one_person_keyed_is_listed():
    short = BODY.split(b"\n")
    one_row = b"\n".join(short[:2]) + b"\n"
    check = second_person_check(parse_seed(BODY), parse_seed(one_row))
    assert not check.agree and check.only_first == ("SYNTH:ORPHA_9001",)
    assert second_person_check(parse_seed(one_row), parse_seed(BODY)).only_second == ("SYNTH:ORPHA_9001",)


def test_held_out_comparison_reports_a_rate_and_judges_nothing():
    got = held_out_comparison(["a", "b", "c"], ["b", "c", "d", "e"])
    assert (got.n_seed, got.n_held_out, got.in_both, got.held_out_not_in_seed, got.share_of_held_out_in_seed) == (3, 4, ("b", "c"), ("d", "e"), 0.5)
    assert held_out_comparison(["a"], []).share_of_held_out_in_seed is None


def test_completeness_compares_with_the_size_the_spec_reports():
    assert completeness(parse_seed(BODY)) == {"n": 2, "spec_n": 116, "complete": False}


def test_policy_default_is_a_static_dated_table_and_another_value_changes_the_output():
    rows = parse_seed(BODY)
    assert to_replay_seed(rows, Settings())["literature_end"] == "2021-01"
    assert to_replay_seed(rows, Settings().with_values(seed_policy="drop_seed")) is None
    with pytest.raises(NotImplementedError):
        to_replay_seed(rows, Settings().with_values(seed_policy="maintained_feed"))


def test_the_leakage_guard_date_is_the_spec_one():
    assert seed.leakage_guard_date() == "2021-02-01"
