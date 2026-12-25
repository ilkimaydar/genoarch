"""Run seal (SX2-06): a hash per stage and a hash over the record, written when a run ends (SX2 section 2 ``RunSeal``, section 4 F6c step 1).

The input is the dictionary form of a ``genoarch_dag`` run record (``RunRecord.to_dict()``). Sealing copies it, stamps ``hash_scope`` and
``stage_hash`` on every stage run and a ``seal`` block on the record; the original is never changed.

* ``stage_hash`` is the SHA-256 of the canonical JSON of the stage run without its own ``stage_hash``.
* ``record_hash`` is the SHA-256 of the canonical JSON of the run id, the status, the hash of the request, the list of stage hashes, the hash of the
  pins and the hash of the environment. SX2 section 4 names "request, stage hashes, pins and environment"; the reference model (``sx2_checks.py``) also
  covers run id and status, and this package follows the reference (listed under spec conflicts in the README).
* ``hash_scope`` says whether a third party can recompute the digests inside a stage: ``public`` for plain SHA-256 runs, ``keyed`` when the run used a
  keyed scheme (HMAC) whose key the account holds. The rule is this package's reading of SX2 section 2 (UNVERIFIED: the spec lists the two values only).
* ``input_class`` (``synthetic``, ``public`` or ``case_derived``) is stamped into the request before hashing, because replay needs to know whether the
  reviewer can hold the input (SX2 section 4 F6c step 3). It is a required argument: the caller states what the input was, and nothing is guessed.

Sealing proves nothing about truth. A person who edits a record can recompute every hash; only the register (``register.py``) says whether the
platform issued the record (SX2 section 4, F6c step 2), and no verdict says "valid".
"""
from __future__ import annotations

import copy
from dataclasses import dataclass
from typing import Any, Dict, Mapping, Tuple

from .canon import ALG, CANON_LABEL, HEX64, digest

INPUT_CLASSES = ("synthetic", "public", "case_derived")
HASH_SCOPES = ("public", "keyed")
KEYED_SCHEMES = ("hmac-sha256",)


class SealError(ValueError):
    """A record that cannot be sealed or read as sealed."""


@dataclass(frozen=True)
class StageSeal:
    """The seal of one stage: its name, its hash and its scope."""

    stage: str
    stage_hash: str
    hash_scope: str


@dataclass(frozen=True)
class RunSeal:
    """SX2 section 2 ``RunSeal``: the record hash with its algorithm and canonical form label, and the stage seals in run order."""

    record_hash: str
    alg: str
    canon: str
    stages: Tuple[StageSeal, ...]

    def to_dict(self) -> Dict[str, Any]:
        return {"alg": self.alg, "canon": self.canon, "record_hash": self.record_hash,
                "stages": [{"stage": s.stage, "stage_hash": s.stage_hash, "hash_scope": s.hash_scope} for s in self.stages]}


def stage_body(stage_run: Mapping[str, Any]) -> Dict[str, Any]:
    """The stage run without its own hash: what ``stage_hash`` covers."""
    return {k: v for k, v in stage_run.items() if k != "stage_hash"}


def compute_stage_hash(stage_run: Mapping[str, Any]) -> str:
    return digest(stage_body(stage_run))


def hash_scope_of(hash_scheme: str) -> str:
    """``keyed`` for a keyed hash scheme, else ``public``."""
    return "keyed" if hash_scheme in KEYED_SCHEMES else "public"


def compute_record_hash(record: Mapping[str, Any]) -> str:
    """The record hash from the record's own fields; the seal block and the plan, ledger and times are not part of it."""
    try:
        parts = {
            "run_id": record["run_id"], "status": record["status"], "request_hash": digest(record["request"]),
            "stage_hashes": [s["stage_hash"] for s in record["stage_runs"]], "pins_hash": digest(record["resource_pins"]),
            "env_hash": digest(record["environment"]),
        }
    except KeyError as err:
        raise SealError(f"the record lacks {err.args[0]!r}") from None
    return digest(parts)


def seal_record(record: Mapping[str, Any], *, input_class: str) -> Dict[str, Any]:
    """Return a sealed copy of ``record``. Raises SealError for an unknown input class, a missing field, or an input class that contradicts the record's."""
    if input_class not in INPUT_CLASSES:
        raise SealError(f"input_class must be one of {INPUT_CLASSES}")
    sealed = copy.deepcopy(dict(record))
    request = sealed.get("request")
    if not isinstance(request, dict) or not isinstance(sealed.get("stage_runs"), list):
        raise SealError("the record needs a request and stage_runs")
    if request.get("input_class", input_class) != input_class:
        raise SealError("the record already states a different input class")
    request["input_class"] = input_class
    scope = hash_scope_of(str(sealed.get("hash_scheme", "sha256")))
    for stage_run in sealed["stage_runs"]:
        stage_run["hash_scope"] = scope
        stage_run.pop("stage_hash", None)
        stage_run["stage_hash"] = compute_stage_hash(stage_run)
    sealed["seal"] = {"alg": ALG, "canon": CANON_LABEL, "record_hash": compute_record_hash(sealed)}
    return sealed


def read_seal(record: Mapping[str, Any]) -> RunSeal:
    """The seal as stored (no recomputation). Raises SealError when the record carries none or a malformed one."""
    block = record.get("seal")
    if not isinstance(block, Mapping) or not isinstance(block.get("record_hash"), str) or not HEX64.fullmatch(block["record_hash"]):
        raise SealError("the record carries no well-formed seal")
    stages = []
    for stage_run in record.get("stage_runs", []):
        stages.append(StageSeal(str(stage_run.get("stage")), str(stage_run.get("stage_hash")), str(stage_run.get("hash_scope"))))
    return RunSeal(block["record_hash"], str(block.get("alg")), str(block.get("canon")), tuple(stages))
