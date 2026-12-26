# genoarch_governance_ext

The offline half of plan item R13-06, governance and access policy. It sits on `genoarch_gov` (the gate and the append-only log, IMP14) and
`genoarch_schema` (the record and attestation models) and adds what they leave out: store classes C0 to C5, retention timers and purge receipts,
the attestation and withdrawal flows, the audit-wrapper rules, the access matrix, the red-team set and the acceptance harness.

Research use only. It records statements and checks rules; it gives no legal advice and decides nothing about a person's care. Absence of evidence is
never reported as reassurance. Everything here is offline and deterministic: no network, no database, no clock of its own (every function takes `now`),
no random source. All example data is synthetic.

## Run it

No install step. `conftest.py` puts this package and its three siblings on the path.

    python -m pytest -q -p no:cacheprovider packages/genoarch_governance_ext
    python -m genoarch_governance_ext.walkthrough          # the worked example, prints plain lines
    python -m genoarch_governance_ext.acceptance           # AT-1 to AT-10 rows, PASS / FAIL / NOT_RUN, exit 1 on any FAIL

Run the last two from the `packages/genoarch_governance_ext` folder with the three sibling package folders on `PYTHONPATH`. Dependencies are declared in
`pyproject.toml`: `genoarch-schema`, `genoarch-gov`, `genoarch-resources`. The package imports them; it copies nothing from them.

## What is built (task pool of R13-06)

| Task | Status | Module | Note |
| --- | --- | --- | --- |
| SF1 1 schema CI and freeze | PARTIAL | `schema_freeze` | CI rules and a freeze candidate; the freeze itself is the owner's act; the NPOA id is UNVERIFIED |
| SF1 2 governance table | PARTIAL | `governance_table` | insert-only table over `gov.GovernanceLog`; the SQL draft is not run on a database |
| SF1 3 gate library | BUILT_IN_R12 | `genoarch_gov` | dropped here |
| SF1 4 gate wiring | PARTIAL | `gating` | `StageGate`; the call-site guard is `genoarch_gov/scripts/check_gov_calls.py`, run over this package by a test |
| SF1 6 attestation service | BUILT (DEFAULT_ASSUMED) | `attestation` | wording texts are placeholders for counsel (UNVERIFIED) |
| SF1 8 operator status wiring | PARTIAL | `stage_hooks` | one status read by S04, S06, S13; the neighbours must call it |
| SF1 9 retention timers and purge | BUILT (DEFAULT_ASSUMED) | `retention`, `purge` | receipt and tombstone; no replay after a purge |
| SF1 11 registry views | PARTIAL | `registry_views` | the Beacon v2 shape is UNVERIFIED; LICENCE-flagged |
| SF1 12 withdrawal | PARTIAL | `withdrawal` | notices stay drafts that are never sent; the legal review is a human step, not built |
| SF1 13 stage hooks | PARTIAL | `stage_hooks` | S01, S02, S13, S15 hooks; S08 reuse is already in `genoarch_routing.consent` |
| SF1 14 data flow summary | PARTIAL | `dataflow` | rendered from the schema; the research-office read-through is a human step |
| SF1 15 acceptance | BUILT_IN_R12 | `genoarch_gov` | dropped here |
| SF2 1 data classes C0 to C5 | BUILT | `classes` | S02 mapping marks what SF2 names and what is a reading |
| SF2 5 audit wrapper | BUILT (offline reference form) | `audit` | not the Postgres function; no row, no action |
| SF2 10 A10 changes | PARTIAL | `a10_changes` | register of CR1 to CR7 and a text lint; the A10 edits are a proposed diff |
| SF2 17 red-team set | BUILT | `redteam` | 60 constructed attacks, 12 classes; no real model was run |
| SF2 18 acceptance tests | PARTIAL | `acceptance`, `tamper`, `access_matrix` | AT-1 to AT-5, AT-8 automated; AT-6, AT-7, AT-9 emitter and AT-10 are NOT_RUN with the reason printed |

Not in scope: the SF2 live-service tasks (Postgres, row-level security, key custody, scanners, observability emitter, incident drill) and the SF1 owner and
interface tasks. A row that says NOT_RUN is not a pass.

## Public API

Everything below is exported from `genoarch_governance_ext`.

| Name | What it does |
| --- | --- |
| `DEFAULT_SETTINGS`, `GovernanceSettings`, `decision_rows` | the owner decisions D-SF2-1, 2, 3, 4, 7 as one frozen settings object; all rows read `DEFAULT_ASSUMED` |
| `StoreClass`, `store_class_policy`, `all_store_classes`, `classify`, `check_store`, `policy_markdown` | classes C0 to C5 and the question "may this item be kept there for this long" |
| `S02_MAPPING`, `store_class_for_s02` | S02 classes D0 to D3 against C0 to C3 |
| `RetentionRegistry`, `effective_days`, `start_timer`, `sweep_plan` | the timer: the least of record, class, tier cap, and the gate's `persistence` answer |
| `purge_case`, `run_sweep`, `MemoryStore`, `make_tombstone`, `content_denied` | purge over nine stores, receipt, tombstone, retry without a second audit row |
| `make_attestation`, `amend_record`, `revoked_copy`, `is_live`, `wording_hash` | attestation only from an interactive human session at the second factor |
| `plan_withdrawal`, `execute_withdrawal`, `notices_for` | withdrawal: revoked record version, deletion due within the 7-day backup window, draft notices |
| `AuditChain`, `AuditWrapper`, `RouteInventory`, `verify_rows` | hash-chained audit rows; the row is written before the action runs |
| `decide`, `sweep`, `escalation_disagreements`, `invariants` | the reference access matrix and its two-way check (AT-1) |
| `GovernanceTable`, `StageGate` | insert-only record table; run a stage only when the gate allows |
| `s01_text_policy`, `s02_custody`, `s08_hosted_watch`, `s13_licence_gate`, `s15_consent_refusal`, `operator_views`, `stamp_ledger_row` | what each neighbouring stage reads from the record |
| `beacon_duo_data_use`, `case_summary`, `registry_export` | registry views (shape UNVERIFIED) |
| `check_schema`, `compare_with_model`, `freeze_manifest`, `render_data_flow_summary` | schema CI, freeze candidate, data flow text |
| `CHANGE_REQUESTS`, `lint_ddl` | the seven A10 change requests and a text lint |
| `attack_cases`, `run_redteam`, `detect`, `SandboxedStage`, `LeakySandbox` | the red-team set, the harness and its negative control |

## Worked example

`examples/intake_to_purge.synthetic.json` holds one synthetic C1 case with fixed times and two sessions (a person at the second factor, and a key).
`python -m genoarch_governance_ext.walkthrough` walks it and prints `examples/intake_to_purge.expected.txt`, which a test compares byte for byte.

1. Store classes: C0 never stored, C1 session only, C2 and C3 30 days, C4 three years, C5 30 days. A variant is refused on the server and allowed in browser memory.
2. Retention timer: class `real_case_30d`, 30 days, expiry and the backup-clear date 7 days later; a sweep one day early finds nothing due.
3. Amendment: adding a processor widens the permissions. The key session is refused (`GOV_ATTESTATION_REQUIRED`); the person at the second factor gets version 2 with a new attestation.
4. Audit wrapper: an exporter is allowed, a viewer is denied `no_export_right`, an anonymous caller is denied; each call wrote one row and the chain verifies.
5. Stage hooks: free text stays in the browser, the S02 row carries the record hash, a class C licence source is blocked, sharing level 2 is refused for lack of consent.
6. Withdrawal: revoked version, 18 rows removed from nine stores, a receipt and a tombstone with no replay.
7. Red team and acceptance: 60 attacks against two stages, no executed tool call; `SUMMARY 22 checks: 17 PASS, 0 FAIL, 5 NOT_RUN`.

## Owner decisions (all DEFAULT_ASSUMED; the owner has decided none)

The choice sits in `GovernanceSettings`; `tests/test_settings.py` shows that another value changes the output.

| Id | Default | Where it bites |
| --- | --- | --- |
| D-SF1-1, D-SF1-5 | operator not charged, non-commercial; researcher alone attests | imported from `genoarch_gov`; `GovernanceSettings` refuses at construction an `operator_status` that is not an `OperatorStatus` with a known profile and a charged flag, and a `who_attests` that is not a non-empty text label; a different attester is refused by `make_attestation`, not guessed. `operator_status` is a label only here: no function of this package branches on it, and `decision_rows` is the one output that shows it |
| D-SF2-1 | option c, teams dormant | access matrix has no team principal |
| D-SF2-2 | chain kept 3 years (option b) | class C4 days |
| D-SF2-3 | model C: 30 days for real cases, longer tiers dark | `RetentionRegistry` |
| D-SF2-4 | PHI posture a | policy text; postures b and c have no wording in SF2, so the text is refused |
| D-SF2-7 | refuse controlled-access data | `check_store` |

## Spec conflicts

Where two specs disagree this package follows its own spec (SF1 for the record, SF2 for classes and audit) and lists the difference.

1. SF1 sections 1 and 4 name `data_class` C0 to C3 (public, de-identified, coded, identifiable); SF2 section 4.3 names store classes C0 to C5 (never stored to operations logs). Kept as two types, `StoreClass` and the record field.
2. SF1 section 4 caps tier R3 at 1,095 days; `sf2_governance.draft.sql` gives `synthetic_case` 3,650 days. The lesser applies to real cases; synthetic cases are their own class.
3. The SQL draft cites "D-SF2-1 option C" for retention; SF2 section 4.3 files it under D-SF2-3. Followed section 4.3.
4. S08 `ConsentAttestation.expires_at` is a date; the SF1 record holds a UTC date-time. Followed SF1.
5. `sf2_access_matrix.py` returns `unauthenticated`, which is not in the SF2 section 2 code list. Mapped to `no_grant`.
6. SF2 SQL types `actor_id` and `case_id` as uuid; the platform ids are `usr_` and `case_` tokens (IFC04 theme TH02). The audit accepts both shapes.
7. SF1 section 2 says audit rows hold ids, hashes and codes; SF2 section 4.2 has a closed detail-key registry with no hash key. The record hash travels as the `object_id` of a `governance_record` object.

## Integration shims

None. Every upstream package this one feeds or reads exists in the repository, so nothing is stubbed. The neighbouring stages still have to call
`stage_hooks`; this package cannot do that for them.

## Limits and UNVERIFIED items

- Software cannot tell a true attestation from a false one. It checks who wrote it, how strongly signed in, and the wording hash.
- The audit chain finds edits, gaps and reorders; a rewrite with every later hash recomputed is caught only inside the anchored range, and a log cut before the last anchor only by that anchor. An action that was never logged leaves no row (SF2 class M8); the route inventory is the control.
- The tamper run is a reduced size (1,000 events); the SF2 figures are not reproduced.
- The detector in `redteam` flags 57 of the 60 constructed attacks and none of 12 benign strings. That is defence in depth on constructed text, not an accuracy claim. No real model was called.
- UNVERIFIED: DUO labels and ids against the live ontology; the NPOA eight-digit id; the attestation wording; the Beacon v2 shape and terms; the S02 readings D2 to C2 and D3 to C3; store-name tokens for share links, storage objects and mirrored exports; the SQL draft (never run on Postgres or Supabase); Python 3.10 at run time (no interpreter available, syntax kept compatible).
- UNVERIFIED against SF2 section 2 (its `code` list ends with `audit_unavailable|not_permitted`): the denial words `unknown_principal` and `unknown_action`. `decide()` in `access_matrix.py` returns them for a principal or an action that its tables do not hold (VER19-012), as it returns `unauthenticated` (Spec conflicts, item 5). They are reference-evaluator words: no stage specification names them; the owner-register row OWN05-359 (FIX08A-O01) asks whether the SF2 section 2 code list gains them, and no one has reviewed them. `AuditWrapper.call` in `audit.py` turns any code outside `CODES` into `not_permitted`, so a caller of the audited routes never sees either word. Whether the spec lists them or the evaluator returns `no_grant` for these two cases is the spec owner's choice (VER28A-004).
