"""Curated licence rules: the data file ``data/licence_rules.tsv``.

Each rule restates one condition that a licence register row records (for example "no sharing with commercial organisations")
and says what it means for a stage that will put the resource to a given use. Two safeguards keep the table honest:

* every rule names the L02A or L02B row it comes from, and a rule without a source row is rejected;
* every rule carries an ``anchor`` phrase that must occur in the text of that row, so a rule cannot outlive an edit of the row.
"""

import re
from dataclasses import dataclass
from pathlib import Path
from typing import FrozenSet, List, Mapping, Optional, Sequence, Tuple

from .enums import IntendedUse, Severity
from .errors import ValidationIssue
from .hygiene import scan_text
from .models import Resource
from .tsv import read_tsv

RULES_FILE = Path(__file__).parent / "data" / "licence_rules.tsv"
SOURCE_ROW_RE = re.compile(r"^L02[AB]-\d{2,3}$")
_CODE_RE = re.compile(r"^[A-Z][A-Z0-9_]{2,63}$")
_RULE_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.\-]{0,63}$")
_COLUMNS = ("rule_id", "source_row", "intended_use", "severity", "code", "anchor", "message")
MIN_ANCHOR_LENGTH = 8


@dataclass(frozen=True)
class Rule:
    """One curated rule. An empty ``intended_uses`` set means the rule applies to every intended use."""

    rule_id: str
    source_row: str
    intended_uses: FrozenSet[IntendedUse]
    severity: Severity
    code: str
    anchor: str
    message: str
    row: int = 0  # line of the rules file, for error messages

    def applies_to(self, use: IntendedUse) -> bool:
        """True when the rule covers ``use``."""
        return not self.intended_uses or use in self.intended_uses


def _collapse(text: str) -> str:
    return " ".join(text.split()).lower()


def load_rules(path: Optional[Path] = None) -> Tuple[List[Rule], List[ValidationIssue]]:
    """Read a rules file. Returns the valid rules and every problem found (file, row and column named)."""
    path = path or RULES_FILE
    table, issues = read_tsv(path)
    rules: List[Rule] = []
    if table is None:
        return rules, issues
    index = {name: i for i, name in enumerate(table.columns)}
    missing = [c for c in _COLUMNS if c not in index]
    for column in missing:
        issues.append(ValidationIssue(table.file, 1, column, "required column is missing"))
    if missing:
        return rules, issues

    seen = {}
    for number, cells in table.rows:
        cell = {c: cells[index[c]] for c in _COLUMNS}
        before = len(issues)

        def bad(column: str, message: str, number: int = number) -> None:
            issues.append(ValidationIssue(table.file, number, column, message))

        if not _RULE_ID_RE.match(cell["rule_id"]):
            bad("rule_id", "must be 1 to 64 letters, digits, dots, hyphens or underscores")
        elif cell["rule_id"] in seen:
            bad("rule_id", f"{cell['rule_id']} repeats row {seen[cell['rule_id']]}")
        if not cell["source_row"]:
            bad("source_row", "a rule needs the register row it came from; no rule without a source row")
        elif not SOURCE_ROW_RE.match(cell["source_row"]):
            bad("source_row", f"{cell['source_row']!r} is not an L02A-nn or L02B-nnn row id")
        uses = set()
        raw_uses = cell["intended_use"].strip()
        if not raw_uses:
            bad("intended_use", "must be ANY or a list of intended uses separated by |")
        elif raw_uses.upper() != "ANY":
            for token in raw_uses.split("|"):
                try:
                    uses.add(IntendedUse.parse(token))
                except ValueError as exc:
                    bad("intended_use", str(exc))
        severity = None
        try:
            severity = Severity.parse(cell["severity"])
        except ValueError as exc:
            bad("severity", str(exc))
        if not _CODE_RE.match(cell["code"]):
            bad("code", "must be upper-case letters, digits and underscores, starting with a letter (3 to 64 characters)")
        if len(cell["anchor"]) < MIN_ANCHOR_LENGTH:
            bad("anchor", f"must be a phrase of at least {MIN_ANCHOR_LENGTH} characters taken from the source row")
        if not cell["message"]:
            bad("message", "must not be empty")
        for column in ("message", "anchor"):
            for kind in scan_text(cell[column]):
                bad(column, f"contains a {kind}")
        if len(issues) > before or severity is None:
            continue
        seen[cell["rule_id"]] = number
        rules.append(
            Rule(
                rule_id=cell["rule_id"],
                source_row=cell["source_row"],
                intended_uses=frozenset(uses),
                severity=severity,
                code=cell["code"],
                anchor=_collapse(cell["anchor"]),
                message=cell["message"],
                row=number,
            )
        )
    return rules, issues


def rule_problems(rules: Sequence[Rule], by_id: Mapping[str, Resource], file: str = "licence_rules.tsv") -> List[ValidationIssue]:
    """Rules whose source row is present but no longer contains the anchor phrase. Rules for absent rows are not problems."""
    problems: List[ValidationIssue] = []
    for rule in rules:
        resource = by_id.get(rule.source_row)
        if resource is None:
            continue
        if rule.anchor not in resource.text_blob():
            problems.append(
                ValidationIssue(
                    file,
                    rule.row,
                    "anchor",
                    f"{rule.rule_id}: phrase {rule.anchor!r} is not in the text of {rule.source_row}; re-read the row and update the rule",
                )
            )
    return problems
