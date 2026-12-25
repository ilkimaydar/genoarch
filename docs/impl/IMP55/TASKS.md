# IMP55 task table, owner decisions and open points

Plan R13-06, governance and access policy, offline parts. Package: `packages/genoarch_governance_ext`. Date: 2026-12-25. Verification: edited, unverified (author-run tests only; no second-agent check).

## Task status

Column "R12" is the state of the task in the integration branch before this work.

| Task | R12 | Status now | Flag | Evidence |
| --- | --- | --- | --- | --- |
| SF1 1 schema CI and freeze | NEW | PARTIAL | OWNER (freeze), UNVERIFIED NPOA id | `schema_freeze`, `tests/test_schema_a10_dataflow.py` |
| SF1 2 governance table | PARTIAL_IN_R12 | PARTIAL | none | `governance_table`, `governance_record.draft.sql` (not run) |
| SF1 3 gate library | BUILT_IN_R12 | BUILT_IN_R12 (dropped) | none | `genoarch_gov` |
| SF1 4 gate wiring | PARTIAL_IN_R12 | PARTIAL | none | `gating`, guard run in `tests/test_no_network.py` |
| SF1 6 attestation service | NEW | BUILT, DEFAULT_ASSUMED D-SF1-5 | OWNER, counsel wording UNVERIFIED | `attestation`, `tests/test_attestation_withdrawal.py` |
| SF1 8 operator status wiring | PARTIAL_IN_R12 | PARTIAL | OWNER D-SF1-1 | `stage_hooks.operator_views` |
| SF1 9 retention timers, purge | NEW | BUILT, DEFAULT_ASSUMED D-SF2-3 | OWNER | `retention`, `purge`, `tests/test_retention_purge.py` |
| SF1 11 registry views | NEW | PARTIAL | LICENCE (Beacon terms), shape UNVERIFIED | `registry_views` |
| SF1 12 withdrawal | NEW | PARTIAL (legal review not built) | OWNER | `withdrawal` |
| SF1 13 stage hooks | PARTIAL_IN_R12 | PARTIAL (neighbours must call) | none | `stage_hooks` |
| SF1 14 data flow summary | NEW | PARTIAL (research-office read-through not built) | none | `dataflow` |
| SF1 15 acceptance | BUILT_IN_R12 | BUILT_IN_R12 (dropped) | none | `genoarch_gov.acceptance` |
| SF2 1 data classes | NEW | BUILT, DEFAULT_ASSUMED D-SF2-3, D-SF2-4 | OWNER | `classes` |
| SF2 5 audit wrapper | NEW | BUILT (offline reference form) | none | `audit` |
| SF2 10 A10 changes | NEW | PARTIAL (register and lint; A10 edits are proposals) | none | `a10_changes`, `PATCH_NOTES.md` |
| SF2 17 red-team set | NEW | BUILT (constructed attacks; no real model run) | none | `redteam` |
| SF2 18 acceptance tests | NEW | PARTIAL (AT-6, AT-7, AT-9 emitter, AT-10 NOT_RUN) | OWNER D-SF2-5, D-SF2-6 | `acceptance`, `tamper`, `access_matrix` |

## Owner decisions in force

All are DEFAULT_ASSUMED: D-SF1-1 (operator not charged, non-commercial), D-SF1-5 (researcher alone attests), D-SF2-1 (c, teams dormant), D-SF2-2 (3 years, b), D-SF2-3 (model C), D-SF2-4 (PHI posture a), D-SF2-7 (refuse). The owner has decided none. Each sits in `GovernanceSettings`; `tests/test_settings.py` shows another value changes the output.

## Spec conflicts

See the README section "Spec conflicts" (seven items, file and both wordings).

## UNVERIFIED

DUO labels and ids against the live ontology; the NPOA eight-digit id; the attestation wording; the Beacon v2 shape and terms; the S02 readings D2 to C2 and D3 to C3; store-name tokens for share links, storage objects and mirrored exports; the SQL draft (never run); Python 3.10 at run time.

## Not built, with the reason

SF1 5, 7, 10, 16 (interface or owner tasks, outside this pool). SF2 live-service tasks (database, row-level security, key custody, scanners, observability emitter, incident drill): LIVE_SERVICE.
