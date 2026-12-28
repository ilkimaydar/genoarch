"""The label table: eponym heads, gene symbols and clinical vocabulary taken from the repository's own HPO-derived index.

SF3 task F3-03 asks for an eponym and gene-symbol guard whose lists come from pinned HPO and HGNC content. The only source read here is the
repository's index file (`web/data/index.json.gz`, built from the HPO release files by `scripts/build_index.py`): the labels, synonyms and
disease names it holds, and its gene symbols. Nothing is copied into this package. The table is rebuilt in memory and carries its source:
file hash, ontology version and annotation release. The index's disease names arrive through the HPO annotation files from OMIM, Orphanet and
DECIPHER, whose own terms the repository's NOTICE says were not checked; SF3 flags this as "licence: disease names" (F3-03).

How an eponym head is found (the rule is mine; SF3 gives no extraction rule): a head is a run of capitalised words, joined by connectors such as
`de`, `van` or `and`, that is not ordinary vocabulary. A word is ordinary vocabulary when it appears with a lower-case first letter anywhere in
the index. A label-initial word counts as a name only when the label has the shape of an eponym label (the run is followed by a generic noun such
as `syndrome` or `sign`, or ends the label). Mid-label capitalised words are names. Acronyms (all capitals) are collected apart.
"""
from __future__ import annotations

import gzip
import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable, Optional

from .canonical_ import sha256_of
from .textutil import base_form, is_all_caps, is_capitalised, tokens

INDEX_FORMAT = "genoarch-index"
CONNECTORS = frozenset({"de", "del", "della", "di", "da", "van", "von", "der", "den", "la", "le", "du", "des", "el", "al", "bin", "ibn", "and", "y", "dos"})
# Generic nouns that end an eponym label. A hand-written list; the same words gate a one-word head in the text (see guard.py).
GENERIC = frozenset(
    "syndrome syndromes disease diseases disorder disorders sign signs spots spot nodules nodule dysplasia anomaly malformation deficiency type "
    "reflex triad phenomenon atrophy palsy cyst myopathy neuropathy fistula ring line pupil hernia tumor tumour".split()
)
MIN_HEAD_LETTERS = 4
MIN_LOWER_LABELS_FOR_HEAD_WORDS = 3  # a surname that is a head word is ordinary only when it appears lower-case in at least this many labels
EXTRACTOR_VERSION = "labels/2"


@dataclass(frozen=True)
class LabelTable:
    """Immutable lookup sets built from a label source. `kind` is `genoarch-index`, `synthetic` or `none`."""

    kind: str
    source: dict
    heads: frozenset  # token tuples (base forms); a head of one token needs a generic noun after it in the text
    max_head_len: int
    genes: frozenset  # upper-case symbols, matched case-sensitively
    vocabulary: frozenset  # base forms that appear with a lower-case first letter in the source (ordinary words)
    acronyms: frozenset  # upper-case tokens of 2 to 8 letters found in the source
    sha256: str


EMPTY_TABLE = LabelTable(
    kind="none", source={"kind": "none", "note": "no label table: eponyms and gene symbols are not guarded and capitalised unknown words are flagged"},
    heads=frozenset(), max_head_len=0, genes=frozenset(), vocabulary=frozenset(), acronyms=frozenset(), sha256=sha256_of({"kind": "none"}),
)


def _runs(label: str, ordinary: frozenset) -> list[tuple[tuple[str, ...], bool]]:
    """Name-like runs of one label as (base-form tuple, label_initial) pairs, before the label-shape test for initial runs."""
    toks = tokens(label)
    found: list[tuple[tuple[str, ...], bool, bool]] = []
    i = 0
    while i < len(toks):
        surface = toks[i].surface
        base = base_form(surface)
        initial = i == 0
        if is_capitalised(surface) and not is_all_caps(surface) and base not in GENERIC and not (base in ordinary and initial):
            run = [base]
            k = i + 1
            while k < len(toks):
                nxt = toks[k].surface
                nb = base_form(nxt)
                if is_capitalised(nxt) and not is_all_caps(nxt) and nb not in GENERIC:
                    run.append(nb)
                    k += 1
                elif nb in CONNECTORS and k + 1 < len(toks) and is_capitalised(toks[k + 1].surface) and base_form(toks[k + 1].surface) not in GENERIC:
                    run.append(nb)
                    k += 1
                else:
                    break
            follows_generic = k >= len(toks) or base_form(toks[k].surface) in GENERIC
            found.append((tuple(run), initial, follows_generic))
            i = k
        else:
            i += 1
    return [(run, initial) for run, initial, follows_generic in found if (follows_generic or not initial)]


def build_label_table(labels: Iterable[str], genes: Iterable[str], source: dict, *, kind: str = "genoarch-index") -> LabelTable:
    """Build the table from label strings (term labels, synonyms, disease names) and gene symbols."""
    label_list = list(labels)
    ordinary: set[str] = set()
    acronyms: set[str] = set()
    lower_in_labels: dict[str, int] = {}  # number of labels in which a base form appears with a lower-case first letter
    for label in label_list:
        seen: set[str] = set()
        for tok in tokens(label):
            if tok.surface[0].islower():
                ordinary.add(base_form(tok.surface))
                seen.add(base_form(tok.surface))
            elif is_all_caps(tok.surface) and 2 <= len(tok.surface) <= 8:
                acronyms.add(tok.surface.upper())
        for word in seen:
            lower_in_labels[word] = lower_in_labels.get(word, 0) + 1
    frozen_ordinary = frozenset(ordinary)
    heads: set[tuple[str, ...]] = set()
    for label in label_list:
        for run, _initial in _runs(label, frozen_ordinary):
            letters = sum(len(part) for part in run if part not in CONNECTORS)
            if letters >= MIN_HEAD_LETTERS and not all(part in frozen_ordinary or part in CONNECTORS for part in run):
                heads.add(run)
    # Words that only ever start a label and are not eponyms (`Hypoplasia of ...`) are ordinary vocabulary too.
    initial_only = set()
    for label in label_list:
        toks = tokens(label)
        if toks and is_capitalised(toks[0].surface) and not is_all_caps(toks[0].surface):
            initial_only.add(base_form(toks[0].surface))
    # A word of an eponymous head is a name, not an ordinary word, unless labels use it in lower case often: one irregularly cased label
    # ("Brachmann-De lange-like ...") must not turn a surname into vocabulary, or the bare surname would go unflagged.
    head_words = {part for run in heads for part in run}
    ordinary_words = {w for w in ordinary if w not in head_words or lower_in_labels.get(w, 0) >= MIN_LOWER_LABELS_FOR_HEAD_WORDS}
    vocabulary = frozenset(ordinary_words | {w for w in initial_only if w not in head_words})
    gene_set = frozenset(g for g in genes if isinstance(g, str) and len(g) >= 2 and g != "-")
    max_len = max((len(h) for h in heads), default=0)
    sha = sha256_of(
        {"extractor": EXTRACTOR_VERSION, "heads": sorted(heads), "genes": sorted(gene_set), "vocabulary": sorted(vocabulary), "acronyms": sorted(acronyms)},
    )
    return LabelTable(
        kind=kind, source=source, heads=frozenset(heads), max_head_len=max_len, genes=gene_set, vocabulary=vocabulary, acronyms=frozenset(acronyms), sha256=sha,
    )


def labels_from_index_doc(doc: dict[str, Any]) -> tuple[list[str], list[str]]:
    """The label strings and gene symbols of a parsed `genoarch-index` document (layout: core/genoarch_core/index_io.py)."""
    terms = doc["terms"]
    labels = list(terms["name"]) + [syn for group in terms["syn"] for syn in group] + list(doc["diseases"]["name"]) + list(doc.get("other_names", []))
    return labels, list(doc["genes"]["sym"])


def load_index_label_table(path: Path) -> LabelTable:
    """Read an index file (gzip or plain JSON), read only, and build the table. Raises ValueError for a file that is not a genoarch index."""
    raw = Path(path).read_bytes()
    file_hash = hashlib.sha256(raw).hexdigest()
    data = gzip.decompress(raw) if raw[:2] == b"\x1f\x8b" else raw
    doc = json.loads(data.decode("utf-8"))
    if doc.get("format") != INDEX_FORMAT:
        raise ValueError(f"not a {INDEX_FORMAT} file")
    labels, genes = labels_from_index_doc(doc)
    meta = doc.get("meta", {})
    header = meta.get("annotation_header", {}) if isinstance(meta, dict) else {}
    source = {
        "kind": INDEX_FORMAT,
        "file": "web/data/index.json.gz",
        "file_sha256": file_hash,
        "ontology_version": str(meta.get("ontology_version", "UNKNOWN")),
        "annotation_release": str(header.get("version", "UNKNOWN")),
        "note": "labels, synonyms, disease names and gene symbols of the repository index (HPO-derived; see NOTICE); nothing is copied into the package",
    }
    return build_label_table(labels, genes, source)


def repository_index_path() -> Optional[Path]:
    """`web/data/index.json.gz` of the source checkout this package sits in, or None for an installed copy."""
    candidate = Path(__file__).resolve().parents[3] / "web" / "data" / "index.json.gz"
    return candidate if candidate.is_file() else None


_DEFAULT: list = []


def default_label_table() -> LabelTable:
    """The repository's own table when this is a source checkout, else the empty table. Built once; holds static data only."""
    if not _DEFAULT:
        path = repository_index_path()
        _DEFAULT.append(load_index_label_table(path) if path is not None else EMPTY_TABLE)
    return _DEFAULT[0]


def synthetic_label_table() -> LabelTable:
    """A small table for unit tests that must not depend on the repository index: a few ordinary labels, three well-known eponymous disease names and
    five gene symbols (two of them invented). Marked SYNTHETIC in its source; it is not derived from any ontology release."""
    labels = [
        "Mockfield syndrome 1", "Mockfield syndrome 2", "Testcase de Sample syndrome", "Stubbs sign", "Seizure", "Global developmental delay",
        "Abnormality of the nervous system", "Hypotonia", "Microcephaly", "EEG abnormality", "Recurrent infections caused by Fakeus testii",
        "Cornelia de Lange syndrome", "Horner syndrome", "Marfan syndrome",
    ]
    genes = ["SCN1A", "KMT2D", "SYNTHGENE1", "SYNTHGENE2", "MOCKG1"]
    source = {"kind": "synthetic", "note": "SYNTHETIC table of a few labels for unit tests; not derived from any ontology release"}
    return build_label_table(labels, genes, source, kind="synthetic")
