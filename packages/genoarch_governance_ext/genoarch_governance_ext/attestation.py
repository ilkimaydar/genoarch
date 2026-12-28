"""The attestation service logic: human-session write, wording hash, expiry, revocation, widen and narrow (SF1 backlog task 6; SF1 section 4 "Attestation").

This module has no storage and no interface. It builds an attestation in the shape the stored model `genoarch_schema.governance.Attestation` already has
(IFC04 theme TH24: the stored model stays; nothing is added to it), and it builds the next record version when a change needs one.

What it can and cannot do, said once: software cannot tell a true attestation from a false one. It checks that the writer is an interactive human session at
the second sign-in factor (SF2 section 4.1: consent, terms acceptance, sign-off and deletion need a human session and aal2), that the wording hash is
the hash of the wording shown, and that the shape is valid. Keys, scripts and prefilled forms are refused, not downgraded to a warning (SF1 section 7).

DEFAULT_ASSUMED: D-SF1-5, the researcher alone in an interactive session; any other option of D-SF1-5 is refused here, not guessed (the spec gives no second
attester field). The wording texts below are PLACEHOLDERS for the research office and counsel to replace (UNVERIFIED): replacing a text changes its hash.

Spec conflict (README): S08's ConsentAttestation holds `expires_at` as a date; the SF1 record holds it as a UTC date-time. This module follows SF1.
"""

from __future__ import annotations

import copy
import hashlib
import unicodedata
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Callable, Optional

import genoarch_gov as gov
from genoarch_schema import identifier_shape
from genoarch_schema.governance import Attestation

from .settings import DEFAULT_SETTINGS, GovernanceSettings, SettingsError

TIME_FORMAT = "%Y-%m-%dT%H:%M:%SZ"
SCOPES = ("intake", "amendment_widen", "level1_terms", "level2_phenotype_variant")
SESSION_KINDS = ("interactive_human", "api_key", "script", "prefilled_form", "service")
_DRAFT = "DRAFT WORDING FOR COUNSEL REVIEW (UNVERIFIED). "
WORDINGS: dict[tuple[str, int], str] = {
    ("intake", 1): _DRAFT + "I state that the data class, the legal basis reference and the permitted uses I entered are true to the best of my knowledge. "
    "I understand the platform records this statement and cannot check it.",
    ("amendment_widen", 1): _DRAFT
    + "I state that I want the permissions of this case widened as shown and that I may do so. I understand the platform cannot check this.",
    ("level1_terms", 1): _DRAFT
    + "I state that sharing at level 1 is covered by the consent or ethics decision I reference. I understand the platform cannot check this.",
    ("level2_phenotype_variant", 1): _DRAFT
    + "I state that sharing at level 2 is covered by the consent or ethics decision I reference. I understand the platform cannot check this.",
}


@dataclass(frozen=True)
class Session:
    """Who is writing: the kind of session, its sign-in strength and the account id. The service that opens sessions sets these; the caller cannot be
    trusted to."""

    kind: str
    aal: int
    user_id: str


@dataclass(frozen=True)
class AttestationOutcome:
    """An attestation as plain data, or a refusal with the SF2 session code (`needs_human_session`, `needs_mfa`, `not_permitted`) and the GOV_* code."""

    ok: bool
    attestation: Optional[dict[str, Any]]
    code: Optional[str]
    gov_code: Optional[str]
    reason: str


def wording_hash(text: str) -> str:
    """SHA-256 of the exact wording the person saw (Unicode NFC, UTF-8). A different text, even by one character, gives a different hash."""
    return hashlib.sha256(unicodedata.normalize("NFC", text).encode("utf-8")).hexdigest()


def wording_for(scope: str, version: int = 1) -> str:
    """The placeholder wording of a scope and version. An unknown pair raises KeyError (nothing is attested without wording)."""
    return WORDINGS[(scope, version)]


def _refuse(code: str, reason: str) -> AttestationOutcome:
    return AttestationOutcome(False, None, code, "GOV_ATTESTATION_REQUIRED", reason)


def _text(moment: datetime) -> str:
    return gov.aware_utc(moment).strftime(TIME_FORMAT)


def make_attestation(
    session: Session,
    scope: str,
    *,
    attestation_id: str,
    now: datetime,
    consent_basis: str,
    jurisdiction: str,
    ethics_ref: Optional[str],
    wording_version: int = 1,
    wording_text: Optional[str] = None,
    expires_at: Optional[datetime] = None,
    settings: GovernanceSettings = DEFAULT_SETTINGS,
) -> AttestationOutcome:
    """Build one attestation, or refuse. The refusal text never repeats an input value."""
    if settings.who_attests != gov.D_SF1_5.value:
        raise SettingsError("only D-SF1-5 option a (the researcher alone, in an interactive session) is built; the spec gives no second-attester fields")
    if session.kind not in SESSION_KINDS:
        return _refuse("not_permitted", "the session kind is not one the service knows")
    if session.kind != "interactive_human":
        return _refuse("needs_human_session", "an attestation is written by a person in an interactive session, not by a key, a script or a prefilled form")
    if session.aal < 2:
        return _refuse("needs_mfa", "an attestation needs the second sign-in factor")
    if scope not in SCOPES:
        return _refuse("not_permitted", "the scope is not one the record knows")
    try:
        text = wording_text if wording_text is not None else wording_for(scope, wording_version)
        moment = gov.aware_utc(now)
        expiry = None if expires_at is None else gov.aware_utc(expires_at)
    except (KeyError, ValueError):
        return _refuse("not_permitted", "no wording for this scope and version, or a time without a zone")
    if expiry is not None and expiry <= moment:
        return _refuse("not_permitted", "the expiry is not after the attestation time")
    if ethics_ref is not None and identifier_shape(ethics_ref) is not None:
        return _refuse("not_permitted", "the reference looks like a personal identifier")
    data = {
        "attestation_id": attestation_id,
        "attested_by": session.user_id,
        "attested_at": _text(moment),
        "scope": scope,
        "consent_basis": consent_basis,
        "jurisdiction": jurisdiction,
        "ethics_ref": ethics_ref,
        "expires_at": None if expiry is None else _text(expiry),
        "revoked_at": None,
        "statement_sha256": wording_hash(text),
        "wording_version": wording_version,
        "session_kind": "interactive_human",
    }
    try:
        Attestation.model_validate(data)
    except ValueError:
        return _refuse("not_permitted", "the attestation does not fit the stored model (an id, reference or field has the wrong form)")
    return AttestationOutcome(True, data, None, None, "attestation built; it records a statement and does not check it")


def is_live(attestation: Any, now: datetime) -> bool:
    """True when the attestation was made, is not revoked and has not expired at `now`. Anything malformed is not live."""
    try:
        moment = _text(now)
        return bool(
            attestation["attested_at"] <= moment
            and attestation.get("revoked_at") is None
            and (attestation.get("expires_at") is None or attestation["expires_at"] > moment)
            and attestation.get("session_kind") == "interactive_human"
        )
    except Exception:  # noqa: BLE001 - a malformed attestation is never live
        return False


def revoked_copy(attestation: dict[str, Any], now: datetime) -> dict[str, Any]:
    """A copy with `revoked_at` set to `now`. The original is not changed (records are append-only; the revoked copy goes into the next version)."""
    out = copy.deepcopy(attestation)
    if out.get("revoked_at") is None:
        out["revoked_at"] = _text(now)
    return out


@dataclass(frozen=True)
class AmendmentOutcome:
    """The next record version (sealed) when the amendment is allowed, and the gate's decision either way."""

    record: Optional[dict[str, Any]]
    decision: Optional[gov.Decision]
    widened: tuple[str, ...]
    attestation_added: bool
    code: Optional[str] = None
    reason: str = ""


def amend_record(
    old_record: Any,
    mutate: Callable[[dict[str, Any]], None],
    *,
    session: Session,
    now: datetime,
    attestation_id: str,
    consent_basis: str = "explicit_consent",
    ethics_ref: Optional[str] = None,
    jurisdiction: Optional[str] = None,
    wording_version: int = 1,
    settings: GovernanceSettings = DEFAULT_SETTINGS,
) -> AmendmentOutcome:
    """Build version n+1 from `old_record` after `mutate` changed a copy of its data. A widening needs a fresh `amendment_widen` attestation, which
    this adds only
    for an interactive human session at aal2; a narrowing needs none and applies at once. The result is sealed and judged by `genoarch_gov.check_amendment`."""
    try:
        moment = gov.aware_utc(now)
        old = gov.load_or_raise(old_record)
    except (ValueError, gov.RecordRejected):
        return AmendmentOutcome(None, None, (), False, "GOV_NO_RECORD", "the record in force does not load, so it cannot be amended")
    old_data = gov.record_data(old)
    new_data = copy.deepcopy(old_data)
    mutate(new_data)
    new_data["record_version"] = old.record_version + 1
    new_data["created_at"] = _text(moment)
    new_data["audit"] = {"prev_hash": old.audit.entry_hash, "entry_hash": "0" * 64}
    try:
        dimensions = tuple(gov.widened(old_data, new_data))
    except (KeyError, ValueError, TypeError):
        return AmendmentOutcome(None, None, (), False, "GOV_NO_RECORD", "the change cannot be compared with the record in force, so it was not built")
    added = False
    if dimensions:
        outcome = make_attestation(
            session, "amendment_widen", attestation_id=attestation_id, now=moment, consent_basis=consent_basis,
            jurisdiction=jurisdiction or old.jurisdiction, ethics_ref=ethics_ref, wording_version=wording_version, settings=settings,
        )  # fmt: skip
        if not outcome.ok or outcome.attestation is None:
            return AmendmentOutcome(None, None, dimensions, False, outcome.gov_code, outcome.reason)
        new_data["attestations"] = [*new_data["attestations"], outcome.attestation]
        added = True
    try:
        sealed = gov.seal(new_data)
    except ValueError:
        return AmendmentOutcome(None, None, dimensions, added, "GOV_NO_RECORD", "the new version breaks the record schema or an invariant, so it was not built")
    decision = gov.check_amendment(old_record, sealed, now=moment)
    if not decision.allowed:
        return AmendmentOutcome(None, decision, dimensions, added, decision.code.value if decision.code else None, decision.reason)
    return AmendmentOutcome(sealed, decision, dimensions, added)
