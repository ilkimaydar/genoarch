"""Equivalence check: does the table-driven engine give the same bytes as `genoarch_schema.completeness_triage`? (task IMP17, S19 backlog task 3).

`compare_cases` runs both implementations on synthetic cases and compares the canonical JSON of the two results. A difference is never hidden: it is
returned as a `Difference` with the first place the two texts disagree, and `python -m genoarch_intake.equivalence` prints the counts and exits with
status 1 when there is any. The cases are the ported self-test checks, the pairwise combinations and seeded random cases (valid and invalid).
"""
from __future__ import annotations

import sys
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from typing import Optional

from genoarch_schema import CaseIntake, CaseSpec, TriageConfig, canonical_json, completeness_triage
from genoarch_schema import triage_raw as schema_triage_raw
from genoarch_schema.intake import DEFAULT_CONFIG, TriageResult
from pydantic import ValidationError

from . import synth
from .engine import RuleEngine

CONTEXT_CHARS = 60


@dataclass(frozen=True)
class Difference:
    """One case on which the two implementations disagree."""

    name: str
    entry_point: str  # triage or triage_raw
    position: int  # index of the first differing character of the canonical JSON
    reference: str  # the shipped function's text around that position
    engine: str  # the engine's text around that position


@dataclass
class EquivalenceReport:
    """Counts of an equivalence run. `differences` is empty exactly when every compared case gave identical bytes."""

    compared: int = 0
    identical: int = 0
    differences: list[Difference] = field(default_factory=list)
    by_source: Counter[str] = field(default_factory=Counter)
    by_verdict: Counter[str] = field(default_factory=Counter)
    by_abstention: Counter[str] = field(default_factory=Counter)

    def merge(self, other: "EquivalenceReport") -> None:
        """Add another report's counts and differences to this one."""
        self.compared += other.compared
        self.identical += other.identical
        self.differences.extend(other.differences)
        self.by_source.update(other.by_source)
        self.by_verdict.update(other.by_verdict)
        self.by_abstention.update(other.by_abstention)

    def lines(self) -> list[str]:
        """The report as printed text, one fact per line."""
        out = [
            f"compared: {self.compared}", f"identical bytes: {self.identical}", f"differences: {len(self.differences)}",
            "by source: " + ", ".join(f"{k}={v}" for k, v in sorted(self.by_source.items())),
            "by verdict: " + ", ".join(f"{k}={v}" for k, v in sorted(self.by_verdict.items())),
            "by abstention: " + ", ".join(f"{k}={v}" for k, v in sorted(self.by_abstention.items())),
        ]
        for diff in self.differences[:10]:
            out.append(f"DIFFERENCE {diff.name} ({diff.entry_point}) at {diff.position}: reference ...{diff.reference}... engine ...{diff.engine}...")
        return out


def _first_difference(a: str, b: str) -> int:
    for index, (x, y) in enumerate(zip(a, b)):
        if x != y:
            return index
    return min(len(a), len(b))


def _record(report: EquivalenceReport, name: str, entry_point: str, reference: TriageResult, engine: TriageResult, source: str) -> None:
    a, b = canonical_json(reference), canonical_json(engine)
    report.compared += 1
    report.by_source[source] += 1
    report.by_verdict[reference.verdict] += 1
    report.by_abstention[reference.abstention.code if reference.abstention else "NONE"] += 1
    if a == b:
        report.identical += 1
        return
    at = _first_difference(a, b)
    window = slice(max(0, at - CONTEXT_CHARS), at + CONTEXT_CHARS)
    report.differences.append(Difference(name, entry_point, at, a[window], b[window]))


def compare_cases(
    cases: Iterable[synth.SynthCase], *, source: str, engine: Optional[RuleEngine] = None, config: TriageConfig = DEFAULT_CONFIG
) -> EquivalenceReport:
    """Run both implementations on each case. A case whose two halves validate goes through `triage` and `triage_raw`; others through `triage_raw`."""
    runner = engine if engine is not None else RuleEngine()
    report = EquivalenceReport()
    for built in cases:
        try:
            case = CaseSpec.model_validate(built.case)
            intake = CaseIntake.model_validate(built.intake) if built.intake is not None else None
        except ValidationError:
            case = intake = None
        if case is not None:
            reference = completeness_triage(case, intake, config=config)
            _record(report, built.name, "triage", reference, runner.triage(case, intake, config=config), source)
        reference_raw = schema_triage_raw(built.case, built.intake, config=config)
        _record(report, built.name, "triage_raw", reference_raw, runner.triage_raw(built.case, built.intake, config=config), source)
    return report


def run_equivalence(seed: int = 20261223, count: int = 600, *, engine: Optional[RuleEngine] = None) -> EquivalenceReport:
    """The ported checks, the pairwise combinations, `count` valid random cases and `count // 4` possibly invalid ones, all compared."""
    report = EquivalenceReport()
    report.merge(compare_cases((built for _, built in synth.check_cases()), source="checks", engine=engine))
    report.merge(compare_cases((p.case for p in synth.pairwise_cases() if p.case is not None), source="pairwise", engine=engine))
    report.merge(compare_cases(synth.random_cases(seed, count), source="random", engine=engine))
    report.merge(compare_cases((synth.random_raw_case(seed + count + n) for n in range(count // 4)), source="random_raw", engine=engine))
    return report


def main(argv: Optional[Sequence[str]] = None) -> int:
    """`python -m genoarch_intake.equivalence [SEED [COUNT]]`: print the counts; exit status 1 when any byte differs."""
    args = list(argv if argv is not None else sys.argv[1:])
    if len(args) > 2 or not all(a.isdigit() for a in args):
        print("usage: python -m genoarch_intake.equivalence [SEED [COUNT]]", file=sys.stderr)
        return 2
    report = run_equivalence(*(int(a) for a in args))
    print("\n".join(report.lines()))
    return 1 if report.differences else 0


__all__ = ["Difference", "EquivalenceReport", "compare_cases", "main", "run_equivalence"]


if __name__ == "__main__":
    raise SystemExit(main())
