"""The SF6 amendment of the run seal: the policy stamp and one run.start per child (task SX2-06, the part R12 left out; OWNER SX2-D1).

DEFAULT_ASSUMED SX2-D1(b): the run seal and its advisory lookup are the R1 slice (12 h). The SX2 conflicts table (row "SX1, F6a") says: ``RunRecord`` gains
``settings_tried`` counted over ``run.start`` rows; SX1 does not say whether it is stamped or computed on read, so a seal could drift. The resolution is
"one SF6 edit with SX2-06; stamp the count at completion; one ``run.start`` per child (retries add none)".

What exists. ``genoarch_replay.compute_record_hash`` covers the run id, status, the hash of ``request``, the stage hashes, the pins and the environment. The
policy block and ``settings_tried`` that ``genoarch_runpolicy.record_addendum`` returns are top-level fields of the record, outside that hash: changed after
sealing, the record hash stays the same. ``genoarch_replay`` is not edited here (the proposed one-line change is in PATCH_NOTES.md: add a stamp digest to the
hashed parts). This module is the same amendment by import: ``seal_stamped`` writes the stamp into the record before sealing and adds a ``stamp_seal`` block
with a digest of it; ``check_stamp`` recomputes the digest and names every difference. A verifier that calls ``check_stamp`` sees a changed counter even
while the record hash does not.

``RunStartOnce`` is the second half: a child run (and each retry of it) is one policy trial, so the ``run.start`` audit row is written once per child key.
"""

from __future__ import annotations

import copy
from typing import Any, Dict, List, Mapping, Set

from genoarch_replay import compute_record_hash, digest, seal_record
from genoarch_runpolicy import run_start_detail
from genoarch_runpolicy.policy import RunPolicy

from .decisions import label
from .registry import UnifiedAuditLog

STAMP_KEYS = ("policy", "policy_hash", "settings_tried")
STAMP_BLOCK = "stamp_seal"
ALG = "sha256"


def stamp_digest(addendum: Mapping[str, Any]) -> str:
    """The digest of the stamp: the policy as hashed, its hash and the two counters (canonical JSON of ``genoarch_replay``)."""
    tried = addendum["settings_tried"]
    return digest(
        {"policy": addendum["policy"], "policy_hash": addendum["policy_hash"], "settings_tried": {"version": tried["version"], "case": tried["case"]}}
    )


def seal_stamped(record: Mapping[str, Any], addendum: Mapping[str, Any], *, input_class: str) -> Dict[str, Any]:
    """A sealed copy of ``record`` with the stamp. Refuses a stamp key already in the record, and a policy hash that is not the request's ``profile_hash``."""
    for key in STAMP_KEYS:
        if key in record:
            raise ValueError("the record already has a %s field" % key)
        if key not in addendum:
            raise ValueError("the addendum lacks %s" % key)
    request = record.get("request", {})
    if isinstance(request, Mapping) and request.get("profile_hash") not in (None, addendum["policy_hash"]):
        raise ValueError("the policy hash is not the request's profile_hash")
    for name in ("version", "case"):
        value = addendum["settings_tried"].get(name)
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise ValueError("settings_tried.%s is a non-negative integer" % name)
    stamped = copy.deepcopy(dict(record))
    for key in STAMP_KEYS:
        stamped[key] = copy.deepcopy(addendum[key])
    sealed = seal_record(stamped, input_class=input_class)
    sealed[STAMP_BLOCK] = {"alg": ALG, "stamp_digest": stamp_digest(addendum)}
    return sealed


def check_stamp(record: Mapping[str, Any]) -> List[str]:
    """Problem tokens: ``stamp_missing``, ``stamp_block_missing``, ``stamp_digest_mismatch``, ``policy_hash_not_profile_hash``. Empty when the stamp holds."""
    problems: List[str] = []
    if not all(key in record for key in STAMP_KEYS):
        return ["stamp_missing"]
    block = record.get(STAMP_BLOCK)
    if not isinstance(block, Mapping):
        return ["stamp_block_missing"]
    if block.get("stamp_digest") != stamp_digest({k: record[k] for k in STAMP_KEYS}):
        problems.append("stamp_digest_mismatch")
    request = record.get("request", {})
    if isinstance(request, Mapping) and request.get("profile_hash") not in (None, record["policy_hash"]):
        problems.append("policy_hash_not_profile_hash")
    return problems


def record_hash_covers_stamp(record: Mapping[str, Any]) -> bool:
    """True when changing ``settings_tried`` changes ``genoarch_replay.compute_record_hash``. It is False for the shipped hash (the drift risk above)."""
    changed = copy.deepcopy(dict(record))
    tried = dict(changed["settings_tried"])
    tried["version"] = int(tried["version"]) + 1
    changed["settings_tried"] = tried
    return compute_record_hash(changed) != compute_record_hash(record)


class RunStartOnce:
    """Writes the ``run.start`` audit row once per child key. A retry of a child (same key) adds no row, so the settings-tried counter does not move."""

    def __init__(self, log: UnifiedAuditLog) -> None:
        self._log = log
        self._seen: Set[str] = set()

    def start(self, child_key: str, policy: RunPolicy, *, at: str, case_id: str, tier: str, spec: str) -> bool:
        """True when a row was written, False for a retry of a child that already started."""
        if child_key in self._seen:
            return False
        self._log.append("run.start", at=at, actor_type="user", case_id=case_id, **run_start_detail(policy, tier, spec))
        self._seen.add(child_key)
        return True


def labels() -> List[str]:
    """The label this module's output carries."""
    return [label("SX2-D1")]
