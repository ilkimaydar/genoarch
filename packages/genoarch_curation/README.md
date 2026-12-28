# genoarch_curation

SB4 sub-steps **4b**, **4e**, **4f** and **4g** of the Genoarch platform (specification: "SB4 - Pathogenicity sub-steps 4b 4e 4f 4g"; "S04 - Variant pathogenicity
assessment" is background only and is built elsewhere). **Research use only.** Everything here is research triage of evidence items: it is not a clinical result and
it gives no advice about any person's care. Drafts are drafts: the code never marks a person-entered item as asserted, and the workspace history is append-only.
Every module that can decide returns an abstention with a reason instead of a guess.

| Row | What it does | Module | Main call |
|---|---|---|---|
| 4b | routes non-coding and splice variants by VEP location class, gates score sources by licence lane, applies the published splice cut-offs, opens slots a person fills | `splice.py`, `lanes.py` | `score_variants` |
| 4e | names a dated source for each gene's inheritance pattern and mechanism set, refuses inputs made by S04, S06 and S09 | `mechanism.py`, `snapshots.py` | `combine_genes` |
| 4f | drafts PS2, PM6, PM3, PS4 and passes S16's PP1 and BS4 through, behind gates, and says what a person must still state | `bridge.py` | `bridge` |
| 4g | the curation workspace: accept, change or reject each item with a coded reason, optional second review, replayable hash-chained history | `workspace.py` | `Workspace` |

## Run the tests

From the repository root (no network, browser, GPU or environment variable is needed; the suite takes about twenty seconds on an idle machine). It was run on Python
3.12 and 3.13; the syntax is kept compatible with 3.10, which was not run:

    python -m pytest -q -p no:cacheprovider packages/genoarch_curation
    ruff check packages/genoarch_curation

`conftest.py` puts the four sibling packages on the path. `hypothesis` is optional: without it the property tests are skipped at collection.

## Worked example

`examples/case_syn0420.synthetic.json` (first line `"_header": "SYNTHETIC, not a real person"`) is one invented case with four variants, a tiny pinned score file, two genes, one
phenotype-match statement and one reviewer decision. All names, scores, dates and point values are invented, and the 4f point table is a PLACEHOLDER, not the ClinGen table.
Run it from the repository root:

    PYTHONPATH=packages/genoarch_curation:packages/genoarch_schema:packages/genoarch_interop:packages/genoarch_prov:packages/genoarch_resources \
        python -m genoarch_curation.worked_example packages/genoarch_curation/examples/case_syn0420.synthetic.json

It prints exactly the text below (`examples/case_syn0420.golden.txt`; a test compares the two, and a second test checks that this block equals the file).

```text
SYNTHETIC, not a real person (case SYN-0420)
Research use only. This is research triage of evidence items, not a clinical result, and it gives no advice about any person's care.

4b routing and splice scoring (mode academic_nc, operator profile non_commercial_org, score file pin ok)
  1-200000100-C-T  splice_region  route=splice_scoring evidence: PP3 +1; abstentions: none
  1-200000900-G-A  synonymous     route=splice_scoring evidence: BP4 -1; abstentions: none
  3-300000100-A-C  deep_intronic  route=display_only   evidence: none; abstentions: NO_PREDICTOR_IN_DOMAIN (NONCODING_CLASS)
  3-300000700-T-G  utr5           route=abstain        evidence: none; abstentions: NO_PREDICTOR_IN_DOMAIN (NONCODING_CLASS)
  lane open_only   admits: nothing
  lane academic_nc admits: pangolin, spliceai
  lane byo         admits: alphagenome, pangolin, spliceai

4e mechanism and inheritance source (snapshot 2026-06-01, exact)
  GENE_A: moi AD (CONCORDANT), mechanism set LoF, pvs1_allowed true, pp3_cap none, refused 1, abstentions: none
  GENE_C: moi unknown (UNKNOWN), mechanism set none, pvs1_allowed false, pp3_cap none, refused 0, abstentions: MECHANISM_UNKNOWN

4f case-evidence bridge, first run (no phenotype-match level stated)
  draft PS2 points None status draft gates passed 4 of 5
  needs: A de novo candidate is present, but no phenotype-match level has been stated, so no PS2 or PM6 points were drafted.
4f second run (a person stated level L_mid; the table is a PLACEHOLDER)
  draft PS2 points 2 strength moderate status draft ruleset PLACEHOLDER_NOT_CLINGEN_SVI gates passed 5 of 5

4g curation workspace (policy single)
  before any decision: pending 1, counted 0; message: 1 evidence items await review and are not counted in this classification.
  decision at position 2: rev_A accept PS2 with reason PHENOTYPE_STATED, bound to payload 3125d639918a
  replay at 2026-12-11T00:00:00Z: counted PS2 +2; pending 0; history entries 2
  history chain problems: 0

S04 preview (integration shim, research-triage band, not a clinical result)
  evidence: PM2 +1, PP3 +1, PS2 +2 (curated_draft); total 4; band VUS; points to LP 2, to LB -5
```

How to read it:

1. **4b.** The score file is read only if its size and SHA-256 match the pin. The splice-region variant has a SpliceAI-style score at or above 0.2, so it gets PP3 at Supporting
   (+1); the synonymous one is at or below 0.1, so BP4 (-1). The deep intronic variant is display-only and the 5' UTR variant is out of domain: both abstain with
   `NO_PREDICTOR_IN_DOMAIN`. The lane table shows which sources each licence mode admits; AlphaGenome appears only in `byo`.
2. **4e.** Snapshot 2026-06-01 is chosen as of the case date. GENE_A has one inheritance pattern and a loss-of-function mechanism; its record made by S09 is refused
   (`CIRCULAR_INPUT`). GENE_C has no record, so `MECHANISM_UNKNOWN`: PVS1 is not assigned and the message says a mechanism with a citation can be entered.
3. **4f.** The de novo draft exists but has no points while the phenotype-match level is unstated (4 of 5 gates pass, plus a `needs` line). After a person states level `L_mid`,
   the PLACEHOLDER table gives PS2 +2. The status is `draft` in both runs.
4. **4g.** The draft enters the pending lane and counts for nothing (`PENDING_NOT_COUNTED`). One reviewer accepts it with the coded reason `PHENOTYPE_STATED`, bound to the hash
   of the payload they saw. The replay at the case date counts PS2 +2; the chain verifies.
5. **S04 preview.** PM2 +1, PP3 +1 and the curated PS2 +2 give 4 points: band VUS, 2 points short of LP and 5 above LB (S04's arithmetic, as a shim). A research-triage band, not a result.

## Public interface

Every name in `genoarch_curation.__all__`, grouped by module. Inputs outside their contract raise `ContractError` (field path and code, never the value); a write the workspace
refuses raises `DecisionRefused` with a code from `REFUSAL_CODES` and stores nothing.

| Module | Names |
|---|---|
| `splice` (4b) | `score_variants`, `score_variant`, `code_of`, `ScoreRow`, `PinnedScoreFile`, `import_byo_scores`, `ByoImport` |
| `lanes` (4b) | `DEFAULT_SOURCES`, `SourceSpec`, `admitted_sources`, `refusal_reason`, `lane_table`, `check_against_register` |
| `evaluate` (4b) | `evaluate_splice`, `wilson_interval` |
| `mechanism` (4e) | `combine_gene`, `combine_genes`, `MappingTables`, `SYNTHETIC_TABLES`, `SourceRecord`, `check_source_header`, `diff_tables` |
| `snapshots` (4e) | `snapshot_for` |
| `bridge` (4f) | `bridge`, `explain`, `vus_feed`, `BridgeInput`, `PointTables`, `PLACEHOLDER_TABLES` |
| `workspace` (4g) | `Workspace`, `Decision`, `DecisionLog`, `Item`, `IngestResult`, `make_item`, `replay_log`, `verify_entries`, `entry_hash`, `audit_event`, `cohort_overlaps`, `MemoryAuditSink`, `LogCorrupt` |
| `provenance` | `record_stage`, `is_abstained`, `STAGES` |
| `vocab` | `RUO_NOTICE`, `RULE_DATES`, `DEFAULT_ROUTES`, `DEFAULT_REASON_CODES`, `REFUSAL_CODES`, `PICKS`, `DecisionRefused`, `make_abstention`, `render` |
| `lint` | `needs_lint_ok`, `note_ok`, `screen_note`, `has_sequence_field` |
| `s04_shim` | `strength_label`, `points_tier`, `points_to`, `p_bayes`, `summarise` |
| `shims` | `ContractError`, `S02Gate`, `S03Variant`, `S03Model`, `S16Evidence`, `S16Segregation`, `S20Evidence`, `D4Count`, `Person` |
| package | `__version__` |

## Composition

| Package | Used for |
|---|---|
| `genoarch_schema` | `canonical_json`, `sha256_hex` (every hash here), `identifier_shape` (the note screen) |
| `genoarch_interop` | `is_canonical_key` (every variant key) |
| `genoarch_prov` | `ProvenanceLog` and its hash chain (stage events), `GENESIS_HASH` and `parse_utc_timestamp` (the workspace history uses the same chain convention) |
| `genoarch_resources` | `select_release` and `Resource` (as-of snapshot choice), `Pin` (score-file pin), `LicenceClass` and `Register` (lane table cross-check against the shipped seed) |
| not imported | `genoarch_dag`, `genoarch_connectors`, `genoarch_phenotyping`, `genoarch_gov`, `genoarch_privacy`, `genoarch_qa`: no input of these rows needs them (no governance record, no live call, no phenotype score; `genoarch_privacy.assess` needs a full request, so a small note screen stands in) |

## Integration shims

Each shim reads only the fields that SB4 section 2 names, ignores others, and is replaced by the stage package when it exists (the constructors take plain dictionaries).

| Shim | Stands in for | Where |
|---|---|---|
| `S03Variant`, `S03Model` | S03 shortlist entry and inheritance model (`second_allele_class` follows the SB4 fixtures) | `shims.py` |
| `S02Gate` | S02 `permits` and QC state (accepts the SB4 shape and S02's `abstentions[].code` shape) | `shims.py` |
| `S16Evidence`, `S16Segregation` | S16 origin and segregation block (accepts a flat `origin` or `{proband_origin}`) | `shims.py` |
| `S20Evidence` | the one S20 field 4f reads; the shape of `suggested_evidence` is UNVERIFIED | `shims.py` |
| `D4Count`, `Person` | SB3 4d case counts; the phenotype level and in-trans count a person states | `shims.py` |
| `s04_shim` | S04 section 4.5 points arithmetic (IMP25 builds S04) | `s04_shim.py` |
| `MemoryAuditSink` | SF2 `gov.audit_append` (a sink that raises stops the decision) | `workspace.py` |
| `lint` | the production SG-1 note and `needs` guard (stand-in lints only) | `lint.py` |
| `DEFAULT_SOURCES` | S06 `operator_profile` and the per-source lane facts, cross-checked with the register seed | `lanes.py` |

## Spec conflicts

Where two specifications disagree, this package follows SB4 (its own spec) and accepts both shapes where cheap.

| Where | SB4 says | The other says | Handling |
|---|---|---|---|
| SB4 section 2 `S4fIn` against S02 section 2 | `s02: { permits, state }` | no top-level `state`; `verdict` and `abstentions[].code` | `S02Gate` takes both |
| SB4 section 4 (4f) against S16 section 2 | `origin` is a value | `origin: { proband_origin }` | `S16Evidence` takes both |
| SB4 section 5 (row 4b) against S04 section 5 | `PREDICTOR_DISCORDANT` resolves with `licence_mode_change` | resolves with PS3 or BS3 evidence | SB4's token kept; S04's wording is shared |
| SB4 section 2 `byo_scores` against section 4 and test A3 | row has `variant, tool, version, annotation, build, delta_max` | every score row names a transcript | a BYO row needs a `transcript` (pick) |
| SB4 section 2 `s03: { model, phase? }` against section 4 (PM3) | no second-allele class | PM3 needs the second allele's class | `second_allele_class` read from the SB4 fixtures' shape or S20 |
| SB4 section 2 `moi_state` against section 7 | one value per gene | `moi_state` per disease | both are output (`moi_state` and `by_disease`) |
| SB4_examples fixture `sb4_4g_events.json` against the Shield field-name rule | payload field `citation_key` | names holding `key` are screened | the package uses `citation_ref`; the copied fixture keeps the original name |

## Package picks (not in the specification)

| Pick | Why |
|---|---|
| N_TRANS_MISSING | need code for a PM3 draft whose in-trans count is not stated; the specification names no code (the reference script leaves points empty without a need) |
| SEGREGATION_ORIGIN_CONFLICT | block code when S16 returns PP1 or BS4 for a de novo candidate; SB4 section 4 says no PP1 is drafted then, and a contradiction must not pass silently |
| empty resolves_with | RULE_NOT_YET_PUBLISHED, CIRCULAR_INPUT, SOURCE_SCHEMA_CHANGED, SECOND_ALLELE_UNCLASSED, GATE_IDENTITY, GATE_PERMITS: section 5 names no token |
| message wording | RULE_NOT_YET_PUBLISHED, BYO_PROVENANCE_MISSING, MOI_CONFLICT, CIRCULAR_INPUT, SOURCE_SCHEMA_CHANGED, SECOND_ALLELE_UNCLASSED, GATE_IDENTITY, GATE_PERMITS: texts not given |
| action states | the state table of the 4g workspace (which action is allowed in which state) is a design pick; the reference script checks only four rules at write time |
| AUDIT_APPEND_FAILED | write-time refusal when the injected audit sink raises; SB4 section 7 says the decision is not stored |
| CLOCK_SKEW and SEQ_CONFLICT | write-time refusals for SB4 section 7 (clock skew; two tabs on one item), named here |
| BYO transcript | a BYO row must carry a transcript, because the contract row has none and A3 asks every score row to name one |
| delta range | a delta score outside 0 to 1 is refused at import; SpliceAI delta scores lie in that range, other tools are UNVERIFIED |
| gate names | the names of the gates in `gates: [{gate, ok}]`; section 8 C1 names the five (identity, contamination, permits, origin, level) |
| lint | the note and needs lints are stand-ins for the production SG-1 guard (SB4 section 12 G2, G3) |

## What is not built

| Task | Status | Why, and what is needed |
|---|---|---|
| SB4-01 | PARTIAL | Shared types, closed enums and validators are built (`vocab`, `shims`, `lint`). The edits to S04 `gene_context` and `user_evidence` are not made: S04 is IMP25's; `to_s04` and `s04_shim` show the payload this package would hand over. |
| SB4-02 | BUILT | Location router (`DEFAULT_ROUTES`), non-coding classes, MANE transcript and build match, domain gate (`NO_PREDICTOR_IN_DOMAIN`). |
| SB4-03 | PARTIAL | BYO importer, both-enum licence-lane gate and pinned score-file reader (`genoarch_resources.Pin`) are built on a SYNTHETIC file layout. The real score-file layout and terms are UNVERIFIED (LICENCE, OWNER D2): an owner or a later wave supplies a read and pinned file. |
| SB4-04 | PARTIAL | W23 cut-offs, the three slots and the overlap guard (`OVERLAP_REVIEW`) are built. The EL22 tables are not transcribed (the specification read only the abstract); a person must transcribe and diff them. |
| SB4-05 | PARTIAL | Lane table with register cross-check, and the harness skeleton with Wilson intervals on SYNTHETIC labels. The ClinVar truth set is not built (needs a download; RT01-017). |
| SB4-06 | NOT BUILT | OWNER D3 and LICENCE: optional AlphaGenome and Pangolin adapters need a service or weights terms read by a person. The lane table already lists both. |
| SB4-07 | PARTIAL | Term mapper (`MappingTables`), header check and table diff are built. No G2P snapshot reader: LICENCE and OWNER D4; the real columns are UNVERIFIED. |
| SB4-08 | BUILT | Combiner, `CIRCULAR_INPUT` firewall, outputs shaped as `S4eOut` for S04, S05 and S09 (the consumers are not wired here). |
| SB4-09 | PARTIAL | As-of snapshot views and tests B1 to B4 are built. The weekly job and the concordance study need live snapshots (S20-07) and are not built. |
| SB4-10 | BUILT | Input adapters and gates for S02, S03, S16, S20 and 4d as integration shims (packages for these stages now exist under `packages/`: `genoarch_variants` for S02, `genoarch_annotate` for S03, `genoarch_pedigree` for S16, `genoarch_svcnv` for S20 and `genoarch_mito_validity` for 4d; this package imports none of them). |
| SB4-11 | PARTIAL | PS2 and PM6 drafts with five gates are built. The SVI table is not transcribed (OWNER D5); `PLACEHOLDER_TABLES` holds invented numbers. |
| SB4-12 | PARTIAL | PM3 and PS4 drafts are built; the PS4 conversion is an injectable function, not transcribed (Rowlands 2024 not read here). |
| SB4-13 | PARTIAL | PP1 and BS4 pass-through, `vus_feed` and tests C1, C2, C3 and C5 are built. C4 needs a second human author to label 40 cases: not built. |
| SB4-14 | BUILT | Item and decision schema, state machine, pending lane, as-of replay. |
| SB4-15 | PARTIAL | Audit append through a shim sink, `reviewed_by` edges as data, single and two-person policy (defaults per OWNER D6 and D7, option (a)). The SL08 crosswalk is only an overlay stand-in; the edge shape is UNVERIFIED. |
| SB4-16 | PARTIAL | The data a review screen shows (`review_view`: evidence first, nothing preselected, coded reasons, notice). No interface: a browser item. |
| SB4-17 | BUILT | Citation, variant and criterion dedupe, cohort overlap, ingestion of `(id, kind, payload)` candidates; the producers' own adapters belong to those rows. |
| SB4-18 | NOT BUILT | OWNER D8 and LICENCE: the VA-Spec sidecar and seqr and Scout export stubs need the exchange formats read and their terms checked. |
| SB4-19 | BUILT | Tests D1 to D7, and the write-time refusals, in `tests/test_workspace.py`. |
| SB4-20 | PARTIAL | README, worked example, golden file and the copied SB4_examples fixtures run in the package suite. The CI workflow and the licence-register updates are shared files (OWNER D9). |

UNVERIFIED in this package: the real SpliceAI, Pangolin and AlphaGenome score-file layouts and terms; the real G2P column names and vocabulary; the ClinGen SVI point tables for PS2, PM6
and PM3; the PS4 likelihood-ratio conversion; the Ellingford 2022 recommendation tables (only the abstract was read by the specification); the shape of S20 `suggested_evidence`;
the shape of a `reviewed_by` edge; whether the reason list equals S17's list; that the reference script's hash formula matches S17's (this package uses the `genoarch_prov`
convention instead). The point tables in this package are PLACEHOLDERS and the score file is SYNTHETIC.

## Limits

A hash chain proves integrity since an anchor, not truth, and a cut-off tail is seen only through an anchor kept elsewhere. The workspace takes every time from its caller and reads
no clock. Notes stay in an overlay: the history keeps only their SHA-256. The lint functions are stand-ins for the production guard. Nothing here is calibrated: every output
carries a risk-ledger entry with guarantee `none`.
