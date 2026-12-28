"""S06 task 3: the phenotype-to-tissue mapper, its review state and its coverage map."""

from __future__ import annotations

from datetime import date

import pytest
from genoarch_mechanism.models import PhenotypeIn, TissueOverride
from genoarch_mechanism.reference import OrganTerm, ReferenceBundle
from genoarch_mechanism_ext import MappingTables, OrganRow, ReviewRecord, map_phenotype, resolve_term
from genoarch_mechanism_ext.example import read_example_json
from genoarch_mechanism_ext.s06_affected import NOT_APPLICABLE, review_summary
from helpers import EXAMPLES, case

BUNDLE = ReferenceBundle.model_validate(read_example_json(EXAMPLES / "reference" / "ext_reference.synthetic.json"))
TERM_A = OrganTerm(uberon=("SYNTH:ORGAN_A",), cell_types=("SYNTH:CELL_A",), organ_system="nervous_system")
TERM_B = OrganTerm(uberon=("SYNTH:ORGAN_B",), organ_system="musculoskeletal")
REVIEW = ReviewRecord(reviewer_role="clinical_geneticist", reviewed_on=date(2026, 12, 24), scope=("S06",), evidence_ref="SYNTH-REVIEW-1")


def tables(**kwargs):
    return MappingTables(**kwargs)


def test_a_definition_wins_over_an_organ_row():
    t = tables(definitions={"HP:9990001": TERM_B}, organ_rows={"HP:9990001": OrganRow(term=TERM_A)})
    term, source, state = resolve_term("HP:9990001", t)
    assert term == TERM_B and source == "definition" and state == NOT_APPLICABLE


def test_an_organ_row_is_used_when_there_is_no_definition():
    term, source, state = resolve_term("HP:9990001", tables(organ_rows={"HP:9990001": OrganRow(term=TERM_A)}))
    assert term == TERM_A and source == "organ_table" and state == "UNREVIEWED_DRAFT"


def test_the_nearest_ancestor_row_is_inherited():
    t = tables(organ_rows={"HP:9990002": OrganRow(term=TERM_A, row_review="REVIEWED")}, parents={"HP:9990003": ("HP:9990002",), "HP:9990004": ("HP:9990003",)})
    term, source, state = resolve_term("HP:9990004", t)
    assert term == TERM_A and source == "inherited:HP:9990002" and state == "REVIEWED"


def test_a_term_with_no_row_is_unmapped_and_never_guessed():
    term, source, state = resolve_term("HP:9990009", tables())
    assert term is None and source == "unmapped" and state == NOT_APPLICABLE


def test_a_cycle_in_the_parent_table_terminates():
    t = tables(parents={"HP:9990001": ("HP:9990002",), "HP:9990002": ("HP:9990001",)})
    assert resolve_term("HP:9990001", t)[0] is None


def _map(present, t, reviews=(), override=None, onset=()):
    return map_phenotype(PhenotypeIn(present=present, onset=onset), override, BUNDLE, t, reviews)


def test_organ_rows_are_an_unreviewed_draft_without_a_review_record():
    ext = _map(("HP:9990001",), tables(organ_rows={"HP:9990001": OrganRow(term=TERM_A, row_review="REVIEWED")}))
    assert ext.review_status == "UNREVIEWED_DRAFT"  # a reviewed row alone is not enough: the stage needs a record under OD-055


def test_reviewed_rows_and_a_record_give_reviewed():
    ext = _map(("HP:9990001",), tables(organ_rows={"HP:9990001": OrganRow(term=TERM_A, row_review="REVIEWED")}), [REVIEW])
    assert ext.review_status == "REVIEWED" and ext.unreviewed_terms == ()


def test_one_unreviewed_row_keeps_the_whole_set_a_draft():
    t = tables(organ_rows={"HP:9990001": OrganRow(term=TERM_A, row_review="REVIEWED"), "HP:9990002": OrganRow(term=TERM_B)})
    ext = _map(("HP:9990001", "HP:9990002"), t, [REVIEW])
    assert ext.review_status == "UNREVIEWED_DRAFT" and ext.unreviewed_terms == ("HP:9990002",)


def test_a_tissue_override_is_not_applicable_for_review():
    ext = _map(("HP:9990001",), tables(organ_rows={"HP:9990001": OrganRow(term=TERM_A)}), override=TissueOverride(uberon=("SYNTH:ORGAN_C",)))
    assert ext.review_status == NOT_APPLICABLE and set(ext.term_sources.values()) == {"tissue_override"} and ext.affected.tissues == ("SYNTH:ORGAN_C",)


def test_no_terms_at_all_is_uncovered_with_a_reason():
    ext = _map((), tables())
    assert ext.tissue_not_covered and ext.uncovered_reason == "empty_set"


def test_terms_that_cannot_be_mapped_are_uncovered_as_unmappable():
    ext = _map(("HP:9990009",), tables())
    assert ext.uncovered_reason == "unmappable" and ext.review_status == NOT_APPLICABLE


def test_a_tissue_no_resource_measures_is_uncovered_as_unmeasured():
    t = tables(organ_rows={"HP:9990001": OrganRow(term=OrganTerm(uberon=("SYNTH:ORGAN_Z",), organ_system="nervous_system"))})
    ext = _map(("HP:9990001",), t)
    assert ext.uncovered_reason == "unmeasured" and ext.unmeasured_tissues == ("SYNTH:ORGAN_Z",)


def test_the_coverage_map_counts_absence_only_for_postnatal_resources_and_stages():
    ext = _map(("HP:9990001",), tables(organ_rows={"HP:9990001": OrganRow(term=TERM_A)}), onset=())
    assert {row.resource: row.stage_domain for row in ext.coverage_map} == {"GTEx": "postnatal_adult", "HPA": "postnatal_adult"}
    assert all(row.absence_counts is False for row in ext.coverage_map) or ext.affected.stage is not None


def test_a_neonatal_onset_never_lets_absence_count():
    ext = _map(("HP:9990001",), tables(organ_rows={"HP:9990001": OrganRow(term=TERM_A)}), onset=("HP:9990010",))
    assert ext.affected.stage == "neonatal_onset" and not any(row.absence_counts for row in ext.coverage_map)


def test_the_summary_carries_the_od055_label():
    summary = review_summary(_map(("HP:9990001",), tables(organ_rows={"HP:9990001": OrganRow(term=TERM_A)})))
    assert summary["default_assumed"][0]["decision_id"] == "OD-055" and summary["review_status"] == "UNREVIEWED_DRAFT"


@pytest.mark.parametrize("bad", [{"row_review": "MAYBE"}, {"term": "x"}, {"extra": 1}])
def test_organ_row_validation(bad):
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        OrganRow(**{"term": TERM_A, **bad})


def test_the_case_file_mapping_loads():
    assert MappingTables.model_validate(case()["s06"]["mapping"]).organ_rows
