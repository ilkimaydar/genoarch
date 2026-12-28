"""The register: every resource row, with selection, licence-conflict and owner-action queries.

A ``Register`` is read-only once built. Build one from files with ``Register.from_files`` (strict by default: any invalid row
raises one ``RegisterValidationError`` listing all problems) or from ``Resource`` objects with ``Register.from_resources``.
"""

from collections import Counter
from datetime import date
from pathlib import Path
from types import MappingProxyType
from typing import Dict, Iterable, Iterator, List, Mapping, Optional, Sequence, Tuple, Union

from .asof import ON_OR_BEFORE, check_rule, pick_per_series
from .conflicts import field_conflicts, natural_key, rule_conflicts, sort_conflicts, unregistered
from .enums import CommercialUse, Cost, IntendedUse, Kind, LicenceClass, OwnerActionKind, Status
from .errors import DuplicateResourceError, RegisterValidationError, UnknownResourceError, ValidationIssue
from .l02_map import load_overrides
from .loaders import SourceInfo, load_file
from .models import Conflict, OwnerAction, Resource
from .rules import Rule, load_rules, rule_problems

PathLike = Union[str, Path]

_DECIDE_REASON = (
    "Access or terms need a person's decision or agreement before this is used (licence class {cls}, commercial use {cu}). "
    "This package lists the step; it never accepts terms, applies for access or contacts anyone."
)
_READ_REASON = (
    "The terms were not read from the provider's own page and the licence class is unresolved. A person reads them and records "
    "class, date and evidence (SF5 section 4.2)."
)


class Register:
    """An immutable collection of ``Resource`` rows keyed by id."""

    def __init__(
        self,
        resources: Iterable[Resource],
        *,
        sources: Sequence[SourceInfo] = (),
        rules: Sequence[Rule] = (),
        issues: Sequence[ValidationIssue] = (),
    ) -> None:
        index: Dict[str, Resource] = {}
        for resource in resources:
            if resource.id in index:
                raise DuplicateResourceError(f"resource id {resource.id} appears twice")
            index[resource.id] = resource
        ordered = sorted(index.values(), key=lambda r: natural_key(r.id))
        self._index: Dict[str, Resource] = {r.id: r for r in ordered}
        self._resources: Tuple[Resource, ...] = tuple(ordered)
        self._sources: Tuple[SourceInfo, ...] = tuple(sources)
        self._rules: Tuple[Rule, ...] = tuple(rules)
        self._issues: Tuple[ValidationIssue, ...] = tuple(issues)

    # construction

    @classmethod
    def from_resources(cls, resources: Iterable[Resource], *, rules: Sequence[Rule] = ()) -> "Register":
        """Build a register from already validated rows."""
        return cls(resources, rules=rules)

    @classmethod
    def from_files(
        cls,
        paths: Sequence[PathLike],
        *,
        strict: bool = True,
        rules_path: Optional[PathLike] = None,
        overrides_path: Optional[PathLike] = None,
    ) -> "Register":
        """Load register files (L02A, L02B or dataset-register layout) and the curated rules.

        With ``strict`` any error raises ``RegisterValidationError`` carrying every problem. With ``strict=False`` invalid rows are
        left out, invalid cells take their fail-closed value, and the problems stay available as ``Register.issues``.
        """
        overrides, override_issues = load_overrides(Path(overrides_path) if overrides_path else None)
        rules, rule_load_issues = load_rules(Path(rules_path) if rules_path else None)
        issues: List[ValidationIssue] = []
        resources: List[Resource] = []
        sources: List[SourceInfo] = []
        first_seen: Dict[str, Tuple[str, int]] = {}
        uses_overrides = False
        for path in paths:
            result = load_file(Path(path), overrides=overrides)
            issues.extend(result.issues)
            if result.source is None:
                continue
            sources.append(result.source)
            uses_overrides = uses_overrides or result.source.dialect != "register"
            for resource in result.resources:
                if resource.id in first_seen:
                    where = first_seen[resource.id]
                    issues.append(
                        ValidationIssue(result.source.file, resource.source_row or 1, "id", f"{resource.id} is already defined in {where[0]} row {where[1]}")
                    )
                    continue
                first_seen[resource.id] = (result.source.file, resource.source_row or 1)
                resources.append(resource)
        if uses_overrides:
            issues.extend(override_issues)
        issues.extend(rule_load_issues)
        issues.extend(rule_problems(rules, {r.id: r for r in resources}))
        if strict and any(i.severity == "error" for i in issues):
            raise RegisterValidationError(issues)
        return cls(resources, sources=sources, rules=rules, issues=issues)

    # access

    @property
    def by_id(self) -> Mapping[str, Resource]:
        """Read-only mapping from resource id to row."""
        return MappingProxyType(self._index)

    @property
    def resources(self) -> Tuple[Resource, ...]:
        """All rows in natural id order."""
        return self._resources

    @property
    def sources(self) -> Tuple[SourceInfo, ...]:
        """The files the rows were loaded from."""
        return self._sources

    @property
    def rules(self) -> Tuple[Rule, ...]:
        """Curated rules whose source row is in this register (the active ones)."""
        return tuple(rule for rule in self._rules if rule.source_row in self._index)

    @property
    def inactive_rules(self) -> Tuple[Rule, ...]:
        """Curated rules whose source row is not in this register; they never fire."""
        return tuple(rule for rule in self._rules if rule.source_row not in self._index)

    @property
    def issues(self) -> Tuple[ValidationIssue, ...]:
        """Problems and warnings found while loading (empty for a register built from objects)."""
        return self._issues

    def __len__(self) -> int:
        return len(self._resources)

    def __iter__(self) -> Iterator[Resource]:
        return iter(self._resources)

    def __contains__(self, resource_id: object) -> bool:
        return resource_id in self._index

    def get(self, resource_id: str) -> Optional[Resource]:
        """The row for ``resource_id`` or None."""
        return self._index.get(resource_id)

    def require(self, resource_id: str) -> Resource:
        """The row for ``resource_id``; raises ``UnknownResourceError`` when there is none."""
        found = self._index.get(resource_id)
        if found is None:
            raise UnknownResourceError(f"{resource_id} is not in the register")
        return found

    def releases(self, series: str) -> List[Resource]:
        """Rows of one series, oldest first; rows without a release date come last."""
        rows = [r for r in self._resources if r.series_key == series]
        return sorted(rows, key=lambda r: (r.release_date is None, r.release_date or date.min, natural_key(r.id)))

    # queries

    def select(
        self,
        *,
        asof: Optional[date] = None,
        asof_rule: str = ON_OR_BEFORE,
        max_cost: Optional[Cost] = None,
        commercial: Optional[bool] = None,
        kind: Optional[Kind] = None,
        licence_classes: Optional[Iterable[LicenceClass]] = None,
        status: Optional[Iterable[Status]] = None,
        include_unverified: bool = False,
        series: Optional[str] = None,
    ) -> List[Resource]:
        """Rows that pass every given filter, in natural id order.

        * ``asof``: first, each series is reduced to its newest release dated on or before (or strictly before) that day; series with
          no such release drop out and rows without a release date are withheld. The reduction happens before the filters below, so a
          newer row that fails a filter is never silently replaced by an older one.
        * ``max_cost``: keep rows whose cost is known and not above the ceiling (FREE < FREE_REGISTRATION < FREE_ACADEMIC < PAID).
          A row with an UNKNOWN cost never passes.
        * ``commercial=True``: keep rows whose commercial use is YES. ``None`` or ``False`` applies no filter.
        * ``status``: keep these statuses. Without it, CANDIDATE and REJECTED rows are left out (fail closed) unless
          ``include_unverified=True``, which adds CANDIDATE rows back.
        """
        rows: Sequence[Resource] = self._resources
        if series is not None:
            rows = [r for r in rows if r.series_key == series]
        if asof is not None:
            check_rule(asof_rule)
            rows = [pick.resource for pick in pick_per_series(rows, asof, asof_rule)]
        if status is not None:
            wanted = set(status)
            rows = [r for r in rows if r.status in wanted]
        else:
            excluded = {Status.REJECTED} if include_unverified else {Status.REJECTED, Status.CANDIDATE}
            rows = [r for r in rows if r.status not in excluded]
        if max_cost is not None:
            rows = [r for r in rows if r.cost.within(max_cost)]
        if commercial:
            rows = [r for r in rows if r.commercial_use is CommercialUse.YES]
        if kind is not None:
            rows = [r for r in rows if r.kind is kind]
        if licence_classes is not None:
            classes = set(licence_classes)
            rows = [r for r in rows if r.licence_class in classes]
        return sorted(rows, key=lambda r: natural_key(r.id))

    def licence_conflicts(self, stage_resources: Iterable[str], intended_use: Union[IntendedUse, str]) -> List[Conflict]:
        """Everything that stands between a stage that lists ``stage_resources`` and the ``intended_use``.

        An empty list means no check found a problem, not that the use is legal. Ids without a register row give a BLOCK.
        The result is ordered worst first, then by resource id, then by rule id.
        """
        if isinstance(stage_resources, str):
            raise TypeError("stage_resources must be a list of resource ids, not one string")
        use = intended_use if isinstance(intended_use, IntendedUse) else IntendedUse.parse(str(intended_use))
        found: List[Conflict] = []
        seen = set()
        for rid in stage_resources:
            if rid in seen:
                continue
            seen.add(rid)
            resource = self._index.get(rid)
            if resource is None:
                found.append(unregistered(rid, use))
                continue
            found.extend(field_conflicts(resource, use))
            found.extend(rule_conflicts(resource, use, self._rules))
        return sort_conflicts(found)

    def owner_actions(self) -> List[OwnerAction]:
        """Rows that wait for a person, in id order. Data only: nothing here accepts terms, applies for access or contacts anyone.

        Rows with status RESTRICTED_OWNER_ACTION need a decision or an agreement. CANDIDATE rows with an unresolved licence class need
        their terms read and recorded.
        """
        actions: List[OwnerAction] = []
        for row in self._resources:
            if row.status is Status.RESTRICTED_OWNER_ACTION:
                kind = OwnerActionKind.DECIDE_OR_AGREE
                reason = _DECIDE_REASON.format(cls=row.licence_class, cu=row.commercial_use)
            elif row.status is Status.CANDIDATE and row.licence_class is LicenceClass.UNKNOWN:
                kind = OwnerActionKind.READ_AND_RECORD_TERMS
                reason = _READ_REASON
            else:
                continue
            actions.append(
                OwnerAction(
                    resource_id=row.id,
                    name=row.name,
                    kind=kind,
                    reason=reason,
                    licence_class=row.licence_class,
                    landing_url=row.landing_url,
                    evidence_url=row.evidence_url,
                    note=row.evidence_note,
                )
            )
        return actions

    # summaries

    def counts_by_licence_class(self) -> Dict[str, int]:
        """Rows per licence class, every class listed (zero included) in declaration order."""
        counted = Counter(r.licence_class for r in self._resources)
        return {str(member): counted.get(member, 0) for member in LicenceClass}

    def counts_by_status(self) -> Dict[str, int]:
        """Rows per status, every status listed."""
        counted = Counter(r.status for r in self._resources)
        return {str(member): counted.get(member, 0) for member in Status}

    def counts_by_kind(self) -> Dict[str, int]:
        """Rows per kind, every kind listed."""
        counted = Counter(r.kind for r in self._resources)
        return {str(member): counted.get(member, 0) for member in Kind}
