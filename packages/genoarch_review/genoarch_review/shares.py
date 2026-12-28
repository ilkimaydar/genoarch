"""Read-only shares of one dossier version (SL08 4.1, backlog task 7): a pinned named grant, with expiry, revocation and a view log.

A share is a `ShareGrant`: F2's case grant (flags `see`, optionally `comment`) plus the version it is pinned to, the `partner_share` profile and, for a
link, the hash of a token (the token itself is never stored). Rules from SL08 4.1: expiry is required and at most 90 days (my pick, as the spec says);
the sharing level, the attestation, the controlled-access flag and the named-users list are checked by the governance gate of `genoarch_gov`
(`check(record, "export", ...)`: my reading is that a share is an export in the gate's terms); there is no "follow latest" (a later version needs a new
grant by the owner); notes and decisions never appear in a share; the platform sends no invitation. A bearer link is refused unless the registry was
built with `link_sharing=True` (D-SL08-2 default: off) and lasts at most 30 days. Expiry is checked on every request and revocation holds on the next one.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Optional

import genoarch_gov as gov
from pydantic import ValidationError

from .audit import AuditChain
from .hashing import sha256_text
from .licensing import attribution_lines, export_view
from .models import DossierVersion, S15Item, Session, ShareGrant
from .outward import record_case_id
from .permissions import allowed
from .review import Outcome
from .timeutil import seconds_between, to_datetime
from .vocab import LINK_GRANT_MAX_DAYS, RUO_NOTICE, SHARE_MAX_DAYS

__all__ = ["ShareRegistry", "ShareView", "ViewRecord"]


@dataclass(frozen=True)
class ViewRecord:
    grant_id: str
    at: str
    version_id: str
    content_sha256: str


@dataclass(frozen=True)
class ShareView:
    """What a collaborator sees: evidence only (no note, no decision, no panel), a watermark naming the grantee and the version hash, the notice."""

    grant_id: str
    version_id: str
    content_sha256: str
    watermark: str
    notice: str
    items: tuple[dict[str, Any], ...]
    attributions: tuple[str, ...]
    expires_at: str


class ShareRegistry:
    """Grants, revocations and views, all append-only. `link_sharing` is the workspace flag of SL06 (default off)."""

    def __init__(self, *, audit: Optional[AuditChain] = None, link_sharing: bool = False) -> None:
        self._audit = audit
        self._link_sharing = link_sharing
        self._grants: dict[str, ShareGrant] = {}
        self._revoked: dict[str, str] = {}
        self._views: list[ViewRecord] = []

    # ------------------------------------------------------------------------------------------------------------------- granting

    def grant(
        self,
        *,
        grant_id: str,
        record: Any,
        version: DossierVersion,
        grantee: str,
        flags: Sequence[str],
        actor: str,
        role: str,
        session: Session,
        at: str,
        expires_at: str,
        sharing_level: int = 1,
        attestation_id: Optional[str] = None,
        token: Optional[str] = None,
        profile: Optional[Any] = None,
    ) -> Outcome:
        """Create a named grant (or, with `token`, a link grant) on one version. `record` is the F1 governance record (mapping or model)."""
        if not session.interactive:
            return Outcome(False, "SESSION_NOT_INTERACTIVE", "Sharing is a human action; an API key or automation cannot grant a share.")
        if not allowed("share_grant_revoke", role):
            return Outcome(False, "ROLE_NOT_ALLOWED", "Only the owner can grant or revoke a share.")
        if grant_id in self._grants:
            return Outcome(False, "ILLEGAL_TRANSITION", "A grant with this id exists; grants are never overwritten.")
        if version.profile != "partner_share":
            return Outcome(False, "WRONG_PROFILE", "A share holds a version assembled for the partner_share profile.")
        link = token is not None
        if link and not self._link_sharing:
            return Outcome(False, "LINK_SHARING_OFF", "Bearer-link sharing is off in this workspace (D-SL08-2).")
        limit_days = LINK_GRANT_MAX_DAYS if link else SHARE_MAX_DAYS
        try:
            span = seconds_between(at, expires_at)
        except (TypeError, ValueError):  # not a real UTC time: refused with a code, and the text does not repeat the value (VER15-37)
            text = f"A share needs an expiry written as a UTC time (YYYY-MM-DDTHH:MM:SSZ), after today and within {limit_days} days."
            return Outcome(False, "EXPIRY_OUT_OF_RANGE", text)
        if span <= 0 or span > limit_days * 86400:
            return Outcome(False, "EXPIRY_OUT_OF_RANGE", f"A share needs an expiry after today and within {limit_days} days.")
        if record_case_id(record) != version.case_id:
            return Outcome(False, "CASE_MISMATCH", "The governance record is for another case.")
        decision = gov.check(record, "export", {"sharing_level": sharing_level, "user_id": grantee[:80]}, profile, now=to_datetime(at))
        if not decision.allowed:
            return Outcome(False, "GATE_DENIED", decision.message, record=decision.code.value if decision.code else decision.verdict.value)
        token_hash = sha256_text(token) if link and token is not None else None
        try:
            share = ShareGrant(
                grant_id=grant_id,
                case_id=version.case_id,
                kind="link" if link else "named",
                grantee=("link:" + token_hash[:16]) if token_hash else grantee,
                flags=tuple(flags),
                version_id=version.version_id,
                profile="partner_share",
                granted_by=actor,
                granted_at=at,
                expires_at=expires_at,
                attestation_id=attestation_id,
                token_hash=token_hash,
                gate_verdict=decision.verdict.value,
            )
        except ValidationError as error:
            return Outcome(False, "BAD_GRANT", "The grant is not valid: " + str(error.errors(include_input=False)[0].get("msg", "invalid"))[:120])
        self._grants[grant_id] = share
        if self._audit is not None:
            self._audit.append(
                "share.grant",
                actor=actor,
                case_id=share.case_id,
                at=at,
                version_id=share.version_id,
                detail={"grant_id": grant_id, "kind": share.kind, "expires_at": expires_at.replace(":", "-")},
            )
        return Outcome(True, "OK", "Share created. Nothing was sent: tell the collaborator yourself.", record=share)

    def get(self, grant_id: str) -> ShareGrant:
        return self._grants[grant_id]

    def grants_for(self, case_id: str) -> tuple[ShareGrant, ...]:
        return tuple(g for g in self._grants.values() if g.case_id == case_id)

    # ------------------------------------------------------------------------------------------------------------------ revocation

    def revoke(self, grant_id: str, *, actor: str, role: str, at: str) -> Outcome:
        """Revoke a grant. It holds on the next request."""
        if not allowed("share_grant_revoke", role):
            return Outcome(False, "ROLE_NOT_ALLOWED", "Only the owner can grant or revoke a share.")
        if grant_id not in self._grants:
            return Outcome(False, "UNKNOWN_GRANT", "No such grant.")
        if grant_id in self._revoked:
            return Outcome(False, "ILLEGAL_TRANSITION", "The grant is already revoked.")
        self._revoked[grant_id] = at
        share = self._grants[grant_id]
        if self._audit is not None:
            self._audit.append("share.revoke", actor=actor, case_id=share.case_id, at=at, version_id=share.version_id, detail={"grant_id": grant_id})
        return Outcome(True, "OK", "Share revoked.")

    def revoke_link_grants(self, version_id: str, *, actor: str, at: str) -> tuple[str, ...]:
        """Revoke every live link grant on a version (used when a version is withdrawn). Returns the grant ids revoked."""
        done = []
        for grant_id, share in sorted(self._grants.items()):
            if share.version_id == version_id and share.kind == "link" and grant_id not in self._revoked:
                self._revoked[grant_id] = at
                done.append(grant_id)
                if self._audit is not None:
                    self._audit.append("share.revoke", actor=actor, case_id=share.case_id, at=at, version_id=version_id, detail={"grant_id": grant_id})
        return tuple(done)

    # ----------------------------------------------------------------------------------------------------------------------- viewing

    def view(self, grant_id: str, *, presenter: str, at: str, version: DossierVersion, items: Sequence[S15Item]) -> Outcome:
        """Open a share. `presenter` is the grantee's principal id, or the bearer token for a link grant. Refusals are coded and nothing is logged.

        Checked on every request, in this order: the grant exists, it is not revoked, it has not expired, the presenter is the grantee (or the token
        matches), and the version is the pinned one (there is no "follow latest"). A success is logged as a `share.view` row.
        """
        share = self._grants.get(grant_id)
        if share is None:
            return Outcome(False, "UNKNOWN_GRANT", "No such share.")
        if grant_id in self._revoked:
            return Outcome(False, "REVOKED", "This share was revoked.")
        if seconds_between(share.expires_at, at) >= 0:
            return Outcome(False, "EXPIRED", "This share has expired.")
        if seconds_between(share.granted_at, at) < 0:
            return Outcome(False, "NOT_YET_VALID", "This share is not valid yet.")
        if share.kind == "link":
            if sha256_text(presenter) != share.token_hash:
                return Outcome(False, "NOT_THE_GRANTEE", "This link is not valid.")
        elif presenter != share.grantee:
            return Outcome(False, "NOT_THE_GRANTEE", "This share belongs to someone else.")
        if version.version_id != share.version_id or version.case_id != share.case_id:
            return Outcome(False, "VERSION_NOT_PINNED", "A share shows only the version it was pinned to; a later version needs a new share.")
        keys = {item.key() for item in items}
        if keys != {entry.item_key for entry in version.manifest} or any(
            item.digest() != entry.item_hash for item, entry in zip(sorted(items, key=lambda i: i.key()), version.manifest)
        ):
            return Outcome(False, "ITEMS_DO_NOT_MATCH_VERSION", "The items do not match the pinned version, so nothing is shown.")
        view = ShareView(
            grant_id=grant_id,
            version_id=share.version_id,
            content_sha256=version.content_sha256,
            watermark=f"{share.grantee} {version.content_sha256[:16]}",
            notice=RUO_NOTICE,
            items=tuple(export_view(item) for item in sorted(items, key=lambda i: i.key())),
            attributions=attribution_lines(tuple(items)),
            expires_at=share.expires_at,
        )
        self._views.append(ViewRecord(grant_id=grant_id, at=at, version_id=share.version_id, content_sha256=version.content_sha256))
        if self._audit is not None:
            self._audit.append("share.view", actor=share.grantee, case_id=share.case_id, at=at, version_id=share.version_id, detail={"grant_id": grant_id})
        return Outcome(True, "OK", "Shared view opened.", record=view)

    def views(self, grant_id: Optional[str] = None) -> tuple[ViewRecord, ...]:
        return tuple(v for v in self._views if grant_id is None or v.grant_id == grant_id)

    def is_active(self, grant_id: str, at: str) -> bool:
        share = self._grants.get(grant_id)
        return share is not None and grant_id not in self._revoked and seconds_between(share.granted_at, at) >= 0 and seconds_between(share.expires_at, at) < 0

    @property
    def stored_text(self) -> str:
        """Everything the registry holds, as one canonical string (used by the tests to prove that no token and no note text is stored)."""
        from genoarch_schema import canonical_json

        return canonical_json(
            {"grants": [g.model_dump(mode="json") for g in self._grants.values()], "revoked": self._revoked, "views": [v.__dict__ for v in self._views]}
        )
