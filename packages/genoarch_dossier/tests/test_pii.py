import dataclasses
import hashlib

import pytest
from genoarch_dossier import build, pii
from genoarch_dossier.assemble import assemble_raw
from genoarch_dossier.errors import InputError, PiiRefusal

from ._helpers import raw, step_of

DIGEST = hashlib.sha256(b"x").hexdigest()
EMAIL = "someone" + "@" + "example.invalid"
SSN_LIKE = "-".join(["123", "45", "6789"])
POSITIVE = [
    ("email address", EMAIL),
    ("email address", "first.last+tag" + "@" + "mail.example.invalid"),
    ("email address", "Contact: " + EMAIL + " for details"),
    ("phone number", "+44 20 7946 0000"),
    ("phone number", "+1 415 555 0100"),
    ("phone number", "(415) 555-0100"),
    ("phone number", "415-555-0100"),
    ("phone number", "020 7946 0000"),
    ("phone number", "07700 900123"),
    ("date of birth", "Date of birth: 2015-03-04"),
    ("date of birth", "DOB 04/03/2015"),
    ("date of birth", "born on 4 March 2015"),
    ("date of birth", "birthdate: March 4, 2015"),
    ("government identifier", SSN_LIKE),
    ("government identifier", "AB 12 34 56 C"),
    ("government identifier", "passport number X1234567"),
    ("government identifier", "Social security 123456789"),
    ("government identifier", "NHS number 943 476 5919"),
    ("record number", "MRN 00123456"),
    ("record number", "medical record number: A1234"),
    ("long identifier number", "ref 1234567890123 end"),
]
CLEAN = [
    "2026-12-23",
    "assembled 2026-12-23T10:00:00Z",
    "HP:0001250",
    "1-1000100-G-A",
    "v2026-09-01",
    DIGEST,
    "sha256:" + DIGEST,
    "0.871",
    "GRCh38",
    "SYNTH-RUN-0001",
    "ledger:S01",
    "prov_event:1042",
    "chr1:100000000-100000100",
    "UBERON:0000955",
    "rs12345678",
    "Open Targets 26.09",
    "pin-ot",
    "intervals meant to contain 90% of measured values contained 73.88% (65.8 to 82.14)",
    "120000 cells from 40 donors in 6 datasets",
    "The passport of this report is a research notice.",
    "born in the lab",
    "@types/node",
]


@pytest.mark.parametrize(("kind", "text"), POSITIVE, ids=[f"{kind}-{index}" for index, (kind, _) in enumerate(POSITIVE)])
def test_text_that_looks_like_personal_data_is_classified(kind, text):
    assert kind in pii.classify_text(text)


@pytest.mark.parametrize("text", CLEAN)
def test_ids_dates_hashes_and_numbers_are_not_mistaken_for_personal_data(text):
    assert pii.classify_text(text) == []


@pytest.mark.parametrize(("kind", "text"), POSITIVE, ids=[f"{kind}-{index}" for index, (kind, _) in enumerate(POSITIVE)])
def test_the_refusal_names_the_place_and_the_class_and_never_the_value(kind, text):
    data = raw()
    step_of(data, "S03")["summary"] = text
    with pytest.raises(PiiRefusal) as caught:
        build(data)
    message = str(caught.value)
    assert caught.value.pointer == "/steps/2/summary" and caught.value.exit_code == 4 and caught.value.code == "PII"
    assert text not in message and kind in message


@pytest.mark.parametrize(
    "where",
    [
        lambda d: d.update(synthetic_label="SYNTHETIC. Call " + "415-555-0100"),
        lambda d: d["pins"][0].update(attribution="Contact " + EMAIL),
        lambda d: d["reviews"][0].update(reviewer="Dr " + EMAIL),
        lambda d: d["coverage"][1].update(detail="born on 4 March 2015"),
        lambda d: d.update(built_from=["file of " + EMAIL]),
        lambda d: step_of(d, "S06")["gaps"][0].update(detail="Phone " + "+44 20 7946 0000"),
        lambda d: step_of(d, "S01")["rows"][0].update(note="MRN 00123456"),
        lambda d: step_of(d, "S01")["rows"][0].update(source="id " + SSN_LIKE),
    ],
)
def test_personal_data_is_refused_wherever_it_sits_in_the_input(where):
    data = raw()
    where(data)
    with pytest.raises(PiiRefusal):
        build(data)


@pytest.mark.parametrize(
    "key",
    [
        "email",
        "phone",
        "dob",
        "date_of_birth",
        "Birth-Date",
        "ssn",
        "passport",
        "national_id",
        "nhs_number",
        "mrn",
        "patient_name",
        "surname",
        "address",
        "postcode",
    ],
)
def test_a_field_name_for_personal_data_is_refused_even_when_its_value_is_harmless(key):
    data = raw()
    data["run"][key] = "x"
    with pytest.raises(PiiRefusal) as caught:
        build(data)
    assert "field name" in str(caught.value) and pii.is_pii_key(key)


def test_the_guard_runs_before_validation_so_a_personal_key_is_a_pii_refusal_not_an_input_error():
    data = raw()
    data["email"] = "x"
    with pytest.raises(PiiRefusal):
        build(data)
    data = raw()
    data["unknown"] = "x"
    with pytest.raises(InputError):
        build(data)


def test_a_key_that_is_itself_an_email_address_is_not_echoed():
    data = raw()
    data[EMAIL] = 1
    with pytest.raises(PiiRefusal) as caught:
        build(data)
    assert EMAIL not in str(caught.value) and "<key>" in caught.value.pointer


def test_scan_json_gives_pointers_through_lists_and_objects():
    value = {"a": [{"b": "fine"}, {"c": "reach me at " + EMAIL}]}
    assert [(f.pointer, f.kind) for f in pii.scan_json(value)] == [("/a/1/c", "email address")]


def test_the_dossier_guard_and_the_rendered_text_guard_refuse_personal_data():
    dossier = assemble_raw(raw())
    pii.check_dossier(dossier)
    with pytest.raises(PiiRefusal) as caught:
        pii.check_dossier(dataclasses.replace(dossier, sharing_note="Call " + "415-555-0100"))
    assert caught.value.pointer == "/sharing_note"
    with pytest.raises(PiiRefusal) as rendered:
        pii.check_rendered("see " + EMAIL, "output:md")
    assert rendered.value.pointer == "output:md" and EMAIL not in str(rendered.value)
    pii.check_rendered("2026-12-23 and " + DIGEST, "output:json")


def test_the_three_synthetic_inputs_contain_no_personal_data():
    for name in ("full_reported", "abstained_ranking", "denied_stage"):
        assert list(pii.scan_json(raw(name))) == []
