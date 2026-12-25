"""The step's input contract (S20 §2 `S20Input`) and the small local model of S02's report that S20 reads (integration shim: S02 has no package yet).

`S20Input.from_dict` is strict: unknown keys, a wrong build, an unknown file kind, a malformed posterior, an identifier-shaped `case_id` or a user-evidence
item without a
citation raise `InputError`, whose message names the field and never repeats the value. File contents are not part of the input record (S20 §2: "memory
only"): they are passed
to `analyse` by name.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Optional

from genoarch_schema import identifier_shape

from .constants import BUILDS, FILE_KINDS, OVERLAP_MIN, RULESET, SEX_VALUES, USER_RANGE

_CASE_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{1,63}$")
_DATE = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")
_HPO = re.compile(r"^HP:[0-9]{7}$")
_EVENT = re.compile(r"^sv-(?:[0-9]{1,2}|X|Y|MT)-[0-9]+-[0-9]+-[A-Z]{3}$")
_SYMBOL = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,31}$")
TOP_KEYS = {
    "case_id",
    "as_of",
    "build",
    "files",
    "sex",
    "pedigree",
    "phenotype",
    "gene_posteriors",
    "small_variant_models",
    "user_evidence",
    "params",
    "caller_names",
    "decisions",
}
PARAM_KEYS = {"pass_only", "overlap_min", "ruleset"}


class InputError(ValueError):
    """The input is not valid; the message names a field, never a value."""


@dataclass(frozen=True)
class S02Sex:
    """The part of S02's report that S20 reads: `sex:{declared, inferred, state}` (S02 §2 and S20 ex). State words other than `consistent` are UNVERIFIED."""

    declared: Optional[str]
    inferred: Optional[str]
    state: str

    def resolved(self) -> Optional[str]:
        """`M` or `F` when the state is `consistent` and a value is given, else None (S20 §5: sex unresolved for X and Y events means no class)."""
        if self.state != "consistent":
            return None
        for value in (self.declared, self.inferred):
            if value in SEX_VALUES:
                return value
        return None


@dataclass(frozen=True)
class S20Input:
    """A validated input record."""

    case_id: str
    build: str
    files: tuple[tuple[str, str], ...]  # (kind, name)
    sex: S02Sex
    as_of: Optional[str] = None
    pedigree: dict[str, str] = field(default_factory=dict)
    phenotype: tuple[str, ...] = ()
    gene_posteriors: dict[str, float] = field(default_factory=dict)
    small_variant_models: dict[str, list[dict[str, Any]]] = field(default_factory=dict)
    user_evidence: tuple[dict[str, Any], ...] = ()
    pass_only: bool = True
    overlap_min: float = OVERLAP_MIN
    ruleset: str = RULESET
    caller_names: dict[str, str] = field(default_factory=dict)
    decisions: dict[str, str] = field(default_factory=dict)

    def __post_init__(self) -> None:
        """A record built directly must carry an `S02Sex` (VER11-026); `from_dict` reads a missing or null sex as unresolved and always builds one."""
        if not isinstance(self.sex, S02Sex):
            raise InputError("sex must be an S02Sex record")

    @classmethod
    def from_dict(cls, raw: Any) -> "S20Input":
        """Validate a plain dictionary (parsed JSON) and return the record; raises `InputError`."""
        if not isinstance(raw, dict):
            raise InputError("the input must be an object")
        unknown = sorted(set(raw) - TOP_KEYS)
        if unknown:
            raise InputError(f"unknown field: {unknown[0]}")
        case_id = raw.get("case_id")
        if not isinstance(case_id, str) or not _CASE_ID.match(case_id) or identifier_shape(case_id):
            raise InputError("case_id is missing or not a plain case label")
        if raw.get("build") not in BUILDS:
            raise InputError("build must be GRCh38 or GRCh37")
        as_of = raw.get("as_of")
        if as_of is not None and not (isinstance(as_of, str) and _DATE.match(as_of)):
            raise InputError("as_of must be a date YYYY-MM-DD")
        files = raw.get("files")
        if not isinstance(files, list) or not files:
            raise InputError("files must be a non-empty list")
        pairs = []
        for item in files:
            if not (isinstance(item, dict) and set(item) == {"kind", "name"} and item["kind"] in FILE_KINDS and isinstance(item["name"], str) and item["name"]):
                raise InputError("each file needs a kind from the contract list and a name")
            pairs.append((item["kind"], item["name"]))
        if len({name for _, name in pairs}) != len(pairs):
            raise InputError("file names must be distinct")
        sex_raw = raw.get("sex") or {}
        if not isinstance(sex_raw, dict) or set(sex_raw) - {"declared", "inferred", "state"}:
            raise InputError("sex must be an object with declared, inferred and state")
        sex = S02Sex(sex_raw.get("declared"), sex_raw.get("inferred"), str(sex_raw.get("state", "unresolved")))
        pedigree = raw.get("pedigree") or {}
        if not isinstance(pedigree, dict) or set(pedigree) - {"proband", "father", "mother"} or not all(isinstance(v, str) and v for v in pedigree.values()):
            raise InputError("pedigree must map proband, father and mother to sample column names")
        phenotype = raw.get("phenotype") or []
        if not isinstance(phenotype, list) or not all(isinstance(t, str) and _HPO.match(t) for t in phenotype):
            raise InputError("phenotype must be a list of HPO ids")
        posteriors = raw.get("gene_posteriors") or {}
        if not isinstance(posteriors, dict) or not all(
            isinstance(k, str) and _SYMBOL.match(k) and isinstance(v, (int, float)) and not isinstance(v, bool) and 0 < v < 1 for k, v in posteriors.items()
        ):
            raise InputError("gene_posteriors must map gene symbols to numbers strictly between 0 and 1")
        models = raw.get("small_variant_models") or {}
        if not isinstance(models, dict) or not all(isinstance(v, list) for v in models.values()):
            raise InputError("small_variant_models must map model names to lists")
        evidence = tuple(_user_item(item) for item in (raw.get("user_evidence") or []))
        params = raw.get("params") or {}
        if not isinstance(params, dict) or set(params) - PARAM_KEYS:
            raise InputError("params holds an unknown key")
        overlap = params.get("overlap_min", OVERLAP_MIN)
        if isinstance(overlap, bool) or not isinstance(overlap, (int, float)) or not 0 < overlap <= 1:
            raise InputError("params.overlap_min must be a number above 0 and at most 1")
        if params.get("ruleset", RULESET) != RULESET:
            raise InputError("params.ruleset must be clingen_cnv2020")
        pass_only = params.get("pass_only", True)
        if not isinstance(pass_only, bool):
            raise InputError("params.pass_only must be true or false")
        names = raw.get("caller_names") or {}
        decisions = raw.get("decisions") or {}
        for label, table in (("caller_names", names), ("decisions", decisions)):
            if not isinstance(table, dict) or not all(isinstance(k, str) and isinstance(v, str) and v for k, v in table.items()):
                raise InputError(f"{label} must map strings to non-empty strings")
        return cls(
            case_id,
            raw["build"],
            tuple(pairs),
            sex,
            as_of,
            dict(pedigree),
            tuple(phenotype),
            {k: float(v) for k, v in posteriors.items()},
            {k: list(v) for k, v in models.items()},
            evidence,
            pass_only,
            float(overlap),
            RULESET,
            dict(names),
            dict(decisions),
        )


def _user_item(item: Any) -> dict[str, Any]:
    """One human-entered evidence item: an event id, a code from the table, whole hundredths of a point and a citation (S20 §4.3)."""
    if not (isinstance(item, dict) and set(item) == {"event", "code", "points", "citation"}):
        raise InputError("user_evidence items need event, code, points and citation")
    if not (isinstance(item["event"], str) and _EVENT.match(item["event"])):
        raise InputError("user_evidence event is not an event id")
    if item["code"] not in USER_RANGE:
        raise InputError("user_evidence code is not an allowed code")
    if isinstance(item["points"], bool) or not isinstance(item["points"], int):
        raise InputError("user_evidence points must be an integer number of hundredths")
    citation = item["citation"]
    if not isinstance(citation, str) or not citation.strip() or len(citation) > 300 or identifier_shape(citation, digit_runs=False, phone=False):
        raise InputError("user_evidence needs a citation text of up to 300 characters")
    return {"event": item["event"], "code": item["code"], "points": item["points"], "citation": citation}
