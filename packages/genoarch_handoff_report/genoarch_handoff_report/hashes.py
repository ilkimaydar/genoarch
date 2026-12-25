"""One hash function, the prefix rule and digest field names (IFC02 adapters AD13, AD18 and AD29; theme TH11; rows IF02-061, IF02-098, IF02-102, IF02-116).

Every digest the platform stores is the `genoarch_dag` canonical SHA-256 (UTF-16 key order, ECMAScript numbers). The two older recipes (`json.dumps` with sorted
keys in the SX1 and SL11 reference code) differ for floats such as 1.0 and for characters above the basic plane, so a record has one digest only if it goes
through `canonical_hash`. Envelope and stage hashes are bare hexadecimal; spec and content hashes carry `sha256:`; the prefix is added or removed at the edge.
"""

from __future__ import annotations

import hashlib
import json
import re
from typing import Any, Mapping, Optional

from genoarch_dag.hashing import sha256_hex as _dag_sha256_hex

from .codes import HandoffRefusal
from .picks import DEFAULT_PICKS, Picks, default_assumed

_HEX64 = re.compile(r"^[0-9a-f]{64}$")
RISKY_NAME = re.compile(r"(api|key|secret|token|password|auth|credential|access)", re.IGNORECASE)
POLICY_UNHASHED = ("policy_name",)  # SX1 section 2: the name is not hashed


def bare(digest: str) -> str:
    """The digest without a `sha256:` prefix."""
    return digest[7:] if digest.startswith("sha256:") else digest


def prefixed(digest: str) -> str:
    """The digest with a `sha256:` prefix (added only when missing)."""
    return digest if digest.startswith("sha256:") else "sha256:" + digest


def check_hex(digest: Any) -> str:
    """The digest unchanged when, prefix aside, it is 64 lower-case hexadecimal characters; otherwise `HR-HASH-FORM`."""
    if not isinstance(digest, str) or _HEX64.match(bare(digest)) is None:
        raise HandoffRefusal("HR-HASH-FORM")
    return digest


@default_assumed("TH11")
def canonical_hash(obj: Any) -> str:
    """The bare 64-hex digest of an object in the one canonical form (`genoarch_dag.hashing`). DEFAULT_ASSUMED TH11."""
    try:
        return _dag_sha256_hex(obj)
    except (TypeError, ValueError):
        raise HandoffRefusal("HR-HASH-INPUT") from None


def policy_hash(policy: Mapping[str, Any]) -> str:
    """The SX1 `policy_hash`: the canonical digest of the policy with its name dropped, bare hex. Renaming a policy keeps its hash."""
    return canonical_hash({key: value for key, value in policy.items() if key not in POLICY_UNHASHED})


def legacy_json_dumps_hash(obj: Any) -> str:
    """The older recipe of the SX1 and SL11 reference code (sorted keys, compact, ASCII). Kept only to show where it differs from `canonical_hash`."""
    return hashlib.sha256(json.dumps(obj, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()


def same_digest_both_recipes(obj: Any) -> bool:
    """True when the legacy recipe and the canonical one agree for this object (they do not for 1.0 or 1e-07, nor for some non-basic-plane keys)."""
    return legacy_json_dumps_hash(obj) == canonical_hash(obj)


@default_assumed("TH11")
def rename_digest_fields(obj: Any, picks: Picks = DEFAULT_PICKS) -> Any:
    """A copy of a record tree in which each hash-valued `*_key` field has a name the secret scan accepts. DEFAULT_ASSUMED TH11.

    The table is `picks.digest_renames` (`item_key` to `item_digest`, `hypothesis_key` to `hypothesis_hash`, the name IMP34 already ships). A name that is
    not in
    the table is left alone; `shield_risky_names` finds what is left.
    """
    if isinstance(obj, Mapping):
        return {picks.digest_renames.get(str(key), key): rename_digest_fields(value, picks) for key, value in obj.items()}
    if isinstance(obj, list):
        return [rename_digest_fields(value, picks) for value in obj]
    return obj


def shield_risky_names(obj: Any, path: str = "") -> list[str]:
    """Paths of fields whose name contains api, key, secret, token, password, auth, credential or access and whose value is a long hexadecimal text.

    This is a stand-in for the repository's secret scan (it fires on such a name with a high-entropy value of 10 or more characters); it is not the scan.
    """
    found: list[str] = []
    if isinstance(obj, Mapping):
        for key, value in obj.items():
            here = f"{path}/{key}"
            if isinstance(value, str) and len(value) >= 32 and re.fullmatch(r"(sha256:)?[0-9a-f]+", value) and RISKY_NAME.search(str(key)):
                found.append(here)
            found.extend(shield_risky_names(value, here))
    elif isinstance(obj, list):
        for index, value in enumerate(obj):
            found.extend(shield_risky_names(value, f"{path}[{index}]"))
    return found


def one_digest(obj: Any, claimed: Optional[str]) -> bool:
    """True when a digest that a record claims equals the canonical one of the object (prefix ignored)."""
    return claimed is not None and bare(claimed) == canonical_hash(obj)


__all__ = [
    "POLICY_UNHASHED",
    "RISKY_NAME",
    "bare",
    "canonical_hash",
    "check_hex",
    "legacy_json_dumps_hash",
    "one_digest",
    "policy_hash",
    "prefixed",
    "rename_digest_fields",
    "same_digest_both_recipes",
    "shield_risky_names",
]
