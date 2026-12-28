"""Measured actives: M1 filters, the independence unit, per-compound summaries and the noise baseline (S11 sections 4 and 5)."""

import math

import pytest
from genoarch_compounds import ActivityRow, S11Params, filter_rows, noise_floor, summarise
from genoarch_compounds.actives import collapsed_row_count, effective_licence_class, phi

from .helpers import rows_of, s11_doc


def mk(**changes):
    base = dict(
        ref="x1", source="chembl", compound="SYN-A", document={"doi": "10.0000/x.1"}, year=2010, standard_type="Ki", relation="=", pchembl=7.0, assay="a1",
        licence_class="C", pin="SYN-1",
    )
    base.update(changes)
    return ActivityRow.model_validate(base)


def why(row, params=None, share_alike_on=True, as_of="2022-01-01"):
    kept, excluded = filter_rows([row], params or S11Params(pubchem=True), share_alike_on=share_alike_on, as_of=as_of)
    return None if kept else excluded[0].why


def test_a_clean_equals_row_above_theta_is_kept():
    assert why(mk()) is None


@pytest.mark.parametrize(
    "changes,params,share_alike,expected",
    [
        ({}, None, False, "lane_off_licence"),
        ({"licence_class": "B"}, None, True, None),
        ({"source": "pubchem", "licence_class": "A"}, S11Params(), True, "lane_off_param"),
        ({"relation": ">", "pchembl": None}, None, True, "not_a_measurement"),
        ({"relation": "=", "pchembl": None}, None, True, "not_a_measurement"),
        ({"relation": "<", "pchembl": 8.0}, None, True, "not_a_measurement"),
        ({"validity_flag": "Potential author error"}, None, True, "validity_flag"),
        ({"validity_flag": "Outside typical range"}, None, True, "validity_flag"),
        ({"validity_flag": "Some other comment"}, None, True, None),
        ({"potential_duplicate": True}, None, True, "potential_duplicate"),
        ({"year": 2022}, None, True, "after_asof"),
        ({"year": 2021}, None, True, None),
        ({"variant": "T670I"}, None, True, "variant_specific"),
        ({"pchembl": 5.99}, None, True, "below_theta"),
        ({"pchembl": 6.0}, None, True, None),
        ({"organism": "Cavia porcellus"}, S11Params(human_only=True), True, "non_human_system"),
        ({"organism": "Cavia porcellus"}, S11Params(), True, None),
        ({"organism": None}, S11Params(human_only=True), True, None),  # not stated is not non-human
    ],
)
def test_each_filter(changes, params, share_alike, expected):
    assert why(mk(**changes), params, share_alike_on=share_alike) == expected


def test_theta_is_a_parameter():
    assert why(mk(pchembl=6.5), S11Params(theta=7.0)) == "below_theta"
    assert why(mk(pchembl=6.5), S11Params(theta=6.5)) is None


def test_without_an_as_of_date_nothing_is_excluded_for_its_year():
    assert why(mk(year=2099), as_of=None) is None


def test_the_first_reason_wins():
    assert why(mk(validity_flag="Potential author error", year=2030, pchembl=3.0)) == "validity_flag"
    assert why(mk(potential_duplicate=True, year=2030)) == "potential_duplicate"


def test_bindingdb_rows_on_a_chembl_document_are_treated_as_class_c():
    rows = [mk(ref="c1"), mk(ref="b1", source="bindingdb", licence_class="B", provenance="curated")]
    kept, excluded = filter_rows(rows, S11Params(), share_alike_on=False, as_of=None)
    assert kept == [] and {e.why for e in excluded} == {"lane_off_licence"}
    alone = [mk(ref="b1", source="bindingdb", licence_class="B", provenance="curated")]
    kept, _ = filter_rows(alone, S11Params(), share_alike_on=False, as_of=None)
    assert len(kept) == 1 and kept[0][2] == "B"


def test_chembl_derived_and_pubchem_derived_bindingdb_rows():
    chembl_derived = mk(source="bindingdb", licence_class="B", provenance="chembl_derived")
    pubchem_derived = mk(source="bindingdb", licence_class="B", provenance="pubchem_derived")
    assert effective_licence_class(chembl_derived, frozenset(), "k") == "C"
    assert effective_licence_class(pubchem_derived, frozenset(), "k") == "D"
    assert why(pubchem_derived) == "class_d_restricted"
    assert effective_licence_class(mk(source="bindingdb", licence_class="D", provenance="chembl_derived"), frozenset(), "k") == "D"  # never loosened


def test_summary_counts_documents_not_rows():
    rows = [mk(ref="1", pchembl=7.0), mk(ref="2", pchembl=7.4, assay="a2"), mk(ref="3", document={"doi": "10.0000/x.2"}, pchembl=8.0)]
    kept, _ = filter_rows(rows, S11Params(), share_alike_on=True, as_of=None)
    activity, evidence = summarise(kept)
    assert activity.n_independent_documents == 2 and activity.median_pchembl == 7.6 and len(evidence) == 3
    assert collapsed_row_count(kept) == 1


def test_assays_of_one_document_are_medianed_before_documents_are():
    rows = [mk(ref="1", pchembl=6.0), mk(ref="2", pchembl=6.0), mk(ref="3", pchembl=8.0, assay="a2")]  # assay a1 median 6.0, assay a2 median 8.0
    kept, _ = filter_rows(rows, S11Params(), share_alike_on=True, as_of=None)
    activity, _ = summarise(kept)
    assert activity.n_independent_documents == 1 and activity.median_pchembl == 7.0


def test_mad_is_null_for_one_document_and_defined_for_more():
    one, _ = summarise(filter_rows([mk()], S11Params(), share_alike_on=True, as_of=None)[0])
    assert one.mad is None
    rows = [mk(ref=str(i), document={"doi": f"10.0000/x.{i}"}, pchembl=v) for i, v in enumerate((7.0, 7.4, 8.0))]
    many, _ = summarise(filter_rows(rows, S11Params(), share_alike_on=True, as_of=None)[0])
    assert many.mad == 0.4 and many.earliest_year == 2010


def test_formats_are_collected_and_sorted_and_flags_name_non_human_systems():
    rows = [mk(ref="1", bao_format="B_FORMAT"), mk(ref="2", assay="a2", bao_format="A_FORMAT", organism="Cavia porcellus"), mk(ref="3", assay="a3")]
    activity, _ = summarise(filter_rows(rows, S11Params(), share_alike_on=True, as_of=None)[0])
    assert activity.formats == ["A_FORMAT", "B_FORMAT"] and activity.flags == ["non_human_system"]


def test_summarise_refuses_an_empty_list():
    with pytest.raises(ValueError):
        summarise([])


def test_the_noise_floor_matches_the_normal_distribution_function():
    assert phi(0) == 0.5 and math.isclose(phi(1.96), 0.975, abs_tol=1e-4)
    assert noise_floor(6.0, 1) == 0.5
    assert noise_floor(6.05, 1) == pytest.approx(0.5369, abs=1e-3)  # SYN-D in the worked example
    assert noise_floor(7.0, 2) > noise_floor(7.0, 1) > noise_floor(6.5, 1)  # more documents and a higher median both raise it
    assert noise_floor(5.0, 4) < 0.5  # below theta it falls under one half
    # the spec's section 5 inflates IC50 by 1.25 fold (0.68); the worked example of section 2 does not, and the default follows the example
    assert noise_floor(6.05, 1, sigma=0.54 * 1.25) == pytest.approx(0.529, abs=1e-3)


def test_the_noise_floor_refuses_bad_arguments():
    with pytest.raises(ValueError):
        noise_floor(7.0, 0)
    with pytest.raises(ValueError):
        noise_floor(7.0, 1, sigma=0)


def test_the_example_rows_filter_as_in_the_spec_reference():
    rows = [ActivityRow.model_validate(r) for r in rows_of(s11_doc())]
    kept, excluded = filter_rows(rows, S11Params(pubchem=True), share_alike_on=True, as_of="2022-01-01")
    assert len(kept) == 10 and {e.why for e in excluded} == {"validity_flag", "after_asof", "not_a_measurement", "variant_specific"}
