"""S01-14: the L1 ledger row, the L4 items and the S05 input, built from a result and checked against the consumers' own models."""
import pytest
from ext_helpers import REGISTRY, SEIZURE, flat_calibration, make_input
from genoarch_phenotyping import Gate
from genoarch_phenotyping.models import NextEvidence, S1dResult, SelectionRecord
from genoarch_phenotyping_ext import constants as C
from genoarch_phenotyping_ext import export_selection, file_sha256, next_evidence_items, risk_ledger_row, run_step1, to_step1_evidence
from genoarch_reconcile import NextEvidence as L4NextEvidence
from genoarch_reconcile import S01Evidence, S05Input


def proceeded(**record):
    """A proceed result with the selection record of the S01 worked example (SYNTHETIC numbers)."""
    base = {"stratum": "text|n4-6|mid", "n_cal": 412, "q_hat": 0.93, "alpha_spent": 0.1}
    base.update(record)
    return S1dResult(
        verdict="proceed", score=None, threshold=None, reason_code="SET_WITHIN_KMAX", message="", conformal_set=None,
        next_evidence=[NextEvidence(type="phenotype", id="HP:0001999", gain=0.31), NextEvidence(type="text")], selection_record=SelectionRecord(**base),
    )


def abstained():
    return S1dResult(verdict="abstain", score=None, threshold=None, reason_code="SET_TOO_LARGE", message="x", conformal_set=None, next_evidence=[],
                     selection_record=None)


def test_a_proceed_record_becomes_one_ledger_row():
    assert risk_ledger_row(proceeded()) == {"stage": "S01", "alpha_spent": 0.1, "guarantee": "none", "stratum": "text|n4-6|mid", "n_cal": 412, "q_hat": 0.93}


def test_an_abstention_spends_no_budget_and_claims_no_guarantee():
    assert risk_ledger_row(abstained()) == {"stage": "S01", "alpha_spent": 0.0, "guarantee": "none", "stratum": "none", "n_cal": 0}
    assert risk_ledger_row(abstained(), guarantee="stratum", evidence_id="run-x")["guarantee"] == "none"


def test_a_stronger_guarantee_changes_the_row_and_needs_the_run_that_supports_it():
    default = risk_ledger_row(proceeded())
    stronger = risk_ledger_row(proceeded(), guarantee="stratum", evidence_id="SYNTHETIC-CHECK-1")
    assert default["guarantee"] == C.DEFAULT_GUARANTEE == "none"
    assert stronger["guarantee"] == "stratum" and stronger["guarantee_evidence"] == "SYNTHETIC-CHECK-1"
    with pytest.raises(ValueError):
        risk_ledger_row(proceeded(), guarantee="stratum")
    with pytest.raises(ValueError):
        risk_ledger_row(proceeded(), guarantee="exact", evidence_id="x")


def test_the_guarantee_words_are_the_ones_of_s02():
    assert C.L1_GUARANTEES == ("stratum", "marginal", "none")


def test_next_evidence_becomes_l4_items_in_the_shape_of_s05():
    items = next_evidence_items(proceeded(), labels={"HP:0001999": "Abnormal facial shape"})
    assert [type(i) for i in items] == [L4NextEvidence, L4NextEvidence]
    first, second = items
    assert (first.kind, first.source, first.gain) == ("extra_hpo_terms", "S01", 0.31) and "Abnormal facial shape" in first.detail
    assert first.target_ranks == [1, 2] and second.gain is None and "text" in second.detail
    assert L4NextEvidence.model_validate(first.model_dump()) == first


def test_the_target_ranks_can_be_set():
    assert next_evidence_items(proceeded(), target_ranks=(1,))[0].target_ranks == [1]


def test_a_phenotype_item_without_an_id_is_refused():
    bad = proceeded().model_copy(update={"next_evidence": [NextEvidence(type="phenotype")]})
    with pytest.raises(ValueError):
        next_evidence_items(bad)


@pytest.fixture()
def run(mini_engine, mini_index_path, mini_proposer, mini_normaliser):
    return run_step1(
        make_input(), engine=mini_engine, proposer=mini_proposer, normaliser=mini_normaliser, gate=Gate(flat_calibration()),
        index_sha256=file_sha256(mini_index_path), registry=REGISTRY,
    )


def test_a_whole_run_exports_both(run):
    export = export_selection(run)
    assert export.l1_row["stage"] == "S01" and export.l1_row["n_cal"] == 150 and export.l1_row["alpha_spent"] == 0.1
    assert all(isinstance(i, L4NextEvidence) for i in export.l4_items) and len(export.l4_items) == len(run.output.s1d.next_evidence)
    assert run.output.s1c.next_phenotypes[0].label in export.l4_items[0].detail


def test_the_ledger_row_has_the_keys_the_report_assembler_reads(run):
    row = export_selection(run).l1_row
    assert {"guarantee", "stratum", "n_cal"} <= set(row)


def test_the_run_becomes_the_phenotype_input_of_s05(run):
    evidence = to_step1_evidence(run)
    assert isinstance(evidence, S01Evidence) and evidence.verdict == "proceed" and evidence.diseases[0].id == "OMIM:100002"
    assert evidence.ontology_release == "v2026-01-01" and evidence.calibration_run_id == "SYNTHETIC-TEST-CALIBRATION"
    assert len(evidence.diseases) == len(run.ranking.diseases) and evidence.diseases[0].name == "Epilepsy B"
    assert S05Input(case_id="synth-t1", knowledge_asof="2026-02-15", phenotype=evidence).phenotype == evidence


def test_a_run_without_calibration_hands_s05_the_named_placeholder(mini_engine, mini_index_path, mini_proposer, mini_normaliser):
    run = run_step1(
        make_input(), engine=mini_engine, proposer=mini_proposer, normaliser=mini_normaliser, gate=Gate(), index_sha256=file_sha256(mini_index_path)
    )
    assert to_step1_evidence(run).calibration_run_id == C.NO_CALIBRATION and to_step1_evidence(run).verdict == "abstain"


def test_a_run_that_did_not_rank_has_no_phenotype_evidence_for_s05(mini_engine, mini_index_path, mini_proposer, mini_normaliser):
    inp = make_input(hpo_terms=[{"id": SEIZURE}, {"id": SEIZURE, "excluded": True}])
    stopped = run_step1(inp, engine=mini_engine, proposer=mini_proposer, normaliser=mini_normaliser, gate=Gate(), index_sha256=file_sha256(mini_index_path))
    with pytest.raises(ValueError):
        to_step1_evidence(stopped)
    assert export_selection(stopped).l1_row["guarantee"] == "none" and export_selection(stopped).l4_items == ()
