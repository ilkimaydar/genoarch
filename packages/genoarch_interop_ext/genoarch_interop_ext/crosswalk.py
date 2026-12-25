"""Gene and disease crosswalk resource, pinned (SF4 task 5, section 4.3; owner decision D-SF4-2 and a LICENCE flag).

The recommended D-SF4-2 default: the gene key is the HGNC id, with an F4-owned pinned crosswalk to Ensembl, NCBI Gene and UniProt; a disease CURIE is kept
as given, with a MONDO cross-reference (many to many). The other listed options are built as a key switch (`identifier_policy`): Ensembl as the gene key, or
MONDO as the disease key. Public REST validation is not built.

The table is read from a document the caller passes; the only document in this repository is a SYNTHETIC fixture whose identifiers are plainly fake. The
licence of every source is recorded per source and stays UNVERIFIED unless SF4 section 3 states it (MONDO, CC BY 4.0 per L02A-08, not re-read here). No
network, no download, no account. The identifier shapes are this package's pick (UNVERIFIED against each source's own documentation).
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Optional

from genoarch_resources import LicenceClass, Pin
from genoarch_schema import canonical_bytes

from .common import SYNTHETIC_NOTICE, abstention
from .settings import DEFAULT_SETTINGS, Settings

SHAPES = {
    "hgnc_id": re.compile(r"HGNC:[0-9]{1,7}"),
    "ensembl_gene_id": re.compile(r"ENSG[0-9]{11}"),
    "ncbi_gene_id": re.compile(r"[0-9]{1,9}"),
    "uniprot_accession": re.compile(r"(?:[OPQ][0-9][A-Z0-9]{3}[0-9]|[A-NR-Z][0-9](?:[A-Z][A-Z0-9]{2}[0-9]){1,2})"),
    "mondo_id": re.compile(r"MONDO:[0-9]{7}"),
    "disease_curie": re.compile(r"(?:MIM:[0-9]{6}|Orphanet:[0-9]{1,7}|MONDO:[0-9]{7}|DECIPHER:[0-9]{1,6})"),
}
GENE_FIELDS = ("hgnc_id", "ensembl_gene_id", "ncbi_gene_id", "uniprot_accession")
TARGETS = ("ensembl_gene_id", "ncbi_gene_id", "uniprot_accession")
# (source, licence class, reading). Only MONDO carries a reading, taken from SF4 section 3; every other source is UNKNOWN until a person reads its terms.
SOURCE_LICENCES: tuple[tuple[str, LicenceClass, str], ...] = (
    ("HGNC", LicenceClass.UNKNOWN, "UNVERIFIED"),
    ("Ensembl", LicenceClass.UNKNOWN, "UNVERIFIED"),
    ("NCBI Gene", LicenceClass.UNKNOWN, "UNVERIFIED"),
    ("UniProt", LicenceClass.UNKNOWN, "UNVERIFIED"),
    ("MONDO", LicenceClass.OPEN_CC_BY, "as listed in SF4 section 3 (L02A-08), not re-read"),
    ("OMIM", LicenceClass.UNKNOWN, "UNVERIFIED; A10 section 4.1 lists it as restricted, so ids only"),
)
CROSSWALK_CODES = {
    "E_XW_FORMAT": "the crosswalk document is not in the expected shape",
    "E_XW_SHAPE": "an identifier does not have the shape of its system",
    "E_XW_DUPLICATE": "a key appears twice in the crosswalk",
    "E_XW_NO_MAPPING": "the crosswalk has no mapping for this identifier",
    "E_XW_PIN_MISMATCH": "the table does not match its pin",
}


class CrosswalkError(ValueError):
    """A crosswalk document that cannot be loaded; `code` is one of `CROSSWALK_CODES` and the message names no value."""

    def __init__(self, code: str):
        super().__init__(f"{code}: {CROSSWALK_CODES[code]}")
        self.code = code


@dataclass(frozen=True)
class Crosswalk:
    """An immutable, pinned crosswalk. Build it with `from_document`."""

    version: str
    retrieved: str
    source_kind: str
    genes: tuple[Mapping[str, Optional[str]], ...]
    diseases: tuple[tuple[str, tuple[str, ...]], ...]

    @classmethod
    def from_document(cls, doc: Any) -> "Crosswalk":
        """Load and validate a document `{crosswalk_version, retrieved, source_kind, genes[], diseases[]}`. Raises `CrosswalkError`."""
        if not isinstance(doc, Mapping) or not isinstance(doc.get("genes"), list) or not isinstance(doc.get("diseases"), list):
            raise CrosswalkError("E_XW_FORMAT")
        version, retrieved, kind = doc.get("crosswalk_version"), doc.get("retrieved"), doc.get("source_kind")
        if not (isinstance(version, str) and isinstance(retrieved, str) and kind in ("SYNTHETIC", "RECORDED")):
            raise CrosswalkError("E_XW_FORMAT")
        genes: dict[str, Mapping[str, Optional[str]]] = {}
        for row in doc["genes"]:
            if not isinstance(row, Mapping) or set(row) - set(GENE_FIELDS) - {"symbol"}:
                raise CrosswalkError("E_XW_FORMAT")
            clean: dict[str, Optional[str]] = {name: row.get(name) for name in GENE_FIELDS}
            clean["symbol"] = row.get("symbol")
            for name in GENE_FIELDS:
                value = clean[name]
                if value is not None and (not isinstance(value, str) or SHAPES[name].fullmatch(value) is None):
                    raise CrosswalkError("E_XW_SHAPE")
            if clean["hgnc_id"] is None:
                raise CrosswalkError("E_XW_FORMAT")
            if clean["hgnc_id"] in genes:
                raise CrosswalkError("E_XW_DUPLICATE")
            genes[str(clean["hgnc_id"])] = clean
        diseases: dict[str, tuple[str, ...]] = {}
        for row in doc["diseases"]:
            if not isinstance(row, Mapping) or set(row) != {"curie", "mondo"} or not isinstance(row["mondo"], list):
                raise CrosswalkError("E_XW_FORMAT")
            curie, mondo = row["curie"], row["mondo"]
            if not isinstance(curie, str) or SHAPES["disease_curie"].fullmatch(curie) is None:
                raise CrosswalkError("E_XW_SHAPE")
            if any(not isinstance(m, str) or SHAPES["mondo_id"].fullmatch(m) is None for m in mondo):
                raise CrosswalkError("E_XW_SHAPE")
            if curie in diseases:
                raise CrosswalkError("E_XW_DUPLICATE")
            diseases[curie] = tuple(sorted(set(mondo)))
        for name in ("ensembl_gene_id", "ncbi_gene_id", "uniprot_accession"):
            seen = [g[name] for g in genes.values() if g[name] is not None]
            if len(seen) != len(set(seen)):
                raise CrosswalkError("E_XW_DUPLICATE")
        return cls(version, retrieved, str(kind), tuple(genes[k] for k in sorted(genes)), tuple(sorted(diseases.items())))

    def to_document(self) -> dict[str, Any]:
        """The canonical document the pin is computed over."""
        return {
            "crosswalk_version": self.version,
            "retrieved": self.retrieved,
            "source_kind": self.source_kind,
            "genes": [dict(g) for g in self.genes],
            "diseases": [{"curie": c, "mondo": list(m)} for c, m in self.diseases],
        }

    def pin(self, path: str = "crosswalk.json") -> Pin:
        """A checksum pin (`genoarch_resources.Pin`) of the canonical document."""
        data = canonical_bytes(self.to_document())
        return Pin(path=path, sha256=hashlib.sha256(data).hexdigest(), size=len(data))

    def verify_pin(self, pin: Pin) -> bool:
        """True when `pin` equals the pin of this table (same path is not compared)."""
        mine = self.pin(pin.path)
        return mine.sha256 == pin.sha256 and mine.size == pin.size

    def licences(self) -> list[dict[str, str]]:
        """One row per source: name, licence class and the reading (UNVERIFIED unless SF4 section 3 states it)."""
        return [{"source": name, "licence_class": cls.value, "reading": reading} for name, cls, reading in SOURCE_LICENCES]

    def _gene_row(self, hgnc_id: str) -> Optional[Mapping[str, Optional[str]]]:
        return next((g for g in self.genes if g["hgnc_id"] == hgnc_id), None)

    def map_gene(self, hgnc_id: str, target: str) -> dict[str, Any]:
        """Map an HGNC id to `ensembl_gene_id`, `ncbi_gene_id` or `uniprot_accession`: `{"value": ...}` or an abstention (`E_XW_NO_MAPPING`)."""
        row = self._gene_row(hgnc_id) if isinstance(hgnc_id, str) else None
        value = None if row is None or target not in TARGETS else row[target]
        if value is None:
            return {"value": None, "abstention": abstention("E_XW_NO_MAPPING", "no_evidence_found", CROSSWALK_CODES["E_XW_NO_MAPPING"], "supply_crosswalk_row")}
        return {"value": value, "abstention": None, "crosswalk_version": self.version, "source_kind": self.source_kind}

    def gene_key(self, hgnc_id: str, settings: Settings = DEFAULT_SETTINGS) -> dict[str, Any]:
        """The key under which a gene is stored: the HGNC id by default (D-SF4-2), or its Ensembl id under `ensembl_gene_key`."""
        settings.require("D-SF4-2")
        labels = settings.label("D-SF4-2")
        if settings.identifier_policy == "ensembl_gene_key":
            mapped = self.map_gene(hgnc_id, "ensembl_gene_id")
            return {"key": mapped["value"], "system": "ensembl", "abstention": mapped["abstention"], "default_assumed": labels}
        known = self._gene_row(hgnc_id) is not None
        return {
            "key": hgnc_id if known else None,
            "system": "hgnc",
            "abstention": None if known else self.map_gene(hgnc_id, "ensembl_gene_id")["abstention"],
            "default_assumed": labels,
        }

    def disease_key(self, curie: str, settings: Settings = DEFAULT_SETTINGS) -> dict[str, Any]:
        """The disease key: the CURIE as given, with its MONDO cross-references; under `mondo_disease_key` the key is the MONDO id when exactly one exists."""
        settings.require("D-SF4-2")
        labels = settings.label("D-SF4-2")
        mondo = dict(self.diseases).get(curie) if isinstance(curie, str) else None
        if mondo is None:
            return {
                "key": None,
                "mondo": [],
                "abstention": abstention("E_XW_NO_MAPPING", "no_evidence_found", CROSSWALK_CODES["E_XW_NO_MAPPING"], "supply_crosswalk_row"),
                "default_assumed": labels,
            }
        if settings.identifier_policy == "mondo_disease_key":
            if len(mondo) == 1:
                return {"key": mondo[0], "mondo": list(mondo), "abstention": None, "default_assumed": labels}
            return {
                "key": None,
                "mondo": list(mondo),
                "abstention": abstention("E_XW_NO_MAPPING", "ambiguous_mapping", "the CURIE maps to no MONDO id or to several", "choose_mondo_id"),
                "default_assumed": labels,
            }
        return {"key": curie, "mondo": list(mondo), "abstention": None, "default_assumed": labels}


def is_synthetic(doc: Mapping[str, Any]) -> bool:
    """True when a document carries the exact synthetic notice (the loader does not require it, since a recorded table has none)."""
    return doc.get("synthetic_notice") == SYNTHETIC_NOTICE


def gene_keys(crosswalk: Crosswalk, hgnc_ids: Sequence[str], settings: Settings = DEFAULT_SETTINGS) -> list[dict[str, Any]]:
    """`Crosswalk.gene_key` for a list of ids, in the given order."""
    return [crosswalk.gene_key(h, settings) for h in hgnc_ids]


__all__ = ["CROSSWALK_CODES", "GENE_FIELDS", "SHAPES", "SOURCE_LICENCES", "TARGETS", "Crosswalk", "CrosswalkError", "gene_keys", "is_synthetic"]
