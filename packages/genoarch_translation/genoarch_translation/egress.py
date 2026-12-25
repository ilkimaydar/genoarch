"""Outbound guard on ``egress.send(payload, dest)`` (SB12 section 4.1 item 2, SF3 E1).

A payload may hold only the ten ``OutboundKey`` keys. Each value is an identifier, a short term or an integer, and none may match a variant,
HGVS, rsID, structure-string or long-sequence pattern. Case ids, phenotypes, ages, variants and free text have no key, so they cannot leave.
A refusal raises ``OutboundRefused`` (message ``SB12-REFUSE-OUTBOUND``) and sends nothing; each sent query is recorded as ``Outbound`` with the
SHA-256 of its payload. The package has no network client: ``Egress`` records the query and, only if a transport was injected, hands it over.
The default transport refuses unless ``GENOARCH_ALLOW_NETWORK=1`` and even then names the missing live client.
"""

from __future__ import annotations

import os
import re
from typing import Any, Callable, List, Mapping, Optional, Tuple

from . import texts
from .keys import digest
from .models import Outbound
from .vocab import OUTBOUND_KEYS

# Variant strings: chromosome-position-ref-alt, genomic substitutions, HGVS fragments, RefSeq accessions, rsIDs (S15 reference VARIANT_RE and SB12 rules)
VARIANT_RE = re.compile(r"\b(?:chr)?(?:[0-9]{1,2}|[XYM])-\d{4,}-[ACGT]+-[ACGT]+\b|\bg\.\d+[ACGT]*>[ACGT]\b")
HGVS_RE = re.compile(
    r"\b[cgmnp]\.\s?[\d_*+-]+(?:[ACGT]+>[ACGT]+|del|dup|ins|delins|fs|Ter|\*)\w*"
    r"|\bp\.[A-Z][a-z]{2}\d+[A-Z][a-z]{2}\b|\b(?:NM|NP|NC|NR|XM)_\d+(?:\.\d+)?\b|\brs\d{4,}\b"
)
SEQUENCE_RE = re.compile(r"\b[ACGTUacgtu]{12,}\b|\b[ACDEFGHIKLMNPQRSTVWY]{20,}\b")
ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9:._/-]{0,63}$")
TERM_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 ,;:()'./+-]{0,119}$")
TOKEN_RE = re.compile(r"^[A-Za-z0-9_=-]{1,256}$")
SHAPES = {
    "gene_symbol": ID_RE,
    "disease_id": ID_RE,
    "drug_id": ID_RE,
    "nct_id": ID_RE,
    "opportunity_number": ID_RE,
    "status_filter": ID_RE,
    "disease_term": TERM_RE,
    "keyword": TERM_RE,
    "page_token": TOKEN_RE,
}
MAX_PAGE_SIZE = 1000  # my pick: the largest page size a payload may ask for


class OutboundRefused(PermissionError):
    """Raised when a payload holds a field that may not leave the platform; carries the key and the reason, never the value."""

    def __init__(self, key: str, reason: str) -> None:
        super().__init__(texts.SB12_REFUSALS["SB12-REFUSE-OUTBOUND"].format(key=key))
        self.key = key
        self.reason = reason


class NetworkRefusedError(RuntimeError):
    """The default transport was asked to send."""


def outbound_findings(payload: Mapping[str, Any]) -> List[Tuple[str, str]]:
    """``[(key, reason)]`` for every field that may not leave: key not in the closed list, a value of the wrong shape, a variant or a sequence."""
    bad: List[Tuple[str, str]] = []
    for key, value in payload.items():
        if key not in OUTBOUND_KEYS:
            bad.append((str(key), "key_not_allowed"))
            continue
        for item in value if isinstance(value, list) else [value]:
            if key == "page_size":
                if not (isinstance(item, int) and not isinstance(item, bool) and 1 <= item <= MAX_PAGE_SIZE):
                    bad.append((key, "value_shape"))
            elif not isinstance(item, str):
                bad.append((key, "value_shape"))
            elif VARIANT_RE.search(item) or HGVS_RE.search(item):
                bad.append((key, "variant_string_in_value"))
            elif SEQUENCE_RE.search(item):
                bad.append((key, "sequence_in_value"))
            elif not SHAPES[key].fullmatch(item):
                bad.append((key, "value_shape"))
    return bad


def query_digest(payload: Mapping[str, Any]) -> str:
    """The digest recorded for one sent query."""
    return digest(dict(payload))


def default_transport(dest: str, payload: Mapping[str, Any]) -> None:
    """Refuses: no live client exists in this package, and a network call needs ``GENOARCH_ALLOW_NETWORK=1`` besides."""
    if os.environ.get("GENOARCH_ALLOW_NETWORK") != "1":
        raise NetworkRefusedError("network access is off; set GENOARCH_ALLOW_NETWORK=1 and inject a transport to send")
    raise NetworkRefusedError("this package has no live client; inject a transport")


class Egress:
    """The single exit of the platform for the six blocks. ``send`` guards, records and (if a transport was injected) hands the query over."""

    def __init__(self, transport: Optional[Callable[[str, Mapping[str, Any]], Any]] = None) -> None:
        self._transport = transport
        self.sent: List[Outbound] = []

    def send(self, payload: Mapping[str, Any], dest: str) -> Outbound:
        bad = outbound_findings(payload)
        if bad:
            raise OutboundRefused(*bad[0])
        record = Outbound(dest=dest, keys=sorted(payload), query_sha256=query_digest(payload))
        if self._transport is not None:
            self._transport(dest, dict(payload))
        self.sent.append(record)
        return record
