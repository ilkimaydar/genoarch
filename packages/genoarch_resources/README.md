# genoarch_resources

Resource register, licence conflicts, version pins and a content-addressed cache for the Genoarch platform.

It reads the project's licence registers (L02A for data resources, L02B for models and services, and the dataset registers written by the
dataset agents), says which resources a stage may use and what stands in the way, lists the rows that wait for a person, pins releases by
checksum, fetches pinned files into a cache that verifies every byte, and writes `docs/LICENCE_REGISTER.md`.

Research use only. Nothing here is clinical advice or legal advice. The licence classes are proposals read from the register rows, for the
project owner to confirm.

## Safety rules built in

- **No network by default.** The only code that can reach a network is `HttpFetcher`, and it refuses unless the environment variable
  `GENOARCH_ALLOW_NETWORK` is exactly `1`. Every test runs with a guard that fails on any socket call.
- **Code never accepts terms.** Rows that need a decision, an agreement or an application are listed by `owner_actions()` for a person. Nothing
  here signs, applies, registers, buys or contacts anyone.
- **Fail closed.** An unreadable or missing licence class is `UNKNOWN` (platform class `U`), an unknown cost never passes a cost ceiling,
  a row whose terms were not read has status `CANDIDATE` and is left out of `select()`, and an id with no register row is a BLOCK.
- **Bytes are verified.** A file is stored under its sha256 and checked again when it is read. Bytes that do not match their pin are never
  stored under it; both digests are reported and the bytes are kept in `quarantine/` for inspection.
- **No identifiers.** The fetcher sends a generic User-Agent, no credentials and no cookies; register cells that look like an email address,
  an API key or a library-proxy host are rejected by name of class, never repeated.

## Install and run

Python 3.10 or newer (written for 3.10; the tests here ran on 3.11 only, and 3.10 syntax was checked without a 3.10 interpreter).
Dependencies: `pydantic>=2.5`, and `httpx>=0.25` which is imported only when a download is attempted. Tested here with pydantic 2.14.4 and
httpx 0.29.0.

The package is used in place: change into this folder (the one that holds `genoarch_resources/`), or put it on `PYTHONPATH`.

```sh
cd packages/genoarch_resources
python -m genoarch_resources --help
```

The folder also builds as a wheel with setuptools (tested offline with `pip wheel --no-deps --no-build-isolation .`); the wheel carries the
two data files described below. The command-line defaults (`seed/` and `docs/`) assume this repository layout, so an installed copy needs
`--register` and `--output`.

## A first run

The example register `examples/SYNTHETIC_register_10.tsv` holds ten invented rows (SYN-001 to SYN-010); nothing in it is a real resource.
SYN-001 to SYN-003 are three releases of one series, `syn-freq`, and SYN-003 is the newest but has status CANDIDATE.

```python
from datetime import date
from pathlib import Path

from genoarch_resources import Cost, IntendedUse, Register

register = Register.from_files([Path("examples/SYNTHETIC_register_10.tsv")])
print(len(register), "rows loaded")

# Free rows that allow commercial use: every release of every series, no as-of date.
for row in register.select(max_cost=Cost.FREE, commercial=True):
    print(row.id, row.licence_class, row.release_date)

# The same question as of 2025-06-01: the newest release of each series not after that day.
print("as of 2025-06-01:")
for row in register.select(asof=date(2025, 6, 1), max_cost=Cost.FREE, commercial=True):
    print(row.id, row.licence_class, row.release_date)

# As of 2026-12-31 the newest release of syn-freq is SYN-003, which is unverified, so the series drops out. SYN-002 does not stand in for it.
print("syn-freq as of 2026-12-31:", [row.id for row in register.select(asof=date(2026, 12, 31), series="syn-freq")])

# What stands in the way of a charging service that would use three of the rows?
for item in register.licence_conflicts(["SYN-002", "SYN-005", "SYN-006"], IntendedUse.COMMERCIAL_SERVICE):
    print(item.severity, item.resource_id, item.code)

# Which rows wait for a person? (The code lists them; it never accepts terms.)
for action in register.owner_actions():
    print(action.resource_id, action.kind)
```

```output
10 rows loaded
SYN-001 OPEN_CC0 2024-01-15
SYN-002 OPEN_CC0 2025-03-01
SYN-004 OPEN_CC_BY 2025-05-06
SYN-005 OPEN_SHAREALIKE None
as of 2025-06-01:
SYN-002 OPEN_CC0 2025-03-01
SYN-004 OPEN_CC_BY 2025-05-06
syn-freq as of 2026-12-31: []
BLOCK SYN-006 COMMERCIAL_USE_BARRED
OWNER_DECISION SYN-005 SHARE_ALIKE_DUTY
SYN-007 DECIDE_OR_AGREE
SYN-008 READ_AND_RECORD_TERMS
```

`select(asof=...)` first reduces each series to its newest release not after the date, and only then applies the other filters, so a newer
release that fails a filter is never silently replaced by an older one. Rows with no `release_date` are withheld when `asof` is given.

The command line answers the same questions:

```console
$ python -m genoarch_resources list --free --commercial --register examples/SYNTHETIC_register_10.tsv
Id       Resource                             Kind  Class                Cost  Commercial  Status         Release date
-------  -----------------------------------  ----  -------------------  ----  ----------  -------------  ------------
SYN-001  SYNTHETIC variant frequencies v1     data  OPEN_CC0 (A)         FREE  YES         VERIFIED_OPEN  2024-01-15
SYN-002  SYNTHETIC variant frequencies v2     data  OPEN_CC0 (A)         FREE  YES         VERIFIED_OPEN  2025-03-01
SYN-004  SYNTHETIC phenotype ontology         data  OPEN_CC_BY (B)       FREE  YES         VERIFIED_OPEN  2025-05-06
SYN-005  SYNTHETIC share-alike chemistry set  data  OPEN_SHAREALIKE (C)  FREE  YES         VERIFIED_OPEN  -
4 of 10 rows
```

`--free` keeps rows whose cost is known to be FREE. A row whose cost is UNKNOWN never passes (here: SYN-008), and the note on stderr says so.

```console
$ python -m genoarch_resources conflicts --use COMMERCIAL_SERVICE --register examples/SYNTHETIC_register_10.tsv SYN-006 SYN-099
BLOCK  SYN-006  COMMERCIAL_USE_BARRED  [FIELD:COMMERCIAL_USE_BARRED; source SYN-006]
    The register records commercial use as not allowed.
BLOCK  SYN-099  UNREGISTERED_RESOURCE  [FIELD:UNREGISTERED_RESOURCE; source none]
    SYN-099 has no row in the register, so its terms are unknown; add and verify a row first.
Findings: 2, blocking: 2, for use COMMERCIAL_SERVICE
```

`conflicts` exits 1 when any finding is a BLOCK, so it can gate a build.

```console
$ python -m genoarch_resources owner-actions --register examples/SYNTHETIC_register_10.tsv
Id       Resource                            Action                 Class           Read first
-------  ----------------------------------  ---------------------  --------------  -------------------------------------------
SYN-007  SYNTHETIC controlled-access cohort  DECIDE_OR_AGREE        RESTRICTED_DUA  https://example.org/synthetic/cohort/access
SYN-008  SYNTHETIC unread terms set          READ_AND_RECORD_TERMS  UNKNOWN         https://example.org/synthetic/unread
Rows waiting for a person: 2. This tool accepts no terms and requests no access.
```

The other commands are `summary`, `gen-docs` and `check`.

## Register files

`Register.from_files(paths)` accepts three layouts and detects each from its header. Column names are matched after lower-casing and
replacing spaces and hyphens, a few synonyms are accepted (`license` for `licence`, `id` for `dataset_id`), and unknown columns are kept
in `Resource.extra`. A problem in a row is reported with the file, the row number (the header is row 1) and the column, and the row is left
out; strict loading (the default) raises `RegisterValidationError` listing every problem, `strict=False` keeps the good rows and collects
the problems in `register.issues`.

| Layout | Files | Main columns |
|---|---|---|
| dataset register (`register`) | `DS*_register.tsv` in `plan/datasets/`, the layout of `_BRIEF_datasets.md` | `dataset_id`, `name`, `provider`, `release_or_version`, `licence`, `licence_class`, `cost`, `commercial_use`, `redistribution`, `access_route`, `landing_url`, `licence_evidence_url`, `reachable_via`, `status`, `verified_on`, and more (24 columns) |
| L02A (`l02a`) | `L02A_data_resources.tsv` | `id`, `resource`, `component`, `primary_url`, `evidence_grade`, `licence_or_terms`, `commercial_use`, `verdict`, `date_read`, `notes` |
| L02B (`l02b`) | `L02B_models_services.tsv` | `id`, `item`, `component`, `url_read`, `licence_name`, `hosted_or_self_hosted`, `commercial_use`, `verdict`, `date_read`, `notes` |

The dataset-register loader needs no edits for the files that exist today: it accepts `+`-joined values in `reachable_via` (`API+COLAB`),
the placeholder text "not located", "not recorded" or "UNVERIFIED" in a URL column (read as no URL), a bare host with a note after it in a URL
column (`example.org/data (as written in the paper)`: no scheme is guessed, so the row gets no URL, a warning, and the cell text in `extra`),
and free text in `redistribution` and `verified_by`. Any other text in a URL column, a scheme other than http(s) and a URL with embedded
credentials are errors that name the file, row and column.
It adds four optional columns that the dataset agents do not have to write: `kind` (`data`, `model` or `service`; default `data`), `series`
(rows with the same series are releases of one resource), `release_date` (`YYYY-MM-DD`) and `pins`. `release_or_version` is free text in the
dataset registers, so a release date is never guessed from it.

`pins` holds files separated by semicolons: `path|sha256|size` or `path|sha256|size|url`. A pin URL must be plain http(s) without a query
string, because a signed link keeps its secret there and a register file is committed to a repository.

### Licence classes

| `licence_class` | Platform letter (A10 4.1, SF5 4.2) | Meaning |
|---|---|---|
| `OPEN_CC0` | A | public domain or CC0 |
| `OPEN_CC_BY`, `OPEN_ATTRIBUTION_OTHER` | B | open with attribution |
| `OPEN_SHAREALIKE` | C | open, derived material must carry the same licence |
| `NONCOMMERCIAL_ONLY`, `ACADEMIC_ONLY`, `RESTRICTED_DUA`, `PAID` | D | restricted: non-commercial, academic users only, a data use agreement, or paid |
| `UNKNOWN` | U | unresolved; fails closed |

### How L02A and L02B rows get their class

L02A and L02B record a verdict (OPEN, ATTRIBUTION, SHARE_ALIKE, RESTRICTED, BLOCKER, UNVERIFIED), not a class, cost or status. The loader maps
one onto the other:

- OPEN gives `OPEN_CC0` when the licence text names CC0 or the public domain, `OPEN_CC_BY` when it starts with CC BY or Creative Commons
  Attribution (not SA, NC or ND), and `OPEN_ATTRIBUTION_OTHER` otherwise. ATTRIBUTION gives `OPEN_CC_BY` or `OPEN_ATTRIBUTION_OTHER` the same
  way. SHARE_ALIKE gives `OPEN_SHAREALIKE`. UNVERIFIED gives `UNKNOWN` and status `CANDIDATE`.
- RESTRICTED and BLOCKER rows need a person's reading of the row. Each has an entry in `genoarch_resources/data/l02_overrides.tsv` with the
  class, the commercial-use value and a one-line basis; a RESTRICTED or BLOCKER row with no entry gets class `UNKNOWN` and an error. An entry
  records the verdict it was written for, so a changed row is caught as drift.
- Gated access that needs accepting terms is `RESTRICTED_DUA`; a limit to academic or not-for-profit users is `ACADEMIC_ONLY`; a bar on
  commercial use is `NONCOMMERCIAL_ONLY`; anything that depends on the source, the article or an unclear clause is `UNKNOWN`.
- Status: grade B or C rows and UNVERIFIED rows are `CANDIDATE`; RESTRICTED and BLOCKER rows are `RESTRICTED_OWNER_ACTION`; the rest are
  `VERIFIED_OPEN`.
- **Cost is `UNKNOWN` for every L02 row** except three recorded as free for academic users (L02B-002 to L02B-004), because L02A and L02B record
  terms, not prices. So `select(max_cost=Cost.FREE)` returns nothing from the L02 files alone.

The classes are single-row readings. SF5 section 4.2 describes a stricter reconciliation across several sources (any disagreement gives U);
that reconciliation is not built here, and four of its seed results differ from the single-row readings in the L02 files (gnomAD, the Human
Protein Atlas, PanelApp and the UCSC chain; SF5 seeds each as U). Treat these classes as inputs for the owner's review (ENG01 section 12 puts the
licence seed in review tier 0).

### The shipped seed registers

`seed/` holds byte-identical copies of the two real licence registers, so the package works without the plan folder. Rows loaded by licence
class:

```console
$ python -m genoarch_resources summary
Rows loaded: 129
  L02A_data_resources.tsv: 62 rows (l02a layout, sha256 e9d2e0036ff4)
  L02B_models_services.tsv: 67 rows (l02b layout, sha256 b1b8ade11f1e)

Licence class           Platform class  L02A_data_resources.tsv  L02B_models_services.tsv  All
----------------------  --------------  -----------------------  ------------------------  ---
OPEN_CC0                A               8                        0                         8
OPEN_CC_BY              B               11                       3                         14
OPEN_ATTRIBUTION_OTHER  B               15                       24                        39
OPEN_SHAREALIKE         C               4                        3                         7
NONCOMMERCIAL_ONLY      D               4                        7                         11
ACADEMIC_ONLY           D               2                        0                         2
RESTRICTED_DUA          D               4                        18                        22
PAID                    D               0                        0                         0
UNKNOWN                 U               14                       12                        26
Total                                   62                       67                        129

Status                   Rows
-----------------------  ----
VERIFIED_OPEN            54
CANDIDATE                29
RESTRICTED_OWNER_ACTION  46
REJECTED                 0

Kind     Rows
-------  ----
data     66
model    42
service  21
```

The dataset registers are not copied into `seed/` (they are still being written). Put one there, or pass `--register`, and run `gen-docs`;
the loader reads them unedited.

## Choosing resources: `Register.select`

Keyword arguments, all optional, all combined with AND:

| Argument | Effect |
|---|---|
| `asof`, `asof_rule` | newest release of each series dated on or before (`on_or_before`, default) or strictly before (`strictly_before`) the date; applied first; a series with no such release drops out and nothing older or newer is substituted; rows without a date are withheld; two releases with the newest date raise `AmbiguousReleaseError` |
| `max_cost` | known cost not above the ceiling: `FREE` < `FREE_REGISTRATION` < `FREE_ACADEMIC` < `PAID`; `UNKNOWN` never passes |
| `commercial=True` | commercial use is `YES` (`None` or `False` applies no filter) |
| `status`, `include_unverified` | default leaves out `CANDIDATE` and `REJECTED`; `include_unverified=True` adds `CANDIDATE`; `status=[...]` names the statuses exactly |
| `kind`, `licence_classes`, `series` | plain filters |

## Licence conflicts

`register.licence_conflicts(stage_resource_ids, intended_use)` returns `Conflict` records, worst first. An empty list means that no check found
a problem, not that the use is legal. Intended uses: `RESEARCH`, `COMMERCIAL_SERVICE`, `REDISTRIBUTE`, `THIRD_PARTY_ACCESS`, `PATIENT_DATA`.
Severities: `BLOCK`, `OWNER_DECISION`, `NOTE`.

Two kinds of check run for each row:

- **Field checks** derived from the row (rule id `FIELD:<code>`): rejected or unverified rows, owner action pending, unresolved class, paid
  resource, commercial use barred or not cleared, share-alike duty, redistribution barred, and hosted services for patient data. An id with no
  register row is a BLOCK.
- **Curated rules** in `genoarch_resources/data/licence_rules.tsv`. Each rule cites the L02A or L02B row it restates (`source_row`), carries an
  `anchor` phrase that must occur in that row's text, and says which intended uses and severity apply. A rule without a source row is
  rejected, a rule whose anchor is no longer in its row fails the load, and a rule whose source row is not among the loaded files stays
  inactive (the generated document counts them).

To add a rule: read the row in L02A or L02B, copy a phrase from it into `anchor`, state the consequence in `message`, add the line, run the
tests and `gen-docs`.

### Declaring what a stage uses

`@resource("SYN-004", "SYN-005")` records the register rows a function uses. It is declaration only: the function is returned unchanged and
nothing is looked up when it runs. A planner reads the declarations and asks the register.

```python
from genoarch_resources import IntendedUse, Register, resource, resources_of


@resource("SYN-004", "SYN-005")
def build_features():
    """A stage that declares the register rows it uses."""


register = Register.from_files(["examples/SYNTHETIC_register_10.tsv"])
for item in register.licence_conflicts(resources_of(build_features), IntendedUse.REDISTRIBUTE):
    print(item.severity, item.resource_id, item.code)
```

```output
OWNER_DECISION SYN-005 SHARE_ALIKE_DUTY
```

## Version pins and the cache

`CacheClient(root, fetcher=None, offline=False)` stores files under `root/objects/<first two digits>/<sha256>` (mode 0444).

- `put_bytes`, `put_file`, `get`, `has`, `verify_all` work on the store; `get` re-hashes the file and moves a corrupt one to `quarantine/`.
- `fetch(url, sha256, size=None)` returns the verified object, downloading it first when it is missing and the client is online. A held
  object is returned without calling the fetcher. `fetch_pin`, `fetch_resource` and `fetch_asof` do the same for pins and releases.
- A download that breaks off keeps its bytes in `partial/<sha256>.part`; the next call resumes with a byte-range request. If the server ignores
  the range the file restarts from byte 0, and if it answers 416 the stale partial file is dropped and the download restarts.
- A download whose size differs from the pin, or whose sha256 differs, is refused. Nothing is stored under the pin and both digests are in
  the error (`HashMismatchError`).
- `offline=True` never calls the fetcher. A file that is not held raises `OfflineMissError` with the code `REPLAY_IMPOSSIBLE`, and nothing is
  substituted.
- `fetch_asof(releases, asof, pin_path)` takes the newest pinned release not after the date and fetches one of its files. Only a release with
  status `VERIFIED_OPEN` is fetched unless `allowed_status` says otherwise; an unverified newest release raises `ReleaseNotAllowedError`
  instead of falling back to an older one.

The fetcher is injected: any callable `fetcher(url, offset)` that returns a `FetchResponse`. The default, `HttpFetcher()`, refuses without
`GENOARCH_ALLOW_NETWORK=1`. The example uses an in-memory fetcher, so it needs no network:

```python
import tempfile
from datetime import date
from pathlib import Path

from genoarch_resources import CacheClient, FetchResponse, Register

register = Register.from_files([Path("examples/SYNTHETIC_register_10.tsv")])
payload = b"SYNTHETIC file for SYN-002\n"  # the bytes whose sha256 and size the example register pins for SYN-002


def in_memory_fetcher(url, offset=0):
    """Stands in for the network: serves the bytes from memory."""
    return FetchResponse(chunks=[payload[offset:]], start=offset, total_size=len(payload))


with tempfile.TemporaryDirectory() as folder:
    cache = CacheClient(Path(folder) / "cache", in_memory_fetcher)
    selection, path = cache.fetch_asof(register.releases("syn-freq"), date(2025, 6, 1), "freq.tsv")
    print("as of 2025-06-01:", selection.resource.id, "chosen,", selection.snapshot_gap_days, "days before that date")
    print("stored as", path.parent.name + "/" + path.name[:12] + "...", "and verified:", cache.verify_all() == [])
    offline = CacheClient(Path(folder) / "cache", offline=True)
    print("replay offline gives the same file:", offline.fetch_asof(register.releases("syn-freq"), date(2025, 6, 1), "freq.tsv")[1] == path)
```

```output
as of 2025-06-01: SYN-002 chosen, 92 days before that date
stored as 37/37c5cbf4dcdf... and verified: True
replay offline gives the same file: True
```

`examples/offline_demo.py` runs the whole sequence, including an interrupted and resumed download, an offline replay and a refused download
whose bytes do not match the pin:

```console
$ python examples/offline_demo.py
rows loaded: 10
free, commercial-use rows, newest release as of 2026-12-31
  SYN-004 SYNTHETIC phenotype ontology released 2025-05-06
with unverified rows included, the newest release is chosen first and nothing older replaces it:
  SYN-003 CANDIDATE
conflicts for a charging service that uses SYN-002, SYN-005, SYN-006, SYN-008, SYN-099
  BLOCK SYN-006 COMMERCIAL_USE_BARRED
  BLOCK SYN-008 COMMERCIAL_USE_UNCLEARED
  BLOCK SYN-008 TERMS_NOT_VERIFIED
  BLOCK SYN-099 UNREGISTERED_RESOURCE
  OWNER_DECISION SYN-005 SHARE_ALIKE_DUTY
rows that wait for a person (this code accepts no terms):
  SYN-007 DECIDE_OR_AGREE
  SYN-008 READ_AND_RECORD_TERMS
interrupted after 13 bytes; the partial file is kept
resumed from offset 13; stored 37c5cbf4dcdf verified
fetcher calls so far: 2 (the second fetch came from the cache)
as of 2025-06-01 the pinned release is SYN-002, 92 days older; same file: True
as of 2026-12-31 the newest release is unverified, so nothing was fetched and no older one was substituted
offline replay returns the same file: True
offline with nothing held: REPLAY_IMPOSSIBLE
download refused, the pin and the received digest differ: True
```

## The licence register document

`python -m genoarch_resources gen-docs` writes `docs/LICENCE_REGISTER.md` from the register files in `seed/`. The document is a pure function
of the register: rows in natural id order, the sha256 of every source file, the evidence URL and the date the terms were read for each row,
rows with status CANDIDATE marked **UNVERIFIED**, the owner actions and the conflict rules. It has no timestamp and no path, so the same files
always give the same bytes.

`python -m genoarch_resources check` exits 1 when the committed document differs from a fresh one, and prints the first lines of the
difference. That is the ENG-005 guard (A10 section 7.4 calls the test `test_licence_register_matches_docs`); the package's own tests run the
same comparison. Regenerate after any change to a register file, to `licence_rules.tsv` or to `l02_overrides.tsv`.

## Public API

| Name | What it is |
|---|---|
| `Resource`, `Pin`, `Conflict`, `OwnerAction` | immutable pydantic models: one register row, one checksum pin, one finding, one waiting row |
| `LicenceClass`, `Cost`, `CommercialUse`, `Status`, `Kind`, `ReachableVia`, `Tri`, `DatedReleases`, `IntendedUse`, `Severity`, `OwnerActionKind` | closed vocabularies; `parse()` is tolerant about spelling only |
| `load_file(path)` | one file to a `LoadResult`: `resources`, `issues` (each a `ValidationIssue` with file, row, column and message) and `source` (a `SourceInfo` with file name, sha256, layout and row count) |
| `Register` | `from_files`, `from_resources`, `by_id`, `get`, `require`, `releases`, `select`, `licence_conflicts`, `owner_actions`, `counts_by_licence_class`, `counts_by_status`, `counts_by_kind`, `rules`, `inactive_rules`, `issues`, `sources` |
| `select_release`, `pick_per_series`, `Selection`, `ON_OR_BEFORE`, `STRICTLY_BEFORE` | as-of selection on its own |
| `field_conflicts`, `load_rules`, `Rule`, `natural_key` | the conflict checks, the curated rules, and the sort key that puts `L02A-2` before `L02A-10` |
| `resource`, `resources_of`, `ResourceDeclarations`, `DEFAULT_DECLARATIONS` | the stage declaration |
| `CacheClient`, `sha256_file` | the content-addressed cache |
| `HttpFetcher`, `FetchResponse`, `network_allowed`, `require_network_allowed` | the fetch layer and the network switch |
| `render_licence_register`, `write_licence_register`, `check_licence_register` | the licence register document |
| `ResourcesError` and its subclasses | `RegisterValidationError`, `UnknownResourceError`, `DuplicateResourceError`, `NetworkRefusedError`, `FetchError`, `TransientFetchError`, `RangeNotSatisfiableError`, `DownloadInterruptedError`, `HashMismatchError`, `SizeMismatchError`, `CacheMissError`, `CacheCorruptionError`, `OfflineMissError`, `PinNotFoundError`, `ReleaseNotAllowedError`, `AmbiguousReleaseError`, `NoSnapshotError` |

## What this does not do

- It does not accept terms, sign, apply for access, register, pay or contact a provider. It lists what a person has to do.
- It does not decide what is legal. The classes are single-row readings for the owner to confirm, not legal advice.
- It does not reconcile several sources into the platform's final class (SF5 section 4.2 `reconcile()`), and it does not read a provider's page.
- It does not enforce licence classes while a stage runs (A10 section 4.1 describes resolving and recording pins, refusing to persist class D
  and tainting class C). `@resource` only declares.
- It has no rate limiting, no `Retry-After` handling and no automatic retry (A10 task 12 mentions a token bucket); a caller retries `fetch`,
  which resumes. There is no cross-process locking in the cache (two processes fetching one digest waste work but cannot store wrong bytes),
  no size limit and no eviction.
- It does not mirror files, run an archive job or check that a URL is alive.
- It does not know prices: L02A and L02B record terms, so cost is `UNKNOWN` for their rows.
- It does not infer a release date from the free-text `release_or_version` column.
- The HTTP handling (status codes, byte ranges, encodings) follows the HTTP standard and was exercised only against `httpx.MockTransport`; it
  has not been run against a live server (UNVERIFIED), and neither has `HttpFetcher()` on a real network.
- It holds no patient data, and its tests use only invented rows and bytes labelled SYNTHETIC.

## Tests

From this folder: `python -m pytest`. The tests need `pytest` and `hypothesis`. No test uses a network. Tests that read the real registers use the
copies in `seed/`; those that read the plan folder (dataset registers, copy check) look in `GENOARCH_PLAN_DIR` and skip with a message when
it is absent. Golden files are in `tests/golden/`; to change one on purpose, regenerate it with the function it tests and review the
difference by eye before committing.

## Sources

Specifications read: A10 sections 4.1 and 7.4 (`@resource`, cache client, document guard), SF5 sections 4.2, 5 and 7 (licence rule, as-of
rules, checksum mismatch), `_BRIEF_datasets.md` (register schema), ENG01 section 12 (review tiers), and the licence registers L02A and L02B
(copies in `seed/`).
