"""VER15-21: the six replay outcome words of SX2 and the six verdict values of `genoarch_dag` are tied by one table, and the table is pinned in both directions.

The package reports `identical`, `within_tolerance`, `stored_output_reread`, `differs`, `cannot_replay` and `not_comparable_input_differs`; the checker in
`genoarch_dag` says `identical`, `within_tolerance`, `stored_output_reread`, `mismatch`, `replay_impossible` and `not_replayed`. The mapping of `not_replayed`
to `cannot_replay` is not stated by a line of the specification (UNVERIFIED, SX2 lists no word for a stage that produced no output), so it is pinned here as
the package's own reading: a change of that reading must change this test.
"""
from genoarch_dag import Verdict
from genoarch_replay.replay import _VERDICT_TO_OUTCOME, OUTCOMES

EXPECTED = {
    "identical": "identical",
    "within_tolerance": "within_tolerance",
    "stored_output_reread": "stored_output_reread",
    "mismatch": "differs",
    "replay_impossible": "cannot_replay",
    "not_replayed": "cannot_replay",
}
FROM_INPUT_ORIGIN_ONLY = "not_comparable_input_differs"  # set by the record's hash scheme or a substitute input, never by a checker verdict


def test_every_dag_verdict_has_exactly_one_outcome_word_and_the_table_is_the_expected_one():
    assert set(_VERDICT_TO_OUTCOME) == set(Verdict)  # total: a seventh verdict in the checker fails here before it fails a replay with a KeyError
    assert {verdict.value: outcome for verdict, outcome in _VERDICT_TO_OUTCOME.items()} == EXPECTED


def test_the_other_direction_every_outcome_word_but_one_comes_from_a_verdict_and_two_verdicts_share_cannot_replay():
    assert set(_VERDICT_TO_OUTCOME.values()) == set(OUTCOMES) - {FROM_INPUT_ORIGIN_ONLY}
    sources = {}
    for verdict, outcome in _VERDICT_TO_OUTCOME.items():
        sources.setdefault(outcome, set()).add(verdict.value)
    assert sources["cannot_replay"] == {"replay_impossible", "not_replayed"}
    assert all(len(found) == 1 for word, found in sources.items() if word != "cannot_replay")


def test_the_word_that_no_verdict_produces_is_in_the_outcome_list_and_is_not_a_verdict_value():
    assert FROM_INPUT_ORIGIN_ONLY in OUTCOMES
    assert FROM_INPUT_ORIGIN_ONLY not in {verdict.value for verdict in Verdict}
    assert len(OUTCOMES) == len(set(OUTCOMES)) == 6
