"""Acceptance checks and failure drills on synthetic data (task SF5 T-18 in part, SF6 F6-16).

Run:  python -m genoarch_refdata_runtime_ext.acceptance      (prints PASS or FAIL per gate, then a SUMMARY line; exit code 1 on any FAIL)

Gates that need work outside this package's task pool are listed as NOT RUN with the reason (they are never counted as PASS):
AT3 needs T-05 (as-of filtering of rows), AT4's lift oracle needs T-10 and AT7 needs T-06; none of them is in this scope.
"""

from __future__ import annotations

import json
import sys
from dataclasses import replace
from pathlib import Path
from typing import Callable, Optional

from genoarch_dag import FakeClock, StageStatus

from .asof import resolve
from .cache import SingleFlightCache, UpstreamError
from .claims import ClaimTable, LeaseLost
from .decisions import Settings
from .edges import classify_upstream
from .licence import evaluate, reconcile
from .liftover import ChainPinMismatch, chain_digest, lift_all
from .limiter import SharedLimiter
from .manifest import CHECKLIST, check_manifest, completeness_gate, export_view
from .models import AsOfRequest, Registry, validate_resolution
from .pins import MemoryHoldings, compare_output_hashes, replay_readiness
from .worked_example import DEFAULT_INPUT, REGISTRY_FILE, example_manifest, render, run

Gate = tuple[str, str, Callable[[], Optional[str]]]
CHAIN = "chain 1000 1 1000 + 0 1000 1 1000 + 0 1000 1\n1000\n"


def _registry() -> Registry:
    from .licence import record_decision

    reg = Registry.from_dict(json.loads(Path(REGISTRY_FILE).read_text(encoding="utf-8")), require_notice=True)
    return record_decision(
        reg, "ucsc.chain.hg19ToHg38", "D", "D-SF5-1", "a", recorded_by="SYNTHETIC ASSUMPTION", on="2026-12-25", evidence="synthetic assumption"
    )


def _request(asof: str, rule: str, *items: object) -> AsOfRequest:
    lines = [{"resource_id": i} if isinstance(i, str) else i for i in items]
    return AsOfRequest.from_dict({"run_id": "run_acceptance", "knowledge_asof": asof, "rule": rule, "resources": lines})


def at1_replay_is_byte_stable() -> Optional[str]:
    first, second = render(run()), render(run())
    hashes = {"golden": first}
    same = compare_output_hashes({"out": first}, {"out": second})
    if same["match"] != ["out"]:
        return "two runs of the worked example differ"
    changed = compare_output_hashes({"out": first}, {"out": second + " "})
    return None if changed["mismatch"] == ["out"] and hashes else "a changed output was not reported as a mismatch"


def at2_no_exact_pin_postdates_the_date() -> Optional[str]:
    reg = _registry()
    for asof in ("2019-01-01", "2022-06-30", "2024-06-01", "2026-12-25"):
        for rule in ("on_or_before", "strictly_before"):
            names = [{"resource_id": r.resource_id, "required": False, "allow_approximate": False} for r in reg.resources if r.releases]
            res = resolve(reg, AsOfRequest.from_dict({"run_id": "r", "knowledge_asof": asof, "rule": rule, "resources": names}))
            if validate_resolution(res.to_dict(), required=[]):
                return f"contract broken at {asof} {rule}"
            if any(p.status == "exact" and p.snapshot_gap_days < 0 for p in res.pins):
                return f"an exact pin postdates {asof}"
            if rule == "strictly_before" and any(p.status == "exact" and p.snapshot_gap_days < 1 for p in res.pins):
                return "strictly_before took a release dated on the as-of date"
    return None


def at4_lift_conservation_and_abstention() -> Optional[str]:
    reg = _registry()
    data = CHAIN.encode("utf-8")
    variants = [("1", 5, "A", "G"), ("1", 2000, "A", "G")]
    report, abstention, _ = lift_all(reg, variants, "GRCh37", "GRCh38", chain_bytes=data, pinned_sha256=chain_digest(data))
    if report is None or sum(report.outcome.values()) != report.n_in:
        return "the outcomes do not sum to n_in"
    if not (report.abstain and abstention is not None and abstention.code == "LIFT_FAILURE"):
        return "a failure rate above 2 percent did not abstain"
    return None


def at5_every_manifest_item_is_needed() -> Optional[str]:
    data = json.loads(Path(DEFAULT_INPUT).read_text(encoding="utf-8"))
    reg = _registry()
    req = dict(data["asof_request"])
    today = req.pop("today")
    resolution = resolve(reg, AsOfRequest.from_dict({"run_id": "r", **req}), today=today)
    manifest = example_manifest(data, resolution, reg, Settings())
    if check_manifest(manifest) or len(CHECKLIST) != 14:
        return "the example manifest is not complete"
    for key in ("pins", "build", "code", "containers", "models", "prompts", "random", "config", "determinism", "licence", "outputs", "asof", "run"):
        broken = {k: v for k, v in manifest.items() if k != key}
        if completeness_gate(broken).complete or completeness_gate(broken).run_status != "PARTIAL":
            return f"removing {key} did not downgrade the run"
    return None if "inputs" not in export_view(manifest) else "item M14 left the platform"


def at6_mirror_and_export_rules() -> Optional[str]:
    reg = _registry()
    for entry in reg.resources:
        gate = evaluate(entry)
        if gate.mirror and gate.licence_class not in ("A", "B"):
            return f"{entry.resource_id} is mirrored as class {gate.licence_class}"
        if gate.licence_class == "U" and (gate.route_open or not gate.hash_only or gate.taint != "C"):
            return f"{entry.resource_id}: class U did not fail closed"
    if reconcile([{"class": "A"}, {"class": "D"}]) != "U":
        return "a disagreement did not give U"
    return None


def at8_replay_impossible_is_explicit() -> Optional[str]:
    reg = _registry()
    entry = reg.get("hpo.ontology")
    assert entry is not None
    gone = reg.with_resource(replace(entry, retirement={"state": "unreachable", "bytes_available": False}))
    res = resolve(gone, _request("2024-06-01", "on_or_before", "hpo.ontology"))
    ready = replay_readiness(res.pins, gone, MemoryHoldings())
    if res.replay != "replay_impossible" or ready.replay != "replay_impossible":
        return "lost bytes did not end the replay"
    return None if "no longer available from its publisher" in (ready.pins[0].message or "") else "the spec message is missing"


def fd1_worker_dies() -> Optional[str]:
    clock = FakeClock()
    table = ClaimTable(clock)
    table.add("r", "s", timeout_s=30, root_seed=3)
    first = table.claim("w1")[0]
    clock.advance(91)
    if table.reap() != [(0, "ready_again")]:
        return "the expired lease was not returned"
    second = table.claim("w2")[0]
    try:
        table.complete(first.row_id, first.token, StageStatus.SUCCEEDED)
        return "a stale token settled the row"
    except LeaseLost:
        pass
    return None if second.seed == first.seed and table.invariants() == [] else "the retry changed the seed or broke an invariant"


def fd2_429_storm_trips_the_kill_switch() -> Optional[str]:
    limiter = SharedLimiter(FakeClock())
    for _ in range(3):
        limiter.report_response("ensembl_rest", 429)
    try:
        limiter.acquire("ensembl_rest")
        return "calls continued after repeated 429 answers"
    except Exception:
        return None if [a.code for a in limiter.alerts][-1] == "LIMITER_KILLED" else "no kill alert"


def fd3_upstream_error_is_failed_not_abstained() -> Optional[str]:
    out = classify_upstream(503, attempts_left=0)
    return None if (out.status, out.charge) == ("FAILED", 0) else "an upstream error did not end FAILED with charge 0"


def fd4_hash_mismatch_is_never_overwritten() -> Optional[str]:
    reg = _registry()
    res = resolve(reg, _request("2024-06-01", "on_or_before", "hpo.ontology"))
    holdings = MemoryHoldings()
    holdings.put_as(res.pins[0].sha256, b"other bytes")
    ready = replay_readiness(res.pins, reg, holdings)
    return None if ready.pins[0].state == "hash_mismatch" and holdings.read(res.pins[0].sha256) == b"other bytes" else "a mismatch was hidden or replaced"


def fd5_chain_pin_mismatch_is_refused() -> Optional[str]:
    reg = _registry()
    try:
        lift_all(reg, [("1", 5, "A", "G")], "GRCh37", "GRCh38", chain_bytes=CHAIN.encode(), pinned_sha256="0" * 64)
    except ChainPinMismatch:
        return None
    return "a chain that differs from its pin was used"


def fd6_cache_serves_a_hundred_requests_with_one_call() -> Optional[str]:
    clock = FakeClock()
    cache = SingleFlightCache(clock, SharedLimiter(clock))
    for _ in range(100):
        cache.get_or_fetch("ensembl.rest.lookup", "r1", {"gene": "SYNTHGENE1"}, "A", lambda: {"v": 1}, limiter_resource="ensembl_rest")
    if cache.upstream_calls != 1:
        return f"{cache.upstream_calls} upstream calls for 100 identical requests"

    def failing() -> None:
        raise UpstreamError(503)

    clock.advance(10**6)
    stale = cache.get_or_fetch("ensembl.rest.lookup", "r1", {"gene": "SYNTHGENE1"}, "A", failing)
    return None if stale.stale and stale.age_s else "no stale answer with an age"


GATES: list[Gate] = [
    ("AT1", "replay of the worked example is byte-stable and a changed output is reported", at1_replay_is_byte_stable),
    ("AT2", "no exact pin postdates the as-of date (both rules, seed registry)", at2_no_exact_pin_postdates_the_date),
    ("AT4", "lift outcomes sum to n_in and a failure rate above 2 percent abstains", at4_lift_conservation_and_abstention),
    ("AT5", "each of the 14 manifest items is needed and the inputs item stays local", at5_every_manifest_item_is_needed),
    ("AT6", "mirrors hold only classes A and B; class U fails closed", at6_mirror_and_export_rules),
    ("AT8", "lost bytes end the replay with the spec message", at8_replay_impossible_is_explicit),
    ("FD1", "a worker that dies loses its lease and the retry keeps the seed", fd1_worker_dies),
    ("FD2", "repeated 429 answers trip the kill switch", fd2_429_storm_trips_the_kill_switch),
    ("FD3", "an upstream 5xx after the last attempt is FAILED with charge 0", fd3_upstream_error_is_failed_not_abstained),
    ("FD4", "a hash mismatch is reported and the held bytes are not replaced", fd4_hash_mismatch_is_never_overwritten),
    ("FD5", "a chain that differs from its pin is refused", fd5_chain_pin_mismatch_is_refused),
    (
        "FD6",
        "100 identical requests make one upstream call; an upstream error serves a stale answer with its age",
        fd6_cache_serves_a_hundred_requests_with_one_call,
    ),
]
NOT_RUN = [("AT3", "needs T-05 (as-of row filtering), not in this scope"), ("AT7", "needs T-06, not in this scope")]


def run_gates() -> list[tuple[str, str, bool, str]]:
    out = []
    for gate_id, name, fn in GATES:
        try:
            problem = fn()
        except Exception as err:  # a crash is a FAIL with its type, never a silent pass
            problem = f"{type(err).__name__}: {err}"
        out.append((gate_id, name, problem is None, problem or ""))
    return out


def main() -> int:
    results = run_gates()
    for gate_id, name, ok, detail in results:
        print(f"{'PASS' if ok else 'FAIL'} {gate_id} {name}" + ("" if ok else f" -- {detail}"))
    for gate_id, reason in NOT_RUN:
        print(f"NOT RUN {gate_id} {reason}")
    passed = sum(1 for r in results if r[2])
    print(f"SUMMARY {passed} passed, {len(results) - passed} failed, {len(NOT_RUN)} not run")
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
