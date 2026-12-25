"""S07 backlog task 16: privacy checks, retention rules and the open counsel questions (research use only; not legal advice).

The task is flagged OWNER and counsel: a person decides retention and a lawyer reads the data flows. What can be built offline is the part that makes those
decisions checkable: a scan that refuses a bundle holding identifier-like content, a retention plan that follows the register's default, a purge check with an
injected clock, and the list of questions counsel still has to answer. Nothing here is a legal conclusion; every legal status in the output is `UNVERIFIED`.

Defaults in force (each labelled DEFAULT_ASSUMED in the output):
* OD-003 option A: process and discard, a 30-day purge default, no hosted watch. Class D reference content is deleted at job end and never re-served
(S07 sections
  3 and 7); only the id, label, URL, SHA-256 and pin of such a reference are stored.
* OD-004 option A: design so that no PHI is stored (ids and hashes only). Whether HPO terms plus variant ids count as PHI is a question for counsel.
* OD-005 option A: structured input only; no free text, no VCF, no reads.
* OD-006 option A and OD-011 option A: one consolidated counsel review of the data flows before the first release; run owner-only until it is answered.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from genoarch_omics.governance import STORED_DESCRIPTOR_FIELDS

from .defaults import ASSUMED, RUO_NOTICE, AssumedDefaults
from .lint import identifier_hits, strings_of
from .s07_prep import raw_data_paths

LEGAL_STATUS = "UNVERIFIED: no counsel review has been done"
_GENOTYPE = re.compile(r"^[0-9.][/|][0-9.]$")
"""A VCF-style genotype value such as 0/1 or 1|1: a germline call that must not travel in a bundle (S07 section 12: RNA reads carry germline genotypes)."""


@dataclass(frozen=True)
class RetentionRule:
    """What is kept for one kind of artifact, and when it goes."""

    kind: str
    stored: tuple[str, ...]
    delete_when: str
    max_days: int | None


def retention_plan(settings: AssumedDefaults = ASSUMED) -> tuple[RetentionRule, ...]:
    """The retention rules under OD-003 option A (a 30-day purge default); other options raise ValueError (the hosted watch needs an IRB protocol first)."""
    days = settings.retention_days
    return (
        RetentionRule("class_d_content", (), "job_end", 0),
        RetentionRule("class_d_descriptor", STORED_DESCRIPTOR_FIELDS, "purge_window", days),
        RetentionRule("bundle_rows", (), "job_end", 0),
        RetentionRule("s07_output", ("output", "manifest"), "purge_window", days),
        RetentionRule("provenance_event", ("id", "hash", "pin"), "purge_window", days),
    )


@dataclass(frozen=True)
class StoredRecord:
    """A stored artifact as the purge check sees it: its kind, when it was made and whether its job has ended."""

    record_id: str
    kind: str
    created_at: datetime
    job_ended: bool


def purge_due(records: Iterable[StoredRecord], now: datetime, settings: AssumedDefaults = ASSUMED) -> list[tuple[str, str]]:
    """(record id, reason) for every record that should be gone at `now`: job-end kinds once the job ended, purge-window kinds after their window. An
    unknown kind
    is due (fail closed). The clock is injected; nothing is deleted here."""
    rules = {rule.kind: rule for rule in retention_plan(settings)}
    due = []
    for record in records:
        rule = rules.get(record.kind)
        if rule is None:
            due.append((record.record_id, "unknown kind: not covered by the retention plan"))
        elif rule.delete_when == "job_end" and record.job_ended:
            due.append((record.record_id, "job ended"))
        elif rule.delete_when == "purge_window" and rule.max_days is not None and now - record.created_at >= timedelta(days=rule.max_days):
            due.append((record.record_id, f"older than {rule.max_days} days"))
    return due


@dataclass(frozen=True)
class PrivacyScan:
    """Findings are (path, class); a class is a name such as `raw_data_key`, `email` or `genotype_value`, never the text."""

    findings: tuple[tuple[str, str], ...]

    @property
    def ok(self) -> bool:
        """True when nothing was found."""
        return not self.findings


def scan_bundle(bundle: Mapping[str, Any]) -> PrivacyScan:
    """Scan a bundle for raw-data keys, identifier-shaped text or keys, and genotype-like values. Findings carry paths and classes only."""
    found: list[tuple[str, str]] = [(path, "raw_data_key") for path in raw_data_paths(bundle)]
    found.extend(identifier_hits(bundle))
    found.extend((path, "genotype_value") for path, text in strings_of(bundle) if _GENOTYPE.match(text))
    return PrivacyScan(tuple(sorted(set(found))))


@dataclass(frozen=True)
class CounselQuestion:
    """One open question for counsel or the research office. `source` names where the question comes from; `status` is always UNVERIFIED here."""

    question_id: str
    question: str
    source: str
    status: str = LEGAL_STATUS


def counsel_questions(settings: AssumedDefaults = ASSUMED) -> tuple[CounselQuestion, ...]:
    """The questions that block a legal reading, each from a document read in this work. The platform does not answer them."""
    return (
        CounselQuestion("Q1", "Do HPO terms together with variant ids count as protected health information?", "OD-004 option A (counsel to say)"),
        CounselQuestion(
            "Q2",
            "Can candidate-level rows (p-values, effect sizes, alternative-allele counts at candidate sites) re-identify a person?",
            "S07 section 12, re-identification; task 16",
        ),
        CounselQuestion(
            "Q3", "Which third-party calls and downloads carry data out, and which need a data-flow review before the first release?", "OD-006 option A"
        ),
        CounselQuestion(
            "Q4",
            "Does a 30-day purge keep the operator outside the human-subjects rules, and what would a hosted watch need?",
            "OD-003 options A and B; OD-011",
        ),
        CounselQuestion(
            "Q5", "Is a model fitted on controlled-access data a derivative of it? None is shipped meanwhile.", "S07 section 3, point 4 (UNVERIFIED there)"
        ),
        CounselQuestion(
            "Q6", "Which package goes to counsel and the research office, and who runs the platform until they answer?", "OD-011 option A (run owner-only)"
        ),
    )


def privacy_report(bundle: Mapping[str, Any], settings: AssumedDefaults = ASSUMED) -> dict[str, Any]:
    """The scan, the retention plan, the open questions and the labels in one plain-data object."""
    scan = scan_bundle(bundle)
    return {
        "scan_ok": scan.ok,
        "findings": [list(item) for item in scan.findings],
        "retention": [{"kind": r.kind, "stored": list(r.stored), "delete_when": r.delete_when, "max_days": r.max_days} for r in retention_plan(settings)],
        "owner_only": settings.option("OD-011") == "A",
        "legal_review": LEGAL_STATUS,
        "counsel_questions": [{"id": q.question_id, "question": q.question, "source": q.source, "status": q.status} for q in counsel_questions(settings)],
        "default_assumed": settings.labels("OD-003", "OD-004", "OD-005", "OD-006", "OD-011"),
        "research_use_only": RUO_NOTICE,
    }


def stored_fields_for(kind: str, settings: AssumedDefaults = ASSUMED) -> Sequence[str]:
    """The fields the plan allows to be stored for a kind; an unknown kind stores nothing."""
    for rule in retention_plan(settings):
        if rule.kind == kind:
            return rule.stored
    return ()
