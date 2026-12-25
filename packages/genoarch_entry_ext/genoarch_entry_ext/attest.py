"""The question attestation of F1b (task SX1-02, the part that needs OWNER SX1-D3): who attests, how often, and what is written.

DEFAULT_ASSUMED SX1-D3(a): one click per run, in a human session. SX1 section 4 says a question needs "a human attestation ``no_patient_data`` per run". R12's
``genoarch_entry.run_question`` takes the attestation as a boolean the caller must supply; this module is the caller's side of that boolean: it checks that
the click came from a human session, binds it to one run key, writes one ``consent.attest`` audit row (scope, basis, version: all tokens) and only then lets
the run start. The attestation says the question holds no patient data; it is the researcher's statement, never a check of the question.

The decision's other options: (b) once per account is built (``mode="per_account"``); (c) none is NOT built, because SX1 section 10 says it lets a patient
list pass. The codes below are this package's picks (UNVERIFIED): ``needs_human_session`` is the code ``genoarch_entry`` already uses for a non-human
actor; ``ATTEST_REQUIRED`` and ``ATTEST_RUN_KEY_USED`` are new.

What this does not do: it does not show a button, hold a session or store anything beyond the audit row and an in-memory ledger.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Mapping, Optional, Set

from genoarch_entry import AllowList, QuestionRun, StepClient, run_question
from genoarch_entry.consent import Actor

from .decisions import label
from .registry import UnifiedAuditLog

ATTEST_MODE = "per_run"  # SX1-D3 option a (the default); "per_account" is option b
MODES = ("per_run", "per_account")
SCOPE = "no_patient_data"  # SX1 section 4 F1b
BASIS = "public_data_no_review"  # the legal basis of the question record in genoarch_entry (IMP31's pick from the reference file)
WORDING_VERSION = "1"
HUMAN_SESSION = "human_session"
_TOKEN = re.compile(r"[A-Za-z0-9_.:\-]{1,64}")


@dataclass(frozen=True)
class Attestation:
    """One recorded attestation: who (an account token), for which question and run, in which mode, and the audit row that holds it."""

    question_id: str
    account: str
    run_key: str
    mode: str
    at: str
    audit_seq: int


@dataclass(frozen=True)
class AttestResult:
    """The outcome of ``attest``: ``ok`` and the attestation (None when a standing per-account attestation was reused), or a refusal ``code``."""

    ok: bool
    code: Optional[str] = None
    attestation: Optional[Attestation] = None
    reused: bool = False
    labels: tuple = ()


@dataclass
class AttestationLedger:
    """What has been attested so far: accounts (mode b) and run keys already bound to a click (mode a). In memory; the caller keeps it."""

    accounts: Set[str] = field(default_factory=set)
    run_keys: Set[str] = field(default_factory=set)


def _check_mode(mode: str) -> None:
    if mode not in MODES:
        raise ValueError("attestation mode must be one of %s (option c, no attestation, is not built)" % (MODES,))


def attest(
    actor: Actor,
    *,
    question_id: str,
    account: str,
    run_key: str,
    at: str,
    clicked: bool,
    ledger: AttestationLedger,
    log: UnifiedAuditLog,
    mode: str = ATTEST_MODE,
) -> AttestResult:
    """Record the attestation for one run, or refuse. Order: a human session, the click (or a standing attestation in mode b), an unused run key."""
    _check_mode(mode)
    marks = (label("SX1-D3"),)
    for name, value in (("question_id", question_id), ("account", account), ("run_key", run_key)):
        if not isinstance(value, str) or _TOKEN.fullmatch(value) is None:
            raise ValueError("%s must be a short token" % name)
    if actor.type != HUMAN_SESSION:
        return AttestResult(False, "needs_human_session", labels=marks)
    if run_key in ledger.run_keys:
        return AttestResult(False, "ATTEST_RUN_KEY_USED", labels=marks)
    if mode == "per_account" and not clicked and account in ledger.accounts:
        ledger.run_keys.add(run_key)
        return AttestResult(True, reused=True, labels=marks)
    if not clicked:
        return AttestResult(False, "ATTEST_REQUIRED", labels=marks)
    seq = log.append("consent.attest", at=at, actor_type="user", object_id=question_id, scope=SCOPE, basis=BASIS, version=WORDING_VERSION)
    ledger.run_keys.add(run_key)
    ledger.accounts.add(account)
    return AttestResult(True, attestation=Attestation(question_id, account, run_key, mode, at, seq), labels=marks)


@dataclass(frozen=True)
class AttestedRun:
    """A question run that went through the attestation: the attestation result, and the run itself when the attestation passed."""

    attest: AttestResult
    run: Optional[QuestionRun]

    @property
    def ok(self) -> bool:
        return self.attest.ok and self.run is not None and self.run.check.ok

    def summary(self) -> Dict[str, Any]:
        """A small dictionary for the worked example: the attestation outcome, the question verdict and the envelope statuses."""
        out: Dict[str, Any] = {
            "attest_ok": self.attest.ok,
            "attest_code": self.attest.code,
            "attest_reused": self.attest.reused,
            "labels": list(self.attest.labels),
        }
        if self.run is not None:
            out["question_ok"] = self.run.check.ok
            out["question_code"] = self.run.check.code
            if self.run.dossier is not None:
                out["envelopes"] = {e["stage"]: e["status"] for e in self.run.dossier["envelopes"] if e["status"] != "SKIPPED"}
        return out


def run_attested_question(
    raw_question: Any,
    allow: AllowList,
    gates: Mapping[str, str],
    audience: str,
    client: StepClient,
    *,
    actor: Actor,
    account: str,
    run_key: str,
    at: str,
    clicked: bool,
    ledger: AttestationLedger,
    log: UnifiedAuditLog,
    mode: str = ATTEST_MODE,
    drug_development_research: bool = False,
) -> AttestedRun:
    """Attest, then run the question with ``genoarch_entry.run_question``. A refused attestation starts nothing and sends nothing."""
    question_id = raw_question.get("question_id", "") if isinstance(raw_question, Mapping) else ""
    if not isinstance(question_id, str) or _TOKEN.fullmatch(question_id) is None:
        question_id = "q_unknown"  # an invalid question is answered by the validator below; the audit row never repeats the raw value
    result = attest(actor, question_id=question_id, account=account, run_key=run_key, at=at, clicked=clicked, ledger=ledger, log=log, mode=mode)
    if not result.ok:
        return AttestedRun(result, None)
    run = run_question(raw_question, allow, gates, audience, client, attestation_made=True, drug_development_research=drug_development_research, at=at)
    return AttestedRun(result, run)


def attestation_rows(log: UnifiedAuditLog) -> List[Dict[str, Any]]:
    """The ``consent.attest`` rows written so far."""
    return [dict(r) for r in log.rows if r["action"] == "consent.attest"]
