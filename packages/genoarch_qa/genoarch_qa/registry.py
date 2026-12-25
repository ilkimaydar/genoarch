"""The criterion registry (SL10 backlog task 1): the acceptance criteria of S01 to S15 as the stage specs state them.

The data file `data/criteria.json` is built by `tools/build_registry.py`, which cuts every `threshold_ref.text` out of the spec by literal markers.
`registry_sync` repeats the check against a spec directory, so a spec that changes after the registry was built shows up as a missing quote or
a changed hash instead of a silent difference (SL10 section 8.1: the registry reads the specs, which win).
"""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Annotated, Literal, Optional

from pydantic import Field, StrictBool, StringConstraints, model_validator
from pydantic_core import PydanticCustomError

from ._base import Ident, IsoDate, Sha256Full, ShortText, StrictModel, Text
from .models import ClassName, ThresholdRef
from .rules import GATING_CLASSES

REG_RULES: dict[str, str] = {
    "REG-01": "a blocker, fail_closed or blocked_allowed row has a threshold status of SET or UNSET; only a report_only row may be NOT_APPLICABLE",
    "REG-02": "a row whose threshold status is UNSET says why the threshold is open (threshold_basis)",
    "REG-03": "criterion ids are distinct within the registry",
    "REG-04": "a row with no acceptance test (test_exists false) has an UNSET threshold",
    "REG-05": "every spec named by a threshold_ref appears in the registry's sources",
}


def _fail(rule_id: str) -> PydanticCustomError:
    return PydanticCustomError(rule_id, REG_RULES[rule_id])


class Criterion(StrictModel):
    """One acceptance criterion: where it comes from, its class, its release target and whether its threshold is set."""

    criterion_id: Ident
    stage: Annotated[str, StringConstraints(pattern=r"^[A-Za-z][A-Za-z0-9]{1,7}$")]
    target: Literal["R1", "R2"]
    class_: ClassName = Field(alias="class")
    alpha: Optional[Annotated[float, Field(gt=0.0, lt=1.0, allow_inf_nan=False)]] = None
    threshold_ref: ThresholdRef
    threshold_status: Literal["SET", "UNSET", "NOT_APPLICABLE"]
    threshold_basis: Optional[ShortText] = None
    id_source: Literal["spec", "derived"]
    test_exists: StrictBool
    class_basis: ShortText

    @model_validator(mode="after")
    def _rules(self) -> "Criterion":
        if self.class_ in GATING_CLASSES and self.threshold_status == "NOT_APPLICABLE":
            raise _fail("REG-01")
        if self.threshold_status == "UNSET" and not self.threshold_basis:
            raise _fail("REG-02")
        if not self.test_exists and self.threshold_status != "UNSET":
            raise _fail("REG-04")
        return self


class SourceInfo(StrictModel):
    """The spec file a registry was built from and its SHA-256 at that time."""

    file: ShortText
    sha256: Sha256Full


class RegistryFile(StrictModel):
    """The registry data file."""

    registry_version: ShortText
    read_on: IsoDate
    note: Text
    sources: dict[str, SourceInfo]
    criteria: list[Criterion] = Field(min_length=1, max_length=1000)

    @model_validator(mode="after")
    def _file_rules(self) -> "RegistryFile":
        ids = [c.criterion_id for c in self.criteria]
        if len(set(ids)) != len(ids):
            raise _fail("REG-03")
        if any(c.threshold_ref.spec not in self.sources for c in self.criteria):
            raise _fail("REG-05")
        return self

    def by_id(self) -> dict[str, Criterion]:
        """Criteria keyed by id."""
        return {c.criterion_id: c for c in self.criteria}


DATA_FILE = Path(__file__).resolve().parent / "data" / "criteria.json"


def load_registry(path: Optional[Path] = None) -> RegistryFile:
    """Read and validate the registry data file (the packaged one by default)."""
    return RegistryFile.model_validate(json.loads(Path(path or DATA_FILE).read_text(encoding="utf-8")))


def criteria_for(registry: RegistryFile, target: str) -> list[Criterion]:
    """The criteria a release target needs, in registry order. R2 includes everything R1 needs (SL10 section 8.1: SL10 adds to both)."""
    if target not in ("R1", "R2"):
        raise ValueError("target is R1 or R2")
    return [c for c in registry.criteria if target == "R2" or c.target == "R1"]


@dataclass(frozen=True)
class SyncReport:
    """What `registry_sync` found against a spec directory."""

    missing_files: list[str] = field(default_factory=list)
    missing_quotes: list[str] = field(default_factory=list)
    changed_specs: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        """True when every spec file exists and every quote is still in its section (a changed hash alone does not fail)."""
        return not self.missing_files and not self.missing_quotes


def _section_text(text: str, number: str) -> str:
    match = re.search(rf"^## {re.escape(number)}\. .*?$", text, re.M)
    if match is None:
        return ""
    following = re.search(r"^## \d+\. ", text[match.end():], re.M)
    return text[match.start(): match.end() + (following.start() if following else len(text))]


def registry_sync(registry: RegistryFile, stages_dir: Path) -> SyncReport:
    """Check each criterion's quote against the spec file: the quote must lie verbatim in the numbered section the reference names."""
    stages_dir = Path(stages_dir)
    missing_files: list[str] = []
    changed: list[str] = []
    texts: dict[str, str] = {}
    for spec, info in sorted(registry.sources.items()):
        path = stages_dir / info.file
        if not path.is_file():
            missing_files.append(spec)
            continue
        raw = path.read_bytes()
        texts[spec] = raw.decode("utf-8")
        if hashlib.sha256(raw).hexdigest() != info.sha256.removeprefix("sha256:"):
            changed.append(spec)
    missing_quotes = [
        c.criterion_id for c in registry.criteria
        if c.threshold_ref.spec in texts
        and c.threshold_ref.text not in _section_text(texts[c.threshold_ref.spec], c.threshold_ref.section.split(".")[0])
    ]
    return SyncReport(missing_files=missing_files, missing_quotes=missing_quotes, changed_specs=changed)


def threshold_changes(old: RegistryFile, new: RegistryFile) -> list[str]:
    """Ids whose gating content differs between two registries: a different class, target, alpha, threshold text or status, or an added or removed row.

    SL10 section 7: a threshold edited in the same change as the code under test makes the gate refuse (see `engine.gate_refusals`).
    """
    before, after = old.by_id(), new.by_id()
    changed: list[str] = []
    for cid in sorted(set(before) | set(after)):
        a, b = before.get(cid), after.get(cid)
        if a is None or b is None:
            changed.append(cid)
            continue
        key = lambda c: (c.class_, c.target, c.alpha, c.threshold_ref.text, c.threshold_status, c.test_exists)  # noqa: E731
        if key(a) != key(b):
            changed.append(cid)
    return changed
