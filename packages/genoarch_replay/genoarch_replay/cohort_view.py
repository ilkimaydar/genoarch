"""Cohort ledger view, progress and the ``cohort_rows`` feed (SX2-04), and the invariants that AT-1 checks (SX2 section 8).

``Cohort`` is the shape of SX2 section 2. ``cohort_rows`` is the table that SB13's step 15m (section 4.7) exports for the batch path: one row per case
and candidate gene, a keyed one-way case reference, no genotype and no column named like a score, rank, diagnosis, genotype or variant (SB13 decision
OD-099, acceptance test AT-3). ``SB13CohortRow`` is an integration shim: no package for SB13 exists yet, and the six column names are those of the SX2
fixture ``f6b_cohort_table.synthetic.csv`` (UNVERIFIED against SB13's own dictionary, which this build did not parse).
"""
from __future__ import annotations

import csv
import io
import re
from collections import Counter
from dataclasses import dataclass
from typing import Any, Dict, Iterable, List, Optional, Sequence

from .canon import is_case_ref
from .queue import CohortQueue

COHORT_COLUMNS = ("case_ref", "gene", "s09_decision", "carrier_band", "n_elements_cited", "n_elements_open")
FORBIDDEN_COLUMN = re.compile(r"score|rank|diagnos|genotype|variant|zygos|hgvs|sample", re.IGNORECASE)  # SX2 acceptance test B21, SB13 OD-099
LEVEL1_NOTE = "level 1: no variant string; rows for stages that ran; case_ref is a keyed one-way reference"


@dataclass(frozen=True)
class SB13CohortRow:
    """One row of SB13's ``cohort_rows`` (integration shim). ``case_ref`` must be a keyed reference; the counts are whole numbers."""

    case_ref: str
    gene: str
    s09_decision: str
    carrier_band: str
    n_elements_cited: int
    n_elements_open: int

    def as_list(self) -> List[Any]:
        return [getattr(self, name) for name in COHORT_COLUMNS]


@dataclass(frozen=True)
class Cohort:
    """SX2 section 2 ``Cohort``: id, status, the child runs, the credits settled so far and the child counts."""

    cohort_id: str
    status: str
    case_runs: Sequence[Dict[str, str]]
    settled: int
    counts: Dict[str, int]

    def to_dict(self) -> Dict[str, Any]:
        return {"cohort_id": self.cohort_id, "status": self.status, "case_runs": [dict(r) for r in self.case_runs], "settled": self.settled,
                "counts": dict(self.counts)}


def cohort_of(queue: CohortQueue) -> Cohort:
    """The current ``Cohort`` view of a queue (read only)."""
    return Cohort(queue.cohort_id, queue.status(), queue.case_runs(), queue.ledger.settled_total, queue.counts())


def progress(queue: CohortQueue) -> Dict[str, Any]:
    """Counts and a done fraction for a progress display: ``done`` is every child in a terminal status, over all children."""
    counts = queue.counts()
    done = sum(counts[s] for s in ("complete", "partial", "failed", "cancelled", "denied"))
    total = len(queue.cases)
    return {"cohort_id": queue.cohort_id, "status": queue.status(), "counts": counts, "done": done, "total": total,
            "settled": queue.ledger.settled_total, "held": queue.ledger.held_total}


def ledger_view(queue: CohortQueue) -> Dict[str, Any]:
    """The cohort ledger as plain data: rows, charged total, open holds. Rows hold case references and stage names, never case ids."""
    ledger = queue.ledger
    return {"cohort_id": queue.cohort_id, "rows": ledger.to_dicts(), "settled": ledger.settled_total, "held": ledger.held_total,
            "available_now": ledger.available_now}


def check_cohort_invariants(queue: CohortQueue) -> Dict[str, bool]:
    """The six invariants of the SX2 reference model (checks B14a to B14f), computed from the queue's events and ledger.

    Every stage that ran completed once; every charged stage settled once; one hold per started child; settle digests are unique; the ledger's charge
    equals the credits the stage_done events report; holds and releases balance for children that ended.
    """
    events, rows = queue.events, queue.ledger.rows
    done = Counter((e["c"], e["s"]) for e in events if e["e"] == "stage_done")
    charged = {(e["c"], e["s"]) for e in events if e["e"] == "stage_done" and e["cr"] > 0}
    settles = Counter((r.case_ref, r.stage) for r in rows if r.kind == "settle")
    holds = Counter(r.case_ref for r in rows if r.kind == "hold")
    started = {e["c"] for e in events if e["e"] == "case_started"}
    credits_done = sum(e["cr"] for e in events if e["e"] == "stage_done")
    return {
        "every_stage_completed_once": all(v == 1 for v in done.values()),
        "every_charged_stage_settled_once": set(settles) == charged and all(v == 1 for v in settles.values()),
        "one_hold_per_started_case": set(holds) == started and all(v == 1 for v in holds.values()),
        "settle_digests_unique": len({r.idem_digest for r in rows}) == len(rows),
        "ledger_settles_equal_stage_credits": -sum(r.amount for r in rows if r.kind == "settle") == credits_done == queue.ledger.settled_total,
        "holds_and_releases_balance": sum(r.amount for r in rows if r.kind in ("hold", "release")) == -queue.ledger.held_total,
    }


class CohortTableRefused(ValueError):
    """A ``cohort_rows`` table that would break the SB13 rules (column name, unkeyed reference, whole-number counts)."""


def lint_columns(columns: Iterable[str]) -> List[str]:
    """Column names that look like a score, rank, diagnosis, genotype or variant. Walks the whole list; empty when clean."""
    return [c for c in columns if FORBIDDEN_COLUMN.search(c)]


def cohort_rows_csv(rows: Sequence[SB13CohortRow], *, header_comment: Optional[str] = None) -> str:
    """The ``cohort_rows`` table as CSV text: comment lines, then the header, then one row per case and gene, in the order given.

    Refuses a column name outside the SB13 six, a case reference that is not keyed, and counts that are not non-negative whole numbers. Text that
    starts with ``=``, ``+``, ``-`` or ``@`` gets a leading apostrophe, as SB13 section 4.7 asks (the loss manifest count is not built here).
    """
    if lint_columns(COHORT_COLUMNS):
        raise CohortTableRefused("a column name is forbidden")
    out = io.StringIO()
    if header_comment:
        out.write("# " + header_comment + "\n")
    out.write("# " + LEVEL1_NOTE + "\n")
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(COHORT_COLUMNS)
    for row in rows:
        if not is_case_ref(row.case_ref):
            raise CohortTableRefused("case_ref is not a keyed reference")
        for name in ("n_elements_cited", "n_elements_open"):
            value = getattr(row, name)
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise CohortTableRefused(f"{name} is a non-negative whole number")
        writer.writerow([_formula_guard(v) for v in row.as_list()])
    return out.getvalue()


def _formula_guard(value: Any) -> Any:
    if isinstance(value, str) and value[:1] in ("=", "+", "-", "@"):
        return "'" + value
    return value
