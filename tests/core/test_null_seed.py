"""F03: the open-world permutation seed comes from the present terms only.

Before, the seed text also held the absent terms, so marking a phenotype Absent changed the random patients and therefore p, although the
fitted absent weight is 0 and the ranking does not move. Now two inputs with the same present terms give the same random patients, the same
p and the same null statistics when the absent weight is 0. With an absent weight above 0 the absent terms do change the scores, and so p.
"""
from __future__ import annotations

import pytest

PRESENT = ["HP:0001166", "HP:0001083"]  # synthetic mini fixture
ABSENT_SETS = [["HP:0001250"], ["HP:0001250", "HP:0000545"], ["HP:0002373"]]

# UX01 probe SYN-4: three behavioural terms, with and without two absent terms (synthetic set, real index, default settings, 100 random patients).
SYN4 = ["HP:0000717", "HP:0000750", "HP:0007018"]
SYN4_ABSENT = ["HP:0001250", "HP:0000252"]
# Reference values recorded from the engine before this change (commit 123d2cb), inputs without absent terms. They must not move.
SYN2 = ["HP:0008905", "HP:0000256", "HP:0004322", "HP:0004060", "HP:0002007"]
BASELINE = {
    "SYN-2": {"present": SYN2, "p": 4 / 101, "z_max": 5.964290400542835, "null_z_max_mean": 4.152551975896613},
    "SYN-4": {"present": SYN4, "p": 3 / 101, "z_max": 5.304559821138054, "null_z_max_mean": 3.6396495058654974},
}


# The mini fixture has very few terms per information-content bin, so its random patients hardly depend on the seed: the first test below passes with
# the old seed too. The two tests on the real index are the ones that fail when absent terms are part of the seed.
def test_same_present_terms_and_different_absent_terms_give_the_same_open_world_block(mini_engine):
    base = mini_engine.analyze(PRESENT, [], beta=0.0, null_samples=100)
    base_open_world = base["uncertainty"]["open_world"]
    for absent in ABSENT_SETS:
        res = mini_engine.analyze(PRESENT, absent, beta=0.0, null_samples=100)
        assert res["query"]["absent_used"], absent  # the absent terms were accepted, so they were available to change the seed
        assert res["uncertainty"]["open_world"] == base_open_world  # p, z_max and the mean of the null maxima: the same random patients
        assert [d["score"] for d in res["diseases"]] == [d["score"] for d in base["diseases"]]  # and the ranking does not move


def test_different_present_terms_still_give_different_random_patients(mini_engine):
    one = mini_engine.analyze(PRESENT, [], beta=0.0, null_samples=100)["uncertainty"]["open_world"]
    other = mini_engine.analyze(["HP:0001166", "HP:0000545"], [], beta=0.0, null_samples=100)["uncertainty"]["open_world"]
    assert one["null_z_max_mean"] != other["null_z_max_mean"]


def test_absent_terms_still_change_the_scores_when_the_absent_weight_is_above_zero(mini_engine):
    plain = mini_engine.analyze(PRESENT, [], beta=1.0, null_samples=100)
    with_absent = mini_engine.analyze(PRESENT, ["HP:0001250"], beta=1.0, null_samples=100)
    assert [d["score"] for d in plain["diseases"]] != [d["score"] for d in with_absent["diseases"]]


def test_inputs_without_absent_terms_keep_the_values_they_had_before_the_change(real_engine):
    for name, ref in BASELINE.items():
        ow = real_engine.analyze(ref["present"], [], null_samples=100)["uncertainty"]["open_world"]
        assert ow["p_value"] == ref["p"], name
        assert ow["z_max"] == pytest.approx(ref["z_max"], rel=1e-12), name
        assert ow["null_z_max_mean"] == pytest.approx(ref["null_z_max_mean"], rel=1e-12), name


def test_ux01_probe_syn4_gives_the_same_p_with_and_without_its_absent_terms(real_engine):
    # UX01 saw p 0.030 become 0.020 with two absent terms while the gene list stayed identical.
    base = real_engine.analyze(SYN4, [], null_samples=100)
    absent = real_engine.analyze(SYN4, SYN4_ABSENT, null_samples=100)
    assert absent["settings"]["beta"] == 0.0 and absent["query"]["absent_used"]
    assert absent["uncertainty"]["open_world"] == base["uncertainty"]["open_world"]
    assert absent["uncertainty"]["open_world"]["p_value"] == 3 / 101
    assert [g["symbol"] for g in absent["genes"]] == [g["symbol"] for g in base["genes"]]
