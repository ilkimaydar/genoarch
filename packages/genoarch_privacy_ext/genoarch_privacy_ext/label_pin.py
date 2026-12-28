"""Pin the label table that the eponym and gene-symbol guard reads (SF3 task F3-03, licence flag "disease names").

The guard itself (eponym heads, gene symbols, ordinary vocabulary) is `genoarch_privacy.labels` and `genoarch_privacy.guard`. SF3 asks for it to be built from a
pinned HPO release and a pinned HGNC release. What `genoarch_privacy` stamps today is the table hash, the ontology version and the annotation release
of the index
it read; it has no HGNC release at all (IMP15 report: "the HGNC pin" UNVERIFIED). This module is the pin as data and the check against it:

* `LabelPin` holds what a report must be able to prove about its guard lists: the table kind and hash, the HPO release fields the table carries and
  an HGNC release
  that the caller supplies (`None` is written `UNVERIFIED`; no release is invented here);
* `verify_label_pin` names each difference between a table and a pin;
* the licence status of disease names is `UNVERIFIED` by default (`LICENCE_STATUS_DEFAULT`, DEFAULT_ASSUMED): the terms of the annotation files
  behind the names were
  not read, so only a SYNTHETIC table is used in this package, and nothing from a real index is copied or stored.

The AT-3 evidence (no syndrome or gene name altered, eponym-equal surnames removed after a name context) is `harness.eponym_guard_check`.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional

from genoarch_privacy.labels import LabelTable

from ._common import LICENCE_STATUS_DEFAULT, UNVERIFIED, assumption_stamp


@dataclass(frozen=True)
class LabelPin:
    kind: str  # genoarch-index | synthetic | none
    sha256: str
    ontology_version: Optional[str]
    annotation_release: Optional[str]
    hgnc_release: Optional[str]
    licence_status: str

    def to_dict(self) -> dict[str, Any]:
        """Plain data; a missing release is written `UNVERIFIED`, never guessed."""
        return {
            "kind": self.kind,
            "sha256": self.sha256,
            "ontology_version": self.ontology_version or UNVERIFIED,
            "annotation_release": self.annotation_release or UNVERIFIED,
            "hgnc_release": self.hgnc_release or UNVERIFIED,
            "licence_status": self.licence_status,
            "assumed": assumption_stamp("LICENCE-F3-03"),
        }


def pin_label_table(table: LabelTable, *, hgnc_release: Optional[str] = None, licence_status: str = LICENCE_STATUS_DEFAULT) -> LabelPin:
    """The pin of a label table. `hgnc_release` is the caller's own statement of which HGNC release the gene symbols came from; leave it out when it
    is not known."""
    source = table.source
    return LabelPin(table.kind, table.sha256, source.get("ontology_version"), source.get("annotation_release"), hgnc_release, licence_status)


def verify_label_pin(table: LabelTable, pin: LabelPin) -> list[str]:
    """Differences between a table and a pin (empty = the same lists). The HGNC release cannot be read from a table, so it is not compared."""
    now = pin_label_table(table)
    return [f"{name} differs from the pin" for name in ("kind", "sha256", "ontology_version", "annotation_release") if getattr(now, name) != getattr(pin, name)]


def guard_counts(table: LabelTable) -> dict[str, int]:
    """How many eponym heads, gene symbols and ordinary words the guard holds. Counts only: no list is printed."""
    return {"eponym_heads": len(table.heads), "gene_symbols": len(table.genes), "ordinary_words": len(table.vocabulary)}
