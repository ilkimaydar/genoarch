"""Amendments: which dimensions a new record version widens, and whether a fresh attestation covers it (SF1 section 4 "Attestation").

"Any widening (egress, retention, models, purposes, sharing, processors, use limits, lower class) needs an attestation newer than the record it
changes; narrowing applies at once." `widened` lists the widened dimensions of two versions; `check_amendment` turns that into a decision.

Beyond the reference gate (each stricter, each tested): the new version must follow the old one in the chain (next version number, its
`prev_hash` is the old `entry_hash`, same case and governance ids); a revoked or closed record is not amended; an attestation dated after `now`
does not count; clearing `controlled_access` and opting in to share-alike evidence (`class_c_evidence`) count as widenings.

Not detected as widening (SF1 does not list them, so they are not guessed here, and counsel may want them): a longer ethics window, consent
elements changed to yes, a different licence mode, operator status, `contains` flags and deployment kind. They are listed in the README.
"""
from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime
from typing import Any, Optional, Union

from genoarch_schema.governance import GovCode, GovernanceRecord

from .clock import aware_utc, system_clock
from .contracts import CLASS_LEVELS, EGRESS_LEVELS, MODEL_USE_LEVELS, Decision, make_allow, make_deny
from .loader import load_record, record_data

RETENTION_LEVELS: dict[str, int] = {"R0": 0, "R1": 1, "R2": 2, "R3": 3}
_TIME = "%Y-%m-%dT%H:%M:%SZ"
RecordLike = Union[GovernanceRecord, Mapping[str, Any]]


def _data(record: RecordLike) -> dict[str, Any]:
    if isinstance(record, GovernanceRecord):
        return record.model_dump(mode="json", by_alias=True)
    if isinstance(record, Mapping):
        return dict(record)
    raise TypeError("a record or a mapping is required")


def widened(old: RecordLike, new: RecordLike) -> list[str]:
    """The dimensions `new` widens relative to `old`, in a fixed order. Works on the data only: it does not check that either record is valid."""
    before, after = _data(old), _data(new)
    found: list[str] = []
    if EGRESS_LEVELS[after["egress_ceiling"]] > EGRESS_LEVELS[before["egress_ceiling"]]:
        found.append("egress_ceiling")
    if MODEL_USE_LEVELS[after["generative_model_use"]] > MODEL_USE_LEVELS[before["generative_model_use"]]:
        found.append("generative_model_use")
    old_ret, new_ret = before["retention"], after["retention"]
    if RETENTION_LEVELS[new_ret["class"]] > RETENTION_LEVELS[old_ret["class"]] or new_ret["purge_after_days"] > old_ret["purge_after_days"]:
        found.append("retention")
    old_uses, new_uses = before["platform_uses"], after["platform_uses"]
    for key in sorted(new_uses):
        if key == "operator_protocol_ref":
            continue
        if key == "sharing_level":
            if new_uses[key] > old_uses[key]:
                found.append("platform_uses.sharing_level")
        elif new_uses[key] is True and old_uses.get(key) is not True:
            found.append("platform_uses." + key)
    if set(after["processors_allowed"]) - set(before["processors_allowed"]):
        found.append("processors_allowed")
    if CLASS_LEVELS[after["data_class"]] < CLASS_LEVELS[before["data_class"]]:
        found.append("data_class_lowered")
    if after["use_limits"] != before["use_limits"]:
        found.append("use_limits_changed")
    if before["controlled_access"] and not after["controlled_access"]:
        found.append("controlled_access_cleared")
    if before["licence"]["class_c_evidence"] == "excluded" and after["licence"]["class_c_evidence"] == "included_by_researcher":
        found.append("class_c_opt_in")
    return found


def _reject(side: str, rejection: Any) -> Decision:
    return make_deny(rejection.code, side + " record: " + rejection.reason, (side, *rejection.details))


def _data_of(raw: Any) -> Optional[dict[str, Any]]:
    """The data of a record that did not load, for the amendment rules that read only a few fields; None when there is nothing to read."""
    if isinstance(raw, GovernanceRecord):
        try:
            return record_data(raw)
        except Exception:  # noqa: BLE001 - an instance built with model_construct may not dump
            return None
    if isinstance(raw, Mapping):
        return dict(raw)
    return None


def _follows(old: Mapping[str, Any], new: Mapping[str, Any]) -> bool:
    """True when `new` is the next version after `old` in the same chain: next number, `prev_hash` equal to the old entry hash, same ids."""
    try:
        return bool(
            new["record_version"] == old["record_version"] + 1
            and new["audit"]["prev_hash"] == old["audit"]["entry_hash"]
            and new["case_id"] == old["case_id"]
            and new["governance_id"] == old["governance_id"]
        )
    except Exception:  # noqa: BLE001 - anything missing or of the wrong type is "does not follow"
        return False


def _has_fresh_attestation(new: Mapping[str, Any], old_created_at: str, now_text: str) -> bool:
    """A live `amendment_widen` attestation made after the old version was created and not after now (not revoked, not expired)."""
    try:
        for item in new["attestations"]:
            if (
                item["scope"] == "amendment_widen"
                and item.get("revoked_at") is None
                and (item.get("expires_at") is None or item["expires_at"] > now_text)
                and old_created_at < item["attested_at"] <= now_text
            ):
                return True
    except Exception:  # noqa: BLE001 - a malformed attestation list never counts as fresh
        return False
    return False


def _check_amendment(old: Any, new: Any, now: Optional[datetime]) -> Decision:
    try:
        moment = aware_utc(now if now is not None else system_clock())
    except ValueError:
        return make_deny(GovCode.GOV_UNKNOWN_ACTION, "the clock value is not a timezone-aware time")
    old_rec, old_rejection = load_record(old)
    if old_rec is None:
        return _reject("old", old_rejection)
    new_rec, new_rejection = load_record(new)
    if new_rec is None and new_rejection is not None and new_rejection.code is GovCode.GOV_HASH_MISMATCH:
        return _reject("new", new_rejection)
    new_data = record_data(new_rec) if new_rec is not None else _data_of(new)
    if new_data is None:
        return _reject("new", new_rejection)
    old_data = record_data(old_rec)
    stamp = new_rec.audit.entry_hash if new_rec is not None else None
    if not _follows(old_data, new_data):
        return make_deny(GovCode.GOV_HASH_MISMATCH, "the new version does not follow the old version in the record chain").stamped(None, stamp)
    if old_rec.status in ("revoked", "closed"):
        return make_deny(GovCode.GOV_NOT_ACTIVE, "a " + old_rec.status + " record cannot be amended").stamped(None, stamp)
    try:
        dimensions = widened(old_data, new_data)
    except Exception:  # noqa: BLE001 - a new version that cannot be compared is not trusted
        dimensions = None
    # The widening rule is judged on the data first, so that a widening with no attestation is reported as that (as the reference gate does) even
    # when the new version also breaks an invariant. An invalid new version is denied in every case: the check below it never allows.
    if dimensions:
        if not _has_fresh_attestation(new_data, old_rec.created_at, moment.strftime(_TIME)):
            extra = ("new_record_also_invalid", *new_rejection.details) if new_rec is None and new_rejection is not None else ()
            reason = "widening needs a fresh human attestation: " + ",".join(dimensions)
            return make_deny(GovCode.GOV_ATTESTATION_REQUIRED, reason, (*dimensions, *extra)).stamped(None, stamp)
    if new_rec is None or dimensions is None:
        details = new_rejection.details if new_rejection is not None else ()
        reason = "new record: it does not load, so it cannot replace the record in force"
        return make_deny(GovCode.GOV_NO_RECORD, reason, ("new", *details)).stamped(None, stamp)
    if not dimensions:
        return make_allow(("narrowing_takes_effect_immediately",)).stamped(None, stamp)
    return make_allow(("widened:" + ",".join(dimensions),)).stamped(None, stamp)


def check_amendment(old: Any, new: Any, *, now: Optional[datetime] = None) -> Decision:
    """Decide whether `new` may replace `old` as the next version of one case's record. Never raises; any failure is a denial."""
    try:
        return _check_amendment(old, new, now)
    except Exception as exc:  # noqa: BLE001 - fail closed
        return make_deny(GovCode.GOV_NO_RECORD, "the gate could not evaluate the amendment (" + type(exc).__name__ + ")")
