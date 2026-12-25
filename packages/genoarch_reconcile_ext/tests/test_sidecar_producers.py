"""SB5-01 (annotation sidecar, D1 and D8) and SB5-07 (producer adapters, D2 and TH21)."""

import pytest
from _ext_util import EXAMPLES
from genoarch_omics.outputs import NextEvidence as S07NextEvidence
from genoarch_reconcile_ext import defaults, producers, sidecar
from genoarch_schema.intake import TriageRequest
from hypothesis import HealthCheck, given, seed, settings
from hypothesis import strategies as st

HPOA = (EXAMPLES / "hpoa_slice.synthetic.tsv").read_text(encoding="utf-8")
PROP = settings(max_examples=50, deadline=None, derandomize=True, suppress_health_check=[HealthCheck.too_slow])


def header_with(rows):
    h = "database_id\tdisease_name\tqualifier\thpo_id\treference\tevidence\tonset\tfrequency\tsex\tmodifier\taspect\tbiocuration"
    return h + "\n" + "\n".join("\t".join(r) for r in rows) + "\n"


def row(disease="OMIM:1", qual="", hpo="HP:0000001", ev="TAS", aspect="P", ref="R", freq="", onset=""):
    return (disease, "name", qual, hpo, ref, ev, onset, freq, "", "", aspect, "b")


def test_parse_reads_the_header_skips_notice_and_marks_short_rows():
    rows = sidecar.parse_hpoa(HPOA)
    assert len(rows) == 15 and sum("__malformed__" in r for r in rows) == 1
    assert rows[0]["database_id"] == "OMIM:900001" and rows[0]["evidence"] == "TAS"


def test_parse_refuses_a_table_without_the_columns_it_needs_and_names_them():
    with pytest.raises(sidecar.HpoaError) as ei:
        sidecar.parse_hpoa("database_id\thpo_id\nOMIM:1\tHP:0000001\n")
    assert "evidence" in str(ei.value) and "OMIM:1" not in str(ei.value)
    with pytest.raises(sidecar.HpoaError):
        sidecar.parse_hpoa("# only a comment\n")


def test_local_and_hosted_copies_differ_by_the_iea_rows_only():
    rows = sidecar.parse_hpoa(HPOA)
    local = sidecar.build_sidecar(rows, annotation_release="SYNTH-1")
    hosted = sidecar.build_sidecar(rows, annotation_release="SYNTH-1", hosted=True)
    assert (local.counts["kept"], hosted.counts["kept"], hosted.counts["iea_rows_dropped"]) == (10, 6, 5)
    assert any(r.evidence == "IEA" for rs in local.diseases.values() for r in rs)
    assert not any(r.evidence == "IEA" for rs in hosted.diseases.values() for r in rs)
    assert local.iea_policy_applied == "show_labelled" and hosted.iea_policy_applied == "exclude"
    assert local.licence_status == "UNVERIFIED" and local.research_use_only is True


def test_not_rows_are_listed_absent_and_never_counted():
    sc = sidecar.build_sidecar(sidecar.parse_hpoa(HPOA), annotation_release="SYNTH-1")
    assert sc.annotated_absent == {"OMIM:900001": ["HP:0000707"]}
    assert all(r.hpo_id != "HP:0000707" for r in sc.diseases["OMIM:900001"])
    assert sc.counts["not_rows"] == 1


def test_other_aspects_malformed_rows_and_bad_terms_are_dropped_and_counted_never_repaired():
    sc = sidecar.build_sidecar(sidecar.parse_hpoa(HPOA), annotation_release="SYNTH-1")
    assert sc.counts["other_aspects_skipped"] == 1 and sc.counts["dropped_malformed"] == 1 and sc.counts["dropped_bad_term"] == 1
    assert sc.flags == ["DROPPED:malformed", "DROPPED:bad_term"]


def test_duplicate_rows_are_kept_once():
    rows = sidecar.parse_hpoa(header_with([row(), row()]))
    assert sidecar.build_sidecar(rows, annotation_release="R").counts["kept"] == 1


def test_unknown_source_and_evidence_are_counted():
    rows = sidecar.parse_hpoa(header_with([row(disease="XYZ:1"), row(ev="ZZZ")]))
    c = sidecar.build_sidecar(rows, annotation_release="R").counts
    assert c["dropped_unknown_source"] == 1 and c["dropped_unknown_evidence"] == 1


def test_rows_for_sources_unions_merged_ids_in_id_order_and_ignores_unknown_ids():
    sc = sidecar.build_sidecar(sidecar.parse_hpoa(HPOA), annotation_release="SYNTH-1")
    rows = sidecar.rows_for_sources(sc, ["ORPHA:900002", "OMIM:900001", "OMIM:000000"])
    assert [r.source_db for r in rows] == ["OMIM"] * 3 + ["ORPHA"] * 2
    assert sidecar.rows_for_sources(sc, []) == []


def test_iea_effect_shows_the_drop_in_distinct_terms_per_source():
    sc = sidecar.build_sidecar(sidecar.parse_hpoa(HPOA), annotation_release="SYNTH-1")
    eff = sidecar.iea_effect(sc, min_terms=3)
    assert eff["OMIM"]["median_with_iea"] > eff["OMIM"]["median_without_iea"]
    assert eff["OMIM"]["share_below_min_without_iea"] >= eff["OMIM"]["share_below_min_with_iea"]
    assert set(eff) == {"OMIM", "ORPHA", "DECIPHER"}


def test_decision_d1_other_policy_changes_the_local_output():
    rows = sidecar.parse_hpoa(HPOA)
    default = sidecar.build_sidecar(rows, annotation_release="R")
    other = sidecar.build_sidecar(rows, annotation_release="R", settings=defaults.DEFAULT_SETTINGS.model_copy(update={"iea_policy_local": "exclude"}))
    assert default.counts["kept"] != other.counts["kept"] and other.default_assumed[0]["label"] == "CALLER_SET"


@seed(20261225)
@PROP
@given(st.lists(st.tuples(st.sampled_from(["IEA", "PCS", "TAS"]), st.sampled_from(["", "NOT"]), st.integers(1, 9)), max_size=25))
def test_property_hosted_copy_never_holds_an_iea_row_and_counts_add_up(items):
    text = header_with([row(disease=f"OMIM:{n}", qual=q, ev=e, hpo=f"HP:{n:07d}") for e, q, n in items])
    hosted = sidecar.build_sidecar(sidecar.parse_hpoa(text), annotation_release="R", hosted=True) if items else None
    if hosted is None:
        return
    assert all(r.evidence != "IEA" for rs in hosted.diseases.values() for r in rs)
    c = hosted.counts
    assert c["kept"] + c["iea_rows_dropped"] + c["not_rows"] + c["dropped_unknown_evidence"] <= c["phenotype_rows"] + 0


# ---------------------------------------------------------------------------------------------------------------- producers
def s07(kind="alternative_tissue_rna", eig=0.4):
    return S07NextEvidence(kind=kind, target_ranks=[1], detail="d", power_model=0.8, eig_bits=eig)


def test_s07_rows_pass_the_own_number_through_with_a_unit_and_no_s05_gain():
    got = producers.candidates_from_s07([s07()], kind_map=producers.PROPOSED_S07_KIND_MAP)
    assert got[0].kind == "rna_or_sv_analysis" and got[0].source == "S07" and got[0].cost_class == "C4"
    assert got[0].source_value["name"] == "eig_bits" and "not S05" in got[0].source_value["unit"] and got[0].likelihood is None


def test_unknown_or_unmapped_kind_raises_never_guessed():
    with pytest.raises(producers.UnknownKindError):
        producers.candidates_from_s07([s07()])  # no map at all
    with pytest.raises(producers.UnknownKindError):
        producers.candidates_from_s07([s07("proteomics")], kind_map={"proteomics": "rna_or_sv_analysis"})  # mapped, but no cost class here
    with pytest.raises(producers.UnknownKindError):
        producers.candidates_from_resolves_with(["made_up_action"], source="S03", kind_map={})


def test_s16_rows_use_the_pedigree_packages_own_mapping():
    out = {"segregation": {"next_best_tests": [{"id": "P1", "expected_log10_bf_gain": 0.3}, {"id": "R9", "expected_log10_bf_gain": 0.1}]}}
    got = producers.candidates_from_s16(out, parents={"P1"})
    assert [c.kind for c in got] == ["parental_genotypes", "segregation"] and all(c.source == "S16" and c.cost_class == "C2" for c in got)
    assert got[0].source_value == {"name": "expected_log10_bf_gain", "value": 0.3, "unit": "S16 log10 Bayes-factor units, not bits"}
    assert got[0].likelihood is None


def test_s19_rows_do_not_echo_the_free_effect_text():
    req = TriageRequest(item_code="ITEM-1", rule="RULE-1", priority="HIGH", effect="SECRET-EFFECT-TEXT with free words")
    got = producers.candidates_from_s19([req])
    assert got[0].kind == "intake_item" and got[0].cost_class == "C0" and "SECRET-EFFECT-TEXT" not in got[0].detail and got[0].source_value is None


def test_resolves_with_needs_the_owner_map_and_uses_the_given_cost_class():
    got = producers.candidates_from_resolves_with(["reanalyse_later"], source="S03", kind_map={"reanalyse_later": "reanalysis_later"}, cost_class="C0")
    assert got[0].kind == "reanalysis_later" and got[0].cost_class == "C0" and got[0].id == "s03-0"


def test_s01_export_shim_turns_likelihood_items_into_candidates_and_the_request_text_is_clean():
    item = producers.S01EigItem(
        id="E1", outcomes=["present", "absent"], p=[[0.9, 0.1, 0.5], [0.1, 0.9, 0.5]], n_eff=20, detail="a next phenotype", target_ranks=[1, 2]
    )
    got = producers.candidates_from_s01_export(producers.S01EigExport(items=[item]))
    assert got[0].kind == "extra_hpo_terms" and got[0].likelihood is not None and got[0].id == "s01-eig-E1" and got[0].cost_class == "C1"
    assert "S01" in producers.S01_EXPORT_REQUEST
