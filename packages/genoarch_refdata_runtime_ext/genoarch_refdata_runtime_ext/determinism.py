"""SF6 4.5 determinism harness (task F6-10): seeds, class compliance by repeated runs, numeric comparison within a stated bound.

`genoarch_dag.replay` is the checker that re-reads a stored run record; this module is the harness around it: it derives the per-stage seeds (SHA-256 of root
seed,
run, stage and attempt group, via `genoarch_dag.derive_seed`), runs a stage function several times on one seed and says whether it keeps its declared class,
and compares
two outputs with the declared bound. It does not replace the checker and it re-executes nothing that is declared `replay_stored_output`.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Optional, Sequence

from genoarch_dag import derive_seed
from genoarch_dag.replay import compare_numbers

from ._common import doc_digest

EXACT = "exact"
TOLERANCE = "tolerance"
STORED = "replay_stored_output"
VERDICTS = ("identical", "within_tolerance", "stored_output_reread", "mismatch")


@dataclass(frozen=True)
class DeterminismSpec:
    """A stage's declared class and, for `tolerance`, the bound `{"rel": ..., "abs": ...}` of SF6 section 4.5."""

    cls: str
    rel: float = 0.0
    abs: float = 0.0

    def __post_init__(self) -> None:
        if self.cls not in (EXACT, TOLERANCE, STORED):
            raise ValueError("class is exact, tolerance or replay_stored_output")
        if self.rel < 0 or self.abs < 0:
            raise ValueError("a bound is not negative")


def derive_seeds(root_seed: int, run_id: str, stages: Sequence[str], attempt_group: str = "g1") -> dict[str, int]:
    """One seed per stage; a retry in the same group repeats them (SF6 4.5)."""
    return {s: derive_seed(root_seed, run_id, s, attempt_group) for s in stages}


def compare_outputs(a: Any, b: Any, spec: DeterminismSpec) -> dict[str, Any]:
    """`identical` when the canonical hashes agree; `within_tolerance` when only floats differ and each is inside the bound (integers, strings and structure
    must match
    exactly: the comparison is `genoarch_dag.replay.compare_numbers`, imported, not copied); otherwise `mismatch`. For `exact` a float difference is a
    mismatch; for
    `replay_stored_output` the verdict is `stored_output_reread`."""
    if spec.cls == STORED:
        return {"verdict": "stored_output_reread", "max_rel_diff": None, "reason": "not re-executed: the stored output is re-read and labelled"}
    if doc_digest(a) == doc_digest(b):
        return {"verdict": "identical", "max_rel_diff": 0.0, "reason": None}
    if spec.cls == EXACT:
        return {"verdict": "mismatch", "max_rel_diff": None, "reason": "declared exact but the output hashes differ"}
    ok, rel_diff, _abs_diff, problem = compare_numbers(a, b, spec.rel, spec.abs)
    if not ok:
        return {"verdict": "mismatch", "max_rel_diff": None, "reason": f"tolerance check failed: {problem}"}
    return {"verdict": "within_tolerance", "max_rel_diff": rel_diff, "reason": None}


@dataclass(frozen=True)
class ProbeResult:
    """Repeated runs of one stage function on one seed against its declared class."""

    declared: str
    runs: int
    keeps_declaration: bool
    verdicts: tuple[str, ...]
    seed_sensitive: Optional[bool]

    def to_dict(self) -> dict[str, Any]:
        return {
            "declared": self.declared,
            "runs": self.runs,
            "keeps_declaration": self.keeps_declaration,
            "verdicts": list(self.verdicts),
            "seed_sensitive": self.seed_sensitive,
        }


def probe(fn: Callable[[int], Any], seed: int, spec: DeterminismSpec, *, runs: int = 3) -> ProbeResult:
    """Run `fn(seed)` `runs` times and compare each with the first under the declared class. A `replay_stored_output` stage is not run: the harness says so.
    `seed_sensitive` says whether `fn(seed + 1)` differs (a stage that ignores its seed is not wrong, but the record should know)."""
    if spec.cls == STORED:
        return ProbeResult(spec.cls, 0, True, ("stored_output_reread",), None)
    first = fn(seed)
    verdicts = tuple(compare_outputs(first, fn(seed), spec)["verdict"] for _ in range(runs - 1))
    ok = all(v in ("identical", "within_tolerance") for v in verdicts) and (spec.cls != EXACT or all(v == "identical" for v in verdicts))
    other = fn(seed + 1)
    return ProbeResult(spec.cls, runs, ok, verdicts, doc_digest(other) != doc_digest(first))
