"""SB1 sub-step 2a: the closed pipeline fingerprint read from a header, checked against the four expected SYNTHETIC examples (SB1 section 6)."""

import json
import re

import pytest
from genoarch_variants import SYNTHETIC_MARKER, Declared, HeaderClassifier, PipelineDeclared, build_fingerprint, parse_vcf, run_s02
from genoarch_variants.fingerprint import Pointer
from var_helpers import AT, EXAMPLES, KEY, bundle, make_vcf, snv_row

SB1 = EXAMPLES / "spec_copies" / "SB1"
EXPECTED = json.loads((SB1 / "expected" / "example_2a_fingerprints.json").read_text(encoding="utf-8"))
DECLARED = {
    "A": PipelineDeclared(platform="short_read", pointers=[Pointer(kind="CRAM_OR_BAM", held_by="user", user_text="a link that must never be kept")]),
    "B": PipelineDeclared(),
    "C": PipelineDeclared(),
    "D": PipelineDeclared(platform="short_read"),
}
FIELDS = ("state", "caller_family", "calling_mode", "discarded", "n_sample_columns", "file_format", "gvcf", "platform", "stamps", "raw_data_pointers", "schema")


def fingerprint_of(letter, key=None):
    header = (SB1 / "data" / f"synthetic_headers_{letter}.txt").read_text(encoding="utf-8")
    classifier = HeaderClassifier()
    parsed = parse_vcf(f"##{SYNTHETIC_MARKER}\n{header}", header_hook=classifier.feed)
    return build_fingerprint(classifier, parsed, None, DECLARED[letter], hmac_key=key, read_support_min=0.5, read_support_min_calls=50)


def expected_of(letter):
    item = EXPECTED[letter]
    return item["fingerprint"] if "fingerprint" in item else item


@pytest.mark.parametrize("letter", list("ABCD"))
def test_the_header_derived_fields_equal_the_expected_example(letter):
    got = json.loads(fingerprint_of(letter).model_dump_json(by_alias=True))
    want = expected_of(letter)
    for name in FIELDS:
        assert got[name] == want[name], (letter, name)
    assert (
        got["reference_flavour"]["value"] == want["reference_flavour"]["value"]
        and got["reference_flavour"]["evidence"] == want["reference_flavour"]["evidence"]
    )
    assert got["consequences"]["denovo_permit"] in ("not_assessed", "ok", "limited")
    assert got["consequences"]["stratum_caller_family"] == want["consequences"]["stratum_caller_family"]


def test_states_complete_partial_absent():
    assert [fingerprint_of(x).state for x in "ABCD"] == ["complete", "partial", "absent", "partial"]


def test_an_unlisted_contig_set_gets_a_keyed_twelve_hex_id_and_no_key_gives_none():
    keyed = fingerprint_of("D", KEY).reference_flavour
    assert keyed["value"] == "unlisted" and re.fullmatch(r"hmac12:[0-9a-f]{12}", keyed["contig_set_id"])
    assert fingerprint_of("D", KEY[::-1]).reference_flavour["contig_set_id"] != keyed["contig_set_id"]
    assert fingerprint_of("D").reference_flavour["contig_set_id"] is None


@pytest.mark.parametrize("letter", list("ABCD"))
def test_nothing_from_the_header_or_the_declaration_is_copied_into_the_fingerprint(letter):
    text = fingerprint_of(letter, KEY).model_dump_json(by_alias=True)
    for needle in ("CANARY", "PATIENT", "/home/", "/data/", "file://", "a link that must never be kept", "sample.cram"):
        assert needle not in text


def test_an_absent_pipeline_is_a_scoped_abstention_not_a_block():
    from var_helpers import panel_vcf

    run = run_s02(panel_vcf("GRCh38", 60, with_contig_line=False), at=AT, run_id="run_fp1", declared=Declared(assay="WES"), bundle=bundle())
    codes = [a.code for a in run.report.abstentions]
    assert codes == ["PIPELINE_UNDECLARED"] and run.report.pipeline["state"] == "absent"
    assert run.report.verdict == "pass" and run.report.qc_tier in ("B", "C")  # tier B at most, the run goes on
    assert run.report.abstentions[0].message == EXPECTED["C"]["abstention"]["message"]
    assert run.report.abstentions[0].resolves_with[0].action == EXPECTED["C"]["abstention"]["resolves_with"][0]["action"]


def test_the_fingerprint_summary_in_the_report_is_closed_vocabulary():
    run = run_s02(
        make_vcf(
            [snv_row(100, "G", "A")], extra_header=["##source=SynCallerA v3.2.1", "##SYN_AlignerX=0.7.4", "##commandline=tool --in /home/CANARY_CMD/x.cram"]
        ),
        at=AT,
        run_id="run_fp2",
        declared=Declared(assay="WES", build="GRCh38"),  # one record is too few panel sites, so the build is declared (S02 section 5)
        bundle=bundle(),
    )
    assert "CANARY_CMD" not in run.report_json and "/home/" not in run.report_json
    assert run.report.pipeline["caller_family"] == "SYN_CALLER_A" and run.report.pipeline["discarded"]["command_line"] == 1


def test_a_registry_is_not_built_so_recommendations_stay_empty():
    assert expected_of("A")["recommendations"] and fingerprint_of("A").recommendations == []  # SB1-06 is NOT BUILT (licence and owner decision)
