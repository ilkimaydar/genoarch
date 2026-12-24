# genoarch_dag

Stage registry, planner and in-process runner for the Undiagnosed Disease Platform. Status: draft, version 0.1.0 (task IMP02).
Research use only. Not a clinical tool. Standard library only (Python 3.10 or newer). Every example here and in the tests is SYNTHETIC:
invented stages, invented resources, invented case, no real patient or person data, no network.

It implements the stage state machine and run rules of SF6 (sections 2, 4.1, 4.5, 5, 6), the stage and attempt rules of A10 (sections 2.3, 2.4, 3.3, 7.1),
the abstention-as-terminal idea of V03 and NOV01, and `replay(run_record, knowledge_asof)`. The sibling package `genoarch_prov` writes the
hash-chained provenance log and the Provenance Run Crate export; this package only emits events to a sink you pass in.

## Run it

From the repository root, with Python 3.10 or newer (the tests also use `pytest`; `hypothesis` is optional and adds property tests):

```
python -m pytest packages/genoarch_dag packages/genoarch_prov -q -p no:cacheprovider
```

The worked example (six synthetic stages, one run, three replays, the provenance log and the run crate; prints PASS or FAIL per check, exit status 1 on any FAIL):

```
PYTHONPATH=packages/genoarch_dag:packages/genoarch_prov python3 -m genoarch_dag.worked_example --out /tmp/udp_worked_example
```

Without `packages/genoarch_prov` on the path the example still runs and skips the log and the crate. It writes `run_record.json`,
`replay_report.json`, `replay_report_reordered.json`, `replay_report_seed_changed.json`, `provenance.jsonl`, `ro-crate-metadata.json` and
`udp-run-sidecar.json` into `--out`. Byte-stable copies (fixed environment values) are in `tests/golden/`.

What the example shows (SF6 section 2 shape): the run ends PARTIAL. Four stages SUCCEEDED, one of them only after an infrastructure failure that was refunded and
retried in the same attempt group with the same seed. One stage ABSTAINED (`no_evidence_found`). One stage was DENIED (`insufficient_credits`) before anything was
sent. Replay then shows the exact stages hash-identical, a float-order difference caught as a tolerance verdict, a stored-output stage re-read and labelled, and a
seed changed by one caught.

## The stage state machine

The table is generated from `genoarch_dag.enums` by `transitions_markdown()`; a test fails if this copy drifts. Terminal statuses move nowhere.

<!-- state-table:start -->
| Status | Meaning | Charge | May move to |
|---|---|---|---|
| PENDING | admitted; inputs not yet evaluated | nothing reserved | READY, ABSTAINED, SKIPPED, BLOCKED, CANCELLED |
| READY | inputs satisfied; waiting for dispatch, or for a retry after backoff | hold released between attempts | RUNNING, SUCCEEDED, DENIED, CANCELLED |
| RUNNING | attempt in progress; a lease is held until timeout plus 60 s | hold reserved | READY, CANCELLING, SUCCEEDED, ABSTAINED, FAILED |
| CANCELLING | cancel requested while an attempt was in progress | measured use so far | SUCCEEDED, ABSTAINED, CANCELLED |
| SUCCEEDED | output written and hashed | measured use settled | (terminal) |
| ABSTAINED | ran and found nothing it can support, or an upstream stage abstained (terminal success) | work done settled; propagated: 0 | (terminal) |
| SKIPPED | input unavailable, branch not taken, or upstream skipped or cancelled | 0 | (terminal) |
| FAILED | attempts exhausted or failure not retryable | refunded in full | (terminal) |
| BLOCKED | a required upstream is FAILED, DENIED or BLOCKED | 0 | (terminal) |
| DENIED | policy, pin or credit ceiling refused before work | 0; nothing was sent | (terminal) |
| CANCELLED | cancel took effect; finished stages are kept | measured use so far | (terminal) |
<!-- state-table:end -->

READY to SUCCEEDED is a result served from the cache. RUNNING back to READY is a retry after backoff or a requeue after preemption. CANCELLING to SUCCEEDED is a cancel
that raced a stage which still completed: the result is kept.

Run statuses (a returned record is never RUNNING):

| Run status | Rule (this package's pick, UNVERIFIED: SF6 lists the five names but not the thresholds) |
|---|---|
| COMPLETE | every stage ended as intended: SUCCEEDED, ABSTAINED, or skipped because a branch was not taken |
| PARTIAL | at least one stage SUCCEEDED or ABSTAINED and another ended FAILED, DENIED, BLOCKED or SKIPPED for a missing input |
| FAILED | no stage SUCCEEDED or ABSTAINED |
| CANCELLED | a cancel took effect (a stage was CANCELLED, or skipped because an upstream was cancelled) |

## How a run behaves

Planner (`plan`). Dependency edges come from the artifact names a stage `requires` and `produces`, so the graph cannot drift from the code. Order is deterministic
(Kahn's algorithm, ties broken by name). A cycle raises `CycleError` naming it, for example `a -> b -> a`, where an arrow reads "requires something produced by".
A stage whose input is neither supplied by the case nor produced by any stage is skipped with the reason and so is everything downstream of it (a partial plan);
`allow_partial=False` raises instead. Two stages that produce the same artifact are refused.

Runner (`Runner.run`). Stages run one at a time in plan order. Before a stage starts, in this order: a cancel; an abstaining upstream (the stage becomes ABSTAINED
with reason `upstream_abstained`, `origin_stage`, `origin_reason` and `via`, and nothing runs or is charged); a failed, denied or blocked upstream (BLOCKED, with
`blocked_by`); a skipped upstream (SKIPPED); a required value that is `None` (SKIPPED, `branch_not_taken`). Then, for a dated run, every resource the stage declares
needs a pin that is not refused (otherwise DENIED `ASOF_NO_SNAPSHOT`); then the governance gate (a denial carries its `GOV_*` code; a gate that raises or answers
badly denies with `GOV_GATE_ERROR`); then the result cache; then the attempts.

| Failure | Refunded | Retried | Wait | When it ends the stage |
|---|---|---|---|---|
| `infrastructure` (`InfrastructureError`, or a result that arrives after the lease of timeout plus 60 s) | in full | yes, same attempt group and seed, up to `max_attempts` (default 3) | `min(2**n * 5, 300) * jitter(0.5, 1.5)` seconds; a `Retry-After` replaces it (clamped to 3600) | FAILED, `retryable` true |
| `preempted` (`PreemptedError`) | in full | requeued in the same group without using an attempt, up to 3 times | none | the fourth: FAILED `preempted_limit`, `retryable` false |
| `timeout` (`StageTimeoutError`, or running longer than `timeout_s`) | in full | only if the stage is declared `idempotent` | as above | FAILED |
| `stage_error` (any other exception, or an unusable return value) | in full | only if the stage is declared `idempotent` | as above | FAILED |

Credits are integers. Each try reserves the stage's `estimated_credits` against the run ceiling; a reservation that would pass the ceiling is DENIED
`insufficient_credits` before anything runs. A success or abstention settles the measured use (never more than the hold); every failed try, denial and platform-side
stop charges nothing. Time and waiting come only from the injected clock and sleeper. Cancel is polled between stages and tries; a stage may also raise
`StageCancelled` or check `ctx.cancel_requested()`. Events go to the sink you pass (`genoarch_prov.ProvenanceLog.append` fits it); a sink that raises stops the
run, so nothing happens unlogged. Events carry codes, hashes and counts, never case identifiers, exception messages or case content.

## Determinism classes and replay

A stage declares `exact`, `tolerance` (with `{"rel": ..., "abs": ...}`) or `replay_stored_output`. `replay(run_record, knowledge_asof, registry=..., blobs=...,
case_inputs=...)` replays a stored record on its own pins and date; another date is a new run (a different date raises `ReplayError`). Case content is never stored, so
it must be supplied again and is checked against its recorded digest.

| Verdict | Meaning |
|---|---|
| identical | the stage was executed again on the stored inputs and recorded seed and the output hash is identical |
| within_tolerance | the hash differs but every number is inside the declared bound; integers, strings and structure still match exactly |
| stored_output_reread | not executed: the stored output was re-read and its hash checked, and the verdict says so |
| mismatch | the output differs, or the record was changed (seed, inputs, parameters, determinism class, container), or the stored output is corrupt |
| replay_impossible | a stage version changed, a pin or stored artifact is missing or was not retained, or a case input was not supplied again |
| not_replayed | the stage produced no output (failed, denied, skipped, blocked, cancelled, or a propagated abstention) |

## Hashing, seeds and keys

Canonical JSON is the rule that `genoarch_schema.canonical` documents (keys sorted by UTF-16 code units, ECMAScript number text, so `1.0` and `1` hash alike); a test
compares the outputs when that package can be imported. An integral float therefore reaches the next stage as an `int`. Digests of case content may be keyed
(`KeyedHasher`, HMAC-SHA-256, key of at least 16 bytes that is never stored). Seeds are the first 8 bytes of SHA-256 of root seed, run id, stage and attempt group, so
a retry reuses its seed. The idempotency key is SHA-256 of `stage_run_id|attempt_group`. The result cache key is the hash scheme, stage, stage version, input hash
(artifacts and parameters) and seed.

## Public API

| Name | What it is |
|---|---|
| `stage`, `StageRegistry`, `StageSpec`, `DEFAULT_REGISTRY` | declare stages (`name`, `version`, `requires`, `produces`, `determinism_class`, timeouts, credits, resources, container digest) |
| `plan`, `Plan`, `PlanSkip`, `Edge` | topological order, cycle detection, partial plans with reasons |
| `Runner`, `CancelToken`, `EventSink`, `EMITTED_EVENT_KINDS` | run a request in process; cancel; the event sink contract |
| `RunRequest`, `RunRecord`, `StageRun`, `AttemptRecord`, `StageContext`, `ResourcePin` | the request, the record (`to_dict()` is plain JSON), what a stage function receives |
| `StageResult`, `Abstention`, `Denial`, `Failure`, `Skip` | what a stage returns and how a stage ends |
| `StageFailure`, `InfrastructureError`, `PreemptedError`, `StageTimeoutError`, `StageCancelled` | raised by stage code to classify a failure |
| `GateRequest`, `GateDecision`, `allow_all_gate` | governance gate contract (fail closed); `allow_all_gate` is for tests only |
| `CreditLedger`, `BackoffPolicy`, `FakeClock`, `SystemClock` | credits, backoff, injectable time |
| `MemoryBlobStore`, `DirBlobStore`, `ResultCache`, `CacheEntry`, `cache_key` | content-addressed blobs and the result cache |
| `replay`, `ReplayReport`, `StageReplay`, `Verdict` | the replay checker |
| `canonical_json`, `canonical_float`, `sha256_hex`, `hmac_sha256_hex`, `KeyedHasher`, `PlainHasher`, `derive_seed`, `idempotency_key`, `normalise` | hashing helpers |
| `StageStatus`, `RunStatus`, `FailureClass`, `AbstentionReason`, `DeterminismClass`, `Placement`, `ALLOWED_TRANSITIONS`, `transitions_markdown` | enums and the state table |

## Mapping to `genoarch_schema` (IMP01)

IMP01 writes the canonical schema in parallel; these are local minimal types. Read from IMP01's branch at commit 9aa7c54 on 2026-12-23; it may have moved.

| genoarch_dag | genoarch_schema | What the integration agent must reconcile |
|---|---|---|
| `StageStatus`, `RunStatus`, `Placement`, `FailureClass`, `DeterminismClass` | same names in `runs.py` and `stage.py` | the schema also allows determinism `not_applicable` on a DENIED stage; this package records the declared class |
| `AbstentionReason` | `stage.AbstentionReason` | the schema adds `evidence_conflict` |
| `Abstention` | `stage.Abstention` | the schema has a required `detail`, typed `resolves_with` actions (here: a `next_action` string), `code` and `statistic`; the propagation fields `origin_stage`, `origin_reason`, `via` have no schema field. An abstention's output hash will agree only after both use one shape |
| `StageResult` (what a stage function returns) | `stage.StageResult` (the stored envelope) | the payload digest here is the digest of the outputs mapping, as in the schema |
| `StageRun` (one per stage, with `attempts`) | `runs.StageRun` (one row per attempt) | flatten attempts to rows keyed (stage, attempt_group, attempt); `inputs`, `history`, `skip`, `blocked_by`, `idempotency_key`, `cache_hit` have no schema field |
| `Failure`, `Denial` | `runs.Failure`, `runs.Denial` | extra `code` and `attempts` here; the schema's `resolves_with` is a typed list; this package adds the denial codes `ASOF_NO_SNAPSHOT` and `GOV_GATE_ERROR` |
| `RunRequest` | `runs.RunRequest` | the schema has `byok` and `profile_hash`; this package adds `case_ref`, `root_seed`, profile name and parameters |
| `RunRecord` | `runs.RunRecord` | this package adds `plan`, `ledger`, `hash_scheme`, `engine` and times |
| `ResourcePin` | `stage.PinRef` | `PinRef` has no URL, as-of mode, retrieval date or licence class, which the crate exporter needs (SF5 4.5) |
| gate denial codes (`GOV_*`) | `governance.GovCode` | the gate here accepts any `GOV_[A-Z0-9_]{1,60}`; check membership after integration |
| WES rules in the runner | `runs.map_wes_state` | same rules, including preempted-then-FAILED being not retryable; no test compares the two yet |

## Decisions and open points (UNVERIFIED unless a plan file is cited)

- Per-edge `on_upstream: skip|carry_forward|stop` (V01 F31) is not built: abstention is terminal everywhere (owner decision).
- Run-status thresholds, timeout treated like a stage error for retry, and the cap of 3600 s on `Retry-After` are this package's picks.
- A DENIED stage records its declared determinism class; SF6's sample shows `not_applicable`.
- A replay never calls the gate or the ledger: it is the determinism checker (F6-10), not the replay executor (F6-11).
- Python 3.12 changed `sum()` on floats; the toy stages use explicit loops and `math.fsum`. The package tests ran on 3.13 (all of them) and on 3.11.18 and 3.12.3
  (all except the four Hypothesis tests, because the Hypothesis used for the run could not be imported there, and the IMP01 cross-check, which skips on every
  version while `genoarch_schema` is absent). On all three the worked example's provenance log and replay reports are byte-identical to the goldens; its run record
  differs only in the recorded platform and Python version. Python 3.10 at runtime and other point releases are UNVERIFIED.

## What this does not do

- No scheduler, queue, workers, containers, GPU placement or real WES engine; stages run one at a time, in process. Nextflow is not built.
- No network access of any kind; no real governance gate (F1) and no account ledger (SL06): `allow_all_gate` and the per-run `CreditLedger` are stand-ins.
- No optional inputs, no per-edge abstention policy, no manual retry or new attempt group, no plan preview with credit ranges, no bring-your-own-key handling.
- No persistence of case inputs: blobs hold stage outputs and artifacts only; a replay needs the case inputs again.
- Not a claim that a replay is reproducible across machines: exact stages are checked on this machine's arithmetic and library versions, and `tolerance` is a declared bound, not a proof.
- Not the platform schema (IMP01) and not the official RO-Crate validator or tooling (`genoarch_prov` has its own checker).
