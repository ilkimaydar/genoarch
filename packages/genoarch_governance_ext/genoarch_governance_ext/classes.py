"""Data classes C0 to C5, their policy text and the S02 D0 to D3 mapping (SF2 backlog task 1; SF2 section 4.3 table).

NAME CONFLICT, listed in the README: SF1 uses `data_class` C0 to C3 for what a case contains (public, de-identified, coded, identifiable). SF2 section
4.3 uses C0 to C5 for how long each kind of store keeps data. This module is the SF2 vocabulary and calls it a *store class*; the SF1 `data_class` is
never mixed with it (`StoreClass` is a different type from the CGR field).

Everything here is DEFAULT_ASSUMED under D-SF2-3 (retention model, default option C) and D-SF2-4 (PHI posture, default option a): the owner has not decided.
Legal readings are not made here; the policy text is a draft for counsel.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Optional

from .constants import LABEL_DEFAULT_ASSUMED, RESEARCH_USE_NOTICE
from .settings import DEFAULT_SETTINGS, PHI_POSTURES_WITH_WORDING, GovernanceSettings, SettingsError


class StoreClass(str, Enum):
    """The six store classes of SF2 section 4.3."""

    C0 = "C0"
    C1 = "C1"
    C2 = "C2"
    C3 = "C3"
    C4 = "C4"
    C5 = "C5"


@dataclass(frozen=True)
class StoreClassPolicy:
    """One row of the SF2 section 4.3 table, with the days resolved for a settings object."""

    store_class: str
    name: str
    holds: tuple[str, ...]
    r1_keep: str  # the words of the table, "R1" being release R1
    ends_by: str
    keep_days: Optional[int]  # None when nothing is kept beyond a session or at all
    session_minutes: Optional[int]
    server_persisted: bool
    s02_classes: tuple[str, ...]


@dataclass(frozen=True)
class S02Mapping:
    """One S02 data class (D0 to D3, S02 section 4.1) and the store class it falls under."""

    s02_class: str
    store_class: str
    s02_items: str
    basis: str
    status: str  # SPEC_NAMED (SF2 4.3 names the S02 class) or READING_UNVERIFIED (my reading)


S02_MAPPING: tuple[S02Mapping, ...] = (
    S02Mapping("D0", "C0", "raw bytes, filename, header free text", "SF2 4.3 row C0 names S02 D0", "SPEC_NAMED"),
    S02Mapping(
        "D1",
        "C1",
        "variants, genotypes, ROH segments, sketches, chrY records",
        "SF2 4.3 row C1 names S02 D1 (variants, genotypes); the other D1 items are S02 4.1 wording",
        "SPEC_NAMED",
    ),
    S02Mapping("D2", "C2", "S02Report aggregates", "reading: SF2 4.3 row C2 holds outputs and reports; SF2 does not name D2", "READING_UNVERIFIED"),
    S02Mapping(
        "D3",
        "C3",
        "public reference assets, cached",
        "reading: SF2 4.3 row C3 is a cache; SF2 does not name D3, and D3 is public data that is not built from case queries",
        "READING_UNVERIFIED",
    ),
)

# item kind (a token) -> store class. The kinds are the nouns of the SF2 section 4.3 "Holds" column; the token spelling is mine (UNVERIFIED).
ITEM_CLASS: dict[str, str] = {
    "raw_upload": "C0", "filename": "C0", "header_text": "C0",
    "variant": "C1", "genotype": "C1", "m1_key": "C1",
    "casespec": "C2", "output": "C2", "prov_event": "C2", "label": "C2", "report": "C2",
    "api_cache_entry": "C3",
    "audit_event": "C4", "purge_receipt": "C4", "access_approval": "C4",
    "application_log": "C5", "database_log": "C5",
}  # fmt: skip

SERVER_PLACES = ("server",)
SESSION_PLACES = ("browser_memory", "sandbox_memory")
C2_KEEP_DAYS = 30  # SF2 4.3: C2 case content, 30 days in R1
C5_KEEP_DAYS = 30  # SF2 4.3: C5 operations logs, 30 days (A9)
SESSION_MINUTES = 60  # SF2 4.3: C1 ends by "tab close, 1 hour"


def store_class_policy(store_class: str, settings: GovernanceSettings = DEFAULT_SETTINGS) -> StoreClassPolicy:
    """The policy row of one store class, with the C4 days taken from D-SF2-2 (years x 365)."""
    rows = {
        "C0": ("never stored", ("raw uploads", "filenames", "header text"), "none", "sandbox discard", None, None, False),
        "C1": ("session only", ("variants", "genotypes", "M1 keys"), "session", "tab close, 1 hour", None, SESSION_MINUTES, False),
        "C2": ("case content", ("CaseSpec", "outputs", "prov_event", "label", "reports"), "30 days", "purge function", C2_KEEP_DAYS, None, True),
        "C3": ("derived caches", ("api_cache entries built from case queries",), "at most C2", "purge or TTL", C2_KEEP_DAYS, None, True),
        "C4": (
            "governance",
            ("audit chain", "receipts", "approvals"),
            "%d years (my pick)" % settings.chain_retention_years,
            "archive prefix after anchor",
            settings.chain_retention_years * 365,
            None,
            True,
        ),
        "C5": ("operations logs", ("application and database logs, no bodies",), "30 days (A9)", "expiry", C5_KEEP_DAYS, None, True),
    }
    if store_class not in rows:
        raise KeyError("unknown store class")
    name, holds, keep, ends, days, minutes, persisted = rows[store_class]
    s02 = tuple(m.s02_class for m in S02_MAPPING if m.store_class == store_class)
    return StoreClassPolicy(store_class, name, holds, keep, ends, days, minutes, persisted, s02)


def all_store_classes(settings: GovernanceSettings = DEFAULT_SETTINGS) -> tuple[StoreClassPolicy, ...]:
    """C0 to C5 in order."""
    return tuple(store_class_policy(c.value, settings) for c in StoreClass)


def store_class_for_s02(s02_class: str) -> str:
    """The store class of an S02 data class. Raises KeyError for a name that is not D0 to D3 (nothing is guessed)."""
    for mapping in S02_MAPPING:
        if mapping.s02_class == s02_class:
            return mapping.store_class
    raise KeyError("unknown S02 class")


def classify(kind: str) -> str:
    """The store class of an item kind. Raises KeyError for an unknown kind: an unclassified item is never stored (fail closed)."""
    return ITEM_CLASS[kind]


@dataclass(frozen=True)
class StoreDecision:
    """The answer to "may this item be kept there": allowed or not, a SF2 section 2 code when not, and a plain reason."""

    allowed: bool
    code: Optional[str]
    reason: str
    store_class: Optional[str]
    keep_days: Optional[int]
    conditions: tuple[str, ...] = ()


def _no(reason: str, store_class: Optional[str] = None) -> StoreDecision:
    return StoreDecision(False, "not_permitted", reason, store_class, None)


def check_store(
    kind: str,
    where: str,
    *,
    ttl_days: Optional[int] = None,
    controlled_access: bool = False,
    settings: GovernanceSettings = DEFAULT_SETTINGS,
) -> StoreDecision:
    """May an item of this kind be kept in this place for this long? Unknown kinds and places are refused.

    `where` is one of server, browser_memory, sandbox_memory, local_bundle. A controlled-access case keeps nothing on the platform unless
    D-SF2-7 is `host_with_attestation` (default: refuse).
    """
    if kind not in ITEM_CLASS:
        return _no("the item kind is not classified, so it is not stored")
    if where not in (*SERVER_PLACES, *SESSION_PLACES, "local_bundle"):
        return _no("the place is not one the policy knows")
    if not isinstance(controlled_access, bool) or (ttl_days is not None and (not isinstance(ttl_days, int) or isinstance(ttl_days, bool) or ttl_days < 0)):
        return _no("the request is malformed")
    store_class = ITEM_CLASS[kind]
    policy = store_class_policy(store_class, settings)
    if controlled_access and where in SERVER_PLACES and settings.controlled_access != "host_with_attestation":
        return _no("controlled-access data is not kept on the platform (D-SF2-7)", store_class)
    if store_class == "C0":
        if where == "sandbox_memory":
            return StoreDecision(True, None, "sandbox only, discarded at the end of the job", store_class, None, ("discard_at_job_end",))
        return _no("never stored: raw uploads, filenames and header text stay in the sandbox", store_class)
    if store_class == "C1":
        if where in SESSION_PLACES:
            return StoreDecision(True, None, "session only", store_class, None, ("session_max_minutes=%d" % SESSION_MINUTES,))
        if where == "local_bundle":
            return StoreDecision(True, None, "a bundle the user holds, made by the user", store_class, None, ("user_initiated_export_with_user_held_key",))
        return _no("session only: not kept on the server", store_class)
    if where in SESSION_PLACES or where == "local_bundle":
        return StoreDecision(True, None, "not kept by the platform", store_class, None)
    days = policy.keep_days
    assert days is not None  # C2 to C5 all have days
    if ttl_days is not None and ttl_days > days:
        return _no("requested %d days, the class keeps at most %d" % (ttl_days, days), store_class)
    return StoreDecision(True, None, "kept on the server until the timer ends", store_class, days, ("purge_after_days=%d" % days,))


POLICY_NOTICE_PHI_A = (
    "Do not enter information that identifies a person. The hosting terms read for this plan bar protected health information "
    "without a signed agreement, so identifiable data is kept to a minimum and raw uploads are discarded in the sandbox. "
    "Counsel has not reviewed this wording."
)


def policy_markdown(settings: GovernanceSettings = DEFAULT_SETTINGS) -> str:
    """The policy text of the six classes and the S02 mapping as Markdown, byte-stable. Only D-SF2-4 option a has wording in the spec."""
    if settings.phi_posture not in PHI_POSTURES_WITH_WORDING:
        raise SettingsError("SF2 gives no notice wording for this PHI posture (D-SF2-4 b or c); the owner supplies it")
    lines = [
        "# Data classes and retention (policy text, plan v1 draft)",
        "",
        RESEARCH_USE_NOTICE,
        "",
        "Status: %s under D-SF2-3 option %s, D-SF2-4 option %s and D-SF2-2 (%d years). The owner has not decided; a person reviews this text before use."
        % (LABEL_DEFAULT_ASSUMED, settings.case_retention_model, settings.phi_posture, settings.chain_retention_years),
        "",
        "| Class | Name | Holds | Kept in release R1 | Ends by | Days |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for row in all_store_classes(settings):
        days = "-" if row.keep_days is None else str(row.keep_days)
        lines.append("| %s | %s | %s | %s | %s | %s |" % (row.store_class, row.name, "; ".join(row.holds), row.r1_keep, row.ends_by, days))
    lines += ["", "## S02 data classes", "", "| S02 class | Store class | S02 items | Basis | Status |", "| --- | --- | --- | --- | --- |"]
    for m in S02_MAPPING:
        lines.append("| %s | %s | %s | %s | %s |" % (m.s02_class, m.store_class, m.s02_items, m.basis, m.status))
    lines += ["", "## Notice (D-SF2-4 option a)", "", POLICY_NOTICE_PHI_A, ""]
    return "\n".join(lines)
