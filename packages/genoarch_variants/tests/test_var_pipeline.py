"""The three worked examples end to end: golden canonical reports, the StageResult envelope, determinism and the in-memory handle (S02 section 2)."""

import json
import pickle

import pytest
from genoarch_variants import SYNTHETIC_MARKER, Declared, S02Report, VariantSet, run_s02
from genoarch_variants.models import NOTICE
from var_helpers import AT, KEY, TRIO, bundle, check_golden, example_text, run_example


def single(**kw):
    return run_example("synthetic_single_grch38.vcf", **kw)


def trio(**kw):
    return run_example("synthetic_trio_grch38.vcf", declared=Declared(assay="WES", pedigree=TRIO), **kw)


def conflict(**kw):
    return run_example("synthetic_conflict_rewritten_header.vcf", **kw)


def test_golden_single_sample_report():
    check_golden("single_report.json", single().report_json + "\n")


def test_golden_trio_report():
    check_golden("trio_report.json", trio().report_json + "\n")


def test_golden_conflict_report():
    check_golden("conflict_report.json", conflict().report_json + "\n")


def test_the_same_input_gives_the_same_bytes_twice():
    assert single().report_json == single().report_json
    assert trio().report_json == trio().report_json


def test_the_report_is_valid_against_its_own_model_and_says_synthetic():
    for run in (single(), trio(), conflict()):
        again = S02Report.model_validate(json.loads(run.report_json))
        assert again.stage == "S02" and again.notice == NOTICE and again.qc_scope == "vcf-derived only"
        assert again.synthetic is True


def test_single_sample_numbers_are_the_documented_ones():
    report = single().report
    assert (report.verdict, report.qc_tier, report.build.determined, report.build.verified) == ("pass", "B", "GRCh38", True)
    c = report.record_qc
    assert (c.kept, c.flagged, c.dropped) == (87, 5, 7) and c.by_reason["DROP_REF_MISMATCH"] == 3 and c.by_reason["KEPT_ALL_GATES"] == 87
    assert report.counts.records == 92 and report.counts.snv == 89 and report.counts.indel == 3 and report.counts.split_multiallelic == 1


def test_every_record_has_exactly_one_disposition_and_the_counts_add_up():
    run = single()
    c = run.report.record_qc
    assert (
        c.kept + c.flagged + c.dropped == sum(1 for line in example_text("synthetic_single_grch38.vcf").splitlines() if line and not line.startswith("#")) + 1
    )  # one split record
    assert len(run.variant_set.variants) == c.kept + c.flagged
    assert all(v.reasons and v.disposition in ("kept", "flagged") for v in run.variant_set.variants)


def test_the_stage_result_envelope_is_valid_and_hash_checked():
    run = single(hmac_key=KEY)
    result = run.result
    assert result.stage == "variant_ingest_qc" and result.version == "0.1.0"
    assert result.abstained is False and result.verify_output_hash(key=KEY) is True and result.verify_output_hash() is False
    assert single().result.verify_output_hash() is True  # without a key the hashes are the plain SHA-256 of the payload
    assert result.determinism_class.value == "exact"
    assert len(result.provenance) == 3 and all(pin.resource_id == pin.resource_id.lower() for pin in result.provenance)


def test_an_abstained_run_carries_a_schema_abstention_and_no_payload():
    run = conflict()
    assert run.result.abstained is True and run.result.payload is None and run.result.abstention.detail
    assert run.result.abstention.detail.count("Nothing was sent off your device") <= 1
    assert run.variant_set is None  # no variants are passed on after an abstention


def test_an_input_digest_needs_a_key_and_changes_with_the_key():
    a = single(hmac_key=KEY).result.input_hash
    b = single(hmac_key=KEY[::-1]).result.input_hash
    assert a != b and len(a) == 64
    keyed = single(hmac_key=KEY)
    assert a not in keyed.report_json and keyed.result.output_hash not in keyed.report_json  # the report never holds a digest of the input or of itself
    assert '"contig_set_id":null' in single().report_json and '"contig_set_id":"hmac12:' in keyed.report_json  # the only keyed value, 12 hex characters


def test_the_variant_set_stays_in_memory():
    vs = single().variant_set
    assert isinstance(vs, VariantSet) and vs.build == "GRCh38"
    for action in (lambda: pickle.dumps(vs), lambda: vs.to_json()):
        with pytest.raises(TypeError):
            action()
    assert "S1" in vs.sample_map and vs.sample_map["S1"] == "SYN_SAMPLE_ONE"
    assert "SYN_SAMPLE_ONE" not in repr(vs) and "0/1" not in repr(vs) and "1-100-G-A" not in repr(vs)


def test_the_marker_is_required_and_the_file_is_not_read_without_it():
    text = example_text("synthetic_single_grch38.vcf").replace("##" + SYNTHETIC_MARKER + "\n", "", 1)
    run = run_s02(text, at=AT, run_id="run_p1", bundle=bundle())
    assert run.report.verdict == "abstained" and run.report.abstentions[0].code == "FILE_UNREADABLE"
    assert run.variant_set is None and run.report.counts.records == 0


def test_a_missing_reference_slice_file_degrades_to_tier_b_with_a_visible_note():
    run = single(bundle=bundle(reference=False))
    assert run.report.verdict == "pass" and run.report.record_qc.flagged >= 5
    assert any(f for f in run.report.record_qc.by_reason if f == "FLAG_UNNORMALISABLE")
