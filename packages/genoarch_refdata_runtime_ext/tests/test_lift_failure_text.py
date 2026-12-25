"""The text of the lift-failure abstention (VER20-09). The report's own `failure_rate` is rounded to four places, so a rate of 2.005 percent read 'failure rate
0.02 is above 0.02'. The text now prints the unrounded share to six places. Every count here is SYNTHETIC."""

from __future__ import annotations

from genoarch_refdata_runtime_ext import Settings, build_report, lift_all
from genoarch_refdata_runtime_ext.liftover import LiftRecord, chain_digest, failure_detail

from ._helpers import decided_registry
from .test_builds_liftover_identity import CHAIN, reader

ROUTE = {"route": "ucsc_chain", "src_build": "GRCh37", "dst_build": "GRCh38", "chain_sha256": None}


def _report(failed: int, total: int, settings: Settings = Settings()):
    records = [LiftRecord("unmapped", False, None)] * failed + [LiftRecord("mapped", False, None)] * (total - failed)
    return build_report(records, settings=settings, **ROUTE)


def test_the_band_between_2_and_2_005_percent_does_not_read_as_above_itself():
    report = _report(401, 20000)  # 2.005 percent: the rounded rate is 0.02 and the run abstains
    assert report.abstain is True and report.failure_rate == 0.02
    assert failure_detail(report, Settings()) == "failure rate 0.020050 is above 0.02"


def test_the_share_has_six_places_and_the_limit_is_the_setting():
    assert failure_detail(_report(2, 5), Settings()) == "failure rate 0.400000 is above 0.02"
    assert failure_detail(_report(1, 3), Settings(lift_failure_max=0.3)) == "failure rate 0.333333 is above 0.3"


def test_lift_all_returns_that_text_when_the_failure_rate_is_above_the_limit():
    registry = decided_registry()
    data = CHAIN.encode("utf-8")
    variants = [("1", 100, "A", "G"), ("1", 350, "C", "T"), ("1", 700, "G", "A"), ("2", 100, "A", "C"), ("3", 5, "A", "T")]
    _, abstention, _ = lift_all(
        registry, variants, "GRCh37", "GRCh38", chain_bytes=data, pinned_sha256=chain_digest(data), target_reference=reader, target_contigs=["1", "2"]
    )
    assert abstention is not None and abstention.reason == "failure_rate_above_limit" and abstention.detail == "failure rate 0.400000 is above 0.02"
