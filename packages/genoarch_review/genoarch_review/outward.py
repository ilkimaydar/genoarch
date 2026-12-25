"""The record of an outward step as one human action on one case (SL08 4.7 and 4.4, backlog tasks 15 and 17 in part).

Nothing here sends anything: no mail, no network call, no matchmaking request. An external export is a draft the library describes by hash, plus a
recorded human confirmation. The release is one human action bound to one case, one version, one destination and one payload hash; its action token
is single use and lasts 15 minutes (my pick, as the spec says); an API-key or automation session, a replay, a changed payload and a token used for a
second case all fail. The platform then records `prepared_not_sent`; only the person who submits the file on the node's own website can later record
`user_says_sent` (an assertion, kept as such) or `user_says_withdrawn`. A changed dossier marks the copy stale and nothing is resent.

The token secret is supplied by the caller (this library draws no random numbers) and is stored only as a SHA-256 digest.
Every state change appends a new immutable `ExportRecord` row, so the history of an export is never overwritten.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import timedelta
from typing import Any, Optional

import genoarch_gov as gov
from genoarch_schema import canonical_json, sha256_hex

from .audit import AuditChain
from .hashing import sha256_text
from .models import DossierVersion, ExportRecord, Session
from .permissions import allowed
from .review import Outcome
from .timeutil import format_utc, seconds_between, to_datetime
from .vocab import MESSAGES, TOKEN_TTL_SECONDS

__all__ = ["ActionToken", "ExportLedger", "LOCAL_KINDS", "record_case_id", "release_message"]

LOCAL_KINDS = ("md", "bib", "ris", "ipynb", "eln", "review_crate")
MIN_SECRET_CHARS = 16


def record_case_id(record: Any) -> Optional[str]:
    """The case id a governance record (mapping or model) governs, or None."""
    return record.get("case_id") if isinstance(record, Mapping) else getattr(record, "case_id", None)


def release_message(node: str) -> str:
    """The wording of SL08 section 5 for a release that has not happened yet."""
    return MESSAGES["RELEASE_NOT_SENT"].format(node=node)


@dataclass(frozen=True)
class ActionToken:
    """The stored half of a release action: a digest, never the secret. One case, one version, one destination, one payload hash, one session."""

    token_digest: str
    case_id: str
    version_id: str
    destination: str
    payload_sha256: str
    session_id: str
    issued_at: str
    expires_at: str


class ExportLedger:
    """Export records, action tokens and their use. `audit` is required: an audit row is written before every record (SL08 4.4, 'audit row first')."""

    def __init__(self, *, audit: AuditChain, ttl_seconds: int = TOKEN_TTL_SECONDS) -> None:
        self._audit = audit
        self._ttl = ttl_seconds
        self._tokens: dict[str, ActionToken] = {}
        self._used: set[str] = set()
        self._rows: dict[str, list[ExportRecord]] = {}
        self._content: dict[str, str] = {}
        self._made_at: dict[str, str] = {}

    # ------------------------------------------------------------------------------------------------------------------------ token

    def issue_token(
        self, *, secret: str, case_id: str, version_id: str, destination: str, payload_sha256: str, actor: str, role: str, session: Session, at: str
    ) -> Outcome:
        """The human click: bind a release to one case, version, destination and payload hash. Interactive sessions only; the owner only."""
        if not session.interactive:
            return Outcome(False, "SESSION_NOT_INTERACTIVE", "A release is one human click; an API key or automation cannot make it.")
        if not allowed("external_export_prepare", role, footnote_ok=True):
            return Outcome(False, "ROLE_NOT_ALLOWED", "Only the owner can prepare an external export.")
        if destination != "third_party_node":
            return Outcome(False, "WRONG_DESTINATION", "An action token is for an external destination.")
        if not isinstance(secret, str) or len(secret) < MIN_SECRET_CHARS:
            return Outcome(False, "SECRET_TOO_SHORT", f"The token secret has at least {MIN_SECRET_CHARS} characters.")
        digest = sha256_text(secret)
        if digest in self._tokens:
            return Outcome(False, "TOKEN_USED", "This token already exists.")
        token = ActionToken(digest, case_id, version_id, destination, payload_sha256, session.session_id, at, _plus_seconds(at, self._ttl))
        self._tokens[digest] = token
        return Outcome(True, "OK", "Action token issued for one case, one version and one destination.", record=token)

    # ---------------------------------------------------------------------------------------------------------------------- exports

    def prepare(
        self,
        *,
        secret: Optional[str],
        export_id: str,
        record: Any,
        version: DossierVersion,
        kind: str,
        destination: str,
        payload: Mapping[str, Any],
        actor: str,
        role: str,
        session: Session,
        at: str,
        sharing_level: int = 1,
        profile: Optional[Any] = None,
    ) -> Outcome:
        """Prepare an export and record it as `prepared_not_sent`. An external destination redeems an action token; a local one needs a role and the gate."""
        if export_id in self._rows:
            return Outcome(False, "ILLEGAL_TRANSITION", "An export with this id exists.")
        external = destination == "third_party_node" or kind == "node_file"
        if external != (destination == "third_party_node" and kind == "node_file"):
            return Outcome(False, "WRONG_DESTINATION", "A node file goes to a third-party node and nothing else does.")
        if not session.interactive:
            return Outcome(False, "SESSION_NOT_INTERACTIVE", "An export is a human action; an API key or automation cannot do it.")
        try:
            payload_digest = sha256_hex(dict(payload))
        except (TypeError, ValueError):
            return Outcome(False, "BAD_PAYLOAD", "The payload is not plain JSON.")
        used_digest: Optional[str] = None
        if external:
            if not allowed("external_export_prepare", role, footnote_ok=True):
                return Outcome(False, "ROLE_NOT_ALLOWED", "Only the owner can prepare an external export.")
            refusal, used_digest = self._redeem(secret, version, destination, payload_digest, session, at)
            if refusal is not None:
                return refusal
        elif not allowed("local_exports", role):
            return Outcome(False, "ROLE_NOT_ALLOWED", "This role may not export this case.")
        elif kind not in LOCAL_KINDS:
            return Outcome(False, "BAD_KIND", "This is not a local export kind.")
        if destination != "self":
            if record_case_id(record) != version.case_id:
                return Outcome(False, "CASE_MISMATCH", "The governance record is for another case.")
            decision = gov.check(record, "export", {"sharing_level": sharing_level}, profile, now=to_datetime(at))
            if not decision.allowed:
                return Outcome(False, "GATE_DENIED", decision.message, record=decision.code.value if decision.code else decision.verdict.value)
        row = self._audit.append(
            "export.permit",
            actor=actor,
            case_id=version.case_id,
            at=at,
            version_id=version.version_id,
            detail={"export_id": export_id, "kind": kind, "destination": destination, "payload_sha256": payload_digest},
        )
        if used_digest is not None:
            self._used.add(used_digest)
        export = ExportRecord(
            export_id=export_id,
            case_id=version.case_id,
            version_id=version.version_id,
            kind=kind,
            destination=destination,
            payload_sha256=payload_digest,
            audit_seq=row["seq"],
            state="prepared_not_sent",
        )
        self._rows[export_id] = [export]
        self._content[export_id] = version.content_sha256
        self._made_at[export_id] = at
        return Outcome(True, "OK", "Prepared. Nothing was sent.", record=export)

    def _redeem(
        self, secret: Optional[str], version: DossierVersion, destination: str, payload_digest: str, session: Session, at: str
    ) -> tuple[Optional[Outcome], Optional[str]]:
        if secret is None:
            return Outcome(False, "TOKEN_REQUIRED", "An external export needs a confirmed action token."), None
        digest = sha256_text(secret)
        token = self._tokens.get(digest)
        if token is None:
            return Outcome(False, "TOKEN_UNKNOWN", "This action token is not known."), None
        if digest in self._used:
            return Outcome(False, "TOKEN_USED", "This action token was already used; a replay is refused."), None
        if seconds_between(token.expires_at, at) >= 0 or seconds_between(token.issued_at, at) < 0:
            return Outcome(False, "TOKEN_EXPIRED", "This action token has expired."), None
        if token.session_id != session.session_id:
            return Outcome(False, "TOKEN_SESSION_MISMATCH", "The token belongs to another session."), None
        if (token.case_id, token.version_id, token.destination, token.payload_sha256) != (version.case_id, version.version_id, destination, payload_digest):
            return Outcome(False, "TOKEN_MISMATCH", "The token covers one case, one version, one destination and one payload; this request differs."), None
        return None, digest

    def _append(self, export_id: str, *, state: str, user_ref: Optional[str], actor: str, role: str, session: Session, at: str, audit_action: str) -> Outcome:
        if export_id not in self._rows:
            return Outcome(False, "UNKNOWN_EXPORT", "No such export.")
        if not session.interactive:
            return Outcome(False, "SESSION_NOT_INTERACTIVE", "Only a person in an interactive session can record this.")
        current = self._rows[export_id][-1]
        cell = "external_export_prepare" if current.destination == "third_party_node" else "local_exports"
        if not allowed(cell, role, footnote_ok=True):
            return Outcome(False, "ROLE_NOT_ALLOWED", "This role may not record this export.")
        if current.state == "user_says_withdrawn" or (state == "user_says_sent" and current.state != "prepared_not_sent"):
            return Outcome(False, "ILLEGAL_TRANSITION", f"An export in state {current.state} cannot move to {state}.")
        try:
            row = ExportRecord.model_validate({**current.model_dump(), "state": state, "user_ref": user_ref if user_ref is not None else current.user_ref})
        except ValueError:
            return Outcome(False, "BAD_USER_REF", "The reference you typed is not a plain id.")
        self._audit.append(
            audit_action, actor=actor, case_id=current.case_id, at=at, version_id=current.version_id, detail={"export_id": export_id, "state": state}
        )
        self._rows[export_id].append(row)
        return Outcome(True, "OK", "Recorded as your statement; the platform did not send anything.", record=row)

    def confirm_sent(self, export_id: str, *, user_ref: Optional[str], actor: str, role: str, session: Session, at: str) -> Outcome:
        """The person says they submitted the file on the node's website. An assertion: nothing was sent from here and nothing can check it."""
        return self._append(
            export_id, state="user_says_sent", user_ref=user_ref, actor=actor, role=role, session=session, at=at, audit_action="export.confirm_sent"
        )

    def withdraw(self, export_id: str, *, actor: str, role: str, session: Session, at: str) -> Outcome:
        """The person says the copy was withdrawn (or never submitted)."""
        return self._append(
            export_id, state="user_says_withdrawn", user_ref=None, actor=actor, role=role, session=session, at=at, audit_action="export.withdraw"
        )

    # ---------------------------------------------------------------------------------------------------------------------- reading

    def current(self, export_id: str) -> ExportRecord:
        return self._rows[export_id][-1]

    def history(self, export_id: str) -> tuple[ExportRecord, ...]:
        return tuple(self._rows[export_id])

    def is_stale(self, export_id: str, latest: DossierVersion) -> bool:
        """True when the case's latest version differs in content from the one exported: the copy is stale and a new action is needed (nothing is resent)."""
        return self._content[export_id] != latest.content_sha256

    def register(self, *, now: str) -> list[dict[str, Any]]:
        """The export register of SL08 4.6: kind, hash, destination, state and, for `prepared_not_sent`, its age in whole days. Metadata only."""
        rows = []
        for export_id in sorted(self._rows):
            row = self._rows[export_id][-1]
            age = int(seconds_between(self._made_at[export_id], now) // 86400) if row.state == "prepared_not_sent" else None
            rows.append(
                {
                    "export_id": export_id,
                    "case_id": row.case_id,
                    "version_id": row.version_id,
                    "kind": row.kind,
                    "destination": row.destination,
                    "payload_sha256": row.payload_sha256,
                    "state": row.state,
                    "prepared_not_sent_age_days": age,
                }
            )
        return rows

    @property
    def stored_text(self) -> str:
        return canonical_json(
            {"tokens": [t.__dict__ for t in self._tokens.values()], "rows": {k: [r.model_dump(mode="json") for r in v] for k, v in self._rows.items()}}
        )


def _plus_seconds(at: str, seconds: int) -> str:
    return format_utc(to_datetime(at) + timedelta(seconds=seconds))
