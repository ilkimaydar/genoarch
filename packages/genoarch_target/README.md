# genoarch_target

Step 9 of the Genoarch platform: **target assessment (S09)** with the sub-steps **9a to 9d (SB9)**. Status: draft, built by IMP39 on branch
`impl-imp39-2026-12-25` (cut from `fix06-shield-2026-12-25`). Specs: `S09 - Target assessment.md` and `SB9 - Target assessment sub-steps 9a-9d.md`.

**Research use only.** This step informs research questions. It recommends no therapy, gives no dose, designs no compound, and makes no diagnosis or clinical
classification. When the mechanism is unknown or the evidence conflicts it abstains and says why; **missing evidence is reported as missing, never as negative**.
Every example here is **SYNTHETIC** (invented genes `GENE_A` to `GENE_D`, diseases, variants and numbers; no real person).

## What it does

For each gene and disease pair the package

1. infers a calibrated **mechanism class set** over `LoF`, `GoF`, `DN` (variant-class bound, then evidence tiers by precedence, never voted: tier 1 case result or PVS1,
   tier 2 curated records, tier 3 learned and conformally calibrated; hard consistency with the ACMG PVS1 code),
2. maps the set through the auditable **modality-fit table** (6 rows by 3 classes; offered only if every class indicates it, blocked if any blocks it; unknown conditions keep a
   row conditional, never "not applicable"), giving `supported`, `conditional`, `not_applicable`, `blocked`, `not_offered` and a per-row audit,
3. attaches evidence slots: **tractability, essentiality, constraint, expression, structure**, direction-conditioned **safety flags**, and **typed negative evidence**
   (7 claims by 6 statuses; class C claims only in a share-alike panel that never enters the verdict),
4. runs the offline, deterministic sub-steps: **9a** dosage-sensitivity map (warnings only on offered rows, only `unlikely` clears), **9b** reach table (draft or signed rule
   table, capacity arithmetic, sets only two S09 facts), **9c** oligonucleotide criteria screen (class mode only, never reaches `met`, variant mode refused with an audit event),
   **9d** validity gate on the 4c output (a hold makes S09 abstain),
5. writes a risk ledger, a hand-off for S11, a six-field `resources[]` list, a run record plan and provenance events.

Nothing here opens a connection, reads the clock, reads an environment variable or draws a random number: the caller passes `run_utc`, the as-of date and every slice of evidence.

## Run it

Python 3.10 or newer, `pydantic>=2.5`, and the sibling packages `genoarch_schema`, `genoarch_prov`, `genoarch_resources` on the path (the test `conftest.py` adds them).

```
cd packages/genoarch_target
PYTHONPATH=../genoarch_schema:../genoarch_prov:../genoarch_resources:. python -m genoarch_target run examples/worked_example.synthetic.json
PYTHONPATH=... python -m genoarch_target run examples/worked_example.synthetic.json --out /tmp/out.json     # full outputs, byte-stable
```

### Worked example walk-through (`examples/`)

`examples/worked_example.synthetic.json` holds four targets, the open-evidence slices (shaped like Open Targets output), a tier-3 record for one gene, a SYNTHETIC 4c
output, a draft reach rule table and a SYNTHETIC criteria table. The command above prints:

```
GENE_C   proceed_with_flags  increase     set=LoF      tier=2 gate=pass             abstention=- offered=potentiate_correct_readthrough,redirect_splicing,substrate_or_pathway_offset
GENE_D   proceed_with_flags  increase     set=LoF      tier=2 gate=pass             abstention=- offered=potentiate_correct_readthrough,augment_or_replace,redirect_splicing,substrate_or_pathway_offset
GENE_A   abstain             undetermined set=-        tier=None gate=hold             abstention=VALIDITY_CONFLICT offered=-
GENE_B   abstain             undetermined set=LoF+GoF  tier=3 gate=pass_with_notice abstention=MECHANISM_CONFLICT offered=-
Research use only; not a treatment recommendation.
```

- **GENE_C, GENE_D**: a LoF-only set at tier 2 (curated) increases function, so both reduction rows are blocked and the augmentation and read-through rows are offered, some
  conditional. `proceed_with_flags` because negative-evidence slots are `NOT_ASSESSABLE` (no resource was asked), which is information, not a finding of absence. `GENE_D` has HI score 3 in the 4c
  snapshot, which 9a records as a tier-3 label source.
- **GENE_A**: the 4c snapshot lists two curators who disagree (`CONFLICT`), so 9d holds: S09 abstains with `VALIDITY_CONFLICT`, no 9b or 9c block is built, S11 and S12 are skipped upstream (S10 still runs, gene level).
- **GENE_B**: tier-3 prediction keeps both `LoF` and `GoF` at alpha 0.1, so S09 abstains with `MECHANISM_CONFLICT` and the section 5 message; the ledger keeps `n_cal` and `q_hat`.

`examples/golden_output.json` is the exact output (sorted keys, two-space indent). `tests/test_assess_golden.py` compares byte for byte; `GENOARCH_UPDATE_GOLDEN=1` rewrites it.

## Public API

| name | what it does |
| --- | --- |
| `assess_target(target, case_id=, alpha=, params=, as_of=, run_utc=, ot=, tier3=, sub=)` | one gene and disease pair to a `TargetAssessment` (`output`, `audit_events`, `notes`) |
| `assess_case(case, run_utc=, open_targets=, tier3=, sub=)` / `assess_bundle(bundle)` | every target of an `S09Input` / of a worked-example `CaseBundle` |
| `fit(mech_set, facts)`, `check_invariants()` | the modality-fit engine and the safety invariants over all 8 subsets (S09 AT1) |
| `check_output(out)`, `assert_valid(out)` | the output contract as executable rules C-01 to C-21 |
| `S09Input`, `Target`, `OpenTargetsSlice`, `Tier3Input`, `SubstepInputs`, `CaseBundle` | pydantic input models (extra fields refused on S09 input) |
| `genoarch_target.conformal` | Mondrian split conformal arithmetic, minimum class size `ceil(1/alpha) - 1`, `coverage_floor` (AT2 band) |
| `genoarch_target.lint` | stand-in for the F2b output check (replace by F2b when it exists) |
| `genoarch_target.run_record` | `downstream_plan`, `record_provenance` (ProvenanceLog events), `to_stage_result` (StageResult envelope) |
| `genoarch_target.resources` | licence classes A to D, `taint_findings` (AT6), `check_egress` (log checker; opens no connection) |
| `genoarch_target.evaluate` | AT1 to AT6 harness skeleton; `not_scored` where no labelled set exists |
| `python -m genoarch_target run BUNDLE [--out FILE] [--json]` | the command line shown above |

## Composition with sibling packages (by import, never copied)

| package | used for |
| --- | --- |
| `genoarch_schema` | `identifier_shape` (case id screen), `canonical_json`, `sha256_hex`, `StageResult` envelope (`make_stage_result`), `Abstention`, `AbstentionReason`, `ResolveWith`, `StageStatus` names |
| `genoarch_prov` | `ProvenanceLog` events `stage_started` and `stage_succeeded` or `stage_abstained`, with `output_hash` |
| `genoarch_resources` | `LicenceClass.platform_class` (A10 letters), with the register's `U` folded into `D` as S09 section 3 has four classes |
| `genoarch_connectors` (tests only) | one test checks that the Open Targets host and the 0.5 s floor agree with its host table; the live client is not built |

Not imported, with the reason: `genoarch_dag` (the `graph_edges` field is not wired; the runner owns edges), `genoarch_connectors` in the library (the live Open Targets client is NOT BUILT; the
package takes the response slice as input and keeps transports out of its imports), `genoarch_interop`, `genoarch_phenotyping`, `genoarch_gov`, `genoarch_privacy`, `genoarch_qa` (no point of contact in this step: no export, no
phenotype input, no person-level free text, no QA harness here).

## Integration shims (marked `integration shim` in the models)

| shim | stands in for | where |
| --- | --- | --- |
| `OpenTargetsSlice` | the Open Targets query result (live client NOT BUILT) | `models.py` |
| `S4cOutput` and its parts | the SB3 4c resolver output (GenCC pin, ClinGen snapshot, validity state) | `models.py` |
| `Tier3Input` | the S09 learned model output and calibration record (B9 features and classifier NOT BUILT) | `models.py` |
| `PhasingIn`, `PathwayIn`, `StructureIn.pin` | S03 phasing, S06 pathway context, S10 structure answer | `models.py` |
| `ExpressionIn` | S06 expression rows | `models.py` |
| `SubstepInputs.mane_pin` | SF5 pinned MANE annotation | `models.py` |
| `gene_mapping` argument | a gene-id resolver verdict (`ok`, `ambiguous`, `retired`) | `assess.py` |
| `ReachRuleTable`, `CriteriaTable` | the reviewed rule table and criteria table that SB9-11 and SB9-14 deliver | `s9b_reach.py`, `s9c_criteria.py` |

## Spec conflicts (my spec followed; both wordings listed)

| where | S09 or SB9 says | other file says | what this package does |
| --- | --- | --- | --- |
| S10 status after a hold | SB9 `run_record_hold`: S10 `ANSWERED` | `genoarch_schema.StageStatus` has `SUCCEEDED`, `READY`, `ABSTAINED`, `SKIPPED` | uses the platform names (`READY` for a stage that has not run) |
| `partial_loss_tolerated` at LOEUF 0.31 | S09 example output: `false` | SB9 `out_gene_d_with_sb9`: `null` | follows S09 section 4: known false when LOEUF is below the cut-off |
| input schema | S09 `s09_input.schema.json` has no `params.oligo_mode` or `targets[].cds_length_nt` | SB9 section 3 adds both | tests validate against the schema with the SB9 additions |
| output schema | S09 `abstentions[].code` enum lists six codes | SB9 adds `VALIDITY_CONFLICT`, `VALIDITY_LIMITED_OR_BELOW`; `S09D-NOT_REPLAYABLE` is a flag code in SB9 | `S09D-NOT_REPLAYABLE` is also emitted as the abstention code (my reading, so that an abstention has a record) |
| `mutant_allele_distinguishable` | S09 example output sets it `true` | the example input has no S03 field for it | read from the S03 shim, tests supply it |
| `resolves_with` | S09 section 10 types four evidence kinds | the S09 example lists three and SB9 caps the list at three | list chosen by the classes in play (my pick); no `quantity` is written because no spec rule gives one |
| fixture label | SB9 `s09_tier3_features.synthetic.json` | keeps a label without the word SYNTHETIC | left unedited; the example inputs and outputs carry the header |
| 4c mock key | SB9 vocabulary and lint treat `dosage` as a forbidden key | the 4c mock (SB3) uses `dosage` | the block 9a writes uses `sensitivity`; the key appears only in the shim input |
| Open Targets path (VER16-23) | S09 section 3: `/graphql`, and the path is configurable | S14 data-source table: `/api/v4/graphql` (S21 too, per the finding) | the S09 value is the default of one field, `OpenTargetsSlice.endpoint`, and the output records what the caller sets (`tests/test_open_targets_path.py`); aligning the specs is for their owner and no live request is made here, so the right path is UNVERIFIED |

## What this does not do (NOT BUILT)

Live Open Targets client and caching (B3), real tier-3 features and classifier and labels (B8, B9), as-of snapshot readers (B11), UBERON expansion through OLS (B6), Pharos adapter (B7),
MaveDB reader (SB9-09), method card and F5 adapters (SB9-05), F2b production output check (SB9-02), the SL08 assessor session and sign-off drills (SB9-13, SB9-16), reviewed reach rows and
real criteria transcription (SB9-11, SB9-14; owner decisions), UI (B13: only the fixed texts and banner exist). No claim of accuracy is made anywhere in this package.

## UNVERIFIED (not confirmed against a live source or a spec line)

- The live datasource id strings and field names of the Open Targets evidence query (SB9 section 3 says to read them at build time); the test rows use short synthetic names.
- Sequence Ontology term sets for "whole-gene deletion" and "splice class"; reading an unknown NMD verdict as "does not narrow to LoF"; the union of several variants' bounds.
- Reason mapping of codes the spec examples do not show (`REASON_OF_CODE`), stratum string format, the 365-day staleness rule is the spec's own pick, the 9d tier order below Limited.
- That the S09 table is expert-signed (owner decision O1 is open); the TIER_RANK order; the stand-in lint is not F2b.

## Tests and lint

`python -m pytest -q -p no:cacheprovider packages/genoarch_target` from the repository root (no network, browser, GPU or environment variable; under 90 s). `ruff check` clean with the
repository settings (line length 160, rules E, F, W, I) at 0.4.0 and 0.17.8. `tests/fixtures/` holds unedited copies of the spec example files (SYNTHETIC headers kept). The tests port every
SB9 self-check (A1 to A6, B1 to B7, C1 to C8, D1 to D6, X-checks) to pytest and run them against this package's own code, then compare outputs with the spec fixtures.
