"""A model and index registry with MLflow-style versions and aliases (SL10 section 4.4, task 10), built offline over fixtures.

Rules taken from SL10 section 4.4: versions carry the aliases `candidate`, `current` and `deprecated`; each version has lineage to the evaluation run;
a revision is a pinned sha and never `main`; each entry has a licence row (L02B); promotion needs an accepted golden diff and a leakage record; a
rollback moves the alias; the first entry is the Genoarch calibration index. How MLflow itself names things was not read in this session (UNVERIFIED);
only SL10's wording is followed.

LICENCE flag: the licence row is read from a fixture and stays UNVERIFIED. A class of `U` (unknown) fails closed, as in `genoarch_resources`. The
registry reads no clock and holds no network client: dates are arguments, state is in memory, and `snapshot()` is the whole record. The names of the
refusal codes are this package's own. Research use only: a promoted alias means the gate's records were complete, not that the index is correct.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Literal, Optional

from genoarch_qa import LeakageRecord
from genoarch_qa.models import GoldenDiff
from genoarch_resources import LicenceClass
from pydantic import field_validator

from ._base import Ident, IsoDate, Sha40, ShortText, StrictModel
from .approval import distinct_approvers
from .constants import ALIASES, DEFAULT_ASSUMED, DEFAULT_SETTINGS, GateSettings
from .hashing import digest, with_prefix

_DATE_SHAPE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")  # the shape of `IsoDate` in _base.py: a date that fits is kept in a refusal event, any other is text
FIRST_ENTRY_NAME = "genoarch_calibration_index"  # SL10 4.4 names "the Genoarch calibration index"; this identifier is the package's own choice


class RegistryError(ValueError):
    """A refused registry action. `code` is one of the codes in `REFUSAL_CODES`; the message never echoes a value that was refused."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(f"{code}: {message}")
        self.code = code


REFUSAL_CODES = (
    "REVISION_NOT_PINNED",
    "DUPLICATE_REVISION",
    "LICENCE_UNRESOLVED",
    "UNKNOWN_MODEL",
    "UNKNOWN_VERSION",
    "NOT_CANDIDATE",
    "GOLDEN_NOT_ACCEPTED",
    "SNAPSHOT_UNAPPROVED",
    "LEAKAGE_UNSTRATIFIED",
    "LINEAGE_MISMATCH",
    "NOTHING_TO_ROLL_BACK",
    "NOT_FIRST_ENTRY",
)


class LicenceRow(StrictModel):
    """The L02B licence row of an entry, read from a fixture: a licence class of the resource register, never a reading of live terms."""

    resource_id: Ident
    licence_class: str
    note: Optional[ShortText] = None
    source: Literal["fixture"] = "fixture"
    status: Literal["UNVERIFIED"] = "UNVERIFIED"

    @field_validator("licence_class")
    @classmethod
    def _known_class(cls, value: str) -> str:
        try:
            LicenceClass(value)
        except ValueError:
            raise ValueError("licence_class is a value of genoarch_resources.LicenceClass") from None
        return value

    @property
    def platform_class(self) -> str:
        """The A10 letter of the class (A to D, or U for unresolved)."""
        return LicenceClass(self.licence_class).platform_class


class Lineage(StrictModel):
    """Where an entry came from: the evaluation run, and the leakage record that run produced."""

    evaluation_run_id: Ident
    leakage_record_id: Optional[Ident] = None


class ModelVersion(StrictModel):
    """One registered version: a pinned revision, its licence row, its lineage and the day it was registered."""

    name: Ident
    version: int
    revision_sha: Sha40
    licence: LicenceRow
    lineage: Lineage
    registered_on: IsoDate


@dataclass(frozen=True)
class GoldenAcceptance:
    """A golden diff and the people who signed off its attributed changes (D-SL10-3, DEFAULT_ASSUMED: two distinct approvers)."""

    diff: GoldenDiff
    approvers: tuple[str, ...] = ()


@dataclass(frozen=True)
class PromotionResult:
    """What a promotion did: the version now `current`, the one it replaced, and the labels the caller must carry forward."""

    name: str
    version: int
    replaced: Optional[int]
    licence_status: str
    label: str = DEFAULT_ASSUMED
    decision_id: str = "D-SL10-3"


class ModelRegistry:
    """In-memory registry. Every successful action and every refusal appends one event; `snapshot()` is the full state and `registry_digest()` hashes it."""

    def __init__(self, settings: GateSettings = DEFAULT_SETTINGS) -> None:
        self.settings = settings
        self._versions: dict[str, list[ModelVersion]] = {}
        self._aliases: dict[str, dict[str, int]] = {}
        self._history: dict[str, list[int]] = {}
        self._events: list[dict[str, Any]] = []

    # ---- internals -------------------------------------------------------------------------------------------------------------------------
    def _event(self, kind: str, name: str, on: str, **detail: Any) -> None:
        self._events.append({"seq": len(self._events) + 1, "kind": kind, "name": name, "on": on, **detail})

    def _refuse(self, code: str, name: str, on: str, message: str) -> RegistryError:
        # A refused name is caller text even when it is identifier-shaped ("JaneRoe"): the log keeps it by name only when it is already a registered name
        # (or this package's own first-entry name), and keeps the sha256 digest of any other (VER20-16, VER27-003). A date that is not YYYY-MM-DD is kept
        # as a digest too, so the first characters of a free-text date never reach the log (VER27-003).
        known = isinstance(name, str) and (name in self._versions or name == FIRST_ENTRY_NAME)
        logged = name if known else with_prefix(digest(str(name)))
        when = on if isinstance(on, str) and _DATE_SHAPE.fullmatch(on) else with_prefix(digest(str(on)))
        self._event("refusal", logged, when, code=code)
        return RegistryError(code, message)

    def _get(self, name: str, version: int, on: str) -> ModelVersion:
        if name not in self._versions:
            raise self._refuse("UNKNOWN_MODEL", name, on, "no entry has this name")
        for item in self._versions[name]:
            if item.version == version:
                return item
        raise self._refuse("UNKNOWN_VERSION", name, on, "this model has no such version")

    # ---- actions ---------------------------------------------------------------------------------------------------------------------------
    def register(self, name: str, revision_sha: str, licence: LicenceRow, lineage: Lineage, registered_on: str) -> ModelVersion:
        """Add a version and give it the `candidate` alias. A revision is a 40-character commit sha; a branch or tag name such as `main` is refused."""
        try:
            item = ModelVersion(
                name=name,
                version=len(self._versions.get(name, [])) + 1,
                revision_sha=revision_sha,
                licence=licence,
                lineage=lineage,
                registered_on=registered_on,
            )
        except ValueError:
            raise self._refuse(
                "REVISION_NOT_PINNED",
                name,
                registered_on,
                "a revision is a 40-hex commit sha, never a branch or tag name such as main; a name, date or lineage did not fit either",
            ) from None
        if any(v.revision_sha == revision_sha for v in self._versions.get(name, [])):
            raise self._refuse("DUPLICATE_REVISION", name, registered_on, "this revision is already registered under this name")
        self._versions.setdefault(name, []).append(item)
        self._aliases.setdefault(name, {})["candidate"] = item.version
        self._event(
            "register",
            name,
            registered_on,
            version=item.version,
            revision=revision_sha,
            licence_class=licence.licence_class,
            licence_status=licence.status,
            evaluation_run_id=lineage.evaluation_run_id,
        )
        return item

    def alias(self, name: str, alias: str) -> Optional[int]:
        """The version an alias points at, or None."""
        if alias not in ALIASES:
            raise ValueError("an alias is one of: " + ", ".join(ALIASES))
        return self._aliases.get(name, {}).get(alias)

    def promote(self, name: str, version: int, golden: GoldenAcceptance, leakage: LeakageRecord, promoted_on: str) -> PromotionResult:
        """Move `current` to a candidate version. Needs an accepted golden diff, a complete leakage record that the lineage names, and a licence class
        that is not unresolved. The replaced `current` becomes `deprecated` and is remembered for a rollback."""
        item = self._get(name, version, promoted_on)
        if self._aliases[name].get("candidate") != version:
            raise self._refuse("NOT_CANDIDATE", name, promoted_on, "only the version that holds the candidate alias can be promoted")
        diff = golden.diff
        if diff.changed_unattributed > 0 or diff.identical + diff.changed_attributed == 0:
            raise self._refuse("GOLDEN_NOT_ACCEPTED", name, promoted_on, "the golden diff has an unattributed change or compared no case")
        if diff.changed_attributed > 0 and len(distinct_approvers(golden.approvers)) < self.settings.min_approvers:
            raise self._refuse("SNAPSHOT_UNAPPROVED", name, promoted_on, "attributed golden changes need the approvals that the settings require")
        if leakage.guard_result.status == "LEAKAGE_UNSTRATIFIED":
            raise self._refuse("LEAKAGE_UNSTRATIFIED", name, promoted_on, "the leakage record lacks items of SL10 section 8.2")
        if item.lineage.leakage_record_id != leakage.record_id:
            raise self._refuse("LINEAGE_MISMATCH", name, promoted_on, "the lineage of this version does not name the leakage record that was supplied")
        if item.licence.platform_class == "U":
            raise self._refuse("LICENCE_UNRESOLVED", name, promoted_on, "the licence class is unresolved, which fails closed")
        previous = self._aliases[name].get("current")
        aliases = self._aliases[name]
        if previous is not None:
            aliases["deprecated"] = previous
            self._history.setdefault(name, []).append(previous)
        aliases["current"] = version
        del aliases["candidate"]
        self._event(
            "promote",
            name,
            promoted_on,
            version=version,
            replaced=previous,
            golden_identical=diff.identical,
            golden_attributed=diff.changed_attributed,
            leakage_record_id=leakage.record_id,
            leakage_status=leakage.guard_result.status,
            licence_status=item.licence.status,
        )
        return PromotionResult(name, version, previous, item.licence.status)

    def rollback(self, name: str, rolled_back_on: str) -> int:
        """Move `current` back to the version it replaced; the version rolled away from becomes `deprecated`. Returns the version now current."""
        if name not in self._versions:
            raise self._refuse("UNKNOWN_MODEL", name, rolled_back_on, "no entry has this name")
        history = self._history.get(name, [])
        current = self._aliases[name].get("current")
        if not history or current is None:
            raise self._refuse("NOTHING_TO_ROLL_BACK", name, rolled_back_on, "no earlier current version is recorded")
        restored = history.pop()
        self._aliases[name]["deprecated"] = current
        self._aliases[name]["current"] = restored
        self._event("rollback", name, rolled_back_on, restored=restored, moved_away_from=current)
        return restored

    # ---- views -----------------------------------------------------------------------------------------------------------------------------
    @property
    def events(self) -> tuple[dict[str, Any], ...]:
        """The append-only event log, oldest first."""
        return tuple(dict(e) for e in self._events)

    def versions(self, name: str) -> tuple[ModelVersion, ...]:
        """The versions of a name, oldest first."""
        return tuple(self._versions.get(name, ()))

    def snapshot(self) -> dict[str, Any]:
        """The whole state as plain JSON data: models with their versions and aliases, and the event log."""
        models = {
            name: {
                "versions": [v.model_dump(mode="json") for v in versions],
                "aliases": dict(sorted(self._aliases.get(name, {}).items())),
                "rollback_stack": list(self._history.get(name, [])),
            }
            for name, versions in sorted(self._versions.items())
        }
        return {"models": models, "events": [dict(e) for e in self._events]}

    def registry_digest(self) -> str:
        """The digest of `snapshot()`."""
        return digest(self.snapshot())


def seed_first_entry(
    registry: ModelRegistry, revision_sha: str, licence: LicenceRow, evaluation_run_id: str, registered_on: str, leakage_record_id: Optional[str] = None
) -> ModelVersion:
    """Register the Genoarch calibration index as the first entry of an empty registry (SL10 section 4.4)."""
    if registry.snapshot()["models"]:
        raise registry._refuse("NOT_FIRST_ENTRY", FIRST_ENTRY_NAME, registered_on, "the Genoarch calibration index is the first entry of the registry")
    return registry.register(
        FIRST_ENTRY_NAME, revision_sha, licence, Lineage(evaluation_run_id=evaluation_run_id, leakage_record_id=leakage_record_id), registered_on
    )


def refusal_codes_seen(events: Sequence[dict[str, Any]]) -> list[str]:
    """The refusal codes in an event log, in order."""
    return [str(e["code"]) for e in events if e["kind"] == "refusal"]
