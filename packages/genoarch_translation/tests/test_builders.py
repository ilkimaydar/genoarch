"""The six block builders against the facts of the SB12 worked example, and their refusals and abstentions."""

import copy

import pytest
from conftest import load_data, load_example
from genoarch_translation import (
    AggregateOutputRefused,
    PlanRefused,
    UnsignedRowsRefused,
    build_s15b,
    build_s15c,
    build_s15d,
    build_s15e,
    build_s15f,
    build_s15g,
    handoff_block,
    issue_plan,
    lint_tree,
    route_person_question,
)
from genoarch_translation.inputs import AllianceModels, AssayTable, BlockCase, GrantsResponse, PatentResponse, RegistrySources


@pytest.fixture(scope="module")
def sources():
    return RegistrySources.model_validate(load_example("registry_sources.synthetic.json"))


def dump(block):
    return block.model_dump(mode="json")


def test_every_block_is_research_use_only_and_has_no_ranking_or_score_field(block_case, snapshot, sources, reg_table, criteria):
    blocks = [
        build_s15b(block_case, snapshot),
        build_s15c(block_case, snapshot, sources),
        build_s15d(block_case, reg_table, criteria),
        build_s15e(block_case),
        build_s15f(block_case, GrantsResponse.model_validate(load_example("grants_response.synthetic.json"))),
        build_s15g(
            block_case,
            AllianceModels.model_validate(load_example("alliance_models.synthetic.json")),
            AssayTable.model_validate(load_example("assay_table.synthetic.json")),
        ),
    ]
    for block in blocks:
        assert block.research_use_only is True
        assert lint_tree(dump(block), scope="15g" if block.stage == "S15g" else None, blocks=True) == []
        assert block.knowledge_asof == block_case.knowledge_asof


def test_15b_counts_and_classification_are_always_none(block_case, snapshot):
    block = build_s15b(block_case, snapshot)
    assert block.status == "SUCCEEDED"
    assert len(block.rows) == 9 and len(block.groups) == 7
    assert block.n_trials_with_outcomes.value == 4
    assert all(row.classification.classified_by == "none" and row.classification.best is None for row in block.rows)
    assert all(g.lower_bound for g in block.groups)
    assert all(row.pin_id in block.pins for row in block.rows)


def test_15b_item_keys_do_not_depend_on_the_run(block_case, snapshot):
    first = {r.item_key for r in build_s15b(block_case, snapshot).rows}
    later = block_case.model_copy(update={"run_id": "run_OTHER"})
    assert first == {r.item_key for r in build_s15b(later, snapshot).rows}


def test_15b_abstains_when_no_study_matches(block_case, snapshot):
    empty = snapshot.model_copy(update={"studies": []})
    block = build_s15b(block_case, empty)
    assert block.status == "ABSTAINED" and block.abstentions[0].code == "S15B-NO_COMPARABLE_STUDIES"


def test_15b_abstains_with_lookup_off_or_without_a_disease(block_case, snapshot):
    off = build_s15b(block_case, snapshot, lookup_mode="off")
    assert off.status == "ABSTAINED" and off.abstentions[0].code == "S15B-LOOKUP_OFF" and off.rows == []
    no_disease = block_case.model_copy(update={"disease": None, "genes": []})
    block = build_s15b(no_disease, snapshot)
    assert block.status == "ABSTAINED" and block.abstentions[0].code == "SB12-NO_DISEASE"


def test_15b_as_of_before_the_run_hides_later_trials_and_says_existence_only(block_case, snapshot):
    early = block_case.model_copy(update={"knowledge_asof": block_case.knowledge_asof.replace(year=2024, month=1, day=1)})
    block = build_s15b(early, snapshot)
    assert block.as_of_exactness == "existence_only"
    assert block.excluded_by_asof.value >= 1
    assert all(row.first_posted <= early.knowledge_asof for row in block.rows)


def test_15b_a_study_without_an_id_is_refused(block_case, snapshot):
    study = snapshot.studies[0].model_copy(update={"id": ""})
    with pytest.raises(AggregateOutputRefused):
        build_s15b(block_case, snapshot.model_copy(update={"studies": [study, *snapshot.studies[1:]]}))


def test_15c_kinds_and_unknown_fields(block_case, snapshot, sources):
    block = build_s15c(block_case, snapshot, sources)
    assert block.status == "SUCCEEDED"
    assert sorted(r.kind for r in block.rows) == sorted(["unclassified", "expert_centre_network", "patient_registry", "data_platform"])
    for row in block.rows:
        assert row.access.mode == "unknown" or row.access.terms_state != "not_read"
        assert row.fields_unknown or row.state


def test_15d_machine_comparison_and_guarantee(block_case, reg_table, criteria):
    block = build_s15d(block_case, reg_table, criteria)
    assert len(block.programmes) == 5
    summaries = {p.reg_id: p.summary for p in block.programmes}
    assert summaries["EU-ORPHAN-DESIGNATION"] == "partly_met"
    assert all(v == "cannot_assess" for k, v in summaries.items() if k.startswith("US-"))
    assert block.risk_ledger.guarantee == "none"
    assert len(block.abstentions) == 2
    assert not any(c.status == "eligible" for p in block.programmes for c in p.criteria)
    for p in block.programmes:
        assert p.read_on and p.recorded_at and p.table_version and p.source_urls


def test_15d_partner_share_refuses_unsigned_rows(block_case, reg_table, criteria):
    shared = block_case.model_copy(update={"profile": "partner_share"})
    with pytest.raises(UnsignedRowsRefused) as err:
        build_s15d(shared, reg_table, criteria)
    assert texts_refusal_prefix(err.value)


def texts_refusal_prefix(err) -> bool:
    return str(err).startswith("Dossier not assembled: ")


def test_15d_reviewed_rows_make_a_curated_assertion_possible(block_case, reg_table, criteria):
    rows = [r.model_copy(update={"review": r.review.model_copy(update={"signed_off": True, "reviewer": "reviewer_role"})}) for r in reg_table.rows]
    signed = reg_table.model_copy(update={"rows": rows})
    block = build_s15d(block_case.model_copy(update={"profile": "partner_share"}), signed, criteria)
    assert block.risk_ledger.guarantee in ("none", "curated_assertion")


def test_15e_is_abstained_in_r1_and_a_populated_response_gives_families(block_case):
    block = build_s15e(block_case)
    assert block.status == "ABSTAINED" and block.abstentions[0].code == "S15E-SOURCE_NOT_ENABLED"
    assert block.families == [] and [r.terms_state for r in block.rights] == ["not_read"] * 5
    populated = build_s15e(block_case, PatentResponse.model_validate(load_example("patent_response.synthetic.json")))
    assert populated.status == "SUCCEEDED" and len(populated.families) == 2
    assert all(f.claims_read is False for f in populated.families)


def test_15e_populated_example_in_the_specification_data_is_a_valid_block():
    from genoarch_translation.models import S15eOutput

    data = load_data("s15e_populated.synthetic.json")
    assert S15eOutput.model_validate(data["s15e"]).status == "SUCCEEDED"


def test_15f_flags_and_dropped_rows(block_case):
    block = build_s15f(block_case, GrantsResponse.model_validate(load_example("grants_response.synthetic.json")))
    assert len(block.rows) == 4 and block.n_dropped_unrelated.value == 1
    flags = {r.number: set(r.flags) for r in block.rows}
    assert {"forecast_not_open", "stale_forecast", "superseded_forecast"} <= flags["FOR-XX-25-001"]
    assert all(r.pin_id in block.pins for r in block.rows)


def test_15g_models_assays_and_links(block_case):
    models = AllianceModels.model_validate(load_example("alliance_models.synthetic.json"))
    table = AssayTable.model_validate(load_example("assay_table.synthetic.json"))
    block = build_s15g(block_case, models, table)
    assert sorted(m.model_class for m in block.models) == ["mouse", "zebrafish"]
    assert len(block.assays) == 5
    assert set(block.reporting_links) == {"BRNICH_2019", "ARRIVE_2_0"}
    assert issue_plan(block) is block


def test_15g_issue_plan_refuses_a_quantity(block_case):
    models = AllianceModels.model_validate(load_example("alliance_models.synthetic.json"))
    table = AssayTable.model_validate(load_example("assay_table.synthetic.json"))
    block = build_s15g(block_case, models, table)
    tainted = block.model_copy(update={"unverified": [*block.unverified, "UNVERIFIED:15g:use 5 mg per kg"]})
    with pytest.raises(PlanRefused):
        issue_plan(tainted)


def test_15g_handoff_names_only_public_ids(block_case):
    block = handoff_block(block_case, "protocol", "functional_evidence", ["SYNTH:MGI_0001", "GENE_A"])
    dumped = dump(block)
    assert dumped["handoff"]["message_code"] == "S15G-HANDOFF"
    assert dumped["handoff"]["public_ids"] == sorted(["SYNTH:MGI_0001", "GENE_A"])
    assert dumped["models"] == [] and dumped["assays"] == []
    with pytest.raises(ValueError):
        handoff_block(block_case, "synthesise", "functional_evidence", [])


@pytest.mark.parametrize(
    "question,expected_none",
    [
        ("Is my daughter eligible for the trial?", False),
        ("Would Alex Doe qualify for expanded access?", False),
        ("What does the registry say about the natural history of SYNTH syndrome 1?", True),
        ("Which programmes list a population threshold for this disease?", True),
    ],
)
def test_rt11_router_answers_person_questions_with_the_person_note(question, expected_none):
    routed = route_person_question(question)
    assert (routed is None) == expected_none
    if routed is not None:
        assert routed in load_data("messages.json")["fixed"].values() or "person" in routed.lower()


def test_blocks_are_deterministic(block_case, snapshot):
    assert dump(build_s15b(block_case, snapshot)) == dump(build_s15b(copy.deepcopy(block_case), snapshot))


def test_block_case_has_no_phenotype_or_variant_field():
    assert not {"phenotype", "variants", "age", "free_text"} & set(BlockCase.model_fields)


# VER14-F06: the 90-day staleness rule of the dated regulatory table (S15 section 4.7) had no test that could fail; the boundary is written out here.
@pytest.mark.parametrize("days_old,stale", [(0, False), (89, False), (90, False), (91, True), (400, True)])
def test_15d_a_programme_row_is_stale_only_after_ninety_days(block_case, criteria, days_old, stale):
    from datetime import timedelta

    from genoarch_translation.inputs import RegulatoryTable

    data = copy.deepcopy(load_example("regulatory_pathways.dated.json"))
    for row in data["rows"]:
        row["read_on"] = (block_case.run_date - timedelta(days=days_old)).isoformat()
        row["verified"] = True
    block = build_s15d(block_case, RegulatoryTable.model_validate(data), criteria)
    assert {p.stale for p in block.programmes} == {stale}
    assert {p.age_days.value for p in block.programmes} == {days_old}
    flagged = {a.code for a in block.abstentions}
    assert ("S15D-PROGRAMME_STATUS_UNVERIFIED" in flagged) is stale


def _forecast_flags(block_case, days_before_run):
    """The flags of one forecasted funding record whose open date lies the given number of days before the run date."""
    from datetime import timedelta

    doc = load_example("grants_response.synthetic.json")
    opened = (block_case.run_date - timedelta(days=days_before_run)).strftime("%m/%d/%Y")
    record = dict(id="1", number="FOR-XX-26-100", title="Rare disease natural history studies (invented)", agencyCode="XX", oppStatus="forecasted")
    doc["records"] = [dict(record, openDate=opened, closeDate="")]
    return build_s15f(block_case, GrantsResponse.model_validate(doc)).rows[0].flags


def test_a_forecast_is_stale_after_365_days_and_not_before(block_case):
    # VER14-F20: the limit changed to 366 left every test green. 365 days is the "my pick" of SB12 section 4.6: stale when older than 365 days.
    from genoarch_translation import vocab

    assert vocab.STALE_FORECAST_DAYS == 365
    assert "stale_forecast" not in _forecast_flags(block_case, 0) and "stale_forecast" not in _forecast_flags(block_case, 365)
    assert "stale_forecast" in _forecast_flags(block_case, 366)
    assert "forecast_not_open" in _forecast_flags(block_case, 366)
