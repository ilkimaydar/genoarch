"""Tasks 3, 4 and 13: residue mapping, tier rules, ranking with its tie-break, and the as-of filters, one rule per test."""

from datetime import date

import pytest
from genoarch_structure import (
    DEFAULT_CONFIG,
    S10Config,
    afdb_asof_exact,
    pdb_released_by,
    pdb_revised_after_asof,
    predictor_postdates_asof,
    select_structure,
    training_cutoff,
)
from genoarch_structure.select import split_accession

from ._helpers import afdb, evidence, make_input, pdb, query, row, user

Q = query(75)


def select(cands, residues=(Q,), **kw):
    return select_structure(make_input(residues, **kw), evidence(**cands), DEFAULT_CONFIG)


def test_an_observed_clean_high_resolution_entry_is_e1():
    out = select({"pdb_candidates": [pdb(rows=[row(75)])]})
    assert out.chosen.tier == "E1" and out.chosen.entry_id == "0SYN:A" and out.stop_code is None


@pytest.mark.parametrize(
    ("kw", "reason"),
    [
        ({"resolution": 3.0}, "above 2.5"),
        ({"resolution": None}, "resolution not given"),
        ({"method_class": "other"}, "method class other"),
        ({"engineered_positions": [80]}, "engineered change"),
        ({"observation_confirmed": False}, "not confirmed"),
    ],
)
def test_each_failed_e1_condition_makes_the_entry_e2_and_says_why(kw, reason):
    out = select({"pdb_candidates": [pdb(rows=[row(75)], **kw)]})
    assert out.chosen.tier == "E2"
    assert any(reason in note for note in out.chosen.notes)


def test_the_engineered_window_is_inclusive_at_five_positions_and_tunable():
    near = select({"pdb_candidates": [pdb(rows=[row(75)], engineered_positions=[80])]})
    far = select({"pdb_candidates": [pdb(rows=[row(75)], engineered_positions=[81])]})
    assert near.chosen.tier == "E2" and "engineered_mutation_near_site" in near.chosen.flags
    assert far.chosen.tier == "E1" and far.chosen.flags == ()
    narrow = select_structure(make_input([Q]), evidence(pdb_candidates=[pdb(rows=[row(75)], engineered_positions=[80])]), S10Config(engineered_window=2))
    assert narrow.chosen.tier == "E1"


def test_resolution_exactly_at_the_limit_passes_and_nmr_needs_no_resolution():
    assert select({"pdb_candidates": [pdb(rows=[row(75)], resolution=2.5)]}).chosen.tier == "E1"
    assert select({"pdb_candidates": [pdb(rows=[row(75)], resolution=None, method_class="nmr", method="solution NMR")]}).chosen.tier == "E1"


def test_sifts_degraded_caps_every_entry_at_e2_and_flags_the_run():
    out = select({"pdb_candidates": [pdb(rows=[row(75)])], "unavailable_sources": ["sifts"]})
    assert out.chosen.tier == "E2" and "sifts_degraded" in out.provenance_flags


def test_an_unobserved_or_unmapped_residue_rejects_the_entry_with_the_spec_wording():
    out = select({"pdb_candidates": [pdb("0SYM:A", rows=[row(75, observed=False)]), pdb("0SYK:A", 2, rows=[row(10)])]})
    assert out.chosen is None and out.stop_code == "no_structure"
    assert "0SYM:A: residue 75 has no coordinates (listed as unobserved in the entry)" in out.rejected
    assert "0SYK:A: does not map residue 75" in out.rejected


def test_no_pdb_entry_at_all_gives_the_sifts_lists_none_line():
    out = select({})
    assert out.rejected == ["no PDB entry maps residue 75 with coordinates (SIFTS lists none)"]


def test_a_mismatch_in_the_entry_is_a_candidate_rejection_and_the_stop_only_when_nothing_else_serves():
    wrong = pdb("0SYN:A", rows=[row(75, aa="W")])
    out = select({"pdb_candidates": [wrong]})
    assert out.chosen is None and out.mismatch_seen and out.stop_code == "variant_residue_mismatch"
    assert any("numbering does not match" in r for r in out.rejected)
    rescued = select({"pdb_candidates": [wrong, pdb("0SYN:B", 2, rows=[row(75)])]})
    assert rescued.chosen.entry_id == "0SYN:B" and rescued.stop_code is None


def test_an_engineered_residue_at_the_query_position_is_not_a_numbering_stop():
    out = select({"pdb_candidates": [pdb(rows=[row(75, aa="W")], engineered_positions=[75])]})
    assert out.chosen is None and not out.mismatch_seen and out.stop_code == "no_structure"
    assert "engineered change" in out.rejected[0]


def test_an_entry_released_after_the_as_of_date_is_dropped_and_a_later_revision_is_flagged():
    late = pdb("0SYZ:A", released=date(2026, 9, 1), rows=[row(75)])
    out = select({"pdb_candidates": [late]})
    assert out.chosen is None and "released 2026-09-01, after knowledge_asof 2026-06-30" in out.rejected[0]
    revised = select({"pdb_candidates": [pdb(rows=[row(75)], revision_date=date(2026, 8, 1))]})
    assert revised.chosen.tier == "E1" and "pdb_revised_after_asof" in revised.provenance_flags
    unrevised = select({"pdb_candidates": [pdb(rows=[row(75)], revision_date=date(2026, 6, 30))]})
    assert "pdb_revised_after_asof" not in unrevised.provenance_flags


def test_another_protein_and_another_isoform_are_handled_by_the_numbering_rules():
    other = select({"pdb_candidates": [pdb(rows=[row(75)], mapped_uniprot="P0SYN2")]})
    assert other.chosen is None and "not the target" in other.rejected[0]
    iso = select({"pdb_candidates": [pdb(rows=[row(75)], mapped_uniprot="P0SYN1-2")]})
    assert iso.chosen.tier == "E1" and "isoform_numbering" in iso.chosen.flags
    assert split_accession("P0SYN1") == ("P0SYN1", 1) and split_accession("P0SYN1-3") == ("P0SYN1", 3)
    same = select({"pdb_candidates": [pdb(rows=[row(75)], mapped_uniprot="P0SYN1-1")]})
    assert same.chosen.flags == ()


def test_experimental_comes_before_the_model_and_e1_before_e2_whatever_the_supplied_rank():
    out = select({"pdb_candidates": [pdb("0SYA:A", 1, rows=[row(75)], resolution=3.2), pdb("0SYB:A", 2, rows=[row(75)])], "afdb_candidates": [afdb()]})
    assert out.chosen.entry_id == "0SYB:A" and out.chosen.tier == "E1"
    assert [c.entry_id for c in out.ranked] == ["0SYB:A", "0SYA:A", "AF-P0SYN1-F1@v6"]
    assert "AF-P0SYN1-F1@v6: not needed, an experimental entry of tier E1 covers the residue" in out.rejected
    assert any(r.startswith("0SYA:A: outranked by 0SYB:A (E1") for r in out.rejected)


def test_the_tie_break_is_the_supplied_rank_then_the_entry_id():
    out = select({"pdb_candidates": [pdb("0SYB:A", 2, rows=[row(75)]), pdb("0SYC:A", 1, rows=[row(75)]), pdb("0SYA:A", 1, rows=[row(75)])]})
    assert [c.entry_id for c in out.ranked] == ["0SYA:A", "0SYC:A", "0SYB:A"]


def test_models_rank_by_version_then_id_and_a_user_structure_comes_last():
    models = select(
        {"afdb_candidates": [afdb("AF-P0SYN1-F1@v5", 5), afdb("AF-P0SYN1-F2@v6", 6), afdb("AF-P0SYN1-F1@v6", 6)], "user_candidate": user()},
        user_structure={"file_ref": "up-1", "origin": "esmfold"},
    )
    assert [c.entry_id for c in models.ranked] == ["AF-P0SYN1-F1@v6", "AF-P0SYN1-F2@v6", "AF-P0SYN1-F1@v5", "user_upload:up-1"]
    assert models.chosen.tier == "M"


def test_a_model_must_cover_the_residue_with_the_reference_amino_acid():
    short = select({"afdb_candidates": [afdb(length=50)]})
    assert short.chosen is None and any("does not cover residue 75" in r for r in short.rejected)
    wrong = select({"afdb_candidates": [afdb()]}, residues=(query(75, ref="W"),))
    assert wrong.stop_code == "variant_residue_mismatch" and wrong.mismatch_seen
    other = select({"afdb_candidates": [afdb(accession="P0SYN2")]})
    assert other.chosen is None


def test_a_user_structure_without_its_coordinates_is_named_in_the_rejections():
    out = select({}, user_structure={"file_ref": "up-9", "origin": "unknown"})
    assert any("up-9" in r and "were not supplied" in r for r in out.rejected)
    swapped = select({"user_candidate": user("up-1")}, user_structure={"file_ref": "up-9", "origin": "unknown"})
    assert swapped.chosen is None


def test_outages_are_recorded_and_the_other_source_still_serves():
    out = select({"unavailable_sources": ["rcsb"], "pdb_candidates": [pdb(rows=[row(75)])], "afdb_candidates": [afdb()]})
    assert out.chosen.tier == "M" and out.provenance_flags == ["source_unavailable"]
    both = select({"unavailable_sources": ["rcsb", "afdb"], "afdb_candidates": [afdb()]})
    assert both.chosen is None and both.provenance_flags == ["source_unavailable"]


def test_no_structure_and_the_length_cap_decide_the_stop_code():
    assert select({}).stop_code == "no_structure"
    long_seq = evidence().uniprot.model_copy(update={"sequence": "A" * 1100})
    cap = select_structure(make_input([query(5, ref="A")], allow_prediction=True), evidence(uniprot=long_seq), DEFAULT_CONFIG)
    assert cap.stop_code == "coverage_gap_unpredictable"
    no_pred = select_structure(make_input([query(5, ref="A")], allow_prediction=False), evidence(uniprot=long_seq), DEFAULT_CONFIG)
    assert no_pred.stop_code == "no_structure"


def test_with_no_residue_of_interest_the_tiers_still_rank():
    out = select({"pdb_candidates": [pdb(rows=[], resolution=2.0)], "afdb_candidates": [afdb()]}, residues=())
    assert out.chosen.tier == "E1"


def test_several_residues_must_all_be_observed_in_the_same_entry():
    both = select({"pdb_candidates": [pdb(rows=[row(75), row(76, observed=False)])]}, residues=(query(75), query(76)))
    assert both.chosen is None and "residue 76 has no coordinates" in both.rejected[0]


def test_as_of_helpers_and_the_cutoff_table():
    cand = pdb(rows=[row(75)], revision_date=date(2026, 8, 1))
    assert pdb_released_by(cand, date(2024, 3, 13)) and not pdb_released_by(cand, date(2024, 3, 12))
    assert pdb_revised_after_asof(cand, date(2026, 7, 1)) and not pdb_revised_after_asof(cand, date(2026, 8, 1))
    assert afdb_asof_exact(afdb(created=date(2026, 6, 30)), date(2026, 6, 30)) and not afdb_asof_exact(afdb(created=date(2026, 7, 1)), date(2026, 6, 30))
    assert training_cutoff("alphafold_db") == date(2018, 4, 30) and training_cutoff("af3") == date(2021, 9, 30)
    assert training_cutoff("openfold3") is None and training_cutoff("esmfold") is None and training_cutoff("nothing") is None
    assert predictor_postdates_asof("alphafold_db", date(2017, 1, 1), [date(2017, 6, 1)])
    assert not predictor_postdates_asof("alphafold_db", date(2017, 1, 1), [date(2019, 6, 1), date(2016, 1, 1)])
    assert not predictor_postdates_asof("esmfold", date(2017, 1, 1), [date(2017, 6, 1)])  # no cutoff on record: nothing can be said
