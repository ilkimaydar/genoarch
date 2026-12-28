"""CaseSpec v1 to v2 upgrade rule (SF4 task 2, section 4.3; owner decision D-SF4-1, built under the recommended default A).

`genoarch_schema.CaseSpec` already is the v2 shape (sorted unique lists, variant keys with calls, a pseudonymous pedigree, a hash that ignores order); its
README says no `from_v1` exists. This module adds the rule: an A10 CaseSpec 1.0 mapping (HGVS substitution strings, one inheritance word, no genotypes)
becomes a v2 `CaseSpec`, or an abstention. It follows `from_v1` of the SF4 draft outline and refuses what the outline refuses: a variant string without a
build cannot be keyed, and a string that does not match the v1 pattern is not guessed. The v1 digest is returned so a v1 hash stays traceable (SF4 section
4.4 stability promise 2).
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Optional

from genoarch_interop import normalise_variant
from genoarch_schema import CaseSpec
from pydantic import ValidationError

from .common import abstention, digest
from .settings import DEFAULT_SETTINGS, OptionNotBuilt, Settings

# The A10 v1 HgvsG pattern with capture groups (`genoarch_interop.A10_HGVS_G_PATTERN` is the same pattern without groups; a test compares the two).
V1_VARIANT = re.compile(r"^(chr)?([\dXYM]+):g\.(\d+)([ACGT]+)>([ACGT]+)$")
V1_FIELDS = (
    "schema_version",
    "present_phenotypes",
    "absent_phenotypes",
    "variants",
    "assembly",
    "inheritance",
    "sex",
    "onset_hpo",
    "requested_stages",
    "engine_mode",
    "universe",
)
UPGRADE_CODES = {
    "E_V1_NOT_MAPPING": "the v1 spec must be a mapping",
    "E_V1_VERSION": "only schema_version 1.0 is upgraded",
    "E_V1_UNKNOWN_FIELD": "the v1 spec has a field that v1 does not define",
    "E_V1_VARIANT_PATTERN": "a variant string does not match the v1 pattern and is not guessed",
    "E_V1_ASSEMBLY_MISSING": "variants without a build cannot be keyed",
    "E_V1_VARIANT_KEY": "a variant could not be turned into a key",
    "E_V1_VALUE": "the upgraded spec breaks a v2 rule",
    "E_OPTION_NOT_BUILT": "the owner decision names an option that is not built",
}


@dataclass(frozen=True)
class UpgradeResult:
    """A v2 `CaseSpec` (or None with an abstention), the notes on what changed, the v1 digest and the decision labels."""

    case: Optional[CaseSpec]
    abstention: Optional[dict[str, Any]]
    notes: tuple[str, ...]
    v1_digest: Optional[str]
    default_assumed: tuple[dict[str, str], ...]

    def to_dict(self) -> dict[str, Any]:
        """JSON-like form; the case appears as its question view plus its hash."""
        return {
            "case": None if self.case is None else self.case.model_dump(mode="json"),
            "spec_hash": None if self.case is None else self.case.spec_hash(),
            "abstention": self.abstention,
            "notes": list(self.notes),
            "v1_digest": self.v1_digest,
            "default_assumed": list(self.default_assumed),
        }


def _refuse(code: str, labels: list[dict[str, str]], v1_digest: Optional[str] = None, notes: tuple[str, ...] = ()) -> UpgradeResult:
    next_action = "supply_assembly" if code == "E_V1_ASSEMBLY_MISSING" else "correct_v1_spec"
    return UpgradeResult(None, abstention(code, "input_out_of_domain", UPGRADE_CODES[code], next_action), notes, v1_digest, tuple(labels))


def upgrade_v1(v1: Any, *, case_id: str, created_year: int, settings: Settings = DEFAULT_SETTINGS) -> UpgradeResult:
    """Upgrade an A10 CaseSpec 1.0 mapping to a v2 `CaseSpec`. Deterministic; the same v1 content in any list order gives the same `spec_hash`.

    Only decision D-SF4-1 option A is built; B and C return an abstention with code `E_OPTION_NOT_BUILT`.
    """
    labels = settings.label("D-SF4-1")
    try:
        settings.require("D-SF4-1")
    except OptionNotBuilt:
        return _refuse("E_OPTION_NOT_BUILT", labels)
    if not isinstance(v1, Mapping):
        return _refuse("E_V1_NOT_MAPPING", labels)
    try:
        v1_digest: Optional[str] = digest(dict(v1))
    except (TypeError, ValueError):
        v1_digest = None
    if v1.get("schema_version") != "1.0":
        return _refuse("E_V1_VERSION", labels, v1_digest)
    if any(name not in V1_FIELDS for name in v1):
        return _refuse("E_V1_UNKNOWN_FIELD", labels, v1_digest)
    assembly = v1.get("assembly")
    strings = list(v1.get("variants") or [])
    notes: list[str] = []
    entries: list[dict[str, Any]] = []
    if strings and assembly is None:
        return _refuse("E_V1_ASSEMBLY_MISSING", labels, v1_digest)
    for text in strings:
        match = V1_VARIANT.match(text) if isinstance(text, str) else None
        if match is None:
            return _refuse("E_V1_VARIANT_PATTERN", labels, v1_digest)
        contig = "MT" if match.group(2) == "M" else match.group(2)
        ref, alt = match.group(4), match.group(5)
        result = normalise_variant(contig, int(match.group(3)), ref, alt, build=assembly)
        if not result.ok or result.key is None:
            return _refuse("E_V1_VARIANT_KEY", labels, v1_digest)
        if len(ref) > 1 and len(alt) > 1:
            notes.append("multi_base_substitution_kept_as_key")
        entries.append({"key": result.key, "calls": {"P": "nocall"}})
    terms = [{"hpo_id": t, "status": "present"} for t in v1.get("present_phenotypes") or []]
    terms += [{"hpo_id": t, "status": "excluded"} for t in v1.get("absent_phenotypes") or []]
    data: dict[str, Any] = {
        "case_id": case_id,
        "created_year": created_year,
        "phenotype_terms": terms,
        "variants": entries,
        "assembly": assembly,
        "inheritance_models": [v1.get("inheritance", "unknown")],
        "sex": v1.get("sex", "unknown"),
        "onset_hpo": v1.get("onset_hpo"),
        "requested_stages": v1.get("requested_stages") or [],
    }
    for name in ("engine_mode", "universe"):
        if name in v1:
            data[name] = v1[name]
    try:
        case = CaseSpec.model_validate(data)
    except ValidationError:
        return _refuse("E_V1_VALUE", labels, v1_digest, tuple(sorted(set(notes))))
    return UpgradeResult(case, None, tuple(sorted(set(notes))), v1_digest, tuple(labels))


__all__ = ["UPGRADE_CODES", "V1_FIELDS", "V1_VARIANT", "UpgradeResult", "upgrade_v1"]
