"""SB12-16, SB12-17 (criteria work, SB12-D7) and SB12-18 (the patent block, SB12-D4)."""

from datetime import date

import pytest
from genoarch_dossier_blocks_ext import DefaultSettings, programmes_ext
from genoarch_dossier_blocks_ext.patents_ext import SourceNotEnabled, build_patents, rights_statement
from genoarch_dossier_blocks_ext.terms import TermsLedger
from genoarch_translation import UnsignedRowsRefused
from genoarch_translation.builders import build_s15d
from genoarch_translation.inputs import PatentResponse, ProgrammeCriteria, RegulatoryTable

SYN = "SYNTHETIC, not a real person"


@pytest.fixture()
def table(data):
    return RegulatoryTable.model_validate(data.table)


@pytest.fixture()
def criteria(data):
    return ProgrammeCriteria.model_validate(data.criteria)


@pytest.fixture()
def block15d(case, table, criteria):
    return build_s15d(case, table, criteria)


def test_the_criteria_gaps_are_the_table_rows_with_no_entry(table, criteria):
    assert programmes_ext.criteria_gaps(table, criteria) == ["SYNTH-EU-ACC" + "ESS", "SYNTH-EU-PORTAL", "SYNTH-US-ACC" + "ESS"]


def test_the_reviewer_worksheet_is_a_blank_draft_that_asks_for_own_words(table, criteria):
    gaps = programmes_ext.criteria_gaps(table, criteria)
    lines = programmes_ext.reviewer_worksheet_tsv(table, gaps, [SYN]).splitlines()
    assert lines[0] == SYN and lines[1].startswith("# DRAFT") and lines[1].endswith("Research use only.")
    assert [row.split("\t")[0] for row in lines[3:]] == gaps and all(row.split("\t")[4:] == ["", "", "", ""] for row in lines[3:])


def test_the_criteria_file_checks_name_the_rule_and_never_the_value(table, criteria, data):
    assert "file: criteria_not_reviewed" in programmes_ext.check_criteria_file(criteria, table)
    bad = ProgrammeCriteria.model_validate(
        {
            **data.criteria,
            "table_version": "other",
            "programmes": {**data.criteria["programmes"], "SYNTH-NOT-IN-TABLE": next(iter(data.criteria["programmes"].values()))},
        }
    )
    findings = programmes_ext.check_criteria_file(bad, table)
    assert "file: table_version_differs" in findings and "SYNTH-NOT-IN-TABLE: reg_id_not_in_table" in findings
    assert findings == sorted(set(findings))


@pytest.mark.parametrize(
    "option, internal_kept, banner, partner_refused",
    [("internal_banner_partner_refuses", True, True, True), ("partner_share_disabled", True, True, True), ("drop_15d", False, False, False)],
)
def test_each_d7_option_changes_the_outcome(block15d, option, internal_kept, banner, partner_refused):
    settings = DefaultSettings(d7_unsigned_rows=option)
    internal_block, internal = programmes_ext.apply_d7(block15d, "internal", settings)
    partner_block, partner = programmes_ext.apply_d7(block15d, "partner_share", settings)
    assert (internal.block_kept, internal.banner) == (internal_kept, banner)
    assert (
        partner.refused is partner_refused
        and partner.block_kept is (not partner_refused and option != "drop_15d")
        and (partner_block is None) == (not partner.block_kept)
    )
    assert internal.n_unsigned == 3 and internal.default_assumed[0].label == (
        "DEFAULT_ASSUMED" if option == "internal_banner_partner_refuses" else "OWNER_SETTING"
    )
    assert (internal_block is None) == (not internal_kept)


@pytest.mark.parametrize("profile", ["Partner_Share", "partner-share", "public", "", " internal", None, 3])
def test_an_unknown_profile_is_refused_with_a_closed_code_and_never_keeps_unsigned_rows_without_a_banner(block15d, profile):
    # VER23 IMP72: before this fix these profiles returned the block with banner False and refused False (None raised a pydantic message with the value).
    with pytest.raises(programmes_ext.UnknownProfile) as caught:
        programmes_ext.apply_d7(block15d, profile)
    assert str(caught.value) == "unknown_profile"


def test_the_two_known_profiles_are_decided_as_before(block15d):
    assert programmes_ext.PROFILES == ("internal", "partner_share")
    kept, result = programmes_ext.apply_d7(block15d, "internal")
    assert kept is block15d and result.banner and not result.refused
    kept, result = programmes_ext.apply_d7(block15d, "partner_share")
    assert kept is None and result.refused and not result.banner


def test_the_sibling_builder_itself_refuses_unsigned_rows_for_a_partner(case, table, criteria, data):
    with pytest.raises(UnsignedRowsRefused):
        build_s15d(data.block_case(profile="partner_share"), table, criteria)


def test_the_reader_study_sheet_is_a_stimulus_draft_with_no_participant_field():
    items = programmes_ext.reader_study_items()
    assert [i["item_id"] for i in items] == [f"RS-{n:02d}" for n in range(1, 6)] and {i["source_code"] for i in items} >= set(programmes_ext.STUDY_FIXED)
    sheet = programmes_ext.reader_study_tsv([SYN]).splitlines()
    assert sheet[0] == SYN and "not run" in sheet[1] and "ethics" in sheet[1] and sheet[2].split("\t") == list(programmes_ext.STUDY_COLUMNS)
    assert not any("participant" in column for column in programmes_ext.STUDY_COLUMNS)


def test_the_patent_block_follows_the_terms_ledger_not_the_response(case, data):
    response = PatentResponse.model_validate(data.patent)
    with pytest.raises(SourceNotEnabled):
        build_patents(case, response, TermsLedger(records=[]))
    ledger = TermsLedger.model_validate({"records": [{"resource_id": response.source, "terms_state": "read", "terms_read_on": "2026-12-22"}]})
    block, report = build_patents(case, response, ledger)
    assert block.status == "SUCCEEDED" and len(block.families) == 2 and all(f.claims_read is False for f in block.families)
    later = TermsLedger.model_validate({"records": [{"resource_id": response.source, "terms_state": "read", "terms_read_on": "2026-12-24"}]})
    with pytest.raises(SourceNotEnabled):
        build_patents(case, response, later)


def test_with_no_response_the_block_abstains_and_every_source_is_not_read(case):
    block, report = build_patents(case, None, TermsLedger(records=[]))
    assert block.abstentions[0].code == "S15E-NO_SOURCE_ENABLED" or block.abstentions[0].code == "S15E-SOURCE_NOT_ENABLED"
    statement = rights_statement(TermsLedger(records=[]), "2026-12-23")
    assert statement == sorted(statement) and len(statement) == 5 and all(line.endswith("terms not read") for line in statement)
    assert report.unverified and report.default_assumed[1].decision_id == "LICENCE:patent_sources"


@pytest.mark.parametrize("option, release, built", [("later", "Later", True), ("r2", "R2", True), ("drop", "dropped", False)])
def test_each_d4_option_changes_the_release_and_whether_a_block_exists(case, option, release, built):
    block, report = build_patents(case, None, TermsLedger(records=[]), DefaultSettings(d4_patent_release=option))
    assert report.release == release and report.block_built is built and (block is not None) is built
    assert report.default_assumed[0].label == ("DEFAULT_ASSUMED" if option == "later" else "OWNER_SETTING")


def test_the_patent_banner_stays_a_non_opinion(case):
    banner = build_patents(case, None, TermsLedger(records=[]))[1].banner
    assert "not legal advice" in banner and "Ask patent counsel" in banner
    assert date(2026, 12, 23) == case.run_date
