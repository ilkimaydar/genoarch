"""The worked example: one synthetic case through the whole package, printed as JSON that is byte-stable (`examples/worked_example.golden.json`).

Run it:  python -m genoarch_refdata_runtime_ext.worked_example [path-to-input]   (default input: examples/worked_example_input.synthetic.json)

Steps (each ends in the printed section named in brackets):
1. read the registry and the input; record the DEFAULT_ASSUMED licence decision for the UCSC chain [default_assumed];
2. resolve the as-of request into pins with a mode and a replay state [asof];
3. build the 14-item manifest, apply the completeness gate, then remove one item to show the gate [manifest];
4. check replay readiness, a pin diff after an in-place replacement and the coverage classes [replay];
5. lift five synthetic variants through a synthetic chain and report the outcomes [liftover];
6. limiter, single-flight cache, claim table, retry plan and plan preview with a fake clock [runtime].

Nothing here touches a network or a real file other than the two JSON inputs; the clock is a fake clock; every identifier is synthetic.
"""

from __future__ import annotations

import dataclasses
import hashlib
import json
import sys
from pathlib import Path
from typing import Any, Mapping, Optional

from genoarch_dag import FakeClock, StageStatus

from ._common import RUO_NOTICE, SYNTHETIC_NOTICE, label_digest
from .asof import resolve
from .cache import SingleFlightCache
from .claims import ClaimTable, LeaseLost
from .decisions import Settings, default_labels
from .edges import plan_retry, resolve_edge
from .licence import check_resources, record_decision
from .liftover import chain_digest, lift_all
from .limiter import SharedLimiter
from .manifest import apply_completeness_gate, build_manifest, completeness_gate, export_view, manifest_digest, privacy_issues
from .models import AsOfRequest, Registry, validate_resolution
from .pins import MemoryHoldings, compare_output_hashes, coverage_classes, pin_diff, replay_readiness
from .preview import estimate_case, preview

PACKAGE_DIR = Path(__file__).resolve().parent.parent
EXAMPLES_DIR = PACKAGE_DIR / "examples"
DEFAULT_INPUT = EXAMPLES_DIR / "worked_example_input.synthetic.json"
REGISTRY_FILE = EXAMPLES_DIR / "registry_seed.synthetic.json"
GOLDEN_FILE = EXAMPLES_DIR / "worked_example.golden.json"


def render(result: Mapping[str, Any]) -> str:
    """The byte-stable text form: sorted keys, two-space indent, one trailing newline."""
    return json.dumps(result, indent=2, sort_keys=True, ensure_ascii=True) + "\n"


def _pin_summary(pin: Any) -> dict[str, Any]:
    return {
        "resource_id": pin.resource_id,
        "release_id": pin.release_id,
        "status": pin.status,
        "direction": pin.direction,
        "licence_class": pin.licence_class,
        "snapshot_gap_days": pin.snapshot_gap_days,
        "mirror_allowed": pin.mirror_allowed,
    }


def _reference_reader(table: Mapping[str, Mapping[str, str]]) -> Any:
    def read(contig: str, start: int, end: int) -> str:
        bases = table.get(contig, {})
        return "".join(bases.get(str(pos), "N") for pos in range(start, end + 1))

    return read


def example_manifest(data: Mapping[str, Any], resolution: Any, registry: Registry, settings: Settings) -> dict[str, Any]:
    """The 14-item manifest of the example case (all digests are derived from the labels in the input; none is a real artefact)."""
    labels = data["labels"]
    ex = data["execution"]
    run = data["run"]
    gates = check_resources(registry, [p.resource_id for p in resolution.pins], settings)
    execution = {
        "run": dict(run),
        "code": {"stage_versions": dict(ex["stage_versions"])},
        "containers": {stage: label_digest("synthetic container " + stage) for stage in ex["stages"]},
        "random": {"seeds": dict(ex["seeds"]), "decoding": "not_applicable"},
        "determinism": [dict(d) for d in ex["determinism"]],
        "outputs": [{"name": name, "sha256": label_digest("synthetic output " + name)} for name in ex["outputs"]],
        "prov": {"event_seq_first": ex["event_seq_first"], "event_seq_last": ex["event_seq_last"]},
    }
    manifest = build_manifest(
        resolution,
        execution=execution,
        code={"platform_git_sha": label_digest(labels["platform_git_sha"])[:40], "lockfile_sha256": label_digest(labels["lockfile"])},
        build={
            "declared": "GRCh37",
            "determined": "GRCh37",
            "lift_route": "ucsc_chain",
            "chain_sha256": label_digest(labels["chain"]),
            "lift_report_sha256": label_digest(labels["lift_report"]),
        },
        models=[{"model_id": "synthetic_model_a", "revision": label_digest(labels["model"])[:12]}],
        prompts=[{"prompt_id": "synthetic_prompt_a", "version": "1", "sha256": label_digest(labels["prompt"])}],
        config={
            "operator_profile": settings.operator_profile,
            "profile_sha256": label_digest(labels["profile"]),
            "calibration_artefacts": list(data["calibration_artefacts"]),
        },
        gate_results=gates,
        attributions=["synthetic attribution line"],
        inputs=[{"name": "synthetic_input", "sha256": label_digest(labels["input"])}],
    )
    return manifest


def _manifest_section(data: Mapping[str, Any], resolution: Any, registry: Registry, settings: Settings) -> dict[str, Any]:
    manifest = example_manifest(data, resolution, registry, settings)
    ok = completeness_gate(manifest)
    record, _ = apply_completeness_gate({"status": "COMPLETE"}, manifest)
    broken = {k: v for k, v in manifest.items() if k != "prompts"}
    bad = completeness_gate(broken)
    return {
        "items": 14,
        "complete": ok.to_dict(),
        "record_status": record["status"],
        "export_has_inputs": "inputs" in export_view(manifest),
        "local_copy_has_inputs": "inputs" in manifest,
        "privacy_issues": [i.code for i in privacy_issues(manifest)],
        "digest": manifest_digest(manifest),
        "run_taint": manifest["licence"]["run_taint"],
        "calibration_gap_days": manifest["config"]["calibration_gap_days"],
        "gate_demo": {"removed": "prompts", "result": bad.to_dict()},
    }


def _replay_section(data: Mapping[str, Any], resolution: Any, registry: Registry) -> dict[str, Any]:
    spec = data["replay"]
    holdings = MemoryHoldings()
    pins = []
    for pin in resolution.pins:
        if pin.resource_id in spec["held"]:
            pin = dataclasses.replace(pin, sha256=holdings.put(("synthetic bytes of " + pin.resource_id).encode("utf-8")))
        elif pin.resource_id in spec["mismatch_held"]:
            holdings.put_as(pin.sha256, b"other synthetic bytes")
        pins.append(pin)
    reg = registry
    for rid in spec["lost"]:
        entry = reg.get(rid)
        if entry is not None:
            reg = reg.with_resource(dataclasses.replace(entry, retirement={"state": "unreachable", "bytes_available": False}))
    readiness = replay_readiness(pins, reg, holdings)
    after = []
    for pin in pins:
        d = pin.to_dict()
        if pin.resource_id in spec["replaced_in_place"]:
            d["sha256"] = hashlib.sha256(b"synthetic replacement bytes").hexdigest()
        after.append(d)
    diff = pin_diff([p.to_dict() for p in pins], after)
    outputs = {"a": "1" * 64, "b": "2" * 64}
    return {
        "readiness": {"replay": readiness.replay, "states": {p.resource_id: p.state for p in readiness.pins}, "fetch_needed": list(readiness.fetch_needed)},
        "lost_message": next((p.message for p in readiness.pins if p.state == "lost"), None),
        "pin_diff": {
            "in_place_replacements": diff["in_place_replacements"],
            "changed": [c["resource_id"] + ":" + ",".join(c["kinds"]) for c in diff["changed"]],
            "unchanged": diff["unchanged"],
        },
        "output_compare": compare_output_hashes(outputs, {"a": outputs["a"], "b": "3" * 64, "c": "4" * 64}),
        "coverage": coverage_classes(pins, reg, holdings)["counts"],
    }


def _liftover_section(data: Mapping[str, Any], registry: Registry, settings: Settings) -> dict[str, Any]:
    spec = data["liftover"]
    chain_bytes = spec["chain_text"].encode("utf-8")
    pinned = chain_digest(chain_bytes)
    variants = [(c, int(p), r, a) for c, p, r, a in spec["variants"]]
    reader = _reference_reader(spec["target_reference"])
    report, abstention, records = lift_all(
        registry,
        variants,
        spec["src_build"],
        spec["dst_build"],
        chain_bytes=chain_bytes,
        pinned_sha256=pinned,
        target_reference=reader,
        target_contigs=["1", "2"],
        settings=settings,
    )
    refused = False
    try:
        lift_all(registry, variants, spec["src_build"], spec["dst_build"], chain_bytes=chain_bytes, pinned_sha256="0" * 64, settings=settings)
    except Exception as err:  # the pin mismatch is the point of the demonstration
        refused = type(err).__name__ == "ChainPinMismatch"
    closed_registry = registry
    other = lift_all(
        closed_registry, variants, "GRCh37", "GRCh38", chain_bytes=chain_bytes, pinned_sha256=pinned, settings=Settings(operator_profile="refuse_ucsc")
    )
    return {
        "report": report.to_dict() if report else None,
        "abstention": abstention.to_dict() if abstention else None,
        "per_variant_outcomes_stay_local": [r.outcome for r in records],
        "chain_pin_mismatch_refused": refused,
        "route_closed_under_other_setting": other[1].to_dict() if other[1] else None,
    }


def _runtime_section(data: Mapping[str, Any], registry: Registry) -> dict[str, Any]:
    spec = data["runtime"]
    clock = FakeClock()
    limiter = SharedLimiter(clock)
    cache = SingleFlightCache(clock, limiter)
    calls = 0

    def fetch() -> dict[str, str]:
        nonlocal calls
        calls += 1
        return {"gene": "SYNTHGENE1", "value": "synthetic"}

    sources = []
    for _ in range(int(spec["identical_cache_calls"])):
        sources.append(
            cache.get_or_fetch("ensembl.rest.lookup", "release-synthetic", {"gene": "SYNTHGENE1"}, "A", fetch, limiter_resource=spec["limiter_resource"]).source
        )
    for _ in range(3):
        limiter.report_response(spec["limiter_resource"], 429, 1.0)
    table = ClaimTable(clock)
    ids = [
        table.add(data["run"]["run_id"], stage, timeout_s=float(spec["timeout_s"]), root_seed=int(spec["root_seed"])) for stage in data["execution"]["stages"]
    ]
    first = table.claim("worker-1", limit=2)
    clock.advance(float(spec["timeout_s"]) + 61.0)
    reaped = table.reap()
    again = table.claim("worker-2", limit=2)
    stale_refused = False
    try:
        table.heartbeat(first[0].row_id, first[0].token)
    except LeaseLost:
        stale_refused = True
    table.complete(again[0].row_id, again[0].token, StageStatus.SUCCEEDED, credits_used=3)
    plan = preview(estimate_case(int(spec["n_variants"]), int(spec["n_genes"]), int(spec["n_proteins"])), spec["tier"])
    retry = plan_retry("FAILED", "g1", 1, root_seed=int(spec["root_seed"]), run_id=data["run"]["run_id"], stage=data["execution"]["stages"][0])
    return {
        "cache": {
            "requests": len(sources),
            "upstream_calls": calls,
            "fetched": sources.count("fetched"),
            "hit": sources.count("hit"),
            "persistent_entries": len(cache.export_persistent()),
        },
        "limiter": {"alerts": [a.code for a in limiter.alerts], "rate_after": limiter.rate(spec["limiter_resource"])},
        "claims": {
            "rows": len(ids),
            "reaped": [r[1] for r in reaped],
            "same_seed_on_second_attempt": first[0].seed == again[0].seed,
            "second_attempt": again[0].attempt,
            "stale_token_refused": stale_refused,
            "invariants": table.invariants(),
        },
        "edge_rule_default": resolve_edge(None, "ABSTAINED").action,
        "retry_same_group_same_seed": {"group": retry.attempt_group, "new_group": retry.new_group, "next_attempt": retry.next_attempt},
        "preview": plan.to_dict(),
    }


def run(input_path: Optional[Path] = None, registry_path: Optional[Path] = None) -> dict[str, Any]:
    """Run the whole example and return the result dictionary."""
    data = json.loads(Path(input_path or DEFAULT_INPUT).read_text(encoding="utf-8"))
    if data.get("synthetic_notice") != SYNTHETIC_NOTICE:
        raise ValueError("the example input must carry the synthetic notice as its first field")
    settings = Settings()
    registry = Registry.from_dict(json.loads(Path(registry_path or REGISTRY_FILE).read_text(encoding="utf-8")), require_notice=True)
    for decision in data["decisions"]:
        registry = record_decision(
            registry,
            decision["resource_id"],
            decision["class"],
            decision["decision_id"],
            decision["choice"],
            recorded_by="SYNTHETIC ASSUMPTION",
            on="2026-12-25",
            evidence=decision["evidence"],
        )
    request_data = dict(data["asof_request"])
    today = request_data.pop("today")
    request = AsOfRequest.from_dict({"run_id": data["run"]["run_id"], **request_data})
    resolution = resolve(registry, request, today=today, settings=settings)
    return {
        "synthetic_notice": SYNTHETIC_NOTICE,
        "research_use_only": RUO_NOTICE,
        "case_label": data["case_label"],
        "default_assumed": default_labels(),
        "asof": {
            "mode": resolution.mode,
            "replay": resolution.replay,
            "pins": [_pin_summary(p) for p in resolution.pins],
            "withheld": [w.to_dict() for w in resolution.withheld],
            "newest_pin_gap_days": resolution.newest_pin_gap_days,
            "oldest_pin_gap_days": resolution.oldest_pin_gap_days,
            "abstention": resolution.abstention,
            "contract_issues": [i.code for i in validate_resolution(resolution.to_dict(), required=[r.resource_id for r in request.resources if r.required])],
        },
        "manifest": _manifest_section(data, resolution, registry, settings),
        "replay": _replay_section(data, resolution, registry),
        "liftover": _liftover_section(data, registry, settings),
        "runtime": _runtime_section(data, registry),
    }


def main(argv: Optional[list[str]] = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    sys.stdout.write(render(run(Path(args[0]) if args else None)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
