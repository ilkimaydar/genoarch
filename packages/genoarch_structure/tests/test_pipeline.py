"""The pipeline end to end on SYNTHETIC evidence: the seven example cases against their goldens, the spec's fixtures, and the order of stops."""

import json
from datetime import date

import pytest
from genoarch_structure.calibration import CalibratorRegistry
from genoarch_structure.config import S10Config
from genoarch_structure.contract import S10Output
from genoarch_structure.evidence import CuratedFeature, LigandContact, PocketRecord, UniProtRecord
from genoarch_structure.harness import case_files, golden_text, load_case, run_case
from genoarch_structure.pipeline import run_s10

from ._helpers import AA20, EXAMPLES, FIXTURES, SEQ, afdb, evidence, make_input, pdb, query, registry, row, user


def drop_none(value):
    if isinstance(value, dict):
        return {k: drop_none(v) for k, v in value.items() if v is not None}
    if isinstance(value, list):
        return [drop_none(v) for v in value]
    return value


def differences(a, b, path=""):
    """Paths at which two JSON values differ, as (path, left, right)."""
    if isinstance(a, dict) and isinstance(b, dict):
        out = []
        for k in sorted(set(a) | set(b)):
            out += differences(a.get(k, "<missing>"), b.get(k, "<missing>"), f"{path}/{k}")
        return out
    if isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            return [(path, f"length {len(a)}", f"length {len(b)}")]
        return [d for i, (x, y) in enumerate(zip(a, b)) for d in differences(x, y, f"{path}[{i}]")]
    return [] if a == b else [(path, a, b)]


def run(position=75, evidence_kw=None, input_kw=None, reg=None, residues=None):
    residues = [query(position)] if residues is None else residues
    return run_s10(make_input(residues, **(input_kw or {})), evidence(**(evidence_kw or {})), registry() if reg is None else reg)


# ----------------------------------------------------------------- the worked examples and the spec's fixtures
@pytest.mark.parametrize("path", case_files(EXAMPLES), ids=lambda p: p.name.split(".")[0])
def test_each_example_case_reproduces_its_golden_file_byte_for_byte(path):
    name = path.name.split(".")[0]
    golden = EXAMPLES / "golden" / f"{name}.golden.json"
    assert golden.read_text(encoding="utf-8") == golden_text(run_case(load_case(path)))


def test_there_are_seven_examples_and_one_golden_for_each():
    cases = case_files(EXAMPLES)
    assert [p.name.split(".")[0] for p in cases] == [
        "case01_answered_experimental",
        "case02_stop_low_confidence_model",
        "case03_stop_reference_mismatch",
        "case04_stop_no_structure",
        "case05_stop_no_site_above_threshold",
        "case06_user_upload_tainted",
        "case07_asof_filter_and_model",
    ]
    assert len(list((EXAMPLES / "golden").glob("*.golden.json"))) == 7


def spec_output(name):
    return json.loads((FIXTURES / f"{name}.synthetic.json").read_text(encoding="utf-8"))["output"]


def test_the_answered_example_equals_the_spec_fixture_apart_from_the_placeholder_digest():
    mine = drop_none(json.loads(run_case(load_case(EXAMPLES / "case01_answered_experimental.synthetic.json")).output.model_dump_json()))
    diff = differences(mine, drop_none(spec_output("example_answered")))
    assert [d[0] for d in diff] == [
        "/provenance/uniprot_seq_sha256"
    ]  # the spec holds a zero placeholder; this one is the real digest of the synthetic sequence
    assert diff[0][2] == "0" * 64


def test_the_abstained_example_equals_the_spec_fixture_apart_from_four_named_differences():
    mine = drop_none(json.loads(run_case(load_case(EXAMPLES / "case02_stop_low_confidence_model.synthetic.json")).output.model_dump_json()))
    diff = differences(mine, drop_none(spec_output("example_abstained")))
    assert sorted(d[0] for d in diff) == [
        "/gate/message",  # the window of the region (82 to 94 here, 60 to 120 in the spec): the spec's window rule is not given
        "/gate/next_evidence[0]/detail",  # the same window
        "/provenance/uniprot_seq_sha256",  # placeholder digest in the spec
        "/structure/confidence/flags",  # the spec fixture omits no_ligands_modelled although its section 4 step 3 and section 7 require it (spec conflict)
    ]
    assert mine["structure"]["confidence"]["p"] == 0.12 and mine["structure"]["confidence"]["p_lower"] == 0.04
    assert "no_ligands_modelled" in mine["structure"]["confidence"]["flags"]


def test_every_golden_output_is_a_valid_s10_output_and_the_trace_holds_no_contract_field():
    for path in sorted((EXAMPLES / "golden").glob("*.golden.json")):
        doc = json.loads(path.read_text(encoding="utf-8"))
        assert set(doc) == {"output", "trace"}
        S10Output.model_validate(doc["output"])


# ----------------------------------------------------------------- domain and numbering stops
def test_a_non_human_target_stops_as_out_of_domain_with_no_structure_and_no_site():
    out = run(input_kw={}, evidence_kw={"uniprot": UniProtRecord(accession="P0SYN1", sequence=SEQ, retrieved=date(2026, 6, 24), taxid=10090)}).output
    assert out.gate.answered is False and out.gate.reason == "input_out_of_domain" and out.gate.stopped_at == "structure"
    assert out.structure is None and out.sites == []
    assert "human UniProt accession" in out.gate.message and out.gate.message.endswith("Research use only; not clinical advice.")


def test_a_protein_shorter_than_sixteen_residues_is_out_of_domain():
    short = UniProtRecord(accession="P0SYN1", sequence=AA20[:15], retrieved=date(2026, 6, 24))
    assert run(residues=[query(3, ref="D")], evidence_kw={"uniprot": short}).output.gate.reason == "input_out_of_domain"
    ok = UniProtRecord(accession="P0SYN1", sequence=AA20[:16] + "A", retrieved=date(2026, 6, 24))
    assert run(residues=[query(3, ref="D")], evidence_kw={"uniprot": ok}).output.gate.reason != "input_out_of_domain"


def test_a_caller_sequence_that_differs_from_uniprot_is_out_of_domain_until_the_owner_decides_d9():
    stopped = run(input_kw={}, residues=[query(75)]).output  # baseline: no caller sequence
    assert stopped.gate.reason != "input_out_of_domain"
    inp = make_input([query(75)]).model_copy(update={"target": make_input().target.model_copy(update={"sequence_sha256": "ab" * 32})})
    assert run_s10(inp, evidence(), registry()).output.gate.reason == "input_out_of_domain"


def test_evidence_for_another_protein_is_a_caller_error_not_a_stop():
    other = UniProtRecord(accession="P0SYN9", sequence=SEQ, retrieved=date(2026, 6, 24))
    with pytest.raises(ValueError, match="different UniProt accession"):
        run(evidence_kw={"uniprot": other})


def test_a_query_that_disagrees_with_the_reference_sequence_stops_before_any_structure_is_chosen():
    result = run(residues=[query(75, ref="W")], evidence_kw={"pdb_candidates": [pdb(rows=[row(75)])]})
    gate = result.output.gate
    assert gate.detail_code == "variant_residue_mismatch" and gate.reason == "ambiguous_mapping" and result.output.structure is None
    assert any(n.kind == "numbering_check" for n in gate.next_evidence)
    assert "reference sequence disagrees" in result.trace["notes"][0]


def test_a_position_beyond_the_sequence_is_a_mismatch_not_an_exception():
    result = run(residues=[query(75).model_copy(update={"position": 999})])
    assert result.output.gate.detail_code == "variant_residue_mismatch"


# ----------------------------------------------------------------- retrieval first
def test_an_experimental_entry_is_used_when_a_confident_model_also_exists_and_the_model_is_listed_as_not_needed():
    result = run(evidence_kw={"pdb_candidates": [pdb(rows=[row(75)])], "afdb_candidates": [afdb()]})
    out = result.output
    assert out.structure.source == "pdb" and out.structure.tier == "E1" and out.structure.confidence.estimand == "experimental_observed"
    assert any("not needed, an experimental entry of tier E1 covers the residue" in r for r in out.structure.rejected)


def test_a_model_is_used_when_no_experimental_entry_covers_the_residue():
    out = run(evidence_kw={"pdb_candidates": [pdb(rows=[row(75, observed=False)])], "afdb_candidates": [afdb(plddt=lambda i: 97.0)]}).output
    assert out.structure.source == "afdb" and out.structure.tier == "M"
    assert out.structure.confidence.estimand == "p_local_lddt_ge_tau" and out.structure.confidence.tau == 0.7
    assert "no_ligands_modelled" in out.structure.confidence.flags
    assert any("has no coordinates" in r for r in out.structure.rejected)


def test_a_residue_without_any_structure_stops_with_no_structure_and_names_what_would_resolve_it():
    gate = run(evidence_kw={}).output.gate
    assert gate.detail_code == "no_structure" and gate.reason == "no_evidence_found"
    assert "What would resolve it:" in gate.message and gate.next_evidence


def test_a_protein_too_long_to_predict_is_named_when_nothing_covers_the_residue():
    long_sequence = (AA20 * 60)[:1100]
    record = UniProtRecord(accession="P0SYN1", sequence=long_sequence, retrieved=date(2026, 6, 24))
    result = run(residues=[query(75, ref=long_sequence[74])], evidence_kw={"uniprot": record})
    assert result.output.gate.detail_code == "coverage_gap_unpredictable" and result.output.gate.reason == "sequence_too_long"
    assert (
        run_s10(make_input([query(75, ref=long_sequence[74])], allow_prediction=False), evidence(uniprot=record), registry()).output.gate.detail_code
        == "no_structure"
    )


# ----------------------------------------------------------------- structural confidence
def test_a_low_confidence_model_stops_at_the_structure_stage_and_leaves_sites_unresolved():
    result = run(evidence_kw={"afdb_candidates": [afdb(plddt=lambda i: 38.5)]})
    out = result.output
    assert out.gate.detail_code == "low_structural_confidence" and out.gate.stopped_at == "structure" and out.sites == []
    assert out.structure.confidence.p == 0.12 and out.structure.confidence.p_lower is not None and out.structure.confidence.p_lower < 0.9
    assert "No binding-site ranking, docking or screening step was run." in out.gate.message
    assert [c.estimand for c in result.calibrators_used] == ["p_local_lddt_ge_tau"]  # the site calibrator is never applied to a run that failed C1


@pytest.mark.parametrize("plddt", [0.0, 12.5, 30.0, 38.5, 45.0, 49.9])
def test_every_window_under_fifty_stops_whatever_the_calibrator_says(plddt):
    """Spec section 8, acceptance test 2: a residue with window-mean pLDDT under 50 and no experimental coverage always stops."""
    out = run(evidence_kw={"afdb_candidates": [afdb(plddt=lambda i: plddt)]}).output
    assert out.gate.answered is False and out.gate.stopped_at == "structure" and out.sites == []
    assert "disordered_region" in out.structure.confidence.flags and out.gate.detail_code in ("low_structural_confidence", "disordered_region")


def test_a_stop_from_the_plddt_floor_alone_says_so_instead_of_asking_for_more_than_the_bound_has():
    """VER16-24: at alpha 0.99 the budget needs 0.01 and the bound is 0.10, so the budget is met and the floor is what stops the run."""
    out = run(evidence_kw={"afdb_candidates": [afdb(plddt=lambda i: 30.0)]}, input_kw={"alpha": 0.99}).output
    conf = out.structure.confidence
    assert conf.p_lower is not None and conf.p_lower >= 0.01 and "disordered_region" in conf.flags
    assert out.gate.detail_code == "low_structural_confidence" and out.gate.stopped_at == "structure" and out.sites == []  # the stop itself is unchanged
    assert "needs at least 0.01" not in out.gate.message
    assert "which meets your error budget (at least 0.01), but the window-mean pLDDT" in out.gate.message
    assert "under the floor of 50 that this step applies at any error budget. No binding-site ranking" in out.gate.message
    assert out.gate.message.endswith("Research use only; not clinical advice.") and "What would resolve it:" in out.gate.message


def test_the_floor_named_in_the_message_is_the_configured_floor():
    out = run_s10(
        make_input([query(75)], alpha=0.99), evidence(afdb_candidates=[afdb(plddt=lambda i: 55.0)]), registry(), cfg=S10Config(disorder_plddt=60.0)
    ).output
    assert "disordered_region" in out.structure.confidence.flags and "under the floor of 60 that this step applies" in out.gate.message


def test_a_stop_that_the_error_budget_also_causes_keeps_the_exact_spec_sentence():
    out = run(evidence_kw={"afdb_candidates": [afdb(plddt=lambda i: 30.0)]}).output  # alpha 0.10: the bound is 0.02 and the budget needs 0.90
    assert out.structure.confidence.p_lower < 0.90 and "disordered_region" in out.structure.confidence.flags
    assert "(conservative bound 0.02), and your error budget needs at least 0.90. No binding-site ranking" in out.gate.message
    assert "floor" not in out.gate.message


def test_the_gate_compares_the_lower_bound_not_the_point_estimate():
    # pLDDT 90 gives p = 0.93 and p_lower = 0.91: it passes at alpha 0.10 (needs 0.90) and stops at alpha 0.05 (needs 0.95), with the same numbers
    base = {"afdb_candidates": [afdb(plddt=lambda i: 90.0)]}
    loose = run(evidence_kw=base, input_kw={"alpha": 0.10}).output
    strict = run(evidence_kw=base, input_kw={"alpha": 0.05}).output
    assert loose.structure.confidence.p == strict.structure.confidence.p
    assert loose.structure.confidence.p_lower is not None and loose.structure.confidence.p_lower >= 0.90
    assert strict.gate.detail_code == "low_structural_confidence"


def test_a_multi_residue_query_is_as_reliable_as_its_weakest_residue():
    def plddt(i):
        return 95.0 if i < 70 else 40.0

    one = run(evidence_kw={"afdb_candidates": [afdb(plddt=plddt)]}, residues=[query(30)]).output
    two = run(evidence_kw={"afdb_candidates": [afdb(plddt=plddt)]}, residues=[query(30), query(75)]).output
    assert one.gate.answered or one.gate.stopped_at == "site"  # the first residue alone passes C1
    assert two.gate.detail_code in ("low_structural_confidence", "disordered_region") and two.structure.confidence.p < one.structure.confidence.p


def test_without_a_calibrator_the_run_stops_and_the_message_says_not_available_instead_of_inventing_numbers():
    result = run(evidence_kw={"afdb_candidates": [afdb()]}, reg=CalibratorRegistry())
    gate, conf = result.output.gate, result.output.structure.confidence
    assert gate.detail_code in ("low_structural_confidence", "disordered_region") and conf.p is None and conf.p_lower is None and conf.calibration_id is None
    assert "not available" in gate.message


def test_a_disordered_window_without_any_calibrated_number_is_named_disordered_region():
    result = run(evidence_kw={"afdb_candidates": [afdb(plddt=lambda i: 30.0)]}, reg=CalibratorRegistry())
    assert result.output.gate.detail_code == "disordered_region" and "disordered_region" in result.output.structure.confidence.flags


def test_a_short_sequence_model_carries_the_short_sequence_flag():
    short = UniProtRecord(accession="P0SYN1", sequence=SEQ[:60], retrieved=date(2026, 6, 24))
    out = run(residues=[query(30)], evidence_kw={"uniprot": short, "afdb_candidates": [afdb(length=60, plddt=lambda i: 97.0)]}).output
    assert "short_sequence" in out.structure.confidence.flags


# ----------------------------------------------------------------- sites
def with_ligand_site(**kw):
    contact = LigandContact(entry_id="0SYN:A", released=date(2024, 3, 13), ligand_id="LIG", contact_residues=[74, 75, 76])
    base = {"pdb_candidates": [pdb(rows=[row(p) for p in range(60, 90)])], "ligand_contacts": [contact], "ligand_exclusion": []}
    base.update(kw)
    return base


def test_an_observed_ligand_site_answers_the_gate_and_carries_no_probability():
    out = run(evidence_kw=with_ligand_site()).output
    assert out.gate.answered and [s.basis for s in out.sites] == ["observed_ligand"]
    assert out.sites[0].p_site is None and out.sites[0].ligands_seen == ["LIG"] and out.sites[0].contains_query == [75]
    assert out.structure.residues[0].in_site_ranks == [1]


def test_without_an_exclusion_list_observed_ligand_sites_are_withheld():
    out = run(evidence_kw=with_ligand_site(ligand_exclusion=None)).output
    assert out.sites == [] and out.gate.detail_code == "no_site_above_threshold" and out.gate.stopped_at == "site"


def test_a_curated_feature_makes_a_site_with_its_own_basis():
    out = run(evidence_kw={"pdb_candidates": [pdb(rows=[row(75)])], "curated_features": [CuratedFeature(feature_type="binding", residues=[75, 76])]}).output
    assert [s.basis for s in out.sites] == ["uniprot_curated"] and out.gate.answered


def test_no_pocket_records_means_the_detectors_did_not_run_and_that_is_never_read_as_no_site():
    result = run(evidence_kw={"pdb_candidates": [pdb(rows=[row(75)])]})
    out = result.output
    assert out.gate.detail_code == "no_site_above_threshold" and out.sites == []
    assert "detectors_not_run" in out.provenance.contamination_flags
    assert any("did not run" in n for n in result.trace["notes"])


def test_a_detector_pocket_is_calibrated_and_ranked_by_its_lower_bound():
    pockets = [
        PocketRecord(pocket_id="p1", detector="p2rank", native_score=15.0, residues=[74, 75, 76]),
        PocketRecord(pocket_id="p2", detector="p2rank", native_score=6.1, residues=[40, 41, 42]),
    ]
    out = run(evidence_kw={"pdb_candidates": [pdb(rows=[row(75)])], "pockets": pockets}, input_kw={"alpha": 0.5}).output
    assert [s.basis for s in out.sites] == ["detector_single", "detector_single"]
    assert out.sites[0].p_site_lower >= out.sites[1].p_site_lower and out.sites[0].detectors == {"p2rank": 15.0}
    assert out.sites[0].calibration_id == "SYN-CAL-SITE-0"


def test_a_pocket_predicted_by_a_co_fold_is_excluded_from_the_ranking():
    pockets = [PocketRecord(pocket_id="x", detector="p2rank", native_score=15.0, residues=[74, 75], origin="predicted_pose")]
    out = run(evidence_kw={"pdb_candidates": [pdb(rows=[row(75)])], "pockets": pockets}).output
    assert out.sites == []


def test_target_level_mode_has_no_residue_of_interest_and_still_resolves_sites():
    out = run(
        residues=[], evidence_kw={"pdb_candidates": [pdb(rows=[])], "curated_features": [CuratedFeature(feature_type="active_site", residues=[10])]}
    ).output
    assert out.gate.answered and out.structure.residues == [] and out.sites[0].contains_query == []


def test_target_level_mode_with_only_a_model_uses_the_pocket_residues_as_the_region_to_check():
    pockets = [PocketRecord(pocket_id="p1", detector="p2rank", native_score=15.0, residues=[74, 75, 76])]
    out = run(residues=[], evidence_kw={"afdb_candidates": [afdb(plddt=lambda i: 97.0)], "pockets": pockets}).output
    assert out.structure.tier == "M" and out.structure.confidence.p is not None


def test_a_stop_never_carries_a_site_list_that_could_be_read_as_no_site():
    for evidence_kw in ({}, {"afdb_candidates": [afdb(plddt=lambda i: 38.5)]}):
        out = run(evidence_kw=evidence_kw).output
        assert not out.gate.answered and out.gate.stopped_at == "structure" and out.sites == []


# ----------------------------------------------------------------- as-of mode, licence and the user's structure
def test_an_entry_released_after_the_as_of_date_is_never_chosen_and_is_named():
    late = pdb(released=date(2026, 7, 2), rows=[row(75)])
    out = run(evidence_kw={"pdb_candidates": [late]}).output
    assert out.structure is None and out.gate.detail_code == "no_structure"
    result = run(evidence_kw={"pdb_candidates": [late, pdb("0SYN:B", rank=2, rows=[row(75)])]})
    assert result.output.structure.entry_id == "0SYN:B" and any("after knowledge_asof" in r for r in result.output.structure.rejected)


def test_a_model_created_after_the_as_of_date_is_used_but_marked_approximate():
    out = run(evidence_kw={"afdb_candidates": [afdb(created=date(2026, 8, 1), plddt=lambda i: 97.0)]}).output
    assert out.provenance.asof_exact is False and "asof_approximate" in out.structure.confidence.flags


def test_a_user_upload_is_class_d_tainted_and_listed_in_the_provenance():
    inp = make_input([query(75)], user_structure={"file_ref": "up-1", "origin": "alphafold_server"})
    out = run_s10(inp, evidence(user_candidate=user("up-1")), registry()).output
    assert out.structure.source == "user_upload" and out.structure.tier == "U" and out.provenance.licence_class == "D"
    assert out.provenance.use_restrictions == ["no_docking_screening"]


def test_an_af3_weights_upload_carries_both_taints():
    inp = make_input([query(75)], user_structure={"file_ref": "up-1", "origin": "af3_weights"})
    out = run_s10(inp, evidence(user_candidate=user("up-1")), registry()).output
    assert out.provenance.use_restrictions == ["no_docking_screening", "no_healthcare_decisions"]


def test_the_run_is_deterministic():
    kw = {"pdb_candidates": [pdb(rows=[row(75)])], "afdb_candidates": [afdb()]}
    assert run(evidence_kw=kw).output == run(evidence_kw=kw).output
