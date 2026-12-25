"""Structural validator for the run crate that ``crate.py`` writes.

This is a check of this package's own export rules, modelled on ``check_crate`` in ``SF5_examples/sf5_asof_reference.py`` (descriptor, root profile,
dangling references, action fields, web Dataset fields, no content for classes C, D and U) plus the rules this exporter adds (sidecar hash, no input
hashes, research-use-only notice, absent stages are not actions, no email address or credential shapes). It is NOT the official RO-Crate validator
and says nothing about conformance to the Provenance Run Crate profile beyond these rules (UNVERIFIED).

``validate_run_crate`` never raises on malformed input: every problem comes back as an ``Issue`` with a stable code.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

from .canonical import MAX_DEPTH, exceeds_depth, is_hex64, is_iso_date, parse_utc_timestamp
from .chain import sensitive_paths
from .crate import CONTEXTS, DESCRIPTOR_ID, NOTICE, PROFILE_BASE, SIDECAR_NAME, UDP_PROFILE_ID, crate_spec_uri, dump_json
from .errors import redact

_REF_KEYS = ("object", "result", "instrument", "hasPart", "mentions")
_NEVER_EXPORTED = frozenset({"input_hash", "input_hashes", "inputs", "case_input_hashes", "stage_inputs"})
_CLOSED_CLASSES = ("C", "D", "U")


@dataclass(frozen=True)
class Issue:
    """One validation finding; ``code`` is stable and tested, ``path`` names the entity or key."""

    code: str
    path: str
    message: str

    def __post_init__(self) -> None:
        object.__setattr__(self, "path", redact(self.path))
        object.__setattr__(self, "message", redact(self.message))

    def to_dict(self) -> dict[str, str]:
        return {"code": self.code, "path": self.path, "message": self.message}


def _types(entity: Mapping[str, Any]) -> list[str]:
    kind = entity.get("@type")
    return [kind] if isinstance(kind, str) else [k for k in kind if isinstance(k, str)] if isinstance(kind, list) else []


def _ids(value: Any) -> list[str]:
    """``@id`` strings of a reference or a list of references; anything else yields nothing."""
    items = value if isinstance(value, list) else [value]
    return [i["@id"] for i in items if isinstance(i, dict) and isinstance(i.get("@id"), str)]


def _props(entity: Mapping[str, Any], key: str = "additionalProperty") -> dict[str, Any]:
    raw = entity.get(key)
    items = raw if isinstance(raw, list) else []
    return {p["name"]: p.get("value") for p in items if isinstance(p, dict) and isinstance(p.get("name"), str)}


def _sha_values(entity: Mapping[str, Any]) -> list[Any]:
    raw = entity.get("identifier")
    items = raw if isinstance(raw, list) else [raw]
    return [i.get("value") for i in items if isinstance(i, dict) and i.get("name") == "sha256"]


def _range_ok(first: Any, last: Any) -> bool:
    """Both absent, or both plain integers with 1 <= first <= last."""
    if first is None and last is None:
        return True
    ints = all(isinstance(v, int) and not isinstance(v, bool) for v in (first, last))
    return ints and 1 <= first <= last


def _forbidden_keys(value: Any, path: str) -> list[str]:
    """Paths of keys or PropertyValue names that would export input hashes (SF5 manifest item M14)."""
    found: list[str] = []
    if isinstance(value, dict):
        for key, item in value.items():
            if key in _NEVER_EXPORTED:
                found.append(f"{path}.{key}")
            found.extend(_forbidden_keys(item, f"{path}.{key}"))
        if value.get("@type") == "PropertyValue" and isinstance(value.get("name"), str) and value["name"] in _NEVER_EXPORTED:
            found.append(f"{path}[name={value['name']}]")
    elif isinstance(value, list):
        for i, item in enumerate(value):
            found.extend(_forbidden_keys(item, f"{path}[{i}]"))
    return found


class _Checker:
    def __init__(self) -> None:
        self.issues: list[Issue] = []

    def add(self, code: str, path: str, message: str) -> None:
        self.issues.append(Issue(code, path, message))

    def hash_ok(self, path: str, values: list[Any], code: str) -> None:
        if not values:
            self.add(code, path, "a sha256 identifier is required")
        elif not all(is_hex64(v) for v in values):
            self.add("HASH_FORMAT", path, "sha256 must be 64 lower-case hex characters")


def _check_graph_basics(c: _Checker, crate: Mapping[str, Any]) -> tuple[str | None, dict[str, dict[str, Any]]]:
    version = next((v for v, url in CONTEXTS.items() if crate.get("@context") == url), None)
    if version is None:
        c.add("CONTEXT_UNKNOWN", "@context", f"@context must be one of {sorted(CONTEXTS.values())}")
    graph = crate.get("@graph")
    by_id: dict[str, dict[str, Any]] = {}
    if not isinstance(graph, list) or not all(isinstance(e, dict) for e in graph):
        c.add("GRAPH_INVALID", "@graph", "@graph must be a list of objects")
        return version, by_id
    for entity in graph:
        eid = entity.get("@id")
        if not isinstance(eid, str) or not eid:
            c.add("ENTITY_NO_ID", "@graph", "an entity has no @id")
        elif eid in by_id:
            c.add("DUPLICATE_ID", eid, "two entities share this @id")
        else:
            by_id[eid] = entity
    return version, by_id


def _check_root(c: _Checker, version: str | None, by_id: dict[str, dict[str, Any]]) -> None:
    desc = by_id.get(DESCRIPTOR_ID)
    if desc is None:
        c.add("DESCRIPTOR_MISSING", DESCRIPTOR_ID, "the metadata descriptor entity is missing")
    else:
        if _ids(desc.get("about")) != ["./"]:
            c.add("DESCRIPTOR_ABOUT", DESCRIPTOR_ID, "the descriptor must be about ./")
        if version is not None and _ids(desc.get("conformsTo")) != [crate_spec_uri(version)]:
            c.add("DESCRIPTOR_CONFORMSTO", DESCRIPTOR_ID, f"the descriptor must conform to {crate_spec_uri(version)}")
    root = by_id.get("./")
    if root is None or "Dataset" not in _types(root):
        c.add("ROOT_MISSING", "./", "the root Dataset is missing")
        return
    conforms = _ids(root.get("conformsTo"))
    if not any(u.startswith(PROFILE_BASE) for u in conforms):
        c.add("ROOT_PROFILE", "./", "the root must conform to the Provenance Run Crate profile")
    if UDP_PROFILE_ID not in conforms:
        c.add("ROOT_UDP_PROFILE", "./", f"the root must conform to {UDP_PROFILE_ID}")
    for key in ("name", "description", "datePublished"):
        if not root.get(key):
            c.add("ROOT_FIELD_MISSING", "./", f"the root lacks {key}")
    if isinstance(root.get("description"), str) and NOTICE not in root["description"]:
        c.add("NOTICE_MISSING", "./", "the root description must carry the research-use-only notice")
    if root.get("datePublished") and not is_iso_date(root["datePublished"]):
        c.add("ROOT_DATE_INVALID", "./", "datePublished must be a calendar date written YYYY-MM-DD")
    for ref in conforms:
        if ref not in by_id:
            c.add("DANGLING_REF", "./.conformsTo", f"{ref} is not an entity of the crate")
    if not _range_ok(_props(root).get("prov_event_seq_first"), _props(root).get("prov_event_seq_last")):
        c.add("PROV_RANGE_INVALID", "./", "prov_event_seq_first and _last must both be present, integers, 1 <= first <= last")


def _check_references(c: _Checker, by_id: dict[str, dict[str, Any]]) -> None:
    for eid, entity in by_id.items():
        for key in _REF_KEYS:
            for ref in _ids(entity.get(key)):
                if ref not in by_id:
                    c.add("DANGLING_REF", f"{eid}.{key}", f"{ref} is not an entity of the crate")
    descriptor = by_id.get(DESCRIPTOR_ID)
    if descriptor is not None:
        for ref in _ids(descriptor.get("about")):
            if ref not in by_id:
                c.add("DANGLING_REF", f"{DESCRIPTOR_ID}.about", f"{ref} is not an entity of the crate")


def _check_actions(c: _Checker, by_id: dict[str, dict[str, Any]]) -> None:
    for eid, entity in by_id.items():
        if "CreateAction" not in _types(entity):
            continue
        for key in ("instrument", "startTime", "endTime", "result"):
            if not entity.get(key):
                c.add("ACTION_FIELD_MISSING", eid, f"a CreateAction needs {key}")
        for ref in _ids(entity.get("instrument")):
            target = by_id.get(ref)
            if target is not None and "SoftwareApplication" not in _types(target):
                c.add("ACTION_INSTRUMENT_TYPE", eid, "the instrument must be a SoftwareApplication")
        start, end = parse_utc_timestamp(entity.get("startTime")), parse_utc_timestamp(entity.get("endTime"))
        if entity.get("startTime") and start is None or entity.get("endTime") and end is None:
            c.add("ACTION_TIME_INVALID", eid, "startTime and endTime must be real UTC times written YYYY-MM-DDTHH:MM:SS[.ffffff]Z")
        elif start is not None and end is not None and end < start:
            c.add("ACTION_TIME_ORDER", eid, "endTime is before startTime")
        for ref in _ids(entity.get("result")):
            target = by_id.get(ref)
            if target is not None:
                c.hash_ok(ref, _sha_values(target), "OUTPUT_HASH_MISSING")
        if not _range_ok(_props(entity).get("prov_event_seq_first"), _props(entity).get("prov_event_seq_last")):
            c.add("PROV_RANGE_INVALID", eid, "prov_event_seq_first and _last must both be present, integers, 1 <= first <= last")


def _check_datasets(c: _Checker, by_id: dict[str, dict[str, Any]]) -> None:
    for eid, entity in by_id.items():
        if "Dataset" not in _types(entity):
            continue
        if eid.startswith(("http://", "https://")):
            if not entity.get("sdDatePublished"):
                c.add("PIN_FIELD_MISSING", eid, "a web-based Dataset needs sdDatePublished (the retrieval date)")
            elif not is_iso_date(entity["sdDatePublished"]):
                c.add("PIN_DATE_INVALID", eid, "sdDatePublished must be a calendar date written YYYY-MM-DD")
            c.hash_ok(eid, _sha_values(entity), "PIN_FIELD_MISSING")
            if _props(entity).get("licence_class") in _CLOSED_CLASSES and "contentUrl" in entity:
                c.add("PIN_CONTENT_EXPORTED", eid, f"a class {_props(entity)['licence_class']} resource exports id, hash and URL only")
        elif eid.startswith("#output-"):
            c.hash_ok(eid, _sha_values(entity), "OUTPUT_HASH_MISSING")


def _check_sidecar(c: _Checker, by_id: dict[str, dict[str, Any]], sidecar: Any, sidecar_bytes: bytes | None) -> None:
    entity = by_id.get(SIDECAR_NAME)
    if entity is None:
        c.add("SIDECAR_MISSING", SIDECAR_NAME, "the crate must list the UDP sidecar as a File")
        return
    hashes = _sha_values(entity)
    c.hash_ok(SIDECAR_NAME, hashes, "SIDECAR_MISSING")
    if sidecar is None:
        return
    if not isinstance(sidecar, dict) or not all(isinstance(sidecar.get(k, []), list) for k in ("absent", "stages")):
        c.add("SIDECAR_INVALID", "sidecar", "the sidecar must be a JSON object whose absent and stages entries are lists")
        return
    raw = sidecar_bytes if sidecar_bytes is not None else dump_json(sidecar).encode("utf-8")
    if hashes and hashlib.sha256(raw).hexdigest() not in hashes:
        c.add("SIDECAR_HASH_MISMATCH", SIDECAR_NAME, "the sidecar does not match the SHA-256 that the crate records")
    if not (isinstance(sidecar.get("notice"), str) and NOTICE in sidecar["notice"]):
        c.add("SIDECAR_NOTICE_MISSING", "sidecar.notice", "the sidecar must carry the research-use-only notice")
    for name in sorted({str(a.get("stage")) for a in sidecar.get("absent", []) if isinstance(a, dict)}):
        if f"#act-{name}" in by_id:
            c.add("ABSENT_AS_ACTION", f"#act-{name}", "a stage that produced no output must not appear as an action")
    for entry in sidecar.get("stages", []):
        if isinstance(entry, dict) and f"#act-{entry.get('stage')}" not in by_id:
            c.add("ACTION_MISSING", f"#act-{entry.get('stage')}", "a stage that produced an output needs a CreateAction")
    root_run = _props(by_id.get("./", {})).get("run_id")
    side_run = (sidecar.get("run") or {}).get("run_id") if isinstance(sidecar.get("run"), dict) else None
    if root_run != side_run:
        c.add("RUN_ID_MISMATCH", "./", "the crate and the sidecar name different runs")


def validate_run_crate(crate: Any, sidecar: Any = None, *, sidecar_bytes: bytes | None = None) -> list[Issue]:
    """Check a crate (and, when given, its sidecar) against this package's export rules; return the issues, empty when none."""
    c = _Checker()
    if not isinstance(crate, dict):
        return [Issue("NOT_AN_OBJECT", "$", "the crate must be a JSON object")]
    if exceeds_depth(crate) or exceeds_depth(sidecar):
        return [Issue("NESTING_TOO_DEEP", "$", f"JSON nested deeper than {MAX_DEPTH} levels is not checked")]
    version, by_id = _check_graph_basics(c, crate)
    if by_id:
        _check_root(c, version, by_id)
        _check_references(c, by_id)
        _check_actions(c, by_id)
        _check_datasets(c, by_id)
        _check_sidecar(c, by_id, sidecar, sidecar_bytes)
    for path in _forbidden_keys(crate, "crate") + _forbidden_keys(sidecar, "sidecar"):
        c.add("INPUT_HASH_EXPORTED", path, "input hashes stay local (SF5 manifest item M14)")
    for path in sensitive_paths(crate, "crate") + sensitive_paths(sidecar, "sidecar"):
        c.add("SENSITIVE_STRING", path, "a string looks like an email address or a credential")
    return c.issues


def validate_crate_dir(directory: str | Path) -> list[Issue]:
    """Read ``ro-crate-metadata.json`` and ``udp-run-sidecar.json`` from ``directory`` and validate them together, hashing the sidecar's raw bytes."""
    base = Path(directory)
    try:
        crate = json.loads((base / DESCRIPTOR_ID).read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError) as exc:
        return [Issue("FILE_UNREADABLE", DESCRIPTOR_ID, f"cannot read the descriptor: {type(exc).__name__}")]
    try:
        raw = (base / SIDECAR_NAME).read_bytes()
        sidecar = json.loads(raw.decode("utf-8"))
    except (OSError, ValueError, RecursionError) as exc:
        return validate_run_crate(crate) + [Issue("FILE_UNREADABLE", SIDECAR_NAME, f"cannot read the sidecar: {type(exc).__name__}")]
    return validate_run_crate(crate, sidecar, sidecar_bytes=raw)
