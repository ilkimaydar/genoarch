"""C1 application (confidence), and tasks 8 and 9: observed, curated and detector sites, their order, the threshold and C2."""

from datetime import date

import pytest
from genoarch_structure import DEFAULT_CONFIG, compute_c1, rank_sites, reaches_threshold
from genoarch_structure.confidence import c1_stratum_key
from genoarch_structure.config import BASIS_ORDER
from genoarch_structure.evidence import CuratedFeature, LigandContact, PocketRecord
from genoarch_structure.sites import SiteDraft, curated_sites, detector_sites, observed_ligand_sites, overlap_components

from ._helpers import BUILDER, helix

CAL = BUILDER.c1_artefact()
SITE_CAL = BUILDER.c2_artefact()


def c1(table, positions, calibrator=CAL, alpha=0.1, length=150, predictor="alphafold_db"):
    return compute_c1(table, positions, calibrator, predictor, alpha, DEFAULT_CONFIG, length)


def test_a_confident_window_passes_and_a_disordered_one_is_flagged():
    high = c1(helix(150, lambda i: 95.0), [75])
    assert high.p == pytest.approx(0.96) and high.p_lower == pytest.approx(0.94) and not high.disordered and high.flags == ()
    low = c1(helix(150, lambda i: 38.5), [75])
    assert (low.p, low.p_lower) == (0.12, 0.04) and low.disordered and low.flags == ("low_plddt_band", "disordered_region")


def test_the_stratum_key_and_the_short_sequence_flag():
    assert c1_stratum_key("alphafold_db", "very_high", True) == "alphafold_db|very_high|short"
    short = c1(helix(60, lambda i: 95.0), [30], length=60)
    assert "short_sequence" in short.flags and short.p_lower == pytest.approx(0.94)
    assert "short_sequence" not in c1(helix(100, lambda i: 95.0), [50], length=100).flags


def test_several_residues_report_the_smallest_p_and_the_smallest_lower_bound():
    table = helix(150, lambda i: 95.0 if i < 100 else 60.0)
    both = c1(table, [30, 140])
    assert both.p == min(r.p for r in both.residues) and both.p_lower == min(r.p_lower for r in both.residues)
    assert both.p < c1(table, [30]).p


def test_anything_missing_gives_none_never_a_guess():
    table = helix(150, lambda i: 95.0)
    assert c1(table, [75], calibrator=None).p is None
    assert "no calibrator" in " ".join(c1(table, [75], calibrator=None).notes)
    assert c1(table, [75], predictor="esmfold").p is None  # no curve for this predictor
    assert c1(table, [999]).p is None  # position not in the model
    assert c1(table, []).p is None  # nothing of interest
    no_value = BUILDER.helix_table("A" * 40, lambda i: None)
    assert c1(no_value, [20], length=40).p is None
    outside = CAL.model_copy(update={"bins": {"plddt": CAL.bins["plddt"][:1]}})
    assert c1(table, [75], calibrator=outside).p is None
    sparse = CAL.model_copy(update={"strata": {}})
    assert c1(table, [75], calibrator=sparse).p is None and "no stratum" in " ".join(c1(table, [75], calibrator=sparse).notes)


def test_alpha_moves_the_bound_not_the_estimate():
    table = helix(150, lambda i: 95.0)
    assert c1(table, [75], alpha=0.05).p_lower < c1(table, [75], alpha=0.10).p_lower <= c1(table, [75], alpha=0.20).p_lower
    assert c1(table, [75], alpha=0.05).p == c1(table, [75], alpha=0.20).p


def test_the_window_range_names_what_an_experiment_would_need_to_cover():
    result = c1(helix(150, lambda i: 95.0), [75])
    assert (result.window_start, result.window_end) == (69, 81)


def contact(entry="0SYN:A", ligand="LIG-SYN", residues=(10, 11, 12), released=date(2024, 1, 1)) -> LigandContact:
    return LigandContact(entry_id=entry, released=released, ligand_id=ligand, contact_residues=list(residues))


def test_observed_ligand_sites_need_the_exclusion_list_and_drop_additives_late_entries_and_empty_contacts():
    contacts = [
        contact(),
        contact(ligand="ADD-SYN", residues=(50, 51)),
        contact(ligand="LIG-LATE", released=date(2026, 9, 1)),
        contact(ligand="LIG-NONE", residues=()),
    ]
    drafts, notes = observed_ligand_sites(contacts, ["ADD-SYN"], date(2026, 6, 30), 1)
    assert [(d.basis, d.residues, d.ligands_seen) for d in drafts] == [("observed_ligand", (10, 11, 12), ("LIG-SYN",))]
    assert len(notes) == 3 and any("exclusion list" in n for n in notes) and any("after knowledge_asof" in n for n in notes)
    withheld, why = observed_ligand_sites(contacts, None, date(2026, 6, 30), 1)
    assert withheld == [] and "exclusion list was not supplied" in why[0]
    assert observed_ligand_sites([], None, date(2026, 6, 30), 1) == ([], [])


def test_overlapping_contacts_merge_and_the_threshold_of_shared_residues_is_a_parameter():
    contacts = [contact(residues=(1, 2, 3)), contact("0SYM:A", "LIG-B", (3, 4, 5)), contact("0SYK:A", "LIG-C", (20, 21))]
    merged, _ = observed_ligand_sites(contacts, [], date(2026, 6, 30), 1)
    assert sorted((d.residues, d.ligands_seen) for d in merged) == [((1, 2, 3, 4, 5), ("LIG-B", "LIG-SYN")), ((20, 21), ("LIG-C",))]
    apart, _ = observed_ligand_sites(contacts, [], date(2026, 6, 30), 2)
    assert len(apart) == 3
    assert overlap_components([frozenset({1}), frozenset({2})], 1) == [[0], [1]]


def test_curated_sites_are_one_per_feature_and_never_merged():
    drafts = curated_sites(
        [
            CuratedFeature(feature_type="binding", residues=[3, 1, 3]),
            CuratedFeature(feature_type="active_site", residues=[1, 2]),
            CuratedFeature(feature_type="binding", residues=[]),
        ]
    )
    assert [(d.basis, d.residues) for d in drafts] == [("uniprot_curated", (1, 3)), ("uniprot_curated", (1, 2))]


def pocket(pid, detector, score, residues, origin="detector") -> PocketRecord:
    return PocketRecord(pocket_id=pid, detector=detector, native_score=score, residues=residues, origin=origin)


def test_pockets_from_two_detectors_form_a_consensus_and_scores_stay_separate():
    drafts, notes = detector_sites([pocket("a", "p2rank", 6.1, [1, 2, 3]), pocket("b", "fpocket", 0.33, [3, 4])], [], SITE_CAL, "E1", 0.10, 1)
    assert notes == [] and len(drafts) == 1
    only = drafts[0]
    assert only.basis == "detector_consensus" and only.residues == (1, 2, 3, 4) and dict(only.detectors) == {"fpocket": 0.33, "p2rank": 6.1}
    assert (only.p_site, only.p_site_lower, only.calibration_id) == (0.41, 0.3, "SYN-CAL-SITE-0")


def test_two_pockets_of_one_detector_stay_two_sites_and_isolated_pockets_are_single():
    drafts, _ = detector_sites(
        [pocket("a", "p2rank", 6.1, [1, 2]), pocket("b", "p2rank", 3.0, [2, 3]), pocket("c", "fpocket", 0.33, [40, 41])], [], SITE_CAL, "E1", 0.1, 1
    )
    assert sorted(d.basis for d in drafts) == ["detector_single"] * 3


def test_a_pocket_that_overlaps_an_observed_site_adds_its_scores_to_that_site_and_nothing_else():
    anchor = SiteDraft(basis="observed_ligand", residues=(10, 11, 12), ligands_seen=("LIG-SYN",))
    drafts, _ = detector_sites([pocket("a", "p2rank", 14.2, [11, 12, 13]), pocket("a2", "p2rank", 9.0, [12])], [anchor], SITE_CAL, "E1", 0.1, 1)
    assert len(drafts) == 1 and drafts[0].residues == (10, 11, 12) and drafts[0].p_site is None and dict(drafts[0].detectors) == {"p2rank": 14.2}


def test_co_fold_poses_are_never_ranked():
    drafts, notes = detector_sites([pocket("a", "p2rank", 6.1, [1, 2], origin="predicted_pose")], [], SITE_CAL, "E1", 0.1, 1)
    assert drafts == [] and "co-fold pose" in notes[0]


@pytest.mark.parametrize("calibrator", [None, BUILDER.c1_artefact()])
def test_without_a_site_calibrator_p_site_stays_none(calibrator):
    drafts, _ = detector_sites([pocket("a", "p2rank", 6.1, [1, 2])], [], calibrator, "E1", 0.1, 1)
    assert drafts[0].p_site is None and drafts[0].p_site_lower is None and drafts[0].calibration_id is None


def test_a_missing_curve_size_bin_or_stratum_leaves_the_site_uncalibrated():
    one, _ = detector_sites([pocket("a", "unknown_tool", 6.1, [1, 2])], [], SITE_CAL, "E1", 0.1, 1)
    assert one[0].p_site is None
    huge, _ = detector_sites([pocket("a", "p2rank", 6.1, list(range(1, 400)))], [], SITE_CAL, "E1", 0.1, 1)
    assert huge[0].p_site is None
    wrong_tier, _ = detector_sites([pocket("a", "p2rank", 6.1, [1, 2])], [], SITE_CAL, "P", 0.1, 1)
    assert wrong_tier[0].p_site is None


def test_the_order_is_basis_then_p_site_then_the_tie_break():
    drafts = [
        SiteDraft(basis="detector_single", residues=(50, 51), p_site=0.9, p_site_lower=0.8),
        SiteDraft(basis="detector_consensus", residues=(30, 31), p_site=0.2, p_site_lower=0.1),
        SiteDraft(basis="detector_consensus", residues=(20, 21), p_site=0.5, p_site_lower=0.4),
        SiteDraft(basis="uniprot_curated", residues=(70, 71)),
        SiteDraft(basis="observed_ligand", residues=(90, 91)),
        SiteDraft(basis="observed_ligand", residues=(5, 6)),
        SiteDraft(basis="detector_consensus", residues=(10, 11)),
    ]
    ranked = rank_sites(drafts, [91])
    assert [s.rank for s in ranked] == list(range(1, 8))
    assert [(s.basis, tuple(s.residues)) for s in ranked] == [
        ("observed_ligand", (90, 91)),  # contains the residue of interest: first among equals
        ("observed_ligand", (5, 6)),
        ("uniprot_curated", (70, 71)),
        ("detector_consensus", (20, 21)),
        ("detector_consensus", (30, 31)),
        ("detector_consensus", (10, 11)),  # uncalibrated comes after calibrated
        ("detector_single", (50, 51)),
    ]
    assert ranked[0].contains_query == [91] and ranked[1].contains_query == []
    assert list(BASIS_ORDER) == ["observed_ligand", "uniprot_curated", "detector_consensus", "detector_single"]


def test_the_threshold_is_the_lower_bound_against_one_minus_alpha_and_observed_sites_always_count():
    ranked = rank_sites(
        [
            SiteDraft(basis="detector_single", residues=(1,), p_site=0.95, p_site_lower=0.9),
            SiteDraft(basis="detector_single", residues=(2,), p_site=0.99, p_site_lower=0.89),
            SiteDraft(basis="detector_single", residues=(3,)),
            SiteDraft(basis="uniprot_curated", residues=(4,)),
        ],
        [],
    )
    by_residue = {s.residues[0]: s for s in ranked}
    assert reaches_threshold(by_residue[1], 0.10) and not reaches_threshold(by_residue[2], 0.10) and not reaches_threshold(by_residue[3], 0.10)
    assert reaches_threshold(by_residue[4], 0.001)
    assert reaches_threshold(by_residue[2], 0.20)
