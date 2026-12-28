"""Step 1 end to end on the mini fixture: the blocks, the stop rules of S01 section 7, determinism and parity with the engine."""
import json
from datetime import date

import pytest
from ext_helpers import INTELLECT, MYOPIA, ONSET, REGISTRY, SEIZURE, flat_calibration, make_input
from genoarch_phenotyping import Gate
from genoarch_phenotyping_ext import AsOfViolationError, S01Output, build_s1c, file_sha256, run_step1
from genoarch_schema import canonical_json

TEXT = "The child has seizures and intellectual disability. No myopia."


@pytest.fixture()
def run_case(mini_engine, mini_index_path, mini_proposer, mini_normaliser):
    def go(inp, *, gate=None, **kwargs):
        kwargs.setdefault("registry", REGISTRY)
        return run_step1(
            inp, engine=mini_engine, proposer=mini_proposer, normaliser=mini_normaliser, gate=gate or Gate(flat_calibration()),
            index_sha256=file_sha256(mini_index_path), **kwargs,
        )

    return go


def test_typed_terms_run_through_all_blocks_and_proceed(run_case):
    run = run_case(make_input())
    out = run.output
    assert isinstance(out, S01Output) and out.s1a is None and out.s1b.present and out.s1c is not None
    assert out.s1d.verdict == "proceed" and out.s1d.reason_code == "SET_WITHIN_KMAX" and out.s1d.selection_record.n_cal == 150
    assert out.s1d.conformal_set.stratum.startswith("terms|") and out.s1c.diseases[0].id == "OMIM:100002"
    assert run.ranking is not None and len(run.ranking.diseases) == run.ranking.n_universe


def test_the_contract_keys_are_in_the_json_form(run_case):
    doc = run_case(make_input()).output.to_dict()
    assert list(doc) == ["case_id", "notice", "provenance", "run", "s1b", "s1c", "s1d"]
    assert list(doc["s1c"]) == ["diseases", "genes", "uncertainty", "open_world", "rank_stability", "next_phenotypes", "hypotheses"]
    assert list(doc["s1c"]["uncertainty"]) == ["top1_posterior", "top1_margin", "entropy_bits", "no_known_gene_mass"]


def test_text_runs_the_text_regime_and_holds_the_negated_term(run_case):
    out = run_case(make_input(hpo_terms=[], clinical_text=TEXT)).output
    assert out.s1a is not None and {t.id for t in out.s1a.terms} >= {SEIZURE, INTELLECT}
    assert MYOPIA not in out.s1b.present + out.s1b.absent and any(f.code == "low_confidence" for f in out.s1b.flags)
    assert out.s1d.conformal_set.stratum.startswith("text|") and out.s1c.rank_stability <= 1.0
    assert out.run.marginalisation.n_uncertain_terms >= 2 and out.run.marginalisation.n_draws_requested == 50


def test_a_reviewer_accepting_the_negated_term_puts_it_in_the_profile(run_case):
    out = run_case(make_input(hpo_terms=[], clinical_text=TEXT), accepted=[MYOPIA]).output
    assert MYOPIA in out.s1b.absent


def test_the_text_does_not_appear_anywhere_in_the_output(run_case):
    text = json.dumps(run_case(make_input(hpo_terms=[], clinical_text=TEXT)).output.to_dict())
    assert "has seizures" not in text and "No myopia" not in text


def test_a_term_both_present_and_excluded_abstains_and_later_blocks_are_skipped(run_case):
    out = run_case(make_input(hpo_terms=[{"id": SEIZURE}, {"id": SEIZURE, "excluded": True}])).output
    assert out.s1b.abstain is not None and out.s1c is None and out.s1d.reason_code == "UPSTREAM_ABSTAINED"
    assert out.run.marginalisation.n_draws_used == 0 and "contradict" in out.s1d.message


def test_text_with_too_few_terms_and_no_typed_terms_abstains_at_1a(run_case):
    out = run_case(make_input(hpo_terms=[], clinical_text="Seizures.")).output
    assert out.s1a.abstain is not None and out.s1c is None and out.s1d.verdict == "abstain" and out.s1d.next_evidence[0].type == "text"


def test_too_little_text_does_not_stop_a_case_with_typed_terms(run_case):
    out = run_case(make_input(clinical_text="Seizures.")).output
    assert out.s1a.abstain is not None and out.s1c is not None and out.s1d.conformal_set is not None
    assert out.s1d.conformal_set.stratum.startswith("terms|")


def test_a_profile_with_nothing_to_rank_abstains_with_its_own_message(run_case):
    out = run_case(make_input(hpo_terms=[{"id": ONSET}], as_of_date="2026-02-15")).output
    assert out.s1b.present == [] and out.s1c is None and out.s1d.reason_code == "UPSTREAM_ABSTAINED" and "None of the findings" in out.s1d.message


def test_without_a_calibration_the_gate_says_so_and_nothing_is_certified(run_case):
    out = run_case(make_input(), gate=Gate()).output
    assert out.s1d.reason_code == "GATE_NOT_CALIBRATED" and out.provenance.calibration_run_id is None and out.s1d.selection_record is None


def test_the_run_is_deterministic(run_case):
    inp = make_input(hpo_terms=[], clinical_text=TEXT)
    assert canonical_json(run_case(inp).output) == canonical_json(run_case(inp).output)


def test_the_seed_changes_the_draws_but_not_a_run_without_uncertain_terms(run_case):
    typed = make_input()
    assert canonical_json(run_case(typed, seed=1).output.s1c) == canonical_json(run_case(typed, seed=2).output.s1c)
    texty = make_input(hpo_terms=[], clinical_text=TEXT)
    assert run_case(texty, seed=1).output.run.marginalisation.seed != run_case(texty, seed=2).output.run.marginalisation.seed


def test_with_typed_terms_only_the_ranking_is_the_engines_own(run_case, mini_engine):
    out = run_case(make_input()).output
    analysis = mini_engine.analyze([SEIZURE, INTELLECT], [], top_k=6, n_next=10, parts=("rank",))
    assert [(d.id, d.posterior) for d in out.s1c.diseases] == [(d["id"], round(d["posterior"], 6)) for d in analysis["diseases"]]
    assert out.s1c.rank_stability == 1.0


def test_gene_posteriors_follow_the_sum_of_disease_posteriors_over_gene_counts(run_case):
    run = run_case(make_input())
    expected = {}
    for d in run.ranking.diseases:
        for g in d.genes:
            expected[g] = expected.get(g, 0.0) + d.posterior / len(d.genes)
    assert {g.symbol: g.posterior for g in run.output.s1c.genes} == {g: round(p, 6) for g, p in expected.items()}
    assert run.output.s1c.uncertainty.no_known_gene_mass == round(1 - sum(d.posterior for d in run.ranking.diseases if d.genes), 6)


def test_the_gene_posteriors_equal_the_engines_own(run_case, mini_engine):
    analysis = mini_engine.analyze([SEIZURE, INTELLECT], [], top_k=6, parts=("rank",))
    engine_genes = {g["symbol"]: round(g["posterior"], 6) for g in analysis["genes"]}
    assert {g.symbol: g.posterior for g in run_case(make_input()).output.s1c.genes} == engine_genes


def test_a_k_max_in_the_config_replaces_the_gates(run_case):
    wide = run_case(make_input(), gate=Gate(flat_calibration(0.99), k_max=10)).output  # q_hat 0.99: nearly every disease is in the set
    narrow = run_case(make_input(config={"k_max": 1}), gate=Gate(flat_calibration(0.99), k_max=10)).output
    assert wide.s1d.verdict == "proceed" and narrow.s1d.reason_code == "SET_TOO_LARGE"


def test_a_missing_as_of_date_needs_today(run_case):
    inp = make_input(as_of_date=None)
    with pytest.raises(ValueError):
        run_case(inp)
    assert run_case(inp, today=date(2026, 2, 15)).output.provenance.as_of_date == "2026-02-15"


def test_only_the_two_named_flags_are_accepted(run_case):
    assert run_case(make_input(), flags=["calibration_borrowed"]).output.run.flags == ["calibration_borrowed"]
    with pytest.raises(ValueError):
        run_case(make_input(), flags=["something_else"])


def test_an_index_from_after_the_as_of_date_stops_the_run(run_case):
    with pytest.raises(AsOfViolationError, match="published after"):
        run_case(make_input(as_of_date="2025-12-15"))


def test_the_consent_flag_does_not_open_a_server_path(run_case):
    out = run_case(make_input(consent={"send_text_to_server": True})).output
    assert out.run.path == "lexical" and out.provenance.models == {"lexical_matcher": "lexical-rules-1"}


def test_the_s1c_block_lists_at_most_top_n_rows(run_case):
    out = run_case(make_input(), top_n=2).output
    assert len(out.s1c.diseases) == 2 and len(out.s1c.genes) <= 2


def test_build_s1c_is_usable_on_its_own(run_case):
    run = run_case(make_input())
    again = build_s1c(run.ranking, {}, {"OMIM:100002": "Epilepsy B"}, 0.5, 3)
    assert again.diseases[0].name == "Epilepsy B" and again.open_world.z is None and again.rank_stability == 0.5 and again.hypotheses == []
