"""Composition with genoarch_interop and genoarch_schema: every abstention of this package converts to the platform `Abstention` without a note."""

from genoarch_interop import convert_to_abstention, detect_shape
from genoarch_omics import lane_verdict_from_7d, run_7d, run_s07
from genoarch_omics.methylation import by_candidate
from genoarch_schema import Abstention
from helpers import REFERENCE, example_calibration_raw, flat_calibration, load_bundle, load_calibration, single_lane_input
from test_methylation import case_raw, load_methylation_case, load_registry, registry_raw


def every_s07_abstention():
    runs = [
        (None, example_calibration_raw()),
        (single_lane_input(qc={"dna_rna_concordance": 0.3}), flat_calibration(0.93)),
        (single_lane_input(reference=dict(REFERENCE, n_ref=3)), flat_calibration(0.93)),
        (single_lane_input(), flat_calibration(0.2)),
        (single_lane_input(knowledge_asof="2026-12-23", assay_date="2026-12-24"), flat_calibration(0.93)),
    ]
    for raw, cal in runs:
        yield from run_s07(load_bundle(raw), load_calibration(cal)).abstentions


def test_s07_abstentions_have_the_a10_shape_and_convert_cleanly():
    seen = set()
    for item in every_s07_abstention():
        record = item.model_dump()
        assert detect_shape(record) == "a10"
        converted = convert_to_abstention(record)
        assert converted.kind == "abstention" and converted.notes == () and isinstance(converted.abstention, Abstention)
        assert converted.abstention.code == item.code and converted.abstention.reason.value == item.reason
        assert converted.abstention.detail == item.detail  # the message is carried whole
        seen.add(item.code)
    assert {"S07-ABSTAIN-POWER", "S07-ABSTAIN-SWAP", "S07-ABSTAIN-REF", "S07-ABSTAIN-ASOF"} <= seen


def test_7d_abstentions_convert_too():
    registry = load_registry(registry_raw(), allow_synthetic_header=True)
    case = load_methylation_case(case_raw(), allow_synthetic_header=True)
    count = 0
    for release in (True, False):
        for record in run_7d(registry, case, calibration_release=release):
            _, abstention = lane_verdict_from_7d(record)
            if abstention is None:
                continue
            converted = convert_to_abstention(abstention.model_dump())
            assert converted.kind == "abstention" and converted.abstention.code.startswith("S07D-ABSTAIN-")
            count += 1
    assert count >= 18


def test_methylation_records_flow_into_the_s07_combination():
    registry = load_registry(registry_raw(), allow_synthetic_header=True)
    case = load_methylation_case(case_raw(), allow_synthetic_header=True)
    records = by_candidate(run_7d(registry, case, calibration_release=True))
    raw = single_lane_input()
    raw["candidates"] = [
        {"id": "c01", "gene_symbol": "GENEA", "variant": None, "prior": 0.6, "mechanism": "LoF_NMD", "s04_bin": None, "expected_fc": 0.5},
        {"id": "c04", "gene_symbol": "GENED", "variant": None, "prior": 0.3, "mechanism": "LoF_NMD", "s04_bin": None, "expected_fc": 0.5},
    ]
    raw["lanes"] = []
    out = run_s07(load_bundle(raw), methylation={key: records[key] for key in ("c01", "c04") if key in records})
    first = next(c for c in out.candidates if c.id == "c01")
    assert first.lr == records["c01"]["lr"] == 18.7 and first.lanes[0].lane == "methylation" and first.label == "corroborated"
    assert out.verdict in ("partial", "complete")
    second = next(c for c in out.candidates if c.id == "c04")
    assert second.lr == 1.0 and second.lanes[0].code == "S07D-ABSTAIN-POWER"  # a 7d abstention keeps the rank unchanged
