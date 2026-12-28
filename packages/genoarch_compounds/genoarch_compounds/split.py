"""Document and assay split helper (S11 section 1: "so S12 can split by document or assay"; section 8: LIT-PCBA memorisation is why rows carry
document and assay keys).

A benchmark that puts two measurements from one paper, or from one assay, on both sides of a split lets a model memorise the paper or the assay instead of
learning anything transferable. This helper assigns whole groups to one side, never rows: by document, by assay, or by document-or-assay, where rows that share
either a document or an assay are linked into one group (union-find) so that neither a document nor an assay crosses the split.

The assignment is deterministic and uses no random generator: a group goes to the test side when the SHA-256 of `seed|group key` falls below the test fraction.
The same rows and the same seed give the same split in any order of the rows. The test fraction is therefore approximate, and a tiny input can give an empty
side: `split_rows` reports the sizes and `no_leak` proves the rule on the result. Nothing here is a benchmark result.
"""

import hashlib
from typing import Dict, List, NamedTuple, Sequence

from .documents import _UnionFind, resolve_document_keys, row_id
from .models import ActivityRow

BY_CHOICES = ("document", "assay", "document_or_assay")


class SplitResult(NamedTuple):
    """Row ids on each side (`ref@source`), the group keys on each side, and the group of every row."""

    train: List[str]
    test: List[str]
    train_groups: List[str]
    test_groups: List[str]
    group_of: Dict[str, str]


def _fraction(seed: str, group: str) -> float:
    digest = hashlib.sha256(f"{seed}|{group}".encode("utf-8")).digest()
    return int.from_bytes(digest[:8], "big") / 2**64


def group_keys(rows: Sequence[ActivityRow], by: str) -> Dict[str, str]:
    """The group of each row id. `document` uses the merged document key, `assay` the assay id (qualified by its source, because assay ids of two sources can
    coincide), `document_or_assay` the smallest member of the connected component of rows that share a document or an assay."""
    if by not in BY_CHOICES:
        raise ValueError(f"by must be one of {BY_CHOICES}")
    docs = resolve_document_keys(rows)
    if by == "document":
        return {row_id(r): docs[row_id(r)] for r in rows}
    if by == "assay":
        return {row_id(r): f"assay:{r.source}:{r.assay}" for r in rows}
    uf = _UnionFind()
    for r in rows:
        rid = row_id(r)
        uf.find(rid)
        uf.union(rid, "doc|" + docs[rid])
        uf.union(rid, f"assay|{r.source}|{r.assay}")
    members: Dict[str, List[str]] = {}
    for r in rows:
        members.setdefault(uf.find(row_id(r)), []).append(row_id(r))
    return {rid: "component:" + min(ids) for ids in members.values() for rid in ids}


def split_rows(rows: Sequence[ActivityRow], *, by: str = "document_or_assay", test_fraction: float = 0.2, seed: str = "udp-split-1") -> SplitResult:
    """Split rows into a train side and a test side, group-wise. See the module note: deterministic, order-independent, approximate in size."""
    if not 0.0 < test_fraction < 1.0:
        raise ValueError("test_fraction must lie strictly between 0 and 1")
    group_of = group_keys(rows, by)
    groups = sorted(set(group_of.values()))
    test_groups = [g for g in groups if _fraction(seed, g) < test_fraction]
    test_set = set(test_groups)
    train_groups = [g for g in groups if g not in test_set]
    ordered = sorted(group_of)
    return SplitResult(
        train=[rid for rid in ordered if group_of[rid] not in test_set],
        test=[rid for rid in ordered if group_of[rid] in test_set],
        train_groups=train_groups,
        test_groups=test_groups,
        group_of=group_of,
    )


def no_leak(rows: Sequence[ActivityRow], result: SplitResult, by: str = "document_or_assay") -> bool:
    """True when no document (and, for `assay` and `document_or_assay`, no assay) has rows on both sides. The proof the tests use on every split."""
    docs = resolve_document_keys(rows)
    side = {rid: "train" for rid in result.train}
    side.update({rid: "test" for rid in result.test})
    seen_doc: Dict[str, str] = {}
    seen_assay: Dict[str, str] = {}
    for r in rows:
        rid = row_id(r)
        if by in ("document", "document_or_assay"):
            if seen_doc.setdefault(docs[rid], side[rid]) != side[rid]:
                return False
        if by in ("assay", "document_or_assay"):
            if seen_assay.setdefault(f"{r.source}:{r.assay}", side[rid]) != side[rid]:
                return False
    return True
