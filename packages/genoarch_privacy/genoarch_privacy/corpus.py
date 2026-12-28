"""The reference corpus the scorer counts against (SF3 sections 4.4 and 6; tasks F3-07 and F3-08).

A corpus is a set of records, each an ancestor-closed set of HPO terms with optional gene symbols and sex, plus a slice of the ontology (ancestors and
organ-system classes) for the terms a request can carry. The scorer never reads a file itself: the caller injects a `CorpusIndex`.

Three ways to get one:

* `load_fixture_corpus()` reads the SYNTHETIC fixture shipped with the package (invented records; `SYNTH-CORPUS-0001` does not exist outside it).
* `load_corpus(path)` reads a JSON file written by `dump_corpus`.
* `build_corpus_from_store(directory, ontology, ...)` samples a local Phenopacket Store extraction, read only. It keeps, per phenopacket, the present HPO
  term ids, the sex letter and the gene symbols of its genomic interpretations, under an opaque id `R000001...`. It copies no file, no identifier, no
  diagnosis, no publication id and no path, and the written index (when you choose to write one) holds nothing else.

Phenopacket Store content is licensed by its own terms (UNVERIFIED here); an index built from it is for local use and is not committed.
"""
from __future__ import annotations

import gzip
import hashlib
import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable, Optional, Union

from .canonical_ import sha256_of
from .data import DATA_DIR
from .fields import HPO_ID, _sex_letter, _walk_symbols

CORPUS_FORMAT = "genoarch-privacy-corpus/1"
HP_ROOT = "HP:0000118"  # Phenotypic abnormality; its children are the organ-system classes used by ladder level g3
FIXTURE_NAME = "synthetic_corpus.json"
FIXTURE_MARKER = "SYNTHETIC_NOT_REAL_DATA"
MAX_RECORDS = 200_000


@dataclass(frozen=True)
class CorpusRecord:
    id: str
    closed: frozenset  # ancestor-closed HPO ids
    own: frozenset  # the record's own terms before closure
    genes: frozenset
    sex: Optional[str]


class SliceOntology:
    """A dictionary-backed ontology slice: ancestor sets and organ-system classes for the terms it knows."""

    def __init__(self, closure: dict[str, Iterable[str]], organs: dict[str, Iterable[str]], source: dict[str, Any]):
        self._closure = {t: frozenset(a) | {t} for t, a in closure.items()}
        self._organs = {t: tuple(sorted(o)) for t, o in organs.items()}
        self.source = source

    def closure_of(self, term_id: str) -> Optional[frozenset]:
        return self._closure.get(term_id)

    def organ_systems_of(self, term_id: str) -> tuple[str, ...]:
        return self._organs.get(term_id, ())

    def to_dict(self) -> dict[str, Any]:
        return {"closure": {t: sorted(a) for t, a in sorted(self._closure.items())}, "organ_systems": {t: list(o) for t, o in sorted(self._organs.items())}}


class IndexOntology:
    """The ontology of the repository's index file (`genoarch-index`): ancestor closure and organ systems, decoded on demand."""

    def __init__(self, hp_numbers: list[int], anc_delta: list[list[int]], parents: list[list[int]], source: dict[str, Any]):
        self._ids = [f"HP:{n:07d}" for n in hp_numbers]
        self._pos = {t: i for i, t in enumerate(self._ids)}
        self._anc = anc_delta
        root = self._pos.get(HP_ROOT)
        self._organ_positions = frozenset(i for i, p in enumerate(parents) if root is not None and root in p)
        self.source = source

    @classmethod
    def from_file(cls, path: Union[str, Path]) -> "IndexOntology":
        raw = Path(path).read_bytes()
        doc = json.loads((gzip.decompress(raw) if raw[:2] == b"\x1f\x8b" else raw).decode("utf-8"))
        if doc.get("format") != "genoarch-index":
            raise ValueError("not a genoarch-index file")
        terms = doc["terms"]
        meta = doc.get("meta", {})
        source = {
            "kind": "genoarch-index",
            "file_sha256": hashlib.sha256(raw).hexdigest(),
            "ontology_version": str(meta.get("ontology_version", "UNKNOWN")),
        }
        return cls(terms["hp"], terms["anc"], terms["par"], source)

    def _positions(self, term_id: str) -> Optional[list[int]]:
        i = self._pos.get(term_id)
        if i is None:
            return None
        out, acc = [], 0
        for step in self._anc[i]:
            acc += step
            out.append(acc)
        return out

    def closure_of(self, term_id: str) -> Optional[frozenset]:
        positions = self._positions(term_id)
        return None if positions is None else frozenset(self._ids[p] for p in positions)

    def organ_systems_of(self, term_id: str) -> tuple[str, ...]:
        positions = self._positions(term_id)
        return () if positions is None else tuple(sorted(self._ids[p] for p in positions if p in self._organ_positions))


@dataclass(frozen=True)
class CorpusIndex:
    """An immutable reference set. `sha256` covers the records and the ontology source, not the order they were read in."""

    corpus_id: str
    corpus_date: str
    source: str
    records: tuple
    ontology: Union[SliceOntology, IndexOntology]
    sha256: str

    @property
    def size(self) -> int:
        return len(self.records)


def _record_digest(records: Iterable[CorpusRecord]) -> list[list[Any]]:
    return sorted([sorted(r.closed), sorted(r.own), sorted(r.genes), r.sex or ""] for r in records)


def make_corpus(corpus_id: str, corpus_date: str, source: str, records: list[CorpusRecord], ontology: Union[SliceOntology, IndexOntology]) -> CorpusIndex:
    """An index over the records, with the content hash that the report carries. `as_of` of a request is checked against `corpus_date`."""
    if len(records) > MAX_RECORDS:
        raise ValueError(f"a corpus holds at most {MAX_RECORDS} records")
    digest = sha256_of({"format": CORPUS_FORMAT, "id": corpus_id, "date": corpus_date, "ontology": ontology.source, "records": _record_digest(records)})
    return CorpusIndex(corpus_id, corpus_date, source, tuple(records), ontology, digest)


def _record(position: int, item: dict[str, Any]) -> CorpusRecord:
    """The record at 0-based `position` from its JSON description."""
    return CorpusRecord(f"R{position + 1:06d}", frozenset(item["closed"]), frozenset(item["own"]), frozenset(item.get("genes", [])), item.get("sex"))


def _check_records(records: Iterable[CorpusRecord]) -> None:
    """Refuse a record that holds more than HPO ids (own terms inside the closed set) and a sex letter or none. The reader and the writer both call this."""
    for rec in records:
        if not all(HPO_ID.match(t) for t in rec.closed) or not rec.own <= rec.closed or rec.sex not in (None, "F", "M"):
            raise ValueError("a corpus record is malformed")


def corpus_from_dict(doc: dict[str, Any]) -> CorpusIndex:
    """Parse the JSON form. Records are given one by one (`records`) or as repeated groups (`groups`: a count and one shared description)."""
    if doc.get("format") != CORPUS_FORMAT:
        raise ValueError("not a genoarch-privacy corpus file")
    onto = doc["ontology"]
    ontology = SliceOntology(onto["closure"], onto["organ_systems"], onto.get("source", {"kind": "slice"}))
    records: list[CorpusRecord] = []
    for item in doc.get("records", []):
        records.append(_record(len(records), item))
    for group in doc.get("groups", []):
        for _ in range(int(group["count"])):
            records.append(_record(len(records), group))
    _check_records(records)
    return make_corpus(doc["corpus_id"], doc["corpus_date"], doc.get("source", ""), records, ontology)


def corpus_to_dict(index: CorpusIndex) -> dict[str, Any]:
    if not isinstance(index.ontology, SliceOntology):
        raise ValueError("only a corpus with an ontology slice can be written; build the slice first (`slice_for`)")
    return {
        "format": CORPUS_FORMAT,
        "corpus_id": index.corpus_id,
        "corpus_date": index.corpus_date,
        "source": index.source,
        "ontology": {**index.ontology.to_dict(), "source": index.ontology.source},
        "records": [{"closed": sorted(r.closed), "own": sorted(r.own), "genes": sorted(r.genes), "sex": r.sex} for r in index.records],
    }


def load_corpus(path: Union[str, Path]) -> CorpusIndex:
    """Read a corpus written by `dump_corpus`."""
    return corpus_from_dict(json.loads(Path(path).read_text(encoding="utf-8")))


def _owner_only(path: Any, flags: int) -> int:
    """Opener for `open`: a file that does not exist yet is created with mode 0o600, readable and writable by its owner only."""
    return os.open(path, flags, 0o600)


def dump_corpus(index: CorpusIndex, path: Union[str, Path]) -> None:
    """Write a corpus that has an ontology slice to a JSON file at a path the caller names (sorted keys, so the same corpus gives the same bytes).

    The file is plain text, for local use. A record that `load_corpus` would refuse is refused here before anything is written. A file that does not exist
    yet is created readable by its owner only; an existing file is overwritten and keeps its mode.
    """
    document = corpus_to_dict(index)
    _check_records(index.records)
    with open(path, "w", encoding="utf-8", newline="\n", opener=_owner_only) as handle:
        handle.write(json.dumps(document, sort_keys=True, separators=(",", ":")))


def slice_for(ontology: Union[SliceOntology, IndexOntology], terms: Iterable[str]) -> SliceOntology:
    """A dictionary slice of `ontology` for the given terms (and their ancestors), so that a built corpus can be written to a file."""
    closure: dict[str, frozenset] = {}
    organs: dict[str, tuple[str, ...]] = {}
    pending = set(terms)
    while pending:
        term = pending.pop()
        if term in closure:
            continue
        found = ontology.closure_of(term)
        if found is None:
            continue
        closure[term] = found
        organs[term] = ontology.organ_systems_of(term)
        pending |= set(found) - set(closure)
    return SliceOntology(closure, organs, dict(ontology.source))


def load_fixture_corpus() -> CorpusIndex:
    """The SYNTHETIC fixture shipped in the package data."""
    doc = json.loads((DATA_DIR / FIXTURE_NAME).read_text(encoding="utf-8"))
    if doc.get("marker") != FIXTURE_MARKER:
        raise ValueError("the corpus fixture lost its SYNTHETIC marker")
    return corpus_from_dict(doc)


# ---- builder ---------------------------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class BuildStats:
    files_seen: int
    files_used: int
    files_skipped: int
    records: int


def build_corpus_from_store(
    directory: Union[str, Path], ontology: Union[SliceOntology, IndexOntology], *, corpus_id: str, corpus_date: str, step: int = 1, limit: Optional[int] = None,
    pattern: str = "*/*.json",
) -> tuple[CorpusIndex, BuildStats]:
    """Sample a local Phenopacket Store extraction (read only) into an index. Every `step`-th file in sorted path order is read, up to `limit` files.

    Only the present HPO term ids, the sex letter and the gene symbols are kept. A file that is not JSON, not a Phenopacket-shaped object, or has no usable
    term is skipped and counted. No path, file name, identifier, diagnosis or publication id is read into the result.
    """
    if step < 1:
        raise ValueError("step is at least 1")
    base = Path(directory)
    files = sorted(base.glob(pattern))[::step]
    if limit is not None:
        files = files[:limit]
    records: list[CorpusRecord] = []
    skipped = 0
    for path in files:
        try:
            doc = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            skipped += 1
            continue
        own: set[str] = set()
        if isinstance(doc, dict) and isinstance(doc.get("phenotypicFeatures"), list):
            for feature in doc["phenotypicFeatures"]:
                node = feature.get("type") if isinstance(feature, dict) and not feature.get("excluded") else None
                if isinstance(node, dict) and isinstance(node.get("id"), str) and HPO_ID.match(node["id"]) and ontology.closure_of(node["id"]) is not None:
                    own.add(node["id"])
        if not own:
            skipped += 1
            continue
        closed: set[str] = set()
        for term in own:
            closed |= ontology.closure_of(term) or {term}
        symbols: list[str] = []
        _walk_symbols(doc.get("interpretations"), symbols)
        subject = doc.get("subject") if isinstance(doc.get("subject"), dict) else {}
        records.append(
            CorpusRecord(f"R{len(records) + 1:06d}", frozenset(closed), frozenset(own), frozenset(s for s in symbols if s), _sex_letter(subject.get("sex"))),
        )
    source = f"Phenopacket Store sample: every {step}th file of a local extraction, {len(records)} records (ids opaque; nothing else kept)"
    index = make_corpus(corpus_id, corpus_date, source, records, ontology)
    return index, BuildStats(len(files), len(records), skipped, len(records))
