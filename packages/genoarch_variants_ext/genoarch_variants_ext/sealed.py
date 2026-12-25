"""S02 task T-13 (flag OWNER, decision D31): the sealed export and import that lets a Step 8 reanalysis use a bundle the user holds.

S02 section 4.1: variants, genotypes and sketches stay in the in-memory vault and are never written to disk or logs, with one exception: an "optional
user-initiated AES-GCM export with a user-held key". Never stored anywhere: the filename, the original sample names (replaced by S1..Sn with a local map) and
unkeyed hashes (any digest is a keyed HMAC with a local key). "chrY records never leave the vault". Section 4 (reanalysis): Step 8 "uses a sealed bundle the
user holds plus public update feeds intersected locally".

Decision D31 (default `DEFAULT_ASSUMED:D31`): build after the T-16 legal review. So `seal` and `open_sealed` refuse unless the settings hold a legal review
record (`Assumptions.legal_review_record`); with no record they raise SEALED_NOT_ENABLED. The record is a reference the owner types, never invented here.

Design, all of it this package's reading (UNVERIFIED):
* The cipher is injected (`Cipher` protocol: `encrypt` and `decrypt` over bytes, with the header as associated data). No cipher ships here: the AES-GCM
  library is not part of this release's environment, and a home-made cipher would be worse than none. Without a cipher, `seal` raises CIPHER_REQUIRED.
* The user-held key is split into two keys by HMAC (one for the cipher, one for the integrity tag); the tag (HMAC-SHA256, via `genoarch_schema`) covers the
  header, the manifest and the ciphertext and is checked before anything is decrypted.
* The manifest holds counts only: no positions, no names, no file name.
* Only pseudonyms `S<number>` are accepted as sample keys; anything else raises SAMPLE_NOT_PSEUDONYM. Records on chrY are dropped and counted.
* The update-feed intersection runs on the opened payload, in memory; the function returns matching ids and counts and sends nothing anywhere.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import re
from collections.abc import Collection, Iterable, Mapping
from typing import Any, Optional, Protocol

from genoarch_schema import hmac_sha256_hex, sha256_hex

from ._common import IngestError, norm_contig
from .assumptions import DEFAULTS, SYNTHETIC_NOTICE, Assumptions, label

SEALED_LABEL = label("D31")
SCHEMA = "genoarch-sealed-bundle/0.1"
_PSEUDONYM = re.compile(r"^S[1-9][0-9]*$")
MIN_KEY_BYTES = 16


class Cipher(Protocol):
    """An authenticated cipher supplied by the caller (for example AES-GCM from a vetted library). It must be deterministic only if the caller wants that."""

    name: str

    def encrypt(self, key: bytes, plaintext: bytes, associated: bytes) -> bytes: ...

    def decrypt(self, key: bytes, ciphertext: bytes, associated: bytes) -> bytes: ...


def _gate(settings: Assumptions) -> None:
    if not settings.legal_review_record:
        raise IngestError("SEALED_NOT_ENABLED", "the sealed export is off until a legal review record is held (decision D31)")


def _subkeys(key: bytes) -> tuple[bytes, bytes]:
    if not isinstance(key, (bytes, bytearray)) or len(key) < MIN_KEY_BYTES:
        raise IngestError("KEY_TOO_SHORT", f"the user-held key must be at least {MIN_KEY_BYTES} bytes")
    return hmac.new(bytes(key), b"seal-cipher", hashlib.sha256).digest(), hmac.new(bytes(key), b"seal-mac", hashlib.sha256).digest()


def export_records(variants: Iterable[Any]) -> tuple[list[dict[str, Any]], int]:
    """Plain records `{id, calls}` from S02 variants (objects with `id`, `contig` and `calls`), chrY dropped; also the count dropped."""
    out: list[dict[str, Any]] = []
    dropped = 0
    for variant in variants:
        if norm_contig(variant.contig).upper() == "Y":
            dropped += 1  # S02 section 4.1: chrY records never leave the vault
            continue
        calls: dict[str, Any] = {}
        for sample, call in variant.calls.items():
            if not _PSEUDONYM.match(sample):
                raise IngestError("SAMPLE_NOT_PSEUDONYM", "samples leave the vault only under the names S1..Sn")
            calls[sample] = {
                "ad": list(call.ad) if call.ad is not None else None,
                "dp": call.dp,
                "gq": call.gq,
                "gt": list(call.gt) if call.gt is not None else None,
            }
        out.append({"calls": calls, "id": variant.id})
    return sorted(out, key=lambda r: r["id"]), dropped


def _canonical(obj: Any) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("ascii")


def seal(
    variants: Iterable[Any],
    report: Mapping[str, Any],
    key: bytes,
    cipher: Optional[Cipher],
    *,
    build: str,
    settings: Assumptions = DEFAULTS,
) -> dict[str, Any]:
    """The sealed bundle (a JSON-ready dictionary). Needs the legal review record (D31), a cipher and a key of at least 16 bytes."""
    _gate(settings)
    if cipher is None:
        raise IngestError("CIPHER_REQUIRED", "no cipher is shipped here; pass an authenticated cipher")
    enc_key, mac_key = _subkeys(key)
    records, dropped = export_records(variants)
    samples = sorted({s for r in records for s in r["calls"]}, key=lambda s: int(s[1:]))
    manifest = {
        "build": build,
        "n_samples": len(samples),
        "n_variants": len(records),
        "n_y_dropped": dropped,
        "report_sha256": sha256_hex(dict(report)),
        "samples": samples,
    }
    header = {"cipher": cipher.name, "mac": "HMAC-SHA256", "schema": SCHEMA}
    associated = _canonical({"header": header, "manifest": manifest})
    ciphertext = cipher.encrypt(enc_key, _canonical({"records": records, "report": dict(report)}), associated)
    body = {"ciphertext_hex": ciphertext.hex(), "header": header, "manifest": manifest}
    return {
        "default_label": SEALED_LABEL,
        "legal_review_record": settings.legal_review_record,
        **body,
        "mac": hmac_sha256_hex(body, mac_key),
        "synthetic_notice": SYNTHETIC_NOTICE,
    }


def open_sealed(bundle: Mapping[str, Any], key: bytes, cipher: Optional[Cipher], *, settings: Assumptions = DEFAULTS) -> dict[str, Any]:
    """Check the tag first, then decrypt. A wrong key, a changed byte anywhere in the covered fields or a different cipher name raises BUNDLE_TAG_MISMATCH."""
    _gate(settings)
    if cipher is None:
        raise IngestError("CIPHER_REQUIRED", "no cipher is shipped here; pass an authenticated cipher")
    enc_key, mac_key = _subkeys(key)
    try:
        body = {"ciphertext_hex": bundle["ciphertext_hex"], "header": bundle["header"], "manifest": bundle["manifest"]}
        expected = hmac_sha256_hex(body, mac_key)
        if not hmac.compare_digest(expected, str(bundle["mac"])):
            raise IngestError("BUNDLE_TAG_MISMATCH", "the integrity tag does not match: wrong key or changed bundle")
        if body["header"].get("cipher") != cipher.name:
            raise IngestError("BUNDLE_CIPHER_MISMATCH", "the bundle was sealed with another cipher")
        plain = cipher.decrypt(enc_key, bytes.fromhex(body["ciphertext_hex"]), _canonical({"header": body["header"], "manifest": body["manifest"]}))
        payload: dict[str, Any] = json.loads(plain.decode("ascii"))
    except (KeyError, TypeError, ValueError) as exc:
        raise IngestError("BUNDLE_MALFORMED", "the bundle is not in the sealed format") from exc
    return payload


def intersect_with_feed(payload: Mapping[str, Any], feed_ids: Collection[str]) -> dict[str, Any]:
    """The variant ids of an opened bundle that also stand in a public update feed (a list of ids), computed here and returned to the caller only."""
    mine = {r["id"] for r in payload["records"]}
    matches = sorted(mine & set(feed_ids))
    return {"matches": matches, "n_bundle": len(mine), "n_feed": len(set(feed_ids)), "n_match": len(matches)}


__all__ = ["MIN_KEY_BYTES", "SCHEMA", "SEALED_LABEL", "Cipher", "export_records", "intersect_with_feed", "open_sealed", "seal"]
