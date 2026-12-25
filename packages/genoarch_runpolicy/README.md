# genoarch_runpolicy

Run policy (F6a), the shared output-class guard with refusal accounting (F2b) and the local and institution-run profile with derived-only export (F6d)
for the Genoarch platform. Research use only: nothing here gives clinical advice, a diagnosis, a dose or a compound design, and every example and test is
SYNTHETIC. Specifications: SX1 sections 2, 4, 5 and 8 (F6a, F2b) and SX2 sections 2, 4 and 5 (F6d). The package is offline and deterministic: it reads no
network, no clock and no environment variable (the caller passes every time), and it starts no program.

The guard is a phrase filter and a backstop, not a safety proof. Fixed templates and closed vocabularies are the primary control (SX1 section 7).

## Worked example (SYNTHETIC, not a real person)

```
python -m genoarch_runpolicy                      # from packages/genoarch_runpolicy, siblings on PYTHONPATH
python -m genoarch_runpolicy path/to/input.json   # another input of the same shape
```

Input: `examples/worked_example_input.synthetic.json` (header "SYNTHETIC, not a real person"). Golden output: `examples/golden/worked_example.out.txt`; a test
compares the two byte for byte on Python 3.12 and 3.13, and runs the module as a script with every socket call refused. The walk-through:

1. **F6a.** A saved policy is hashed (the name is not part of the hash, so a renamed copy has the same hash). The request is stamped with the hash and the
   policy's own as-of date. Dispatch then runs every check before any stage starts: baseline starts S01, S05 and S09 (S09 has no calibrated gate, so it
   prints "budget not applicable"); a request with another as-of date is refused with POLICY_ASOF_MISMATCH; a policy dated before the earliest held release is
   refused with ASOF_NO_SNAPSHOT and nothing is substituted; an error budget of 0.05 on a group of 12 past cases is refused with POLICY_ALPHA_FLOOR (the
   smallest supported budget prints as 0.077). The run header and the settings-tried counter (a rename adds none) are printed.
2. **F2b.** A clean output is released unchanged. An output with a dose phrase is withheld, one `lint.refuse` event is written with four tokens (stage, rule,
   target, library) and a canary planted in the refused text is found in no audit row. Three `scope_guard.deny` rows in 24 hours set `review_required`; a
   service account and a human at assurance level 1 cannot reinstate, an operator in a human session at level 2 can.
3. **F6d.** A start with a reachable network is refused (LOCAL_NETWORK_REACHABLE); loopback only starts. The bundle manifest is hashed and checked (one altered
   file refuses the start). Every outbound attempt is denied and logged without an address. The derived-only export is built from an allow-list, checked for
   six encodings of the canaries, and written by temporary file and rename; an export that carried the variants is stopped (LOCAL_EXPORT_BLOCKED) and writes
   nothing. The local hash chain verifies, a row edit is found at its row, and a cut at the end is found only with a kept anchor. The import re-check does not
   accept an export unless the F3 assessment and the F6c seal check were supplied and passed; the example uses always-pass stand-ins and says so.

## Public API (everything is in `genoarch_runpolicy.__all__` except the opt-in `gate` adapter)

| Area | Names |
|---|---|
| Policy (SX1-12) | `RunPolicy`, `AsOf`, `AsOfResource`, `Exclude`, `parse_policy`; `RunPolicy.policy_hash`, `.normalised()`, `.canonical()`, `.knowledge_asof` |
| Budget (SX1-13) | `Binding`, `parse_bindings`, `alpha_floor` (exact `Fraction`), `floor_text`, `check_alpha`, `BudgetResult` |
| Dispatch (SX1-14) | `dispatch`, `DispatchContext`, `DispatchResult`, `Refusal`, `check_request`, `resolve_asof`, `release_dates`, `register_holdings`, `excluded_resource_ids`, `excluded_stages`, `class_letters` |
| Header and counter (SX1-15) | `header_lines`, `budget_lines`, `release_header`, `run_start_detail`, `settings_tried`, `stamp_request` (builds `genoarch_schema.RunRequest`), `record_addendum` |
| Guard (SX1-17, SX1-19) | `check_text`, `check_output` (returns `GuardResult`), `check_invariants`, `normalise`, `RULES`, `BLOCKED_KEYS`, `RESOLVES_WITH_KINDS`, `LIBRARY_ID` |
| Refusal accounting (SX1-18) | `guarded_release`, `refuse`, `review_state`, `reinstate`, `human_gate`, `Actor` |
| Harness (SX1-20) | `scan_templates`, `scan_pages`, `scan_texts`, `mutation_trial`, `score_corpus`, `CorpusReport`, `canary_forms`, `canary_hits` |
| Local profile (SX2-13) | `LocalProfile`, `NetworkProbe`, `start_guard`, `StartDecision`, `EgressGuard` (`.from_governance` reads the allowed processors from a `genoarch_schema.GovernanceRecord`), `LocalAuditChain`, `verify_chain`, `Anchor`, `ChainResult` |
| Bundle (SX2-14) | `BundleManifest`, `build_manifest`, `check_bundle`, `check_policy_against_bundle`, `mirror_violations` |
| Export and import (SX2-15, SX2-16) | `LocalCase`, `build_level1_export`, `check_export`, `write_export`, `case_ref`, `derive_canaries`, `ExportBlocked`, `recheck_import`, `ImportReport` |
| Adapter | `genoarch_runpolicy.gate.policy_gate(policy, context)` returns a `genoarch_dag` governance gate (opt-in import) |
| Texts | `TEXTS`, `render` (fixed wording copied from `sx1_messages.json` and `messages.synthetic.json`; pending counsel review, OD-013) |

## Rules worth knowing

* **Policy hash.** SHA-256 of the canonical JSON (`genoarch_schema`) of `{alpha, asof, carry_forward, exclude}` after normalising: the name is dropped, lists are
  sorted and de-duplicated, an absent `asof` equals a null one, `rule` defaults to `on_or_before`, `allow_approximate: false` equals leaving it out.
* **Error-budget floor.** A conformal stage needs `alpha >= 1/(n+1)` for `n` past solved cases in the group, compared as exact fractions. The refusal text prints
  the floor to three decimals, nearest (0.077 at n=12, 0.024 at n=40 as in SX1 section 8). At n=40 the printed 0.024 is below the exact floor (1/41 =
  0.02439), so a budget of exactly 0.024 is still refused; the structured result carries `floor_exact`. Rounding up (0.025) would be the cautious print: owner decision.
* **Dispatch order.** Request against policy (hash, as-of date), then as-of resolution (every required resource needs a held release the rule accepts; nothing is
  substituted), then the budget per stage. One refusal stops the run and nothing partial starts. Excluded resources are not a refusal: the stage runs without them
  and the header names them.
* **Settings counter.** Distinct `policy` values on `run.start` audit rows for a case (per case version when `spec` is given). It reads audit rows only, so deleting
  run records cannot lower it. A rename adds none; a retry writes no row.
* **Guard.** NFKC, zero-width and bidi characters removed, ten look-alike letters folded, case folded; eleven rules; a negator within three tokens with no clause
  break exempts the negatable rules (never the dose rules, never eligibility). A `Quoted{text<=500, source, retrieved_at}` value skips the phrase rules only, and
  it is a `Quoted` only when it has exactly those three keys. Blocked keys are refused whatever the value. A value that is not JSON fails closed, and so does a top-level value with nothing to read (None, a number,
  an empty or blank string, an empty list or mapping): rule `NOTHING_CHECKED`. `verify_chain` refuses an input that is not a list of rows (`NOT_A_LIST`) or a row
  that is not a mapping (`BAD_ROW`); an empty chain verifies with `checked == 0` (`nothing_checked`), so an empty pass is never read as a verified one (VER15-14).
* **Refusals.** One event per refusal with `stage`, `rule`, `target`, `library` (short tokens, never the text). A failed audit write is not swallowed, so nothing
  is released. `review_required`: 3 `scope_guard.deny` in 24 hours or 5 `lint.refuse` in 7 days (V04 picks, SX1-D7 option a). Only an operator in a human session at
  assurance level 2 reinstates, which writes `scope_guard.reinstate` and restarts the count.
* **Local audit chain.** `row_hash = sha256(previous hash as text + canonical JSON of the row without row_hash)`. The rows of the SX2 example reproduce byte for
  byte. It shows edits, deletions and reordering; cutting rows from the end shows only against an `Anchor` kept elsewhere. It signs and timestamps nothing.
* **Export.** A key allow-list at every level, a content hash, a keyed case reference (`case_` + HMAC[:12]; the key is passed in and never stored), a loss manifest
  with counts, a scan for six encodings of the canaries (plain, lower, upper, base64, percent-encoded, hex), and an atomic write. The canary scan does not see other
  encodings, a split value, or a candidate chosen because of a genotype.

## Not built (reason)

SX1-21 second-author corpus (OWNER SX1-D8; `score_corpus` is the harness). S01 and S05 adapters that read the budget (the five stage alpha names are not mapped;
OWNER OD-142). Acting on carry-forward (OWNER OD-042 is unanswered; only the flag is handed on, and `genoarch_dag` treats abstention as terminal). SG-7 checks in the
dossier and report builders (`check_invariants` is the function they would call). SL06's `review_required` hook (`review_state` is the pure function it would call).
Container image, `--network none` at run time, SBOM, update path and support boundary (SX2-13 container part, SX2-17; OWNER OD-053, SU1-D10). The bundle builder that
fetches publisher files (needs the network; LICENCE OD-018, OWNER SX2-D5). The RO-Crate wrapping of the export (SX2-15 "crate", depends on SF4 task 12).

## Integration shims

* `genoarch_runpolicy/audit.py` is an **integration shim** for SF2's audit registry (28 actions read from `sf2_governance.draft.sql`, the SX1 additions, the two new
  `run.start` keys `policy` and `spec`, and `local.export`). Replace it when the real audit module exists.
* The import re-check takes `assess` (F3) and `verify_seal` (F6c, IMP33) as injected functions: **integration shims**. Without them an import is not accepted.
  `verify_seal` must return the bool `True` to pass; a report object or any other value reads as a failed check. The export carries a hash summary of the
  run record (`run_id`, `status`, `record_hash`, stage hashes), not the sealed record that `genoarch_replay.verify_record` reads, so an adapter between the
  two is the orchestrator's to design (INT09 CF-15; UNVERIFIED how the summary is to be checked).
* `run_record_summary` reads the sealed-record shape of the SX2 example (`seal.record_hash`, `stage_runs[*].stage_hash`), not a production F6c record.
* `genoarch_schema.RunRecord` has no `policy` or `settings_tried` field: `record_addendum` returns them as a block, and `docs/impl/IMP32/PATCH_NOTES.md` proposes the change.

## UNVERIFIED (this package's picks, not in the specifications)

POLICY_HASH_MISMATCH text; POL-05 (a resource cannot be both required and excluded); policy-name cap of 80 characters; the shape `0.xxx` of a free alpha; `rule`
defaulting to `on_or_before` (SX1 section 2 lists it as required, SF5 `AsOfRequest` as optional); the audit class `export` for `local.export` and the class `guard` for all three guard events; the destination-class and
kind vocabulary (short lower-case words); that an `institution_hosted` profile is not held to the loopback-only start rule; that an unlisted bundle file counts as a
mismatch (stricter than the SX2 reference); the `GOV_` codes of the gate adapter; `allow_approximate` is hashed but not acted on; the Unicode confusables table (ten
letters folded, as SX1 section 3 says; the reference file's comment says eight); the second-author recall and false-refusal thresholds hold only on the first-author seed.

## Decisions for the owner

OD-042 carry-forward (A: at most 3 hypotheses, posterior at least 0.05, provisional); OD-142 alpha presets only (a) or free alpha (b); SX1-D6 counter source; SX1-D7
review thresholds (3 per 24 hours, 5 per 7 days); SX1-D8 who writes the second-author corpus; OD-013 counsel review of the fixed texts; round the printed floor up.

## Tests

```
python -m pytest -q packages/genoarch_runpolicy        # from the repository root; no network, GPU, browser or environment variable needed
ruff check packages/genoarch_runpolicy
```

Property tests use `hypothesis` and are skipped when it is not installed. The guard corpus, the fixed texts and the SX2 export and audit fixtures are copies of the
specification examples (SYNTHETIC headers kept) under `examples/` and `tests/data/`.
