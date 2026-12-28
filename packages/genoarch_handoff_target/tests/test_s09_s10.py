"""S09 to S10 and back (IFC03 rows 23 to 31): the S10 input, the structure counts S09 reads, the taint tokens."""

from __future__ import annotations

from datetime import date

import pytest
from genoarch_handoff_target import HandoffRefused
from genoarch_handoff_target.ids import GeneIdentity
from genoarch_handoff_target.s09_s10 import S10_BEFORE_S09, s10_input, structure_counts, taint_for_s11, with_structure_counts
from genoarch_structure import S10Output
from genoarch_target.models import Target

from .helpers import s10_outputs

EXPECTED = {
    "case01_answered_experimental": (1, 0),
    "case02_stop_low_confidence_model": (0, 1),
    "case03_stop_reference_mismatch": (None, None),
    "case04_stop_no_structure": (0, 0),
    "case05_stop_no_site_above_threshold": (1, 0),
    "case06_user_upload_tainted": (None, None),
    "case07_asof_filter_and_model": (0, 1),
}


def test_s10_runs_before_s09():
    assert S10_BEFORE_S09 == ("S10", "S09")


def test_counts_are_a_lower_bound_read_from_the_tier():
    for name, raw in s10_outputs().items():
        counts = structure_counts(S10Output.model_validate(raw))
        assert (counts.n_experimental, counts.n_predicted) == EXPECTED[name], name


def test_the_input_for_s10_carries_the_case_date_under_its_own_name():
    identity = GeneIdentity(ensembl="SYNTH:GENE_C", symbol="GENE_C", uniprot="P00000")
    built = s10_input("SYN-001", date(2026, 12, 25), identity)
    assert built.knowledge_asof == date(2026, 12, 25)


def test_negative_no_uniprot_accession_is_refused_not_guessed():
    with pytest.raises(HandoffRefused) as caught:
        s10_input("SYN-001", date(2026, 12, 25), GeneIdentity(ensembl="SYNTH:GENE_C", symbol="GENE_C"))
    assert caught.value.refusal.code == "HO_UNIPROT_MISSING"


def test_the_counts_land_in_an_s09_target():
    target = Target(
        gene={"ensembl": "SYNTH:GENE_C", "symbol": "GENE_C"},
        disease={"id": "SYNTH:DIS_3"},
        moi="AR",
        variants=[{"id": "1-100-A-T", "consequence": "stop_gained"}],
    )
    output = S10Output.model_validate(s10_outputs()["case01_answered_experimental"])
    merged = with_structure_counts(target, output)
    assert merged.upstream is not None and merged.upstream.s10_structure.n_experimental == 1


def test_taint_tokens_map_to_the_vocabulary_of_genoarch_models_and_unknown_tokens_are_refused():
    assert taint_for_s11(["no_docking_screening", "no_healthcare_decisions"]) == ["no_docking_feed", "no_clinical"]
    with pytest.raises(HandoffRefused) as caught:
        taint_for_s11(["no_such_token"])
    assert caught.value.refusal.code == "HO_BAD_SHAPE"


@pytest.mark.parametrize("tier, expected", [("E1", (1, 0)), ("E2", (1, 0)), ("M", (0, 1)), ("P", (0, 1)), ("U", (None, None))])
def test_every_tier_of_the_s10_record_has_its_own_count(tier, expected):
    """Review VER18: the fixtures hold E1 and M only; E2, P and U were never read, so a change of the tier tuples would not have failed a test."""
    import copy

    raw = copy.deepcopy(s10_outputs()["case01_answered_experimental"])
    raw["structure"]["tier"] = tier
    counts = structure_counts(S10Output.model_validate(raw))
    assert (counts.n_experimental, counts.n_predicted) == expected
