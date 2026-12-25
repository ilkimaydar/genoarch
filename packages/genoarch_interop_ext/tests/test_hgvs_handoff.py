"""SF4 task 4 (partial): the hand-off record for c. descriptions. The gate itself is genoarch_interop's."""

import pytest
from genoarch_interop_ext import OptionNotBuilt, Settings, handoff_hgvs
from genoarch_interop_ext.hgvs_handoff import HAND_OFF_TARGET

GENOMIC = "NC_000007.14:g.117559590A>G"
TRANSCRIPT = "NM_000492.4:c.1521_1523del"


def test_a_versioned_genomic_substitution_is_keyed_at_once():
    record = handoff_hgvs(GENOMIC)
    assert record.status == "keyed" and record.key == "7-117559590-A-G" and record.hand_off_to is None
    assert record.default_assumed[0] == {"decision": "D-SF4-2", "value": "default", "basis": "DEFAULT_ASSUMED"}


def test_a_transcript_description_waits_for_the_snapshot_and_is_not_converted():
    record = handoff_hgvs(TRANSCRIPT, build="GRCh38")
    assert record.status == "needs_transcript_snapshot" and record.key is None and record.hand_off_to == HAND_OFF_TARGET
    assert record.gate_code == "HGVS_NEEDS_TRANSCRIPT_SNAPSHOT" and "supply_transcript_snapshot" in record.needs


def test_an_injected_converter_is_used_and_its_answer_is_gated_again():
    seen = []

    def converter(text, build):
        seen.append(build)
        return GENOMIC

    record = handoff_hgvs(TRANSCRIPT, build="GRCh38", converter=converter)
    assert record.status == "converted" and record.key == "7-117559590-A-G" and seen == ["GRCh38"]
    unversioned = handoff_hgvs(TRANSCRIPT, build="GRCh38", converter=lambda t, b: "NC_000007:g.117559590A>G")
    assert unversioned.status == "refused" and unversioned.gate_code == "E_HGVS_UNVERSIONED"
    silent = handoff_hgvs(TRANSCRIPT, build="GRCh38", converter=lambda t, b: None)
    assert silent.status == "refused" and silent.gate_code == "E_CONVERTER_NO_ANSWER"


def test_other_refusals_pass_through_with_their_gate_code_and_never_repeat_the_input():
    record = handoff_hgvs("chr7:g.100000100C>T")
    assert record.status == "refused" and record.gate_code is not None
    assert "100000100" not in str(record.to_dict())
    assert handoff_hgvs(12).status == "refused"


def test_the_public_service_option_is_never_built():
    with pytest.raises(OptionNotBuilt):
        handoff_hgvs(GENOMIC, settings=Settings(identifier_policy="public_rest_hgvs"))
