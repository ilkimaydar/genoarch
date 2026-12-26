# genoarch_routing

Step 8 unsolved-case routing (S08) with the sub-steps 8d to 8h (SB7), as a library of pure functions. **Research use only.** Every output is a draft or a
count for a person to read: nothing is submitted, deposited, sent or fetched, no function opens a connection, and no function reads a clock (dates and
timestamps are arguments). Version 0.1.0, Python 3.10 or newer, built offline.

Specifications: `plan/stages/S08 - Unsolved-case routing.md` and `plan/stages/SB7 - Unsolved-case routing sub-steps.md` (sections are cited in the code).

## What it does

| Area | What the code does | Spec |
|---|---|---|
| Routing rules (`route_case`) | From the state of an unsolved case to the next routes: watch, export files, dossier, next-evidence requests, matchmaking options, deposit draft, cohort test, match triage, yield counts, trigger registry. Eleven rules, each route names its section and, when blocked, the closed reason and what resolves it. No score ranks routes. | S08 1, 4, 5; SB7 4, 5 |
| Consent gate and exports (`run_export`) | Level 1 (HPO terms and gene symbols) by default; level 2 only with a live attestation. Builds a Phenopacket (through `genoarch_interop`), an MME patient body and a GeneMatcher body (test mode, at most 10 genes). The person types the contact fields. Files hold no case id. | S08 4.1, 4.2, 5 (i) |
| Dossier (`build_dossier`) | Informal evidence inventory in seven categories, no points, no tiers, OMIM never consulted, "novel at date D" from as-of pins. | S08 4.5 |
| Watch and dated pins (`watch`) | As-of pin selection (undatable resources refused), pin diff, dirty-stage planner, local watch match, look budget `alpha_case / horizon_looks`, alert policy ("watch paused", never silence). | S08 4.3, 4.6, 6, 7 |
| Release-delta attribution (`attribute_release_delta`) | Exhaustive minimal sufficient sets for at most 8 changed pins (at most 255 replays), greedy reduction above that, necessary pins, chronological flip, code-only replay, integrity check, unattributable list. | S08 4.4 |
| Look-correlation evaluation (`ar1_false_alert_rate`) | Seeded synthetic AR(1) null: how often a no-signal case alerts at least once in 36 looks, checked against the figures recorded in the spec (independent looks 0.5175 at 0.02; Bonferroni 0.0494 down to 0.0057). A toy null, not replay data. Also the metric arithmetic of S08 section 8 that needs no replay data (`alert_burden`: alerts per 1,000 case-cycles; `permuted_null_report`: the share of permuted-label null cases that alert in 36 looks, beside the 5% target, which is a target and not a measurement; `permute_labels`: the seeded permutation). They take a run's alert records as input; the permuted replay that makes the records (backlog 12) is not built. | S08 5, 8; backlog 13 (synthetic part) |
| 8d deposit draft (`build_deposit_package`) | Draft table from active human sign-offs, byte-for-byte class strings, held-back list, loss manifest, person-only checklist, `submitted: false`; refuses without a live `repository_deposit` attestation. | SB7 4 8d, checks D1 to D7 |
| 8e cohort test (`run_cohort`) | Poisson upper tail for de novo counts, Bonferroni or BH over the declared gene count, neutral-variant ratio check, `cohort_too_small` abstention, `<5` suppression in the summary export. numpy only. | SB7 4 8e, E1 to E7 |
| 8f yield (`Ledger`, `run_yield`) | Append-only local ledger, counts, the two bounds, stalled-stage tally, counts-only CSV. "Not reported" is never counted as unsolved. | SB7 4 8f, F1 to F7 |
| 8g match triage (`triage_matches`) | Tiers by rule, duplicates by payload hash, disclosure gate on drafts, fixed templates, outcome log by gene. No outbound call. Third-party contact details in a pasted reply are never read into a row, a draft or the log (pinned by `tests/test_match_contact_local.py`; SB7-14). The stored class label on the local reply record belongs to the SL08 store, which is not part of this package. | SB7 4 8g, G1 to G7 |
| 8h trigger registry (`run_triggers`) | Idempotent event ids, consent disarm, ranked proposals (all `open`), ISO-week digest, S19 restart map, local reclassification comparator. | SB7 4 8h, H1 to H8 |

## Worked example

`examples/walkthrough.synthetic.json` is one invented case (its first line says `SYNTHETIC, not a real person`). From the package folder:

```bash
PYTHONPATH=.:../genoarch_schema:../genoarch_interop:../genoarch_gov:../genoarch_prov \
  python -m genoarch_routing.walkthrough examples/walkthrough.synthetic.json
```

(The sibling packages `genoarch_schema`, `genoarch_interop`, `genoarch_gov` and `genoarch_prov` must be importable; the `PYTHONPATH` above does that without installing anything, and the tests add the same folders through `conftest.py`. Needs pydantic and numpy.)
The output below is `examples/walkthrough.golden.txt`; a test fails if this block and the file differ.

<!-- walkthrough:begin -->
```text
SYNTHETIC, not a real person. One invented case with placeholder gene symbols and identifiers; the contact fields are placeholders to be typed by a person at export. Input for genoarch_routing.walkthrough. Nothing here was sent anywhere.
Research use only. Drafts and counts for a person to review; nothing was submitted, deposited or sent.

1. Routing plan (18 routes; nothing runs by itself)
   R02 export_phenopacket: proposed
   R02 export_mme: proposed
   R02 export_genematcher: proposed
   R03 novel_gene_dossier: proposed
   R04 watch_reanalysis: proposed
   R05 next_evidence: proposed
   R05 next_evidence: proposed
   R05 next_evidence: proposed
   R06 matchmaking_mme: proposed
   R06 matchmaking_genematcher: proposed
   R07 deposit_clinvar_table: proposed
   R07 deposit_ega_metadata: deferred
   R07 deposit_dbgap_metadata: deferred
   R07 deposit_decipher_checklist: deferred
   R08 cohort_discovery: proposed
   R09 match_triage: proposed
   R10 yield_tracking: proposed
   R11 trigger_registry: proposed
   by state: deferred=3, proposed=15

2. Export files, level 1 (status ANSWERED; files are for a person to review and submit in the node's own page)
   phenopacket: exp_eflnnpcioemaglmg sha256:471f9741197b
   mme: exp_eflnnpcioemaglmg sha256:f3f9c6002660
   genematcher: exp_eflnnpcioemaglmg sha256:a3984f3b0c65
   leaves: terms=3 genes=SYNTHG1 variants=0
   held back by settings: absent terms; variants (level 2 only); genes of candidates that are not plausible
   level 2 without a live attestation: DENIED (consent_missing)

3. Evidence inventory (ANSWERED)
   Informal evidence inventory. Not a ClinGen classification. No points, no tier.
   gene SYNTHG1, counts case_level=1, context=1
   gap: No second unrelated proband.
   gap: No segregation data: parents not sequenced.
   gap: No functional assay.

4. Release attribution on a toy replay (exhaustive, 3 replays)
   minimal sets [[57]], necessary [57], first flip 57

5. Deposit draft (ANSWERED)
   rows 2, held back 1, submitted false
   checklist owners: person

6. Cohort test (ANSWERED, 36 families in, 4 excluded)
   significant after bonferroni over 18000 genes: SYNTHG1

7. Yield counts (ANSWERED)
   solved=5, unsolved=6, in_progress=3, other_final=1, not_reported=5; Counts entered by researchers. Not a performance estimate.

8. Match triage (ANSWERED, outbound calls 0)
   order m1:tier1, m2:tier2, m5:tier2, m3:tier3, m4:tier4

9. Trigger registry (ANSWERED)
   proposals: SYN-0001->S01, SYN-0002->S03, SYN-0003->S04, SYN-0004->S03 (all open; none started)
```
<!-- walkthrough:end -->

The contact fields in the input are placeholders (`CONTACT_NAME_TYPED_AT_EXPORT`): the person types the real ones in the node's own page. Steps 5 to 9 read the
copied SB7 fixtures in `tests/fixtures/sb7`.

## Public API

| Name | Kind | Purpose |
|---|---|---|
| `route_case(RoutingState)` | function | Routing plan, sealed with `output_hash` |
| `run_export(S08Input, on=, hpo_version=, created=, contact=, submitter=)` | function | Files plus the S08 envelope, or DENIED |
| `build_payload`, `export_gate`, `what_leaves`, `generalise_terms` | functions | Payload, gate, what-leaves diff, HPO generalisation by an injected parent map |
| `build_mme_patient`, `build_genematcher_submission` | functions | The two matchmaking bodies (contact typed by a person) |
| `attestation_is_live`, `gov_export_decision`, `gate_allows` | functions | Attestation liveness; the `genoarch_gov` export decision |
| `build_dossier`, `is_retired` | functions | Informal evidence inventory |
| `pins_as_of`, `asof_output`, `diff_pins`, `dirty_stages`, `match_watch`, `LookBudget`, `per_look_alpha`, `alert_decision`, `transition_of` | functions, class | Dated knowledge, watch, look budget, alert policy |
| `attribute_release_delta`, `minimal_sufficient_sets`, `greedy_minimal_set` | functions | Release-delta attribution |
| `ar1_false_alert_rate`, `normal_isf`, `independent_looks_false_alert`, `alert_burden`, `permuted_null_report`, `permute_labels` | functions | Look-correlation evaluation, its analytic reference and the replay-free metric arithmetic |
| `build_deposit_package`, `package_state`, `check_hgvsg`, `refuses_genotype_files`, `render_table`, `scan_canaries` | functions | 8d |
| `run_cohort`, `poisson_sf`, `bonferroni_adjust`, `bh_adjust`, `suppress` | functions | 8e |
| `Ledger`, `run_yield`, `tally` | class, functions | 8f |
| `triage_matches`, `percentile_rank`, `tier`, `render_draft`, `beyond_export` | functions | 8g |
| `run_triggers`, `ingest`, `make_event`, `event_id`, `rank_proposals`, `weekly_digest`, `detect_reclassifications` | functions | 8h |
| `log_refusal`, `refusal_event` | functions | One refusal event per ABSTAINED or DENIED output, for `genoarch_prov` |
| `make_abstention`, `envelope`, `seal`, `verify_hash`, `scope_lint`, `RoutingError` | helpers | Contract wording, hashing, stand-in lint |

Composition by import: `genoarch_schema` (hashing, identifier screen, `CaseSpec`, `TriageConfig`), `genoarch_interop` (Phenopacket export, HGVS gate, export id),
`genoarch_gov` (`gov.check` for the export action), `genoarch_prov` (refusal events). Not imported, and why: `genoarch_resources` (its `select_release` needs
`Resource` rows; S08 pins are five-field records), `genoarch_connectors` (nothing here calls a service), `genoarch_phenotyping` (the 8g percentile is an input),
`genoarch_privacy` (the SF3 `assess` call needs a reference corpus), `genoarch_dag`, `genoarch_qa`.

## Integration shims (marked so the integration agent can replace them)

Each integration shim stands in for a stage that has no package yet; each is a plain input record, not a copy of another package.

- `RoutingState` (routing.py): the case state that S05 and S06 would supply, as counts and flags.
- Evidence items and the nominated-candidate rule (dossier.py): items from S03 to S06 arrive as records; the first nominated candidate gets the dossier.
- `rule_passed` in `alert_decision` (watch.py): whether a changed answer passes S05's calibrated rule at the per-look level.
- `percentile` on a match (matches.py): S01's similarity against a pinned null of 2,000 random disease profiles; `percentile_rank` is the pure helper.
- Sign-offs (deposit.py): S17 `SignOff` records as dicts with `signoff_id`, `subject`, `acmg_class`, `actor_type`, `status`.
- Cohort family records (cohort.py): the S16 and S03 outputs, as the SYNTHETIC 8e input writes them.
- Event sources (triggers.py): phenotype, pedigree, assay, method-version and report-age events arrive as event records.

## What this package does not do

- It does not submit, deposit, send, fetch or schedule anything, and it does not start a re-run: proposals have the state `open` until a person changes them.
- It does not classify a variant, name a disease, advise on treatment or dose, or rank routes by a learned score.
- It does not read real data in its tests: every fixture and example is SYNTHETIC and says so.
- Not built (OWNER, LICENCE, network or data needed): the real archive templates (SB7-01, SB7-06), the curator worksheet, hosted watch and public delta feed,
  notice delivery, the Crossref retraction check, the MME and GeneMatcher live tests, the Phenopacket Store replay benchmark, and the legal memo.

## UNVERIFIED

- Archive template columns: the draft table uses placeholder columns and says so (template pin 90, version label `UNVERIFIED`).
- The thresholds 30 families, 5-cell floor, tier lines 90 and 50, alpha split `alpha_case / horizon_looks` are the specifications' "my pick" values; none was calibrated.
- `package_id` derivation (8 hex characters of the canonical hash of target and files) and the restart stages for pedigree change, assay result, retraction and
  reminder are IMP29 picks, because the specification gives examples only.
- "A CSV of only suppressed cells ships headers and a notice" is read as: header, one notice line, and the suppressed rows.
- Whether `genoarch_interop.convert_to_abstention` should map the S08 reasons: not wired; the S08 and SB7 abstention shape is kept as written.
- The stand-in lint (`scope_lint`) is lexical; the production guard (V04 SG-1) is not in this repository.

## Spec conflicts found (the package follows the S08 and SB7 wording)

1. `PinRef.resource` (S08 section 2) against `genoarch_schema.PinRef.resource_id`; `to_schema_pinref` converts.
2. `case_id` free text such as `SYN-0001` against `CaseSpec.case_id` pattern `case_[0-9a-z]{8,26}`; a pseudonym is derived from a hash for the export.
   Since VER13-009 `S08Input.case_id` must be a plain token (letters, digits, `_` and `-`, at most 64) with no personal-identifier shape, and a candidate of the
   routing state and a qualifying hit of 8e must have the shape of a gene symbol. `Candidate.gene_symbol` of the contract stays free so that the export gate can
   deny it with `identifier_detected` (S08 section 5 (i)); the 8d held-back list and the 8g reply fields do not yet check the shape.
   Both limits, the gene symbol at most 31 characters and the case token at most 64, are this package's own picks, not specification values: they are UNVERIFIED,
   and the owner row OWN05-345 holds the open question about them and the default taken.
3. The examples write HGVS genomic strings as `7:g.1000200G>A`, which `genoarch_interop.gate_hgvs` refuses (no accession); `check_hgvsg` accepts the A10 pattern or a keyed `NC_` string.
4. `genoarch_gov` attestation scopes cover levels 1 and 2 only; SB7 proposes `repository_deposit`.
5. The fixtures' `output_hash` values use Python `json.dumps`; this package hashes with the canonical JSON of `genoarch_schema`, so hashes differ and fields are compared.
6. The abstention shape of S08 (plus SB7 `resolves_with`) against `genoarch_schema.Abstention` (enum reasons, list `resolves_with`).
7. The `missing` list of an 8g row: the fixture lists all three fields only when all are absent; the rule is written that way.
8. SB7 section 5 gives `consent_missing` two wordings (export and deposit); both are kept under two template keys.
9. The example R1 dossier lists two gaps and the R0 dossier three for the same counts; the R0 rule is applied to both.
10. The 8h fixture prints the digest of one case; this package prints one per case.
11. Two example files (MME patient, GeneMatcher submission) hold an address-shaped contact string; they were not copied and placeholders are used.

## Tests

```bash
python -m pytest -q -p no:cacheprovider packages/genoarch_routing
```

No network, browser, GPU or environment variable is needed. `tests/test_no_network.py` compares the loaded modules of a fresh interpreter before and after
importing the library. Fixtures in `tests/fixtures` are copies of the specification example folders and keep their SYNTHETIC headers.
