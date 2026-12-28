"""Provenance Run Crate style export of a run record (RO-Crate JSON-LD, hand-built, no rocrate library).

Shape follows SF5 section 4.5 and ``SF5_examples/sf5_asof_reference.py`` (``to_crate``), which SF4 task 12 and SF6 task F6-12 build on:

* descriptor ``ro-crate-metadata.json`` (``about ./``, ``conformsTo`` the RO-Crate version) and a root Dataset that conforms to the Provenance Run
  Crate profile and to a placeholder UDP profile id;
* one ``SoftwareApplication`` per stage and one ``CreateAction`` per stage that produced an output (``instrument``, ``startTime``, ``endTime``,
  ``object``, ``result``); the output is a ``Dataset`` entity carrying its SHA-256;
* pins as web-based Dataset entities (absolute URL ``@id``, ``sdDatePublished`` = retrieval date, SHA-256 as a ``PropertyValue`` identifier,
  licence class and as-of status in ``additionalProperty``); no ``contentUrl`` is ever written, so classes C, D and U export id, hash and URL only;
* stages that did not produce an output (abstained, denied, failed, skipped, blocked, cancelled) are not actions: they are listed as absent entries,
  with their abstention or denial, in the sidecar ``udp-run-sidecar.json``, which the crate lists as a File with its SHA-256.

Input hashes never leave: nothing here reads ``input_hash`` or the per-input hashes (SF5 manifest item M14); ``local_inputs_manifest`` returns them
for local storage only. ``case_ref`` and ``governance_id`` are not exported either. Every export carries a research-use-only notice.

UNVERIFIED: the Provenance Run Crate profile version (0.6 is what SF5 read), the 1.2 and 1.1 context URLs (same pattern as 1.3), the exact profile
requirements, and whether the root needs a ``license``; the official RO-Crate validator has not been run. ``ro_crate_version`` and ``profile_version``
are parameters for D-SF4-4 and D-SF5-5.
"""
from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Mapping as AbcMapping
from pathlib import Path
from typing import Any, Mapping, Sequence

from .errors import CrateError

CONTEXTS = {"1.3": "https://w3id.org/ro/crate/1.3/context", "1.2": "https://w3id.org/ro/crate/1.2/context", "1.1": "https://w3id.org/ro/crate/1.1/context"}
DESCRIPTOR_ID = "ro-crate-metadata.json"
SIDECAR_NAME = "udp-run-sidecar.json"
UDP_PROFILE_ID = "#udp-run-profile"
PLATFORM_ID = "#udp-platform"
NOTICE = "Research use only. Not a clinical report and not medical advice."
PROFILE_BASE = "https://w3id.org/ro/wfrun/provenance/"
CRATE_BASE = "https://w3id.org/ro/crate/"
_EXPORT_STATUS = "SUCCEEDED"
_PROFILE_VERSION = re.compile(r"[0-9]{1,3}(?:\.[0-9]{1,3}){0,3}")


def profile_uri(version: str) -> str:
    """URI of the Provenance Run Crate profile at ``version``."""
    return PROFILE_BASE + version


def crate_spec_uri(version: str) -> str:
    """URI of the RO-Crate specification at ``version``."""
    return CRATE_BASE + version


def dump_json(obj: Any) -> str:
    """The serialisation of both files: sorted keys, two-space indent, UTF-8 text, final newline."""
    return json.dumps(obj, sort_keys=True, indent=2, ensure_ascii=False) + "\n"


def _pv(name: str, value: Any) -> dict[str, Any]:
    return {"@type": "PropertyValue", "name": name, "value": value}


def _ref(entity_id: str) -> dict[str, str]:
    return {"@id": entity_id}


def _seq_range(events: Sequence[Mapping[str, Any]] | None, run_id: str, stage: str | None = None) -> tuple[int, int] | None:
    seqs = [e["seq"] for e in events or () if e.get("run_id") == run_id and (stage is None or e.get("stage") == stage)]
    return (min(seqs), max(seqs)) if seqs else None


def _need(mapping: Mapping[str, Any], key: str, where: str) -> Any:
    if key not in mapping or mapping[key] is None:
        raise CrateError(f"the run record lacks {where}{key}")
    return mapping[key]


def _check_record(record: Mapping[str, Any]) -> None:
    """Raise CrateError unless the record has the fields the exporter reads, in the shapes it reads them."""
    if not isinstance(record, AbcMapping):
        raise CrateError("the run record must be a mapping")
    for key in ("run_id", "status", "request", "stage_runs"):
        _need(record, key, "")
    if not isinstance(record["request"], AbcMapping):
        raise CrateError("the run record's request must be a mapping")
    pins = record.get("resource_pins") or []
    if not isinstance(record["stage_runs"], (list, tuple)) or not all(isinstance(s, AbcMapping) for s in record["stage_runs"]):
        raise CrateError("the run record's stage_runs must be a list of mappings")
    if not isinstance(pins, (list, tuple)) or not all(isinstance(p, AbcMapping) and isinstance(p.get("resource"), str) for p in pins):
        raise CrateError("the run record's resource_pins must be a list of mappings that each name a resource")
    for stage in record["stage_runs"]:
        for key in ("stage", "version", "status", "determinism_class"):
            _need(stage, key, "a stage run's ")


def _exportable_pin(pin: Mapping[str, Any]) -> str | None:
    """None when the pin can be exported as a web-based Dataset, else the reason code that keeps it in the sidecar."""
    if pin.get("asof_mode") == "refused":
        return "refused"
    url = pin.get("url")
    if not isinstance(url, str) or not url.startswith(("http://", "https://")):
        return "no_absolute_url"
    if not pin.get("sha256"):
        return "no_sha256"
    if not pin.get("retrieved"):
        return "no_retrieval_date"
    return None


def _split_pins(record: Mapping[str, Any]) -> tuple[list[Mapping[str, Any]], list[dict[str, str]]]:
    """The pins that become Dataset entities, and ``{"resource", "reason"}`` for each one that stays in the sidecar (a repeated URL counts once)."""
    exported: list[Mapping[str, Any]] = []
    withheld: list[dict[str, str]] = []
    seen: set[str] = set()
    for pin in record.get("resource_pins") or []:
        reason = _exportable_pin(pin)
        if reason is None and pin["url"] in seen:
            reason = "duplicate_url"
        if reason is None:
            seen.add(pin["url"])
            exported.append(pin)
        else:
            withheld.append({"resource": pin["resource"], "reason": reason})
    return exported, withheld


def execution_manifest(record: Mapping[str, Any], events: Sequence[Mapping[str, Any]] | None = None) -> dict[str, Any]:
    """The execution items of F5's 14-item manifest that F6 can fill (SF5 4.5: M01, M02 partly, M05 partly, M06, M09, M11, M13).

    Items owned elsewhere (M03 pins, M04 build, M07 models, M08 prompts, M10 config, M12 licence) are named in ``owned_elsewhere``; M14 never appears.
    ``replay_mode`` labels other than ``recompute`` (the only value SF5's example shows) are this package's own and UNVERIFIED.
    """
    _check_record(record)
    runs = [s for s in record["stage_runs"] if s.get("status") == _EXPORT_STATUS or s.get("output_hash")]
    modes = {"exact": ("recompute", True), "tolerance": ("recompute_within_tolerance", False), "replay_stored_output": ("stored_output", False)}
    seq = _seq_range(events, record["run_id"])
    return {
        "run": {"run_id": record["run_id"], "started_at": record.get("started_at"), "finished_at": record.get("finished_at")},
        "asof": {"requested": record["request"].get("knowledge_asof"), "pin_modes": dict(record.get("asof_mode_counts", {}))},
        "code": {"stage_versions": {s["stage"]: s["version"] for s in record["stage_runs"]}},
        "containers": {s["stage"]: s.get("container") or "not_applicable" for s in record["stage_runs"]},
        "random": {"seeds": {s["stage"]: s["seed"] for s in record["stage_runs"] if s.get("seed") is not None}, "decoding": "not_applicable"},
        "determinism": [{"stage": s["stage"], "deterministic": modes[s["determinism_class"]][1], "replay_mode": modes[s["determinism_class"]][0]}
                        for s in runs],
        "outputs": [{"name": s["stage"], "sha256": s["output_hash"]} for s in runs if s.get("status") == _EXPORT_STATUS],
        "prov": {"event_seq_first": seq[0], "event_seq_last": seq[1]} if seq else None,
        "owned_elsewhere": ["M03 pins", "M04 build", "M07 models", "M08 prompts", "M10 config", "M12 licence"],
    }


def local_inputs_manifest(record: Mapping[str, Any]) -> dict[str, Any]:
    """SF5 item M14: input hashes, for local storage only. Nothing in the crate or the sidecar is built from this."""
    _check_record(record)
    return {
        "case_input_hashes": dict(record["request"].get("case_input_hashes", {})),
        "stage_inputs": {s["stage"]: {"input_hash": s.get("input_hash"), "inputs": [dict(i) for i in s.get("inputs", [])]} for s in record["stage_runs"]},
    }


def _absent_entry(stage: Mapping[str, Any]) -> dict[str, Any]:
    entry: dict[str, Any] = {"stage": stage["stage"], "version": stage["version"], "status": stage["status"], "determinism_class": stage["determinism_class"]}
    for key in ("abstention", "denial", "failure", "skip", "blocked_by"):
        if stage.get(key):
            entry[key] = stage[key]
    if stage.get("output_hash"):
        entry["output_hash"] = stage["output_hash"]
    credits = stage.get("credits", {})
    entry["credits"] = {"reserved": credits.get("reserved", 0), "settled": credits.get("settled", 0)}
    return entry


def _executed_entry(stage: Mapping[str, Any]) -> dict[str, Any]:
    entry = {k: stage.get(k) for k in ("stage", "version", "status", "determinism_class", "placement", "unit", "container", "seed", "output_hash",
                                       "cache_hit", "attempt_group")}
    entry["tries"] = len(stage.get("attempts", []))
    entry["credits"] = dict(stage.get("credits", {}))
    for key in ("tolerance", "replay_source"):
        if stage.get(key) is not None:
            entry[key] = stage[key]
    return entry


def build_sidecar(record: Mapping[str, Any], events: Sequence[Mapping[str, Any]] | None = None) -> dict[str, Any]:
    """The UDP sidecar: what the crate cannot say as an action, including every absent stage and every withheld pin."""
    _check_record(record)
    runs = record["stage_runs"]
    withheld = _split_pins(record)[1]
    ledger = record.get("ledger", {})
    return {
        "notice": NOTICE,
        "format": "udp-run-sidecar/0.1 (placeholder id; owner to confirm)",
        "run": {"run_id": record["run_id"], "status": record["status"], "started_at": record.get("started_at"), "finished_at": record.get("finished_at"),
                "knowledge_asof": record["request"].get("knowledge_asof"), "hash_scheme": record.get("hash_scheme"), "profile_hash": record.get("profile_hash"),
                "environment": dict(record.get("environment", {})), "engine": dict(record.get("engine", {}))},
        "stages": [_executed_entry(s) for s in runs if s["status"] == _EXPORT_STATUS],
        "absent": [_absent_entry(s) for s in runs if s["status"] != _EXPORT_STATUS],
        "withheld_pins": withheld,
        "ledger": {"ceiling": ledger.get("ceiling"), "spent": ledger.get("spent"), "refunded": ledger.get("refunded")},
        "execution_manifest": execution_manifest(record, events),
    }


def _pin_entity(pin: Mapping[str, Any]) -> dict[str, Any]:
    entity: dict[str, Any] = {
        "@id": pin["url"], "@type": "Dataset", "name": f"{pin['resource']} {pin.get('pin') or ''}".strip(), "sdDatePublished": pin["retrieved"],
        "identifier": [_pv("sha256", pin["sha256"])],
        "additionalProperty": [_pv("licence_class", pin.get("licence_class")), _pv("asof_status", pin["asof_mode"]), _pv("pin_kind", pin.get("pin_kind")),
                               _pv("artifact_retained", bool(pin.get("artifact_retained")))],
    }
    if pin.get("pin"):
        entity["version"] = pin["pin"]
    return entity


def build_run_crate(record: Mapping[str, Any], *, events: Sequence[Mapping[str, Any]] | None = None, ro_crate_version: str = "1.3",
                    profile_version: str = "0.6") -> tuple[dict[str, Any], dict[str, Any]]:
    """Return ``(crate, sidecar)`` for a run record (``RunRecord.to_dict()`` or its JSON form). Pure: nothing is written and nothing is mutated.

    ``events`` are the run's provenance events (parsed log lines); they add the sequence ranges and chain head. Raises CrateError for an unknown
    ``ro_crate_version`` or a record that lacks what an action needs (a SUCCEEDED stage without start and end times).
    """
    if not isinstance(ro_crate_version, str) or ro_crate_version not in CONTEXTS:
        raise CrateError(f"ro_crate_version must be one of {sorted(CONTEXTS)}")
    if not isinstance(profile_version, str) or _PROFILE_VERSION.fullmatch(profile_version) is None:
        raise CrateError("profile_version must be dot-separated numbers such as 0.6")
    _check_record(record)
    run_id, runs = record["run_id"], record["stage_runs"]
    sidecar = build_sidecar(record, events)
    sidecar_text = dump_json(sidecar)
    pins = _split_pins(record)[0]
    pin_by_resource = {p["resource"]: p for p in pins}
    done = [s for s in runs if s["status"] == _EXPORT_STATUS]
    done_names = {s["stage"] for s in done}
    seq = _seq_range(events, run_id)
    head = next((e["hash"] for e in reversed(list(events or ())) if e.get("run_id") == run_id), None)
    finished = record.get("finished_at") or record.get("started_at")
    if not finished:
        raise CrateError("the run record lacks started_at and finished_at")
    label = record.get("label")
    engine = record.get("engine", {})

    root_props = [_pv("run_id", run_id), _pv("run_status", record["status"]), _pv("knowledge_asof", record["request"].get("knowledge_asof")),
                  _pv("hash_scheme", record.get("hash_scheme"))]
    if record.get("profile_hash"):
        root_props.append(_pv("profile_hash", record["profile_hash"]))
    if seq:
        root_props += [_pv("prov_event_seq_first", seq[0]), _pv("prov_event_seq_last", seq[1]), _pv("prov_chain_head", head)]
    summary = f"Run {run_id} ended {record['status']}; {len(done)} of {len(runs)} stages produced an output."
    description = " ".join(part for part in (label, NOTICE, summary) if part)
    graph: list[dict[str, Any]] = [
        {"@id": DESCRIPTOR_ID, "@type": "CreativeWork", "about": _ref("./"), "conformsTo": _ref(crate_spec_uri(ro_crate_version))},
        {"@id": "./", "@type": "Dataset", "name": f"UDP run {run_id}", "description": description, "datePublished": finished[:10],
         "conformsTo": [_ref(profile_uri(profile_version)), _ref(UDP_PROFILE_ID)], "hasPart": [_ref(SIDECAR_NAME)] + [_ref(p["url"]) for p in pins],
         "mentions": [_ref(f"#act-{s['stage']}") for s in done], "additionalProperty": root_props},
        {"@id": profile_uri(profile_version), "@type": "CreativeWork", "name": "Provenance Run Crate", "version": profile_version},
        {"@id": UDP_PROFILE_ID, "@type": "CreativeWork", "name": "UDP run profile (placeholder id)", "version": "0.1"},
        {"@id": SIDECAR_NAME, "@type": "File", "name": "UDP run sidecar", "encodingFormat": "application/json",
         "identifier": [_pv("sha256", hashlib.sha256(sidecar_text.encode("utf-8")).hexdigest())]},
        {"@id": PLATFORM_ID, "@type": "SoftwareApplication", "name": engine.get("name", "UDP platform"), "softwareVersion": engine.get("version", "unknown")},
    ]
    for s in runs:
        graph.append({"@id": f"#stage-{s['stage']}", "@type": "SoftwareApplication", "name": s["stage"], "softwareVersion": s["version"],
                      "additionalProperty": [_pv("container_digest", s.get("container")), _pv("placement", s.get("placement")),
                                             _pv("determinism_class", s["determinism_class"]), _pv("unit", s.get("unit"))]})
    for s in done:
        name = s["stage"]
        started, ended = _need(s, "started_at", f"{name}."), _need(s, "finished_at", f"{name}.")
        used = [_ref(pin_by_resource[r]["url"]) for r in s.get("resources", []) if r in pin_by_resource]
        used += [_ref(f"#output-{i['from']}") for i in s.get("inputs", []) if i.get("from") in done_names]
        props = [_pv("tries", len(s.get("attempts", []))), _pv("cache_hit", bool(s.get("cache_hit"))), _pv("determinism_class", s["determinism_class"])]
        if s.get("seed") is not None:
            props.append(_pv("seed", s["seed"]))
        stage_seq = _seq_range(events, run_id, name)
        if stage_seq:
            props += [_pv("prov_event_seq_first", stage_seq[0]), _pv("prov_event_seq_last", stage_seq[1])]
        action: dict[str, Any] = {"@id": f"#act-{name}", "@type": "CreateAction", "name": f"run {name}", "instrument": _ref(f"#stage-{name}"),
                                  "startTime": started, "endTime": ended, "result": [_ref(f"#output-{name}")], "additionalProperty": props}
        if used:
            action["object"] = used
        graph.append(action)
        graph.append({"@id": f"#output-{name}", "@type": "Dataset", "name": f"output of {name}", "identifier": [_pv("sha256", s["output_hash"])]})
    graph += [_pin_entity(p) for p in pins]
    return {"@context": CONTEXTS[ro_crate_version], "@graph": graph}, sidecar


def write_run_crate(directory: str | Path, record: Mapping[str, Any], *, events: Sequence[Mapping[str, Any]] | None = None, ro_crate_version: str = "1.3",
                    profile_version: str = "0.6") -> list[Path]:
    """Write ``ro-crate-metadata.json`` and ``udp-run-sidecar.json`` into ``directory`` (created if needed); byte-identical for identical input."""
    crate, sidecar = build_run_crate(record, events=events, ro_crate_version=ro_crate_version, profile_version=profile_version)
    out = Path(directory)
    out.mkdir(parents=True, exist_ok=True)
    paths = [out / DESCRIPTOR_ID, out / SIDECAR_NAME]
    for path, obj in zip(paths, (crate, sidecar)):
        path.write_text(dump_json(obj), encoding="utf-8", newline="\n")
    return paths
