"""The synthetic evaluation harness skeleton (S20 §8): what runs, what is NOT_RUN and why, and that a broken oracle is caught."""

import types

from genoarch_svcnv import S20Input, analyse, parse_sv_vcf
from genoarch_svcnv.harness import (
    FAIL,
    NOT_RUN,
    PASS,
    CheckResult,
    check_a1,
    check_a2,
    check_a3,
    check_a4,
    check_a7,
    check_a8,
    class_churn,
    exit_code,
    jitter_vcf,
    run_all,
    summary,
)

from ._helpers import bundle, oracle_module


def states(results):
    return {r.id: r.state for r in results}


def test_run_all_with_the_spec_oracle_has_no_failure_and_names_what_it_did_not_run():
    results = run_all(bundle(), oracle=oracle_module(), fuzz_lines=200)
    got = states(results)
    assert FAIL not in got.values() and exit_code(results) == 0
    assert got["A1a"] == got["A1b"] == got["A3"] == got["A4a"] == got["A4b"] == got["A7a"] == got["A8"] == PASS
    assert got["A1c"] == got["A2"] == got["A5"] == got["A6"] == NOT_RUN and got["A7b"] == "REPORTED"
    assert summary(results).startswith("SUMMARY pass=") and "fail=0" in summary(results)
    assert all(r.line().startswith(r.state + " " + r.id) for r in results)


def test_without_an_oracle_a1b_is_not_run_not_passed():
    got = states(check_a1(None))
    assert got == {"A1a": PASS, "A1b": NOT_RUN, "A1c": NOT_RUN}


def test_a_broken_oracle_fails_a1b():
    good = oracle_module()
    bad_tier = types.SimpleNamespace(LOSS_S2=good.LOSS_S2, GAIN_S2=good.GAIN_S2, score=good.score, tier=lambda h: "VUS" if h == 99 else good.tier(h))
    assert states(check_a1(bad_tier))["A1b"] == FAIL
    changed = dict(good.LOSS_S2)
    first = next(iter(changed))
    changed[first] = changed[first] + 1
    extra = {**good.LOSS_S2, "9Z": 5}
    assert states(check_a1(types.SimpleNamespace(LOSS_S2=extra, GAIN_S2=good.GAIN_S2, score=good.score, tier=good.tier)))["A1b"] == FAIL
    bad_table = types.SimpleNamespace(LOSS_S2=changed, GAIN_S2=good.GAIN_S2, score=good.score, tier=good.tier)
    assert states(check_a1(bad_table))["A1b"] == FAIL
    bad_score = types.SimpleNamespace(
        LOSS_S2=good.LOSS_S2,
        GAIN_S2=good.GAIN_S2,
        score=lambda kind, codes, n: {**good.score(kind, codes, n), "total": good.score(kind, codes, n)["total"] + 1},
        tier=good.tier,
    )
    assert states(check_a1(bad_score))["A1b"] == FAIL
    assert exit_code(check_a1(bad_tier)) == 1


def test_a2_needs_two_hundred_pairs_and_ninety_five_percent():
    assert check_a2().state == NOT_RUN and check_a2([(1, 1)] * 10).state == NOT_RUN
    assert check_a2([(1, 1)] * 200).state == PASS
    assert check_a2([(1, 1)] * 190 + [(1, 2)] * 10).state == PASS
    assert check_a2([(1, 1)] * 189 + [(1, 2)] * 11).state == FAIL


def test_a3_a4_a7_a8_run_on_the_example_and_are_deterministic():
    b = bundle()
    assert check_a3(b).state == PASS and check_a3(b).evidence == check_a3(b).evidence
    first, second = check_a4(seed=7, fuzz_lines=60), check_a4(seed=7, fuzz_lines=60)
    assert [r.evidence for r in first] == [r.evidence for r in second] and all(r.state == PASS for r in first)
    assert [r.state for r in check_a7(b)] == [PASS, "REPORTED"] and check_a8(b).state == PASS


def test_jitter_vcf_parses_and_sweeps_the_starts():
    parsed = parse_sv_vcf(jitter_vcf([1_999_000, 2_000_000, 2_001_000]), caller="j", roles={"proband": "PROBAND"})
    assert [c.pos for c in parsed.calls] == [1_999_000, 2_000_000, 2_001_000] and not parsed.drops
    assert {c.ci_pos for c in parsed.calls} == {(-2500, 2500)}


def test_class_churn_lists_only_changed_classes():
    b = bundle()
    out = analyse(b.inp, b.files, genes=b.genes, dosage=b.dosage)
    assert class_churn(out, out) == []
    later = analyse(S20Input.from_dict({**b.raw_input, "as_of": "2026-12-23"}), b.files, genes=b.genes, dosage=b.dosage)
    assert class_churn(out, later) == []
    first_event = out["events"][0]
    changed = {**out, "events": [{**first_event, "cnv": {**first_event["cnv"], "tier_rubric": "VUS"}}, *out["events"][1:]]}
    churn = class_churn(out, changed)
    assert len(churn) == 1 and churn[0]["event"] == first_event["id"]


def test_exit_code_and_summary_count_states():
    ok = CheckResult("X", "g", "i", PASS, "e")
    bad = CheckResult("Y", "g", "i", FAIL, "e")
    assert exit_code([ok]) == 0 and exit_code([ok, bad]) == 1 and summary([ok, bad]) == "SUMMARY pass=1 fail=1 not_run=0 reported=0"
