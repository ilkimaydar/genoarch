"""Worked examples: `python -m genoarch_annotate_ext.demo <lanes|tiering|gnomad> <input.json>` prints a JSON result.

The input files in `examples/` are SYNTHETIC (each carries `synthetic_notice`). The gate of the lanes example is an `integration shim` (an allow-list that
stands in for
the consent-ledger check; `egress.gate_from_gov` is the real one and is tested separately). Fixed timestamps and sorted keys keep the output byte-stable.
"""

from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from typing import Any, Dict, List

from genoarch_annotate.hgvs3b import Reference

from .decisions import GnomadTermsPolicy, RegistryPolicy, ServicePolicy, TierRulePolicy
from .egress import Egress, GateDecision, ReplayStore
from .gnomad import GnomadClient
from .lanes import run_3b_lanes
from .replay import GraphqlReplayTransport, StaticRegistry, StaticWorker
from .tiering import retier, run_with_confirmation, version_drift

NOTICE = "SYNTHETIC, not a real person"
LABEL = "SYNTHETIC. Invented sequences, accessions, genes, panels and counts. No real person, sample or file is used."


class DemoError(ValueError):
    pass


def _load(path: str) -> Dict[str, Any]:
    with open(path, encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict) or data.get("synthetic_notice") != NOTICE:
        raise DemoError("the example input must carry the SYNTHETIC notice")
    return data


def _labelled(result: Dict[str, Any]) -> Dict[str, Any]:
    return dict(result, synthetic=True, label=LABEL, synthetic_notice=NOTICE)


def _allow_list_gate(allowed: List[str]):  # integration shim: the real check is egress.gate_from_gov
    def gate(level: str, dest: str) -> GateDecision:
        return GateDecision(level == "E2" and dest in allowed, "" if dest in allowed else "E2_DESTINATION_NOT_LISTED")

    return gate


def run_lanes_example(path: str) -> Dict[str, Any]:
    spec = _load(path)
    reference = Reference(dict(spec["reference"], synthetic=True))
    worker = StaticWorker(spec["worker"]["name"], spec["worker"]["version"], spec["worker"]["answers"])
    registry = StaticRegistry(spec["registry"]["answers"])
    egress = Egress(_allow_list_gate(spec["allowed_destinations"]), {"self_hosted_worker": worker, "registry": registry})
    settings = spec["settings"]
    out = run_3b_lanes(
        reference,
        spec["items"],
        case_id=spec["case_id"],
        build=spec["build"],
        run_utc=spec["run_utc"],
        service=ServicePolicy(service=settings["service"], destination=settings["destination"]),
        registry=RegistryPolicy(registry_read=settings["registry_read"]),
        egress=egress,
        replay_store=ReplayStore(),
        workers={"self_hosted_worker": worker},
    )
    out["egress_calls"] = [[dest, count] for dest, count in egress.calls]
    out["registry_keys_asked"] = sorted(registry.asked)
    return _labelled(out)


def run_tiering_example(path: str) -> Dict[str, Any]:
    spec = _load(path)
    run_utc = spec["run_utc"]
    rule = TierRulePolicy(min_entry_class=spec["settings"]["min_entry_class"])
    first = run_with_confirmation(spec["snapshots"], spec["genes"], spec["case"], chosen=spec["chosen"], run_utc=run_utc, rule=rule)
    unconfirmed = run_with_confirmation(spec["snapshots"], spec["genes"], spec["case"], chosen=[], run_utc=run_utc, rule=rule)
    drift = version_drift(first, spec["snapshots_later"])
    refused = retier(first, spec["snapshots_later"], spec["genes"], spec["case"], run_utc=run_utc, rule=rule)
    return _labelled(
        {
            "nothing_chosen": {
                "abstentions": unconfirmed["abstentions"],
                "confirmation": unconfirmed["confirmation"],
                "suggestions": unconfirmed.get("suggestions"),
            },
            "chosen": first,
            "drift": drift,
            "retier_without_acceptance": {"retiered": refused["retiered"], "previous_counts": refused["previous_counts"]},
        }
    )


def run_gnomad_example(path: str) -> Dict[str, Any]:
    spec = _load(path)
    transport = GraphqlReplayTransport(spec["schema"], spec["variants"])
    ticks = {"t": 0.0}
    slept: List[float] = []

    def monotonic() -> float:
        return ticks["t"]

    def sleeper(seconds: float) -> None:
        slept.append(seconds)
        ticks["t"] += seconds

    client = GnomadClient(
        transport,
        clock=lambda: datetime(2026, 12, 25, tzinfo=timezone.utc),
        monotonic=monotonic,
        sleeper=sleeper,
        egress_gate_passed=True,
        terms=GnomadTermsPolicy(),
    )
    result = client.lookup(spec["variants_asked"], spec["build"], spec["as_of"])
    again = client.lookup(spec["variants_asked"], spec["build"], spec["as_of"])  # served from the in-memory cache
    before_release = client.lookup(spec["variants_asked"], spec["build"], "2024-01-01")
    return _labelled(
        {
            "records": result.records if result else None,
            "stamp": result.stamp.__dict__ if result else None,
            "second_lookup_equal": bool(result and again and again.records == result.records),
            "as_of_before_release": before_release,
            "requests_sent": transport.requests,
            "cache": {"hits": client.cache.hits, "misses": client.cache.misses},
            "seconds_waited": client.queue.waited,
            "spacing_seconds": client.queue.interval,
            "default_assumed": [client.terms.stamp()],
        }
    )


def main(argv: List[str]) -> int:
    runners = {"lanes": run_lanes_example, "tiering": run_tiering_example, "gnomad": run_gnomad_example}
    if len(argv) != 3 or argv[1] not in runners:
        sys.stderr.write(__doc__ or "")
        return 2
    sys.stdout.write(json.dumps(runners[argv[1]](argv[2]), sort_keys=True, indent=2) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
