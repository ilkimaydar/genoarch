# genoarch_prov

Append-only, hash-chained provenance log and a Provenance Run Crate exporter with its own validator, for the Undiagnosed Disease Platform. Status: draft,
version 0.1.0 (task IMP02). Research use only. Not a clinical tool. Standard library only (Python 3.10 or newer; see "Decisions and open points" for what was
and was not run on 3.10). Every example here and in the tests is SYNTHETIC: invented stages, invented resources, invented case, no real patient or person data,
no network.

It implements the event log of A10 section 3.3 (`prov_event`, the 14 kinds of `prov_kind`) plus the seven kinds that SF6 sections 2 and 4.1 add, the run crate of
SF5 section 4.5 and `SF5_examples/sf5_asof_reference.py` (which SF4 task 12 and SF6 task F6-12 build on), and the RO-Crate version choice of SF4 D-SF4-4
(1.3, 1.2 or 1.1 as a parameter). A10's repository layout names this package (`genoarch_prov`: `prov_event` writer, RO-Crate exporter). The sibling package
`genoarch_dag` produces the events and the run record that this package stores and exports.

## Run it

From the repository root, with Python 3.10 or newer (the tests use `pytest`; `hypothesis` is optional and adds property tests):

```
python -m pytest packages/genoarch_prov -q -p no:cacheprovider
python -m pytest packages/genoarch_dag packages/genoarch_prov -q -p no:cacheprovider
```

A short, complete use of the log (this block is executed by a test; run it with `PYTHONPATH=packages/genoarch_prov python3 -`):

```python
import tempfile
from pathlib import Path

from genoarch_prov import ProvenanceLog, verify_chain

with tempfile.TemporaryDirectory() as tmp:
    log = ProvenanceLog(Path(tmp) / "prov.jsonl")
    log.append("run_started", run_id="run_demo", at="2026-12-23T10:00:00.000Z")
    log.append("run_finished", run_id="run_demo", at="2026-12-23T10:00:01.000Z", detail={"status": "COMPLETE"})
    anchor = log.anchor()  # publish this somewhere the writer cannot edit
    print(verify_chain(log.path, anchor=anchor).ok, log.count)
```

The full worked example (six synthetic stages, one run, three replays, this log and the run crate) is the `genoarch_dag` command:

```
PYTHONPATH=packages/genoarch_dag:packages/genoarch_prov python3 -m genoarch_dag.worked_example --out /tmp/udp_worked_example
```

It writes `provenance.jsonl`, `ro-crate-metadata.json` and `udp-run-sidecar.json` among its files. Byte-stable copies of the inputs and outputs used by this
package's tests are in `packages/genoarch_prov/tests/golden/`.

## Event format

One event is one line of canonical JSON (keys sorted, no whitespace, UTF-8, `\n` terminator). The log never reads a clock and never generates an id: the caller
passes `at` and `run_id`, so the same calls always write the same bytes. `ProvenanceLog.append(kind, *, run_id, at, ...)` validates everything first and writes
nothing when a rule fails; missing parent directories are created on the first write. Opening an existing file verifies it; a corrupt log cannot be appended to
(`ChainCorruptError`). One writer at a time.

| Field | Rule |
|---|---|
| `seq` | Assigned by the log: 1, 2, 3, ... within one file (A10's `seq` is per store). |
| `kind` | One of the 21 kinds below. |
| `run_id` | String matching `[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}` (A10 uses a uuid column; the string form is a decision for the integration step). |
| `at` | A real UTC time written `YYYY-MM-DDTHH:MM:SS[.f]Z` with ASCII digits and 1 to 6 fraction digits (month 13, second 60 and the like are refused). |
| `stage` | `null`, or a stage name matching `[a-z][a-z0-9_]{0,62}`. |
| `activity` | `null` or a string (A10's example: `stage:variant_consequence@1.2.0`). |
| `agent` | `null` or an object. |
| `used`, `generated` | Lists (default empty). |
| `params_hash`, `output_hash` | `null` or 64 lower-case hex characters. |
| `duration_ms` | `null` or a non-negative integer (a boolean is refused). |
| `detail` | An object (default empty). |
| `prev_hash`, `hash` | The chain: see below. |

`activity`, `agent`, `used`, `generated` and `detail` must be canonical-JSON serialisable, nested no deeper than 64 levels, and free of strings that look like an
email address or a well-known credential (`sensitive_paths`; a heuristic backstop for A9, not de-identification). Every message, path and report this package
produces passes through `redact`, so an offending value is replaced by a fixed placeholder and never echoed.

Event kinds. A10 section 3.3, 14: `run_started`, `stage_started`, `stage_succeeded`, `stage_abstained`, `stage_failed`, `stage_skipped`, `stage_denied`,
`resource_called`, `cache_hit`, `model_invoked`, `credits_reserved`, `credits_settled`, `credits_refunded`, `report_emitted`. Added for SF6, 7: `stage_blocked`,
`stage_attempt_failed`, `stage_preempted`, `stage_cancelling`, `stage_cancelled`, `run_cancel_requested`, `run_finished`.

Differences from A10's `prov_event` row, for the integration step (all UNVERIFIED as decisions): no `stage_run_id` (use `run_id`, `stage` and the attempt fields
in `detail`), no `entity` column (the output is in `generated` and `output_hash`), no `code_version` column (the runner puts the stage version and container
digest in `agent`), `at` is supplied instead of defaulting to `now()`, and the table's `UPDATE` and `DELETE` rules are replaced by the hash chain. This package
writes a file; the Postgres store of A10 section 3.3 is not built here.

## What the hash chain does and does not detect

`hash` is the SHA-256 of the event without its `hash` field, rendered as canonical JSON. `prev_hash` is the previous event's `hash`; the first event links to
`GENESIS_HASH` (64 zeros). `verify_chain` re-derives every hash and link. The codes in the third column come from the tamper tests.

| What was done to the file | Detected by the chain alone | Codes |
|---|---|---|
| A field of an event edited | Yes | `HASH_MISMATCH` |
| An event edited and its own hash recomputed (not the last event) | Yes, at the next event | `PREV_HASH_MISMATCH` |
| An event deleted from the middle, inserted, duplicated or two events swapped | Yes | `PREV_HASH_MISMATCH`, `BAD_SEQ` |
| A blank line, a line that is not JSON, a JSON line that is not an object, an unknown or missing field, an unknown kind | Yes | `BLANK_LINE`, `MALFORMED_LINE`, `NOT_AN_OBJECT`, `UNKNOWN_FIELD`, `MISSING_FIELD`, `UNKNOWN_KIND` |
| A line that is valid but not written in canonical form (reordered keys, extra spaces) | Yes | `NON_CANONICAL_LINE` |
| A malformed hash or `prev_hash`, a `seq` that is not the next integer | Yes | `BAD_HASH_FORMAT`, `BAD_SEQ` |
| The last event edited and re-hashed, events cut from the tail, or the whole file re-chained by someone who recomputes every hash | No: pass an `Anchor` | `ANCHOR_MISMATCH` |
| Windows line endings (`\r\n`) | Tolerated: only content and links are checked | none |
| A false event appended by a legitimate writer, or events never written | No: the chain proves integrity, not truth | none |

`ProvenanceLog.anchor()` returns `Anchor(count, head_hash)`. Publish it where the writer cannot edit it (A10 section 3.3 makes the log the system of record;
ENG01 section 10 lists a daily public anchor) and pass it back to `verify_chain(..., anchor=...)` or `load_verified(..., anchor=...)`. Nothing here signs or
timestamps an anchor, locks the file against two writers, or calls `fsync`.

## The run crate

`build_run_crate(record, events=None, ro_crate_version="1.3", profile_version="0.6")` returns `(crate, sidecar)` as plain dictionaries; nothing is written and
the record is not changed. `write_run_crate(directory, record, ...)` writes `ro-crate-metadata.json` and `udp-run-sidecar.json` with `dump_json` (sorted keys,
two-space indent, UTF-8, final newline), byte-identical for identical input. The record is the dictionary form of the `genoarch_dag` run record (see the mapping
section). The crate is hand-built JSON-LD; no `rocrate` library is used.

| Entity (`@id`) | Type | What it holds |
|---|---|---|
| `ro-crate-metadata.json` | `CreativeWork` | `about ./`, `conformsTo` the chosen RO-Crate version. |
| `./` | `Dataset` | Run name, description with the research-use-only notice and the label, `datePublished`, `conformsTo` the Provenance Run Crate profile and `#udp-run-profile`, `hasPart` (the sidecar and the pins), `mentions` (the actions), run id, status, as-of date, hash scheme, profile hash, and the event range and chain head when events are given. |
| profile entities | `CreativeWork` | The Provenance Run Crate profile (`https://w3id.org/ro/wfrun/provenance/<version>`) and the placeholder `#udp-run-profile`. |
| `udp-run-sidecar.json` | `File` | The sidecar, with its SHA-256. |
| `#udp-platform`, `#stage-<name>` | `SoftwareApplication` | The engine, and one entry per stage of the record, whether or not it produced an output. |
| `#act-<name>` | `CreateAction` | One per SUCCEEDED stage: `instrument`, `startTime`, `endTime`, `object` (the pins and upstream outputs it used), `result`, tries, determinism class, seed, event range. |
| `#output-<name>` | `Dataset` | The stage output's SHA-256 only (no content). |
| pin URL | `Dataset` (web-based) | `sdDatePublished` (the retrieval date), SHA-256, licence class, as-of status, pin kind, whether the artifact was kept. |

Rules the exporter enforces and the validator checks: no `contentUrl` is ever written, so classes C, D and U (and every other class) export id, hash and URL only;
input hashes, `case_ref` and `governance_id` never leave (SF5 manifest item M14; `local_inputs_manifest` returns the hashes for local storage); every export
carries the research-use-only notice; a stage that did not produce an output (abstained, denied, failed, skipped, blocked, cancelled) is not an action and is listed
under `absent` in the sidecar with its abstention, denial, failure or skip; a pin that cannot be described fully (refused as-of mode, no absolute URL, no SHA-256, no
retrieval date, or a URL that an earlier pin already used) is not exported and is listed under `withheld_pins` with a reason. The sidecar also carries the ledger
totals and `execution_manifest`: the items of F5's 14-item manifest that F6 can fill (M01, M02 partly, M05 partly, M06, M09, M11, M13); the items owned elsewhere
are named, and M14 never appears.

## The validator

`validate_run_crate(crate, sidecar=None, *, sidecar_bytes=None)` and `validate_crate_dir(directory)` return a list of `Issue(code, path, message)`; the list is
empty when every rule holds. They never raise on malformed input. This is a check of this package's own export rules, modelled on `check_crate` in
`SF5_examples/sf5_asof_reference.py`; it is not the official RO-Crate validator. Each code has a negative test, and a test fails if the table and the source differ.

| Code | Rule that was broken |
|---|---|
| `NOT_AN_OBJECT` | The crate is not a JSON object. |
| `NESTING_TOO_DEEP` | The crate or sidecar is nested deeper than 64 levels (not checked further). |
| `CONTEXT_UNKNOWN` | `@context` is not one of the supported RO-Crate contexts. |
| `GRAPH_INVALID` | `@graph` is not a list of objects. |
| `ENTITY_NO_ID` | An entity has no `@id`. |
| `DUPLICATE_ID` | Two entities share an `@id`. |
| `DESCRIPTOR_MISSING` | The metadata descriptor entity is missing. |
| `DESCRIPTOR_ABOUT` | The descriptor is not about `./`. |
| `DESCRIPTOR_CONFORMSTO` | The descriptor does not conform to the RO-Crate version of `@context`. |
| `ROOT_MISSING` | The root `./` is missing or is not a Dataset. |
| `ROOT_PROFILE` | The root does not conform to a Provenance Run Crate profile. |
| `ROOT_UDP_PROFILE` | The root does not conform to `#udp-run-profile`. |
| `ROOT_FIELD_MISSING` | The root lacks `name`, `description` or `datePublished`. |
| `NOTICE_MISSING` | The root description lacks the research-use-only notice. |
| `ROOT_DATE_INVALID` | `datePublished` is not a calendar date `YYYY-MM-DD`. |
| `PROV_RANGE_INVALID` | `prov_event_seq_first` and `_last` are not both present integers with 1 <= first <= last. |
| `DANGLING_REF` | A reference points at an entity that is not in the crate. |
| `ACTION_FIELD_MISSING` | A `CreateAction` lacks `instrument`, `startTime`, `endTime` or `result`. |
| `ACTION_INSTRUMENT_TYPE` | An action's instrument is not a `SoftwareApplication`. |
| `ACTION_TIME_INVALID` | An action time is not a real UTC time. |
| `ACTION_TIME_ORDER` | An action ends before it starts. |
| `OUTPUT_HASH_MISSING` | An output has no SHA-256. |
| `HASH_FORMAT` | A SHA-256 is not 64 lower-case hex characters. |
| `PIN_FIELD_MISSING` | A web-based Dataset lacks its retrieval date or its SHA-256. |
| `PIN_DATE_INVALID` | `sdDatePublished` is not a calendar date. |
| `PIN_CONTENT_EXPORTED` | A class C, D or U resource carries `contentUrl`. |
| `SIDECAR_MISSING` | The sidecar is not listed as a File, or is listed without a SHA-256. |
| `SIDECAR_INVALID` | The sidecar is not an object, or its `absent` or `stages` entry is not a list. |
| `SIDECAR_HASH_MISMATCH` | The sidecar does not match the SHA-256 the crate records for it. |
| `SIDECAR_NOTICE_MISSING` | The sidecar lacks the notice. |
| `ABSENT_AS_ACTION` | A stage that produced no output appears as an action. |
| `ACTION_MISSING` | A stage that produced an output has no action. |
| `RUN_ID_MISMATCH` | The crate and the sidecar name different runs. |
| `INPUT_HASH_EXPORTED` | An input-hash key or property appears in the crate or sidecar. |
| `SENSITIVE_STRING` | A string looks like an email address or a well-known credential. |
| `FILE_UNREADABLE` | `validate_crate_dir` could not read or parse a file. |

## Public API

Everything below is importable from `genoarch_prov`; a test checks that this table and `__all__` list the same names.

| Name | Purpose |
|---|---|
| `ProvenanceLog` | Append-only chained log: `append`, `events`, `anchor`, `count`, `head_hash`. |
| `verify_chain`, `verify_events`, `load_verified`, `read_events` | Verify a file, lines or parsed events; return events only after verification; parse without verifying. |
| `Anchor`, `ChainReport`, `ChainProblem` | External anchor (count and head); the verification result and its findings. |
| `event_hash`, `GENESIS_HASH`, `EVENT_FIELDS` | Hash of an event body; the first `prev_hash`; the field order. |
| `EVENT_KINDS`, `A10_EVENT_KINDS`, `SF6_EVENT_KINDS` | The 21 kinds, and the two lists they come from. |
| `EventRejected`, `ChainCorruptError`, `CrateError`, `ProvError` | Errors: a refused event, a corrupt log, a record that cannot be exported, the base class. |
| `build_run_crate`, `build_sidecar`, `write_run_crate`, `dump_json` | Build the crate and sidecar, write both files, the serialisation of both. |
| `execution_manifest`, `local_inputs_manifest` | F5 manifest items F6 can fill; item M14, for local storage only. |
| `CONTEXTS`, `NOTICE`, `SIDECAR_NAME` | Supported RO-Crate context URLs by version; the notice text; the sidecar file name. |
| `validate_run_crate`, `validate_crate_dir`, `Issue` | Validator and its finding type. |
| `canonical_json`, `canonical_float`, `sha256_hex`, `hmac_sha256_hex`, `is_hex64` | Canonical JSON text, one float, digests, the hex check (see the next section). |
| `parse_utc_timestamp`, `is_iso_date`, `exceeds_depth`, `MAX_DEPTH` | Real-calendar time and date checks; the nesting probe and its limit. |
| `sensitive_paths`, `looks_sensitive`, `redact`, `WITHHELD` | The email and credential shape check, and the redaction used for every message. |
| `__version__` | Package version. |

## Canonical JSON

The rule is the one `genoarch_dag.hashing` keeps and `genoarch_schema.canonical` (IMP01) documents: object keys sorted by UTF-16 code units, an integral float
written like the integer of the same value, floats by the ECMAScript Number-to-String rule, NaN and infinities refused, a lone surrogate refused, nesting deeper than 64
refused, `hmac_sha256_hex(obj, key)` with the object first. Tests compare this copy with the dag copy, and with the schema package when it can be imported
(22,028 floats and 8 objects showed no difference when IMP01's module was read at its commit 9aa7c54). After integration, replace this copy with the schema package's.

## Mapping to `genoarch_schema` (IMP01)

IMP01's schema (read at commit 9aa7c54; its `canonical`, `stage`, `runs` and `governance` modules did not change through 35c075f) has no provenance event type and no
run-crate type, so nothing there replaces this package. The input of the exporter is the dictionary form of the `genoarch_dag` run record; its mapping to
`genoarch_schema.runs.RunRecord` and `StageRun` (one row per attempt there, one entry with an attempts list here) is in the `genoarch_dag` README, and an adapter
is an integration step. IMP01's `PinRef` has no URL, as-of mode or licence class, but the crate needs an absolute URL and the retrieval date per pin: those fields
must come from the pin store when the adapter is written.

## Decisions and open points (UNVERIFIED unless a plan file is cited)

- Provenance Run Crate profile `0.6` and its URL are what SF5 section 4.5 read; whether that version is current, and what the profile requires beyond these
  entities, was not checked. The RO-Crate 1.2 and 1.1 context URLs follow the 1.3 pattern and were not fetched; 1.3 is SF4's recommended default (D-SF4-4).
- The official RO-Crate validator was not run. `#udp-run-profile` and the sidecar format name are placeholders for the owner to confirm.
- The `replay_mode` labels `recompute_within_tolerance` and `stored_output` in the sidecar are this package's own; SF5's example shows only `recompute`.
- The crate has no `license` property: which licence a run crate carries is an owner decision.
- The PROV-O mapping of SF4 task 12 is not built; the actions use the schema.org terms of the Provenance Run Crate profile only.
- Abstention, denial and failure objects are copied verbatim from the run record into the sidecar. The validator scans for email and credential shapes only, so
  the stage that writes an abstention detail must keep case-identifying text out of it.
- Times are checked for shape and for being a real calendar time; leap seconds (`:60`) are refused. Python 3.10 was not available here: the syntax of every file
  was checked for 3.10 with `ast.parse(feature_version=(3, 10))`. The tests ran on 3.13, and on 3.11.18 and 3.12.3 without the Hypothesis tests (the Hypothesis
  used for the run could not be imported there). Python 3.10 at runtime and other point releases are UNVERIFIED.

## What this does not do

- It does not write to Postgres, sign or timestamp anything, publish an anchor, lock a file against a second writer, call `fsync` or survive a crash mid-write.
- It does not prove that an event is true, only that the log has not changed since the anchor.
- It does not de-identify anything; the sensitive-string check is a backstop for emails and a few credential shapes.
- It does not export file content, case data or input hashes.
- It does not run the official RO-Crate validator and does not emit PROV-O triples.
- It does not use the network, the wall clock or random numbers.
