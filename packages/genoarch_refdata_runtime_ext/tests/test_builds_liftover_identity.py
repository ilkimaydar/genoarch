"""T-08 (build rows and sequence-collection digests), T-09 (liftover router and report, DEFAULT_ASSUMED D-SF5-1 a), T-11 (allele identity, DEFAULT_ASSUMED
D-SF5-6 a)."""

from __future__ import annotations

import pytest
from genoarch_refdata_runtime_ext import (
    ChainLifter,
    EgressLog,
    Settings,
    build_report,
    caid_lookup_allowed,
    choose_route,
    compare_lookups,
    lift_all,
    local_key,
    lookup_caid,
    parse_chain,
    record_decision,
    round_trip,
    seqcol_digest,
    sequence_digest,
    vrs_allele_id,
)
from genoarch_refdata_runtime_ext.builds import (
    SEQCOL_PENDING,
    accession_issues,
    build_row_from_fasta,
    build_row_without_sequence,
    compare_collections,
    coordinate_build_issues,
    length_issues,
    parse_fasta,
    prefer_native_build,
    sha512t24u,
)
from genoarch_refdata_runtime_ext.identity import EgressRecord, identity_issues, trim_allele
from genoarch_refdata_runtime_ext.liftover import ChainPinMismatch, chain_digest, classify_ensembl_response

from ._helpers import decided_registry, registry_of, resource_dict, seed_registry

FASTA = ">chr_a first synthetic contig\nACGTACGTAC\nGGTT\n>chr_b\nTTTTGGGGCC\n"
CHAIN = "chain 1000 1 1000 + 0 1000 1 1000 + 0 1000 1\n300 100 100\n500\nchain 900 2 800 + 0 800 2 800 - 0 800 2\n800\n"
REFERENCE = {"1": {"100": "A", "700": "A"}, "2": {"701": "T"}}


def reader(contig, start, end):
    return "".join(REFERENCE.get(contig, {}).get(str(p), "N") for p in range(start, end + 1))


# ---------------------------------------------------------------- T-08


def test_digest_of_known_text_is_stable():
    """sha512t24u is base64url of the first 24 bytes of SHA-512 (24 bytes encode to 32 characters)."""
    out = sha512t24u(b"ACGT")
    assert len(out) == 32 and "=" not in out and "+" not in out and "/" not in out
    assert sha512t24u(b"ACGT") == out != sha512t24u(b"ACGA")
    assert sequence_digest("acgt") == sequence_digest("ACGT") and sequence_digest("ACGT").startswith("SQ.")


def test_fasta_parse_and_build_row():
    assert parse_fasta(FASTA) == [("chr_a", "ACGTACGTACGGTT"), ("chr_b", "TTTTGGGGCC")]
    row = build_row_from_fasta("SYNTH1", ["SYNTH_ACC_1"], FASTA)
    assert row.names == ("chr_a", "chr_b") and row.lengths == (14, 10) and row.seqcol and row.flag is None
    assert build_row_from_fasta("SYNTH1", ["SYNTH_ACC_1"], FASTA).seqcol == row.seqcol  # deterministic
    with pytest.raises(ValueError):
        parse_fasta("ACGT\n")
    with pytest.raises(ValueError):
        build_row_from_fasta("SYNTH1", [], ">x\nAC\n>x\nGT\n")


def test_row_without_sequence_is_flagged_and_invents_no_digest():
    row = build_row_without_sequence("GRCh38", ["GCF_000001405.38"], {"1": 248956422})
    assert row.seqcol is None and row.flag == SEQCOL_PENDING and row.to_dict()["seqcol_digest"] is None


def test_collection_digest_changes_with_names_lengths_and_order():
    names, lengths = ["a", "b"], [3, 4]
    seqs = [sequence_digest("ACG"), sequence_digest("TTTT")]
    base = seqcol_digest(names, lengths, seqs)
    assert seqcol_digest(["b", "a"], lengths[::-1], seqs[::-1]) != base
    assert seqcol_digest(["a", "c"], lengths, seqs) != base
    with pytest.raises(ValueError):
        seqcol_digest(["a"], [1, 2], seqs)


def test_collection_relations():
    a = build_row_from_fasta("A", [], FASTA)
    renamed = build_row_from_fasta("B", [], FASTA.replace("chr_a", "1").replace("chr_b", "2"))
    reordered = build_row_from_fasta("C", [], ">chr_b\nTTTTGGGGCC\n>chr_a\nACGTACGTACGGTT\n")
    subset = build_row_from_fasta("D", [], ">chr_a\nACGTACGTACGGTT\n")
    other = build_row_from_fasta("E", [], ">x\nAAAA\n")
    assert compare_collections(a, a) == "identical"
    assert compare_collections(a, renamed) == "same_sequences_other_names"
    assert compare_collections(a, reordered) == "same_sequences_other_order"
    assert compare_collections(subset, a) == "subset" and compare_collections(a, subset) == "superset"
    assert compare_collections(a, other) == "different"


def test_accession_and_length_checks():
    good = build_row_without_sequence("GRCh38", ["GCF_000001405.38"], {"1": 248956422})
    bad_acc = build_row_without_sequence("GRCh38", ["GCF_000001405.25"], {"1": 248956422})
    bad_len = build_row_without_sequence("GRCh38", ["GCF_000001405.38"], {"1": 1})
    assert accession_issues(good) == [] and accession_issues(bad_acc)[0].code == "BUILD_ACCESSION_UNEXPECTED"
    assert length_issues(good) == [] and length_issues(bad_len)[0].code == "BUILD_LENGTH_MISMATCH"


def test_coordinate_bearing_resources_record_a_build():
    recorded = resource_dict("coord.res")
    recorded["genome_build"] = "GRCh38"
    registry = registry_of(recorded, resource_dict("plain.res"))
    assert coordinate_build_issues(registry, ["coord.res"]) == []
    assert {i.code for i in coordinate_build_issues(registry, ["plain.res", "not.there"])} == {"BUILD_NOT_RECORDED", "BUILD_RESOURCE_UNREGISTERED"}
    # a finding about the spec's own seed: its coordinate-bearing rows do not record a build yet
    assert coordinate_build_issues(seed_registry(), ["clinvar.monthly"])[0].code == "BUILD_NOT_RECORDED"


def test_native_build_file_is_preferred():
    assert prefer_native_build({"GRCh37": "a.vcf", "GRCh38": "b.vcf"}, "GRCh38") == ("b.vcf", False)
    assert prefer_native_build({"GRCh37": "a.vcf"}, "GRCh38") == ("a.vcf", True)
    assert prefer_native_build({}, "GRCh38") == (None, True)


# ---------------------------------------------------------------- T-09


def test_chain_parse_and_malformed_input():
    chains = parse_chain(CHAIN)
    assert [c.t_name for c in chains] == ["1", "2"] and chains[1].q_strand == "-" and chains[0].blocks == ((0, 0, 300), (400, 400, 500))
    for bad in ("300 1 1\n", "chain 1 a\n1\n", CHAIN.replace("500\n", "500 1 1\n", 1)):
        with pytest.raises(ValueError):
            parse_chain(bad)


def test_five_outcomes_sum_to_n_in_with_strand_flip_and_swap():
    lifter = ChainLifter(parse_chain(CHAIN), target_reference=reader, target_contigs=["1", "2"])
    variants = [("1", 100, "A", "G"), ("1", 350, "C", "T"), ("1", 700, "G", "A"), ("2", 100, "A", "C"), ("3", 5, "A", "T")]
    records = [lifter.lift(v) for v in variants]
    assert [r.outcome for r in records] == ["mapped", "unmapped", "mapped_ref_swapped", "mapped", "unmapped"]
    assert records[2].lifted == ("1", 700, "A", "G") and records[3].lifted == ("2", 701, "T", "G") and records[3].strand_flipped
    report = build_report(records, route="ucsc_chain", src_build="GRCh37", dst_build="GRCh38", chain_sha256="0" * 64)
    assert sum(report.outcome.values()) == report.n_in == 5 and report.strand_flipped == 1 and report.abstain is True and report.failure_rate == 0.4


def test_other_outcomes_multi_hit_partial_ref_mismatch_and_contig():
    doubled = CHAIN + "chain 500 1 1000 + 0 1000 9 1000 + 0 1000 3\n1000\n"
    lifter = ChainLifter(parse_chain(doubled), target_reference=reader, target_contigs=["1", "2"])
    assert lifter.lift(("1", 100, "A", "G")).outcome == "multi_hit"
    plain = ChainLifter(parse_chain(CHAIN), target_reference=reader, target_contigs=["1", "2"])
    assert plain.lift(("1", 299, "AAA", "A")).outcome == "partial"
    assert plain.lift(("1", 100, "T", "G")).outcome == "ref_mismatch_unrecovered"
    assert ChainLifter(parse_chain(CHAIN), target_contigs=["2"]).lift(("1", 100, "A", "G")).outcome == "contig_not_in_target"


def test_report_without_a_reference_says_the_ref_check_was_skipped():
    records = ChainLifter(parse_chain(CHAIN)).lift(("1", 100, "A", "G"))
    report = build_report([records], route="ucsc_chain", src_build="GRCh37", dst_build="GRCh38", chain_sha256=None, ref_checked=False)
    assert "skipped" in report.note and report.abstain is False
    assert build_report([], route="ucsc_chain", src_build="GRCh37", dst_build="GRCh38", chain_sha256=None).abstain is False


def test_failure_rate_at_the_limit_does_not_abstain_but_above_it_does():
    outcomes = ["mapped"] * 49 + ["unmapped"]
    from genoarch_refdata_runtime_ext.liftover import LiftRecord

    at = build_report([LiftRecord(o, False, None) for o in outcomes], route="ucsc_chain", src_build="GRCh37", dst_build="GRCh38", chain_sha256=None)
    assert at.failure_rate == 0.02 and at.abstain is False
    above = build_report(
        [LiftRecord(o, False, None) for o in outcomes[:-1] + ["unmapped", "unmapped"]],
        route="ucsc_chain",
        src_build="GRCh37",
        dst_build="GRCh38",
        chain_sha256=None,
    )
    assert above.abstain is True


@pytest.mark.parametrize(
    ("n_in", "failed", "expected"), [(20000, 400, False), (20000, 401, True), (100000, 2000, False), (100000, 2005, True), (10000, 201, True)]
)
def test_the_two_percent_limit_is_applied_to_the_unrounded_rate(n_in, failed, expected):
    # VER20-58-1: 401 of 20000 is 2.005 percent; rounding to four places gave 0.02 and no abstention.
    from genoarch_refdata_runtime_ext.liftover import LiftRecord
    from genoarch_refdata_runtime_ext.models import validate_lift_report

    records = [LiftRecord("unmapped", False, None)] * failed + [LiftRecord("mapped", False, None)] * (n_in - failed)
    report = build_report(records, route="ucsc_chain", src_build="GRCh37", dst_build="GRCh38", chain_sha256=None)
    assert report.abstain is expected
    assert not [i for i in validate_lift_report(report.to_dict()) if i.code == "LIFT_ABSTAIN_FLAG"]
    assert [i.code for i in validate_lift_report({**report.to_dict(), "abstain": not expected})].count("LIFT_ABSTAIN_FLAG") == 1


def test_lift_all_checks_the_chain_pin_and_never_substitutes():
    registry = decided_registry()
    data = CHAIN.encode("utf-8")
    variants = [("1", 100, "A", "G"), ("1", 700, "G", "A")]
    report, abstention, records = lift_all(
        registry, variants, "GRCh37", "GRCh38", chain_bytes=data, pinned_sha256=chain_digest(data), target_reference=reader, target_contigs=["1", "2"]
    )
    assert abstention is None and report.chain_sha256 == chain_digest(data) and len(records) == 2
    with pytest.raises(ChainPinMismatch):
        lift_all(registry, variants, "GRCh37", "GRCh38", chain_bytes=data, pinned_sha256="0" * 64)
    _, held = lift_all(registry, variants, "GRCh37", "GRCh38", chain_bytes=None, pinned_sha256=chain_digest(data))[:2]
    assert held.reason == "chain_not_held"


def test_route_closed_is_a_coded_abstention_not_a_silent_fallback():
    """DEFAULT_ASSUMED D-SF5-1 a: another operator profile changes the route."""
    registry = decided_registry()
    assert choose_route(registry, "GRCh37", "GRCh38", Settings()).route == "ucsc_chain"
    closed = choose_route(registry, "GRCh37", "GRCh38", Settings(operator_profile="refuse_ucsc"), single_variant=False)
    assert closed.route == "none" and closed.code == "LIFT_FAILURE" and closed.reason == "route_closed"
    _, abstention, _ = lift_all(
        registry,
        [("1", 100, "A", "G")] * 2,
        "GRCh37",
        "GRCh38",
        chain_bytes=CHAIN.encode(),
        pinned_sha256=chain_digest(CHAIN.encode()),
        settings=Settings(operator_profile="refuse_ucsc"),
    )
    assert abstention.code == "LIFT_FAILURE" and abstention.reason == "route_closed"


def test_undecided_chain_is_closed_in_the_seed():
    assert choose_route(seed_registry(), "GRCh37", "GRCh38").route in ("none", "ensembl_map")


def test_unknown_build_pair_has_no_route():
    assert choose_route(decided_registry(), "GRCh38", "GRCh99").reason == "no_route_listed"


def test_round_trip_counts_discordant_and_back_failed():
    lifter = ChainLifter(parse_chain(CHAIN), target_contigs=["1", "2"])
    back = ChainLifter(parse_chain("chain 1000 1 1000 + 0 1000 1 1000 + 0 1000 1\n1000\n"))
    counts = round_trip([("1", 100, "A", "G"), ("1", 350, "C", "T")], lifter.lift, back.lift)
    assert counts == {"n": 2, "lifted": 1, "back_failed": 0, "discordant": 0}


def test_ensembl_map_answers_are_classified_from_fixtures():
    one = {"mappings": [{"original": {"start": 5, "end": 5, "strand": 1}, "mapped": {"start": 9, "end": 9, "strand": -1}}]}
    assert classify_ensembl_response(one) == ("mapped", True)
    assert classify_ensembl_response({"mappings": []}) == ("unmapped", False)
    assert classify_ensembl_response({"mappings": [one["mappings"][0]] * 2})[0] == "multi_hit"
    wider = {"mappings": [{"original": {"start": 5, "end": 6, "strand": 1}, "mapped": {"start": 9, "end": 9, "strand": 1}}]}
    assert classify_ensembl_response(wider)[0] == "partial"


# ---------------------------------------------------------------- T-11


def test_local_key_is_tagged_and_a_refusal_keeps_its_code():
    ok = local_key("1", 100, "A", "T", "GRCh38")
    assert ok.ok and ok.tagged == "GRCh38:1-100-A-T"
    bad = local_key("1", 100, "A", "T", "GRCh99")
    assert not bad.ok and bad.key is None and bad.code and bad.tagged is None


def test_trim_and_vrs_identifier_properties():
    assert trim_allele(10, "AC", "AT") == (11, "C", "T")
    seq = sequence_digest("ACGTACGTAC")
    a = vrs_allele_id(seq, 4, "T", "C")
    assert a.identifier.startswith("ga4gh:VA.") and a.serialisation_verified is False and "unverified" in a.vrs_version
    assert vrs_allele_id(seq, 4, "t", "c") == a  # case does not matter
    assert vrs_allele_id(seq, 3, "GT", "GC").identifier == a.identifier  # a shared prefix is trimmed
    assert vrs_allele_id(seq, 4, "T", "G").identifier != a.identifier
    assert vrs_allele_id(sequence_digest("ACGTACGTAA"), 4, "T", "C").identifier != a.identifier
    assert vrs_allele_id(seq, 4, "T", "C", vrs_version="other").vrs_version == "other"


def _registry_with_open_allele_registry():
    """The decided seed with the Allele Registry recorded as class A (a synthetic assumption, terms UNVERIFIED), so the gate depends on the setting alone."""
    return record_decision(
        decided_registry(), "clingen.allele_registry", "A", "D-SF5-2", "c", recorded_by="SYNTHETIC ASSUMPTION", on="2026-12-25", evidence="synthetic assumption"
    )


def test_caid_is_off_for_patient_variants_by_default_and_a_setting_changes_the_output():
    """DEFAULT_ASSUMED D-SF5-6 a: no lookup for a patient-derived variant. With another value the same call is sent, and the egress check then flags it."""
    registry = _registry_with_open_allele_registry()
    calls = []

    def transport(hgvs):
        calls.append(hgvs)
        return {"caid": "SYN-CA-1"}

    log = EgressLog()
    args = (registry, "GRCh38:1-100-A-T", "SYNTH:c.1A>T", "case_derived")
    lookup, decision = lookup_caid(*args, transport=transport, log=log, today="2026-12-25")
    assert lookup is None and (decision.code, decision.reason) == ("CAID_LOOKUP_OFF", "caid_off_for_patient_derived_variants") and calls == []
    assert [(r.outcome, r.fields_sent) for r in log.records] == [("refused", ())] and identity_issues(log) == []

    other = Settings(caid_lookup_patient_variants="allowed")
    sent, decision = lookup_caid(*args, transport=transport, log=log, today="2026-12-25", settings=other)
    assert decision.allowed and sent is not None and sent.caid == "SYN-CA-1" and sent.lookup_date == "2026-12-25" and calls == ["SYNTH:c.1A>T"]
    assert log.records[-1].fields_sent == ("hgvs",) and log.records[-1].patient_data is True
    assert [i.code for i in identity_issues(log)] == ["EGRESS_PATIENT_SENT"]


def test_public_clinvar_alleles_may_be_looked_up_when_the_route_is_open():
    registry = _registry_with_open_allele_registry()
    public, decision = lookup_caid(
        registry, "GRCh38:1-100-A-T", "SYNTH:c.1A>T", "clinvar_public", transport=lambda hgvs: {"caid": "SYN-CA-2"}, log=EgressLog(), today="2026-12-25"
    )
    assert decision.allowed and public.caid == "SYN-CA-2"
    assert caid_lookup_allowed(registry, "clinvar_public").allowed is True


def test_class_u_allele_registry_closes_every_lookup():
    closed = caid_lookup_allowed(decided_registry(), "clinvar_public")
    assert (closed.allowed, closed.reason) == (False, "class_unresolved")


def test_a_sent_patient_record_and_a_value_like_field_are_flagged():
    log = EgressLog()
    log.add(EgressRecord("svc", ("hgvs",), True))
    log.add(EgressRecord("svc", ("1-100-A-T",), False))
    assert {i.code for i in identity_issues(log)} == {"EGRESS_PATIENT_SENT", "EGRESS_VALUE_LIKE"}


def test_unregistered_allele_registry_closes_the_lookup():
    decision = caid_lookup_allowed(registry_of(resource_dict("other.res")), "clinvar_public")
    assert decision.allowed is False and decision.reason == "unregistered_resource"


def test_merge_and_split_rule():
    old = {"k1": "CA1", "k2": "CA2", "k3": "CA3", "k4": "CA3", "k5": "CA5", "k6": "CA6"}
    new = {"k1": "CA1", "k2": "CA9", "k3": "CA3", "k4": "CA4", "k5": "CA5", "k6": None}
    out = compare_lookups(old, new)
    assert out["unchanged"] == ["k1", "k3", "k5"] and out["renamed"] == ["k2"] and out["gone"] == ["k6"] and out["split"] == ["k4"]
    merged = compare_lookups({"a": "CA1", "b": "CA2"}, {"a": "CA7", "b": "CA7"})
    assert merged["merged"] == ["a", "b"]
