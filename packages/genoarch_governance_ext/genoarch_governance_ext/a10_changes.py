"""The A10 change requests of SF2 section 4.3 as a register and a lint over a SQL text (SF2 backlog task 10).

SF2 asks seven changes to the A10 architecture. This module holds them as data (so a reviewer can read each with its reason) and a lexical lint that
looks for the lintable ones in a DDL text. The lint is a stand-in: it reads text, not a database, and it cannot see whether a hash column is keyed. The
changes themselves are edits to A10 and to its SQL, which belong to the owner of A10 (a proposed diff is in docs/impl/IMP55/PATCH_NOTES.md); this
module changes no A10 file.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

LINTABLE = ("CR1", "CR2", "CR3", "CR4", "CR5", "CR7")


@dataclass(frozen=True)
class ChangeRequest:
    cr_id: str
    a10_object: str
    change: str
    reason: str
    lintable: bool


CHANGE_REQUESTS: tuple[ChangeRequest, ...] = (
    ChangeRequest(
        "CR1",
        "prov_event.run_id",
        "ON DELETE CASCADE plus a purge-path trigger",
        "a foreign key without a cascade blocks deleting a case (probe P3 in sf2_a10_probe.out.txt)",
        True,
    ),
    ChangeRequest(
        "CR2",
        "RULE ... DO INSTEAD NOTHING",
        "replace the rules by revokes and triggers that raise",
        "the rules make updates silently do nothing, TRUNCATE ignores them and the owner can drop them (probes P1 to P5)",
        True,
    ),
    ChangeRequest("CR3", "audit_entry.before and after", "remove the jsonb copy columns", "G03-052: the audit trail holds no copies of content", True),
    ChangeRequest(
        "CR4",
        "api_cache.params",
        "drop it, or key it by HMAC and cap the TTL at C2",
        "variant-level query parameters sit in a global cache with TTLs up to 180 days",
        True,
    ),
    ChangeRequest("CR5", "case_record.label", "treat it as content: it falls under the C2 purge", "a label the user typed is content", True),
    ChangeRequest(
        "CR6",
        "spec_hash and params_hash",
        "make unkeyed hashes that outlive a case into HMACs",
        "an unkeyed digest of a small input can be re-derived (S02's reading, not re-read; UNVERIFIED)",
        False,
    ),
    ChangeRequest("CR7", "every public table", "enable row-level security", "T1 forwards the user's token so a bug there cannot leak other cases", True),
)


@dataclass(frozen=True)
class LintFinding:
    cr_id: str
    line: int
    message: str


def _statements(sql: str) -> list[tuple[int, str]]:
    """Split on semicolons that end a line; keep the line number where each statement starts. Comments are blanked first."""
    cleaned = re.sub(r"--[^\n]*", "", sql)
    out, start, buffer = [], 1, []
    for number, line in enumerate(cleaned.splitlines(), 1):
        if not buffer:
            start = number
        buffer.append(line)
        if line.rstrip().endswith(";"):
            out.append((start, " ".join(buffer)))
            buffer = []
    if buffer:
        out.append((start, " ".join(buffer)))
    return [(n, " ".join(text.split())) for n, text in out if text.strip()]


def lint_ddl(sql: str, *, purge_covered: frozenset = frozenset()) -> list[LintFinding]:
    """Findings for the lintable change requests. Not a SQL parser: it recognises the statement shapes A10 uses.

    `purge_covered` names columns (as `table.column`) that the caller has put under the purge; `case_record.label` is a finding until it is in that set.
    """
    findings: list[LintFinding] = []
    statements = _statements(sql)
    rls_enabled = {m.group(1).lower() for _n, s in statements for m in re.finditer(r"ALTER TABLE (\w+) ENABLE ROW LEVEL SECURITY", s, re.I)}
    for number, text in statements:
        upper = text.upper()
        if upper.startswith("CREATE RULE") and "DO INSTEAD NOTHING" in upper:
            findings.append(LintFinding("CR2", number, "a rule does nothing silently; use a revoke and a trigger that raises"))
        table = re.match(r"CREATE TABLE (?:IF NOT EXISTS )?(?:\w+\.)?(\w+)", text, re.I)
        if not table:
            continue
        name = table.group(1).lower()
        if name == "audit_entry" and re.search(r"\b(before|after)\s+jsonb", text, re.I):
            findings.append(LintFinding("CR3", number, "audit_entry keeps before and after copies of content"))
        if name == "api_cache" and re.search(r"\bparams\s+jsonb", text, re.I):
            findings.append(LintFinding("CR4", number, "api_cache.params holds query parameters"))
        if name == "case_record" and re.search(r"\blabel\s+text", text, re.I) and "case_record.label" not in purge_covered:
            findings.append(LintFinding("CR5", number, "case_record.label is content and must fall under the purge"))
        run_fk = re.search(r"\brun_id\s+\w+(?:\s+NOT NULL)?\s+REFERENCES\s+run\s*\(\s*id\s*\)([^,)]*)", text, re.I)
        if name == "prov_event" and run_fk and "ON DELETE CASCADE" not in run_fk.group(1).upper():
            findings.append(LintFinding("CR1", number, "prov_event.run_id has no ON DELETE CASCADE"))
        if name not in rls_enabled and name not in ("audit_action",):
            findings.append(LintFinding("CR7", number, "table %s has no ENABLE ROW LEVEL SECURITY statement" % name))
    return sorted(findings, key=lambda f: (f.line, f.cr_id))
