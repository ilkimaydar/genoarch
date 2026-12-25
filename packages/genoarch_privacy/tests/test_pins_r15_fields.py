"""R15 pins (IMP103) for the key allow-lists and the short-code list cap of `genoarch_privacy.fields`. Every record here is SYNTHETIC, not a real person.

The README says that a key outside the allow-list appears in the plan as `<unlisted_field_n>` and never as written, because a key can hold an
identifier. It does not list the allowed keys; these tests pin the current lists, so a change is an owner or specification decision, not a bug.
"""
import pytest
from genoarch_privacy.fields import plan_fields

PHENOPACKET_KEYS = ("id", "subject", "phenotypicFeatures", "interpretations", "metaData", "files", "biosamples", "measurements", "diseases", "medicalActions")
PHENOPACKET_DROPPED = ("files", "biosamples", "measurements", "diseases", "medicalActions")
SUBJECT_KEYS = ("id", "alternateIds", "dateOfBirth", "timeAtLastEncounter", "sex", "karyotypicSex", "taxonomy", "vitalStatus")
METADATA_KEYS = ("created", "createdBy", "submittedBy", "resources", "updates", "phenopacketSchemaVersion", "externalReferences")
CASESPEC_KEYS = (
    "schema_version", "case_id", "created_year", "knowledge_asof", "f1_case_ref", "phenotype_terms", "onset_hpo", "modifier_hpo", "sex", "assembly",
    "inheritance_models", "variants", "pedigree", "prior_tests_status", "prior_tests", "requested_stages", "engine_mode", "universe",
)


def _unlisted(plan, prefix: str) -> list:
    """The unlisted-field rows that sit directly under `prefix` (so that a change of one list cannot fail the tests of another)."""
    return [row.path for row in plan.rows if row.path.startswith(prefix + "/<unlisted_field_")]


@pytest.mark.parametrize("key", PHENOPACKET_KEYS)
def test_every_known_top_level_phenopacket_key_is_on_the_allow_list(key):
    """PHENOPACKET_KEYS and PHENOPACKET_DROPPED (PIN15-privacy-047, -048): none of the ten known keys of a phenopacket gets an unlisted-field row."""
    assert _unlisted(plan_fields({"phenopacket": {key: []}}, "hpo"), "/phenopacket") == []


@pytest.mark.parametrize("key", PHENOPACKET_DROPPED)
def test_every_dropped_phenopacket_key_has_its_own_drop_row(key):
    """PHENOPACKET_DROPPED (PIN15-privacy-047): each of the five dropped keys is dropped under its own path, not as an unlisted field."""
    rows = {row.path: row.action for row in plan_fields({"phenopacket": {key: [{"x": 1}]}}, "hpo").rows}
    assert rows[f"/phenopacket/{key}"] == "drop"


@pytest.mark.parametrize("key", SUBJECT_KEYS)
def test_every_known_subject_key_is_on_the_allow_list(key):
    """SUBJECT_KEYS (PIN15-privacy-049): none of the eight known keys of a phenopacket subject gets an unlisted-field row."""
    assert _unlisted(plan_fields({"phenopacket": {"subject": {key: []}}}, "hpo"), "/phenopacket/subject") == []


@pytest.mark.parametrize("key", METADATA_KEYS)
def test_every_known_metadata_key_is_on_the_allow_list(key):
    """METADATA_KEYS (PIN15-privacy-050): none of the seven known keys of phenopacket metadata gets an unlisted-field row."""
    assert _unlisted(plan_fields({"phenopacket": {"metaData": {key: []}}}, "hpo"), "/phenopacket/metaData") == []


@pytest.mark.parametrize("key", CASESPEC_KEYS)
def test_every_known_casespec_key_is_on_the_allow_list(key):
    """CASESPEC_KEYS (PIN15-privacy-051): none of the 18 known keys of a case specification gets an unlisted-field row."""
    assert _unlisted(plan_fields({"casespec": {key: []}}, "hpo"), "/casespec") == []


@pytest.mark.parametrize(
    ("fields", "prefix"),
    [
        ({"phenopacket": {"surpriseKey": 1}}, "/phenopacket"),
        ({"phenopacket": {"subject": {"surpriseKey": 1}}}, "/phenopacket/subject"),
        ({"phenopacket": {"metaData": {"surpriseKey": 1}}}, "/phenopacket/metaData"),
        ({"casespec": {"surpriseKey": 1}}, "/casespec"),
    ],
)
def test_a_key_that_is_not_known_is_an_unlisted_row_that_never_names_the_key(fields, prefix):
    """The control of the allow-list tests above: a made-up key gives one unlisted-field row and its name is not written into any row."""
    plan = plan_fields(fields, "hpo")
    assert len(_unlisted(plan, prefix)) == 1
    assert all("surpriseKey" not in row.path for row in plan.rows)


def test_a_list_of_codes_may_hold_24_entries_and_not_25():
    """MAX_CODE_LIST = 24 (PIN15-privacy-018): a structural case-specification field is passed on as written only as a code or a list of at most 24 codes."""
    kept = plan_fields({"casespec": {"requested_stages": [f"S{n:02d}" for n in range(24)]}}, "hpo")
    assert not [row for row in kept.rows if row.path == "/casespec/requested_stages"]
    dropped = plan_fields({"casespec": {"requested_stages": [f"S{n:02d}" for n in range(25)]}}, "hpo")
    assert [(row.action, row.rule) for row in dropped.rows if row.path == "/casespec/requested_stages"] == [("drop", "value is not a short code")]
