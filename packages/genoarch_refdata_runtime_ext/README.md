# genoarch_refdata_runtime_ext

Research use only. This package is a research record, not medical advice, and nothing it prints is a statement about a person.

IMP58, round 13, scope R13-09. It adds the SF5 (reference data and genome-build versioning) and SF6 (workflow orchestration) pieces that
`genoarch_resources`, `genoarch_dag` and `genoarch_prov` did not have, and it composes those packages by import (nothing is copied).
It opens no connection: every transport, clock and reference reader is injected, and the tests refuse sockets.
IMP33 (`genoarch_replay`) owns F6b, F6c and F2a (cohort queue, seal, verify, replay gate, diff, usage rollup); none of that is repeated here.

Every example, fixture and golden file is SYNTHETIC. The input files start with the notice `SYNTHETIC, not a real person`; no real person, case, variant or read appears anywhere.

## What it builds (task table)

| Task | Module | What exists |
| --- | --- | --- |
| T-01 | `models`, `_common` | registry, request, resolution and lift-report validators with coded issues; a failing input per code |
| T-03 | `licence`, `decisions` | licence class derived from readings, fail-closed gate, `licence_gated` (`@resource` with a refusal), recorded decisions (DEFAULT_ASSUMED D-SF5-2 c) |
| T-04 | `asof`, `texts` | as-of resolver: both rules, exact, approximate with direction, refused, replay-impossible, gap instruments |
| T-08 | `builds` | build rows from FASTA text, sequence-collection digest (layout UNVERIFIED), accession and length checks |
| T-09 | `liftover` | route table, chain parser and lifter, report with seven outcomes, 2 percent abstention, round trip (DEFAULT_ASSUMED D-SF5-1 a; synthetic chains only) |
| T-11 | `identity` | local key, VRS-style id (layout UNVERIFIED), CAid lookup gate and merge or split rule (DEFAULT_ASSUMED D-SF5-6 a) |
| T-12 | `manifest` | the 14-item checklist as code, completeness gate, export view without inputs, manifest builder |
| T-13 | (genoarch_prov) | already built in R12; a contract test sends my pins through `genoarch_prov.build_run_crate` |
| T-14 | `pins` | replay readiness, hash compare, pin diff, coverage classes (the seal, verify and diff report are IMP33's) |
| T-16 | `adapters` | stage field names and flag adapters (IFC04 TH07, TH10) |
| T-18, F6-16 | `acceptance`, `worked_example` | acceptance gates AT1, AT2, AT4 (part), AT5, AT6, AT8 and drills FD1 to FD6 on synthetic data; AT3 and AT7 are NOT RUN |
| F6-01 | `claims`, `edges` | claim table with leases, fencing token, reaper and cancel; edge rules; retry plan; upstream classes |
| F6-04 | `limiter` | shared token bucket, 429 halving, Retry-After, additive recovery, alerts and kill switch |
| F6-05 | `cache` | single-flight cache with licence-class partitions and key rules (DEFAULT_ASSUMED D1 apart) |
| F6-06, F6-07 | `meter`, `preview` | charge rules, ledger checks, plan preview ranges, dispatch ceiling, member cap, kill switch |
| F6-09 | `profiles` | append-only saved profiles with a content hash and field rules |
| F6-10 | `determinism` | seed derivation, comparison per class, probe harness (the checker itself is `genoarch_dag.replay`) |
| F6-11 | `replay_exec` | replay policy by tier and the guarded replay step (DEFAULT_ASSUMED D-SF6-6 b) |
| F6-12 | (genoarch_prov) | `execution_manifest` already exists; `manifest.build_manifest` merges its output |

## Run it

```
python -m genoarch_refdata_runtime_ext.worked_example        # prints the worked example as JSON
python -m genoarch_refdata_runtime_ext.acceptance            # PASS or FAIL per gate, then SUMMARY
python -m pytest -q -p no:cacheprovider packages/genoarch_refdata_runtime_ext
```

The package needs the sibling packages `genoarch_schema`, `genoarch_dag`, `genoarch_prov`, `genoarch_resources`, `genoarch_interop` and `genoarch_connectors` on the path (the test conftest adds them) and pydantic.
The syntax is Python 3.10 compatible; the suite was run on 3.12 and 3.13.

## Worked example walk-through

Input: `examples/worked_example_input.synthetic.json` (first field `synthetic_notice`) and `examples/registry_seed.synthetic.json` (the SF5 seed registry, copied unchanged with the notice added).
Output: `examples/worked_example.golden.json`, byte-stable (the test compares the bytes; 3.12 and 3.13 give the same bytes).

1. `default_assumed` lists every owner choice taken under its recommended default, each labelled DEFAULT_ASSUMED.
2. `asof` resolves five requested resources at 2024-06-01 (rule `on_or_before`). Four pins come back, one optional resource is withheld, and the run mode is `approximate` because the UCSC chain only exists as a later replaced file (direction `stale`, gap 3805 days). Class U pins (HPO annotations, gnomAD in the seed) are hash-only and not mirrored.
3. `manifest` builds the 14-item manifest, shows it complete, then removes the prompts item and shows the gate downgrade the run to PARTIAL with the flag MANIFEST_INCOMPLETE. The exported view carries no input hashes.
4. `replay` checks each pin against held bytes (`held`, `fetch_needed`, `hash_mismatch`, `lost`), shows the SF5 message for lost bytes, finds an in-place replacement in the pin diff and counts the coverage classes.
5. `liftover` lifts five synthetic variants through a synthetic chain: two mapped (one on the reverse strand), one with REF and ALT swapped, two unmapped. The failure rate 0.4 is above 2 percent, so the report says `abstain: true` and a coded `LIFT_FAILURE` abstention is returned. A chain that differs from its pin is refused, and a closed route is a coded abstention, not a fallback.
6. `runtime` shows 100 identical cache requests making one upstream call, three 429 answers tripping the limiter alerts and kill switch, a killed worker's row returning to READY with the same seed, and the plan preview for 3 variants, 5 genes and 5 proteins on the Researcher tier (ceiling 419 credits).

## Public API

`genoarch_refdata_runtime_ext.__all__` lists the public names. Main entry points:

| Name | Purpose |
| --- | --- |
| `Registry`, `validate_registry`, `validate_request`, `validate_resolution`, `validate_lift_report` | contract types and validators |
| `reconcile`, `evaluate`, `licence_gated`, `record_decision` | licence class and the fail-closed gate |
| `resolve`, `AsOfRequest` | as-of resolution |
| `build_manifest`, `check_manifest`, `completeness_gate`, `export_view` | the 14-item manifest |
| `replay_readiness`, `pin_diff`, `coverage_classes`, `execute_replay` | replay checks and the guarded replay step |
| `lift_all`, `choose_route`, `parse_chain`, `ChainLifter` | liftover |
| `build_row_from_fasta`, `seqcol_digest`, `local_key`, `vrs_allele_id`, `lookup_caid` | build rows and allele identity |
| `SharedLimiter`, `SingleFlightCache`, `ClaimTable`, `plan_retry`, `resolve_edge` | runtime pieces |
| `preview`, `dispatch_check`, `charge_for`, `balance_issues` | credits |
| `ProfileStore`, `derive_seeds`, `compare_outputs`, `probe` | saved profiles and determinism |

## DEFAULT_ASSUMED choices (owner decisions not yet made)

Each choice lives in one place: `decisions.Settings` (a frozen dataclass). One test per consumed choice shows that another value changes the output. Two settings are recorded, not yet consumed: no code reads `row_date_gate` (D-SF5-4) or `credits_are_quota_units` (D-SF6-2), so no value of them changes any output, and where they act is left to the owner (`tests/test_settings_consumption.py` fails when a setting gains or loses its reader). None of these is an owner decision.

| Decision | Default built | Setting |
| --- | --- | --- |
| D-SF5-1 chain files | option a: non-commercial research behind a profile switch; UCSC terms are UNVERIFIED (fixtures only) | `operator_profile` |
| D-SF5-2 class U | stays U until a person records class, date and evidence | `licence.reconcile` rule |
| D-SF5-3 mirrors | classes A and B only | `mirror_classes` |
| D-SF5-4 row-date gate | target 0.98 recall and precision (not measured here) | `row_date_gate` (recorded, not yet consumed) |
| D-SF5-5 interfaces | exact, approximate, refused with adapters; RO-Crate 1.3 and run crate 0.6 | `adapters` |
| D-SF5-6 CAid | no lookups for patient-derived variants | `caid_lookup_patient_variants` |
| D-SF6-2 credits | quota units, no purchase rail | `credits_are_quota_units` (recorded, not yet consumed) |
| D-SF6-6 Free replay | Free replays its own runs inside 30 days; choosing another date is paid | `free_replay_own_runs`, `free_retention_days` |
| F6-07 caps | no member cap | `member_cap_credits` |
| F6-04 NCBI | no registered key, 3 requests a second | `limiter.DEFAULT_LIMITS` |
| F6-05 D1 | share-alike responses sit apart, never served to another user | `cache.partition_for` |

## Integration shims

- `meter.MeterEvent` is an integration shim named after the SL06 `usage_event`: SL06 is not built in this tree. IMP33 has its own `UsageEvent` shim; the two should be merged when SL06 lands.
- `adapters` keep the stage flag vocabularies of S03, S11 and S14 as local readings (UNVERIFIED) until those stages ship their own.

## Spec conflicts

1. SF5 section 4.3 says the run mode is the worst required pin; `sf5_asof_reference.py` computes it over all pins. `resolve` follows the spec text; `validate_resolution(..., required=...)` takes the same reading and, without `required`, the conservative one.
2. SF5 section 2 gives `AsOfResolution` one `abstention`; several required resources can be refused at once. Only the first is kept.
3. SF5 4.2 gives class U for unread terms; the shipped `genoarch_resources` register holds single-row classes (gnomAD C, HPA B, PanelApp and the UCSC chain D). This package follows SF5 and fails closed; the register stays the register's (IFC04 TH08 and TH09).
4. `genoarch_schema` and `genoarch_dag` each define a `StageStatus` enum with equal values; the WES table in the CSV and `WES_STATE_TABLE` agree row for row (tested).
5. The seed registry gives no `genome_build` field on coordinate-bearing rows (ClinVar, gnomAD); `coordinate_build_issues` flags them.
6. SF5 section 7 says to back off 2, 4, 8, 16 seconds on a rate limit (Ensembl, UCSC 429, NCBI 3/s); SF6 section 4.3 says a 429 halves the rate, recovery is additive and `Retry-After` overrides. `limiter` follows SF6 section 4.3 and holds no fixed 2, 4, 8, 16 second schedule: a 429 without `Retry-After` only halves the rate (`tests/test_limiter_rule.py`). Whether the SF5 schedule is meant for the oracle path is UNVERIFIED and open. Adding it needs a choice about how it meets `BLOCK_AFTER_429` (three answers in a row engage the kill switch, so a fourth step of 16 seconds would not run) (VER20-06).

## UNVERIFIED

The sequence-collection layout and `sha512t24u` use, the VRS 2.x allele layout, the UCSC chain file layout, the S03, S11 and S14 flag words, the `pin_kind` words, the replay and denial code words, the limiter constants (halving floor, recovery step, block count), the cache lifetime, the edge-rule readings, the PARTIAL word for an incomplete manifest, the live Ensembl, NCBI and openFDA limits, and all licence terms. Nothing was read from the network.

The four placeholder words of `texts.py` that stand in a message where a value fails its shape, `(not a resource id)`, `(not a release id)`, `(not a date)` and `(not a digest)` (VER20-07, second sentence), are picks of this package: no specification names them, no row of the owner registers OWN05 to OWN10 (rows and additions) holds them (searched on 2026-12-26), and they are UNVERIFIED. A value of the plain shape is written as it is (a digest: its first 12 characters).

## What it does not do

It builds no model, scores no case and makes no statement about any person. It does not fetch, mirror or export any resource, and it never reports an absence of evidence as safety. AT3 and AT7 of the acceptance set need tasks outside this scope and are reported NOT RUN.
