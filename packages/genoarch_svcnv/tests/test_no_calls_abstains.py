"""VER11-013: a file set that yields no call (header only, every record dropped, only files of a kind this package does not parse) abstains with the A10
reason `no_evidence_found`. It is never reported as a `partial` result with no reason. Every record here is SYNTHETIC (no real person)."""

from __future__ import annotations

from genoarch_svcnv import CODE_REASONS, analyse, to_platform

from ._helpers import bundle, row, vcf

DROPPED = row(filt="LowQual")  # FILTER is not PASS, and the worked example keeps pass_only on: the record is dropped with a count


def _run(text: str):
    b = bundle()
    name = next(iter(b.files))
    return analyse(b.inp, {name: text}, genes=b.genes, dosage=b.dosage, frequency=b.frequency, recurrent=b.recurrent)


def test_a_header_only_file_abstains_with_no_evidence_found():
    out = _run(vcf())
    assert out["verdict"] == "abstained" and out["events"] == [] and out["qc"]["counts"]["records"] == 0
    assert [a["code"] for a in out["abstentions"]] == ["NO_CALLS"]
    item = out["abstentions"][0]
    assert item["reason"] == "no_evidence_found" and item["resolves_with"] and item["message"].strip()
    assert to_platform(item).abstention.reason.value == "no_evidence_found"


def test_a_file_whose_records_are_all_dropped_abstains_and_still_counts_the_drops():
    out = _run(vcf(DROPPED))
    assert out["verdict"] == "abstained" and out["events"] == [] and [a["code"] for a in out["abstentions"]] == ["NO_CALLS"]
    assert out["qc"]["counts"]["records"] == 1 and out["qc"]["counts"]["dropped"] == 1


def test_the_message_does_not_turn_the_absence_of_a_call_into_a_finding():
    message = _run(vcf())["abstentions"][0]["message"]
    assert "not evidence" in message and "no structural variant" in message
    lowered = message.lower()
    assert not any(word in lowered for word in ("diagnos", "clinical", "benign", "safe", "normal"))


def test_a_run_with_a_surviving_call_does_not_get_the_abstention():
    out = _run(vcf(row()))
    assert out["events"] and all(a["code"] != "NO_CALLS" for a in out["abstentions"])


def test_the_new_code_is_in_the_code_table_with_its_a10_reason():
    assert CODE_REASONS["NO_CALLS"][0] == "no_evidence_found"
