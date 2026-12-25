"""RO-Crate export target (SF4 task 12, sections 4.1, 4.2 and 5; owner decision D-SF4-4, built under the recommended default 1.3 with a fall back to 1.2).

`genoarch_prov` already writes the Provenance Run Crate of a run record and has a structural validator; this module composes it by import and adds what SF4
asks of the `ro-crate` export target: the level-1 Phenopacket and any dossier files as File entities with their SHA-256, PROV-O terms (`wasGeneratedBy`,
`used`, `wasDerivedFrom`, written as full IRIs because `genoarch_prov` fixes `@context` to the RO-Crate context URL), a loss manifest, the `ExportResult`
shape (`artefact`, `sidecar`, `loss_manifest`, `ruo_notice`, `content_sha256`) and the version check. The output is byte-stable.

The version rule of D-SF4-4: try the chosen version (1.3 by default); if the validator rejects it, try 1.2 and record `fallback_used`. The validator is
`genoarch_prov.validate_run_crate` plus this module's checks; it is a stand-in, not the official RO-Crate validator (UNVERIFIED: never run here). The 1.2 and
1.1 context URLs follow the 1.3 pattern in `genoarch_prov` and are UNVERIFIED.
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Optional

from genoarch_interop import ExportResult as Level1Result
from genoarch_prov import CONTEXTS, SIDECAR_NAME, build_run_crate, dump_json, validate_run_crate
from genoarch_prov.crate import DESCRIPTOR_ID, PROFILE_BASE, crate_spec_uri

from .common import RUO_NOTICE_EXT, digest
from .settings import DEFAULT_SETTINGS, Settings

PROV = "http://www.w3.org/ns/prov#"
FALLBACK_VERSION = "1.2"
PROFILE = "ro-crate/out/1"
PHENOPACKET_FILE = "phenopacket.json"
_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}")
_VERSION = re.compile(r"[0-9][A-Za-z0-9.+!_-]{0,31}")  # the shape of a pinned version in `notebook.py`
_FORMATS = {
    ".json": "application/json",
    ".tsv": "text/tab-separated-values",
    ".csv": "text/csv",
    ".txt": "text/plain",
    ".md": "text/markdown",
    ".ipynb": "application/x-ipynb+json",
}
RESERVED = (DESCRIPTOR_ID, SIDECAR_NAME)
Validator = Callable[[dict[str, Any], Mapping[str, bytes]], list[str]]
FileSpec = Mapping[str, Any]


class RoCrateError(ValueError):
    """An export that cannot be built: `code` is stable and the message holds no input."""

    def __init__(self, code: str, detail: str = ""):
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code = code


@dataclass(frozen=True)
class RoCrateExport:
    """SF4's `ExportResult` for the `ro-crate` target, plus the files the crate lists (name to bytes) and the version actually used."""

    artefact: dict[str, Any]
    sidecar: dict[str, Any]
    loss_manifest: list[dict[str, str]]
    ruo_notice: str
    content_sha256: str
    files: dict[str, bytes]
    version_used: str
    fallback_used: bool

    def to_dict(self) -> dict[str, Any]:
        """The five SF4 parts as one JSON-like dict (the files are listed by name and digest in the sidecar)."""
        return {
            "artefact": self.artefact,
            "sidecar": self.sidecar,
            "loss_manifest": self.loss_manifest,
            "ruo_notice": self.ruo_notice,
            "content_sha256": self.content_sha256,
        }


def _check_platform_fields(run_record: Any) -> None:
    """VER19-016: `engine.name`, `engine.version` and `hash_scheme` are set by the platform and reach the crate unchanged, so a value that is not a plain
    token is refused before the crate is built, as `build_notebook` refuses a run id or a pin. The message names no value. The free-text `label` is not
    checked here."""
    problem = RoCrateError("E_RC_RECORD_FIELD", "engine.name, engine.version and hash_scheme must be plain tokens")
    engine = run_record.get("engine", {}) if isinstance(run_record, Mapping) else None
    if not isinstance(engine, Mapping):
        raise problem
    for value, shape in ((engine.get("name"), _NAME), (engine.get("version"), _VERSION), (run_record.get("hash_scheme"), _NAME)):
        if value is not None and not (isinstance(value, str) and shape.fullmatch(value)):
            raise problem


def _issues(crate: dict[str, Any], prov_sidecar: dict[str, Any], files: Mapping[str, bytes]) -> list[str]:
    problems = [f"{issue.code} {issue.path}" for issue in validate_run_crate(crate, prov_sidecar, sidecar_bytes=files[SIDECAR_NAME])]
    by_id = {e.get("@id"): e for e in crate["@graph"]}
    root_parts = {p.get("@id") for p in by_id["./"].get("hasPart", [])}
    for name, data in sorted(files.items()):
        entity = by_id.get(name)
        if entity is None:
            problems.append(f"FILE_NOT_LISTED {name}")
            continue
        if name not in root_parts:
            problems.append(f"FILE_NOT_IN_HASPART {name}")
        recorded = [p.get("value") for p in entity.get("identifier", []) if isinstance(p, dict) and p.get("name") == "sha256"]
        if hashlib.sha256(data).hexdigest() not in recorded:
            problems.append(f"FILE_HASH_MISMATCH {name}")
    for eid, entity in sorted(by_id.items()):
        for key, value in entity.items():
            if key.startswith(PROV):
                refs = value if isinstance(value, list) else [value]
                problems += [f"PROV_DANGLING_REF {eid}" for ref in refs if not (isinstance(ref, dict) and ref.get("@id") in by_id)]
    return sorted(set(problems))


def check_profile_versions(crate: Mapping[str, Any]) -> list[str]:
    """Problems with the version declarations of a crate: the context URL, the descriptor's `conformsTo` and the run profile base must agree."""
    problems: list[str] = []
    version = next((v for v, url in CONTEXTS.items() if crate.get("@context") == url), None)
    if version is None:
        return ["CONTEXT_UNKNOWN"]
    by_id = {e.get("@id"): e for e in crate.get("@graph", []) if isinstance(e, Mapping)}
    descriptor = by_id.get(DESCRIPTOR_ID) or {}
    if descriptor.get("conformsTo") != {"@id": crate_spec_uri(version)}:
        problems.append("DESCRIPTOR_VERSION_MISMATCH")
    root = by_id.get("./") or {}
    if not any(isinstance(c, Mapping) and str(c.get("@id", "")).startswith(PROFILE_BASE) for c in root.get("conformsTo", [])):
        problems.append("RUN_PROFILE_MISSING")
    return problems


def _file_entity(name: str, data: bytes, derived_from: Sequence[str] = ()) -> dict[str, Any]:
    suffix = name[name.rfind(".") :] if "." in name else ""
    entity: dict[str, Any] = {
        "@id": name,
        "@type": "File",
        "name": name,
        "encodingFormat": _FORMATS.get(suffix, "application/octet-stream"),
        "identifier": [{"@type": "PropertyValue", "name": "sha256", "value": hashlib.sha256(data).hexdigest()}],
    }
    if derived_from:
        entity[PROV + "wasDerivedFrom"] = [{"@id": ref} for ref in sorted(set(derived_from))]
    return entity


def _extend(crate: dict[str, Any], files: Mapping[str, bytes], derived: Mapping[str, Sequence[str]]) -> dict[str, Any]:
    """Add the file entities and the PROV-O terms to a copy of the run crate."""
    graph = [dict(e) for e in crate["@graph"]]
    by_id = {e["@id"]: e for e in graph}
    for name in sorted(files):
        if name == SIDECAR_NAME:
            continue
        refs = list(derived.get(name, ()))
        if any(ref not in by_id for ref in refs):
            raise RoCrateError("E_RC_DERIVED_UNKNOWN", "a derived_from reference names an entity that is not in the crate")
        graph.append(_file_entity(name, files[name], refs))
        by_id[name] = graph[-1]
    root = by_id["./"]
    root["hasPart"] = list(root.get("hasPart", [])) + [{"@id": n} for n in sorted(files) if n != SIDECAR_NAME]
    for entity in graph:
        eid = entity["@id"]
        if eid.startswith("#output-"):
            entity[PROV + "wasGeneratedBy"] = {"@id": "#act-" + eid[len("#output-") :]}
        if "CreateAction" in ([entity.get("@type")] if isinstance(entity.get("@type"), str) else entity.get("@type", [])) and entity.get("object"):
            entity[PROV + "used"] = [dict(o) for o in entity["object"]]
    return {"@context": crate["@context"], "@graph": graph}


def export_ro_crate(
    run_record: Mapping[str, Any],
    *,
    level1: Optional[Level1Result] = None,
    dossier_files: Sequence[FileSpec] = (),
    events: Optional[Sequence[Mapping[str, Any]]] = None,
    settings: Settings = DEFAULT_SETTINGS,
    validator: Optional[Validator] = None,
) -> RoCrateExport:
    """Build the crate of a run, with the level-1 Phenopacket and dossier files as File entities. Raises `RoCrateError`.

    `dossier_files` are `{"name", "content" (str or bytes), "derived_from" (entity ids such as "#output-stage")}`. The chosen version comes from
    `settings.ro_crate_version`; when that is 1.3 and the validator rejects it, 1.2 is tried (D-SF4-4). `validator(crate, files)` returns problem strings;
    the default is this module's stand-in.
    """
    settings.require("D-SF4-4")
    _check_platform_fields(run_record)
    files: dict[str, bytes] = {}
    derived: dict[str, list[str]] = {}
    if level1 is not None:
        files[PHENOPACKET_FILE] = dump_json(level1.artefact).encode("utf-8")
    for spec in dossier_files:
        name = spec.get("name")
        content = spec.get("content")
        if not isinstance(name, str) or _NAME.fullmatch(name) is None or name in RESERVED or name == PHENOPACKET_FILE and level1 is not None or name in files:
            raise RoCrateError("E_RC_FILE_NAME", "a file name is not allowed or is used twice")
        if not isinstance(content, (str, bytes)):
            raise RoCrateError("E_RC_FILE_CONTENT", "file content must be text or bytes")
        files[name] = content.encode("utf-8") if isinstance(content, str) else content
        derived[name] = list(spec.get("derived_from") or [])
    chosen = settings.ro_crate_version
    order = [chosen] + ([FALLBACK_VERSION] if chosen == "1.3" else [])
    last: list[str] = []
    for version in order:
        base, prov_sidecar = build_run_crate(run_record, events=events, ro_crate_version=version)
        all_files = {**files, SIDECAR_NAME: dump_json(prov_sidecar).encode("utf-8")}
        crate = _extend(base, all_files, derived)
        problems = (validator or (lambda c, f: _issues(c, prov_sidecar, f)))(crate, all_files) + check_profile_versions(crate)
        if not problems:
            return _finish(crate, all_files, prov_sidecar, level1, version, version != chosen, settings)
        last = problems
    raise RoCrateError("E_RC_REJECTED", "the validator rejected every version tried: " + "; ".join(last[:5]))


def _finish(
    crate: dict[str, Any],
    files: dict[str, bytes],
    prov_sidecar: dict[str, Any],
    level1: Optional[Level1Result],
    version: str,
    fallback: bool,
    settings: Settings,
) -> RoCrateExport:
    manifest = [
        {"field": "input_hash", "reason": "never_exported"},
        {"field": "case_ref", "reason": "never_exported"},
        {"field": "governance_id", "reason": "never_exported"},
        {"field": "pin_content_for_classes_C_D_U", "reason": "id_hash_and_url_only"},
    ]
    manifest += [{"field": "stage:" + str(a.get("stage")), "reason": "absent_entry_in_sidecar"} for a in prov_sidecar.get("absent", [])]
    if level1 is not None:
        manifest += [{"field": "phenopacket." + item["field"], "reason": item["reason"]} for item in level1.loss_manifest]
    manifest.sort(key=lambda m: (m["field"], m["reason"]))
    sidecar = {
        "profile": PROFILE,
        "ro_crate_version": version,
        "fallback_used": fallback,
        "ruo": True,
        "files": [{"name": n, "sha256": hashlib.sha256(files[n]).hexdigest(), "bytes": len(files[n])} for n in sorted(files)],
        "default_assumed": settings.label("D-SF4-4"),
        "run_sidecar_file": SIDECAR_NAME,
    }
    body = {"artefact": crate, "sidecar": sidecar, "loss_manifest": manifest, "ruo_notice": RUO_NOTICE_EXT}
    return RoCrateExport(crate, sidecar, manifest, RUO_NOTICE_EXT, digest(body), dict(files), version, fallback)


__all__ = ["FALLBACK_VERSION", "PHENOPACKET_FILE", "PROFILE", "PROV", "RESERVED", "RoCrateError", "RoCrateExport", "check_profile_versions", "export_ro_crate"]
