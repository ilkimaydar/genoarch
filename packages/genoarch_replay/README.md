# genoarch_replay

Cohort batch runs (F6b), third-party run verification, replay and diff (F6c) and group usage rollup (F2a): the offline, deterministic part of the SX2 specification
(`SX2 - Run, usage and local-profile additions F6b F6c F6d F2a`, tasks SX2-01 to SX2-12 and SX2-19 to SX2-21). Status: draft, built by IMP33. Research use only:
nothing here diagnoses, recommends a treatment or a dose, or says a result is valid; a module that has to decide returns a refusal with its reason.

Every example, fixture and number in this package is **SYNTHETIC**: invented cases, labels, keys and credit counts, no real person or data. F6d (the local profile)
belongs to another build (IMP32) and is not here.

It imports its siblings and copies none of them: `genoarch_schema` (canonical JSON, HMAC), `genoarch_dag` (run records, the replay checker, seeds, idempotency keys,
the gate decision type), `genoarch_gov` (per-case gate, on request), `genoarch_privacy` (display-name check, on request), and for the examples `genoarch_connectors`
(an injected transport and its replay fixtures). Importing the library opens no connection, reads no clock and uses no random number.

## What it does

| piece | what it gives |
| --- | --- |
| F6b admission | `admit` previews and admits a manifest in one side-effect-free call: shape, stage rule, tier size, per-case governance gate, credits, monthly cap. A refusal says what was not done ("Nothing was started and nothing was charged.") and writes one audit event. |
| F6b run | `CohortQueue` and `drive`: child runs with their own run ids, a hold per child run, one settle per stage, leases, a dead worker's stage returning with the same attempt group and seed, cancel, a kill switch, resume after a top-up. `check_cohort_invariants` states the six properties AT-1 checks. |
| F6b table | `cohort_rows_csv`: the SB13 `cohort_rows` table, keyed one-way case references, no variant or score column. |
| F6c seal and verify | `seal_record` stamps a hash per stage and a record hash; `verify_record` recomputes them with no case, checks that each container is a `sha256:` pin, resolves pins, asks the register. Verdicts: `consistent_issued`, `consistent_not_issued`, `inconsistent`, and `consistent_issuer_not_checked` when the register could not be asked. None says "valid". |
| F6c register | `SealRegister`: issued record hashes with their day, operator advisories (token, status, date), a lookup limit per account, a hash-chain head. |
| F6c replay | `ReplayGate`: refuses a case-derived run unless a substitute input is given, counts a reviewer's daily replays, lets an F5 refusal pass through unchanged, classifies each stage by its determinism class through `genoarch_dag.replay`, and ends every report with "Reproduced is not valid: ...". |
| F6c diff | `build_diff`: SL08 `item_key` and `item_hash`, changes sorted, inputs first, one hash over the whole report, order independent. |
| F2a usage | `usage_report` (rollup by month, workspace, label and stage; admins only), `recharge_csv` (six columns, counts and credits only; withheld when the total differs from the ledger), `plan_preview` (low, likely and high per label). |

## Run it

From the repository root, with the sibling packages on the path (the tests do this in `conftest.py`):

```
python -m pytest -q packages/genoarch_replay
PYTHONPATH=packages/genoarch_schema:packages/genoarch_dag:packages/genoarch_connectors:packages/genoarch_privacy:packages/genoarch_replay \
  python -m genoarch_replay.worked_example packages/genoarch_replay/examples/worked_example_input.synthetic.json
```

## Worked example

Input: `examples/worked_example_input.synthetic.json` (first key `header`: "SYNTHETIC, not a real person"). Golden output: `tests/golden/worked_example.golden.json`,
compared byte for byte by `tests/test_worked_example.py`. The run prints a JSON summary of four things:

1. **Admission.** A 50-case, eight-stage manifest (59 credits a case, ceiling 3,000) on a Lab plan with 20,000 credits: `ALLOW`, need 2,950, nothing created. A
   400-case manifest needs 23,600 and is refused: "This cohort will not start: about 24,000 credits needed, 20,000 available. Nothing was started and nothing was
   charged." with no hold placed.
2. **The cohort run.** One worker is killed while it holds case 20's `expression_evidence` stage. At that moment 19 children are complete, 1 running, 30 queued. The
   lease expires, a replacement worker takes the same stage with the same seed (attempt 2), and the cohort ends COMPLETE with 2,923 credits settled of 2,950 held
   (three abstentions used 6 of 10 credits on one stage, one stage was skipped), no stage run or settled twice. The event stream and the ledger rows equal the SX2
   reference model's, case by case (`tests/test_reference_equivalence.py`).
3. **Usage.** The settled stages become usage events for one workspace; the rollup totals 2,923, equal to the ledger, and the recharge CSV has the six columns. A
   caller who is not an admin is refused.
4. **A sealed run.** A five-stage synthetic run is sealed and registered: `consistent_issued` (with a flag that one pin cannot be resolved). One stage output altered:
   `inconsistent`, flagged at that stage. A copy with every hash recomputed: `consistent_not_issued`. Replay on synthetic input: the exact stages are identical, the
   float stage is within its declared bound (about 2.5e-15 against 1e-12), the stored-output stage is re-read and the transport is never called (0 service calls), and
   the stage on a retired pin cannot replay. A case-derived record is refused with the stated message and uses none of the day's replays. The diff of two as-of
   dates shows 2 added, 1 removed, 1 changed, 8 unchanged.

## Public API

Everything below is importable from `genoarch_replay` (`__all__`). Helpers for tests and examples live in `genoarch_replay.synthetic` and are not exported.

| group | names |
| --- | --- |
| constants | `__version__`, `ALG`, `CANON_LABEL`, `FOOTER`, `EIGHT_STAGES`, `SYNTHETIC_CATALOGUE`, `AUDIT_ACTIONS`, `STATUS`, `ALL_DECISIONS` |
| canonical form | `canonical_json`, `digest`, `keyed_case_ref`, `is_case_ref` |
| manifest and admission | `CohortManifest`, `make_manifest`, `parse_manifest`, `ManifestInvalid`, `AdmissionContext`, `Admission`, `CohortPreview`, `PreviewModel`, `admit`, `gov_case_gate`, `SubmissionStore`, `cohort_id_of` |
| catalogue | `StageCatalogue`, `StageInfo`, `UnknownStage` |
| credit book | `CohortLedger`, `SL06LedgerRow`, `InsufficientCredits` |
| queue | `CohortQueue`, `Claim`, `StageOutcome`, `drive`, `QueueError`, `StaleClaim` |
| cohort views | `Cohort`, `cohort_of`, `progress`, `ledger_view`, `check_cohort_invariants`, `SB13CohortRow`, `cohort_rows_csv`, `lint_columns`, `CohortTableRefused` |
| seal and verify | `seal_record`, `read_seal`, `compute_stage_hash`, `compute_record_hash`, `RunSeal`, `SealError`, `verify_record`, `VerificationReport`, `PinStatus`, `record_pin_resolver` |
| register | `SealRegister`, `RegisterEntry`, `Advisory`, `RegisterUnreachable`, `LookupLimitReached` |
| replay | `ReplayGate`, `ReplayRequest`, `ReplayResult`, `ReplayQuota`, `PolicyResolution`, `ReplayRequestError` |
| diff | `build_diff`, `DiffReport`, `diff_items`, `diff_inputs`, `item_key`, `item_hash`, `inputs_of`, `pins_of`, `ItemInvalid` |
| usage | `usage_report`, `UsageReport`, `UsageRollup`, `UsageEvent`, `Caller`, `LabelList`, `recharge_csv`, `CsvWithheld`, `plan_preview`, `LabPlanPreview`, `basic_name_check`, `privacy_name_check` |
| audit and messages | `AuditEvent`, `make_event`, `check_event`, `AuditRejected`, `render`, `lint_message` |
| owner decisions | `OwnerDecision`, `decision_table` |

## Integration shims

Some of these neighbours now have a package under `packages/` (`genoarch_review` for SL08, `genoarch_translation_ext` for SB13 and `genoarch_runpolicy` for F6a), but this package imports none of those three, so a small local model still stands in for each neighbour below. Each is marked `integration shim` in its module.

| shim | stands in for | where | note |
| --- | --- | --- | --- |
| `SL06LedgerRow`, `CohortLedger` | SL06 `ledger_entry` (hold, settle, release, idempotency) | `ledger.py` | amounts: hold and settle negative, release positive; digest column named `idem_digest` |
| `UsageEvent` | SL06 `usage_event` plus `workspace_id`, `client_label_id`, `cohort_id` | `usage.py` | no price table: credits come from the settle, so a price change never rewrites a month |
| `SB13CohortRow` | SB13 section 4.7 `cohort_rows` | `cohort_view.py` | six column names from the SX2 fixture; UNVERIFIED against SB13's own dictionary |
| `item_key`, `item_hash` | SL08 section 4 identity of an evidence item | `diff.py` | byte-equal to the reference model on its planted items |
| `StageCatalogue`, `SYNTHETIC_CATALOGUE` | A10 stage registry (names, holds, S11 to S13 rules) | `catalogue.py` | every name and credit number is a stand-in; S12 and S13 names UNVERIFIED |
| `StageExecutor` (protocol) | one child run of `genoarch_dag.Runner` | `queue.py` | the queue is driven by an injected executor and is not wired to the Runner |
| `PolicyResolver`, `Rerun` (protocols) | F5 `AsOfResolution` and a re-execution under another as-of date | `replay.py` | injected; the F5 pin store is not wired in |
| `SealRegister` | the platform's seal register and SF2's daily anchor | `register.py` | in memory; how SF2 anchors is UNVERIFIED |

## Spec conflicts

| where | one wording | the other wording | what this package does |
| --- | --- | --- | --- |
| SX2 section 2 `VerificationReport` and section 7 | three verdicts: `consistent_issued`, `consistent_not_issued`, `inconsistent` | "register unreachable: verdict says issuer not checked" | a fourth token `consistent_issuer_not_checked` (UNVERIFIED) |
| SX2 section 4 F6c step 1 and `sx2_checks.py` | `record_hash` over request, stage hashes, pins and environment | the reference model also covers run id and status | follows the reference model |
| SX2 `messages.synthetic.json` and `genoarch_resources` `OfflineMissError` | REPLAY_IMPOSSIBLE: "This stored run cannot be re-run exactly. ..." | "REPLAY_IMPOSSIBLE: no verified copy of ... is held and the cache is offline ..." | an F5 refusal raised by a resolver passes through with its own text; a retired-pin stage uses the fixture's sentence |
| SX2 reference model and `genoarch_schema.canonical` | keyed case reference = HMAC of the raw case id, 12 hex after `case_` | `hmac_sha256_hex` over the canonical JSON of the id | the schema function; same form, different values (so reference refs are compared by position) |
| SX2 section 2 `DiffReport` and check C15 | input kinds `case_hash\|policy_hash\|pin` | "(pins, case hash, policy hash)" | pins first, then case hash, then policy hash |
| `sx2_checks.py` and this package | `diff_hash` over changes and unchanged count | (this package also hashes the inputs) | inputs inside the hash, so two diffs with other pins differ |
| SX2 section 1 and section 2 | a 400-case, eight-stage cohort priced at 59 credits a case | S11 stages are batchable only after SG-4 | admission needs `AdmissionContext(sg4_passed=True)` for the eight-stage cohort |
| SX2 section 4 F6c step 3 and `genoarch_dag.replay` | six outcome names (identical ... not_comparable_input_differs) | `genoarch_dag` verdict `not_replayed` | mapped to `cannot_replay` (UNVERIFIED) |
| SX2 section 2 `RunRecord` and `genoarch_dag.RunRecord` | SX2 lists `settings_tried` | the dag record has no such field | not stamped (SX2-06 is partial) |
| SX2 section 4 F2a and `genoarch_privacy` | display names pass F3 `assess` | `assess` needs a full request | `privacy_name_check` calls the detector layer under `assess`; strict (an unknown word is refused) |
| SX2 section 3 (lookup limit) | 60 lookups an hour | no code or text for a refused lookup | `LookupLimitReached`, no invented text |

## Owner decisions

The owner has not decided any of these. The spec's recommended option is built as a named constant in `decisions.py` with the status
`RECOMMENDED_DEFAULT_OWNER_HAS_NOT_DECIDED`, and each is a parameter a caller can change.

| id | topic | recommended | built as |
| --- | --- | --- | --- |
| SX2-D1 | R1 slices | b (seal and advisory lookup) | seal, register, verifier |
| SX2-D2 | cohort size | b (`cohort_max_cases` per tier: free 0, researcher 50, lab 500; the spec's picks) | `TIER_CASE_LIMITS`, `AdmissionContext.tier_limits` |
| SX2-D3 | holds | b (per child run) | `CohortLedger`, `CohortQueue` |
| SX2-D4 | reviewer replay | b (own account, public or synthetic input, five a day) | `ReplayQuota` |
| SX2-D6 | per-member rows | a (admins only) | no member row exists |

## UNVERIFIED

The number of lookups per hour, tier limits, five replays a day and 32 labels are the spec's own picks. The 12 audit detail keys come from the SX2 fixture, not from
the owner's registry. The `consistent_issuer_not_checked` token, the `requeue_denied` reason, the mapping of `not_replayed`, the advisory status vocabulary, the
SB13 column names, the A10 and S13 stage names and how SF2 anchors the register head were not checked against their owners. The 24-hour idempotency window is not
modelled. Docker, HF Jobs and RO-Crate terms were not read.

## What this does not do

No HTTP route, database, row-level security policy, browser or SDK verifier, RO-Crate reader or writer, reproduction crate, reviewer grants or donation hook (SX2-11),
credit charging for a replay, shared limiter (F6-04), per-stage quota denial, live scheduler or worker pool, or wiring to `genoarch_dag.Runner`. It makes no
statement about whether a result is right: a verdict says the record matches its own hashes, and a replay match says the run can be repeated.
