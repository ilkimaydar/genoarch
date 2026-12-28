"""S17-13: the release package builder and the deposit guard (S17 section 4.8 and task 13; owner decisions D-S17-6 and D-S17-7).

The builder only *prepares* files in memory (a dict of file name to bytes) and writes them to an empty folder on request. It publishes nothing and mints no
DOI: a DOI is a human act and the owner presses publish (D-S17-7). Files: the RO-Crate metadata file (`conformsTo` the version of D-S17-6, default 1.3; the root
carries name, description, datePublished and license, S17 section 3), `CITATION.cff` (`cff-version: 1.2.0`), a licence manifest that renders each pin's
attribution string verbatim, an environment file (container digests, model revisions, prompt versions, seeds, as the caller states them), the research-use
notice, and a hash manifest of every other file. A pin of licence class D or U is refused, never copied. Data scope defaults to synthetic or aggregate only.

The deposit guard scans every file for strings shaped like an address, a credential, a proxy host, a session identifier or a personal identifier and reports the
file and the class, never the text. The community RO-Crate validator and DUO terms are not built (a download; DUO term ids UNVERIFIED, S17 section 4.8);
`check_package` is a local structure check and says so. The context URL of the crate is built from the version and is UNVERIFIED. Research use only.
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from typing import Any, Optional

from genoarch_prov import canonical_json
from genoarch_report.constants import RUO_NOTICE
from genoarch_schema import identifier_shape

from .decisions import Settings, assumed, default_settings
from .errors import ExtRefused
from .records import check_person_record

CRATE_FILE = "ro-crate-metadata.json"
CONSENT_SCOPE = "case_data_deposit"
RELEASE_FIELDS = ("name", "description", "date_published", "license", "title", "version", "authors", "data_scope", "environment")
ENVIRONMENT_LISTS = ("container_digests", "model_revisions", "prompt_versions", "seeds")
REFUSED_CLASSES = ("D", "U")  # S17 section 4.8: the licence manifest excludes class D and U; here they are refused
DATA_SCOPES = ("synthetic", "aggregate", "case_level")
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_HOST_WORD = "idm." + "oclc"  # built from pieces: the scan looks for it and no file of this package should hold it whole

# Shapes that must not appear in any file of a package (R12 brief item 8, identifier hygiene). Patterns only; the matched text is never kept.
SCAN_PATTERNS: tuple[tuple[str, "re.Pattern[str]"], ...] = (
    ("proxy_host", re.compile(re.escape(_HOST_WORD), re.I)),
    ("credential_shape", re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{20,}|hf_[A-Za-z0-9]{20,}|sk-[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16})\b")),
    ("session_id", re.compile(r"\b(?:session|sess)[-_ ]?(?:id|ref)?\s*[:=]\s*[A-Za-z0-9_-]{16,}", re.I)),
    ("workspace_path", re.compile(r"(?:^|[\s\"'=(])/(?:home|root|tmp|Users)/[A-Za-z0-9_.-]+")),
)


@dataclass(frozen=True)
class ReleasePackage:
    """The prepared files (name to bytes), the labels they carry and a statement of what was and was not checked."""

    files: Mapping[str, bytes]
    default_assumed: tuple[dict[str, Any], ...]
    crate_version: str
    data_scope: str

    def manifest_rows(self) -> list[tuple[str, str]]:
        return [(name, sha256(self.files[name]).hexdigest()) for name in sorted(self.files)]


def _meta(meta: Any) -> Mapping[str, Any]:
    ok = isinstance(meta, Mapping) and all(k in meta for k in RELEASE_FIELDS)
    ok = ok and all(isinstance(meta[k], str) and meta[k] for k in ("name", "description", "license", "title", "version", "data_scope"))
    ok = ok and isinstance(meta["date_published"], str) and bool(_DATE.match(meta["date_published"])) and meta["data_scope"] in DATA_SCOPES
    ok = ok and isinstance(meta["authors"], list) and bool(meta["authors"]) and all(isinstance(a, str) and a for a in meta["authors"])
    env = meta.get("environment") if ok else None
    ok = ok and isinstance(env, Mapping) and all(isinstance(env.get(k), list) for k in ENVIRONMENT_LISTS)
    if not ok:
        raise ExtRefused("RELEASE_META")
    return meta  # type: ignore[return-value]


def _units(name: str, text: str) -> list[str]:
    """What the personal-identifier test reads: the string values of a JSON file (a compact JSON key such as "@id" is not an address), else the lines."""
    if name.endswith(".json"):
        try:
            found: list[str] = []
            stack = [json.loads(text)]
            while stack:
                node = stack.pop()
                if isinstance(node, str):
                    found.append(node)
                elif isinstance(node, Mapping):
                    stack.extend(node.values())
                elif isinstance(node, list):
                    stack.extend(node)
            return found
        except ValueError:
            pass
    return text.splitlines()


def scan_text(name: str, text: str) -> list[dict[str, str]]:
    """Findings in one file: `{file, class}` rows. A hash line is skipped; the matched text is never returned."""
    findings: list[dict[str, str]] = []
    for line in text.splitlines():
        if re.fullmatch(r"[0-9a-f]{64}  \S+", line):
            continue
        findings += [{"file": name, "class": label} for label, pattern in SCAN_PATTERNS if pattern.search(line)]
    findings += [
        {"file": name, "class": "personal_identifier"} for unit in _units(name, text) if identifier_shape(unit, digit_runs=False, phone=False) is not None
    ]
    return sorted({(f["file"], f["class"]): f for f in findings}.values(), key=lambda f: (f["file"], f["class"]))


def scan_package(files: Mapping[str, bytes]) -> list[dict[str, str]]:
    """The deposit guard over every file of a package."""
    rows: list[dict[str, str]] = []
    for name in sorted(files):
        rows.extend(scan_text(name, files[name].decode("utf-8", errors="replace")))
    return rows


def _licence_rows(report: Mapping[str, Any]) -> list[list[str]]:
    pins = report.get("pins")
    if not isinstance(pins, list):
        raise ExtRefused("REPORT_SHAPE")
    rows = []
    for pin in pins:
        if not isinstance(pin, Mapping) or not all(
            isinstance(pin.get(k), str) for k in ("resource", "licence_class", "attribution", "version_label", "published_at")
        ):
            raise ExtRefused("PIN_FIELD_MISSING")
        if pin["licence_class"] in REFUSED_CLASSES:
            raise ExtRefused("RELEASE_CLASS_D_OR_U")
        rows.append([pin["resource"], pin["version_label"], pin["published_at"], pin["licence_class"], pin["attribution"]])
    return sorted(rows)


def _crate(meta: Mapping[str, Any], version: str, names: list[str]) -> dict[str, Any]:
    root = {
        "@id": "./",
        "@type": "Dataset",
        "name": meta["name"],
        "description": meta["description"],
        "datePublished": meta["date_published"],
        "license": {"@id": "#licence"},
        "hasPart": [{"@id": n} for n in names],
    }
    descriptor = {"@id": CRATE_FILE, "@type": "CreativeWork", "about": {"@id": "./"}, "conformsTo": {"@id": f"https://w3id.org/ro/crate/{version}"}}
    parts = [{"@id": n, "@type": "File", "name": n} for n in names]
    return {
        "@context": f"https://w3id.org/ro/crate/{version}/context",
        "@graph": [descriptor, root, {"@id": "#licence", "@type": "CreativeWork", "name": meta["license"]}, *parts],
    }


def _cff(meta: Mapping[str, Any]) -> str:
    q = json.dumps  # a JSON string is a valid YAML double-quoted scalar
    lines = [
        "cff-version: 1.2.0",
        "message: " + q("If you use this package, cite it with the details below."),
        "title: " + q(meta["title"]),
        "version: " + q(meta["version"]),
        "date-released: " + q(meta["date_published"]),
        "license: " + q(meta["license"]),
        "authors:",
    ]
    lines += ["  - name: " + q(a) for a in meta["authors"]]
    return "\n".join(lines) + "\n"


def build_release(meta: Any, report: Any, *, settings: Optional[Settings] = None, consent: Any = None) -> ReleasePackage:
    """Prepare the release package of one report. Refusals: `RELEASE_META`, `REPORT_SHAPE`, `PIN_FIELD_MISSING`, `RELEASE_CLASS_D_OR_U`, `RELEASE_CASE_DATA`,
    `RELEASE_CONSENT_INVALID`, `RELEASE_IDENTIFIER` (the deposit guard found something). Nothing is written and nothing is published."""
    s = settings or default_settings()
    m = _meta(meta)
    if not isinstance(report, Mapping) or not isinstance(report.get("header"), Mapping):
        raise ExtRefused("REPORT_SHAPE")
    digest = str(report["header"].get("content_sha256"))
    if m["data_scope"] == "case_level":
        if s.s17_deposit_scope != "consented_case_data":
            raise ExtRefused("RELEASE_CASE_DATA")
        check_person_record(
            consent, scope=CONSENT_SCOPE, ref_field="decided_by_ref", digest_field="report_content_digest", digest=digest, invalid="RELEASE_CONSENT_INVALID"
        )
    licences = _licence_rows(report)
    version = s.s17_ro_crate_version
    env = {k: sorted(m["environment"][k], key=canonical_json) for k in ENVIRONMENT_LISTS}
    body: dict[str, bytes] = {
        "CITATION.cff": _cff(m).encode(),
        "ENVIRONMENT.json": (canonical_json(env) + "\n").encode(),
        "LICENCES.tsv": (
            "\n".join("\t".join(r) for r in [["resource", "version_label", "published_at", "licence_class", "attribution"], *licences]) + "\n"
        ).encode(),
        "NOTICE.txt": (RUO_NOTICE + "\n").encode(),
    }
    names = sorted(body)
    body[CRATE_FILE] = (canonical_json(_crate(m, version, names)) + "\n").encode()
    hashes = "".join(f"{sha256(body[n]).hexdigest()}  {n}\n" for n in sorted(body))
    body["HASHES.sha256"] = hashes.encode()
    if scan_package(body):
        raise ExtRefused("RELEASE_IDENTIFIER")
    return ReleasePackage(body, tuple(assumed(s, "D-S17-6", "D-S17-7")), version, m["data_scope"])


def check_package(package: ReleasePackage) -> list[str]:
    """A local structure check (the community validator was not run): problems as fixed codes, empty when it passes."""
    problems = []
    try:
        graph = json.loads(package.files[CRATE_FILE])["@graph"]
        root = next(n for n in graph if n.get("@id") == "./")
        descriptor = next(n for n in graph if n.get("@id") == CRATE_FILE)
    except (KeyError, StopIteration, ValueError):
        return ["CRATE_UNREADABLE"]
    if descriptor.get("conformsTo", {}).get("@id") != f"https://w3id.org/ro/crate/{package.crate_version}":
        problems.append("CRATE_CONFORMSTO")
    problems += [f"CRATE_ROOT_{k.upper()}" for k in ("name", "description", "datePublished", "license") if not root.get(k)]
    problems += ["CRATE_PART_MISSING" for part in root.get("hasPart", []) if part.get("@id") not in package.files]
    listed = {line.split("  ", 1)[1]: line.split("  ", 1)[0] for line in package.files.get("HASHES.sha256", b"").decode().splitlines() if "  " in line}
    problems += ["HASH_MISMATCH" for n, h in listed.items() if n not in package.files or sha256(package.files[n]).hexdigest() != h]
    problems += ["HASH_UNLISTED" for n in package.files if n != "HASHES.sha256" and n not in listed]
    if not package.files.get("CITATION.cff", b"").startswith(b"cff-version: 1.2.0\n"):
        problems.append("CFF_VERSION")
    return problems


def write_package(package: ReleasePackage, destination: Path) -> list[str]:
    """Write the files into a missing or empty folder and return the names written; a folder that holds anything is refused (`RELEASE_DEST`)."""
    if destination.exists() and (not destination.is_dir() or any(destination.iterdir())):
        raise ExtRefused("RELEASE_DEST")
    destination.mkdir(parents=True, exist_ok=True)
    for name in sorted(package.files):
        (destination / name).write_bytes(package.files[name])
    return sorted(package.files)


__all__ = ["CONSENT_SCOPE", "CRATE_FILE", "ReleasePackage", "build_release", "check_package", "scan_package", "scan_text", "write_package"]
