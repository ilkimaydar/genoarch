"""F6d, the reference bundle manifest and its start-time check (SX2 section 4, F6d item 3; task SX2-14, the offline part).

`BundleManifest = { bundle_asof, files:[{name, sha256, licence_class: A|B|C|D|U, source: platform_mirror|site_fetches_from_publisher}] }`. The platform
mirrors classes A and B only (SF5's mirror rule, SX2 section 4); every other file is fetched by the site from its publisher. A manifest that marks a file
of class C, D or U as a platform mirror is refused when it is read. At each start the files are hashed and compared with the manifest; one file that
differs, is missing, or is present but not listed refuses the start with LOCAL_BUNDLE_MISMATCH and a count (the count of unlisted files is stricter than the
SX2 reference model, which ignored them). The bundle has one date, `bundle_asof`, printed on every export; there is no update path, and a policy dated
before the bundle is refused with ASOF_NO_SNAPSHOT (SX2 section 6).

What is not here: the builder that fetches publisher files (it needs the network, a read of each provider's terms, OD-018 for gnomAD, and owner decision
SX2-D5). `build_manifest` hashes bytes the caller already holds and asks the caller for each file's class and source: this package does not guess a licence
class. `class_letter` reads the letter from a `genoarch_resources` register row.
"""
import hashlib
import re
from dataclasses import dataclass
from datetime import date
from typing import Any, Literal, Mapping, Optional, Tuple, Union

from genoarch_resources.asof import qualifies
from pydantic import field_validator, model_validator

from ._base import Closed
from .dispatch import Refusal
from .policy import LicenceLetter, RunPolicy, is_real_date
from .texts import render

MIRRORED_CLASSES = ("A", "B")
Source = Literal["platform_mirror", "site_fetches_from_publisher"]
_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._\-]{0,127}$")  # one file name: no path separator, so a name cannot climb out of the bundle folder
_HEX64 = re.compile(r"^[0-9a-f]{64}$")


class BundleFile(Closed):
    """One file of the bundle: its name, SHA-256, licence class letter and who supplies it."""

    name: str
    sha256: str
    licence_class: LicenceLetter
    source: Source

    @field_validator("name")
    @classmethod
    def _name_ok(cls, value: str) -> str:
        if not _NAME.match(value):
            raise ValueError("a bundle file name is one plain file name")
        return value

    @field_validator("sha256")
    @classmethod
    def _hash_ok(cls, value: str) -> str:
        if not _HEX64.match(value):
            raise ValueError("sha256 is 64 lower-case hex characters")
        return value


class BundleManifest(Closed):
    """The reference bundle's manifest. `label` carries the SYNTHETIC marker of the example files and nothing else."""

    bundle_asof: str
    files: Tuple[BundleFile, ...]
    label: Optional[str] = None

    @field_validator("bundle_asof")
    @classmethod
    def _date(cls, value: str) -> str:
        if not is_real_date(value):
            raise ValueError("bundle_asof is a real calendar date written YYYY-MM-DD")
        return value

    @model_validator(mode="after")
    def _rules(self) -> "BundleManifest":
        names = [f.name for f in self.files]
        if len(names) != len(set(names)):
            raise ValueError("a file name appears twice in the manifest")
        if any(f.source == "platform_mirror" and f.licence_class not in MIRRORED_CLASSES for f in self.files):
            raise ValueError("MIRROR_CLASS: the platform mirrors licence classes A and B only")
        return self


@dataclass(frozen=True)
class BundleCheck:
    """Result of the start-time check: `start`, and on a mismatch the code, the fixed message, and the names of the files that differ."""

    start: bool
    code: Optional[str] = None
    message: Optional[str] = None
    differing: Tuple[str, ...] = ()


def mirror_violations(raw_manifest: Mapping[str, Any]) -> Tuple[str, ...]:
    """Names of files in a raw manifest dictionary that are marked `platform_mirror` although their class is not A or B (for reports on unparsed data)."""
    return tuple(
        str(f.get("name"))
        for f in raw_manifest.get("files", [])
        if f.get("source") == "platform_mirror" and f.get("licence_class") not in MIRRORED_CLASSES
    )


def sha256_of(content: Union[bytes, str]) -> str:
    """SHA-256 of bytes (a str is taken as UTF-8)."""
    return hashlib.sha256(content.encode("utf-8") if isinstance(content, str) else content).hexdigest()


def class_letter(register_row: Any) -> str:
    """The platform letter (A, B, C, D, U) of a `genoarch_resources` row; the row's class is a single-row reading for the owner to confirm."""
    return register_row.licence_class.platform_class


def build_manifest(
    files: Mapping[str, Union[bytes, str]], meta: Mapping[str, Tuple[str, str]], bundle_asof: str, label: Optional[str] = None
) -> BundleManifest:
    """Hash the bytes the caller holds. `meta[name]` is `(licence letter, source)`; a file with no entry is an error, so no class is ever guessed."""
    missing = sorted(set(files) - set(meta))
    if missing:
        raise ValueError(f"no licence class and source were given for {len(missing)} file(s)")
    entries = [
        {"name": name, "sha256": sha256_of(files[name]), "licence_class": meta[name][0], "source": meta[name][1]} for name in sorted(files)
    ]
    return BundleManifest.model_validate({"bundle_asof": bundle_asof, "files": entries, "label": label})


def check_bundle(manifest: BundleManifest, files: Mapping[str, Union[bytes, str]]) -> BundleCheck:
    """Hash every file at start. Altered, missing and unlisted files all count; any one refuses the start (nothing is run)."""
    listed = {f.name: f.sha256 for f in manifest.files}
    differing = sorted(
        {name for name, digest in listed.items() if name not in files or sha256_of(files[name]) != digest} | (set(files) - set(listed))
    )
    if differing:
        return BundleCheck(False, "LOCAL_BUNDLE_MISMATCH", render("LOCAL_BUNDLE_MISMATCH", n=len(differing)), tuple(differing))
    return BundleCheck(True)


def check_policy_against_bundle(policy: RunPolicy, manifest: BundleManifest) -> Optional[Refusal]:
    """A policy whose as-of rule does not accept the bundle's date cannot be reproduced offline: ASOF_NO_SNAPSHOT, with the bundle date as the earliest
    held release. No policy date, or a date the bundle satisfies, passes."""
    block = policy.asof
    if block is None:
        return None
    if qualifies(date.fromisoformat(manifest.bundle_asof), block.as_date, block.rule):
        return None
    rule_text = "on or before" if block.rule == "on_or_before" else "before"
    text = render("ASOF_NO_SNAPSHOT_A", date=block.knowledge_asof, resource="the reference bundle", rule_text=rule_text, earliest=manifest.bundle_asof)
    return Refusal("ASOF_NO_SNAPSHOT", text, ("choose_later_asof", "supply_archived_copy"))
