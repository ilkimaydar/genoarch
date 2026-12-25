# IMP55 patch notes: changes proposed to shared files (none applied)

Date: 2026-12-25. Branch `impl-imp55-2026-12-25`. This package edits no shared file. Each change below is a proposal for the integration agent or the owner of that file.

## 1. Test step for the new package (root Makefile or CI workflow)

Add one line next to the other package steps; run it alone, not in the same process as other packages (several packages use a `tests` folder name):

    python -m pytest -q -p no:cacheprovider packages/genoarch_governance_ext

The two spec-comparison tests skip unless `GENOARCH_SPEC_DIR` names the folder that holds `SF1_examples` and `SF2_examples`; a CI job without the plan folder leaves it unset.

## 2. Egress-call guard over the stage packages (CI)

`packages/genoarch_gov/scripts/check_gov_calls.py` is the call-site half of SF1 task 4. This package runs it over itself in a test. The proposal is a CI step that runs it over each stage package that makes an outbound call:

    python packages/genoarch_gov/scripts/check_gov_calls.py packages/<stage package>

## 3. Neighbour wiring (calls the stage owners have to add)

| Stage | Call to add | Module |
| --- | --- | --- |
| S01 | ask whether free text may go to a server | `s01_text_policy` |
| S02 | stamp each E2 ledger row with the record hash | `stamp_ledger_row`, `s02_custody` |
| S04, S06, S13 | read one operator status | `operator_views` |
| S13 | block a source whose licence class the record refuses | `s13_licence_gate` |
| S15 | refuse a sharing level the consent does not cover | `s15_consent_refusal` |
| every stage that stores | run the stage only when the gate allows | `StageGate` |
| the API layer | wrap every route so the audit row is written before the action | `AuditWrapper`, `RouteInventory` |

S08 already reuses the attestation rule in `genoarch_routing.consent`; nothing is proposed there.

## 4. Documentation row (`docs/ARCHITECTURE.md`)

One row: `genoarch_governance_ext`, offline governance and access policy (store classes, retention timers and purge, attestation and withdrawal, audit wrapper rules, access matrix, red-team set, acceptance harness); imports `genoarch_gov`, `genoarch_schema`, `genoarch_resources`.

## 5. A10 change requests (SF2 section 4.3), for the owner of A10

The register is `genoarch_governance_ext.CHANGE_REQUESTS`; `lint_ddl` finds CR1 to CR5 and CR7 in a DDL text (CR6 cannot be seen in text). Edits to A10 and its SQL are not made here.

| Id | A10 object | Change |
| --- | --- | --- |
| CR1 | `prov_event.run_id` | `ON DELETE CASCADE`, plus a purge-path trigger |
| CR2 | rules `DO INSTEAD NOTHING` | replace by revokes and triggers that raise |
| CR3 | `audit_entry.before` and `.after` | remove the jsonb copy columns |
| CR4 | `api_cache.params` | drop it, or key it by HMAC and cap the time to live at the C2 days |
| CR5 | `case_record.label` | treat as content: it falls under the C2 purge |
| CR6 | `spec_hash`, `params_hash` | unkeyed hashes that outlive a case become HMACs (reading of S02 not re-read, UNVERIFIED) |
| CR7 | every public table | enable row-level security |

## 6. SQL draft

`docs/impl/IMP55/governance_record.draft.sql` is a Postgres draft for the governance table and the tombstone. It was not run (UNVERIFIED).
