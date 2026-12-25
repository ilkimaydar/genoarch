"""The c. to g. mapper over the annotation reference: independent arithmetic, both strands, the 5' UTR and every refusal."""
import re

import pytest
from genoarch_annotate import Reference
from genoarch_intake.bridge import hgvs_g_to_key
from genoarch_intake.handoff import Handoff, HandoffRequest, TranscriptSnapshotRef, build_requests
from genoarch_intake_ext import AnnotateTranscriptMapper, snapshot_for
from genoarch_intake_ext.mapper import key_to_hgvs_g

from ._helpers import REFERENCE_PATH, example_models, form, reference

RUN = "2000-01-01T00:00:00Z"
COMP = {"A": "T", "C": "G", "G": "C", "T": "A"}


def request(hgvs_c, gene="GENEA", variant_id="V09"):
    return HandoffRequest(
        variant_id=variant_id, test_id="T01", gene=gene, hgvs_c=hgvs_c, hgvs_g=None, reported_assembly="UNKNOWN", target_assembly="GRCh38", report_year=2014
    )


def expected_key(asset, c_text):
    """The key of a c. substitution by plain arithmetic on the asset's JSON: transcript position, exon walk, strand, complement (independent of the package)."""
    accession, change = c_text.split(":c.")
    match = re.fullmatch(r"(-?)([0-9]+)([ACGT])>([ACGT])", change)
    tx = next(t for t in asset["transcripts"] if t["accession"] == accession)
    contig = next(c for c in asset["contigs"] if c["accession"] == tx["contig"])
    position = tx["cds_start_tx"] - int(match[2]) if match[1] else tx["cds_start_tx"] + int(match[2]) - 1
    exons = tx["exons"] if tx["strand"] == "+" else tx["exons"][::-1]
    for a, b in exons:
        if position <= b - a + 1:
            g = a + position - 1 if tx["strand"] == "+" else b - position + 1
            break
        position -= b - a + 1
    ref, alt = (match[3], match[4]) if tx["strand"] == "+" else (COMP[match[3]], COMP[match[4]])
    assert contig["sequence"][g - 1] == ref
    return f"{contig['key_name']}-{g}-{ref}-{alt}"


@pytest.fixture(scope="module")
def mapper():
    return AnnotateTranscriptMapper(reference(), RUN)


@pytest.fixture(scope="module")
def snapshot():
    return snapshot_for(reference(), "synthetic-snapshot-1", "2026-12-01")


def test_a_key_becomes_the_genomic_string_and_back():
    assert key_to_hgvs_g("1-61-A-C") == "chr1:g.61A>C" and key_to_hgvs_g("X-100-AT-A") == "chrX:g.100AT>A"
    assert hgvs_g_to_key("chr1:g.61A>C") == "1-61-A-C"


@pytest.mark.parametrize("key", ["MT-100-A-G", "1-61-A", "chr1-61-A-C", "1-0x-A-C", "", "1-61-N-C"])
def test_a_key_that_is_not_plain_gives_none(key):
    assert key_to_hgvs_g(key) is None


def test_the_snapshot_takes_its_build_from_the_reference():
    ref = reference()
    snap = snapshot_for(ref, "synthetic-snapshot-1", "2026-12-01")
    assert (snap.build, snap.snapshot_id, snap.released) == (ref.build, "synthetic-snapshot-1", "2026-12-01")


POSITIONS = [("NM_999000001.1", 31), ("NM_999000001.1", 100), ("NM_999000001.1", 140), ("NM_999000002.1", 40), ("NM_999000002.1", 5), ("NM_999000002.1", 200)]


@pytest.mark.parametrize("strand_and_position", POSITIONS)
def test_coding_positions_on_both_strands_match_the_independent_arithmetic(mapper, snapshot, strand_and_position):
    import json

    asset = json.loads(REFERENCE_PATH.read_text(encoding="utf-8"))
    accession, position = strand_and_position
    tx = next(t for t in asset["transcripts"] if t["accession"] == accession)
    contig = next(c for c in asset["contigs"] if c["accession"] == tx["contig"])
    probe = Reference(asset).transcripts[accession].c_to_g(str(position))  # only used to find the base to write; the expected key is computed apart
    ref = contig["sequence"][probe - 1] if tx["strand"] == "+" else COMP[contig["sequence"][probe - 1]]
    alt = "ACGT"[("ACGT".index(ref) + 2) % 4]
    c_text = f"{accession}:c.{position}{ref}>{alt}"
    answer = mapper.map_c_to_g(request(c_text, gene=tx["gene"]), snapshot)
    assert answer is not None and hgvs_g_to_key(answer) == expected_key(asset, c_text)


def test_a_five_prime_utr_position_maps(mapper, snapshot):
    import json

    asset = json.loads(REFERENCE_PATH.read_text(encoding="utf-8"))
    ref = asset["contigs"][0]["sequence"][27]  # c.-3 of the plus-strand transcript is transcript position 8, genomic position 28
    alt = "ACGT"[("ACGT".index(ref) + 1) % 4]
    c_text = f"NM_999000001.1:c.-3{ref}>{alt}"
    answer = mapper.map_c_to_g(request(c_text), snapshot)
    assert answer is not None and hgvs_g_to_key(answer) == expected_key(asset, c_text) == f"1-28-{ref}-{alt}"


def test_the_example_requests_are_mapped_end_to_end_through_the_contract(mapper, snapshot):
    case, intake, _result = example_models()
    report = Handoff(snapshot, mapper).run(case, intake)
    by_id = {o.variant_id: o for o in report.outcomes}
    assert (by_id["V01"].status, by_id["V01"].key) == ("MAPPED", "1-61-A-C") and (by_id["V02"].status, by_id["V02"].key) == ("MAPPED", "2-331-C-A")
    assert by_id["V03"].status == "ABSTAINED" and by_id["V03"].code == "HANDOFF_LIFTOVER_NEEDED"
    assert report.snapshot_id == "synthetic-snapshot-1" and report.counts == {"ABSTAINED": 1, "MAPPED": 2}
    assert [r.variant_id for r in build_requests(case, intake)] == ["V01", "V02", "V03"]


def test_without_the_mapper_the_same_requests_abstain_so_the_mapper_changes_the_output(snapshot):
    case, intake, _result = example_models()
    report = Handoff().run(case, intake)
    assert {o.code for o in report.outcomes if o.variant_id in ("V01", "V02")} == {"HANDOFF_NO_TRANSCRIPT_SNAPSHOT"}
    assert {o.code for o in Handoff(snapshot).run(case, intake).outcomes if o.variant_id == "V01"} == {"HANDOFF_MAPPER_NOT_WIRED"}


def test_a_wrong_reference_base_gives_no_answer_and_the_contract_abstains(mapper, snapshot):
    case, intake, _result = example_models()
    written = intake.prior_variants[0].hgvs_c or ""
    wrong = re.sub(r"c\.([0-9]+)([ACGT])>([ACGT])", lambda m: f"c.{m[1]}{COMP[m[2]]}>{m[3]}", written)
    assert wrong != written
    assert mapper.map_c_to_g(request(wrong), snapshot) is None
    outcome = Handoff(snapshot, mapper).resolve(request(wrong))
    assert outcome.status == "ABSTAINED" and outcome.code == "HANDOFF_MAPPER_NO_RESULT"


def test_a_transcript_that_is_not_pinned_gives_no_answer(mapper, snapshot):
    assert mapper.map_c_to_g(request("NM_999000009.1:c.31A>C"), snapshot) is None


def test_a_snapshot_on_another_build_than_the_reference_gives_no_answer(mapper):
    other = TranscriptSnapshotRef(snapshot_id="synthetic-snapshot-2", build="GRCh37", released="2026-12-01")
    assert mapper.map_c_to_g(request("NM_999000001.1:c.31A>C"), other) is None


def test_a_request_without_a_c_string_gives_no_answer(mapper, snapshot):
    assert mapper.map_c_to_g(request(None), snapshot) is None


def test_a_position_past_the_transcript_end_gives_no_answer(mapper, snapshot):
    assert mapper.map_c_to_g(request("NM_999000001.1:c.9999A>C"), snapshot) is None


def test_the_check_is_deterministic_and_carries_the_injected_stamp(mapper, snapshot):
    first, second = mapper.check(request("NM_999000001.1:c.31A>C"), snapshot), mapper.check(request("NM_999000001.1:c.31A>C"), snapshot)
    assert first == second and first["validator"]["run_utc"] == RUN


def test_the_reference_asset_is_synthetic_and_the_package_reads_only_such_assets():
    asset = form()["reference"]
    assert asset["synthetic"] is True and asset["synthetic_notice"] == "SYNTHETIC, not a real person"
    with pytest.raises(ValueError):
        Reference({**asset, "synthetic": False})
