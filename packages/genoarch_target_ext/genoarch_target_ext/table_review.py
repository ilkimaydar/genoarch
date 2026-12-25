"""S09 backlog B2: the modality-fit table as reviewed data, with an independent oracle (research use only).

`genoarch_target` already ships the table, the engine and the invariant tests (IMP39). What it lacks is the review life cycle that the backlog row names
("rule table as reviewed data", owner task O1, register id OD-056): a data object that carries its review record, a digest that binds a review to the exact
table content, a verifier, and an engine written separately from the table data so that the shipped engine can be checked against it.

This package never signs anything. The default state is `draft_unsigned` (DEFAULT_ASSUMED, OD-056). A signed record is a record that a person wrote; the code
only verifies that its role and date are present and that its digest still equals the table's digest (a changed table makes an old review stale).
"""

from __future__ import annotations

import itertools
import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from genoarch_schema import sha256_hex
from genoarch_target import modality, vocab

from .defaults import DEFAULT_SETTINGS, Settings

DRAFT = "draft_unsigned"
SIGNED = "signed_by_expert_reviewer"
REVIEW_STATES = (DRAFT, SIGNED)
REVIEWER_ROLES = ("expert_reviewer_modality_rules",)  # a role word only; no person is named anywhere (OD-056 proposed default A)
SIGNS = ("+", "x", "-")
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


@dataclass(frozen=True)
class ReviewRecord:
    """Who reviewed the table (a role), when, and the digest of the table content at that time. A draft carries none of the three."""

    state: str = DRAFT
    reviewer_role: str | None = None
    reviewed_on: str | None = None
    table_digest: str | None = None


@dataclass(frozen=True)
class RuleTableData:
    """The table as data: rows by classes, the conditions of each row, the direction of each class, and the review record."""

    version: str
    table: Mapping[str, Mapping[str, str]]
    conditions: Mapping[str, tuple[str, ...]]
    direction: Mapping[str, str]
    review: ReviewRecord = ReviewRecord()

    def content(self) -> dict[str, Any]:
        """The part a review covers (never the review record itself)."""
        return {
            "version": self.version,
            "table": {row: dict(cells) for row, cells in self.table.items()},
            "conditions": {row: list(names) for row, names in self.conditions.items()},
            "direction": dict(self.direction),
        }

    def digest(self) -> str:
        """Hex SHA-256 digest of the canonical JSON of the content (genoarch_schema.sha256_hex canonicalises first)."""
        return sha256_hex(self.content())


def shipped_table(review: ReviewRecord | None = None) -> RuleTableData:
    """The table that `genoarch_target` ships (S09 section 4), read from its vocabulary module by import, with an unsigned review record by default."""
    return RuleTableData(
        version=vocab.RULE_TABLE_VERSION,
        table={row: dict(cells) for row, cells in vocab.TABLE.items()},
        conditions={row: tuple(names) for row, names in vocab.CONDITIONS.items()},
        direction=dict(vocab.SIGN),
        review=review or ReviewRecord(),
    )


def verify_review(data: RuleTableData) -> list[str]:
    """Problems with a table's data and review record (empty list: consistent). Structure first, then the review."""
    problems: list[str] = []
    classes = tuple(vocab.CLASSES)
    if set(data.direction) != set(classes):
        problems.append("direction must name exactly the classes " + ", ".join(classes))
    for row, cells in data.table.items():
        if set(cells) != set(classes):
            problems.append(f"row {row}: cells must cover exactly the classes")
        for cls, sign in cells.items():
            if sign not in SIGNS:
                problems.append(f"row {row}, class {cls}: sign {sign!r} is not one of {SIGNS}")
        if row not in data.conditions:
            problems.append(f"row {row}: no condition list")
    for row in data.conditions:
        if row not in data.table:
            problems.append(f"condition list for unknown row {row}")
    rec = data.review
    if rec.state not in REVIEW_STATES:
        problems.append(f"review state {rec.state!r} is not one of {REVIEW_STATES}")
    elif rec.state == DRAFT:
        if any((rec.reviewer_role, rec.reviewed_on, rec.table_digest)):
            problems.append("a draft record must not carry a reviewer role, a date or a digest")
    else:
        if rec.reviewer_role not in REVIEWER_ROLES:
            problems.append(f"reviewer role must be one of {REVIEWER_ROLES}")
        if not rec.reviewed_on or not _DATE.match(rec.reviewed_on):
            problems.append("a signed record needs a review date as YYYY-MM-DD")
        if rec.table_digest != data.digest():
            problems.append("stale review: the table content changed after the review (digest differs)")
    return problems


def review_report(data: RuleTableData, settings: Settings = DEFAULT_SETTINGS) -> dict[str, Any]:
    """What a caller may say about the table: its state, whether the review verifies, the label and the decision id (OD-056)."""
    problems = verify_review(data)
    wanted = settings.table_state
    if wanted == SIGNED and data.review.state != SIGNED:
        problems.append("the setting asks for a signed table but the table carries no signed record")
    reviewed = data.review.state == SIGNED and not problems
    return {
        "table_version": data.version,
        "table_digest": data.digest(),
        "state": data.review.state,
        "reviewed": reviewed,
        "use": "reviewed rule table" if reviewed else "draft rule table: research triage only, awaiting expert sign-off",
        "problems": problems,
        "assumptions": settings.assumptions(["table_state"]),
    }


# ---- the oracle: the table semantics written from S09 section 4, reading the data object and nothing from genoarch_target's engine ---------------------------


def oracle_outcome(data: RuleTableData, row: str, classes: frozenset[str], facts: Mapping[str, bool | None]) -> str:
    """Outcome of one row for a set of classes: blocked if any class blocks it, offered only if every class indicates it, then the conditions (three-valued)."""
    cells = {data.table[row][c] for c in classes}
    if "x" in cells:
        return "blocked"
    if cells != {"+"}:
        return "not_offered"
    values = [facts.get(name) for name in data.conditions[row]]
    if any(v is False for v in values):
        return "not_applicable"
    return "supported" if all(v is True for v in values) else "conditional"


def _subsets(classes: tuple[str, ...]) -> list[frozenset[str]]:
    return [frozenset(c) for n in range(1, len(classes) + 1) for c in itertools.combinations(classes, n)]


def differential_check(data: RuleTableData | None = None) -> tuple[int, list[str]]:
    """Compare the shipped engine's row outcome with the oracle for every non-empty set of classes (opposite-direction sets excluded: the engine abstains),
    every row and every three-valued assignment of that row's own conditions. Returns (cases compared, mismatches). Also checks that the engine abstains
    on every set that spans opposite directions."""
    data = data or shipped_table()
    mismatches: list[str] = []
    cases = 0
    for subset in _subsets(tuple(vocab.CLASSES)):
        spans = len({data.direction[c] for c in subset}) > 1
        result = modality.fit(subset, {})
        cases += 1
        if spans != (result.get("decision") == "abstain"):
            mismatches.append(f"abstention differs for {sorted(subset)}")
        if spans:
            continue
        for row, names in data.conditions.items():
            for values in itertools.product((True, False, None), repeat=len(names)):
                facts = dict(zip(names, values))
                got = modality.row_outcome(row, subset, facts)["outcome"]
                want = oracle_outcome(data, row, subset, facts)
                cases += 1
                if got != want:
                    mismatches.append(f"{row} {sorted(subset)} {facts}: engine {got}, oracle {want}")
    return cases, mismatches
