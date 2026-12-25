"""S16-16: the deferred GA4GH Pedigree mapping (owner decision D-S16-3); target names are UNVERIFIED."""

import pytest
from genoarch_pedigree import read_family
from genoarch_report_ext import s16_ga4gh
from genoarch_report_ext.decisions import Settings
from genoarch_report_ext.errors import ExtRefused

from .helpers import s16_request

MAPPING = Settings(s16_pedigree_exchange="pedigree_mapping")


def table(**over):
    base = {
        "version_label": "SYNTHETIC placeholder names",
        "verified": False,
        "fields": {"family_id": "fam", "person_id": "pid", "father_id": "fid", "mother_id": "mid", "sex": "sx", "affected_status": "aff", "proband_id": "prb"},
        "values": {"sex": {"M": "m", "F": "f", "U": "u"}, "affected_status": {"A": "a", "N": "n", "?": "x"}},
    }
    base.update(over)
    return base


def pedigree():
    return read_family(s16_request()["family"]).pedigree


def test_the_default_defers_the_mapping_and_says_why():
    out = s16_ga4gh.map_pedigree(pedigree())
    assert out["status"] == "DEFERRED" and out["code"] == "DEFERRED_D_S16_3" and out["default_assumed"][0]["label"] == "DEFAULT_ASSUMED"
    assert "persons" not in out


def test_a_mapping_run_uses_the_table_and_says_the_target_names_are_unverified():
    out = s16_ga4gh.map_pedigree(pedigree(), settings=MAPPING, table=table())
    assert out["status"] == "MAPPED_UNVERIFIED" and out["target_names"] == "UNVERIFIED" and len(out["persons"]) == 9
    assert set(out["persons"][0]) == {"fam", "pid", "fid", "mid", "sx", "aff"}
    assert {p["sx"] for p in out["persons"]} <= {"m", "f", "u"} and out["family"]["prb"] == pedigree().proband
    assert out["default_assumed"][0]["label"] == "CHOSEN"
    assert s16_ga4gh.map_pedigree(pedigree(), settings=MAPPING, table=table(verified=True))["status"] == "MAPPED"


def test_founders_are_written_with_the_zero_parent_and_ids_stay_pseudonymous():
    out = s16_ga4gh.map_pedigree(pedigree(), settings=MAPPING, table=table())
    founders = [p for p in out["persons"] if p["fid"] == "0"]
    assert founders and all(p["mid"] == "0" for p in founders)
    assert all(p["pid"].startswith("S") for p in out["persons"])


@pytest.mark.parametrize(
    "bad",
    [
        None,
        [],
        {},
        table(fields={"family_id": "x"}),
        table(version_label=3),
        table(verified="yes"),
        table(fields={**table()["fields"], "sex": "pid"}),
        table(values={"sex": {"M": "m"}}),
        table(values={"colour": {}}),
    ],
)
def test_a_malformed_table_is_refused(bad):
    with pytest.raises(ExtRefused) as caught:
        s16_ga4gh.load_mapping(bad)
    assert caught.value.code == "MAPPING_TABLE_INVALID"


@pytest.mark.parametrize("target", ["full_name", "birth_date", "dob_year", "home_address", "contact_email", "phone_no"])
def test_a_target_field_for_a_name_or_a_date_is_refused(target):
    fields = {**table()["fields"], "person_id": target}
    with pytest.raises(ExtRefused) as caught:
        s16_ga4gh.load_mapping(table(fields=fields))
    assert caught.value.code == "MAPPING_FORBIDDEN_TARGET"
