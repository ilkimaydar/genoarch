# genoarch_routing_ext

Research use only. Drafts, counts and checklists for a person to review. Nothing here submits, sends, fetches, schedules or saves anything, no function reads a
clock, and no test needs a network, a browser, a GPU or an environment variable. Status: DRAFT, author-run tests only (no second-agent check).

The package extends `genoarch_routing` (Step 8, specifications S08 and SB7) with the tasks that the first build left out because they wait for an owner decision
or a licence reading. It composes by import (`genoarch_routing`, `genoarch_schema`, `genoarch_gov`, `genoarch_privacy`, `genoarch_report`, `genoarch_pedigree`,
`genoarch_interop`, `genoarch_prov`); nothing is copied from them.

## What is built, and under which default

Each row below is built under the specification's recommended default and every output carries a `default_assumed` entry with the label `DEFAULT_ASSUMED` and the
decision id; a policy that holds another value reads `CALLER_SET` instead. The owner has not decided any of them. The choice lives in one frozen settings object
(module `settings`); a test per object shows that another value changes the output.

| Task | Module | Label and decision id | Default (settings object) | Not built |
| --- | --- | --- | --- | --- |
| S08 task 2, attestation store | `attestation_store` | DEFAULT_ASSUMED D-S08-1, OD-048 | the signed-in investigator attests (`AttestationPolicy`) | counsel and IRB review of the wording |
| S08 task 10, alert notices | `alerts` | DEFAULT_ASSUMED, no id named (UNVERIFIED) | in-app notice, email only as a draft (`AlertPolicy`) | delivery: no email provider or DPA |
| S08 task 11, curator worksheet | `curator` | DEFAULT_ASSUMED, no id named (LICENCE, UNVERIFIED) | blank worksheet, SOP unread (`CuratorPolicy`) | any score, tier or class |
| S08 task 14, withdrawal drafts | `withdrawal` | DEFAULT_ASSUMED OD-144, OD-013 | mark by the user's word and notify (`WithdrawalPolicy`) | counsel-approved wording |
| SB7-03, ClinVar table | `clinvar_table` | DEFAULT_ASSUMED SB7-D1, SB7-D2, SB7-D3 | template from a fixture, class copied from a sign-off (`ClassSourcePolicy`) | the real template (UNVERIFIED) |
| SB7-04, deposit gates | `deposit_gates` | DEFAULT_ASSUMED SB7-D1, SB7-D2 | ClinVar only, new scope `repository_deposit` (`TargetPolicy`, `ScopePolicy`) | any submission |
| SB7-06, archive checklists | `archive_checklists` | DEFAULT_ASSUMED SB7-D1 | held until a person records reading the terms | field lists (UNVERIFIED) |
| SB7-07, cohort intake | `cohort_intake` | DEFAULT_ASSUMED SB7-D4 | local, single account (`CohortPolicy`) | hosted pooling |
| SB7-09, tool tables | `tool_importers` | DEFAULT_ASSUMED SB7-D4 | tables only, columns are placeholders (`ImporterPolicy`) | running any tool |
| SB7-13, match worksheet | `match_worksheet` | DEFAULT_ASSUMED SB7-D6 | one folded record per reply (`WorksheetPolicy`) | the SL08 record (shim) |
| SB7-17, reclassification monitor | `reclass_monitor` | DEFAULT_ASSUMED SB7-D7 | release slice R2 (`ReclassPolicy`) | a release feed |

SB7-10 (the evidence ledger) was already built in `genoarch_routing` and is not repeated.

## Public API

| Name | What it does |
| --- | --- |
| `AttestationStore`, `HumanSession` | append-only attestation rows; a person attests and revokes, a key or service session is refused (the application must build the session from a real login; this package cannot check one) |
| `share_consent`, `audit_flags`, `wording_hash` | the model `genoarch_routing` reads, a review flag for many attestations in a day, the wording hash |
| `run_look`, `make_notice`, `digest_notices` | one look of a watch, the notice text (drafts, never sent), the weekly digest |
| `build_worksheet`, `record_reviews`, `progress` | the curator worksheet and the only fields a person may record |
| `withdrawal_guide`, `data_sharing_notice`, `render_text`, `apply_withdrawal` | the draft texts and the withdrawal action |
| `gated_deposit`, `package_validity`, `sf3_check`, `from_s17_signoff`, `NoEgress` | the gates, the validity check of a built package, the privacy check, the S17 sign-off adapter, the no-egress guard |
| `write_clinvar_table`, `load_template`, `template_hash` | the table draft on a hash-checked template |
| `build_checklists`, `check_files` | archive checklists and the genotype-file-name check |
| `intake`, `run_intake_and_test`, `qualifying_hits`, `related_pairs` | cohort intake, the native 8e test, relatedness flags |
| `import_table`, `summarise` | read a tool table, apply the declared multiplicity step |
| `worksheet`, `best_match_average`, `make_synthetic_null` | the match worksheet fields, the similarity, a SYNTHETIC null for tests |
| `monitor`, `signed_from_s17` | compare signed variants across ClinVar pins |
| `wording_findings`, `scan_words` | the scope-guard scan used by the tests |

## Worked example

`examples/walkthrough_ext.synthetic.json` holds invented inputs (it starts with `synthetic_notice`). Run it from this directory:

```bash
PYTHONPATH=.:../genoarch_routing:../genoarch_schema:../genoarch_interop:../genoarch_gov:../genoarch_prov:../genoarch_privacy:../genoarch_report:../genoarch_qa:../genoarch_dossier:../genoarch_pedigree \
  python -m genoarch_routing_ext.walkthrough examples/walkthrough_ext.synthetic.json
```

(The sibling packages are in this repository; the `PYTHONPATH` above puts them on the path without installing anything, and the tests add the same folders through
`conftest.py`. Needs pydantic and numpy. A test runs this command as written.)

The output is byte-identical to `examples/walkthrough_ext.golden.txt` (a test holds this, and holds the block below equal to the golden file):

<!-- walkthrough:start -->
```text
SYNTHETIC, not a real person
Research use only. Drafts and counts for a person to review; nothing is submitted, sent or fetched.

[1] S08 task 2, attestation store (DEFAULT_ASSUMED D-S08-1, OD-048)
  signed-in investigator: accepted=true, live today=true
  api-key session: accepted=false, refusal=not_a_human_session

[2] SB7-03 and SB7-04, ClinVar table draft behind the gates (SB7-D1, SB7-D2, SB7-D3 DEFAULT_ASSUMED)
  gates: target=pass, attestation=pass, governance=pass, privacy=pass, signoffs=pass, build=pass
  draft file ext_clinvar_draft.synthetic.tsv (4 lines), held back: SYNTHG3 3:g.3000400G>A (signoff_missing)
  connection attempts during the build: 0, submitted: false, template terms: UNVERIFIED
  same input, record without a level-2 attestation: DENIED (consent_missing), refusal event: true

[3] SB7-06, archive checklists (no archive terms recorded as read)
  status=SKIPPED, held=dbgap_metadata, decipher_checklist, ega_metadata, reason=terms_not_read_by_person

[4] SB7-07, cohort intake for 8e (SB7-D4 DEFAULT_ASSUMED: local_single_account)
  families in: 36 of 40, related pairs flagged: cr_000001/cr_000002 first_degree
  genes passing the declared multiplicity step: SYNTHG1

[5] SB7-09, table from an external tool (columns UNVERIFIED)
  rows read: 6, rows rejected: gene_symbol_invalid, p_not_in_unit_interval, duplicate_gene
  passing: SYNTHG1 (bonferroni over 18000 tested genes)

[6] SB7-13, match worksheet (SB7-D6 DEFAULT_ASSUMED: fold; null of 2000 synthetic profiles)
  m2 tier 2, percentile 86.5, similarity 1.83333, missing: none
  m5 tier 2, percentile 86.5, similarity 1.83333, missing: none, duplicate of m2
  m1 tier 2, percentile 58.4, similarity 1.66667, missing: none
  m3 tier 3, percentile None, similarity None, missing: phenotype, inheritance, variant
  m4 tier 4, percentile 41.7, similarity 1.5, missing: none

[7] SB7-17, reclassification monitor (SB7-D7 DEFAULT_ASSUMED: R2)
  pins compared: 71, 72, 73, events logged locally: 3
  vr_mhinmbdkbjhn changes=1 flip_flop=false differs_from_signoff=true
  vr_mgijpoojoaac changes=2 flip_flop=true differs_from_signoff=true

[8] S08 task 10, notices and look budget (NO_ID_S08_10_EMAIL_PROVIDER_DPA DEFAULT_ASSUMED: channel inapp, digest per iso_week)
  alert abstain_to_answer: fire=true, looks left 35, notice sent=false, label: Automated notice. Research use only.
  replay mismatch: status=ABSTAINED, notice kind watch_paused

[9] S08 task 11, curator worksheet (NO_ID_S08_11_CLINGEN_SOP_LICENCE DEFAULT_ASSUMED, UNVERIFIED SOP)
  rows: 2 (genetic, context), all not_started, no points or tier computed

[10] S08 task 14, withdrawal (OD-144, OD-013 DEFAULT_ASSUMED)
  guide: DRAFT. Legal review pending (OD-013). Not reviewed by counsel or an ethics body.
  attestation live after withdrawal: false, consent event: withdrawn on 2026-12-23
  exp_synth_1: user_says_sent -> withdrawn by_users_word, warning: Data that were already shared may be irretrievable.
  exp_synth_2: prepared_not_sent -> withdrawn by_users_word
```
<!-- walkthrough:end -->

Reading it: an investigator signed in as a person attests (section 1); the deposit draft is built only after the target, attestation, governance, privacy and
sign-off gates pass, makes no connection attempt, and holds back an item that has no sign-off (section 2); a record without a level-2 attestation is denied and
gives a refusal event; archive checklists wait for a person to record reading each archive's terms (3); related families are flagged and the gene results do
not change (4); a tool table is read with placeholder columns and the declared multiplicity step is applied (5); the match worksheet ranks pasted replies by
tier and by a percentile against a SYNTHETIC null of 2,000 profiles (6); the monitor reports a flip-flop without printing a variant or a label (7); a look
that finds a replay mismatch pauses the watch with a notice, never silence (8); the curator worksheet is blank and computes nothing (9); a withdrawal ends the
attestation and marks exports by the user's word, with the warning that shared data may be irretrievable (10).

## Integration shims

These stand in for outputs of other steps that are not in the repository in a usable shape. They are type hints named after the stage (module `shims`); the
functions that take them check their own input. The report lists them in a table of the same name.

| Shim | Stands in for | Where |
| --- | --- | --- |
| `S03Hit` (de novo, filters passed) | the S03 output; "qualifying" is an IMP66 reading | `cohort_intake` |
| `S16KinshipPair` (`a`, `b`, `kinship`) | the S16 and Step 2 relatedness rows | `cohort_intake` |
| `S01SimilarityTables` (`ic`, `ancestors`) | a pairwise Resnik call that `genoarch_phenotyping` does not ship | `match_worksheet` |
| `SL08MatchRecord` | the SL08 task 15 reply record; its shape is not in the repository (UNVERIFIED) | `match_worksheet` |
| `S19ReportedVariants` | `{variant id: signed class}` | `reclass_monitor` |
| ClinVar release tables | a release feed (not built) | `reclass_monitor` |
| the template record | SB7-01, a person's task | `clinvar_table` |
| `from_s17_signoff` | the real S17 `SignOff` has no gene, so the caller names it | `deposit_gates` |

## UNVERIFIED

The archive templates and field lists, the archive terms, the ClinGen SOP and its licence, the real column layouts of the four tools, the email provider and DPA,
the wording of every legal-facing text, the default relatedness classes, the null size 2,000 and the tier lines (the specification's own "my pick" values) and
the symmetric form of the similarity are not read or not checked here. Each is written as UNVERIFIED where it appears. The minimum null size of 100 profiles
(`MIN_NULL_SIZE`; below it the match worksheet abstains with `null_too_small`, VER22-032) is an IMP87 pick that the specification does not give (UNVERIFIED). So is the shape of an ethics reference (VER22-033: letters, digits and `. _ / -`, at most
64 characters, no space; real formats differ by institution). The words that go with these two picks are picks too (UNVERIFIED). `null_too_small` and the refusal code `ethics_ref_not_a_reference` are in no specification;
OWN05-345 holds the open owner question about them and the default taken (they stand as picked); the row is still open. The next-step token `larger_null` is in no specification; a note of register row OWN05-345 (column v4_note) lists it beside `null_too_small`.

## What this does not do

It does not diagnose, advise on care, call a variant, or say that anything is safe. A label in a table is the text a person signed, copied unchanged. It does
not register, sign up, accept terms, submit, send, poll a node, run a tool or fetch a release. A refusal is never reported as an absence of risk.

The attestation row has no archive id yet (VER22-006; the register row OWN05-176 is open), so the store cannot tell one attestation per package from one per archive. The default
`new_scope` is built as one attestation per package.

## Tests

```text
python -m pytest -q -p no:cacheprovider packages/genoarch_routing_ext
```

The suite runs in a few seconds, holds hypothesis at 50 examples with a fixed derivation, refuses connections inside every test, and needs nothing installed
beyond `pydantic`, `numpy` (through `genoarch_routing`) and `pytest` (`hypothesis` is optional; its tests are skipped without it). More detail and the proposed changes to shared files are in
`docs/impl/IMP66/`.
