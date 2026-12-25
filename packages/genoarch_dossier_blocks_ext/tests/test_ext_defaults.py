"""The recommended-default machinery (DEFAULT_ASSUMED / OWNER_SETTING labels) and the person-entered terms ledger."""

from datetime import date

import pytest
from genoarch_dossier_blocks_ext import DECISIONS, DEFAULT_SETTINGS, LICENCE_ASSUMPTIONS, DefaultSettings, label, labels, licence_label, unverified
from genoarch_dossier_blocks_ext.terms import TermsLedger, TermsRecord
from pydantic import ValidationError

FLIPS = {
    "SB12-D3": {"d3_registry_partner": "partner_named_r1"},
    "SB12-D4": {"d4_patent_release": "r2"},
    "SB12-D7": {"d7_unsigned_rows": "partner_share_disabled"},
    "SB12-D8": {"d8_classification": "person_labels"},
    "SB12-D9": {"d9_probes": "included_share_alike"},
    "SB12-D10": {"d10_funding_release": "r2_grants_only"},
    "OD-136": {"od136_sg1_release_condition": False},
}


def test_every_default_is_labelled_default_assumed():
    assert {label(d).label for d in DECISIONS} == {"DEFAULT_ASSUMED"}


def test_the_flip_table_covers_every_decision():
    assert set(FLIPS) == set(DECISIONS)


@pytest.mark.parametrize("decision, change", sorted(FLIPS.items()))
def test_a_non_default_value_is_an_owner_setting_and_only_for_its_decision(decision, change):
    settings = DefaultSettings(**change)
    assert label(decision, settings).label == "OWNER_SETTING"
    assert all(label(other, settings).label == "DEFAULT_ASSUMED" for other in DECISIONS if other != decision)


def test_the_spec_defaults_are_the_recommended_ones():
    s = DEFAULT_SETTINGS
    assert (s.d3_registry_partner, s.d4_patent_release, s.d7_unsigned_rows) == ("none_named_move_15c_to_r2", "later", "internal_banner_partner_refuses")
    assert (s.d8_classification, s.d9_assay_table_owner, s.d9_probes, s.d10_funding_release) == ("none_link_out", "named_reviewer", "excluded", "later")
    assert s.od136_sg1_release_condition is True


def test_no_agreement_threshold_exists_in_the_spec_so_none_is_the_default():
    assert DEFAULT_SETTINGS.d8_min_agreement is None


def test_licence_labels_are_always_default_assumed_and_name_their_source():
    assert set(LICENCE_ASSUMPTIONS) >= {
        "L02A-45",
        "LICENCE:grants.gov",
        "LICENCE:patent_sources",
        "LICENCE:cellosaurus_impc",
        "LICENCE:hpscreg",
        "LICENCE:probes_portal",
    }
    for source_id in LICENCE_ASSUMPTIONS:
        assert licence_label(source_id).label == "DEFAULT_ASSUMED"
        assert licence_label(source_id).decision_id == source_id


def test_labels_are_sorted_and_deduplicated():
    assert [x.decision_id for x in labels(DEFAULT_SETTINGS, "SB12-D7", "SB12-D3", "SB12-D7")] == ["SB12-D3", "SB12-D7"]


def test_settings_are_closed_and_frozen():
    with pytest.raises(ValidationError):
        DefaultSettings(d4_patent_release="now")
    with pytest.raises(ValidationError):
        DefaultSettings(unknown_field=1)
    with pytest.raises(ValidationError):
        DEFAULT_SETTINGS.d4_patent_release = "r2"


def test_the_unverified_flag_shape_is_enforced():
    assert unverified("15b", "rate_limit") == "UNVERIFIED:15b:rate_limit"
    with pytest.raises(ValueError):
        unverified("15b", "Not Lower Case!")


def test_terms_record_rules():
    with pytest.raises(ValidationError):
        TermsRecord(resource_id="X", terms_state="read")
    with pytest.raises(ValidationError):
        TermsRecord(resource_id="X", terms_state="not_read", terms_read_on=date(2026, 1, 1))
    with pytest.raises(ValidationError):
        TermsLedger(records=[TermsRecord(resource_id="X", terms_state="not_read"), TermsRecord(resource_id="X", terms_state="not_read")])


def test_a_terms_reading_after_the_run_date_does_not_count():
    ledger = TermsLedger(records=[TermsRecord(resource_id="X", terms_state="read", terms_read_on=date(2026, 12, 22))])
    assert ledger.state("X") == "read"
    assert ledger.state("X", date(2026, 12, 22)) == "read"
    assert ledger.state("X", date(2026, 12, 21)) == "not_read"
    assert ledger.state("unknown source") == "not_read"
    assert ledger.as_map(date(2026, 12, 21)) == {"X": "not_read"}
