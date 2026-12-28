"""PubMed title/abstract counts through `genoarch_connectors` (task B5): the `ncbi.esearch` adapter behind an injected transport.

`ConnectorsPubMedSources` is a `ReplaySources` whose PubMed count is asked of the connectors package instead of read from the fixture. With a
`ReplayTransport` it
needs no network; with a live transport it would, and `LiveTransport` refuses unless GENOARCH_ALLOW_NETWORK=1 (not used or needed here). The other
sources stay replayed:
the connectors package has no adapter for ClinicalTrials.gov, Orphadata, the FDA orphan list or a gene-level ClinVar list (integration shims, listed
in the README).
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any, Callable, Mapping

from genoarch_connectors import SYNTHETIC, ConnectorError, Fixture, NcbiESearch, ReplayTransport, Transport, fetch
from genoarch_connectors.wire import Response

from .sources import ReplaySources, SourceError


def synthetic_esearch_fixture(query: str, count: int) -> Fixture:
    """An in-memory SYNTHETIC esearch exchange for a `[tiab]` query. Hand-written, not read from NCBI; the response shape follows the recorded
    zero-hit fixture."""
    request = NcbiESearch().build_request(db="pubmed", term=query, retmax=1)
    body = {
        "header": {"type": "esearch", "version": "0.3"},
        "esearchresult": {"count": str(count), "retmax": "1", "retstart": "0", "idlist": [], "translationset": [], "querytranslation": query},
    }
    response = Response(200, (("content-type", "application/json; charset=UTF-8"),), json.dumps(body, sort_keys=True).encode("utf-8"), "replay:SYNTHETIC")
    return Fixture(
        kind=SYNTHETIC,
        fixture_id="s21_synthetic_esearch",
        adapter="ncbi.esearch",
        request=request,
        response=response,
        header={"synthetic": True, "note": "SYNTHETIC count for an S21 test"},
    )


def replay_transport_for(fixture: Mapping[str, Any]) -> ReplayTransport:
    """A `ReplayTransport` holding one SYNTHETIC esearch fixture per PubMed query of an S21 replay fixture."""
    return ReplayTransport([synthetic_esearch_fixture(query, int(answer["n"])) for query, answer in fixture.get("pubmed", {}).items()])


class ConnectorsPubMedSources(ReplaySources):
    """Replay sources whose PubMed count comes from the connectors adapter. The per-year split (for as-of replay) still comes from the fixture."""

    def __init__(
        self, fixture: Mapping[str, Any], transport: Transport, clock: Callable[[], datetime] = lambda: datetime(2026, 12, 23, 10, 0, 0, tzinfo=timezone.utc)
    ) -> None:
        super().__init__(fixture)
        self._transport, self._clock = transport, clock

    def pubmed_count(self, query: str) -> dict[str, Any]:
        try:
            result = fetch(NcbiESearch(), self._transport, clock=self._clock, db="pubmed", term=query, retmax=1)
        except ConnectorError as exc:  # a missing fixture, a refused term or a service error: typed, never a zero
            raise SourceError("NOT_ASSESSED_ERROR", type(exc).__name__) from None
        answer: dict[str, Any] = {"n": result.total_count}
        stored = self._f.get("pubmed", {}).get(query, {})
        if "by_year" in stored:
            answer["by_year"] = stored["by_year"]
        return answer
