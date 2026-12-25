# IMP102 patch notes: R15-02, tranche A, stage graph and provenance log

Branch `impl-imp102-2026-12-25`, made on `integration-r14-2026-12-25`. This is a test-only wave: seven new test files and this note. No source file,
README, golden file, shared file, package, adapter, field or edge type was added or changed, and no owner decision was answered. No shared-file change
is proposed for the integration agent.

## 1. The 14 pool leads: all caught by the old suite

Each lead is a constant whose name no test names. Each was flipped once and the old suite of its package was run (`-x -q`, Python 3.12, spec and
update-golden variables unset, source restored with `git checkout` after every flip, `git status` clean). Every flip failed an old test, so no pool row
needed a new test; each is closed NOT_DONE, reason "exercised without being named".

| Row | Constant and flip | First failing old test |
|---|---|---|
| PIN15-dag-001 | `DEFAULT_REPLAY_SOURCE` made `stored_outputs` | `test_dag_registry.py::test_replay_source_belongs_to_stored_output_stages_only` |
| PIN15-dag-002 | `CEILING_CREDITS` 30 to 31 | `test_dag_integration_prov.py::test_the_provenance_goldens_are_what_the_dag_example_produces_now` |
| PIN15-dag-003 | `ENGINE_NAME` changed | same golden test |
| PIN15-dag-004 | `LEASE_MARGIN_S` 60 to 61 | `test_dag_events.py::test_started_events_carry_inputs_params_and_the_attempt_identity` |
| PIN15-dag-005 | `ASOF_DENIAL` changed | `test_dag_runner_basic.py::test_dated_runs_deny_stages_whose_pin_is_missing_or_refused` |
| PIN15-dag-006 | `INSUFFICIENT_CREDITS` changed | `test_dag_events.py::test_denied_blocked_skipped_and_abstained_stages_emit_a_single_terminal_event_each` |
| PIN15-dag-007, 008, 009 | `ROOT_SEED` +1, `N_VALUES` 20001, observed value 7.9 to 7.8 | same golden test (a golden-only catch) |
| PIN15-prov-010, 011, 012, 014 | `CRATE_BASE`, `DESCRIPTOR_ID`, `UDP_PROFILE_ID`, `PROFILE_BASE` changed | `test_prov_crate.py::test_the_descriptor_and_root_follow_the_ro_crate_shape` |
| PIN15-prov-013 | `PLATFORM_ID` changed | `test_prov_crate.py::test_golden_crate_and_sidecar` |

`genoarch_interop_ext` imports `DESCRIPTOR_ID`, `PROFILE_BASE` and `crate_spec_uri` from `genoarch_prov.crate`; nothing in it was edited.

## 2. Pins chosen from a mutation sweep (own selection, ids `X102-dag-NNN` and `X102-prov-NNN`)

The pool had nothing left to pin, so the rule code of both packages was swept under the group note "pin stage-registry and chain rules": 98 text flips
of patterns, limits and defaults, and 404 mutants of comparisons, booleans, integers and `not` in `chain.py`, `registry.py`, `planner.py`, `crate.py`,
`validate.py`, `gate.py`, `ledger.py` and `hashing.py`. Each rule below stayed green in the old suite under its flip. Each new test passes on the
unchanged source and fails under every flip listed for it. Of the 98 text flips, 39 turned the old suite red (the 14 pool leads and 25 others) and
59 stayed green; `PROOF_LOG.tsv` lists every flip with the old-suite result and, where run, the result of the new tests under the flip.

| Rows | Rule pinned | New file | Where a source states it |
|---|---|---|---|
| dag-001 to 005 | NAME length 63, VERSION length 32 and characters, RESOURCE length 128 and dash | `test_pins_r15_registry.py` | patterns printed in the `registry.py` refusals |
| dag-006 to 009 | timeout minimum 1, finite tolerance, default placement, non-text declarations are registry errors | same | `registry.py` checks; default placement is the current value only |
| dag-011, 012 | `StageSpec` is frozen; default credit estimate 0 | same | current value only |
| dag-010 | plan edges sorted by artifact name | `test_pins_r15_planner.py` | current value only |
| dag-013 to 017 | gate code shape (1 to 60 characters of A-Z, 0-9, underscore), frozen gate records, empty defaults | `test_pins_r15_gate.py` | current value only |
| dag-018 to 020 | seed part class, HMAC key minimum 16 bytes, object nesting 64 levels | `test_pins_r15_hashing.py` | key and nesting stated in the module; seed class is the current value |
| prov-011 to 014 | `run_id` length and characters, stage length and characters | `test_pins_r15_chain.py` | README event-format table |
| prov-015, 016 | `verify_events` numbers findings from 1; a one-byte log file is corrupt | same | current value; README (verify on opening) |
| prov-017 to 026 | what the crate export writes for omitted record fields and for the root date | `test_pins_r15_crate.py` | current value only |
| prov-027 to 029 | one-event range valid, closed-class pin without content valid, result hash and dangling result | `test_pins_r15_validate.py` | README rows of PROV_RANGE_INVALID, PIN_CONTENT_EXPORTED, OUTPUT_HASH_MISSING |

## 3. Left unpinned on purpose

- Equivalent or unreachable mutants (no observable effect): `hashing.py` exponent-sign and boundary mutants of `canonical_float` (power 0 and n = 21 are
  never reached in those branches), `ledger.py` default `_Hold.used = 0`, `chain.py` `st_size >= 0`, the 12-character message prefix `head[:12]`.
- Possibly dead (UNVERIFIED, not removed): the `check_canonical` flag of `verify_events` (the raw text is rebuilt in canonical form, so no input
  differs) and the `or bad[0]` fallback in `planner.py` (the origin stage is always set).
- Observations, no defect claimed: an executed stage without credits is exported with `{}` while an absent stage gets two zeros (both pinned as they are);
  the seed-part refusal message names only the separator `|` but the pattern is a whitelist; the `PIN_CONTENT_EXPORTED` rule is limited to classes C, D
  and U and what the validator does for a `contentUrl` on another class is not pinned.

## 4. The three EDIT_ELSEWHERE rows

U195 (register two stages), U210 (an `optional` flag on `StageSpec`) and U240 (optional runner and planner edges) each need a new field, edge or
registration, which this tranche forbids. INT12A skipped U210 as LARGER_THAN_A_FIX; U195 and U240 are in neither of its tables. U240 is closed OWNER_ROW
OWN05-075 and U210 OWNER_ROW OWN05-094 (nearest open rows; neither names the flag itself); U195 is NOT_DONE, no seam without a source change.

## 5. Checks and limits

Author-run tests only; no second-agent check. No importer suite was run because no non-test source changed. The new tests use only the standard
library and `pytest` and the existing helper modules; they do not need `hypothesis`.
