# genoarch_annotate

Step 3 of the platform pipeline, built offline and deterministic: annotation and inheritance filtering (S03), HGVS validation with a local allele register (sub-step 3b) and virtual gene-panel tiering (sub-step 3c).

**Research use only.** Nothing here is a diagnosis, a clinical class or treatment advice. The tiers P1, P2 and P3 are a way to order a shortlist for a researcher; they are not ACMG classes and no function in this package produces one. Every example and fixture is **SYNTHETIC**: invented genes, invented transcripts, invented counts, no real person. Where a module cannot answer (incomplete input, a source that cannot be reached, a date that cannot be replayed) it returns an abstention with its reason and what would resolve it, and an abstention never turns into a positive result.

Built from `S03 - Annotation and inheritance filtering.md` and `SB2 - Annotation sub-steps 3b and 3c.md` (specs of 2026-12-23). Version 0.1.0. No network, no clock read, no randomness; the standard library plus `genoarch_schema` and `genoarch_interop` (composed by import). Provenance goes to any sink shaped like `genoarch_prov.ProvenanceLog.append`, which the caller injects.

## Run it

From the repository root (no install, no environment variable):

    python -m pytest -q -p no:cacheprovider packages/genoarch_annotate

The three worked examples print JSON to the screen. Outside pytest the sibling packages that the library imports (`genoarch_schema`, `genoarch_interop`) must be on the path; `conftest.py`
does that for the tests, and this line does it for the commands:

    cd packages/genoarch_annotate
    export PYTHONPATH=.:../genoarch_interop:../genoarch_schema
    python -m genoarch_annotate.demo s03 examples/s03_trio_input.synthetic.json examples/s03_annotation_fixture.synthetic.json
    python -m genoarch_annotate.demo 3b tests/data/synthetic_reference.json tests/data/hgvs_cases.json
    python -m genoarch_annotate.demo 3c tests/data/synthetic_panels.json tests/data/case_3c_input.json

Each prints exactly the file named `examples/*_output.golden.json` or `examples/3b_output.golden.json`, `examples/3c_output.golden.json` (the tests compare them byte for byte after `json.dumps(sort_keys=True, indent=2)`).

## Worked example: a SYNTHETIC trio

`examples/s03_trio_input.synthetic.json` (header `SYNTHETIC, not a real person`) holds a proband, a father and a mother and four variants on invented genes. The annotation sources are replay fixtures (`examples/s03_annotation_fixture.synthetic.json`, each with a source name, release, release date and retrieval time), so nothing leaves the machine. The date asked for is 2026-12-23 and the patient's declared ancestry is `mid` with weight 1.

What the run shows (the golden file has every field):

1. **Frequency.** Thresholds follow S03 section 4.2: for the two genes with a dominant-disease prior the threshold is prevalence x allelic contribution / (2 x penetrance) = 5.556e-5, and a group needs at least `ceil(ln 0.05 / ln(1 - T))` = 53,922 alleles before absence can count as rarity. The `mid` group holds 9,000 alleles in the fixture, so the variant that is absent there is `UNRESOLVED_ANCESTRY` (not rare), not `RARE_RESOLVED`. The abstention `ANCESTRY_UNDERREPRESENTED` carries the exact message of S03 section 7 and asks for 22,461 more same-ancestry controls (or a panel with 53,922 alleles). The variant `2-200000200-G-A` has a lower 95 % bound of 2.268e-3 in `nfe`, above T: state `COMMON`, excluded with reason `common_in_patient_group` and the evidence line.
2. **Inheritance.** `7-100000100-C-T` is a de novo call (both parents homozygous reference with no alternate reads), carried with the flags `unresolved_ancestry` and `pm2_withheld` because absence was not shown to be rarity. The two heterozygous variants in `GENE_C` form a compound heterozygous pair with phase `trans_confirmed` (one from each parent). `ad_inherited` is empty: both parents are unaffected. Nothing was dropped silently: `excluded`, `withheld` and `counts` account for every input variant.
3. **Verdict.** `partial`: the run finished, with the abstentions that apply (`ANCESTRY_UNDERREPRESENTED`, and `NO_CALIBRATION_STRATUM` for the two model classes that have fewer than 100 calibration cases).
4. **Stamps.** Every annotation field carries source, version, as-of date and `as_of_status` (`exact`, or `approximate` for ClinVar, whose last-evaluated dates are filtered rather than replayed).

Sub-step 3b on the 42 frozen SYNTHETIC strings gives 24 keyed strings that land on 15 alleles (`examples/3b_output.golden.json`). Sub-step 3c on the SYNTHETIC panels gives, for two panels in tier mode, P1 3, P2 2, P3 5 (`examples/3c_output.golden.json`); with only the first panel and `restrict` mode, P1 2, P2 2, six removed with `below_min_class` or `outside_panel` and the panel version as evidence.

## Public API

| Name | Where | What it does |
|---|---|---|
| `run_s03(inp, sources, sink=, clock=, run_id=, sleeper=)` | `pipeline` | S03 end to end; returns the S03 output dictionary |
| `S03Input.from_dict`, `Params`, `S02Variant`, `S02Genotype`, `S03InputError` | `inputs` | validated input (integration shim for S02) |
| `Sources`, `ReplaySource`, `load_fixture`, `resolve_release`, `vep_request`, `vep_region_line`, `batched`, `with_retries` | `sources` | injected sources, replay, batching (200 per VEP post), retries and 429 waits, as-of release choice |
| `classify`, `choose_threshold`, `an_required`, `controls_needed`, `max_credible_af`, `upper_bound`, `lower_bound` | `freq` | exact one-sided Clopper-Pearson rule and the four states |
| `crc_max_misses`, `crc_lambda_hat`, `calibrate_stratum` | `freq` | conformal-risk-control arithmetic (library only; see limits) |
| `infer_models`, `call_genotype`, `unconfirmed_views`, `ModelVariant` | `inheritance` | de novo, ad_inherited, ar_hom, ar_comp_het (with phase), xl, mt; withheld reasons |
| `parse_pedigree`, `Pedigree`, `Person` | `pedigree` | PED rows, PED text or a Phenopacket family; a malformed pedigree is absent with notes |
| `AnnotationField`, `is_pinned`, `stars_from_review_status` | `annotate` | stamped annotation fields, ClinVar pin rule |
| `Reference`, `parse_hgvs`, `analyse`, `run_3b`, `build_register`, `HgvsError`, `LaneNotBuilt` | `hgvs3b` | subset HGVS grammar, c. to g. mapping, normalisation, reference check, local allele register |
| `run_3c`, `case_from_s03`, `panel_from_four_c`, `snapshot_gate`, `snapshot_digest`, `PanelInputError` | `panels3c` | panel snapshots, licence and as-of gates, tiers P1 to P3, modes `tier` and `restrict`, suggestions |
| `gnomad_id`, `key_to_spdi`, `spdi_to_key`, `IdentifierError` | `idmap` | S3-03 identifier conversions on the two supported builds (accessions from `genoarch_interop`; S03 section 4.3 example in `tests/test_idmap.py`) |
| `RUO_NOTICE`, message and code tables | `codes` | exact abstention messages and closed vocabularies |
| `python -m genoarch_annotate.demo` | `demo` | the three worked examples |

## Parameters (explicit, with their source)

| Parameter | Default | Source |
|---|---|---|
| alpha (one-sided bound) | 0.05 | S03 section 4.2 |
| threshold T | 1e-3 (dominant, recessive homozygous, X-linked), 2e-2 (candidate compound heterozygous), 2e-3 (mitochondrial), or the dominant-prior formula | S03 section 4.2; the order of precedence is UNVERIFIED |
| groups that can remove a variant | afr, amr, eas, nfe, sas | S03 section 4.2 |
| groups required when ancestry is unknown | afr, amr, eas, mid, nfe, sas | S03 section 4.2 |
| minimum patient-group weight | 0.2 | S03 section 4.2 |
| minimum DP, minimum GQ | 10, 20 | S03 section 4.5 |
| heterozygous allele balance | 0.25 to 0.75 | UNVERIFIED engineering default |
| calibration cases per stratum | 100 | S03 section 5 |
| VEP batch, ClinVar cap, retries | 200, 300, 3 | S03 sections 4.1 and 7 |
| gnomAD batch | 25 | UNVERIFIED |
| minimum panel entry class (`min_entry_class`) | `high` | SB2 section 4; SB2-D7 is an owner decision |
| Mendelian-error limit | none | the spec names no number |

## Integration shims

Some of these neighbours now have a package under `packages/` (`genoarch_variants` for Step 2, `genoarch_phenotyping` for Step 1, `genoarch_mito_validity` for 4c and `genoarch_review` for SL08), but this package imports none of them, so each stand-in below still stands in. They are plain dictionaries or small dataclasses in the shape of the SYNTHETIC fixtures; replace each one when the neighbour's package is wired in.

| Shim | Stands in for | Where |
|---|---|---|
| `S02Variant`, `S02Genotype`, `Params`, the `sex_check` map | Step 2 (built in parallel as `genoarch_variants`) | `inputs` |
| `genes` list (`symbol`, `hgnc_id`) and `s01_genes` ranking | Step 1 gene table | `panels3c` |
| 4c record (`genes[].pairs[]` with state, headline, moi) | the 4c resolver of S04 | `panels3c.panel_from_four_c` |
| panel snapshot dictionary | SL08 `PanelVersion` | `panels3c` |
| the replay fixture format | gnomAD, VEP, ClinVar and constraint clients (no adapter exists in `genoarch_connectors` for gnomAD or ClinVar by position) | `sources` |
| `Reference` over the SYNTHETIC two-contig asset | the pinned MANE and exon asset of SB2-03 | `hgvs3b` |

## What this does not do

* No live client for VEP, gnomAD or ClinVar (S3-02, S3-04, S3-05 run on replay fixtures only); requests are built (`vep_request`) but never sent.
* No service lane and no registry read lane for 3b (SB2-08, SB2-09 carry LICENCE and OWNER flags); asking for them raises `LaneNotBuilt`. The `vrs` and `caid` fields of an allele stay null.
* No PanelApp adapter (SB2-13, held until terms are recorded).
* The recall guarantee is never claimed: the risk ledger says `guarantee: none` with its reason, because the stratum is known only after frequency removal. `calibrate_stratum` offers the arithmetic.
* BA1 and BS1 candidates are not emitted (their thresholds are not in S03); only `pm2_eligible`, true for `RARE_RESOLVED` alone. The BA1 exception-list ingest is not built (its location is UNVERIFIED).
* No ROH support, no pseudo-autosomal handling for X, no model for chromosome Y, no ancestry inference.
* Sub-step 3c needs a person to name a panel; suggestions (`overlap_top4_v0`) are shown with `needs_confirmation: true` and are never used by themselves.
* The words Pathogenic and Likely pathogenic appear only where S03 section 4.2 names ClinVar's own field values for the pin rule; this package assigns no such class.

Known gaps that need a spec decision (VER11-011; `tests/test_empty_input_gaps.py` records them as strict expected failures, IMP83-N03): an empty `variants` list returns the verdict `complete` with no abstention, because S03 section 5 has no code for "no variant is left"; and a proband with no genotype is removed under `proband_genotype_fails_quality_gate`, because a distinct reason would change the closed exclusion list and the `counts` keys.

## Failure and abstention behaviour

Every abstention has the shape `code`, `message`, `resolves_with` (a list of `action` and `quantity`), plus the keys that say which variants, panel or stratum it concerns. The messages are the exact texts of S03 section 7 and SB2 section 5, filled from the numbers of the run. The shape equals the `code_message_resolves` shape of `genoarch_interop`. VEP unreachable after three retries gives `VEP_UNAVAILABLE` and the run goes on with frequency and ClinVar (verdict `partial`); a 429 waits for `Retry-After` through an injected sleeper; an unsupported build gives `BUILD_UNSUPPORTED`; a date before every release gives `ASOF_UNAVAILABLE` (the code name is UNVERIFIED).

## Spec conflicts

1. `S03_examples/synthetic_trio_output.json` against `S03 section 5` and `section 7`: the section says a stratum with fewer than 100 calibration cases has no recall guarantee (`NO_CALIBRATION_STRATUM`); the hand-assembled example output lists one such row (stratum `de_novo`, n_cal 42, marked as an invented value) although its models also contain a compound heterozygous pair. This package follows the section: one abstention per model class that is present with fewer than 100 cases (a class with no count given counts as 0), so the golden file has one more row than the example. The input copy adds `calibration: {de_novo: 42}` to reproduce the example's n_cal.
2. `SB2_examples/synthetic_reference.json` and `case_3c_input.json` use the contig names 91 and 92 for the SYNTHETIC build; `genoarch_interop.is_canonical_key` accepts only contigs 1 to 22, X, Y and MT. The 3b register builds keys on whatever contig key name the reference gives, so the SYNTHETIC keys do not pass the S03 domain check (real data uses real names).
3. `SB2 section 4` leaves the default of the panel floor to owner decision SB2-D7; the worked example uses `high`. The parameter is explicit and its default is the example's value.

## UNVERIFIED items

Names and values that no file read in this session states, so they are marked in the code: the order in which a prior, a mitochondrial case and a candidate compound heterozygous pair choose their threshold; the allele-balance window; the gnomAD batch size; the exclusion reason names `proband_genotype_fails_quality_gate` and `proband_does_not_carry_variant`; the withheld-reason names; the internal `PED_*`, `IN_*` and panel input error codes; PLINK sex and phenotype codes and Phenopacket enum names; the ClinVar review-status wording behind the star count; the gnomAD constraint field names; the grid of the calibration scale; the source of the continued-fraction method for the regularised incomplete beta function (DLMF 8.17.22 was not opened here; the code is checked against a binomial sum and the closed forms instead).

## Backlog status

| ID | Task | Status | Note |
|---|---|---|---|
| S3-01 | Schemas, validators, synthetic fixtures | BUILT | `inputs`, `codes`, fixtures under `examples` and `tests/data` |
| S3-02 | VEP REST client | PARTIAL | request builder, batching, build routing, retries on replay; no live client |
| S3-03 | Identifier mapper | BUILT for keys and substitutions | VCF key and HGVS through 3b; `idmap`: key to gnomAD id (MT refused, spelling UNVERIFIED), key to SPDI, SPDI to key for a substitution or a minimal delins; an SPDI insertion or deletion needs a reference base and is refused |
| S3-04 | gnomAD client | PARTIAL | replay and batching only; needs network and licence, not built |
| S3-05 | ClinVar client | PARTIAL | replay, stars, cap; live client not built |
| S3-06 | Frequency engine and property tests | BUILT | exact rule, closed forms, binomial oracle |
| S3-07 | Pin rule and BA1 exception list ingest | PARTIAL | pin rule built; list ingest not built (location UNVERIFIED) |
| S3-08 | Pedigree parser and validator | BUILT | |
| S3-09 | Inheritance engine with phase classes | BUILT | |
| S3-10 | Ancestry module v0 | PARTIAL | declared weights only; RepresentationMap, peddy and inference not built (owner decision) |
| S3-11 | Calibration pipeline | PARTIAL | arithmetic only; needs stores and licences |
| S3-12 | As-of resolver and ClinVar archive loader | PARTIAL | resolver and ClinVar date filter built; archive loader not built |
| S3-13 | Batch worker for genomes | NOT BUILT | hosting cost and gnomAD licence |
| S3-14 | Abstention messages and next-evidence quantities | BUILT | |
| S3-15 | Evidence-graph and provenance emitter | BUILT | edges in the output, events to an injected sink |
| S3-16 | PhEval adapter and acceptance harness | NOT BUILT | needs a real benchmark; only synthetic property tests exist |
| S3-17 | Privacy review of third-party calls | NOT BUILT | owner decision; the request builder carries coordinates and alleles only |
| S3-18 | Card copy review with clinicians | NOT BUILT | needs people |
| SB2-01 | Types, 26-code registry, S03 and S17 hand-off | BUILT | 16 statuses and 10 warning codes, exact messages |
| SB2-02 | Offline parser for the subset grammar | BUILT | 42 frozen cases |
| SB2-03 | Pinned MANE sequence and exon asset | PARTIAL | loader for the SYNTHETIC asset shape; the real asset is a LICENCE item, not built |
| SB2-04 | c. to g. mapper | BUILT | offsets, UTRs, minus strand |
| SB2-05 | Normalizer, 3-prime writer, exon-edge flag | BUILT | brute-force oracle in the tests |
| SB2-06 | Reference check, version policy, protein candidates, m., gene-only | BUILT | |
| SB2-07 | Allele register and VRS hook | PARTIAL | register built; `vrs` and `caid` stay null |
| SB2-08 | Service lane | NOT BUILT | LICENCE and OWNER SB2-D1, D2; `LaneNotBuilt` |
| SB2-09 | Registry read lane | NOT BUILT | LICENCE and OWNER SB2-D3; `LaneNotBuilt` |
| SB2-10 | 3b evaluation | NOT BUILT | needs store pairs |
| SB2-11 | Panel fields, importer, class mapper, unmapped list | PARTIAL | snapshot dictionary shim for SL08 |
| SB2-12 | GenCC-derived panel through 4c | PARTIAL | mapper over a local 4c record shim |
| SB2-13 | PanelApp adapter | NOT BUILT | LICENCE and OWNER SB2-D5 |
| SB2-14 | Tiering engine | BUILT | modes, MOI hint, coverage listing; default floor is an owner decision (SB2-D7) |
| SB2-15 | Suggestions, confirm gate, version-drift notice | PARTIAL | suggestions and confirm gate built; drift notice not built |
| SB2-16 | 3c evaluation | NOT BUILT | needs benchmark cases |
| SB2-17 | Consumer edits and cards | NOT BUILT | other packages; OWNER |
| SB2-18 | CI examples regression and drift checks | PARTIAL | examples regression is in the tests; neighbour drift checks not built |
