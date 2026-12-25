"""The worked example of S11 section 2 and its four scenarios (SYNTHETIC), plus the lane, as-of, direction and abstention rules of sections 4 to 6."""

import copy

import pytest
from genoarch_compounds import ChemblTargetRecord, StageDenied, StageFailed
from genoarch_compounds.models import S11Output

from .helpers import GENE, keep_rows, rows_of, run_doc, run_one, s11_doc


def listed(out):
    return [(r.compound.parent_chembl, r.tier, r.activity.n_independent_documents) for r in out.compounds]


def test_the_worked_example_matches_the_spec_table():
    out = run_one()
    assert out.decision == "ranked"
    assert listed(out) == [("SYN-A", "T1", 3), ("SYN-B", "T1", 2), ("SYN-I", "T3", 2)]
    a = out.compounds[0]
    assert a.activity.median_pchembl == 7.8 and a.activity.mad == 0.2 and a.maturity.max_phase == 4
    assert a.maturity.us.application == "NDA000001" and a.maturity.us.first_approval == "2005-03-01"
    assert a.activity.p_repro is None  # calibration is not built: S11 B10 needs ChEMBL release archives
    assert [(r.compound.parent_chembl, r.activity.p_noise) for r in out.below_floor] == [("SYN-D", 0.537)]
    assert {(e.compound, e.why) for e in out.excluded} == {
        ("SYN-C", "direction_opposed"),
        ("SYN-E", "validity_flag"),
        ("SYN-F", "after_asof"),
        ("SYN-G", "not_a_measurement"),
        ("SYN-H", "variant_specific"),
    }
    assert [(c.compound.parent_chembl, c.tier) for c in out.context] == [("SYN-J", "T4")]
    assert out.stats == {"rows_in": 14, "rows_kept": 10, "duplicate_rows_collapsed": 1}


def test_a_bindingdb_copy_of_a_chembl_row_collapses_to_one_document():
    out = run_one()
    syn_a = out.compounds[0]
    keys = sorted({e.doc_key for e in syn_a.evidence})
    assert keys == ["doi:10.0000/syn.d1", "doi:10.0000/syn.d2", "doi:10.0000/syn.d3"]
    assert len(syn_a.evidence) == 4 and syn_a.activity.n_independent_documents == 3


def test_share_alike_lane_off_removes_every_class_c_field_and_never_reads_it_as_absence():
    out = run_one(lambda d: d["input"]["params"].update(share_alike_panel=False))
    assert out.lanes["share_alike"] == "OFF_LICENCE" and out.watermark is None and not out.run_flags.licence_taint
    assert [(r.compound.parent_chembl, r.tier, r.activity.n_independent_documents) for r in out.compounds] == [("SYN-A", "T3", 1)]
    # the mechanism rows are ChEMBL-derived (class C): with the lane off the direction is unknown and no phase is shown, but Drugs@FDA (class A) still speaks
    assert out.compounds[0].direction_match == "unknown" and out.compounds[0].maturity.max_phase is None
    assert out.compounds[0].maturity.us.application == "NDA000001"
    assert all(item.licence_class != "C" for row in out.compounds + out.below_floor + out.context for item in row.evidence)
    assert out.context == []


def test_share_alike_lane_on_carries_the_watermark_and_the_taint_flag():
    out = run_one()
    assert out.watermark and "share-alike" in out.watermark and out.run_flags.licence_taint


def test_no_measured_actives_has_zero_compound_rows_and_the_exact_message():
    out = run_one(lambda d: d["lane_inputs"][GENE].update(activity_rows=[]))
    assert out.decision == "abstain" and out.compounds == [] and out.below_floor == []
    a = out.abstentions[0]
    assert (a.reason, a.detail_code) == ("no_evidence_found", "NO_MEASURED_ACTIVES")
    assert a.message.startswith(
        "No measured activity of a small molecule against GENE_X (P00000) clears this platform's evidence rules "
        "in the sources searched (bindingdb, chembl, pubchem, as of"
    )
    assert "as of 2022-01-01" in a.message and "4 approved or clinical-stage drugs" in a.message and a.message.endswith("not a treatment recommendation.")
    assert len(a.resolves_with) == 5
    assert out.negative_evidence[0].status == "CONFIRMED_ABSENT"
    assert [c.compound.parent_chembl for c in out.context] == ["SYN-A", "SYN-B", "SYN-I", "SYN-J"]  # the opposed SYN-C is excluded and named, not listed
    assert [(e.compound, e.why) for e in out.excluded] == [("SYN-C", "direction_opposed")]


def test_no_actives_with_the_share_alike_lane_off_is_not_assessed_licence_and_not_absence():
    def edit(d):
        d["input"]["params"]["share_alike_panel"] = False
        keep_rows(d, {"SYN-C"})

    out = run_one(edit)
    assert out.abstentions[0].detail_code == "NOT_ASSESSED_LICENCE" and out.abstentions[0].reason == "licence_forbids"
    assert out.negative_evidence[0].status == "NOT_ASSESSED_LICENCE"


def test_only_opposed_rows_give_direction_all_opposed():
    out = run_one(lambda d: keep_rows(d, {"SYN-C"}))
    assert [a.detail_code for a in out.abstentions] == ["DIRECTION_ALL_OPPOSED"] and out.compounds == []
    assert [(e.compound, e.why) for e in out.excluded] == [("SYN-C", "direction_opposed")]


def test_only_sub_floor_rows_give_evidence_floor_not_met_and_show_them_unranked():
    out = run_one(lambda d: keep_rows(d, {"SYN-D"}))
    a = out.abstentions[0]
    assert (a.detail_code, a.reason) == ("EVIDENCE_FLOOR_NOT_MET", "below_threshold")
    assert [r.compound.parent_chembl for r in out.below_floor] == ["SYN-D"] and out.below_floor[0].tier is None and out.compounds == []


def test_a_single_document_with_two_standard_types_is_one_document_not_two_hits():
    """S11 section 5 live example (SPG11): one 2018 document, two standard types of one assay: the document rule gives EVIDENCE_FLOOR_NOT_MET."""

    def edit(d):
        doc = {"doi": "10.0000/syn.spg"}
        base = {"source": "chembl", "compound": "SYN-K", "document": doc, "year": 2018, "assay": "asx", "licence_class": "C", "pin": "SYN-CHEMBL-1"}
        d["lane_inputs"][GENE]["activity_rows"] = [
            dict(base, ref="k1", standard_type="Kd", relation="=", pchembl=6.16),
            dict(base, ref="k2", standard_type="EC50", relation="=", pchembl=6.02),
        ]

    out = run_one(edit)
    assert out.abstentions[0].detail_code == "EVIDENCE_FLOOR_NOT_MET"
    assert out.below_floor[0].activity.n_independent_documents == 1 and out.stats["rows_kept"] == 2


def test_upstream_abstention_skips_the_stage():
    def edit(d):
        ta = d["input"]["targets"][0]["target_assessment"]
        ta.update(decision="abstain", direction="undetermined")
        ta["handoff"]["s11"].update(mode="none", direction=None)

    out = run_one(edit)
    assert out.decision == "abstain" and out.abstentions[0].reason == "upstream_abstained" and out.abstentions[0].detail_code == "NO_DIRECTION"
    assert out.compounds == [] and set(out.lanes.values()) == {"OFF_PARAM"}


def test_no_modality_that_needs_a_compound_gives_not_applicable():
    out = run_one(lambda d: d["input"]["targets"][0]["target_assessment"]["modalities"].update(supported=["augment_or_replace", "redirect_splicing"]))
    assert out.decision == "not_applicable" and out.compounds == [] and out.abstentions == []


@pytest.mark.parametrize("row", ["total_reduction", "potentiate_correct_readthrough", "substrate_or_pathway_offset"])
def test_each_compound_modality_row_lets_the_stage_run(row):
    out = run_one(lambda d: d["input"]["targets"][0]["target_assessment"]["modalities"].update(supported=[row]))
    assert out.decision == "ranked"


def test_an_increase_direction_flips_which_actions_are_opposed():
    def edit(d):
        ta = d["input"]["targets"][0]["target_assessment"]
        ta["direction"] = "increase"
        ta["handoff"]["s11"]["direction"] = "increase"

    out = run_one(edit)
    opposed = {e.compound for e in out.excluded if e.why == "direction_opposed"}
    assert {"SYN-A", "SYN-B"} <= opposed and "SYN-C" not in opposed


def test_as_of_uses_the_year_and_excludes_the_boundary_year():
    def edit(d):
        for r in rows_of(d):
            if r["ref"] == "r10":
                r["year"] = 2021  # the year before the as-of year: now kept
            if r["ref"] == "r6":
                r["year"] = 2022  # the as-of year itself: excluded

    out = run_one(edit)
    assert ("r6@chembl", "after_asof") in {(e.ref, e.why) for e in out.excluded}
    assert "SYN-F" in {r.compound.parent_chembl for r in out.compounds + out.below_floor}


def test_no_evidence_year_reaches_the_as_of_year_in_any_listed_row():
    out = run_one()
    assert all(item.year < 2022 for row in out.compounds + out.below_floor for item in row.evidence if item.year)


def test_without_an_as_of_date_the_run_says_none():
    out = run_one(lambda d: d["input"].update(as_of=None))
    assert out.run_flags.asof_exactness == "none"
    assert out.compounds[0].maturity.us.status == "Prescription"  # no as-of: the marketing status is shown as recorded


def test_with_an_as_of_date_the_marketing_status_is_status_not_asof():
    out = run_one()
    assert out.compounds[0].maturity.us.status == "status_not_asof" and out.run_flags.asof_exactness == "approximate"
    assert run_one(asof_mode="exact").run_flags.asof_exactness == "exact"


def test_a_refused_as_of_mode_denies_the_stage_and_a_bad_mode_is_an_error():
    with pytest.raises(StageDenied) as caught:
        run_one(asof_mode="refused")
    assert caught.value.kind == "denied" and caught.value.reason == "stage_denied"
    with pytest.raises(ValueError):
        run_one(asof_mode="whenever")


def test_an_approval_dated_after_the_as_of_date_is_not_shown():
    out = run_one(lambda d: d["input"].update(as_of="2004-12-31"))
    assert all(r.maturity.us is None for r in out.compounds + out.context + out.below_floor)


def test_pubchem_rows_need_the_pubchem_parameter():
    out = run_one(lambda d: d["input"]["params"].update(pubchem=False))
    assert ("r8@pubchem", "lane_off_param") in {(e.ref, e.why) for e in out.excluded} and out.below_floor == []


def test_human_only_drops_non_human_rows_and_without_it_they_are_flagged():
    def edit(d):
        for r in rows_of(d):
            if r["ref"] == "r4":
                r["organism"] = "Cavia porcellus"

    out = run_one(edit)
    syn_a = out.compounds[0]
    assert "non_human_system" in syn_a.activity.flags and out.decision == "ranked_with_flags"

    def edit_human(d):
        edit(d)
        d["input"]["params"]["human_only"] = True

    strict = run_one(edit_human)
    assert ("r4@bindingdb", "non_human_system") in {(e.ref, e.why) for e in strict.excluded}
    assert strict.compounds[0].activity.n_independent_documents == 2 and not strict.compounds[0].activity.flags


def test_a_weak_mechanism_row_is_flagged_and_the_decision_carries_flags():
    def edit(d):
        for m in d["lane_inputs"][GENE]["mechanisms"]:
            if m["compound"] == "SYN-B":
                m["mechanism_refs"] = ["DAILYMED:SYN-0001"]

    out = run_one(edit)
    assert out.decision == "ranked_with_flags"
    assert [r.compound.parent_chembl for r in out.compounds if r.mechanism_flags] == ["SYN-B"]


def test_a_lane_error_with_other_rows_gives_ranked_with_flags_and_a_typed_negative():
    out = run_one(lambda d: d["lane_inputs"][GENE].update(lane_errors=["open"]))
    assert out.lanes["open"] == "ERROR" and out.decision == "ranked_with_flags"
    assert out.negative_evidence[0].status == "PRESENT"


def test_a_lane_error_with_nothing_else_fails_the_stage_and_is_never_absence():
    def edit(d):
        d["lane_inputs"][GENE].update(activity_rows=[], lane_errors=["open"])

    with pytest.raises(StageFailed) as caught:
        run_one(edit)
    assert caught.value.kind == "failed" and "never read as absence" in caught.value.message


def test_an_error_reported_for_a_lane_that_is_off_is_ignored():
    out = run_one(lambda d: (d["input"]["params"].update(share_alike_panel=False), d["lane_inputs"][GENE].update(lane_errors=["share_alike"])))
    assert out.lanes["share_alike"] == "OFF_LICENCE"


def test_display_only_lanes_are_off_by_default_and_listed_as_t5_when_on():
    def edit(d):
        lane = d["lane_inputs"][GENE]
        lane["pathway_paths"] = [{"to_protein": "SYN-PROT-2", "hops": 2, "sign_agreement": "agrees", "compound": "SYN-L", "pin": "SYN-REACTOME-1"}]
        lane["predictions"] = [
            {"compound": "SYN-M", "kg_cutoff": "2021-06-01", "source_ref": "pred-1", "pin": "SYN-KG-1"},
            {"compound": "SYN-N", "kg_cutoff": "2023-01-01", "source_ref": "pred-2", "pin": "SYN-KG-1"},
        ]
        lane["signature_hits"] = [{"compound": "SYN-O", "permutation_null_exceeded": False, "pin": "SYN-SIG-1"}]
        d["input"]["targets"][0]["signature"] = {
            "up": ["ENSG_SYN_Y"],
            "down": ["ENSG_SYN_Z"],
            "tissue": "SYN_TISSUE",
            "n_case": 3,
            "n_control": 5,
            "source": "user",
        }

    off = run_one(edit)
    assert [r.tier for r in off.compounds if r.tier == "T5"] == [] and off.lanes["graph"] == "OFF_PARAM" and off.lanes["signature"] == "OFF_PARAM"

    def on(d):
        edit(d)
        d["input"]["params"].update(graph_lane=True, signature_lane=True)

    out = run_one(on)
    t5 = [r for r in out.compounds if r.tier == "T5"]
    assert [r.compound.parent_chembl for r in t5] == ["SYN-L", "SYN-M", "SYN-O"] and all(r.activity is None for r in t5)
    assert out.lanes["graph"] == "RAN" and out.lanes["signature"] == "RAN"
    assert ("SYN-N", "kg_cutoff_after_asof") in {(e.compound, e.why) for e in out.excluded}  # a snapshot newer than the as-of date is refused
    assert "hops=2" in t5[0].evidence[0].ref and "sign=agrees" in t5[0].evidence[0].ref and "kg_cutoff=2021-06-01" in t5[1].evidence[0].ref
    assert [r.tier for r in out.compounds[:3]] == ["T1", "T1", "T3"]  # display-only rows come after the evidence tiers
    # every display-only row carries a source pin, a licence class and (for a knowledge-graph prediction) the year of its cutoff; none has a probability
    assert all(e.pin and e.licence_class for r in t5 for e in r.evidence)
    assert t5[1].evidence[0].year == 2021 and t5[0].evidence[0].year is None


def test_t5_rows_alone_never_make_a_ranked_list():
    def edit(d):
        d["lane_inputs"][GENE].update(
            activity_rows=[],
            pathway_paths=[{"to_protein": "SYN-PROT-2", "hops": 1, "sign_agreement": "unsigned", "compound": "SYN-L", "pin": "SYN-REACTOME-1"}],
        )
        d["input"]["params"].update(graph_lane=True)

    out = run_one(edit)
    assert (
        out.decision == "abstain" and out.compounds == [] and [(c.compound.parent_chembl, c.tier) for c in out.context if c.tier == "T5"] == [("SYN-L", "T5")]
    )


def test_target_resolution_excludes_family_and_complex_targets_and_abstains_with_ambiguous_mapping():
    doc = s11_doc()
    records = {
        GENE: [
            ChemblTargetRecord(target_chembl_id="SYN-T1", target_type="protein_family", component_accessions=["P00000", "P11111"]),
            ChemblTargetRecord(target_chembl_id="SYN-T2", target_type="protein_complex", component_accessions=["P00000"]),
        ]
    }
    out = run_doc(doc, target_records=records)[0]
    assert out.decision == "abstain" and out.abstentions[0].reason == "ambiguous_mapping" and out.abstentions[0].detail_code == "NO_SINGLE_PROTEIN_TARGET"
    records[GENE].append(ChemblTargetRecord(target_chembl_id="SYN-T3", target_type="single_protein", component_accessions=["P00000"]))
    assert run_doc(doc, target_records=records)[0].decision == "ranked"


def test_reruns_are_byte_identical_and_independent_of_row_order():
    first = run_one().model_dump_json()
    assert run_one().model_dump_json() == first

    def shuffle(d):
        d["lane_inputs"][GENE]["activity_rows"].reverse()
        d["lane_inputs"][GENE]["mechanisms"].reverse()

    assert run_one(shuffle).model_dump_json() == first


def test_every_target_needs_its_lane_inputs():
    doc = s11_doc()
    doc["lane_inputs"] = {}
    with pytest.raises(KeyError):
        run_doc(doc)


def test_the_output_model_enforces_its_invariants():
    base = run_one().model_dump(mode="json")
    for edit, rule in (
        (lambda d: d["compounds"][0].update(direction_match="opposed"), "S11-02"),
        (lambda d: d["compounds"][0].update(tier=None), "S11-03"),
        (lambda d: d["compounds"][0]["activity"].update(earliest_year=2022), "S11-04"),
        (lambda d: d.update(abstentions=[{"reason": "no_evidence_found", "detail_code": "X", "message": "m", "resolves_with": []}]), "S11-05"),
        (lambda d: d.update(compounds=[], decision="ranked"), "S11-06"),
        (lambda d: d.update(compounds=[], decision="abstain"), "S11-07"),
        (lambda d: d["lanes"].update(share_alike="OFF_LICENCE"), "S11-08"),
        (lambda d: d["lanes"].pop("signature"), "S11-01"),
    ):
        bad = copy.deepcopy(base)
        edit(bad)
        with pytest.raises(ValueError, match=rule):
            S11Output.model_validate(bad)


def test_distinct_documents_equal_n_independent_documents_for_every_row():
    # S11 acceptance test 2, on the fixture (one target here; the spec's 50 real targets need live data)
    out = run_one()
    rows = [r for r in out.compounds + out.below_floor if r.activity is not None]
    assert rows
    for row in rows:
        assert len({e.doc_key for e in row.evidence}) == row.activity.n_independent_documents, row.compound.parent_chembl


def test_no_listed_row_is_opposed_and_no_evidence_reaches_the_as_of_year():
    # S11 acceptance test 5, on the fixture
    out = run_one()
    assert all(r.direction_match != "opposed" for r in out.compounds + out.below_floor + out.context)
    assert all(e.year is None or e.year < 2022 for r in out.compounds + out.below_floor for e in r.evidence)
