"""Flag assembly over SYNTHETIC replay fixtures: direction, gaps, licence classes, as-of mode and the rule of each module."""

from __future__ import annotations

import copy

from genoarch_safety import screen
from genoarch_safety.fixtures import worked_example_bodies

from .helpers import one_subject_input, with_bodies, worked_result

GENE_C, SYNTHAMIDE, GENE_D = 0, 1, 2


def run(index, overrides=None, *, as_of=None, **changes):
    inp = one_subject_input(index, **({"as_of": as_of} if as_of else {}), **changes)
    return screen(inp, with_bodies(inp, overrides or {}, as_of=as_of)).outputs[0]


def body(name, key):
    return copy.deepcopy(worked_example_bodies()[(name, key)][1])


def kinds(out):
    return [f.kind for f in out.flags]


def coverage(out):
    return {c.source: c for c in out.coverage}


# ------------------------------------------------------------ the worked example


def test_gene_c_flags_by_kind_and_level():
    out = worked_result().outputs[GENE_C]
    assert [(f.id, f.kind, f.evidence_level) for f in out.flags] == [
        ("F01", "lof_constraint", "EV3"),
        ("F02", "haploinsufficiency", "EV3"),
        ("F04", "ko_phenotype", "EV5"),
        ("F05", "expression_vital", "EV5"),
        ("F06", "ot_safety_event", "EV5"),
    ]
    assert [(n.id, n.kind) for n in out.not_applicable_flags] == [("F03", "triplosensitivity")]
    assert out.summary.by_level == {"EV3": 2, "EV5": 3} and out.subject.direction == "decrease"


def test_synthamide_flags_and_the_two_faers_views_are_never_merged():
    out = worked_result().outputs[SYNTHAMIDE]
    assert kinds(out) == ["label_boxed", "rems_submission", "trial_stop_safety", "faers_signal", "faers_signal"]
    ot_view, raw_view = out.flags[3], out.flags[4]
    assert ot_view.source.name == "Open Targets adverseEvents (FAERS-derived)" and raw_view.source.name == "openFDA drug event"
    assert raw_view.statement.endswith("shown beside F04, never merged with it.")
    assert ot_view.counts == {"reports": 9, "ot_logLR": 23.4, "ot_criticalValue": 7.3} and raw_view.counts == {"reports": 1100, "reports_all_terms": 4000}
    assert raw_view.join == "name_only" and ot_view.join == "exact_id"
    assert out.subject.direction == "not_applicable" and out.regulatory_refs and out.regulatory_refs[0].id == "REG1"


def test_gene_d_returns_zero_flags_under_the_does_not_show_safe_headline():
    out = worked_result().outputs[GENE_D]
    assert out.flags == [] and out.summary.n_flags == 0
    assert "does not show that GENE_D is safe" in out.summary.headline and "3 of 6 assessed" in out.summary.headline
    assert out.direction_note and "none were dropped" in out.direction_note
    assert out.handoff.s15.flag_ids == [] and "ClinGen dosage sensitivity" in out.handoff.s15.coverage_gaps


def test_every_output_states_no_guarantee_spends_no_risk_and_never_abstains():
    for out in worked_result().outputs:
        assert out.status == "COMPLETED" and out.risk_ledger.guarantee == "none" and out.risk_ledger.alpha_spent is None and out.risk_ledger.stage == "S14"
        assert "ABSTAIN" not in str(out.to_dict()).upper()


def test_licence_classes_and_persistence_hold_in_every_flag():
    for out in worked_result().outputs:
        for flag in out.flags:
            assert flag.licence_class in ("A", "B", "D") and (flag.licence_class != "D" or flag.persist is False)
    assert [(f.kind, f.licence_class, f.persist) for f in worked_result().outputs[GENE_C].flags][-1] == ("ot_safety_event", "D", False)


def test_gaps_are_typed_and_listed_for_step_15():
    c = coverage(worked_result().outputs[GENE_C])
    assert c["FinnGen R12 PheWeb, gene region"].status == "NOT_ASSESSED_ERROR" and c["FinnGen R12 PheWeb, gene region"].reason == "HTTP 503"
    assert c["Mendelian-randomisation safety atlas (Ferolito26)"].status == "NOT_ASSESSABLE"
    gaps = worked_result().outputs[GENE_C].handoff.s15.coverage_gaps
    assert gaps == ["FinnGen R12 PheWeb, gene region", "Mendelian-randomisation safety atlas (Ferolito26)", "SE-GPS directional score (Duffy25)"]
    comp = coverage(worked_result().outputs[SYNTHAMIDE])
    assert comp["ChEMBL safety-assay records"].status == "NOT_ASSESSED_LICENCE" and comp["DailyMed label history"].status == "NOT_ASSESSABLE"
    assert comp["Non-US regulator labels and adverse-event systems"].reason == "Only US labels and FAERS are integrated"


def test_the_context_entry_is_labelled_population_level():
    ctx = worked_result().outputs[GENE_C].context_panel
    assert ctx and ctx[0].statement.endswith("Population-level finding; no figure for this gene follows from it.")
    assert worked_result().outputs[SYNTHAMIDE].context_panel is None and worked_result().outputs[GENE_D].context_panel is None


def test_resources_list_each_distinct_release_once_with_the_connector_timestamp():
    res = worked_result().outputs[SYNTHAMIDE].resources
    pairs = [(r.name, r.version) for r in res]
    assert len(pairs) == len(set(pairs)) and {"Open Targets Platform", "openFDA", "Drugs@FDA", "ClinicalTrials.gov"} <= {n for n, _ in pairs}
    assert [n for n, _ in pairs].count(
        "openFDA"
    ) == 2  # the label and the event endpoint each have their own release stamp (the reference example joins them in one row)
    assert {r.licence_class for r in res if r.name == "ClinicalTrials.gov"} == {"D"} and {r.licence_class for r in res if r.name == "openFDA"} == {"A"}
    assert {r.retrieved_utc for r in res} == {"2026-12-23T10:00:00Z"}


# ------------------------------------------------------------ direction


def test_an_increase_subject_moves_loss_of_function_flags_and_keeps_triplosensitivity():
    inp = one_subject_input(GENE_C)
    data = inp.model_dump(mode="json", exclude_none=True)
    data["subjects"][0]["direction"] = "increase"
    from genoarch_safety import S14Input

    inc = S14Input.model_validate(data)
    out = screen(inc, with_bodies(inc, {})).outputs[0]
    assert "triplosensitivity" in kinds(out) and "lof_constraint" not in kinds(out)
    assert {n.kind for n in out.not_applicable_flags} == {"lof_constraint", "haploinsufficiency", "ko_phenotype", "ot_safety_event"}
    assert all(n.subject_direction == "increase" for n in out.not_applicable_flags)


def test_undetermined_direction_drops_nothing():
    inp = one_subject_input(GENE_C)
    data = inp.model_dump(mode="json", exclude_none=True)
    data["subjects"][0].pop("direction")
    from genoarch_safety import S14Input

    und = S14Input.model_validate(data)
    out = screen(und, with_bodies(und, {})).outputs[0]
    assert len(out.flags) == 6 and not out.not_applicable_flags and out.direction_note and out.subject.direction == "undetermined"


# ------------------------------------------------------------ gaps


def test_clingen_without_a_record_is_not_assessable_never_no_sensitivity():
    out = run(GENE_C, {("GENE_C", "clingen"): (200, {**body("GENE_C", "clingen"), "total_rows": 0, "blocks": {"dosage": []}})})
    row = coverage(out)["ClinGen dosage sensitivity"]
    assert row.status == "NOT_ASSESSABLE" and row.reason == "no_clingen_record" and "haploinsufficiency" not in kinds(out)


def test_zero_rows_from_a_name_only_join_are_not_assessable():
    zero = {**body("SYNTHAMIDE", "faers"), "total_rows": 0, "blocks": {"reactions": []}}
    out = run(SYNTHAMIDE, {("SYNTHAMIDE", "faers"): (200, zero)})
    row = coverage(out)["openFDA drug event (FAERS)"]
    assert row.status == "NOT_ASSESSABLE" and "name-only join" in row.reason


def test_a_compound_with_no_us_record_is_not_applicable_for_the_us_sources_and_the_other_flags_remain():
    na = {"pin": "p", "released": "2026-12-23", "state": "not_applicable", "blocks": {}}
    over = {
        ("SYNTHAMIDE", k): (200, {**na, "blocks": {b: [] for b in blocks}})
        for k, blocks in (("fda_label", ("labels",)), ("drugsfda", ("submissions",)), ("faers", ("reactions",)))
    }
    out = run(SYNTHAMIDE, over)
    c = coverage(out)
    assert {c[n].status for n in ("openFDA drug label", "Drugs@FDA", "openFDA drug event (FAERS)")} == {"NOT_APPLICABLE"}
    assert kinds(out) == ["trial_stop_safety", "faers_signal"] and "openFDA drug label" not in out.handoff.s15.coverage_gaps


def test_the_trials_switch_gives_a_gap_not_silence():
    out = run(SYNTHAMIDE, params={"include_trials": False})
    row = coverage(out)["ClinicalTrials.gov"]
    assert row.status == "NOT_ASSESSABLE" and "switched off" in row.reason and "trial_stop_safety" not in kinds(out)


def test_a_response_missing_a_block_is_a_gap_and_the_other_blocks_still_make_flags():
    broken = body("GENE_C", "ot_target")
    del broken["blocks"]["mousePhenotypes"]
    out = run(GENE_C, {("GENE_C", "ot_target"): (200, broken)})
    row = coverage(out)["Open Targets target query"]
    assert row.status == "NOT_ASSESSABLE" and "mousePhenotypes" in row.reason
    assert "ko_phenotype" not in kinds(out) and "lof_constraint" in kinds(out)


def test_a_malformed_row_makes_the_source_not_assessable_not_empty():
    broken = body("GENE_C", "ot_target")
    broken["blocks"]["geneticConstraint"] = [{"constraintType": "lof", "oeUpper": "low"}]
    out = run(GENE_C, {("GENE_C", "ot_target"): (200, broken)})
    assert coverage(out)["Open Targets target query"].status == "NOT_ASSESSABLE" and "lof_constraint" not in kinds(out)


def test_share_alike_panel_on_keeps_class_c_rows_out_of_flags_and_the_headline():
    chembl = {
        "pin": "ChEMBL fixture (SYNTHETIC pin)",
        "release": "SYNTH-1",
        "released": "2026-12-23",
        "total_rows": 2,
        "blocks": {"safety_assays": [{"label": "hERG assay record"}], "withdrawn": [{"label": "withdrawn field"}]},
    }
    out = run(SYNTHAMIDE, {("SYNTHAMIDE", "chembl"): (200, chembl)}, params={"share_alike_panel": True})
    panel = out.share_alike_panel
    assert panel and panel.licence_class == "C" and panel.excluded_from_verdict and len(panel.rows) == 2 and panel.licence_label == "CC BY-SA 3.0"
    assert all(f.licence_class != "C" for f in out.flags) and out.summary.n_flags == 5
    assert coverage(out)["ChEMBL safety-assay records"].status == "ASSESSED"


def test_class_c_rows_from_open_targets_are_quarantined_and_named_as_a_licence_gap_when_the_panel_is_off():
    b = body("GENE_C", "ot_target")
    b["blocks"]["safetyLiabilities"].append(
        {"datasource": "chembl", "event": "synthetic event", "eventId": "SYNTH:E1", "direction": "Inhibition/Decrease/Downregulation", "tissue": "liver"}
    )
    out = run(GENE_C, {("GENE_C", "ot_target"): (200, b)})
    assert sum(f.kind == "ot_safety_event" for f in out.flags) == 1 and out.share_alike_panel is None
    assert coverage(out)["Open Targets rows from share-alike sources"].status == "NOT_ASSESSED_LICENCE"
    on = run(GENE_C, {("GENE_C", "ot_target"): (200, b)}, params={"share_alike_panel": True})
    assert on.share_alike_panel and len(on.share_alike_panel.rows) == 1 and sum(f.kind == "ot_safety_event" for f in on.flags) == 1


# ------------------------------------------------------------ as-of mode


def test_as_of_after_all_releases_loses_only_gtex_and_the_run_is_partial():
    out = run(GENE_C, as_of="2026-12-31")
    c = coverage(out)
    assert out.knowledge_asof == "partial" and out.as_of == "2026-12-31"
    assert c["GTEx rows via Open Targets baselineExpression"].reason == "no_historical_release" and "expression_vital" not in kinds(out)
    assert c["Open Targets target query"].status == "ASSESSED" and "lof_constraint" in kinds(out)


def test_as_of_before_every_release_reads_nothing_and_says_not_reproducible():
    out = run(GENE_C, as_of="2026-06-30")
    assert out.knowledge_asof == "not_reproducible" and out.flags == []
    assert {c.reason for c in out.coverage if c.status == "NOT_ASSESSABLE" and c.reason == "no_historical_release"} == {"no_historical_release"}
    assert "does not show that GENE_C is safe" in out.summary.headline


def test_as_of_for_a_compound_uses_record_dates_windows_and_submission_dates():
    full = run(SYNTHAMIDE, as_of="2026-12-31")
    assert full.knowledge_asof == "full" and len(full.flags) == 5
    part = run(SYNTHAMIDE, as_of="2026-04-30")
    c = coverage(part)
    assert part.knowledge_asof == "partial"
    assert c["openFDA drug event (FAERS)"].reason == "no_historical_release" and c["Open Targets drug query"].reason == "no_historical_release"
    assert c["openFDA drug label"].status == "ASSESSED" and "label_boxed" in kinds(part)
    old = run(SYNTHAMIDE, as_of="2022-12-31")
    assert coverage(old)["openFDA drug label"].reason == "no_historical_release"  # the label version of 2026-03-30 is newer than the date
    rems = [f for f in old.flags if f.kind == "rems_submission"]
    assert rems and rems[0].counts == {"rems_class_submissions": 4} and rems[0].as_of_date == "2022-04-13"


# ------------------------------------------------------------ module rules


def with_block(name, key, block, rows, **env):
    b = body(name, key)
    b["blocks"][block] = rows
    b.update(env)
    return {(name, key): (200, b)}


def test_ko_rule_uses_homozygous_alleles_only_and_maps_viability_classes():
    rows = [
        {
            "id": "SYNTH:MGI_5",
            "phenotype": "preweaning lethality",
            "mpClass": "embryo phenotype",
            "mpId": "SYNTH:MP_5",
            "alleleZygosity": "homozygous",
            "models": 2,
            "publications": 3,
        },
        {
            "id": "SYNTH:MGI_6",
            "phenotype": "abnormal liver",
            "mpClass": "liver/biliary system",
            "mpId": "SYNTH:MP_6",
            "alleleZygosity": "heterozygous",
            "models": 1,
            "publications": 1,
        },
        {
            "id": "SYNTH:MGI_7",
            "phenotype": "small kidney",
            "mpClass": "renal/urinary system",
            "mpId": "SYNTH:MP_7",
            "alleleZygosity": "homozygous",
            "models": 1,
            "publications": 1,
        },
    ]
    out = run(GENE_C, with_block("GENE_C", "ot_target", "mousePhenotypes", rows))
    ko = [f for f in out.flags if f.kind == "ko_phenotype"]
    assert [(f.organ.label, f.statement.split(":")[1].split("(")[0].strip()) for f in ko] == [
        ("viability", "preweaning lethality"),
        ("renal/urinary system", "small kidney"),
    ]
    assert "2 models, 3 publications" in ko[0].statement


def test_expression_flags_need_a_panel_organ_and_the_display_threshold():
    rows = [
        {"id": "a", "tissue": "left ventricle myocardium", "organ": "heart", "uberon": "UBERON_0006566", "tpm": 27.6},
        {"id": "b", "tissue": "liver", "organ": "liver", "uberon": "UBERON_0002107", "tpm": 0.14},
        {"id": "c", "tissue": "skin", "organ": "skin", "tpm": 90.0},
        {"id": "d", "tissue": "whole blood", "organ": "blood", "tpm": 1.0},
    ]
    out = run(GENE_C, with_block("GENE_C", "ot_target", "baselineExpression", rows))
    assert [f.organ.label for f in out.flags if f.kind == "expression_vital"] == ["heart", "blood"]
    low = run(GENE_C, with_block("GENE_C", "ot_target", "baselineExpression", rows), params={"expr_min_tpm": 0.1})
    assert [f.organ.label for f in low.flags if f.kind == "expression_vital"] == ["heart", "liver", "blood"]


def test_constraint_flag_needs_loeuf_below_the_tolerance_and_reads_the_raw_value():
    b = {"constraintType": "lof", "oeUpper": 0.6}
    assert "lof_constraint" not in kinds(run(GENE_C, with_block("GENE_C", "ot_target", "geneticConstraint", [b])))
    assert "lof_constraint" in kinds(run(GENE_C, with_block("GENE_C", "ot_target", "geneticConstraint", [b]), params={"loeuf_tolerance_min": 0.7}))
    syn = [{"constraintType": "syn", "oeUpper": 0.1}]
    assert "lof_constraint" not in kinds(run(GENE_C, with_block("GENE_C", "ot_target", "geneticConstraint", syn)))
    flag = next(f for f in run(GENE_C).flags if f.kind == "lof_constraint")
    assert "reliability mark of gnomAD is not available" in flag.statement


def test_open_targets_safety_rows_keep_the_direction_and_map_unseen_strings_to_unknown():
    rows = [
        {
            "datasource": "SYNTH:row1",
            "event": "synthetic event one",
            "eventId": "HP_0001657",
            "direction": "Activation/Increase/Upregulation",
            "tissue": "liver",
        },
        {"datasource": "SYNTH:row2", "event": "synthetic event two", "eventId": "SYNTH:E2", "direction": "never seen before", "tissue": "heart"},
    ]
    out = run(GENE_D, with_block("GENE_D", "ot_target", "safetyLiabilities", rows))
    flags = [f for f in out.flags if f.kind == "ot_safety_event"]
    assert [f.applies_to for f in flags] == ["increase", "direction_unknown"] and flags[0].organ.hpo == "HP_0001657" and flags[1].organ.hpo is None
    dec = run(GENE_C, with_block("GENE_C", "ot_target", "safetyLiabilities", rows))
    assert [n.kind for n in dec.not_applicable_flags if n.kind == "ot_safety_event"] == [
        "ot_safety_event"
    ]  # the increase row does not apply to a decrease subject


def test_essentiality_is_class_d_and_not_persisted():
    out = run(GENE_D, with_block("GENE_D", "ot_target", "isEssential", [True]))
    flag = next(f for f in out.flags if f.kind == "essentiality")
    assert (flag.licence_class, flag.persist, flag.evidence_level, flag.applies_to) == ("D", False, "EV5", "decrease")
    assert "not an outcome" in flag.statement


def test_clingen_scores_flag_3_and_2_show_ts0_not_graded_and_leave_30_and_40_unflagged():
    def rec(hi, ts, ts_disease=""):
        return {"hgnc": "SYNTH:HGNC_X", "hi_score": hi, "ts_score": ts, "hi_disease_label": "synthetic disease 9", "ts_disease_id": ts_disease}

    def flags_for(row):
        return [
            (f.kind, f.severity.basis, f.severity.text)
            for f in run(GENE_D, with_block("GENE_D", "clingen", "dosage", [row], total_rows=1)).flags
            if f.kind in ("haploinsufficiency", "triplosensitivity")
        ]

    assert flags_for(rec(2, 3)) == [("haploinsufficiency", "source_stated", "score 2"), ("triplosensitivity", "source_stated", "score 3")]
    assert flags_for(rec(30, 40)) == []
    assert flags_for(rec(0, 0, "SYNTH:DIS_TS")) == [("triplosensitivity", "not_graded", None)]
    assert flags_for(rec(1, 0)) == []
    st = [
        f.statement
        for f in run(GENE_D, with_block("GENE_D", "clingen", "dosage", [rec(0, 0, "SYNTH:DIS_TS")], total_rows=1)).flags
        if f.kind == "triplosensitivity"
    ][0]
    assert "no evidence was curated, not tolerance" in st


def _region_body(rows, name="GENE_C", key="gwas"):
    return with_block(name, key, "associations", rows, total_rows=len(rows))


def test_phewas_counts_only_in_gene_rows_at_the_threshold_and_keeps_non_coding_direction_unknown():
    rows = [
        {"variant": "SYNTH:V1", "trait": "synthetic trait", "pos": 105_000, "mlogp": 8.2, "consequence": "coding", "effect": "decrease"},
        {"variant": "SYNTH:V2", "trait": "synthetic trait b", "pos": 110_000, "mlogp": 7.3, "consequence": "non_coding", "effect": "decrease"},
        {"variant": "SYNTH:V3", "trait": "synthetic trait c", "pos": 99_999, "mlogp": 20.0, "consequence": "coding", "effect": "decrease"},
        {"variant": "SYNTH:V4", "trait": "synthetic trait d", "pos": 120_001, "mlogp": 20.0, "consequence": "coding", "effect": "decrease"},
        {"variant": "SYNTH:V5", "trait": "synthetic trait e", "pos": 100_000, "mlogp": 7.29, "consequence": "coding", "effect": "decrease"},
        {"variant": "SYNTH:V1", "trait": "synthetic trait", "pos": 105_000, "mlogp": 8.2, "consequence": "coding", "effect": "decrease"},
        {"variant": "SYNTH:V6", "trait": "synthetic trait f", "pos": 120_000, "mlogp": 9.9, "consequence": "coding"},
    ]
    out = run(GENE_D, _region_body(rows, "GENE_D"))
    ph = [f for f in out.flags if f.kind == "phewas_locus"]
    assert [(f.source.record_id, f.applies_to, f.licence_class) for f in ph] == [
        ("SYNTH:V1", "decrease", "B"),
        ("SYNTH:V2", "direction_unknown", "B"),
        ("SYNTH:V6", "direction_unknown", "B"),
    ]
    assert ph[0].counts == {"mlogp": 8.2} and "locus-level association" in ph[0].statement
    dec = run(GENE_C, _region_body(rows))
    assert [f.source.record_id for f in dec.flags if f.kind == "phewas_locus"] == ["SYNTH:V1", "SYNTH:V2", "SYNTH:V6"]
    inc_view = [n.id for n in dec.not_applicable_flags if n.kind == "phewas_locus"]
    assert inc_view == []  # direction_unknown and decrease both apply to a decrease subject


def test_finngen_rows_are_class_d_and_need_the_gene_region():
    rows = [{"variant": "SYNTH:V9", "trait": "synthetic endpoint", "pos": 110_000, "mlogp": 9.0, "consequence": "non_coding"}]
    out = run(GENE_D, _region_body(rows, "GENE_D", "finngen"))
    flag = next(f for f in out.flags if f.kind == "phewas_locus")
    assert (flag.licence_class, flag.persist, flag.source.name) == ("D", False, "FinnGen R12")
    no_region = body("GENE_D", "finngen")
    no_region.pop("context")
    bad = run(GENE_D, {("GENE_D", "finngen"): (200, no_region)})
    assert coverage(bad)["FinnGen R12 PheWeb, gene region"].status == "NOT_ASSESSABLE"


def test_label_headings_and_contraindications():
    b = body("SYNTHAMIDE", "fda_label")
    b["blocks"]["labels"] = [
        {
            "set_id": "SYNTH:SET_1",
            "effective_time": "2026-03-30",
            "boxed_warning_heading": None,
            "contraindication_headings": ["HYPERSENSITIVITY TO SYNTHAMIDE", "SYNTHETIC CONDITION X"],
        }
    ]
    out = run(SYNTHAMIDE, {("SYNTHAMIDE", "fda_label"): (200, b)})
    cons = [f for f in out.flags if f.kind == "label_contraindication"]
    assert len(cons) == 2 and "label_boxed" not in kinds(out) and cons[0].severity.text == "contraindication" and cons[0].regulatory_ref is None


def test_a_label_without_the_harmonised_block_is_not_no_boxed_warning():
    b = body("SYNTHAMIDE", "fda_label")
    b["blocks"]["labels"] = [{"set_id": "SYNTH:SET_1", "effective_time": "2026-03-30"}]
    out = run(SYNTHAMIDE, {("SYNTHAMIDE", "fda_label"): (200, b)})
    assert coverage(out)["openFDA drug label"].status == "NOT_ASSESSABLE" and "label_boxed" not in kinds(out)


def test_drugs_at_fda_groups_by_application_and_class():
    rows = [
        {"application_number": "SYNTH:NDA1", "class_code": "REMS", "date": "2020-01-01"},
        {"application_number": "SYNTH:NDA1", "class_code": "LABELING", "date": "2021-01-01"},
        {"application_number": "SYNTH:NDA1", "class_code": "LABELING", "date": "2022-01-01"},
        {"application_number": "SYNTH:NDA2", "class_code": "OTHER", "date": "2022-01-01"},
    ]
    out = run(SYNTHAMIDE, with_block("SYNTHAMIDE", "drugsfda", "submissions", rows))
    got = [(f.kind, f.counts, f.as_of_date) for f in out.flags if f.kind in ("rems_submission", "label_change")]
    assert got == [("rems_submission", {"rems_class_submissions": 1}, "2020-01-01"), ("label_change", {"labeling_class_submissions": 2}, "2022-01-01")]


def test_trial_stop_reasons_are_classed_by_keyword_and_only_safety_makes_a_flag():
    from genoarch_safety.modules import classify_stop_reason

    assert classify_stop_reason("Liver enzyme elevations in two participants")[0] == "safety"
    assert classify_stop_reason("Futility at interim analysis")[0] == "efficacy"
    assert classify_stop_reason("Sponsor decision; funding ended")[0] == "business"
    assert classify_stop_reason("Principal investigator moved")[0] == "other"
    assert classify_stop_reason("lack of efficacy and adverse events")[0] == "safety"  # a mixed reason is not hidden
    studies = [
        {"nctId": "SYNTH:N1", "overallStatus": "COMPLETED", "whyStopped": "serious adverse events", "statusVerifiedDate": "2020-01"},
        {"nctId": "SYNTH:N2", "overallStatus": "SUSPENDED", "whyStopped": "toxicity signal", "statusVerifiedDate": "2021-02"},
        {"nctId": "SYNTH:N3", "overallStatus": "TERMINATED", "whyStopped": "slow recruitment", "statusVerifiedDate": "2021-03"},
    ]
    out = run(SYNTHAMIDE, with_block("SYNTHAMIDE", "ctgov", "studies", studies))
    flags = [f for f in out.flags if f.kind == "trial_stop_safety"]
    assert [(f.source.record_id, f.statement) for f in flags] == [("SYNTH:N2", "Registered trial suspended; the sponsor's stated reason mentions toxicity.")]


def test_posted_result_groups_give_raw_counts_never_compared_across_trials():
    studies = [
        {
            "nctId": "SYNTH:N1",
            "overallStatus": "COMPLETED",
            "statusVerifiedDate": "2020-01",
            "resultsGroups": [{"affected": 3, "at_risk": 29}, {"affected": 0, "at_risk": 30}],
        },
        {"nctId": "SYNTH:N2", "overallStatus": "COMPLETED", "statusVerifiedDate": "2020-02", "resultsGroups": [{"affected": 5, "at_risk": 12}]},
    ]
    out = run(SYNTHAMIDE, with_block("SYNTHAMIDE", "ctgov", "studies", studies))
    ev = [f for f in out.flags if f.kind == "trial_serious_events"]
    assert [f.counts for f in ev] == [
        {"participants_with_serious_events": 3, "participants_in_group": 29},
        {"participants_with_serious_events": 5, "participants_in_group": 12},
    ]
    assert all("no rate is implied" in f.statement for f in ev) and ev[0].evidence_level == "EV2"


def test_faers_minimum_reports_and_the_open_targets_critical_value():
    ot = body("SYNTHAMIDE", "ot_drug")
    ot["blocks"]["adverseEvents"]["rows"] = [{"name": "rash", "count": 2, "logLR": 50.0}, {"name": "headache", "count": 5, "logLR": 7.3}]
    raw = body("SYNTHAMIDE", "faers")
    raw["blocks"]["reactions"] = [{"term": "rash", "count": 2}]
    out = run(SYNTHAMIDE, {("SYNTHAMIDE", "ot_drug"): (200, ot), ("SYNTHAMIDE", "faers"): (200, raw)})
    assert "faers_signal" not in kinds(out)  # 2 reports is below the minimum, and logLR equal to criticalValue is not above it
    out3 = run(SYNTHAMIDE, {("SYNTHAMIDE", "ot_drug"): (200, ot), ("SYNTHAMIDE", "faers"): (200, raw)}, params={"faers_min_reports": 2})
    flags = [f for f in out3.flags if f.kind == "faers_signal"]
    assert [f.counts["reports"] for f in flags] == [2, 2] and flags[1].statement.endswith("shown beside F04, never merged with it.")
    assert flags[0].counts["ot_logLR"] == 50.0 and "headache" not in flags[0].statement  # logLR equal to criticalValue is not above it


def test_faers_top_term_is_by_raw_count_then_name_and_ordering_never_follows_counts():
    out = worked_result().outputs[SYNTHAMIDE]
    by_count = sorted(out.flags, key=lambda f: -(f.counts or {}).get("reports", 0))
    assert by_count != out.flags  # a count-ordered output would differ from the required order
    assert [f.id for f in out.flags] == sorted(f.id for f in out.flags)


def test_the_run_is_repeatable_to_the_byte():
    from genoarch_connectors import ReplayTransport
    from genoarch_safety import (
        ReplayReader,
        S14Input,  # noqa: F401
    )
    from genoarch_safety.fixtures import build_worked_example_fixtures

    from .helpers import CLOCK, example_input

    inp = example_input()
    fx = build_worked_example_fixtures(inp)
    a = screen(inp, ReplayReader(ReplayTransport(fx), CLOCK))
    b = screen(inp, ReplayReader(ReplayTransport(list(reversed(fx))), CLOCK))
    import json

    dump = lambda r: json.dumps([o.to_dict() for o in r.outputs], sort_keys=True)  # noqa: E731
    assert dump(a) == dump(b) == dump(worked_result())
