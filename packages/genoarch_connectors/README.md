# genoarch_connectors

Adapters for public research APIs, written so that nothing in the platform needs the network to be tested. Each adapter turns a few
checked parameters into a request, and turns the response bytes into a frozen result that carries its own provenance. A transport sits
between the two. In tests the transport replays a stored fixture. Live access is a separate class that refuses to send anything unless
`GENOARCH_ALLOW_NETWORK=1` is set.

The package has no third-party dependencies. It needs Python 3.10 or newer.

## Quick start (offline)

Run this from the repository root. It uses the recorded Europe PMC fixture and a fixed clock, so the output is the same every time.

```python
from datetime import datetime, timezone
from pathlib import Path

from genoarch_connectors import EuropePmcSearch, ReplayTransport, fetch

transport = ReplayTransport.from_directory(Path("packages/genoarch_connectors/fixtures"))
result = fetch(
    EuropePmcSearch(),
    transport,
    clock=lambda: datetime(2026, 12, 23, 12, 0, 0, tzinfo=timezone.utc),
    query='"FBN1" AND SRC:MED',
    page_size=3,
    result_type="lite",
    cursor_mark="*",
)
print(result.source, "|", result.retrieved_at, "|", result.origin)
print(result.returned_count, "of", result.total_count, "| licence class", result.licence_class)
print(result.records[0].pmid, result.records[0].pub_year)
```

```text
Europe PMC REST | 2026-12-23T12:00:00Z | replay:RECORDED:2026-12-23
3 of 10566 | licence class B
43158028 2026
```

Run it with `PYTHONPATH=packages/genoarch_connectors python your_script.py`. A test runs this exact block and checks the output, so the
example cannot drift from the code.

## Adapters

`fetch(adapter, transport, clock=..., **params)` is the one call: build the request, send it, parse the response. Each adapter also has
`build_request`, `parse_response`, `policy` and `fixture_kind`. `get_adapter(name)` and `all_policies()` list them by registry name.

| Registry name | Host and path | Egress (SF3 section 4.6) | Licence class | Fixture |
| --- | --- | --- | --- | --- |
| `europepmc.search` | www.ebi.ac.uk, `/europepmc/webservices/rest/search` | E1 | B | RECORDED |
| `ncbi.esearch`, `ncbi.esummary`, `ncbi.efetch` | eutils.ncbi.nlm.nih.gov, `/entrez/eutils/` | E1 | B | RECORDED |
| `ensembl.lookup_symbol` | rest.ensembl.org, `/lookup/symbol/homo_sapiens/{symbol}` | E1 | B | SYNTHETIC |
| `ensembl.vep_region` | rest.ensembl.org, `/vep/human/region` (POST) | E2 | B | SYNTHETIC |
| `uniprot.entry`, `uniprot.search` | rest.uniprot.org, `/uniprotkb/` | E1 | B | SYNTHETIC |
| `opentargets.associations` | api.platform.opentargets.org, `/api/v4/graphql` (POST) | E1 | A | SYNTHETIC |
| `chembl.target_by_uniprot`, `chembl.mechanism` | www.ebi.ac.uk, `/chembl/api/data/` | E1 | C (share-alike taint) | SYNTHETIC |
| `monarch.association` | api.monarchinitiative.org, `/v3/api/association` | E1 | B | SYNTHETIC |
| `monarch.semsim_compare` | api.monarchinitiative.org, `/v3/api/semsim/compare` | E3 | B | SYNTHETIC |
| `alphafold_server.prepare` | none: no HTTP call | E0 | D | none |

Every policy lists what is UNVERIFIED for that adapter (`adapter.policy.unverified`). Read it before relying on a field. A SYNTHETIC
fixture is hand-written, marked `"synthetic": true`, and uses invented identifiers; it shows that the parser matches the shape the plan
describes, not that the service returns that shape. The live check is the refresh script below.

## The result envelope

Every result has `source`, `endpoint`, `retrieved_at` (from the injected clock, UTC), `query` (secret-free), `terms_note`,
`licence_note`, `licence_class`, `content_hash` (`sha256:` of the exact response bytes), `request_key`, `origin`, `returned_count`,
`total_count`, `truncated`, `release` and `licence_taint`. Adapter results add their own records. `origin` says whether the bytes came
from a live call or from a replayed fixture (`replay:RECORDED:<date>` or `replay:SYNTHETIC`).

## Transports

| Class | What it does |
| --- | --- |
| `ReplayTransport` | Serves stored fixtures by request key. A request with no fixture raises `FixtureMissingError`. There is no network fallback. |
| `LiveTransport` | Sends with `urllib`, generic user agent `genoarch-research/0.1`, no email or contact address, timeouts, a host allow-list, per-host pacing, exponential backoff on 429 and 5xx that honours `Retry-After`, no redirects, a request budget. Refuses to send unless `GENOARCH_ALLOW_NETWORK=1`. |
| `RecordingTransport` | Wraps another transport and stores what it sees as RECORDED fixtures. Used by the refresh script only. |

`default_live_transport()` builds a `LiveTransport` with this package's per-host gaps and allow-list. Setting `GENOARCH_ALLOW_NETWORK=1`
is a safety switch for network use. It is not an acceptance of any provider's terms: read the terms of each service yourself before you
run live calls (several are marked unread in the adapter policies), and keep live calls off any path where a user's data could reach them.
Calls that would send a variant string (E2) or phenotype terms (E3) carry an `egress_gate_passed` argument that only records that the
caller's own consent step ran. This package does not ask for, store or check consent.

## Fixtures and the refresh script

Fixtures live in `fixtures/recorded/RECORDED_*.json` and `fixtures/synthetic/SYNTHETIC_*.json`. `fixtures/manifest.json` lists what
the refresh script can re-run. For the owner to run where the network is open (Colab or a laptop):

```text
GENOARCH_ALLOW_NETWORK=1 python packages/genoarch_connectors/scripts/refresh_fixtures.py --list
GENOARCH_ALLOW_NETWORK=1 python packages/genoarch_connectors/scripts/refresh_fixtures.py --only ncbi_esearch_pubmed_fbn1_aortic
GENOARCH_ALLOW_NETWORK=1 python packages/genoarch_connectors/scripts/refresh_fixtures.py --write
```

`--list` prints the planned requests and needs no network. Without `--write` the script prints a diff against the committed fixture and
writes nothing. The default request budget is two per selected entry. Entries that send variant strings or phenotype terms need
`--ack EGRESS_EXAMPLES_ONLY`, which states that the manifest holds public documentation examples only. ChEMBL entries need
`--ack SHARE_ALIKE`. These flags are guard rails against a careless run, not consents.

## AlphaFold Server preparer

`AlphaFoldServerPreparer` makes no HTTP call and imports no network module (a test checks the imports and traps every socket at run
time). It takes a UniProt record, a record that a person made a non-commercial statement in the interface, and the time. It returns the
text to paste into the provider's web form and a link to the provider's page. The platform does not log in, accept terms, submit, queue
or keep results. `build_request` and `parse_response` raise `HumanStepRequiredError`. This follows A13 section C and decision A13-D1.

## Tests

From the repository root:

```text
python -m pytest packages/genoarch_connectors
ruff check packages/genoarch_connectors
```

A socket guard in `conftest.py` makes any test that opens a network connection fail. Parser tests run against every fixture. Golden files
are in `tests/golden/`; to regenerate them after a deliberate change, run the tests once with `GENOARCH_UPDATE_GOLDEN=1` and read the
diff. The property tests need `hypothesis` and skip with a message if it is missing.

## Layout

```text
genoarch_connectors/          package code: transports, wire format, fixtures, results, egress checks, adapters/, refresh
fixtures/                     recorded/, synthetic/, manifest.json
scripts/refresh_fixtures.py   command-line wrapper for the refresh script
tests/                        test_conn_*.py, conn_helpers.py, golden/
```

## What this does not do

- It does not decide whether a call may happen. The consent and egress gate belongs to the layer above (SF2, SF3 section 4.6).
- It does not store results, cache them for users, or keep any record of who asked.
- It does not fetch abstracts, full text or author affiliations. Recorded fixtures keep titles, identifiers and basic metadata only.
- It does not run AlphaFold Server jobs, log in to it, accept its terms, or keep its results.
- It does not cover ClinVar efetch, Ensembl variant_recoder, Ensembl VEP by HGVS or with extra options, Ensembl overlap, ELink,
  PubTator3, Europe PMC annotations or full text, Monarch phenotype-to-gene search, or ChEMBL activity data.
- It does not verify the services' terms. Many are marked UNVERIFIED in the adapter policies and in the report.
- It does not send an email address, API key, token or any personal identifier. NCBI requests carry `tool=udp-research` and no email.
- It does not make clinical statements. ClinVar fields are research metadata and are not for direct diagnostic use (CE-024).
