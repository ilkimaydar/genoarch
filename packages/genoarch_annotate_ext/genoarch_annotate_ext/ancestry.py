"""S3-10: ancestry module v0 (declared weights, a RepresentationMap, an optional local inference gate), built under OD-009 option A (DEFAULT_ASSUMED).

Built from S03 sections 2, 4.2, 4.4 and 12.

* Declared ancestry is preferred (S03 section 4.4). The module turns a declaration into the `ancestry` input of S03: `{source, weights}` with `source` one
of
  self, inferred, unknown.
* The RepresentationMap is the curated table that S03 section 4.2 names for v0: a fine ancestry label to the gnomAD group or groups that stand in for it,
and a
  coverage class. Its content is NOT given by the spec, so the file in `tests/fixtures/` is SYNTHETIC and a real map is a curation task for a person. The names
  of the
  coverage classes (`direct`, `proxy`, `none`) are this package's own (UNVERIFIED). The map matters to the frequency rule: counts cannot reveal a reference
  group that
  is structurally unrepresentative of the patient (S03 section 4.2, a computed limit), so `representation_gate` withholds RARE_RESOLVED for a required
  group whose
  coverage class is not `direct`.
* Inference is off under the default (OD-009 A). With `AncestryPolicy(mode="local_inference")` (option B) a peddy-like projection is read from a fixture
shape of
  this package's own (UNVERIFIED as a model of peddy's output): it is accepted only when at least 80 percent of the loading sites are present and the top
  probability is
  at least 0.9 (S03 section 4.4, the spec's own picks); otherwise the ancestry is unknown. The result exists for one run: nothing here stores or exports
  it, and a fine
  label is never echoed in an output (S03 section 12: coarse labels only, never exported). Option C (infer and store with consent) is not built.
* No peddy or Hail is run: no model run, no download, no network.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

from genoarch_annotate.codes import RARE_RESOLVED, RUO_NOTICE, UNRESOLVED_ANCESTRY

from .decisions import AncestryPolicy

COVERAGE_CLASSES: Tuple[str, ...] = ("direct", "proxy", "none")  # UNVERIFIED names; ordered from strongest to weakest
SOURCES: Tuple[str, ...] = ("self", "inferred", "unknown")  # S03 section 2
W_MIN = 0.2  # S03 section 4.2: a patient group is required when its weight is at least this ("my pick")
_GROUP = re.compile(r"^[a-z][a-z0-9_]{1,15}$")
_LABEL = re.compile(r"^[a-z][a-z0-9_ -]{0,63}$")


class AncestryError(ValueError):
    """A declaration, a map or a projection is malformed. The message names the rule and never repeats a label."""


def _weight(value: Any, what: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0.0 <= value <= 1.0:
        raise AncestryError("%s must be a number from 0 to 1" % what)
    return float(value)


def _weights(raw: Mapping[str, Any], what: str) -> Dict[str, float]:
    if not isinstance(raw, Mapping):
        raise AncestryError("%s must be an object" % what)
    out: Dict[str, float] = {}
    for group, value in raw.items():
        if not isinstance(group, str) or not _GROUP.match(group):
            raise AncestryError("a group id in %s is not a lower-case token" % what)
        out[group] = _weight(value, what)
    return out


def _normal_label(label: str) -> str:
    return re.sub(r"[\s_-]+", " ", label.strip().lower())


@dataclass(frozen=True)
class RepresentationEntry:
    """One row of the map: a fine label, the groups that stand in for it with their weights, and the coverage class of the stand-in."""

    label: str
    group_weights: Mapping[str, float]
    coverage: str
    note: str = ""

    def __post_init__(self) -> None:
        if not isinstance(self.label, str) or not _LABEL.match(_normal_label(self.label).replace(" ", "_")):
            raise AncestryError("a map label must be a short lower-case name")
        if self.coverage not in COVERAGE_CLASSES:
            raise AncestryError("coverage must be one of: " + ", ".join(COVERAGE_CLASSES))
        _weights(self.group_weights, "group_weights")


class RepresentationMap:
    """A curated table of `RepresentationEntry`. Built from a plain dictionary; a duplicate label is refused."""

    def __init__(self, entries: Iterable[RepresentationEntry]) -> None:
        self._entries: Dict[str, RepresentationEntry] = {}
        for entry in entries:
            key = _normal_label(entry.label)
            if key in self._entries:
                raise AncestryError("a label appears twice in the map")
            self._entries[key] = entry

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any]) -> "RepresentationMap":
        if not isinstance(raw, Mapping) or raw.get("synthetic_notice") != "SYNTHETIC, not a real person":
            raise AncestryError("a RepresentationMap file must say it is SYNTHETIC (a real map is a curation task, not a fixture)")
        rows = raw.get("entries")
        if not isinstance(rows, list):
            raise AncestryError("entries must be a list")
        entries = []
        for row in rows:
            if not isinstance(row, Mapping) or not {"label", "group_weights", "coverage"} <= set(row):
                raise AncestryError("a map row needs label, group_weights and coverage")
            entries.append(RepresentationEntry(str(row["label"]), dict(row["group_weights"]), str(row["coverage"]), str(row.get("note", ""))))
        return cls(entries)

    def resolve(self, label: str) -> Optional[RepresentationEntry]:
        return self._entries.get(_normal_label(label)) if isinstance(label, str) else None

    def __len__(self) -> int:
        return len(self._entries)


@dataclass(frozen=True)
class AncestryResult:
    """What S03 needs, in coarse terms only. `coverage` maps a gnomAD group to its class; the fine labels that produced it are never kept."""

    source: str
    weights: Mapping[str, float] = field(default_factory=dict)
    coverage: Mapping[str, str] = field(default_factory=dict)
    notes: Tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if self.source not in SOURCES:
            raise AncestryError("source must be one of: " + ", ".join(SOURCES))
        _weights(self.weights, "weights")  # VER20-26: a result built by hand is held to the rules of a declaration (group token, number from 0 to 1)
        if not isinstance(self.coverage, Mapping):
            raise AncestryError("coverage must be an object")
        for group, klass in self.coverage.items():  # VER20-26: a class outside the three names would be echoed in the gate reason, so it is refused here
            if not isinstance(group, str) or not _GROUP.match(group):
                raise AncestryError("a group id in coverage is not a lower-case token")
            if not isinstance(klass, str) or klass not in COVERAGE_CLASSES:
                raise AncestryError("a coverage class must be one of: " + ", ".join(COVERAGE_CLASSES))

    def to_s03(self) -> Dict[str, Any]:
        """The `ancestry` input of S03 section 2 (the shape that `genoarch_annotate.S03Input.from_dict` reads)."""
        return {"source": self.source, "weights": {group: self.weights[group] for group in sorted(self.weights)}}

    def to_dict(self, policy: AncestryPolicy) -> Dict[str, Any]:
        """The module output: the S03 input, the coverage classes, notes and the DEFAULT_ASSUMED stamp. It says `stored: false` because nothing is
        stored."""
        return {
            "notice": RUO_NOTICE,
            "ancestry": self.to_s03(),
            "coverage": {group: self.coverage[group] for group in sorted(self.coverage)},
            "notes": list(self.notes),
            "stored": False,
            "default_assumed": [policy.stamp()],
        }


UNKNOWN = AncestryResult("unknown")


def declare_weights(weights: Mapping[str, Any]) -> AncestryResult:
    """A declaration that already names gnomAD groups: weights each from 0 to 1. Declared by the researcher, so the source is `self`."""
    clean = _weights(weights, "weights")
    return AncestryResult("self", clean) if clean else UNKNOWN


def declare_labels(labels: Mapping[str, Any], rep_map: RepresentationMap) -> AncestryResult:
    """A declaration in fine labels, mapped through the RepresentationMap. A label the map does not hold is counted, never guessed and never echoed.

    A group's weight is the sum over labels of label weight times group weight, at most 1. Its coverage class is the weakest class among the labels that
    reach it.
    No mapped label gives `unknown`.
    """
    weights: Dict[str, float] = {}
    coverage: Dict[str, str] = {}
    unmapped = 0
    for label, label_weight in labels.items():
        w = _weight(label_weight, "label weight")
        entry = rep_map.resolve(label)
        if entry is None:
            unmapped += 1
            continue
        for group, group_weight in entry.group_weights.items():
            weights[group] = min(1.0, weights.get(group, 0.0) + w * group_weight)
            old = coverage.get(group)
            coverage[group] = entry.coverage if old is None else max(old, entry.coverage, key=COVERAGE_CLASSES.index)
    notes = ("%d declared label(s) are not in the RepresentationMap and were not used" % unmapped,) if unmapped else ()
    if not weights:
        return AncestryResult("unknown", {}, {}, notes)
    return AncestryResult("self", weights, coverage, notes)


@dataclass(frozen=True)
class Projection:
    """A peddy-like result in this package's own fixture shape (UNVERIFIED as a model of peddy's output)."""

    sites_total: int
    sites_present: int
    probabilities: Mapping[str, float]

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any]) -> "Projection":
        if not isinstance(raw, Mapping) or raw.get("synthetic_notice") != "SYNTHETIC, not a real person":
            raise AncestryError("a projection fixture must carry the SYNTHETIC notice (no real person's projection is read here)")
        total, present = raw.get("sites_total"), raw.get("sites_present")
        for value in (total, present):
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise AncestryError("site counts must be non-negative integers")
        if total == 0 or present > total:  # type: ignore[operator]
            raise AncestryError("sites_present must not exceed a positive sites_total")
        return cls(int(total), int(present), _weights(raw.get("probabilities") or {}, "probabilities"))  # type: ignore[arg-type]


def infer(projection: Projection, policy: AncestryPolicy) -> AncestryResult:
    """S03 section 4.4: accepted only when the site fraction and the top probability both reach their gates; otherwise unknown, with the reason."""
    fraction = projection.sites_present / projection.sites_total
    if fraction < policy.min_site_fraction:
        return AncestryResult("unknown", notes=("inference rejected: %.0f%% of the loading sites are present, the gate is "
            "%.0f%%" % (100 * fraction, 100 * policy.min_site_fraction),))
    if not projection.probabilities:
        return AncestryResult("unknown", notes=("inference rejected: no probabilities",))
    top = max(sorted(projection.probabilities), key=lambda group: projection.probabilities[group])
    if projection.probabilities[top] < policy.min_top_probability:
        return AncestryResult("unknown", notes=("inference rejected: the top probability %.2f is below the gate "
            "%.2f" % (projection.probabilities[top], policy.min_top_probability),))
    return AncestryResult("inferred", dict(projection.probabilities), notes=("inferred in this run only; not stored, not exported",))


def resolve_ancestry(
    *,
    policy: Optional[AncestryPolicy] = None,
    declared_weights: Optional[Mapping[str, Any]] = None,
    declared_labels: Optional[Mapping[str, Any]] = None,
    rep_map: Optional[RepresentationMap] = None,
    projection: Optional[Projection] = None,
) -> AncestryResult:
    """Declared ancestry first (weights, then labels through the map); then inference only when the policy allows it; otherwise unknown."""
    policy = policy or AncestryPolicy()
    notes: List[str] = []
    if declared_weights:
        result = declare_weights(declared_weights)
        if result.source != "unknown":
            return _with_note(result, "a projection was not used: declared ancestry is preferred") if projection is not None else result
    if declared_labels:
        if rep_map is None:
            raise AncestryError("declared labels need a RepresentationMap")
        result = declare_labels(declared_labels, rep_map)
        if result.source != "unknown":
            return _with_note(result, "a projection was not used: declared ancestry is preferred") if projection is not None else result
        notes.extend(result.notes)
    if projection is not None:
        if policy.mode == "local_inference":
            result = infer(projection, policy)
            return AncestryResult(result.source, result.weights, result.coverage, tuple(notes) + result.notes)
        notes.append("a projection was supplied but inference is off (OD-009 option A: declared ancestry only)")
    return AncestryResult("unknown", notes=tuple(notes))


def _with_note(result: AncestryResult, note: str) -> AncestryResult:
    return AncestryResult(result.source, result.weights, result.coverage, result.notes + (note,))


def representation_gate(state: str, result: AncestryResult, w_min: float = W_MIN) -> Tuple[str, Optional[str]]:
    """Withhold rarity where the reference is structurally unrepresentative of the patient (S03 section 4.2, v0 relies on the map).

    RARE_RESOLVED becomes UNRESOLVED_ANCESTRY when a required group (weight at least `w_min`) has a coverage class other than `direct`. Any other state,
    and a result
    with no coverage information, passes unchanged. Returns the state and the reason (None when nothing changed). The gate can only lower a verdict, never
    raise one.
    """
    if state != RARE_RESOLVED:
        return state, None
    weak = sorted(group for group, weight in result.weights.items() if weight >= w_min and result.coverage.get(group, "direct") != "direct")
    if weak:
        return UNRESOLVED_ANCESTRY, "required group %s has coverage class %s in the RepresentationMap" % (weak[0], result.coverage[weak[0]])
    return state, None


def required_groups(result: AncestryResult, w_min: float = W_MIN) -> Sequence[str]:
    """The patient's groups that the frequency rule requires (weight at least `w_min`); empty when ancestry is unknown (then S03 requires its six default
    groups)."""
    return sorted(group for group, weight in result.weights.items() if weight >= w_min) if result.source != "unknown" else []
