"""SYNTHETIC helpers for tests and the worked example: invented cases, a stage executor with planted outcomes, and a small dag registry.

Everything here is invented: no real person, case, resource or number. The numbers follow the SX2 worked example (50 cases, eight stages at 59 credits
a case, a ceiling of 3,000, three abstentions of four credits and one skipped stage of 15, so 2,923 settled of 2,950 held). These helpers are examples
of the executor and registry contracts; they are not production wiring.
"""
from __future__ import annotations

import hashlib
import random
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from genoarch_dag import (
    AsofMode,
    FakeClock,
    KeyedHasher,
    MemoryBlobStore,
    Placement,
    PlainHasher,
    ResourcePin,
    Runner,
    RunRequest,
    StageContext,
    StageRegistry,
    StageResult,
    allow_all_gate,
)

from .canon import digest, keyed_case_ref
from .catalogue import EIGHT_STAGES, StageCatalogue
from .manifest import CohortManifest, make_manifest
from .queue import Claim, StageOutcome

SYNTHETIC_LABEL = "SYNTHETIC EXAMPLE. Invented cases, labels, keys and numbers; no real data."
SYNTHETIC_ACCOUNT_KEY = b"SYNTHETIC-ACCOUNT-KEY-NOT-A-SECRET"  # 34 bytes; protects nothing
SYNTHETIC_ROOT_SEED = 20261225
SYNTHETIC_POLICY_REF = "sha256:" + digest("SYNTHETIC-RUN-POLICY-v1")


def synthetic_case_ids(n: int) -> List[str]:
    """Invented case ids ``SYN-CASE-0001`` and on."""
    return [f"SYN-CASE-{i:04d}" for i in range(1, n + 1)]


def synthetic_case_refs(n: int, key: bytes = SYNTHETIC_ACCOUNT_KEY) -> List[str]:
    """Keyed references for ``n`` invented cases."""
    return [keyed_case_ref(cid, key) for cid in synthetic_case_ids(n)]


def synthetic_manifest(n: int, *, labels: Tuple[str, ...] = ("CL-01", "CL-02"), client_label: str = "CL-01", stages: Optional[Tuple[str, ...]] = None,
                       ceiling: Optional[int] = None, catalogue: Optional[StageCatalogue] = None) -> CohortManifest:
    """An ``n``-case manifest over the eight-stage cohort (or ``stages``); the ceiling defaults to the hold of the whole cohort."""
    chosen = tuple(stages) if stages is not None else EIGHT_STAGES
    if ceiling is None:
        from .catalogue import SYNTHETIC_CATALOGUE

        ceiling = (catalogue or SYNTHETIC_CATALOGUE).hold_per_case(chosen) * n
    return make_manifest(synthetic_case_refs(n), chosen, client_label=client_label, run_policy_ref=SYNTHETIC_POLICY_REF, ceiling_credits=ceiling,
                         labels=labels, synthetic_label=SYNTHETIC_LABEL)


class PlantedExecutor:
    """Executes a claimed stage by table: full credits unless an outcome is planted for ``(case_index, stage)``.

    The SX2 worked example plants abstentions at ``target_assessment`` of cases 7, 23 and 41 (six of ten credits used) and a skipped
    ``repurposing_hypotheses`` at case 33. ``calls`` records every execution so a test can count them.
    """

    def __init__(self, catalogue: StageCatalogue, planted: Optional[Mapping[Tuple[int, str], Tuple[str, int]]] = None) -> None:
        self.catalogue = catalogue
        self.planted: Dict[Tuple[int, str], Tuple[str, int]] = dict(planted or {})
        self.calls: List[Tuple[int, str, int]] = []

    def __call__(self, claim: Claim) -> StageOutcome:
        self.calls.append((claim.case_index, claim.stage, claim.attempt))
        status, credits = self.planted.get((claim.case_index, claim.stage), ("SUCCEEDED", self.catalogue.get(claim.stage).credits))
        return StageOutcome(status, credits)


WORKED_EXAMPLE_PLANTED: Dict[Tuple[int, str], Tuple[str, int]] = {
    (7, "target_assessment"): ("ABSTAINED", 6),
    (23, "target_assessment"): ("ABSTAINED", 6),
    (41, "target_assessment"): ("ABSTAINED", 6),
    (33, "repurposing_hypotheses"): ("SKIPPED", 0),
}


# ----- a small dag registry and run records for the verify, replay and diff paths -----

SYNTHETIC_ASOF = "2026-12-01"
SYNTHETIC_ENVIRONMENT: Dict[str, str] = {"platform": "synthetic-platform", "python": "synthetic-python"}
CASE_INPUTS: Dict[str, Any] = {"case_summary": {"label": "SYN-0001 synthetic case summary", "n_features": 12}}
STAGE_ORDER = ("toy_exact_hash", "toy_seeded_pick", "toy_float_sum", "toy_stored_lookup", "toy_pinned_lookup")


class RefusingTransport:
    """A connectors ``Transport`` that records every attempt and never answers: a replay must not reach for a service, so it must never be sent to."""

    def __init__(self) -> None:
        self.attempts = 0

    def send(self, request: Any) -> Any:
        self.attempts += 1
        raise OSError("the synthetic refusing transport answers nothing")


def _container(stage: str) -> str:
    return "sha256:" + hashlib.sha256(f"synthetic-container:{stage}".encode()).hexdigest()


def _values(seed: int, n: int) -> List[float]:
    """n doubles spanning six orders of magnitude, so the order of addition changes the last digits (no libm)."""
    rng = random.Random(seed)
    out = []
    for _ in range(n):
        k = int(rng.random() * 7) - 3
        out.append(rng.random() * (float(10 ** k) if k >= 0 else 1.0 / float(10 ** (-k))))
    return out


def build_registry(*, reverse_sum: bool = False, transport: Optional[Any] = None, fixtures_dir: Optional[Path] = None) -> StageRegistry:
    """Five synthetic stages: exact, seeded, tolerance, stored-output (through an injected connectors transport) and a stage on a pin that may be retired.

    ``transport`` is the object the stored-output stage fetches through when it runs live. A replay re-reads the stored output and never calls it, so a
    ``RefusingTransport`` passed here proves that a replay stays offline. Without a transport the stage uses the connectors package's SYNTHETIC replay fixture.
    """
    from genoarch_connectors import ReplayTransport, UniProtEntry, fetch

    reg = StageRegistry()
    if transport is None:
        root = fixtures_dir or Path(__file__).resolve().parents[2] / "genoarch_connectors" / "fixtures"
        transport = ReplayTransport.from_directory(root)

    @reg.stage("toy_exact_hash", "1.0.0", requires=["case_summary"], produces=["exact_out"], determinism_class="exact", placement=Placement.T1_API,
               resources=["synth_release_db"], estimated_credits=1, container=_container("toy_exact_hash"))
    def exact_hash(ctx: StageContext) -> StageResult:
        pin = ctx.resources["synth_release_db"].pin
        return StageResult.ok({"exact_out": {"n_features": int(ctx.inputs["case_summary"]["n_features"]), "release": pin}})

    @reg.stage("toy_seeded_pick", "1.0.0", requires=["case_summary"], produces=["pick_out"], determinism_class="exact", placement=Placement.T1_API,
               uses_seed=True, estimated_credits=1, container=_container("toy_seeded_pick"))
    def seeded_pick(ctx: StageContext) -> StageResult:
        return StageResult.ok({"pick_out": {"pick": int(random.Random(ctx.seed).random() * 1_000_000), "n": 2000}})

    @reg.stage("toy_float_sum", "1.0.0", requires=["pick_out"], produces=["sum_out"], determinism_class="tolerance", tolerance={"rel": 1e-12},
               placement=Placement.T3_JOB, uses_seed=True, estimated_credits=2, container=_container("toy_float_sum"))
    def float_sum(ctx: StageContext) -> StageResult:
        values = _values(ctx.seed or 0, int(ctx.inputs["pick_out"]["n"]))
        if reverse_sum:
            values.reverse()
        total = 0.0
        for x in values:
            total += x
        return StageResult.ok({"sum_out": {"n": len(values), "sum": total}})

    @reg.stage("toy_stored_lookup", "1.0.0", produces=["lookup_out"], determinism_class="replay_stored_output", replay_source="retained_response_bytes",
               placement=Placement.T1_API, uses_seed=True, estimated_credits=1, container=_container("toy_stored_lookup"))
    def stored_lookup(ctx: StageContext) -> StageResult:
        result = fetch(UniProtEntry(), transport, clock=lambda: datetime(2026, 12, 1, 12, 0, 0, tzinfo=timezone.utc), accession="A0SYN1",
                       fields=["accession", "sequence", "ft_domain"])
        return StageResult.ok({"lookup_out": {"accession": result.record.accession, "sequence_length": result.record.sequence_length,
                                              "content_hash": result.content_hash, "origin": result.origin}})

    @reg.stage("toy_pinned_lookup", "1.0.0", requires=["case_summary"], produces=["pinned_out"], determinism_class="exact", placement=Placement.T1_API,
               resources=["synth_archive_old"], estimated_credits=1, container=_container("toy_pinned_lookup"))
    def pinned_lookup(ctx: StageContext) -> StageResult:
        return StageResult.ok({"pinned_out": {"pin_seen": ctx.resources["synth_archive_old"].pin}})

    return reg


def synthetic_pins(*, release: str = "v2026-11-30", archive_retained: bool = False) -> Tuple[ResourcePin, ...]:
    """Two pins: a live release and an old archive whose artifact is (by default) no longer retained, so its stage cannot replay."""
    def pin(resource: str, pin_text: str, retained: bool) -> ResourcePin:
        return ResourcePin(resource, "release_tag", AsofMode.EXACT, retained, pin=pin_text, url=f"https://example.invalid/udp-synthetic/{resource}",
                           retrieved="2026-12-23", sha256=hashlib.sha256(f"SYNTHETIC:{resource}:{pin_text}".encode()).hexdigest(), licence_class="B")
    return (pin("synth_release_db", release, True), pin("synth_archive_old", "v2019-01-01", archive_retained))


@dataclass
class SyntheticRun:
    """One synthetic run: the unsealed record dict, the blob store and registry of the original run, and the case inputs (given again for a replay)."""

    record: Dict[str, Any]
    blobs: Any
    registry: StageRegistry
    case_inputs: Dict[str, Any]


def run_synthetic(*, root_seed: int = SYNTHETIC_ROOT_SEED, asof: str = SYNTHETIC_ASOF, key: Optional[bytes] = None,
                  pins: Optional[Sequence[ResourcePin]] = None, registry: Optional[StageRegistry] = None) -> SyntheticRun:
    """Run the five synthetic stages once with ``genoarch_dag.Runner`` on a fixed clock.

    With ``key`` the run is keyed (HMAC), as a case-derived run would be.
    """
    hasher = KeyedHasher(key) if key is not None else PlainHasher()
    blobs = MemoryBlobStore(hasher)
    reg = registry or build_registry()
    runner = Runner(reg, clock=FakeClock(), gate=allow_all_gate, hasher=hasher, blobs=blobs, environment=SYNTHETIC_ENVIRONMENT)
    request = RunRequest(case_ref="SYN-0001", governance_id="SYN-GOV-0001", stages=STAGE_ORDER, ceiling_credits=20, knowledge_asof=asof,
                         root_seed=root_seed, profile_name="synthetic-default")
    record = runner.run(request, case_inputs=CASE_INPUTS, pins=tuple(pins) if pins is not None else synthetic_pins())
    data = record.to_dict()
    data["label"] = SYNTHETIC_LABEL
    return SyntheticRun(data, blobs, reg, dict(CASE_INPUTS))


def synthetic_asof_items() -> Tuple[List[Dict[str, str]], List[Dict[str, str]], Dict[str, Any]]:
    """Two item lists for two as-of dates with planted differences: two added, one removed, one changed, eight unchanged (the SX2 reference model's plant)."""
    def item(subject: str, obj: str, status: str = "asserted") -> Dict[str, str]:
        return {"stage": "synthetic_evidence", "subject": subject, "predicate": "linked_to", "object": obj, "source": "synth_clin_db", "status": status,
                "n": "1"}
    common = [item(f"SYN_GENE_{i}", f"SYN_COND_{i}") for i in range(1, 9)]
    old = common + [item("SYN_GENE_9", "SYN_COND_9"), item("SYN_GENE_10", "SYN_COND_10")]
    new = common + [item("SYN_GENE_9", "SYN_COND_9", "disputed"), item("SYN_GENE_11", "SYN_COND_11"), item("SYN_GENE_12", "SYN_COND_12")]
    return old, new, {"added": 2, "removed": 1, "changed": 1, "unchanged": 8}
