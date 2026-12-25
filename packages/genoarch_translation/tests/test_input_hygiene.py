"""Input refusals that keep typed text out of every output: what a case id may hold, and what a refusal may repeat (VER14-F23, VER14-F28)."""

import pytest
from genoarch_translation import DossierRefused, assemble_from_dict
from genoarch_translation.inputs import BlockCase
from pydantic import ValidationError

NAMES_AND_DATES = [
    "Jane Doe born 1980-01-01",  # the reviewer's probe string: a sentence with a name and a date
    "1980-01-01",
    "SYNTH-1980-01-01",
    "born 01/02/1980",
    "01/02/1980",
    "SYNTH 001",
    "SYNTH-001\n",
    " SYNTH-001",
    "",
    "S-" * 32 + "S",
    "-SYNTH",
]


@pytest.mark.parametrize("case_id", NAMES_AND_DATES)
def test_a_case_id_that_is_a_sentence_or_a_date_is_refused_and_never_printed(doc, case_id):
    # VER14-F23: 'Jane Doe born 1980-01-01' was accepted as case_id and printed in the JSON, the Markdown and the header.
    doc["case_id"] = case_id
    with pytest.raises(DossierRefused) as err:
        assemble_from_dict(doc)
    assert err.value.code == "S15-REFUSE-INPUT" and err.value.pointer == "/case_id"
    assert "Jane" not in err.value.message and "1980" not in err.value.message


@pytest.mark.parametrize("case_id", NAMES_AND_DATES)
def test_a_block_case_refuses_the_same_case_ids(case_id):
    raw = {"profile": "internal", "case_id": case_id, "run_id": "run_SYNTH_0015", "knowledge_asof": "2026-12-23", "run_at": "2026-12-23T12:30:00Z", "pins": {}}
    with pytest.raises(ValidationError):
        BlockCase.model_validate(raw)


@pytest.mark.parametrize("case_id", ["SYNTH-S15-001", "SYNTH:case_1", "case.A-2", "a", "S-" * 32])
def test_an_identifier_shaped_case_id_is_accepted(doc, case_id):
    doc["case_id"] = case_id
    assert assemble_from_dict(doc).header.case_id == case_id
