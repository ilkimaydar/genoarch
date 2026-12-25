# genoarch-mito-validity

Research use only. Not a clinical report and not medical advice. This package gives research triage for a person to review: evidence candidates are labels and carry no points.

It implements three sub-steps of Step 4 as specified in SB3 (`SB3 - Pathogenicity sub-steps 4a 4c 4d`):

| Sub-step | What it does | Entry point | Backlog |
|---|---|---|---|
| 4a | Mitochondrial criteria that can be assessed for a chrM variant from an external call (heteroplasmy, tissue, contamination and haplogroup are inputs) | `run_4a` | SB3-01 to SB3-05 |
| 4c | Gene-disease validity and dosage resolver: according to whom, as of when | `run_4c` | SB3-08 to SB3-10 |
| 4d | Literature retrieval and triage as a reading list with candidate labels, never points | `run_4d` | SB3-11 to SB3-15 |

SB3-16 is covered by running the copied reference script of the SB3 examples as a test (99 checks). S04 (variant assessment) and S05 are background only: this package hands S04 a `spec_id` and evidence candidates and never adds points.

Everything is deterministic and offline. The literature part works on injected records (a replay); no search call, no network, no clock, no random numbers, no environment variables. Where a rule is not settled by a source the package abstains with a reason and a list of what would resolve it; an abstention is never turned into a positive.

## Run it

The package needs only `pydantic` and the sibling packages `genoarch_schema`, `genoarch_prov` and `genoarch_interop` (it imports them; it copies nothing). From the repository root, with those directories on the path:

```
python -m genoarch_mito_validity packages/genoarch_mito_validity/examples/synthetic_case.json
```

The command prints the three outputs as canonical JSON (sorted keys, two-space indent) and exits 0. Tests:

```
python -m pytest -q -p no:cacheprovider packages/genoarch_mito_validity
```

## Worked example (SYNTHETIC, not a real person)

`examples/synthetic_case.json` opens with the header line `"_header": "SYNTHETIC, not a real person"`. It mirrors the three SB3 example files with invented genes, coordinates, submitters, identifiers and dates; `examples/build_example.py` writes it and `examples/synthetic_case.golden.json` is the exact output, compared byte for byte by a test.

**4a.** Run against the three invented genes with the gnomAD v3.1 frequency source switched on (the package default is `none`; see decisions). The verdict is `partial` and the modality record is `SUCCEEDED`.

| Call | Heteroplasmy class | Result |
|---|---|---|
| MT-3500-A-G (hf 0.99) | homoplasmic | PM2 Supporting, automated (1 of 56,434 is below 0.00002), flag `FREQ_SOURCE_DEVIATION`; PS3 and PP4 kept as person-entered with their citations |
| MT-5300-C-T (hf 0.06) | below_floor | PM2 withheld; abstention `MT_HET_BELOW_FLOOR` lists deeper sequencing, another tissue or an orthogonal assay as ways to resolve it |
| MT-4100-T-C (hf 0.97) | homoplasmic | BA1 automated (700 of 56,434 is 1.24 percent, above 1 percent); a person-entered BP4 is rejected because no predictor exists for an unknown locus; the `possible_numt` filter is ignored and listed, `npg` is shown |
| DEL-5100-6200 (hf 0.40) | heteroplasmic | PVS1 Very Strong (deletion contains gene SYN_G2) |
| DEL-15900-300 (hf 0.30) | heteroplasmic | PVS1 Very Strong (the interval wraps the origin and contains SYN_G3) |
| DEL-3100-3300 (hf 0.35) | heteroplasmic | no PVS1 (no gene fully inside) |

**4c.** One pinned GenCC-shaped table, one dosage snapshot, six genes plus one mitochondrial gene.

| Gene | State | Headline | Gate hint | Levels (gene, gene and MOI, gene-disease-MOI) |
|---|---|---|---|---|
| GENE_A | CONFLICT (Strong and Limited from two submitters) | Limited | HOLD | true, true, true |
| GENE_B | OK | Moderate | PASS | false, false, false; dosage hi 3, ts 0 |
| GENE_C | UNKNOWN (no row; not a refutation) | none | PASS_WITH_NOTICE | false, false, false |
| GENE_D | UNGRADED | none | PASS_WITH_NOTICE | false, false, false |
| GENE_X1 | LIMITED_OR_BELOW (worst pair) | Limited | HOLD | true, false, false |
| GENE_X2 | LIMITED_OR_BELOW (worst pair) | Limited | HOLD | true, true, false |
| MT-SYN1 | UNKNOWN, with a note that GenCC coverage of mitochondrial genes is UNVERIFIED | none | PASS_WITH_NOTICE | false, false, false |

As of 2023-12-31 an archived snapshot gives `exact`; a row-date filter gives `approximate` only after the reconstruction test has admitted it; otherwise, and before December 2020, the answer is `refused` (abstention `ASOF_NO_SNAPSHOT`).

**4d.** As of 2021-03-01, records SYN:1001 to SYN:1004 are eligible; SYN:1005 is excluded as `FUTURE_INDEX` and SYN:1006 as `FUTURE_PUBLICATION`. The reading order is SYN:1003, SYN:1001, SYN:1002, SYN:1004. Group G1 (two reports of one cohort) counts 5, the largest member and not a sum. SYN:1004 is `clear` as of that date and `retracted` today (retracted records stay listed, last, and are not counted). Candidate labels (PM3, PS4, PP1) and counts stay `candidate` and `unconfirmed`; `to_S08.accepted` is empty until a person accepts items in 4g.

## Public API

Names exported by `genoarch_mito_validity` (one row per name in `__all__`; a test keeps this table and `__all__` equal).

| Name | Kind | What it is |
|---|---|---|
| `__version__` | value | Package version, 0.1.0. |
| `Abstention` | class | SB3 abstention entry. |
| `admit_row_filter` | function | A copy of the store with the row-date filter admitted, only when the report says so; otherwise the store is returned unchanged. |
| `apply_field_map` | function | Rename one caller record to the call field names (`field_map` is call field -> caller field; the names a real caller uses are UNVERIFIED). |
| `ArchivedTable` | class | An archived GenCC snapshot (SF5 section 4.6 weekly archive): its pin date, identity and rows. |
| `asof_eligible` | function | `eligible` when both dates are on or before the as-of date, index date first (SB3 section 4d); with no as-of date every record is eligible. |
| `build_groups` | function | Group labels by record id. |
| `CachedSource` | class | Wraps a source with an in-memory cache keyed by the query text hash. |
| `candidate_codes` | function | PS4, PM3, PS3 and PP1 candidate labels (this package's picks, UNVERIFIED). |
| `COMBINING_RULESET` | value | Combining ruleset S04 applies, `acmg2015_combining`. |
| `conflict_levels` | function | [level 1, level 2, level 3] of [DI22] Table 2: a high tier against a low one grouped by gene; gene and mode; gene, disease and mode (any group). |
| `contains` | function | True when every position of `inner` lies in `outer`, both circular. |
| `contamination_gate` | function | Heteroplasmic and below-floor calls (and calls with no heteroplasmy value) are not assessed when contamination is suspected (my pick, SB3 section 4a). |
| `Context` | class | Optional disease and mode of inheritance that narrow which pairs count (SB3 section 4c Flag, gate, dosage). |
| `DEFAULT_COLUMNS` | value | Placeholder GenCC column names (UNVERIFIED), replaceable through a column map. |
| `DEVIATIONS` | value | Register of every place this package departs from or adds to the published mtDNA rules. |
| `digest_of` | function | SHA-256 (hex) of the canonical JSON of a value, from `genoarch_schema`; the one hashing rule of this package. |
| `DosageEntry` | class | ClinGen dosage fields for one gene. |
| `DosageSnapshot` | class | One dosage snapshot per run (read once through S20-07 in the plan; here injected). |
| `dump` | function | JSON-ready dictionary of a model (tuples become lists), the form that is hashed and written to golden files. |
| `egress_class` | function | E3 when the query holds HPO terms, free text, sex or age; else E2 when it names a variant; else E1 (SB3 section 4d, SF3 section 4.6). |
| `egress_log` | function | The ledger rows of a run as plain dictionaries (level, source, query hash, ledger id), for the A8 check that no request held E3 content. |
| `EgressConsent` | class | Per-run consent for variant-level queries, with the ledger row id SF3's `egress.send` wrote (integration shim: SF3 was not read as code). |
| `extract_counts` | function | Count phrases with their offsets, every one `unconfirmed`. |
| `find_forms` | function | The forms that occur in the text as whole names (not as the start of a longer position or inside a word), sorted. |
| `FORBIDDEN_STEMS` | value | Word stems the scope lint rejects in outputs. |
| `FORM_FIELDS` | value | Fields of each person-entered criterion form. |
| `freq_benign` | function | BA1 above 1 percent or for a marker of the sample's own haplogroup; BS1 from 0.5 percent up to and including 1 percent. |
| `FrequencyTable` | class | Injected allele counts per variant id for one source (shim for SB3-04). |
| `FunctionSource` | class | A source made from a function `fn(query) -> records`; the synthetic stand-in used by the tests and the worked example. |
| `GenCCHeaderError` | class | The table does not open with the known columns or lacks a mapped column; nothing is read. |
| `GenCCRow` | class | One assertion row of a GenCC-shaped table. |
| `GenCCTable` | class | Rows read from the table, the problems found row by row, and how many rows were left out. |
| `GeneRef` | class | One gene asked about, by HGNC id or symbol as the table writes it. |
| `GeneSpan` | class | One gene of the rCRS annotation (integration shim for the pinned table of SB3-04). |
| `Haplogroup` | class | Imported haplogroup call (SB3 section 2 `qc_imports.haplogroup`). |
| `headline_of` | function | The lowest graded tier, or None when nothing is graded. |
| `hf_class` | function | Heteroplasmy class: homoplasmic above 0.95, heteroplasmic from 0.10, below_floor under it; `hf_unknown` with no caller value (SB3 sections 4a, 7). |
| `hgvs_m` | function | `NC_012920.1:m.<pos><ref>><alt>` for a substitution. |
| `infer_design` | function | Design class from publication types and text: case_report, review, cohort, functional or other (this package's picks, UNVERIFIED). |
| `interval_length` | function | Positions covered by the 1-based circular interval start..end; a start above the end wraps the origin; start = end + 1 covers the whole circle. |
| `KNOWN_FIRST_COLUMNS` | value | The three opening GenCC columns the reader requires. |
| `LiteratureRecord` | class | One record as a source returns it: dates, flags, status data and the text for matching and counting. |
| `LiteratureSource` | class | Anything with a `name` and a `search` method. |
| `LitParams` | class | SB3 section 2 `params`: the highest egress level this run may use and the record cap. |
| `local_overlap` | function | Fraction of the case's HPO terms the record is annotated with (this package's pick, UNVERIFIED); 0.0 for an empty case. |
| `make_abstention` | function | Build an abstention from a code, the message text and the action tokens that would resolve it. |
| `mt_id` | function | The variant id `MT-<pos>-<ref>-<alt>`; ValueError when the position or a base is not valid. |
| `MtCall` | class | One external caller record (SB3 section 2 `calls`). |
| `normalise_chrom` | function | `MT` for M, MT, chrM and chrMT (through `genoarch_interop`); any other name is returned unchanged. |
| `normalise_term` | function | A GenCC classification term in the evidence set; anything else, likelihood words such as Confirmed included, is `UNMAPPED` and never guessed. |
| `pair_state` | function | UNKNOWN (no row), UNGRADED (only Supportive or Animal Model Only), CONFLICT (a high tier with a low one), LIMITED_OR_BELOW or OK. |
| `parse_hgvs_m` | function | (pos, ref, alt) of a substitution written in `NC_012920.1:m.` form, or None for anything else (nuclear strings included). |
| `PinInfo` | class | Identity of one pinned file: pin label, Last-Modified date (SF5 section 4.6: released_at for GenCC) and SHA-256. |
| `pm2_state` | function | PM2 Supporting needs a frequency under 0.00002; withheld below the floor, with no heteroplasmy value, or with no frequency (SB3 sections 4a, 7). |
| `pvs1_deletion` | function | PVS1 Very Strong for a heteroplasmic deletion that completely contains at least one gene (control regions are not genes). |
| `QcImports` | class | Imported QC (SB3 section 2 `qc_imports`). |
| `query_digest` | function | SHA-256 of the query text, the value the egress ledger keeps. |
| `query_text` | function | The request text: gene and, when allowed, one variant name. |
| `RateLimited` | class | Raised by a source that was told to slow down (HTTP 429 in a live client); `RetryingSource` backs off and retries. |
| `RCRS_LENGTH` | value | Length of the rCRS reference, 16,569 bp (the only supported chrM reference). |
| `read_gencc_tsv` | function | Parse a tab-separated GenCC-shaped table. |
| `reconstruction_test` | function | Run the test. |
| `ReconstructionReport` | class | The stored outcome of the test: one result per archive, the threshold used and whether the row-date filter is admitted. |
| `record_stage` | function | Append `stage_started` and then `stage_succeeded` or `stage_abstained` for one run function; returns the number of events written (2). |
| `record_status` | function | clear, corrected, retracted or unchecked. |
| `reference_state` | function | `OK` for 16,569; `MT_REFERENCE_UNSUPPORTED` for 16,571 (SB3 section 5); `MT_REFERENCE_UNKNOWN` for any other length (name from the example checks). |
| `ResolveItem` | class | One thing that would resolve an abstention: an action token and an optional quantity (the shape `genoarch_interop` calls code_message_resolves). |
| `RetryingSource` | class | Wraps a source: on `RateLimited` waits 2, 4, 8, 16 and 16 seconds (the common brief's back-off, at most 5 retries) through an injected `sleep`. |
| `route` | function | `not_applicable`, `automated` or `human_entered` for a criterion code (a suffix such as `_Supporting` is ignored); the rule of the SB3 example checks. |
| `rule_table` | function | One row per criterion that SB3 names, sorted by code: route and the fixed strength (None where a person chooses it). |
| `ruleset_digest` | function | SHA-256 of the rule table, thresholds, site flags and deviation register: one id for 'this transcription of the specification'. |
| `run_4a` | function | Assess the chrM calls and deletion events of one case. |
| `run_4c` | function | Resolve validity and dosage for the asked genes from one pinned table. |
| `run_4d` | function | Retrieve, check and order records for the targets. |
| `RUO_NOTICE` | value | Research-use-only notice carried by every output. |
| `s05_headlines` | function | The view S05 reads: gene, disease, mode of inheritance and headline only. |
| `S20ChrMEvent` | class | Integration shim for one S20 chrM deletion hand-off. |
| `S4aInput` | class | SB3 section 2 `S4aInput`. |
| `S4aOutput` | class | SB3 section 2 `S4aOutput`, with the notice and the digest of the output body. |
| `S4aParams` | class | SB3 section 2 `params`. |
| `S4cInput` | class | SB3 section 2 `S4cInput`. |
| `S4cOutput` | class | SB3 section 2 `S4cOutput` plus the notice and the digest of the body. |
| `S4cParams` | class | SB3 section 2 `params`; `snapshot_gap_days_limit` is SF5's limit, whose value was not read: None means no warning. |
| `S4dInput` | class | SB3 section 2 `S4dInput`, plus `egress_consent` and `cgr_ceiling` (the case governance ceiling, checked before any query). |
| `S4dOutput` | class | SB3 section 2 `S4dOutput`, plus group counts, a truncation note, the notice and the digest of the body. |
| `scope_findings` | function | Paths of strings that hold a forbidden stem (case-insensitive). |
| `select_view` | function | (quality, rows, pin) for an as-of date. |
| `shrink` | function | The inner interval after trimming `left` positions at the start and `right` at the end; None when nothing is left. |
| `SourceQuery` | class | What is sent to a source: gene, optional variant name, the query text that is hashed for the ledger, and the egress level. |
| `SourceResult` | class | A source's answer. |
| `span` | function | The covered positions as a set (the form of the SB3 reference script); use `contains` for large intervals. |
| `SPEC_ID` | value | Ruleset id handed to S04, `mtdna_mseqdr_2020`. |
| `Target` | class | One thing to search: a gene, optionally a variant and a disease name. |
| `triage_key` | function | Lexicographic order, no weights: status, match basis, design (case report, cohort, functional first), open access, overlap, index date; id last. |
| `UCSC_HG19_LENGTH` | value | Length of the UCSC hg19 chrM, 16,571 bp (refused with MT_REFERENCE_UNSUPPORTED). |
| `UpdateNotice` | class | One Crossref `updated-by` entry: its type and the date of the notice. |
| `UserEvidence` | class | Human-entered evidence (S04 `user_evidence`: variant, code, strength, citation) plus the criterion form fields (`form`). |
| `validate_form` | function | Problems with a person-entered criterion form, as plain sentences; an empty list means the form is complete and well formed. |
| `ValidityStore` | class | Everything the resolver reads: the current table and its pin, archived tables, the dosage snapshot, and whether a row-date filter was admitted. |
| `variant_forms` | function | Forms of one variant name to look for in text: as written, without a transcript or chromosome prefix, protein changes in three- and one-letter style. |
| `VariantRef` | class | A variant named by HGVS text or by an id (rsID, ClinVar id); exactly one of the two. |
| `VERDICTS` | value | The three run verdicts: complete, partial, abstained. |

## Integration shims

Stages that are missing upstream or downstream are represented by small local models named after the stage. They are marked `integration shim` here and in the report; replace them when the owning stage ships.

| Shim | Stands for | What the real stage must supply |
|---|---|---|
| `S20ChrMEvent` | S20 chrM event hand-off (SB3 section 2 `events`) | The real event model; the field set here (id, type, start, end, hf, ci_start, ci_end, tissue) is this package's reading |
| `GeneSpan` and `S4aInput.genes` | Pinned rCRS gene annotation | Real coordinates are not in the plan files and are not invented; callers inject them |
| `FrequencyTable` | Pinned gnomAD v3.1 chrM table (SB3-04) | Pinned table with digest and release date; licence and O3 are owner items |
| `S4aInput.haplogroup_markers` | Haplogroup marker list for BA1 by marker | A pinned marker table |
| `QcImports`, `Haplogroup` | Output of the contamination and haplogroup importers (SB3-03) | Parsed values; file formats of the tools are UNVERIFIED |
| `ValidityStore`, `PinInfo`, `ArchivedTable`, `DosageSnapshot` | GenCC pin, SF5 weekly archive, S20-07 dosage snapshot | Real pins and archives |
| `LiteratureSource`, `FunctionSource` | Europe PMC, PubMed and Crossref clients of `genoarch_connectors` | Real clients behind the egress gate; none is used here |
| `EgressConsent`, `cgr_ceiling` | SF1 governance ceiling and the egress ledger | The gate decision; this package only checks the values it is given |
| `to_S04` on each variant | S04 classify hook that reads `spec_id` | The S04 side (IMP25) |
| `s05_headlines` | The S05 GenCC feature reader | The reader switch in S05 |

## Spec conflicts

Where specs disagree this package follows SB3.

| Where | Wordings | Followed |
|---|---|---|
| SB3 section 2 (4c worked example) against SB3 section 5 (4c) | The example gives CONFLICT with headline Limited; section 5 says no headline is shown for CONFLICT ("no single tier is shown") | `headline` is computed for every pair (S05 reads it); `s04_flag.message` names the tiers and shows no single tier. Display is S04's decision (SB3-D4) |
| S04 section 2 (evidence items carry `points`) against SB3 section 2 (4a shows no points) | S04 lists `points` on each evidence item; SB3 says 4a gives no points and S04 combines under `acmg2015_combining` | Every chrM evidence item has `points: null`; S04 fills it using `spec_id` |
| SB3 section 5 (4a abstention codes) against the reference script `sb3_checks.py` | The text lists `MT_REFERENCE_UNSUPPORTED` (UCSC hg19, 16,571 bp) only; the script also returns `MT_REFERENCE_UNKNOWN` for any other length | Both codes are kept; the second name is UNVERIFIED |

## UNVERIFIED

- Four of the 19 specified mtDNA criteria are not named in SB3 (`UNLISTED_SPECIFIED_COUNT = 4`); a person must diff the transcription against the paper (SB3-01).
- The wording `stand_alone` for the BA1 strength.
- Every GenCC column name except the first three (`sgc_id`, `version_number`, `gene_curie`); the other names are placeholders set through a column map.
- Circular HGVS wording for deletions that wrap the origin (no HGVS string is made for them).
- GenCC coverage of mitochondrial genes; the day of the GenCC beta launch (December 2020; 2020-12-01 is used as the reference script does).
- Output formats of haplocheck and HaploGrep 3; caller field names for the field map; the value of SF5's snapshot gap limit.
- The package rules that turn a design, a matched form and a count into a candidate label (PS4, PM3, PS3, PP1).
- The forms for PP4, BS2, BS3 and BS4 hold no fields, because SB3 names no condition for them; PP3 and BP4 are checked only for a predictor that fits the locus (APOGEE for protein-coding, MitoTIP for tRNA), whose access and licence are UNVERIFIED.
- Codes and fields that this package adds (listed below).

## Decisions for the owner

- SB3-D2: the chrM frequency source defaults to `none`; PM2, BA1 and BS1 are person-entered until O3 is settled. Switching to gnomAD v3.1 turns on `FREQ_SOURCE_DEVIATION` on every use.
- SB3-D3 and D7: licences of ClinGen and PanelApp terms and of text-mining services decide whether real GenCC and PubTator data may be read; no real data is in this package.
- SB3-D4: how S04 shows the flag and what 9d does with HOLD; this package only returns `gate_hint`.
- SB3-D6 and D8: egress is E1 for genes and E2 per run with a ledger row; no language model is used.
- SB3-D1: edits to other specifications (SB3-06) are proposed in `docs/impl/IMP38/PATCH_NOTES.md`, not applied.

## What this does not do

It does not show MITOMAP's confirmed or reported status beside a mitochondrial gene (that needs a pinned MITOMAP table, SB3-04). It does not fetch anything, read real GenCC, gnomAD, MITOMAP, ClinVar or literature data, call a language model, write to any store, or show points. It does not decide care. It does not judge mitochondrial segregation (PP1 stays person-entered). Tiers are expert assertions and nothing numeric is calibrated.

## Codes and fields added by this package

Codes: `MT_NO_CALLS`, `MT_REFERENCE_UNKNOWN`, `GENCC_TERM_UNMAPPED`, `GENCC_HEADER_UNKNOWN`, `LIT_EGRESS_CEILING`, `LIT_EGRESS_DECLINED`, `CONTAMINATION_UNKNOWN`, `CONTAMINATION_SUSPECTED_WARNING`, `GENE_TABLE_ABSENT`, `OVERLAPPING_GENES`, `FREQ_TABLE_UNAVAILABLE`, `FREQ_ASOF_REFUSED`, `HF_UNKNOWN`, `GENES_MISSING`, `GENCC_TABLE_EMPTY` (4c: an empty gene list or a table with no row abstains instead of calling every gene uncurated; the names are the reviewer's proposal VER12-015, UNVERIFIED against any spec). Fields: `Abstention.subject`, `Evidence.reasons`, `GeneOut.gene_levels`, `S4dOutput.groups` and `S4dOutput.truncation`, `S4aInput.reference_length`, `output_digest` and `notice` on every output.

## Tests

Unit tests per public function, a negative test per validation rule, property tests (hypothesis), golden-file tests, the copied SB3 reference script run in a fresh interpreter (99 checks), a scope lint over every output, a file-hygiene scan, and a no-network proof (the test run refuses connections; the library's imports are listed; a fresh interpreter that ran all three stages is compared before and after importing the library). The suite runs in well under 90 seconds.
