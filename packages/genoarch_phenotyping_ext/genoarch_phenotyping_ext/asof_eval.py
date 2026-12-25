"""S01-15: the as-of evaluation harness (S01 section 8, A6; section 6).

For each case the harness picks the newest HPO release published on or before the case's own date (the same on-or-before rule as genoarch_resources),
runs that release's runner and the latest release's runner on the case, and tabulates top-1, gene top-10, the share that proceeds and the share of
proceeded cases whose conformal set holds the gold disease, for all cases and for the overlap-absent subset, beside the latest-release numbers. The
overlap-absent subset holds the cases whose own disease-gene link is not yet in the as-of release (UDL-00209 defines such a subset; the probe that decides
it is handed in, because it needs the release's annotation rows).

The runners (one per release) and the overlap probe are injected: building a per-release index is S01-02 and calibrating a gate is S01-13, neither
of them here. Nothing is measured on real data by this module; it only counts what the runners return.

Owner flag "publish numbers" (S01-15, decision D38) is built under the recommended default (a): only numbers from the as-of condition on the
overlap-absent subset are marked publishable. The choice is `PublishPolicy`; `internal_only` marks no row publishable. Every report says so with
the label DEFAULT_ASSUMED and the decision id, and carries the strict evaluation pair beside any ranking figure.
"""
from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date
from typing import Any, Optional

from genoarch_phenotyping.constants import EVIDENCE_PAIR
from genoarch_resources.asof import ON_OR_BEFORE, qualifies

from . import constants as C
from .provenance import ReleaseInfo


@dataclass(frozen=True)
class EvalCase:
    """One evaluation case: its findings, its gold answer, the date whose knowledge may be used, and its source group (for clustering)."""

    case_id: str
    as_of: date
    gold_disease: str
    present: tuple[str, ...]
    absent: tuple[str, ...] = ()
    gold_genes: tuple[str, ...] = ()
    group: str = ""


@dataclass(frozen=True)
class CaseOutcome:
    """What a release's runner returns for one case."""

    top1: Optional[str]
    top10_genes: tuple[str, ...]
    verdict: str
    set_diseases: Optional[tuple[str, ...]] = None


Runner = Callable[[EvalCase], CaseOutcome]
OverlapProbe = Callable[[ReleaseInfo, EvalCase], bool]


@dataclass(frozen=True)
class PublishPolicy:
    """The owner choice of decision D38. `as_of_only` is the recommended default: only as-of numbers on the overlap-absent subset are publishable."""

    mode: str = C.DEFAULT_PUBLISH_POLICY

    def __post_init__(self) -> None:
        if self.mode not in C.PUBLISH_POLICIES:
            raise ValueError(f"publish policy must be one of {', '.join(C.PUBLISH_POLICIES)}")

    def publishable(self, condition: str, subset: str) -> bool:
        return self.mode == "as_of_only" and condition == "as_of" and subset == "overlap_absent"


@dataclass
class _Tally:
    n: int = 0
    top1: int = 0
    gene_cases: int = 0
    gene10: int = 0
    proceeded: int = 0
    covered: int = 0

    def add(self, case: EvalCase, outcome: CaseOutcome) -> None:
        self.n += 1
        self.top1 += int(outcome.top1 == case.gold_disease)
        if case.gold_genes:
            self.gene_cases += 1
            self.gene10 += int(any(g in outcome.top10_genes for g in case.gold_genes))
        if outcome.verdict == "proceed":
            self.proceeded += 1
            self.covered += int(outcome.set_diseases is not None and case.gold_disease in outcome.set_diseases)


def _rate(hits: int, n: int) -> Optional[float]:
    return None if n == 0 else round(hits / n, C.OUTPUT_DECIMALS)


@dataclass(frozen=True)
class AsOfRow:
    """One cell of the table: a condition (as-of or latest release), a subset and the counts and rates."""

    condition: str
    subset: str
    n: int
    top1_hits: int
    top1_rate: Optional[float]
    n_gene_cases: int
    gene10_hits: int
    gene10_rate: Optional[float]
    n_proceeded: int
    proceed_rate: Optional[float]
    n_covered_of_proceeded: int
    coverage_of_proceeded: Optional[float]
    publishable: bool

    def to_dict(self) -> dict[str, Any]:
        return dict(self.__dict__)


@dataclass(frozen=True)
class AsOfReport:
    rows: tuple[AsOfRow, ...]
    by_release: Mapping[str, Mapping[str, int]]
    n_cases: int
    n_no_snapshot: int
    latest_tag: str
    policy: PublishPolicy
    labels: Mapping[str, str] = field(default_factory=dict)

    def row(self, condition: str, subset: str) -> AsOfRow:
        return next(r for r in self.rows if r.condition == condition and r.subset == subset)

    def to_dict(self) -> dict[str, Any]:
        return {
            "label": C.LABEL_DEFAULT_ASSUMED,
            "decision": C.DECISION_PUBLISH,
            "publish_policy": self.policy.mode,
            "latest_release": self.latest_tag,
            "n_cases": self.n_cases,
            "n_no_snapshot": self.n_no_snapshot,
            "rows": [r.to_dict() for r in self.rows],
            "by_release": {tag: dict(counts) for tag, counts in sorted(self.by_release.items())},
            "evidence_pair": EVIDENCE_PAIR,
            "note": (
                "Counts of what the injected runners returned for the cases given; nothing here is measured on real data by this module. "
                "Latest-release numbers include the case's own knowledge and are circular; quote the as-of figures."
            ),
        }


def snapshot_for(releases: Sequence[ReleaseInfo], as_of: date) -> Optional[ReleaseInfo]:
    """The newest release published on or before `as_of`, or None when there is none. Two releases on the same newest day are refused."""
    eligible = [r for r in releases if qualifies(r.published, as_of, ON_OR_BEFORE)]
    if not eligible:
        return None
    newest = max(r.published for r in eligible)
    tied = [r for r in eligible if r.published == newest]
    if len(tied) > 1:
        raise ValueError("two releases share the newest eligible day; the harness will not choose between them")
    return tied[0]


def evaluate_as_of(
    cases: Sequence[EvalCase],
    releases: Sequence[ReleaseInfo],
    runners: Mapping[str, Runner],
    overlap_probe: OverlapProbe,
    *,
    policy: Optional[PublishPolicy] = None,
) -> AsOfReport:
    """Tabulate the runners' outcomes. `runners` maps a release tag to its runner; the latest release (newest `published`) must have one, and so
    must every release that is the snapshot of some case. A case with no snapshot before its date is counted and left out of both conditions."""
    policy = policy or PublishPolicy()
    if not releases:
        raise ValueError("at least one release is needed")
    ordered = sorted(releases, key=lambda r: (r.published, r.tag))
    latest = ordered[-1]
    tallies = {(cond, sub): _Tally() for cond in C.CONDITIONS for sub in C.SUBSETS}
    by_release: dict[str, dict[str, int]] = {}
    missing = 0
    for case in sorted(cases, key=lambda c: c.case_id):
        snap = snapshot_for(ordered, case.as_of)
        if snap is None:
            missing += 1
            continue
        for tag in (snap.tag, latest.tag):
            if tag not in runners:
                raise KeyError(f"no runner for release {tag}")
        absent_overlap = not overlap_probe(snap, case)
        outcomes = {"as_of": runners[snap.tag](case), "latest": runners[latest.tag](case)}
        counts = by_release.setdefault(snap.tag, {"n": 0, "n_overlap_absent": 0, "top1_hits": 0, "n_proceeded": 0})
        counts["n"] += 1
        counts["n_overlap_absent"] += int(absent_overlap)
        counts["top1_hits"] += int(outcomes["as_of"].top1 == case.gold_disease)
        counts["n_proceeded"] += int(outcomes["as_of"].verdict == "proceed")
        for cond, outcome in outcomes.items():
            tallies[(cond, "all")].add(case, outcome)
            if absent_overlap:
                tallies[(cond, "overlap_absent")].add(case, outcome)
    rows = tuple(
        AsOfRow(
            condition=cond, subset=sub, n=t.n, top1_hits=t.top1, top1_rate=_rate(t.top1, t.n), n_gene_cases=t.gene_cases, gene10_hits=t.gene10,
            gene10_rate=_rate(t.gene10, t.gene_cases), n_proceeded=t.proceeded, proceed_rate=_rate(t.proceeded, t.n), n_covered_of_proceeded=t.covered,
            coverage_of_proceeded=_rate(t.covered, t.proceeded), publishable=policy.publishable(cond, sub),
        )
        for (cond, sub), t in sorted(tallies.items(), key=lambda kv: (C.CONDITIONS.index(kv[0][0]), C.SUBSETS.index(kv[0][1])))
    )
    return AsOfReport(rows, by_release, len(cases), missing, latest.tag, policy)
