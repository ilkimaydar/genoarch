"""Document keys and cross-source de-duplication (S11 M1, backlog B5).

The document is the unit of independence. The key is the DOI, else the PMID, else the ChEMBL document id, else the assay id (AID). Two rows that name the
same document through different identifiers (a BindingDB row with a DOI, a ChEMBL row with that DOI and a PMID, a third row with the PMID only) belong to
one document: identifiers are merged first (union-find over every identifier a row carries), then the key rule is applied to the merged set.
Kramer12 reports repeated citations of single measurements in 90 percent of candidate pairs (S11 M1), which is why copies must collapse.
"""

from typing import Dict, Iterable, List, Sequence, Tuple

from .models import ActivityRow, DocumentRef


def identifier_tokens(doc: DocumentRef) -> List[str]:
    """Every identifier of a document as a namespaced token, in the order of the key rule (DOI, PMID, ChEMBL document, AID)."""
    tokens: List[str] = []
    if doc.doi:
        tokens.append("doi:" + doc.doi.lower())
    if doc.pmid:
        tokens.append("pmid:" + doc.pmid)
    if doc.chembl_document:
        tokens.append("chembl_doc:" + doc.chembl_document)
    if doc.aid:
        tokens.append("aid:" + doc.aid)
    return tokens


_PRIORITY = ("doi:", "pmid:", "chembl_doc:", "aid:")


def key_of_tokens(tokens: Iterable[str]) -> str:
    """Apply the key rule to a set of tokens: the first namespace in the order DOI, PMID, ChEMBL document, AID wins; ties break on the sorted token."""
    ordered = sorted(set(tokens))
    for prefix in _PRIORITY:
        for token in ordered:
            if token.startswith(prefix):
                return token
    raise ValueError("a document needs at least one identifier")


def document_key(doc: DocumentRef) -> str:
    """The key of one document reference taken alone."""
    return key_of_tokens(identifier_tokens(doc))


class _UnionFind:
    def __init__(self) -> None:
        self.parent: Dict[str, str] = {}

    def find(self, item: str) -> str:
        self.parent.setdefault(item, item)
        root = item
        while self.parent[root] != root:
            root = self.parent[root]
        while self.parent[item] != root:
            self.parent[item], item = root, self.parent[item]
        return root

    def union(self, a: str, b: str) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            # the smaller token becomes the root, so the result never depends on the order of the rows
            lo, hi = sorted((ra, rb))
            self.parent[hi] = lo


def resolve_document_keys(rows: Sequence[ActivityRow]) -> Dict[str, str]:
    """Map each row `ref` to its merged document key.

    Rows from different sources that share any identifier fall in one group, whatever order they arrive in. The key of a group is the key rule applied
    to all identifiers the group holds. Row refs must be unique (a duplicate ref is refused, because a second row would silently replace the first).
    """
    seen = set()
    for row in rows:
        marker = (row.source, row.ref)
        if marker in seen:
            raise ValueError("two rows share one source and ref")
        seen.add(marker)
    uf = _UnionFind()
    for row in rows:
        tokens = identifier_tokens(row.document)
        for token in tokens:
            uf.find(token)
        for other in tokens[1:]:
            uf.union(tokens[0], other)
    members: Dict[str, List[str]] = {}
    for token in list(uf.parent):
        members.setdefault(uf.find(token), []).append(token)
    root_key = {root: key_of_tokens(tokens) for root, tokens in members.items()}
    return {row.ref + "@" + row.source: root_key[uf.find(identifier_tokens(row.document)[0])] for row in rows}


def row_id(row: ActivityRow) -> str:
    """The unique id of a row across sources: its `ref` and its source."""
    return row.ref + "@" + row.source


def collapse_copies(rows: Sequence[ActivityRow]) -> Tuple[List[ActivityRow], int]:
    """Drop exact copies: rows of one compound, one merged document, one assay, one standard type with the same value and relation.

    Returns the kept rows (the first copy in the order of `row_id`, so a ChEMBL row wins over a BindingDB copy of it) and how many were dropped.
    A BindingDB copy of a ChEMBL row is the case the worked example of S11 section 2 names ("4 rows, one a BindingDB copy of a ChEMBL row").
    """
    keys = resolve_document_keys(rows)
    kept: Dict[Tuple[str, str, str, str, object, str], ActivityRow] = {}
    for row in sorted(rows, key=lambda r: (r.source != "chembl", row_id(r))):
        fingerprint = (row.compound, keys[row_id(row)], row.assay, row.standard_type, row.pchembl, row.relation)
        kept.setdefault(fingerprint, row)
    ordered = sorted(kept.values(), key=row_id)
    return ordered, len(rows) - len(ordered)
