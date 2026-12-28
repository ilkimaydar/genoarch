"""The kind A generator (B3, offline part) and the overlap check (B4, offline part)."""

from __future__ import annotations

import json

import pytest
from genoarch_training import IndexProfiles, PolicyError, build_envelope, check_overlap, jaccard, lint_envelope, load_index, load_policy, sample_case
from genoarch_training.generator import check_source_allowed

from ._helpers import DEMO_DIR, INDEX_FILE, ToySource

POLICY = load_policy()


def test_the_same_seed_gives_the_same_draw_and_other_seeds_differ():
    src = ToySource()
    first = sample_case(src, "ORPHA:SYN-A", 7, POLICY)
    assert first == sample_case(src, "ORPHA:SYN-A", 7, POLICY)
    distinct = {tuple(sample_case(src, "ORPHA:SYN-A", s, POLICY)["present_ids"]) for s in range(10)}
    assert len(distinct) >= 5


def test_a_draw_has_seven_terms_one_distractor_and_one_excluded_term():
    for seed in range(20):
        drawn = sample_case(ToySource(), "ORPHA:SYN-A", seed, POLICY)
        assert len(drawn["present"]) == 7 and len(drawn["distractors"]) == 1 and len(drawn["absent"]) == 1
        assert len(drawn["present_ids"]) == 8
        assert not {t.id for t in drawn["absent"]} & set(drawn["present_ids"])
        assert drawn["distractor_source"] in ("ORPHA:SYN-B", "ORPHA:SYN-C")


@pytest.mark.parametrize("disease,fragment", [("OMIM:SYN-D", "blocked"), ("ORPHA:SYN-E", "below the minimum"), ("ORPHA:NOPE", "unknown disease")])
def test_the_generator_refuses_blocked_small_and_unknown_profiles(disease, fragment):
    with pytest.raises(PolicyError, match=fragment):
        sample_case(ToySource(), disease, 1, POLICY)


def test_a_prefix_that_is_not_allowed_is_refused():
    src = ToySource()
    profile = src.profile("ORPHA:SYN-A")
    other = type(profile)("GENE:X", profile.label, profile.terms)
    with pytest.raises(PolicyError, match="not allowed"):
        check_source_allowed(other, POLICY)


def test_a_built_envelope_lints_clean_and_is_labelled_synthetic():
    env = build_envelope(ToySource(), "ORPHA:SYN-A", 3, 9, POLICY, corpus={})
    assert lint_envelope(env, POLICY) == []
    assert env["_label"].startswith("SYNTHETIC") and env["case_id"] == "SYNTH-0009" and env["generator"]["human_review"] == {"status": "none"}
    assert env["overlap_check"]["passed"] is True and env["accuracy_claims_allowed"] is False


def test_overlap_check_rejects_a_near_copy_and_accepts_an_unrelated_case():
    ids = [f"HP:99{i:05d}" for i in range(8)]
    near = {"FIX-NEAR": ids[:-1]}  # one term removed: Jaccard 7/8 = 0.875
    far = {"FIX-FAR": [f"HP:98{i:05d}" for i in range(8)]}
    assert check_overlap(ids, near, 0.8) == {"max_jaccard": 0.875, "nearest": "FIX-NEAR", "passed": False}
    assert check_overlap(ids, far, 0.8) == {"max_jaccard": 0.0, "nearest": None, "passed": True}
    assert check_overlap(ids, {}, 0.8)["passed"] is True
    assert check_overlap(ids, {"SELF": ids}, 0.8, own_id="SELF")["passed"] is True  # a case is not compared with itself


def test_overlap_threshold_boundary_rejects_a_value_equal_to_the_threshold():
    ids = [f"HP:99{i:05d}" for i in range(10)]
    eighty = {"X": ids[:8]}  # Jaccard 8/10 = 0.8 exactly
    assert check_overlap(ids, eighty, 0.8)["passed"] is False
    assert check_overlap(ids, eighty, 0.81)["passed"] is True


def test_a_near_copy_in_the_corpus_makes_the_envelope_fail_the_lint():
    first = build_envelope(ToySource(), "ORPHA:SYN-A", 3, 1, POLICY, corpus={})
    near = {"SYNTH-0007": first["case_spec"]["present_phenotypes"][:-1]}
    again = build_envelope(ToySource(), "ORPHA:SYN-A", 3, 2, POLICY, corpus=near)
    assert again["overlap_check"]["passed"] is False and any(p.rule == "DC-10" for p in lint_envelope(again, POLICY))


def test_jaccard_edges():
    assert jaccard([], []) == 0.0 and jaccard(["a"], ["a"]) == 1.0 and jaccard(["a"], ["b"]) == 0.0


@pytest.mark.skipif(not INDEX_FILE.is_file(), reason="web/data/index.json.gz is not built in this checkout")
def test_the_shipped_demo_case_is_regenerated_from_its_seed_with_the_repository_index():
    shipped = json.loads((DEMO_DIR / "demo_case_SYNTH-0001.synthetic.json").read_text(encoding="utf-8"))
    review = shipped["generator"]["human_review"]
    source = IndexProfiles(load_index(INDEX_FILE))
    env = build_envelope(
        source,
        shipped["known_answer"]["disease"]["id"],
        shipped["generator"]["seed"],
        1,
        corpus={},
        review=review,
        tool=(shipped["generator"]["tool"], shipped["generator"]["tool_version"]),
    )
    assert env == shipped
    assert json.dumps(env, indent=2, ensure_ascii=False) + "\n" == (DEMO_DIR / "demo_case_SYNTH-0001.synthetic.json").read_text(encoding="utf-8")


# V17-IMP49-009: the test above pins SYNTH-0001 only. The two generated cases are pinned here from the seed and the disease their own files record. A case's
# overlap corpus is the cases built before it: SYNTH-0003 needs both earlier cases (with an empty corpus only its overlap_check differs), the first two were
# built with none.
EARLIER_CASES = {"SYNTH-0001": [], "SYNTH-0002": [], "SYNTH-0003": ["SYNTH-0001", "SYNTH-0002"]}


def _shipped_case(case_id):
    return json.loads((DEMO_DIR / f"demo_case_{case_id}.synthetic.json").read_text(encoding="utf-8"))


@pytest.mark.skipif(not INDEX_FILE.is_file(), reason="web/data/index.json.gz is not built in this checkout")
@pytest.mark.parametrize("case_id", sorted(EARLIER_CASES))
def test_every_shipped_demo_case_is_regenerated_from_its_recorded_seed_and_corpus(case_id):
    shipped = _shipped_case(case_id)
    record = shipped["generator"]
    corpus = {earlier: _shipped_case(earlier)["case_spec"]["present_phenotypes"] for earlier in EARLIER_CASES[case_id]}
    options = {}
    if case_id == "SYNTH-0001":  # drawn by the prototype: its record names that tool, so the tool is passed
        options["tool"] = (record["tool"], record["tool_version"])
    else:  # drawn by this package: the default tool name and version are part of what the file pins
        assert record["tool"] == "genoarch_training.generator"
    env = build_envelope(
        IndexProfiles(load_index(INDEX_FILE)),
        shipped["known_answer"]["disease"]["id"],
        record["seed"],
        int(case_id[-4:]),
        corpus=corpus,
        review=record["human_review"],
        **options,
    )
    assert env == shipped
    assert json.dumps(env, indent=2, ensure_ascii=False) + "\n" == (DEMO_DIR / f"demo_case_{case_id}.synthetic.json").read_text(encoding="utf-8")
