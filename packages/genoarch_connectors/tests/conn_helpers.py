"""Shared helpers for the connector tests: a fixed clock, fixture access, fake time and a scripted URL opener.

Nothing here opens a socket. The scripted opener plays the part of urllib's opener so that every rule of the live transport can be
tested with a fake clock and no network.
"""

from __future__ import annotations

import dataclasses
import email.message
import io
import json
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

from genoarch_connectors.fixtures_io import Fixture, load_directory, load_fixture
from genoarch_connectors.transports import LiveTransport, ReplayTransport
from genoarch_connectors.wire import Request, make_request

PACKAGE_DIR = Path(__file__).resolve().parents[1]
FIXTURES_DIR = PACKAGE_DIR / "fixtures"
GOLDEN_DIR = Path(__file__).resolve().parent / "golden"
FIXED_NOW = datetime(2026, 12, 23, 12, 0, 0, tzinfo=timezone.utc)
RETRIEVED_AT = "2026-12-23T12:00:00Z"
ALLOW_NETWORK = "GENOARCH_ALLOW_NETWORK"


def fixed_clock() -> datetime:
    """The injected clock used by every test that needs `retrieved_at`."""
    return FIXED_NOW


def all_fixture_files() -> list[Fixture]:
    """Every fixture file, loaded one by one (no de-duplication), sorted by path."""
    return [load_fixture(p) for p in sorted(FIXTURES_DIR.rglob("*.json")) if p.name != "manifest.json"]


def replay_all() -> ReplayTransport:
    """A replay transport over the committed fixtures (RECORDED supersedes SYNTHETIC for the same request key)."""
    return ReplayTransport(load_directory(FIXTURES_DIR))


def fixture_by_id(fixture_id: str) -> Fixture:
    """The fixture file with this id."""
    for fixture in all_fixture_files():
        if fixture.fixture_id == fixture_id:
            return fixture
    raise KeyError(fixture_id)


def to_plain(value: Any) -> Any:
    """A result as plain JSON-able data (dataclasses to dicts, tuples to lists) for golden files."""
    return json.loads(json.dumps(dataclasses.asdict(value), sort_keys=True, ensure_ascii=False))


def header_message(pairs: Iterable[tuple[str, str]]) -> email.message.Message:
    """Headers in the shape urllib hands out (`.items()` works, names may repeat)."""
    message = email.message.Message()
    for name, value in pairs:
        message.add_header(name, value)
    return message


class FakeTime:
    """A clock that only moves when something sleeps. Injected into the live transport."""

    def __init__(self, start: float = 1000.0) -> None:
        self.now = start
        self.sleeps: list[float] = []

    def clock(self) -> float:
        """Current fake time in seconds."""
        return self.now

    def sleep(self, seconds: float) -> None:
        """Record the sleep and advance the clock."""
        self.sleeps.append(seconds)
        self.now += seconds


class _Handle:
    """What urllib's opener returns for a 2xx answer."""

    def __init__(self, status: int, headers: Iterable[tuple[str, str]], body: bytes) -> None:
        self.status = status
        self.headers = header_message(headers)
        self._body = io.BytesIO(body)

    def read(self, size: int = -1) -> bytes:
        """Read up to `size` bytes."""
        return self._body.read(size)

    def getcode(self) -> int:
        """The status."""
        return self.status

    def __enter__(self) -> _Handle:
        return self

    def __exit__(self, *_exc: object) -> bool:
        return False


class ScriptedOpener:
    """Plays a fixed list of steps. A step is (status, headers, body) or an exception to raise.

    Like urllib with the package's no-redirect handler, a status of 300 or more is raised as `HTTPError`.
    """

    def __init__(self, *steps: Any) -> None:
        self.steps = list(steps)
        self.calls: list[urllib.request.Request] = []
        self.timeouts: list[float] = []

    def __call__(self, request: urllib.request.Request, timeout: float) -> Any:
        self.calls.append(request)
        self.timeouts.append(timeout)
        if not self.steps:
            raise AssertionError("the opener was called more often than the test scripted")
        step = self.steps.pop(0)
        if isinstance(step, BaseException):
            raise step
        status, headers, body = step
        if status >= 300:
            raise urllib.error.HTTPError(request.full_url, status, "scripted", header_message(headers), io.BytesIO(body))
        return _Handle(status, headers, body)

    @property
    def urls(self) -> list[str]:
        """Full URLs requested so far."""
        return [c.full_url for c in self.calls]


def ok(body: bytes = b"{}", headers: Iterable[tuple[str, str]] = (("Content-Type", "application/json"),)) -> tuple[int, Iterable[tuple[str, str]], bytes]:
    """A scripted 200 step."""
    return (200, headers, body)


PROBE_URL = "https://www.ebi.ac.uk/europepmc/webservices/rest/search"


def probe_request(**params: str) -> Request:
    """A small GET request to an allow-listed host, for transport tests."""
    return make_request("GET", PROBE_URL, params=params or {"query": "FBN1"}, headers={"accept": "application/json"})


def make_live(*steps: Any, **overrides: Any) -> tuple[LiveTransport, ScriptedOpener, FakeTime]:
    """A live transport wired to a fake clock and a scripted opener, with the network switched on in its own environment mapping."""
    fake_time, opener = FakeTime(), ScriptedOpener(*steps)
    settings: dict[str, Any] = {
        "environ": {ALLOW_NETWORK: "1"},
        "opener": opener,
        "clock": fake_time.clock,
        "sleep": fake_time.sleep,
        "wall_clock": lambda: 1_700_000_000.0,
    }
    settings.update(overrides)
    return LiveTransport(**settings), opener, fake_time


# What request produced each committed fixture. The synthetic ones use fake identifiers; the recorded ones use the manifest's parameters.
EPMC_QUERY = '"FBN1" AND SRC:MED'
FIXTURE_PARAMS: dict[str, dict[str, Any]] = {
    "europepmc_search_lite_fbn1_page1": {"query": EPMC_QUERY, "page_size": 3, "result_type": "lite", "cursor_mark": "*"},
    "europepmc_search_core_fbn1": {"query": EPMC_QUERY, "page_size": 2, "result_type": "core", "cursor_mark": "*"},
    "europepmc_search_lite_zero_hits": {"query": "genoarchzeroqx", "page_size": 3, "result_type": "lite", "cursor_mark": "*"},
    "europepmc_search_lite_fbn1_page2": {"query": EPMC_QUERY, "page_size": 3, "result_type": "lite", "cursor_mark": "AoIIQG17iCg1Njg5NDk0Nw=="},
    "ncbi_esearch_pubmed_fbn1_aortic": {"db": "pubmed", "term": "FBN1 AND aortic", "retmax": 3},
    "ncbi_esummary_pubmed_3": {"db": "pubmed", "ids": ["43163207", "43139897", "43085943"]},
    "ncbi_efetch_pubmed_2_xml": {"db": "pubmed", "ids": ["43163207", "43139897"]},
    "ncbi_esearch_clinvar_fbn1_gene": {"db": "clinvar", "term": "FBN1[gene]", "retmax": 3},
    "ncbi_esummary_clinvar_3": {"db": "clinvar", "ids": ["5049046", "5048645", "5048528"]},
    "ncbi_esearch_pubmed_zero_hits": {"db": "pubmed", "term": "genoarchzeroqx", "retmax": 3},
    "ncbi_esummary_pubmed_unknown_id": {"db": "pubmed", "ids": ["999999999"]},
    "ensembl_lookup_symbol_gene_a": {"symbol": "GENE_A", "expand": True},
    "ensembl_vep_region_two_variants": {"variant_keys": ["1-100001-A-G", "2-200002-C-T"], "assembly": "GRCh38", "egress_gate_passed": True},
    "uniprot_entry_a0syn1": {"accession": "A0SYN1", "fields": ["accession", "sequence", "ft_domain"]},
    "uniprot_search_gene_a": {"gene_symbol": "GENE_A", "size": 5, "fields": ["accession", "ft_domain", "ft_variant"]},
    "opentargets_associations_gene_a": {"ensembl_gene_id": "ENSG00000999901", "size": 25},
    "opentargets_target_not_found": {"ensembl_gene_id": "ENSG00000999902", "size": 25},
    "chembl_target_by_uniprot_a0syn1": {"accession": "A0SYN1", "limit": 20},
    "chembl_mechanism_chembl9999901": {"target_chembl_id": "CHEMBL9999901", "limit": 100},
    "monarch_association_mondo_9999901": {"subject": "MONDO:9999901", "category": "biolink:DiseaseToPhenotypicFeatureAssociation", "limit": 100},
    "monarch_semsim_compare_two_terms": {"subjects": ["HP:9999901", "HP:9999902"], "objects": ["MONDO:9999901"], "egress_gate_passed": True},
}
