"""The worked example: one synthetic input, one deterministic JSON report that touches every module of this package once (research use only).

``run_example(data, corpus)`` reads no clock, no network and no environment variable. ``python -m genoarch_entry_ext examples/ext_example_input.synthetic.json``
prints the report; ``examples/golden/ext_example_output.json`` is its byte-stable copy.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Mapping, Set, Union

from genoarch_entry.consent import Actor
from genoarch_replay import ReplayGate, ReplayRequest, SealRegister, seal_record
from genoarch_replay.synthetic import RefusingTransport, build_registry, run_synthetic
from genoarch_runpolicy import parse_policy, record_addendum

from . import advisory_route, bundle_builder, corpus, header_fields, registry, reviewer, seal_stamp, sl06_hook

NOTICE = "SYNTHETIC, not a real person"


def _registry_part() -> Dict[str, Any]:
    reg = registry.unified_registry()
    return {
        "actions": len(reg),
        "conflicts": [dict(c) for c in registry.CONFLICTS],
        "mapping_problems": registry.check_mapping_table(),
        "labels": registry.labels(),
    }


def _sl06_part(data: Mapping[str, Any]) -> Dict[str, Any]:
    cfg = data["review"]
    log = registry.UnifiedAuditLog()
    for hour in cfg["deny_hours"]:
        log.append(
            "scope_guard.deny",
            at="2026-12-25T%02d:00:00Z" % hour,
            actor_type="user",
            outcome="denied",
            stage=cfg["stage"],
            rule="R-1",
            target="out",
            library="lib",
        )
    paused = sl06_hook.sl06_decision(cfg["stage"], log.rows, data["now"])
    other = sl06_hook.sl06_decision(cfg["other_stage"], log.rows, data["now"])
    return {
        "paused_step": {"stage": cfg["stage"], "allow": paused.allow, "reason": paused.reason, "basis": paused.basis, "labels": list(paused.labels)},
        "other_step": {"stage": cfg["other_stage"], "allow": other.allow},
    }


def _stamp_part(data: Mapping[str, Any]) -> Dict[str, Any]:
    policy, other = parse_policy(data["policy"]), parse_policy(data["other_policy"])
    log = registry.UnifiedAuditLog()
    once = seal_stamp.RunStartOnce(log)
    kw = {"at": data["at"], "case_id": data["case_id"], "tier": "lab", "spec": data["spec"]}
    for key, pol in (("child_1", policy), ("child_1", policy), ("child_2", other)):  # the second line is a retry of child_1
        once.start(key, pol, **kw)
    fields = header_fields.policy_fields(other, case_id=data["case_id"], spec=data["spec"], log=log, budgets={"S01": "error budget 0.20"}, at=data["at"])
    addendum = record_addendum(other, tried_version=fields.settings_tried["version"], tried_case=fields.settings_tried["case"])
    sealed = seal_stamp.seal_stamped(run_synthetic().record, addendum, input_class="synthetic")
    forged = json.loads(json.dumps(sealed))
    forged["settings_tried"]["version"] = 0
    return {
        "run_start_rows": len(log.rows),
        "settings_tried": dict(fields.settings_tried),
        "counter_source": fields.counter_source,
        "stamp_problems": seal_stamp.check_stamp(sealed),
        "forged_counter_problems": seal_stamp.check_stamp(forged),
        "record_hash_covers_stamp": seal_stamp.record_hash_covers_stamp(sealed),
        "labels": list(fields.labels) + seal_stamp.labels(),
    }


def _reviewer_part(data: Mapping[str, Any]) -> Dict[str, Any]:
    cfg = data["reviewer"]
    run = run_synthetic()
    sealed = seal_record(run.record, input_class="synthetic")
    record_hash = sealed["seal"]["record_hash"]
    log = registry.UnifiedAuditLog()
    rp = reviewer.ReviewerPass(ReplayGate(build_registry(transport=RefusingTransport()), run.blobs), log)
    rp.grant(reviewer.Grant(cfg["account"], record_hash, data["day"]))
    started, last = [], None
    for _ in range(cfg["replays"]):
        out = rp.replay(sealed, ReplayRequest(record_hash, "synthetic"), account=cfg["account"], day=data["day"], at=data["at"], case_inputs=run.case_inputs)
        started.append(out.started)
        last = out
    stranger = rp.replay(sealed, ReplayRequest(record_hash, "synthetic"), account="acct_other", day=data["day"], at=data["at"], case_inputs=run.case_inputs)
    donation = rp.donate("acct_author_1", cfg["account"], 10, at=data["at"])
    return {
        "limit": rp.limit,
        "started": started,
        "last_refusal": last.result.refused.code if last and last.result and last.result.refused else None,
        "used_today": last.used_today if last else 0,
        "no_grant": stranger.refused,
        "donation": {"moved": donation["moved"], "code": donation["code"]},
        "audit_rows": len(log.rows),
        "labels": list(last.labels) if last else [],
    }


def _bundle_part(data: Mapping[str, Any]) -> Dict[str, Any]:
    cfg = data["bundle"]
    files = [bundle_builder.PublisherFile(f["name"], f["resource_id"], (NOTICE + "\n" + f["text"] + "\n").encode("utf-8")) for f in cfg["files"]]
    classes = {**bundle_builder.DEFAULT_CLASSES, **cfg["classes"]}
    out: Dict[str, Any] = {}
    for mode in bundle_builder.DISTRIBUTIONS:
        built = bundle_builder.build_site_bundle(files, cfg["asof"], classes=classes, distribution=mode)
        out[mode] = {"sources": built.source_counts(), "start_check_passes": bundle_builder.verify_built(built, files)}
    out["classes"] = dict(built.classes)
    out["unread"] = list(built.unread)
    out["labels"] = list(built.labels)
    return out


def _advisory_part(data: Mapping[str, Any]) -> Dict[str, Any]:
    cfg = data["advisory"]
    sealed = seal_record(run_synthetic().record, input_class="synthetic")
    record_hash = sealed["seal"]["record_hash"]
    register = SealRegister()
    register.register(record_hash, "2026-12-01")
    log = registry.UnifiedAuditLog()
    before = advisory_route.seal_lookup_route(register, record_hash, "acct_1", 1000)
    unknown = advisory_route.seal_lookup_route(register, "0" * 64, "acct_1", 1001)
    refused = advisory_route.publish_advisory(
        register, log, Actor(type="service", aal=2, caps=("operator",)), record_hash, cfg["status"], cfg["text_id"], cfg["dated"], at=data["at"]
    )
    published = advisory_route.publish_advisory(
        register, log, Actor(type="human_session", aal=2, caps=("operator",)), record_hash, cfg["status"], cfg["text_id"], cfg["dated"], at=data["at"]
    )
    after = advisory_route.seal_lookup_route(register, record_hash, "acct_1", 1002)
    return {
        "before": {"http": before["http"], "body": before["body"]},
        "unknown_hash": {"http": unknown["http"], "body": unknown["body"]},
        "service_publish": refused["code"],
        "operator_publish": published["ok"],
        "after": {"http": after["http"], "body": after["body"]},
        "audit_rows": len(log.rows),
    }


def _labels_used(node: Any) -> Set[str]:
    """Every ``DEFAULT_ASSUMED`` label that appears under a ``labels`` key anywhere in the report."""
    found: Set[str] = set()
    if isinstance(node, Mapping):
        for key, value in node.items():
            if key == "labels" and isinstance(value, list):
                found.update(str(v) for v in value)
            else:
                found |= _labels_used(value)
    elif isinstance(node, list):
        for value in node:
            found |= _labels_used(value)
    return found


def run_example(data: Mapping[str, Any], corpus_data: Mapping[str, Any]) -> Dict[str, Any]:
    """The report of the worked example. Raises ValueError when the input lacks the synthetic notice."""
    if data.get("synthetic_notice") != NOTICE:
        raise ValueError("the example input lacks the synthetic notice")
    report: Dict[str, Any] = {
        "synthetic_notice": NOTICE,
        "research_use_only": True,
        "registry": _registry_part(),
        "sl06_review_hook": _sl06_part(data),
        "policy_stamp": _stamp_part(data),
        "reviewer_pass": _reviewer_part(data),
        "bundle_builder": _bundle_part(data),
        "advisory_route": _advisory_part(data),
        "second_author_corpus": corpus.score_second_author(corpus_data),
    }
    report["labels_used"] = sorted(_labels_used(report))
    return report


def render(report: Mapping[str, Any]) -> str:
    """The report as canonical text: sorted keys, two-space indent, a final newline."""
    return json.dumps(report, indent=2, sort_keys=True, ensure_ascii=True) + "\n"


def main(argv: Union[list, None] = None) -> int:
    import sys

    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) != 1:
        sys.stderr.write("usage: python -m genoarch_entry_ext <input.json>\n")
        return 2
    path = Path(args[0])
    data = json.loads(path.read_text(encoding="utf-8"))
    corpus_data = corpus.load_corpus(path.with_name("second_author_corpus.synthetic.json"))
    sys.stdout.write(render(run_example(data, corpus_data)))
    return 0
