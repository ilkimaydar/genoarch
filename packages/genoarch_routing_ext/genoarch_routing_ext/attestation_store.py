"""S08 task 2: the ConsentAttestation store (S08 section 4.1 (2) and (6), backlog row 2). Built under DEFAULT_ASSUMED D-S08-1 (OD-048).

An attestation is written only by an interactive, authenticated human session: never prefilled, defaulted or accepted through an API key or a service
account. It records scope, basis, jurisdiction, ethics reference, expiry and the hash of the exact wording the person saw. The store is append-only: a
revocation is a second row, never an edit. Whether an attestation is live on a day is decided by `genoarch_routing.attestation_is_live` (imported).

Software cannot tell a true attestation from a false one (SB7 section 12): the store checks the record, not the person. The wording itself belongs to counsel
and the IRB (D-S08-1); this module only hashes whatever text the person was shown. No function here reads a clock: times are arguments.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence

from genoarch_routing.common import RoutingError
from genoarch_routing.consent import attestation_is_live
from genoarch_routing.contract import ConsentAttestation
from genoarch_schema import identifier_shape

from .common_ext import opaque_id, parse_day
from .settings import DEFAULT_ATTESTATION, AttestationPolicy

SCOPES = ("level1_terms", "level2_phenotype_variant", "repository_deposit")  # S08 section 2 and SB7-D2
BASES = ("explicit_consent", "ethics_committee_decision", "other_documented")
SESSION_KINDS = ("interactive_human", "api_key", "service_account")
REFUSALS = (
    "not_a_human_session",
    "session_not_authenticated",
    "role_not_permitted",
    "scope_unknown",
    "basis_unknown",
    "jurisdiction_invalid",
    "identifier_in_field",
    "ethics_ref_not_a_reference",
    "wording_missing",
    "expiry_not_after_attestation",
    "unknown_attestation",
    "already_revoked",
)
_ACCOUNT = re.compile(r"^usr_[0-9a-z]{8,26}$")
_JURISDICTION = re.compile(r"^[A-Z]{2}(-[A-Z0-9]{1,3})?$")
# VER22-033, an IMP87 pick (UNVERIFIED: real ethics reference formats differ by institution): a reference code of letters, digits and . _ / -, at most 64
# characters, with no space, so that a sentence of free text cannot be stored in the field.
_ETHICS_REF = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]{0,63}$")


@dataclass(frozen=True)
class HumanSession:
    """Who is writing. Only `interactive_human` with `authenticated` set can write; an API key or a service account never can (S08 section 4.1 (2)).

    This package cannot check a login. The application must build a `HumanSession` only from a real signed-in session and never from a request that
    carries a key.
    """

    session_kind: str
    account_id: str
    role: str
    authenticated: bool = True


def wording_hash(text: str) -> str:
    """`sha256:` plus the hash of the exact wording shown to the person (UTF-8 bytes of the text as given)."""
    return "sha256:" + hashlib.sha256(text.encode("utf-8")).hexdigest()


def _refuse(code: str, policy: AttestationPolicy) -> Dict[str, Any]:
    return {"accepted": False, "refusal": code, "default_assumed": [policy.note()]}


class AttestationStore:
    """An append-only, local store of attestations and revocations (rows are plain dicts; `dumps` and `loads` give JSON lines, sorted keys)."""

    def __init__(self, policy: AttestationPolicy = DEFAULT_ATTESTATION) -> None:
        self.policy = policy
        self._rows: List[Dict[str, Any]] = []

    # ------------------------------------------------------------------------------------------------------------------ writes
    def _session_problem(self, session: HumanSession) -> Optional[str]:
        if session.session_kind != "interactive_human":
            return "not_a_human_session"
        if not session.authenticated or not _ACCOUNT.match(session.account_id or ""):
            return "session_not_authenticated"
        return None

    def write(
        self,
        session: HumanSession,
        *,
        scope: str,
        consent_basis: str,
        jurisdiction: str,
        ethics_ref: str,
        attested_at: datetime,
        expires_at: date,
        wording_text: str,
    ) -> Dict[str, Any]:
        """Record one attestation, or refuse with a closed code. Refusals write nothing and never repeat a value. Writing the same record twice adds no row."""
        problem = self._session_problem(session)
        if problem is None and session.role not in self.policy.roles:
            problem = "role_not_permitted"
        if problem is None and scope not in SCOPES:
            problem = "scope_unknown"
        if problem is None and consent_basis not in BASES:
            problem = "basis_unknown"
        if problem is None and not _JURISDICTION.match(jurisdiction or ""):
            problem = "jurisdiction_invalid"
        if problem is None and (identifier_shape(ethics_ref or "") is not None or identifier_shape(session.account_id) is not None):
            problem = "identifier_in_field"
        if problem is None and not _ETHICS_REF.fullmatch(ethics_ref or ""):
            problem = "ethics_ref_not_a_reference"
        if problem is None and not (wording_text or "").strip():
            problem = "wording_missing"
        if problem is None and parse_day(expires_at) <= parse_day(attested_at):
            problem = "expiry_not_after_attestation"
        if problem is not None:
            return _refuse(problem, self.policy)
        fields = {
            "attested_by": session.account_id,
            "attested_at": attested_at.isoformat(),
            "scope": scope,
            "consent_basis": consent_basis,
            "jurisdiction": jurisdiction,
            "ethics_ref": ethics_ref,
            "expires_at": parse_day(expires_at).isoformat(),
            "statement_sha256": wording_hash(wording_text),
        }
        attestation_id = opaque_id("att_", fields, 16)
        if any(row["kind"] == "attestation" and row["attestation_id"] == attestation_id for row in self._rows):
            return {"accepted": True, "attestation_id": attestation_id, "already_recorded": True, "default_assumed": [self.policy.note()]}
        self._rows.append({"kind": "attestation", "attestation_id": attestation_id, **fields})
        return {"accepted": True, "attestation_id": attestation_id, "already_recorded": False, "default_assumed": [self.policy.note()]}

    def revoke(self, session: HumanSession, attestation_id: str, *, revoked_at: datetime) -> Dict[str, Any]:
        """Append a revocation. Any authenticated human session may revoke (withdrawal as easy as consent, S08 section
        4.1 (6)); a key or service account may not."""
        problem = self._session_problem(session)
        if problem is None and self._attestation_row(attestation_id) is None:
            problem = "unknown_attestation"
        if problem is None and self._revocation_row(attestation_id) is not None:
            problem = "already_revoked"
        if problem is not None:
            return _refuse(problem, self.policy)
        self._rows.append({"kind": "revocation", "attestation_id": attestation_id, "revoked_at": revoked_at.isoformat(), "revoked_by": session.account_id})
        return {"accepted": True, "attestation_id": attestation_id, "default_assumed": [self.policy.note()]}

    # ------------------------------------------------------------------------------------------------------------------ reads
    def _attestation_row(self, attestation_id: str) -> Optional[Dict[str, Any]]:
        return next((row for row in self._rows if row["kind"] == "attestation" and row["attestation_id"] == attestation_id), None)

    def _revocation_row(self, attestation_id: str) -> Optional[Dict[str, Any]]:
        return next((row for row in self._rows if row["kind"] == "revocation" and row["attestation_id"] == attestation_id), None)

    def get(self, attestation_id: str) -> Optional[ConsentAttestation]:
        """The attestation as the `genoarch_routing` model, with `revoked_at` filled from its revocation row; None when unknown."""
        row = self._attestation_row(attestation_id)
        if row is None:
            return None
        revocation = self._revocation_row(attestation_id)
        data = {key: value for key, value in row.items() if key != "kind"}
        data["revoked_at"] = revocation["revoked_at"] if revocation else None
        return ConsentAttestation.model_validate(data)

    def is_live(self, attestation_id: str, *, scope: str, on: Any) -> bool:
        """True when the attestation exists, has this scope, is not revoked and has not expired on day `on`. Fails closed for an unknown id."""
        return attestation_is_live(self.get(attestation_id), scope=scope, on=parse_day(on))

    def live_ids(self, *, scope: str, on: Any) -> List[str]:
        """Ids of the attestations of this scope that are live on day `on`, sorted."""
        day = parse_day(on)
        return sorted(r["attestation_id"] for r in self._rows if r["kind"] == "attestation" and self.is_live(r["attestation_id"], scope=scope, on=day))

    def rows(self) -> List[Dict[str, Any]]:
        """A copy of the append-only rows, in the order they were written."""
        return [dict(row) for row in self._rows]

    # ------------------------------------------------------------------------------------------------------------------ local file
    def dumps(self) -> str:
        """The rows as JSON lines (sorted keys), after one `policy` line that names the setting the store runs under."""
        lines = [json.dumps({"policy": {"who_may_attest": self.policy.who_may_attest}}, sort_keys=True)]
        lines.extend(json.dumps(row, sort_keys=True) for row in self._rows)
        return "\n".join(lines) + "\n"

    @classmethod
    def loads(cls, text: str) -> "AttestationStore":
        rows = [json.loads(line) for line in text.splitlines() if line.strip()]
        if not rows or "policy" not in rows[0]:
            raise RoutingError("the attestation file has no policy line")
        store = cls(AttestationPolicy(who_may_attest=rows[0]["policy"]["who_may_attest"]))
        for row in rows[1:]:
            if row.get("kind") not in ("attestation", "revocation"):
                raise RoutingError("the attestation file holds a row of an unknown kind")
            store._rows.append(row)
        return store

    def save(self, path: Path) -> None:
        """Write the local file. Nothing is uploaded: the caller chooses the path."""
        Path(path).write_text(self.dumps(), encoding="utf-8")

    @classmethod
    def load(cls, path: Path) -> "AttestationStore":
        return cls.loads(Path(path).read_text(encoding="utf-8"))


def share_consent(store: AttestationStore, attestation_id: str, *, scope: str, on: Any) -> Optional[ConsentAttestation]:
    """The model to put in `Share.consent` for `genoarch_routing.run_export`: the attestation only if it is live for this scope on day `on`, else None."""
    return store.get(attestation_id) if store.is_live(attestation_id, scope=scope, on=on) else None


def _utc(text: str) -> datetime:
    """A stored timestamp as a UTC-aware time. A stamp with no zone is read as UTC, the convention of `genoarch_routing.gov_export_decision` (VER22-035)."""
    when = datetime.fromisoformat(text)
    return when.replace(tzinfo=timezone.utc) if when.tzinfo is None else when.astimezone(timezone.utc)


def audit_flags(rows: Sequence[Mapping[str, Any]], *, per_account_limit: int = 3, window_hours: int = 24) -> List[str]:
    """Accounts that wrote `per_account_limit` or more `repository_deposit` attestations within `window_hours` hours
    (SB7 section 8 review flag, "my pick": 3 in 24 h). Times with and without a zone may be mixed: all are compared in UTC."""
    by_account: Dict[str, List[datetime]] = {}
    for row in rows:
        if row.get("kind") == "attestation" and row.get("scope") == "repository_deposit":
            by_account.setdefault(row["attested_by"], []).append(_utc(row["attested_at"]))
    flagged = []
    for account, times in sorted(by_account.items()):
        times.sort()
        for i in range(len(times) - per_account_limit + 1):
            if (times[i + per_account_limit - 1] - times[i]).total_seconds() < window_hours * 3600:
                flagged.append(account)
                break
    return flagged
