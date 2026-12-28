"""Frequency states and the size, class and stratum bins."""

import pytest
from genoarch_svcnv.bins import class_bin, direction, size_bin, stratum
from genoarch_svcnv.dosage import TableError
from genoarch_svcnv.freq import ReplayFrequencySource, frequency_state
from genoarch_svcnv.merge import merge_calls
from genoarch_svcnv.parse_vcf import parse_sv_vcf

from ._helpers import row, vcf

TABLE = "#SYNTHETIC\n3\t1000001\t1180000\tDEL\t0.0100\n3\t1000001\t1180000\tDUP\t0.5\n5\t10\t100000\tDEL\t0.0001\n"


def event(**kw):
    events, _ = merge_calls(parse_sv_vcf(vcf(row(**kw)), caller="t").calls)
    return events[0]


def test_states():
    source = ReplayFrequencySource.from_text(TABLE, "synthetic replay", resource_id="synthetic_gnomad_sv")
    common = frequency_state(event(), source)
    assert common == {"dataset": "synthetic replay", "state": "COMMON", "matches": 1}  # 0.01 is the threshold and counts as common
    assert frequency_state(event(chrom="5", pos=20, info="SVTYPE=DEL;END=99000"), source)["state"] == "RARE_OBSERVED"
    absent = frequency_state(event(chrom="7"), source)
    assert absent["state"] == "ABSENT_NOT_CERTIFIED" and absent["matches"] == 0
    assert frequency_state(event(), None) == {"dataset": None, "state": "NOT_QUERIED", "matches": None}


def test_type_and_overlap_threshold():
    source = ReplayFrequencySource.from_text(TABLE, "d", resource_id="synthetic_gnomad_sv")
    half = event(pos=1000001, info="SVTYPE=DEL;END=1090000;SVLEN=-89999")
    assert frequency_state(half, source)["state"] == "ABSENT_NOT_CERTIFIED"  # about half of the record: under 0.8
    assert frequency_state(half, source, overlap_min=0.4)["state"] == "COMMON"
    assert frequency_state(event(alt="<DUP>", info="SVTYPE=DUP;END=1180000"), source, common_af=0.9)["state"] == "RARE_OBSERVED"


@pytest.mark.parametrize("line", ["3\t1\t5\tDEL", "3\t1\t5\tDEL\t1.5", "3\t9\t5\tDEL\t0.1", "chrQ\t1\t5\tDEL\t0.1", "3\tx\t5\tDEL\t0.1", "3\t1\t5\tDEL\tabc"])
def test_bad_frequency_rows(line):
    with pytest.raises(TableError):
        ReplayFrequencySource.from_text(line + "\n", "d", resource_id="synthetic_gnomad_sv")


def test_size_bins_and_edges():
    assert [size_bin(n) for n in (10, 49, 50, 999, 1000, 9999, 10000, 99999, 100000, 999999, 1000000, 10**9)] == [
        "<50",
        "<50",
        "50-999",
        "50-999",
        "1000-9999",
        "1000-9999",
        "10000-99999",
        "10000-99999",
        "100000-999999",
        "100000-999999",
        "1000000+",
        "1000000+",
    ]


def test_class_direction_and_stratum():
    assert [(t, direction(t), class_bin(t)) for t in ("DEL", "DUP", "INV", "INS", "BND")] == [
        ("DEL", "loss", "CNV"),
        ("DUP", "gain", "CNV"),
        ("INV", None, "SV"),
        ("INS", None, "SV"),
        ("BND", None, "SV"),
    ]
    assert stratum("DEL") == "CNV|loss|rubric" and stratum("DUP") == "CNV|gain|rubric" and stratum("INV") == "SV|inv|no_class"
