"""S05 task T8: the article-level resplit check of the gate, and the selection and abstention plans, hashed and sealed before any test file exists.

`genoarch_reconcile.calibration.select_threshold` already does the fixed-sequence search; this module adds what T8 still needs: the 200-resplit check
of acceptance test A2 (S05 section 8), the plan as data with one digest, an append-only ledger that proves the plan was sealed before test files were
registered, and the A2 decision (a failed A2 ships the gate fail-closed, section 8 last line).

Built under the default `S05-T8` (flag OWNER, plan sign-off): the plan is the one the spec states, `PROPOSED`, and it counts as signed only when a person's
`Signoff` for the same digest is recorded in the plan ledger, with its role token and a day. `plan_status` reads the ledger and nothing else, so a `Signoff`
object that is merely passed around signs nothing. No function here creates a `Signoff` (a sign-off is a human act); the ledger is a hash chain, which shows
what was recorded and in which order, not who recorded it. Only synthetic cases are used in the tests; nothing here has been run on real reference data,
so no coverage or risk figure from this module is a result about Step 1 or Step 5.

UNVERIFIED picks: the bound (`binomial`: the Hoeffding form needs thousands of articles, see genoarch_reconcile.calibration), a 50/50 split of articles
per resplit (the spec does not give the split share), and the simplicity order of the five models (the order of the S05 section 4 table).
"""

from __future__ import annotations

import re
from datetime import date
from typing import Any, Literal, Optional, Sequence

import numpy as np
from genoarch_reconcile.calibration import CalibrationCase, select_threshold
from pydantic import Field

from ._base import Id, Prob, Short, Strict, digest, dump
from .defaults import DEFAULT_SETTINGS, ExtSettings, assumed

SEED = 20261225  # fixed resplit seed of this package (the spec says only that the plan is fixed before test files exist)
TEST_FRACTION = 0.5  # UNVERIFIED pick


class SelectionPlan(Strict):
    """S05 section 4, "Selection": fixed and hashed before any test rank file exists."""

    rule: Short = "highest mean inner-fold cross-fitted MRR"
    tie_break: Short = "one-standard-error tie-break toward the simpler model"
    candidates: tuple[str, ...] = ("M0", "M1", "M2", "M3", "M4")
    simplicity_order: tuple[str, ...] = ("M0", "M1", "M2", "M3", "M4")  # UNVERIFIED: the order of the section 4 table


class AbstentionPlan(Strict):
    """S05 sections 5 and 8: the threshold search and the acceptance targets, as numbers the spec gives."""

    unit: Literal["source_article"] = "source_article"
    bound: Literal["hoeffding", "binomial"] = "binomial"  # UNVERIFIED pick: section 5 leaves the bound to T8
    delta: Prob
    alphas: tuple[float, ...]
    n_resplits: int = Field(ge=1)
    a2_pooled_risk_max: Prob
    a2_exceed_share_max: Prob
    fail_closed_if_failed: tuple[Literal["A2", "A4"], ...] = ("A2", "A4")
    acceptance: dict[str, str] = {
        "A1": "the selected fusion beats the better of M0 and M1 in MRR on the ClinVar-masked set, Holm-adjusted interval excluding zero; otherwise M2 ships",
        "A2": "at alpha 0.10 pooled realised risk at most 0.12 and above alpha in at most 10 percent of 200 article-disjoint resplits",
        "A3": "coverage at alpha 0.10 beats the M0-only gate on the same cases, difference interval excluding zero",
        "A4": "on 2024-and-later articles realised risk at most alpha plus 0.02 at each certified snapshot age; failing ages leave the certificate",
        "A5": "NOTA AUROC at least 0.70",
    }


class Plan(Strict):
    selection: SelectionPlan
    abstention: AbstentionPlan
    spec: Short = "S05 sections 4, 5 and 8"
    status: Literal["PROPOSED"] = "PROPOSED"
    default_assumed: list[dict[str, Any]]
    research_use_only: Literal[True] = True


def default_plan(settings: ExtSettings = DEFAULT_SETTINGS) -> Plan:
    """The plan of the spec, with the numbers taken from `settings` (default: the spec's)."""
    return Plan(
        selection=SelectionPlan(),
        abstention=AbstentionPlan(
            delta=settings.delta,
            alphas=settings.alphas,
            n_resplits=settings.n_resplits,
            a2_pooled_risk_max=settings.a2_pooled_risk_max,
            a2_exceed_share_max=settings.a2_exceed_share_max,
        ),
        default_assumed=assumed("S05-T8", settings),
    )


def plan_digest(plan: Plan) -> str:
    """SHA-256 of the plan content (selection and abstention parts and the spec reference; labels and status do not change it)."""
    return digest({"selection": dump(plan.selection), "abstention": dump(plan.abstention), "spec": plan.spec})


# ---------------------------------------------------------------------------------------------------------------- ledger and sign-off
class PlanError(ValueError):
    """The plan ledger refused an entry (a test file before the plan, a second plan, a broken chain). The text holds no file content."""


class LedgerRecord(Strict):
    """One record of the plan ledger (part of the integration shim `PlanLedger`)."""

    seq: int = Field(ge=1)
    kind: Literal["plan_sealed", "test_file_registered", "plan_signed"]
    subject: Id  # the plan digest, the name of a test file, or the role token of a sign-off
    subject_digest: str  # the plan digest, the digest of a test file, or the plan digest that the sign-off names
    prev_digest: str
    record_digest: str
    day: Optional[str] = None  # a sign-off only: the calendar day the caller states, YYYY-MM-DD (never read from a clock)


GENESIS = "0" * 64
_DAY = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


def _is_day(text: str) -> bool:
    if not _DAY.fullmatch(text):
        return False
    try:
        date.fromisoformat(text)
    except ValueError:
        return False
    return True


def _body(seq: int, kind: str, subject: str, subject_digest: str, prev: str, day: Optional[str]) -> dict[str, Any]:
    body: dict[str, Any] = {"seq": seq, "kind": kind, "subject": subject, "subject_digest": subject_digest, "prev_digest": prev}
    if day is not None:
        body["day"] = day  # only a sign-off carries a day, so the digest of every other record is what it was before
    return body


def _record(seq: int, kind: str, subject: str, subject_digest: str, prev: str, day: Optional[str] = None) -> LedgerRecord:
    body = _body(seq, kind, subject, subject_digest, prev, day)
    return LedgerRecord(**body, record_digest=digest(body))


class PlanLedger(Strict):
    """Integration shim for a provenance-log event (no event kind of `genoarch_prov` fits plan sealing). Append-only: every method returns a new ledger.
    Order is the sequence number, never a clock."""

    records: tuple[LedgerRecord, ...] = ()

    def _head(self) -> str:
        return self.records[-1].record_digest if self.records else GENESIS

    def seal(self, plan: Plan) -> "PlanLedger":
        """Record the plan digest. One plan per ledger: a second seal is refused, so the plan cannot change after test files exist."""
        if any(r.kind == "plan_sealed" for r in self.records):
            raise PlanError("a plan is already sealed in this ledger")
        d = plan_digest(plan)
        return PlanLedger(records=(*self.records, _record(len(self.records) + 1, "plan_sealed", d, d, self._head())))

    def register_test_file(self, name: str, file_digest: str) -> "PlanLedger":
        """Record a test rank file. Refused when no plan is sealed yet (S05 section 4: the rule is fixed and hashed before any test rank file exists)."""
        if not any(r.kind == "plan_sealed" for r in self.records):
            raise PlanError("no plan is sealed, so a test file cannot be registered")
        return PlanLedger(records=(*self.records, _record(len(self.records) + 1, "test_file_registered", name, file_digest, self._head())))

    def record_signoff(self, signoff: "Signoff", day: str) -> "PlanLedger":
        """Record a person's sign-off (a form filled in outside this package) with its role token and the calendar day the caller states, YYYY-MM-DD.
        Refused when no plan is sealed or when the day is not a calendar date; the refusal text never repeats the day. A sign-off that names another plan
        digest is recorded as it stands, and `plan_status` then reports the mismatch."""
        if not any(r.kind == "plan_sealed" for r in self.records):
            raise PlanError("no plan is sealed, so a sign-off cannot be recorded")
        if not _is_day(day):
            raise PlanError("the day of a sign-off must be a calendar date written YYYY-MM-DD")
        return PlanLedger(records=(*self.records, _record(len(self.records) + 1, "plan_signed", signoff.role, signoff.plan_digest, self._head(), day)))

    def problems(self) -> list[str]:
        """Chain and order checks: sequence numbers, the previous-digest links, each record digest, one plan, the plan first, and a day on a sign-off only."""
        out: list[str] = []
        prev = GENESIS
        for i, r in enumerate(self.records, 1):
            body = _body(r.seq, r.kind, r.subject, r.subject_digest, r.prev_digest, r.day)
            if r.seq != i:
                out.append(f"record {i}: sequence number is {r.seq}")
            if r.prev_digest != prev:
                out.append(f"record {i}: previous digest does not match")
            if r.record_digest != digest(body):
                out.append(f"record {i}: record digest does not match its content")
            if (r.kind == "plan_signed") != (r.day is not None):
                out.append(f"record {i}: a day belongs on a sign-off and on nothing else")
            elif r.day is not None and not _is_day(r.day):
                out.append(f"record {i}: the day is not a calendar date")
            prev = r.record_digest
        sealed = [r.seq for r in self.records if r.kind == "plan_sealed"]
        if len(sealed) > 1:
            out.append("more than one plan is sealed")
        if sealed and any(r.kind == "test_file_registered" and r.seq < sealed[0] for r in self.records):
            out.append("a test file is registered before the plan")
        if not sealed and any(r.kind == "test_file_registered" for r in self.records):
            out.append("test files are registered but no plan is sealed")
        if sealed and any(r.kind == "plan_signed" and r.seq < sealed[0] for r in self.records):
            out.append("a sign-off is recorded before the plan")
        if not sealed and any(r.kind == "plan_signed" for r in self.records):
            out.append("a sign-off is recorded but no plan is sealed")
        return out

    def plan_digest(self) -> Optional[str]:
        return next((r.subject_digest for r in self.records if r.kind == "plan_sealed"), None)


class Signoff(Strict):
    """A person's sign-off of one plan digest. Built from outside (a form a person fills in); nothing in this package creates one. It counts only once
    `PlanLedger.record_signoff` has put it in the ledger with a day."""

    plan_digest: str
    role: Id
    person_attested: Literal[True]


def plan_status(plan: Plan, ledger: PlanLedger) -> Literal["UNSEALED", "SEALED_UNSIGNED", "SIGNED", "SIGNOFF_DIGEST_MISMATCH", "LEDGER_PROBLEM"]:
    """Where the plan stands, read from the ledger alone. The gate may ship only at SIGNED. The latest sign-off in the ledger decides: one that names the
    sealed digest gives SIGNED, one that names another digest gives SIGNOFF_DIGEST_MISMATCH (fail closed), and none gives SEALED_UNSIGNED."""
    if ledger.problems():
        return "LEDGER_PROBLEM"
    sealed = ledger.plan_digest()
    if sealed is None or sealed != plan_digest(plan):
        return "UNSEALED"
    signed = [r for r in ledger.records if r.kind == "plan_signed"]
    if not signed:
        return "SEALED_UNSIGNED"
    return "SIGNED" if signed[-1].subject_digest == sealed else "SIGNOFF_DIGEST_MISMATCH"


# ---------------------------------------------------------------------------------------------------------------- resplit check (A2)
class ResplitResult(Strict):
    alpha: float
    n_resplits: int
    method: Literal["hoeffding", "binomial"]
    n_without_threshold: int  # resplits where no threshold passed: the gate answers nothing there (fail closed)
    n_answering: int
    n_exceeding: int  # answering resplits whose test-half risk is above alpha
    exceed_share: Optional[float]
    pooled_answered: int
    pooled_wrong: int
    pooled_risk: Optional[float]
    coverage: Optional[float]
    seed: int
    default_assumed: list[dict[str, Any]]


def resplit_check(
    cases: Sequence[CalibrationCase],
    alpha: float,
    grid: Sequence[float],
    *,
    settings: ExtSettings = DEFAULT_SETTINGS,
    method: Literal["hoeffding", "binomial"] = "binomial",
    seed: int = SEED,
) -> ResplitResult:
    """Acceptance test A2: split the articles in two at random `n_resplits` times, choose tau on one half with `select_threshold`, measure the risk of
    the answered
    cases on the other half. Articles never straddle the halves. Pooled risk is wrong over answered, summed over resplits; coverage is answered over
    test cases."""
    by_article: dict[str, list[CalibrationCase]] = {}
    for c in cases:
        by_article.setdefault(c.article, []).append(c)
    articles = sorted(by_article)
    if len(articles) < 2:
        raise ValueError("at least two articles are needed to split")
    rng = np.random.default_rng(seed)
    n_test = max(1, min(len(articles) - 1, round(len(articles) * TEST_FRACTION)))
    answering = exceeding = without = pooled_a = pooled_w = pooled_n = 0
    for _ in range(settings.n_resplits):
        order = rng.permutation(len(articles))
        test_articles = {articles[i] for i in order[:n_test]}
        cal = [c for a in articles if a not in test_articles for c in by_article[a]]
        test = [c for a in sorted(test_articles) for c in by_article[a]]
        pooled_n += len(test)
        sel = select_threshold(cal, alpha, grid, method=method, delta=settings.delta)
        if sel.tau is None:
            without += 1
            continue
        got = [c for c in test if c.confidence >= sel.tau]
        if not got:
            without += 1
            continue
        answering += 1
        wrong = sum(c.wrong for c in got)
        pooled_a += len(got)
        pooled_w += wrong
        exceeding += int(wrong / len(got) > alpha)
    return ResplitResult(
        alpha=alpha,
        n_resplits=settings.n_resplits,
        method=method,
        n_without_threshold=without,
        n_answering=answering,
        n_exceeding=exceeding,
        exceed_share=None if not answering else round(exceeding / answering, 6),
        pooled_answered=pooled_a,
        pooled_wrong=pooled_w,
        pooled_risk=None if not pooled_a else round(pooled_w / pooled_a, 6),
        coverage=None if not pooled_n else round(pooled_a / pooled_n, 6),
        seed=seed,
        default_assumed=assumed("S05-T8", settings),
    )


class A2Decision(Strict):
    ship: Literal["gate", "fail_closed"]
    reasons: list[Short]
    default_assumed: list[dict[str, Any]]


def a2_decision(result: ResplitResult, plan: Plan, status: str) -> A2Decision:
    """Acceptance test A2 against the plan: pooled risk at most the bound and the share of answering resplits above alpha at most the limit. A
    failure, no answers, or a
    plan that is not SIGNED ships the gate fail-closed (always abstained, ranked list shown)."""
    reasons: list[str] = []
    if status != "SIGNED":
        reasons.append(f"the plan is {status}, not SIGNED")
    if result.pooled_risk is None or result.exceed_share is None:
        reasons.append("no resplit produced an answer")
    else:
        if result.pooled_risk > plan.abstention.a2_pooled_risk_max:
            reasons.append("pooled realised risk is above the plan's bound")
        if result.exceed_share > plan.abstention.a2_exceed_share_max:
            reasons.append("too many resplits have risk above alpha")
    return A2Decision(ship="fail_closed" if reasons else "gate", reasons=reasons, default_assumed=result.default_assumed)


__all__ = [
    "A2Decision",
    "AbstentionPlan",
    "LedgerRecord",
    "Plan",
    "PlanError",
    "PlanLedger",
    "ResplitResult",
    "SelectionPlan",
    "Signoff",
    "a2_decision",
    "default_plan",
    "plan_digest",
    "plan_status",
    "resplit_check",
]
