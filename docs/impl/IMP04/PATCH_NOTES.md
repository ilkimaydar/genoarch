# IMP04 patch notes: changes the integration agent should make to shared files

IMP04 added only `packages/genoarch_connectors/` and this file. It did not edit any shared file. The changes below are proposals; each one is
small and none is needed for the package's own tests, which run from the package directory or from the repository root.

## 1. Run the package tests and lint in CI and in `make`

The root `pytest` config has `testpaths = ["tests"]`, so `python -m pytest -q` at the root does not collect the package's tests. The Makefile
and `ci.yml` lint `core api scripts tests` only.

- `Makefile`, target `lint`: add `ruff check packages` (the package passes `ruff check` and `ruff format --check` with the repository's
  settings: line length 160, rules E, F, W, I, target py310).
- `Makefile`, target `test`: add `$(PY) -m pytest -q packages/genoarch_connectors` (or add `packages/genoarch_connectors/tests` to
  `testpaths`). The package has its own `conftest.py` that puts the package directory on `sys.path`, so no `pythonpath` change is needed.
  If more packages follow, a glob such as `packages/*/tests` in `testpaths` is the natural form.
- `.github/workflows/ci.yml`: the same two lines in the Lint and Tests steps.

Tests under `packages/genoarch_connectors/tests/` have unique file names (`test_conn_*.py`) and share a helper module `conn_helpers.py` that is
imported as a top-level module. Two packages whose test files share a basename would clash under pytest's default import mode, so other packages
should use their own prefix too.

## 2. Add `hypothesis` to the dev dependencies

The property tests (`tests/test_conn_properties.py`, 22 tests) use `hypothesis` and skip with a message if it is not installed. Neither
`pyproject.toml` (`dev` extra) nor `requirements-dev.txt` lists it, so CI would skip them silently. Proposal: add `hypothesis>=6` to both.
Version used by IMP04: 6.177.3. The package's own `pyproject.toml` has no runtime dependencies.

## 3. Documentation

- `docs/ARCHITECTURE.md`: one paragraph and a link to `packages/genoarch_connectors/README.md` (adapters behind an injected transport; replay
  in tests; live transport refuses without `GENOARCH_ALLOW_NETWORK=1`).
- The package README is the place for usage. Nothing in the root README needs to change.

## 4. Settings that the integration agent should keep as they are

- `GENOARCH_ALLOW_NETWORK=1` is a safety switch, not consent. It must not be set in CI, in any default environment file, or in any service
  that handles user data. It is for the owner's own fixture refresh runs (Colab or a laptop) and for a future thin server whose egress gate is
  built above this package (SF2, SF3 section 4.6).
- The refresh script's `--ack` flags are guard rails against a careless run. They do not stand in for the owner's reading of a provider's
  terms (L02B), and no code should set them automatically.
- Do not add the AlphaFold Server preparer to any route that creates the non-commercial attestation on the user's behalf. The attestation
  record must come from a person acting in the interface (A13 section C).

## 5. Mapping to the canonical schema (IMP01 writes that package in parallel)

IMP04 does not import IMP01's package. The integration agent writes the glue. Field names on the right are from A10 section 3.3 (`resource`,
`resource_pin`, `prov_event`), the `api_cache` table in A10 section 4 and the `run` table in A10 section 5.

| `ConnectorResult` field | Canonical field | Note |
| --- | --- | --- |
| adapter `name` (registry key) | `resource.id` | The integration agent maps the registry name to A10's resource id (for example `ensembl.vep_region` to `ensembl_vep`). `source` is a display string, not a key. |
| `endpoint` | `prov_event.used[].endpoint`, `api_cache.endpoint` | |
| `query` | `api_cache.params`, `prov_event.used[]` | A canonical query string (a body hash for POST), not JSON. Wrap it, for example `{"canonical_query": ...}`. |
| `retrieved_at` | `resource_pin.retrieved_at`, `api_cache.fetched_at` | UTC, whole seconds, from the injected clock. |
| `release` | `resource_pin.version_label` | `version_kind='declared'` when set (only Europe PMC sets it, from the response's own version field). When None use `version_kind='observed_date'`. |
| `content_hash` | `prov_event.entity.id`, `api_cache.payload_sha256` | `sha256:` plus hex of the exact response bytes. It is not `resource_pin.digest`, which is for a release file. |
| `request_key` | `api_cache.cache_key` (with the pin's version label in the key, A10 section 4) | Not `prov_event.params_hash`, which hashes stage inputs. |
| `licence_class` | `api_cache.licence_class` | Class D must not be persisted (`payload` NULL). |
| `licence_note`, `terms_note` | `resource.attribution_req` text, report footers | Plain sentences with the plan section or register row they came from. |
| `licence_taint` | `run.licence_taint` (text array) | Set only by ChEMBL (`CC-BY-SA-3.0`); AlphaFold Server hand-off results carry `no_docking_screening`. |
| `origin` | `prov_event.kind` | `live` becomes `resource_called`. `replay:*` is for tests and development and must never be written as a production event. `cache_hit` is the caller's. |
| `returned_count`, `total_count`, `truncated` | `prov_event.detail` | The retrieval envelope of A13 section D item 7. |
| record types | stage models | Europe PMC and PubMed records to literature items; ClinVar esummary to a clinical assertion with CE-024 wording; VEP to variant consequence; Open Targets to a target-disease association; ChEMBL to the share-alike panel only (CE-067). |

Not carried by the result: HTTP status (a non-2xx raises instead), `etag` (the UniProt and AlphaFold TTL rows in A10 say to revalidate with
it), and a resolved `resource_pin_id`. A10 section 4 says a stage must call upstream through the `@resource` decorator and that CI greps for
bare `httpx` calls; this package uses `urllib` inside `LiveTransport` only, so the decorator should wrap `fetch(...)` and the grep rule
should be told that `packages/genoarch_connectors/genoarch_connectors/transports.py` is the one allowed place.

## 6. Known gaps to close before any live use

- Response keys of the Ensembl lookup, UniProt, ChEMBL and Monarch parsers, and the whole Monarch semsim shape, are not in the plan; they are
  listed in each fixture's `unverified_fields` and in each adapter's `policy.unverified`. The owner's first refresh run (see the README)
  turns each SYNTHETIC fixture into a RECORDED one and prints a diff; read it before trusting the parser.
- Terms for Ensembl REST, UniProt, Open Targets, ChEMBL and Monarch are unread in the plan (L02B rows). The pacing gaps in
  `genoarch_connectors/hosts.py` are this package's floors, not published limits, except where a policy cites a source.
- Python 3.10 was not available in the build sandbox. The suite passes on 3.13, and, apart from the property tests, on 3.11 and 3.12.
