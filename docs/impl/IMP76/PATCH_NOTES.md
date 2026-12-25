# IMP76 patch notes (proposed diffs; nothing here was applied)

Package `packages/genoarch_entry_ext/`. Shared files and other packages are not edited by this builder. Each item names the file, the change and the reason. Where this package's code depends on a defect that a second-agent review found, the finding id is given.

## 1. `packages/genoarch_replay/genoarch_replay/seal.py`: cover the stamp in the record hash (SX2-06)

`compute_record_hash` hashes the run id, status, the request, the stage hashes, the pins and the environment. The top-level `policy`, `policy_hash` and `settings_tried` that `genoarch_runpolicy.record_addendum` returns are outside it, so a counter changed after sealing keeps the same record hash (the drift risk in the SX2 conflicts table, row "SX1, F6a"). Proposed: add `"stamp_hash": digest({k: record[k] for k in ("policy_hash", "settings_tried") if k in record})` to `parts`, only when the keys are present, so records sealed before the change keep their hash. Until then `genoarch_entry_ext.seal_stamp.check_stamp` carries the check, and `record_hash_covers_stamp` reports False. The test `test_a_changed_counter_is_caught_by_the_stamp_even_while_the_record_hash_may_not_move` holds for both states.

## 2. `packages/genoarch_entry/genoarch_entry/audit.py`: class of `scope_guard.reinstate`

`genoarch_entry` says `admin`, `genoarch_runpolicy` says `guard`; the SX1 conflicts table names class `guard` for the guard events. `registry.UnifiedAuditLog` uses `guard` and lists the difference in `registry.CONFLICTS`. Proposed: change `admin` to `guard` in `genoarch_entry`.

## 3. API binding of the seal route (SX2-08)

`api/` is a shared file. `advisory_route.seal_lookup_route(register, record_hash, account, now_s)` answers `GET /v1/seals/{record_hash}` as `{http, body}`; the HTTP layer should map `http` to the status line and pass `now_s` from its own clock. The 60 lookups an hour are `SealRegister`'s. Status codes are this package's picks (UNVERIFIED).

## 4. CI step list

Add `packages/genoarch_entry_ext` to the per-package step of the CI workflow (`.github/` is a shared file). The suite needs no network and no environment variable.

## 5. Audit writer

Three packages hold a local stand-in for the SF2 audit writer (`genoarch_entry` 33 actions, `genoarch_runpolicy` 34, `genoarch_replay` 7 more). `registry.mapping_table()` is the one table (41 actions, every `chain_event_kind` None: TH25 option a). When an SF2 audit package exists, replace the three by it and delete `registry.REPLAY_KEYS` and `REPLAY_CLASSES` (this package's picks, UNVERIFIED). Findings that this depends on: VER15-17 and VER15-18 (action names are not `genoarch_prov` event kinds).

## 6. Stage spelling

`budget_adapters` takes the token as the machine id and keeps the S-number as an alias; only `phenotype_rank` = S01 is read from a source. The integration agent supplies the other pairs (`StageAliases.with_alias`). Finding: VER15-04 (one request refused under one spelling and allowed under the other).

## 7. Dependencies this code relies on

- `genoarch_replay.ReplayGate.quota` is replaced by `ReviewerPass` (the gate is a mutable dataclass). If the gate becomes frozen, pass the quota to its constructor instead.
- `genoarch_report.cards.FigureRow` is IMP30's shim for SL10's gate rows; `validation_feed` fills it from `genoarch_qa.GateRow` plus caller annotations. If SL10 adds metric, kind and set to its gate row, the annotation table can go.
- The output guard's recall on another author's text (see the README corpus line) is a finding for the F2b owner: `genoarch_runpolicy.guard` missed 11 of 40 positives and 14 of 20 held-out paraphrases of this draft corpus. Nothing was tuned to it. Related review finding: VER14 F11 (a lint miss on dose, prescribe, administer wording in `genoarch_report`).
