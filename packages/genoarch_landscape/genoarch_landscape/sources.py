"""The source seam of S21 (tasks B2, B5, B11): what the engine asks, as a protocol, and a replay implementation over a SYNTHETIC fixture.

The engine never reaches a service. It asks a `Sources` object, which a live client built on `genoarch_connectors` would implement and which the
tests implement by
replay. A replay answers only the queries that its fixture holds: a query with no stored answer raises `SourceError` (as `ReplayTransport` raises for
a missing fixture),
so a missing answer becomes a typed component status and a lower stratum floor, never a zero. A fixture without a version or a retrieval time for a
resource, or without
a SYNTHETIC label, is refused when it is loaded (spec section 6: every number is dated, or the build fails).
"""

from __future__ import annotations

from typing import Any, Mapping, Optional, Protocol

from .dated import UndatedKnowledgeError, parse_iso_date
from .frame import GeneListRow
from .matching import Ontology
from .models import Resource
from .resolver import Alignment

SYNTHETIC_LABEL_PREFIX = "SYNTHETIC"


class SourceError(Exception):
    """A source could not answer. `status` becomes the component status: NOT_ASSESSED_ERROR, NOT_ASSESSED_LICENCE or NOT_ASSESSABLE."""

    def __init__(self, status: str, message: str = "") -> None:
        super().__init__(message or status)
        if status not in ("NOT_ASSESSED_ERROR", "NOT_ASSESSED_LICENCE", "NOT_ASSESSABLE"):
            raise ValueError(f"not a typed unavailable status: {status}")
        self.status = status


class Sources(Protocol):
    """What node 1 and node 2 may ask. Every method may raise `SourceError`. No method takes a case id, a variant, a phenotype or an age."""

    def retrieved_date(self) -> str: ...
    def pin(self, name: str) -> Resource: ...
    def alignments(self) -> list[Alignment]: ...
    def known_ids(self) -> frozenset[str]: ...
    def ontology(self) -> Ontology: ...
    def orphadata_releases(self) -> list[dict[str, Any]]: ...
    def open_targets_xrefs(self, term: str) -> list[str]: ...
    def pubmed_count(self, query: str) -> dict[str, Any]: ...
    def open_targets_literature(self, disease_id: str) -> int: ...
    def open_targets_drug_rows(self, disease_id: str) -> list[dict[str, Any]]: ...
    def trials(self, query_area: str, query: str) -> list[dict[str, Any]]: ...
    def oopd(self) -> dict[str, Any]: ...
    def seed(self) -> dict[str, Any]: ...
    def openfda_label(self, label: str) -> list[dict[str, Any]]: ...
    def snapshot_id(self, disease_id: str) -> Optional[str]: ...
    def clinvar_gene_list(self, symbol: str) -> tuple[bool, list[GeneListRow]]: ...


class ReplaySources:
    """Replays a SYNTHETIC fixture dictionary (see `examples/replay_fixture.synthetic.json`). Read only; nothing is cached or written."""

    def __init__(self, fixture: Mapping[str, Any]) -> None:
        label = str(fixture.get("_label", ""))
        if not label.startswith(SYNTHETIC_LABEL_PREFIX):
            raise ValueError("a replay fixture must carry a _label that starts with SYNTHETIC")
        self._f = fixture
        parse_iso_date(fixture["retrieved_date"])
        self._pins = {name: Resource.model_validate(dict(pin, name=name)) for name, pin in fixture["resources"].items()}
        for pin in self._pins.values():  # a blank version or time fails inside Resource; this makes the reason explicit for a missing pin table
            if not pin.version.strip():
                raise UndatedKnowledgeError(f"resource {pin.name} has no version")

    def _get(self, table: str, key: str) -> Any:
        try:
            return self._f[table][key]
        except KeyError:
            raise SourceError("NOT_ASSESSED_ERROR", f"no stored answer in '{table}'") from None

    def retrieved_date(self) -> str:
        return self._f["retrieved_date"]

    def pin(self, name: str) -> Resource:
        try:
            return self._pins[name]
        except KeyError:
            raise SourceError("NOT_ASSESSED_ERROR", f"no pin for {name}") from None

    def alignments(self) -> list[Alignment]:
        return [Alignment(a["from"], a["to"], a["relation"], a["via"]) for a in self._f.get("alignments", [])]

    def known_ids(self) -> frozenset[str]:
        return frozenset(self._f.get("known_ids", ()))

    def ontology(self) -> Ontology:
        onto = self._f.get("ontology", {})
        return Ontology({k: frozenset(v) for k, v in onto.get("parents", {}).items()}, {k: frozenset(v) for k, v in onto.get("manifestation_of", {}).items()})

    def orphadata_releases(self) -> list[dict[str, Any]]:
        if "orphadata_releases" not in self._f:
            raise SourceError("NOT_ASSESSED_ERROR", "no Orphadata release")
        return list(self._f["orphadata_releases"])

    def open_targets_xrefs(self, term: str) -> list[str]:
        return list(self._f.get("open_targets_xrefs", {}).get(term, []))

    def pubmed_count(self, query: str) -> dict[str, Any]:
        return dict(self._get("pubmed", query))

    def open_targets_literature(self, disease_id: str) -> int:
        return int(self._get("open_targets_literature", disease_id))

    def open_targets_drug_rows(self, disease_id: str) -> list[dict[str, Any]]:
        return [dict(row) for row in self._get("open_targets_drugs", disease_id)]

    def trials(self, query_area: str, query: str) -> list[dict[str, Any]]:
        return [dict(row) for row in self._get("clinicaltrials", f"{query_area}|{query}")]

    def oopd(self) -> dict[str, Any]:
        if "oopd" not in self._f:
            raise SourceError("NOT_ASSESSED_ERROR", "no OOPD snapshot")
        return dict(self._f["oopd"])

    def seed(self) -> dict[str, Any]:
        if "seed" not in self._f:
            raise SourceError("NOT_ASSESSED_ERROR", "no treatable seed")
        return dict(self._f["seed"])

    def openfda_label(self, label: str) -> list[dict[str, Any]]:
        return [dict(row) for row in self._get("openfda_label", label)]

    def snapshot_id(self, disease_id: str) -> Optional[str]:
        return self._f.get("snapshot_ids", {}).get(disease_id)

    def clinvar_gene_list(self, symbol: str) -> tuple[bool, list[GeneListRow]]:
        entry = self._get("clinvar", symbol)
        return bool(entry.get("truncated", False)), [GeneListRow(r["record_id"], r["variant_id"], r["consequence"], r["classification"]) for r in entry["rows"]]
