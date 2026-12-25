"""F6d, the derived-only export (SX2 section 4, F6d item 4; task SX2-15, the offline part).

Export passes a key allow-list, never a deny-list: the export is built only from derived fields (phenotype ids, sex, the engine's candidate list, resource
versions, the sealed run record's hashes), so a field that is not named here cannot leave. The case identifier is replaced by a keyed case reference
(`case_` plus the first 12 hex characters of an HMAC of the case id, SX2 section 2 and decision D-SF3-6); the key is passed in and never stored. Genotype
fields, sample identifiers and free text are dropped and counted in a loss manifest. Every export carries the research-use-only notice and `bundle_asof`.

Before anything is released the finished export is checked again (`check_export`): every key at every level is in the allow-list for its place, no key
names a variant, genotype, zygosity, HGVS string, sample or VCF, no string value looks like a variant key or an HGVS expression (shapes from
`genoarch_interop`), no string looks like an address or a credential (`genoarch_prov.sensitive_paths`), the content hash recomputes, and no canary
derived from the local case (its variant keys, HGVS strings, sample ids, case id and free text) appears in any of its six encodings. A hit stops the
export with LOCAL_EXPORT_BLOCKED and writes nothing. The findings name a kind and a path, never the value. The file is written to a temporary name and
renamed, so a full disk leaves nothing behind.

What the check does not prove: it cannot tell that a candidate gene name was chosen because of a genotype, and a canary in an encoding other than the six
(or split across fields) passes. The level-1 profile here is the flat dictionary of the SX2 example; wrapping it as an RO-Crate (SX2-15 "crate", which
depends on SF4 task 12's exporter) is not built.
"""
import hmac
import os
import re
import tempfile
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple, Union

from genoarch_interop import A10_HGVS_G_PATTERN, KEY_PATTERN
from genoarch_prov import sensitive_paths
from genoarch_schema import canonical_json, sha256_hex
from pydantic import field_validator

from ._base import Closed
from .bundle import BundleManifest
from .canary import as_text, canary_hits
from .chain import LocalAuditChain
from .texts import RUO_EXPORT_NOTICE, render

PROFILE = "sx2-level1-derived-only/0"  # the profile string of the SX2 example
EXPORT_ALLOW = frozenset(
    {"profile", "ruo_notice", "case_ref", "sex", "phenotypes", "resource_versions", "run_record", "candidates", "loss_manifest", "bundle_asof"}
)
REQUIRED = frozenset({"profile", "ruo_notice", "case_ref", "loss_manifest", "bundle_asof", "content_sha256"})
RUN_RECORD_KEYS = frozenset({"run_id", "status", "record_hash", "stages"})
STAGE_KEYS = frozenset({"stage", "determinism_class", "stage_hash"})
LOSS_KEYS = frozenset({"class", "dropped", "replaced_by"})
LOSS_CLASSES = frozenset({"genotype_fields", "sample_identifiers", "free_text", "case_identifier"})
BAD_FIELD = re.compile(r"variant|genotype|zygos|hgvs|sample|vcf", re.I)
_HPO = re.compile(r"^HP:[0-9]{7}$")
_TOKEN = re.compile(r"^[A-Za-z0-9_.:\-]{1,64}$")
_CASE_REF = re.compile(r"^case_[0-9a-f]{12}$")
_HEX64 = re.compile(r"^[0-9a-f]{64}$")
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_HGVS_WORD = re.compile(r"(?:^|[^A-Za-z0-9])[cgmnpr]\.[0-9_*+\-]+", re.I)
_SPLIT = re.compile(r"[\s,;|]+")
MIN_REF_KEY_BYTES = 16


class LocalCase(Closed):
    """The local input case. Only `case_id`, `sex` and `phenotypes` can ever reach an export (as a keyed reference, a word and HPO ids)."""

    case_id: str
    sex: str
    phenotypes: Tuple[str, ...]
    variants: Tuple[Mapping[str, str], ...] = ()
    free_text: Optional[str] = None
    label: Optional[str] = None  # the SYNTHETIC marker of the example files

    @field_validator("phenotypes")
    @classmethod
    def _hpo(cls, values: Tuple[str, ...]) -> Tuple[str, ...]:
        if not all(_HPO.match(v) for v in values):
            raise ValueError("phenotypes are HPO ids written HP:0000000")
        return values


@dataclass(frozen=True)
class ExportFinding:
    """One problem found in an export: a kind and the path of the value. Never the value itself."""

    kind: str
    path: str


class ExportBlocked(Exception):
    """The export was stopped (LOCAL_EXPORT_BLOCKED). `code` and `message` are the fixed ones; `findings` hold kinds and paths only."""

    code = "LOCAL_EXPORT_BLOCKED"

    def __init__(self, findings: Sequence[ExportFinding]) -> None:
        self.findings = tuple(findings)
        self.message = render("LOCAL_EXPORT_BLOCKED")
        super().__init__(self.message)


def case_ref(case_id: str, ref_key: bytes) -> str:
    """`case_` plus the first 12 hex characters of an HMAC-SHA-256 of the case id under `ref_key` (at least 16 bytes, never stored)."""
    if not isinstance(ref_key, (bytes, bytearray)) or len(ref_key) < MIN_REF_KEY_BYTES:
        raise ValueError("the reference key is at least 16 bytes")
    return "case_" + hmac.new(bytes(ref_key), case_id.encode("utf-8"), sha256).hexdigest()[:12]


def derive_canaries(case: LocalCase) -> List[str]:
    """Strings that must never appear in an export of this case: the case id, every variant field value, and the free text."""
    canaries = [case.case_id]
    for variant in case.variants:
        canaries.extend(str(value) for value in variant.values())
    if case.free_text:
        canaries.append(case.free_text)
    return [c for c in dict.fromkeys(canaries) if c]


def run_record_summary(record: Mapping[str, Any]) -> Dict[str, Any]:
    """The run-record block of an export from a sealed record shaped like the SX2 example (`seal.record_hash`, `stage_runs[*].stage_hash`).

    That shape is the example's, not a read of F6c's production record (UNVERIFIED). Only ids, statuses and hashes are carried."""
    return {
        "run_id": record["run_id"],
        "status": record["status"],
        "record_hash": record["seal"]["record_hash"],
        "stages": [{"stage": s["stage"], "determinism_class": s["determinism_class"], "stage_hash": s["stage_hash"]} for s in record["stage_runs"]],
    }


def loss_manifest(case: LocalCase) -> List[Dict[str, Any]]:
    """What the export leaves out, with counts: genotype fields (one per variant record), sample identifiers, free text, and the case id (replaced)."""
    samples = {v["sample"] for v in case.variants if v.get("sample")}
    return [
        {"class": "genotype_fields", "dropped": len(case.variants)},
        {"class": "sample_identifiers", "dropped": len(samples)},
        {"class": "free_text", "dropped": 1 if case.free_text else 0},
        {"class": "case_identifier", "replaced_by": "case_ref"},
    ]


def _variant_like(text: str) -> bool:
    for word in _SPLIT.split(text):
        if word and (KEY_PATTERN.match(word) or re.match(A10_HGVS_G_PATTERN, word)):
            return True
    return bool(_HGVS_WORD.search(text))


def _walk_strings(node: Any, path: str) -> Iterable[Tuple[str, str]]:
    if isinstance(node, Mapping):
        for key, value in node.items():
            yield from _walk_strings(value, f"{path}/{key}")
    elif isinstance(node, (list, tuple)):
        for index, value in enumerate(node):
            yield from _walk_strings(value, f"{path}/{index}")
    elif isinstance(node, str):
        yield path, node


def _walk_keys(node: Any, path: str) -> Iterable[Tuple[str, str]]:
    if isinstance(node, Mapping):
        for key, value in node.items():
            yield str(key), f"{path}/{key}"
            yield from _walk_keys(value, f"{path}/{key}")
    elif isinstance(node, (list, tuple)):
        for index, value in enumerate(node):
            yield from _walk_keys(value, f"{path}/{index}")


def _closed_keys(node: Any, allowed: frozenset, path: str, findings: List[ExportFinding]) -> bool:
    if not isinstance(node, Mapping):
        findings.append(ExportFinding("SHAPE", path))
        return False
    for key in node:
        if key not in allowed:
            findings.append(ExportFinding("KEY_NOT_ALLOWED", f"{path}/{key}"))
    return True


def check_export(export: Mapping[str, Any], canaries: Sequence[str] = ()) -> List[ExportFinding]:
    """Every problem in a finished level-1 export; empty means it passes. See the module text for what is checked."""
    findings: List[ExportFinding] = []
    if not _closed_keys(export, EXPORT_ALLOW | {"content_sha256"}, "", findings):
        return findings
    for name in sorted(REQUIRED - set(export)):
        findings.append(ExportFinding("MISSING", f"/{name}"))
    if export.get("profile") != PROFILE:
        findings.append(ExportFinding("PROFILE", "/profile"))
    if export.get("ruo_notice") != RUO_EXPORT_NOTICE:
        findings.append(ExportFinding("NOTICE", "/ruo_notice"))
    if not isinstance(export.get("case_ref"), str) or not _CASE_REF.match(export["case_ref"]):
        findings.append(ExportFinding("SHAPE", "/case_ref"))
    if not isinstance(export.get("bundle_asof"), str) or not _DATE.match(export["bundle_asof"]):
        findings.append(ExportFinding("SHAPE", "/bundle_asof"))
    phenotypes = export.get("phenotypes", [])
    if not isinstance(phenotypes, list) or not all(isinstance(p, str) and _HPO.match(p) for p in phenotypes):
        findings.append(ExportFinding("SHAPE", "/phenotypes"))
    candidates = export.get("candidates", [])
    if not isinstance(candidates, list) or not all(isinstance(c, str) and _TOKEN.match(c) for c in candidates):
        findings.append(ExportFinding("SHAPE", "/candidates"))
    versions = export.get("resource_versions", {})
    if not isinstance(versions, Mapping) or not all(_TOKEN.match(str(k)) and isinstance(v, str) and _TOKEN.match(v) for k, v in versions.items()):
        findings.append(ExportFinding("SHAPE", "/resource_versions"))
    if "run_record" in export and _closed_keys(export["run_record"], RUN_RECORD_KEYS, "/run_record", findings):
        for index, stage in enumerate(export["run_record"].get("stages", [])):
            _closed_keys(stage, STAGE_KEYS, f"/run_record/stages/{index}", findings)
    manifest = export.get("loss_manifest", [])
    if not isinstance(manifest, list):
        findings.append(ExportFinding("SHAPE", "/loss_manifest"))
    else:
        for index, item in enumerate(manifest):
            if _closed_keys(item, LOSS_KEYS, f"/loss_manifest/{index}", findings) and item.get("class") not in LOSS_CLASSES:
                findings.append(ExportFinding("SHAPE", f"/loss_manifest/{index}/class"))
    for key, where in _walk_keys(export, ""):
        if BAD_FIELD.search(key):
            findings.append(ExportFinding("KEY_NAMES_GENOTYPE", where))
    for where, text in _walk_strings(export, ""):
        if _variant_like(text):
            findings.append(ExportFinding("VALUE_VARIANT_LIKE", where))
    for where in sensitive_paths(dict(export)):  # genoarch_prov's backstop: a string shaped like an e-mail address or a well-known credential
        findings.append(ExportFinding("VALUE_SENSITIVE", where))
    if isinstance(export.get("content_sha256"), str):
        body = {k: v for k, v in export.items() if k != "content_sha256"}
        if not _HEX64.match(export["content_sha256"]) or export["content_sha256"] != sha256_hex(body):
            findings.append(ExportFinding("HASH_MISMATCH", "/content_sha256"))
    for index in canary_hits(as_text(export), canaries):
        findings.append(ExportFinding("CANARY", f"canary/{index}"))
    return findings


def build_level1_export(
    case: LocalCase,
    run_record: Mapping[str, Any],
    *,
    ref_key: bytes,
    manifest: BundleManifest,
    candidates: Sequence[str],
    resource_versions: Optional[Mapping[str, str]] = None,
) -> Dict[str, Any]:
    """Build and check a derived-only export. Raises `ExportBlocked` (LOCAL_EXPORT_BLOCKED) when the finished export fails its own check."""
    export: Dict[str, Any] = {
        "profile": PROFILE,
        "ruo_notice": RUO_EXPORT_NOTICE,
        "case_ref": case_ref(case.case_id, ref_key),
        "sex": case.sex,
        "phenotypes": list(case.phenotypes),
        "resource_versions": dict(resource_versions if resource_versions is not None else {"bundle": manifest.bundle_asof}),
        "bundle_asof": manifest.bundle_asof,
        "candidates": list(candidates),
        "run_record": run_record_summary(run_record),
        "loss_manifest": loss_manifest(case),
    }
    export["content_sha256"] = sha256_hex(export)
    findings = check_export(export, derive_canaries(case))
    if findings:
        raise ExportBlocked(findings)
    return export


def write_export(path: Union[str, Path], export: Mapping[str, Any], chain: Optional[LocalAuditChain] = None) -> Path:
    """Check the export once more, write it to a temporary file beside `path`, then rename it. On any failure nothing is left at `path` (and the
    temporary file is removed). One `local.export` row (`files=1`, `level=1`) is logged only after the rename."""
    findings = check_export(export)
    if findings:
        raise ExportBlocked(findings)
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    handle, temp_name = tempfile.mkstemp(prefix=".export-", suffix=".tmp", dir=str(target.parent))
    try:
        with os.fdopen(handle, "wb") as stream:
            stream.write((canonical_json(export) + "\n").encode("utf-8"))
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp_name, target)
    except BaseException:
        if os.path.exists(temp_name):
            os.unlink(temp_name)
        raise
    if chain is not None:
        chain.append("local.export", "allowed", files="1", level="1")
    return target
