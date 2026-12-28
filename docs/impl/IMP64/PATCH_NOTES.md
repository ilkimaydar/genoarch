# IMP64 patch notes: lines the shared files need

IMP64 added `packages/genoarch_reconcile_ext/` and this folder only. It edited no shared file. The lines below are for the integration agent or the owner to apply; none is applied here.
Everything labelled UNVERIFIED was not checked against the shared file named.

## 1. Test and install wiring (root files, not edited)

- Package test command: `nice -n 10 python -m pytest -q -p no:cacheprovider packages/genoarch_reconcile_ext` (about 30 s; no network; hypothesis capped at 50 examples, fixed seed).
- Runtime dependencies of the package: `genoarch_reconcile`, `genoarch_schema`, `genoarch_dag`, `genoarch_resources`, `genoarch_routing`, `genoarch_interop`, `genoarch_omics`, `genoarch_pedigree`.
  Add the package folder to whatever list the root Makefile and the CI file use for package tests (UNVERIFIED: the root files were not opened for this).
- Do not run this package's tests and `genoarch_reconcile`'s tests in one pytest process before checking helper-module names: this package's helper is `_ext_util`, so no clash is expected.

## 2. A10 (stage registration): proposals only

`python -m genoarch_reconcile_ext contract` prints the S05 registration (stage `reconcile`; inputs S01, S03, S04 outputs; credits 0; external calls 0; four reasons) as a proposal. Two conflicts need an owner decision:

| conflict | spec wording | shared-file wording | proposed line |
|---|---|---|---|
| `PLACEMENT_T1_CPU_NOT_IN_DAG_ENUM` | S05 section 8: placement `t1_cpu` | `genoarch_dag.Placement`: `t0_client`, `t1_api`, `t2_gpu`, `t3_job` | add `t1_cpu` to `Placement`, or register the stage as `t1_api` and change the spec |
| `REASON_NOT_IN_SCHEMA_ENUM:inseparable_candidates` | S05 section 2: reason `inseparable_candidates` | `genoarch_schema.AbstentionReason` does not list it | add the word to the enum and to `genoarch_interop.abstention` (TH13: it is only an inferred code there, as `ambiguous_mapping`) |

Stage ids for the sub-steps (`amendments.a10_stage_ids()`; a pick of the SB5 author, UNVERIFIED against A10): 5a `reverse_phenotype` (code `ANNOTATION_SPARSE`, A10 reason `input_out_of_domain`), 5b `next_best_test`
(code `NO_ITEM_ABOVE_NOISE`, reason `no_evidence_found`), 6a `assay_intake` (placement `t0_client`; no abstention reason picked). The two new codes are not in `CODE_REASONS` or `INFERRED_CODE_REASONS` of `genoarch_interop.abstention`.

## 3. NextEvidence (TH21, default option a: one shape, kinds added only by owner decision)

Widen `genoarch_reconcile.models_s05.NextEvidence` (and any copy in `genoarch_schema` or the S07 package, UNVERIFIED) as the `amendment_table()` lists: kinds `functional_assay`, `second_allele_search`, `intake_item`;
sources `5a`, `5b`, `6a`, `S07`, `S16`, `S19`; `gain_basis` beside `gain`; a producer's own number in `source_value` with its unit. S07's six kind words are not in S05's closed list: the three RNA words map to
`rna_or_sv_analysis` only through `producers.PROPOSED_S07_KIND_MAP` (UNVERIFIED); `matched_reference_cohort`, `proteomics` and `dna_rna_sample_check` raise until the owner maps them.

## 4. S19 ledger fields for SB5-15 (re-run counting)

A re-run record holds: `case_id`, `run_label` (pattern `[A-Za-z0-9][A-Za-z0-9_.:/-]{0,79}`), `gate_answered`, `gate_digest`, `new_evidence_kinds`, and the ledger holds `n_looks` and `n_reruns`. S19's own ledger has no such fields at this base (UNVERIFIED);
add them there, or keep `looks.LooksLedger` as the record. No alpha spending is built (decision SB5-D7 default).

## 5. S01 export request (SB5-07)

`producers.S01_EXPORT_REQUEST` holds the text of the request to the S01 owner: an outcome table P(outcome | hypothesis) per candidate next phenotype with `n_eff`. Until S01 offers it, `producers.S01EigExport` is the integration shim.

## 6. Row 4g (S04 user evidence)

`intake6a.S04UserEvidencePending` is an integration shim for the pending lane of S04's `user_evidence`. It carries the draft, a citation reference (a lower-case DOI, else a digest of the text) for recognising one assay that
arrives twice (4d candidate and 6a result), and `lane = "pending"`; `confirmed` is the constant false. Acceptance is a person's act in row 4g, which is not built.

## 7. Open defects of `genoarch_reconcile` (IMP27) met and not fixed here

This package does not edit another package, so these stay open (VER13 ids as in the VER13 report; the fix patches were not applied at this base):
VER13-012 `VariantId` rejects MT keys (TH01; this package's `check_r2` accepts them through the interop pattern), VER13-007 free text echoed in messages, VER13-024 `from genoarch_reconcile import reconcile` shadows the submodule,
VER13-002 error text carries input (this package's models hide input in errors), VER13-021 unused constants, VER13-001 missing no-VCF ask in the S05 message (`wording.with_vcf_ask` adds it here), VER13-003 tests that cannot fail.

## 8. Owner acts this package leaves undone (by design)

Signing the contract freeze (`signed_off` stays false), signing the abstention plan (A2 ships fail-closed until a `Signoff` is built from outside), the four assay attestations and `all_results_entered`, accepting a 6a draft in row 4g,
reviewing the 16 messages of the wording register (all `UNREVIEWED`), and clearing the licence of any real source (every status is UNVERIFIED).
