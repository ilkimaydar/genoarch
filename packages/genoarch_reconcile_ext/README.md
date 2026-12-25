# genoarch_reconcile_ext

Research use only. A ranked list of candidate diseases is something for a person to read; nothing here gives a verdict about a person, and nothing here is meant for care decisions.
All examples are synthetic: every example file starts with `SYNTHETIC, not a real person` (JSON files carry it as `synthetic_notice`).

This package extends `genoarch_reconcile` (the Step 5 reconcile stage and the sub-steps 5a, 5b and 6a built in R12) with the leftover tasks of two specs, built **by import**, never by copy:
S05 tasks T1, T2, T8, T10, and SB5 tasks 01, 07, 08, 10, 12, 13, 15. Wherever a spec leaves a choice to the owner, the package builds the spec's recommended default and labels every
output that depends on it `DEFAULT_ASSUMED` with the decision id; a caller who changes a setting gets `CALLER_SET` instead. Decision ids `SB5-D1` to `SB5-D8` are the spec's; S05 has no
numbered decisions, so `S05-T1`, `S05-T2`, `S05-T8` and `S05-T10` are this package's own labels for the open points of its section 10 (UNVERIFIED as ids).

## Running it

Nothing is installed. From this package's folder (`packages/genoarch_reconcile_ext`), put the package, the packages it imports and the repository's `core/` on the path once, then run the commands of the next section:

```
export PYTHONPATH=.:../genoarch_reconcile:../genoarch_schema:../genoarch_phenotyping:../genoarch_interop:../genoarch_prov:../genoarch_dag:../genoarch_resources:../genoarch_routing:../genoarch_omics:../genoarch_pedigree:../genoarch_gov:../../core
```

A test runs `walkthrough` and `check-examples` with exactly this line and compares the printed text with the golden file.

## The worked example

```
python -m genoarch_reconcile_ext walkthrough          # the short reading below
python -m genoarch_reconcile_ext walkthrough --json   # the full dictionary (the golden JSON)
python -m genoarch_reconcile_ext check-examples       # PASS or FAIL per example and golden file, then a SUMMARY line
python -m genoarch_reconcile_ext contract             # the stage registration proposal for the owner
python -m genoarch_reconcile_ext decisions            # the table of decisions
```

The inputs are in `examples/` (invented numbers, placeholder identifiers prefixed SYNTH). The output is `examples/golden/walkthrough.json` and `examples/golden/walkthrough.txt`,
byte for byte what a fresh run prints (a test holds this). The text form:

```
SYNTHETIC, not a real person
case SYNTH-EXT-0001 (research use only)

1 contract    9 frozen models, freeze problems 0; registration PROPOSED as stage reconcile
2 pins        as-of modes gencc=approximate, hpo=approximate, mondo=approximate; ambiguous crosswalk ids OMIM:900003; licence UNVERIFIED
3 sidecar     local keeps 10 rows, hosted keeps 6 (IEA left out: 5)
4 plan        UNSEALED -> SEALED_UNSIGNED; pooled risk 0.064271, answering resplits 158 of 200; ship fail_closed
5 wording     16 messages in the register, 0 lexical hits, 16 awaiting a person's review; probes HIT, NEGATED_ONLY, CLEAR
6 producers   2 rule items added; likelihood items in order C-A, C-E (cost_class_then_gain)
7 looks       2 looks recorded; alpha spending not_built
8 intake      mapping SYNTH-U1=exact, SYNTH-U2=none, SYNTH-U3=none; pending drafts 1; duplicates of a 4d candidate 1
9 snapshot    default gate allowed=False; with the snapshot setting allowed=True; read as abnormal
10 route      S05 answered=True; S08 routes 10; message CLEAR

17 DEFAULT_ASSUMED entries in the table of decisions (see the README).
```

What each line shows:

1. **contract** (S05-T1): the nine frozen S05 models and vocabularies are compared with the copy shipped in `genoarch_reconcile_ext/data/contract_freeze.json`; any drift is named. The
   freeze is a draft (`FROZEN_DRAFT`, `signed_off` false): only a person signs a contract off. The stage registration for A10 is a proposal text, never applied.
2. **pins** (S05-T2): the bytes of three example files are hashed into pins, the newest release not after the as-of date is chosen for each (`exact`, `approximate` with the gap in days,
   or `refused`; never a later release), and a MONDO crosswalk is built from term records, keeping an id claimed by two terms apart and flagging it `ambiguous_mapping`.
3. **sidecar** (SB5-01, D1, D8): a header-driven reader of a `phenotype.hpoa`-style table builds the 5a sidecar. IEA rows stay in the local copy (labelled by their evidence code) and
   are left out of a hosted copy; NOT rows are listed as annotated-absent and never counted; bad rows are dropped and counted, never repaired.
4. **plan** (S05-T8): the abstention plan is hashed and sealed in an append-only ledger (order is a sequence number, never a clock); acceptance test A2 runs 200 article-disjoint resplits
   on invented calibration cases; the gate ships fail-closed because no person has signed the plan.
5. **wording** (S05-T10): the register of sixteen messages, a lexical lint with negation, and three probe strings. A person reviews the wording; the lint only catches words.
6. **producers** (SB5-07, SB5-08, SB5-10): S07 and S19 rows become 5b candidates (their own numbers pass through with a unit, never as S05 bits), 5b ranks by cost class then gain (D4), and
   the amendment view puts the gain in the chosen basis (D2).
7. **looks** (SB5-15, D7): each re-run is counted and, from the second one, a warning says the error guarantee holds for one run. No correction for repeated looks is built.
8. **intake** (SB5-12, SB5-11 in R12, D5): an uploaded assay table is mapped to the case variant (same transcript and same amino-acid change, else `VARIANT_NOT_MAPPABLE`), the four
   human attestations come from a person's entry only, and a counted result becomes an unconfirmed draft in a pending lane for row 4g.
9. **snapshot** (SB5-13, D6): a local score snapshot is read only when the setting allows it and the licence gate passes; thresholds are a person's, never fitted here.
10. **route**: an S05 result is routed to S08 as a proposal (R04 watch, looks used).

## Public API

| module | names | task |
|---|---|---|
| `contract` | `contract_table`, `freeze_record`, `freeze_text`, `load_frozen`, `check_freeze`, `check_r1`, `check_r2`, `a10_registration`, `registration_text` | S05-T1 |
| `pins` | `pin_bytes`, `verify_pin`, `resolve_asof`, `resource_pins`, `build_crosswalk`, `s05_resources` | S05-T2 |
| `gateplan` | `default_plan`, `plan_digest`, `PlanLedger`, `plan_status`, `resplit_check`, `a2_decision` | S05-T8 |
| `wording` | `lint`, `guard`, `quote_label`, `v21_assumed`, `with_vcf_ask`, `message_register`, `wording_review`, `render_next_evidence`, `mapping_problems`, `emitted_hits` | S05-T10 |
| `sidecar` | `parse_hpoa`, `build_sidecar`, `rows_for_sources`, `iea_effect` | SB5-01 |
| `producers` | `candidates_from_s07`, `candidates_from_s16`, `candidates_from_s19`, `candidates_from_resolves_with`, `candidates_from_s01_export` | SB5-07 |
| `handoff` | `rank_with_defaults`, `route_to_s08` | SB5-08 |
| `amendments` | `from_5b`, `from_s05`, `a10_stage_ids`, `amendment_table`, `NextEvidenceExt` | SB5-10 |
| `intake6a` | `parse_upload`, `check_mapping`, `build_input`, `run_intake`, `citation_ref`, `to_pending` | SB5-12 (SB5-11 is `genoarch_reconcile.run_6a`) |
| `mavedb` | `parse_snapshot`, `select_snapshot`, `gate`, `lookup`, `to_upload_row` | SB5-13 |
| `looks` | `new_ledger`, `record_run`, `looks_report` | SB5-15 |
| `defaults` | `ExtSettings`, `DECISIONS`, `assumed`, `assumed_all` | all |

## DEFAULT_ASSUMED decisions

Each row names the setting that switches it. One test per switchable row shows that the other value changes the output (`tests/test_switches.py`); the structural rows have no second value.

| id | default built | setting |
|---|---|---|
| S05-T1 | the stage registration and one extra abstention reason stay a proposal text | `propose_inseparable_reason` |
| S05-T2 | pins, as-of choice and crosswalk are read from files the caller gives; no download | structural |
| S05-T8 | 200 resplits, alphas 0.05, 0.10, 0.20, delta 0.10, A2 bounds 0.12 and 0.10 | `n_resplits`, `alphas`, `delta`, `a2_pooled_risk_max`, `a2_exceed_share_max` |
| S05-T10 | the no-VCF ask is appended to the phenotype-only message | `append_vcf_ask` |
| SB5-D1 | IEA rows shown labelled locally, left out of a hosted or exported copy | `iea_policy_local`, `iea_policy_hosted` |
| SB5-D2 | gain is bits under S05's rule for likelihood items only; a producer's number stays in its own unit | `gain_basis` |
| SB5-D3 | the scope of 5b items follows the spec | structural |
| SB5-D4 | order by cost class, then gain; no weights | `ordering` |
| SB5-D5 | 6a drafts go to a pending lane, unconfirmed; a person accepts them in row 4g | `draft_lane` |
| SB5-D6 | upload now; snapshot or proxy later; no live lookup | `mavedb_path` |
| SB5-D7 | count re-runs and warn; no alpha spending | `looks_policy` |
| SB5-D8 | the sidecar is a second file; the S01 index is untouched | structural |
| V21-T01, V21-T02 | review ids of VER21 (the scope-guard gap; where the quoting of input slots lives): the base package quotes the disease name as data, and the guard reads text between double quotes as data that no negator excuses; stamped on `with_vcf_ask` and `wording_review` (`v21_assumed`) | structural |

## Integration shims

An integration shim is a small local model named after the stage it stands in for, used where that stage's package does not have the piece yet.

| shim | stands in for | where |
|---|---|---|
| `S01EigExport`, `S01EigItem` | the S01 export of outcome tables that SB5-07 asks for | `producers` |
| `S04UserEvidencePending` | the pending lane of S04's `user_evidence` (row 4g is not built) | `intake6a` |
| `PlanLedger`, `LedgerRecord` | an event in the provenance log for plan sealing (no event kind fits) | `gateplan` |
| `PinnedFile`, `Crosswalk` | the S01 or S05 pin record and the MONDO merge table | `pins` |
| `NextEvidenceExt` | the widened NextEvidence of SB5 section 5 (ten kinds, ten sources) | `amendments` |

## What this does not do

- No download, no network call, no live access to any source; every source is read from text the caller passes in. Licence terms of the sources are UNVERIFIED and no fixture is real data.
- No training or calibration run: those are Colab briefs. Thresholds and calibration figures are supplied by a person and never fitted here.
- No sign-off, attestation or acceptance is ever set by a function of this package; the four assay attestations, the plan sign-off and the row 4g acceptance are a person's acts. `PlanLedger.record_signoff` only writes down a `Signoff` that a form outside this package built, with its role token and a day; `plan_status` reads the ledger alone, and the ledger is a hash chain that shows what was recorded and in which order, not who recorded it.
- The Orphadata reader (SB5-01), the browser upload page (SB5-12), the live MaveDB route (SB5-13) and alpha spending (SB5-15) are not built.
- No file of another package is edited. Lines the shared files need are in `docs/impl/IMP64/PATCH_NOTES.md`.

## Spec conflicts met

- S05 section 8 and A10: the spec places the stage on `t1_cpu`; `genoarch_dag.Placement` has `t0_client`, `t1_api`, `t2_gpu`, `t3_job` (`PLACEMENT_T1_CPU_NOT_IN_DAG_ENUM`).
- S05 section 2: a reason `inseparable_candidates` is wanted; `genoarch_schema.AbstentionReason` does not list it (`REASON_NOT_IN_SCHEMA_ENUM:inseparable_candidates`).
- S05 section 7 template and the lint: with a three-token negation window the exact template text is a hit, with a five-token window it is negated; both verdicts are recorded in a test.
- SB5 section 5 and S07: S07 uses six kind words, S05's list is closed; the three RNA words map to `rna_or_sv_analysis` only by a proposal (UNVERIFIED), the other three raise.

## Tests and checks

```
nice -n 10 python -m pytest -q -p no:cacheprovider packages/genoarch_reconcile_ext
```

Property tests use at most 50 examples and a fixed seed. No test needs the network (the conftest refuses connections).
