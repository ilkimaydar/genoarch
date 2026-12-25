# genoarch_svcnv

Step 20 of the platform (structural variant and copy-number analysis), offline and deterministic. **Research use only.** The output is research triage of supplied calls:
not a diagnosis, not clinical advice, not a clinical classification. Every table and example shipped here is **SYNTHETIC** (invented genes, coordinates and calls; no real person).

Calls are imported, never made: no caller and no alignment runs in this package. It parses call tables, merges calls from several callers, finds gene and exon overlap against an
injected gene table, joins injected dosage, frequency and recurrent-region replay tables, scores the published CNV rubric at the nominal call and at the breakpoint corners,
abstains when the class is not stable, lists per-call evidence, and ships a synthetic harness skeleton. Spec: `S20 - Structural variant and copy-number analysis` (the
sections cited below, written `S20 §n`, are that note's). Version 0.1.0.

## Run it

No installation step is needed beyond the three sibling packages on the path. From `packages/genoarch_svcnv` (Python 3.10 or newer, no network, no environment variable):

```
PYTHONPATH=.:../genoarch_schema:../genoarch_interop:../genoarch_prov python -m genoarch_svcnv summary examples/case.synthetic.json
PYTHONPATH=.:../genoarch_schema:../genoarch_interop:../genoarch_prov python -m genoarch_svcnv run examples/case.synthetic.json     # full output, equal to examples/golden_worked_example.json
PYTHONPATH=.:../genoarch_schema:../genoarch_interop:../genoarch_prov python -m genoarch_svcnv selftest examples/case.synthetic.json --oracle examples/s20_reference.py.txt
PYTHONPATH=.:../genoarch_schema:../genoarch_interop:../genoarch_prov python -m pytest -q -p no:cacheprovider tests
```

`--oracle` runs the named file as Python code, so only a file inside `examples/` is accepted; `--trust-oracle` accepts another file that you trust (VER11-028; the flag name is this package's pick, UNVERIFIED).

`conftest.py` also puts the sibling packages on the path, so `pytest` alone works from this folder. The test run refuses sockets (`GENOARCH_ALLOW_NETWORK=1` lifts that for a person who wants it; nothing here needs it).

## Worked example (SYNTHETIC)

`examples/case.synthetic.json` wraps the spec's worked example: the header `SYNTHETIC, not a real person`, the input `SYN-0020` (a trio, as-of 2026-12-23, four calls in
`synthetic_sv.vcf`), and the tables it names (`toy_genes.tsv`, `synthetic_dosage_snapshot.tsv`, `synthetic_gnomad_sv_replay.tsv`). `synthetic_sv.vcf`, `synthetic_dosage_snapshot.tsv` and
`s20_reference.py.txt` (the spec's `s20_reference.py`, renamed so that no linter edits it) are byte-identical copies of the spec's `S20_examples/` files (a test compares them when the environment variable `GENOARCH_SPEC_DIR` names that folder, and skips otherwise). The `summary` command prints:

<!-- BEGIN worked-example-summary -->
```
verdict partial; events 4; abstentions 2; shortlist 3
sv-3-1000000-1180000-DEL  CNV|loss|rubric  codes 1A,2A,3A  points 100  class P
sv-5-2000000-2090000-DEL  CNV|loss|rubric  codes 1A,2D-3,3A  points 30  class none  [TIER_UNSTABLE: tiers VUS, LP; range 30..90]
sv-3-3000000-3215000-INV  SV|inv|no_class  no class  [COMPLEX_REARRANGEMENT]
sv-MT-9000-12000-DEL  SV|mt|handoff  routed to step4_mtdna
```
<!-- END worked-example-summary -->

Points are integer hundredths (100 is 1.00), so the first event scores 1.00 and the second 0.30. How to read it:

1. **Event 1** is a 180 kb loss over GENE_A, GENE_B and GENE_C. The dosage snapshot lists GENE_A as established haploinsufficient, so Section 2 scores 2A (100); the rubric class is
   Pathogenic at every breakpoint corner, so the class is stable and issued (it carries the spec's fixed sentence about the missing probability in `cnv.call.statement`). The case also has an `ar_hom` small variant in GENE_C inside the deletion, so S03 gets a hand-off to
   relabel it `ar_comp_het` with the flag `hemizygous_in_deletion`, and the event carries the suggested user evidence `5A` and `PM3` (suggestions, never applied).
2. **Event 2** has CIPOS of plus or minus 5000: at the nominal start the call reaches only part of GENE_D (code 2D-3), and at the corner 5000 bases earlier it reaches more of the
   gene (2D-4). The class changes within the uncertainty (VUS to Likely pathogenic), so **no class is issued**: the abstention `TIER_UNSTABLE` carries the points range 0.30 to 0.90
   and what would resolve it.
3. **Event 3** is an inversion: the 2020 rubric scores loss and gain only, so `COMPLEX_REARRANGEMENT` abstains; the gene overlap (GENE_F, breakpoint inside the gene) is still listed and
   ranked.
4. **Event 4** is on the mitochondrial genome and is routed to Step 4 (`handoffs.to_step4`), not scored here.
5. The shortlist ranks events by the best injected gene posterior and the number of protein-coding genes (`score = logit(p) - ln k`); its `why` strings copy the spec's wording.
6. The build is `GRCh38`, declared, with `verified: false` and `tier_cap: B`: the file's header carries no contig lengths, so nothing confirmed the declaration (S02 §7 tier B rule).

The whole output is `examples/golden_worked_example.json` (a test fails when it drifts; `GENOARCH_UPDATE_GOLDEN=1` rewrites it). `examples/case_multicaller.synthetic.json` (SYN-0021) adds
a second caller's BED-like table (`synthetic_caller2.cnv.bed`, merged at reciprocal overlap 0.8), a frequency table and a recurrent-region table: golden `golden_multicaller.json`.
`examples/selftest.out.txt` is the recorded harness output.

## Public API

| Name | Does |
| --- | --- |
| `S20Input.from_dict`, `InputError` | strict input validation; an error names a field, never a value |
| `S02Sex` | integration shim for S02's `sex` report (see shims) |
| `parse_sv_vcf`, `parse_cnv_table`, `ParseResult`, `SvCall` | VCF-SV-like and BED-like or TSV call parsers; dropped records carry a code and are counted |
| `merge_calls`, `event_id`, `Event` | merge and de-duplicate calls at reciprocal overlap 0.8; event id `sv-<chrom>-<start>-<end>-<type>` |
| `GeneTable`, `GeneTableError`, `gene_part` | toy gene and exon table; part vocabulary of S20 §2 (`whole`, `5p`, `3p`, `internal`, `breakpoint_intragenic`, ...) |
| `DosageSnapshot`, `RecurrentTable`, `load_dosage_snapshot`, `dosage_flags`, `TableError` | injected dosage and recurrent-region replay tables; flags. The `synthetic` flag of `load_dosage_snapshot` and the `resource_id` of every table (`GeneTable`, `ReplayFrequencySource`, `RecurrentTable`) have no default (VER11-012): a fixture says that it is one, and any id that does not start with `synthetic` goes through the licence gate |
| `SnapshotRef`, `resolve_snapshot`, `AsOfRefused` | as-of resolver: newest snapshot not later than the date; refuses before the first |
| `ReplayFrequencySource`, `frequency_state` | frequency states `COMMON`, `RARE_OBSERVED`, `ABSENT_NOT_CERTIFIED` from an injected table |
| `score`, `score_event`, `tier`, `points_to` | rubric engine in integer hundredths, interval scoring at the nominal call and four breakpoint corners |
| `event_score` | shortlist score |
| `size_bin`, `class_bin`, `direction`, `stratum` | size and class bins, loss or gain direction, risk-ledger stratum |
| `make_abstention`, `to_platform`, `CODE_REASONS` | S20 abstentions and their conversion to the platform shape through `genoarch_interop` |
| `licence_gate` | recorded licence decisions are read, never made (S20 §3 policy table) |
| `sv_ingest`, `analyse` | the pipeline: `analyse(inp, files, genes=..., dosage=..., frequency=..., recurrent=...)` returns the S20 output dictionary |
| `LABEL`, `RULESET`, `RUO_NOTICE`, `__version__` | constants |
| `envelope.to_stage_result` | wraps the output in `genoarch_schema.StageResult` (stage name `sv_cnv_analysis`, a pick) |
| `provenance.record_run` | writes the run to a `genoarch_prov.ProvenanceLog` hash chain (counts and codes only; no case label, file name or input text) |
| `example.load_example`, `example.run_example`, `example.summary_lines`, `harness.run_all` | examples and the evaluation harness skeleton |

## Stages (S20 §2)

| Stage | State |
| --- | --- |
| `sv_ingest` | built: parse, build and sex QC, counts, burden, chrM hand-off |
| `sv_annotate` | built: gene parts, exon hits, dosage and frequency joins, recurrent-region flags, evidence items |
| `cnv_score` | built for loss and gain: Sections 1 to 4O automated where the spec allows, interval scoring, abstentions |
| `sv_rank` | built from injected posteriors; no importer for AnnotSV or SvAnna output |
| `repeat_assess` | **not built** (`repeats` is always an empty list; a file of kind `eh_json` is reported as `not_built`) |

## Composition

Imported, never copied: `genoarch_schema` (`StageResult`, `make_stage_result`, `DeterminismClass`, `canonical_json`, `sha256_hex`, `identifier_shape`), `genoarch_interop` (contig and build
normalisation, `convert_to_abstention`), `genoarch_prov` (`ProvenanceLog`, `verify_chain`). Their READMEs were read before use. `genoarch_dag`, `genoarch_resources`,
`genoarch_connectors`, `genoarch_phenotyping`, `genoarch_gov`, `genoarch_privacy` and `genoarch_qa` are **not imported**: this step needs none of them offline, and their READMEs were not read in this build.

## Integration shims

| Shim | Stands in for | Where | Replace with |
| --- | --- | --- | --- |
| `S02Sex` (`inputs.py`) | S02's `sex:{declared, inferred, state}` report | `S20Input.sex` | the S02 package's own model, when it exists |
| roles map (`pedigree`: `{proband, father, mother}` to VCF sample names) | S20 §2 `pedigree?: PED`, which the worked example gives as prose | `S20Input.pedigree` | S03's pedigree type |
| `small_variant_models` and `gene_posteriors` as plain dictionaries | S03's model groups and S01's posteriors | `S20Input` | the S01 and S03 contracts (S20-03) |
| injected `GeneTable`, dosage, frequency and recurrent tables | S06 gene models, the T4 snapshots and gnomAD-SV | `analyse` arguments | S06 and T4 connectors |
| `decisions` (resource id to a decision label) | the platform's recorded licence decisions | `S20Input.decisions` | the governance record in `genoarch_gov` |

## Backlog status (S20 §10)

| Task | Status | Reason |
| --- | --- | --- |
| S20-01 | BUILT | event id, typed models, strict input validation, fixtures from `S20_examples/` and two JSON Schema files in `schemas/` (IMP88; edited, unverified): `s20_input.schema.json` restates `S20Input.from_dict`, `s20_output.schema.json` names the required output fields and types the event, abstention and ledger items; `tests/test_json_schemas.py` pins both to the code constants and needs `jsonschema` (skipped when it is absent). An identifier-shaped case id or citation and a repeated file name are not expressible in a schema and stay checks of `from_dict`; the output schema stays open at the top level and inside `dosage`, `sections` and `points_to` |
| S20-02 | PARTIAL | build from header lengths only (`verified: false`, `tier_cap: B`) and a local `S02Sex`; no S02 routing, `counts.sv` or `permits` edit |
| S20-03 | NOT BUILT | contract edits to S03 to S06 are owner decision D-S20-6; those step packages do not exist here |
| S20-04 | BUILT | VCF and BED or TSV parsers, intervals, breakend pairing, seeded fuzz tests |
| S20-05 | BUILT | build, sex copy state, counts, burden check, chrM hand-off |
| S20-06 | PARTIAL | parts, exon hits and gene counts against the toy table; the spec states no NMD rule and MANE terms are UNVERIFIED |
| S20-07 | PARTIAL | as-of resolver and digests offline; the T4 snapshotter is not built (LICENCE D-S20-1) |
| S20-08 | PARTIAL | engine and `points_to` built; a human has not diffed the tables against the 2021 correction; 2H is always unassessable, 2E needs S04, gain codes are partly assessed |
| S20-09 | BUILT | Sections 3 and 4O and `origin` from the supplied roles |
| S20-10 | PARTIAL | frequency states from an injected replay table; no live gnomAD-SV client (O3) |
| S20-11 | PARTIAL | user evidence is validated and clipped; `suggested_evidence` 5A and PM3; the entry forms and wording review are not built |
| S20-12 | PARTIAL | ranking from injected posteriors; AnnotSV and SvAnna importers not built (licences) |
| S20-13 | NOT BUILT | repeat module, LICENCE D-S20-4 |
| S20-14 | PARTIAL | licence gate and `LICENCE_DENIED`; the AnnotSV E3 path is not built (D-S20-2, -3, -5) |
| S20-15 | PARTIAL | A1, A3, A4, A7 and A8 run; A2 needs ClassifyCNV and 200 ClinVar records; A5 needs the repeat module; A6 needs a named public cohort |
| S20-16 | NOT BUILT | GIAB data paths are UNVERIFIED in the spec |

## Spec conflicts

| Where | Spec wording | Here |
| --- | --- | --- |
| `S20_worked_example.synthetic.json`, `output.handoffs.to_S03` vs S20 §2 | a single sentence string | a list of objects (`event`, `variant`, `gene`, `from_model`, `relabel`, `flag`) |
| same file, `input.pedigree` vs S20 §2 `pedigree?: PED` | prose: "trio; proband affected, ..." | a roles map to sample names (shim); the input schema and `from_dict` both refuse the prose form (`tests/test_json_schemas.py`) |
| same file, `abstentions[].resolves_with[].action` vs `genoarch_schema.ResolveWith` | free text | a lower-case token plus `text`; the platform's closed token list was not read (UNVERIFIED) |
| S20 §5 abstention table vs a file set that yields no call | four codes, none for an empty result | `NO_CALLS` with the A10 reason `no_evidence_found` (a PICK, UNVERIFIED as a decision, VER11-013; the next-step token `supply_calls` is a pick too): header-only, all-dropped or only unbuilt kinds give verdict `abstained`, not `partial` |
| same file, `risk_ledger.stratum` | one string | `strata`, a list with an event count each, because a run holds several strata |
| S20 §4.1 "Merging callers is upstream" vs the task brief | merging is upstream of S20 | callers are merged here at overlap 0.8 (the task asks for it); if upstream also merges, the second pass finds nothing to merge |

## What this does not do

No variant or structural-variant calling; no clinical classification; no probability for CNV points (`p_calibrated` is null: none is validated); no mosaic events, no non-coding
effects, no long-read lane (S20 header); no repeat-expansion assessment; no network or file access in the library (only `example.py` and `cli.py` read files); no recorded licence decision is
ever made here; an abstention is never turned into a result, and a missing frequency or dosage row is not evidence of rarity or tolerance.

## UNVERIFIED (picks of this package, not facts from the spec)

- Rubric tables come from the spec's `s20_reference.py` and were not compared with Riggs 2020 or its 2021 correction; the closed `resolves_with` token list; the stage name `sv_cnv_analysis`.
- Size-bin edges other than 50 bp (1 kb, 10 kb, 100 kb, 1 Mb); common at allele frequency of at least 0.01 (maximum over matches); the cap of 200000 records and 100000 bytes per line.
- VCF interval taken as POS to END with the POS base included (the padding-base question is open); a `.` FILTER counts as not PASS; a symbolic `CNV` ALT without a copy number is dropped.
- Recurrent regions are flagged by reciprocal overlap of 0.8 and not withheld from scoring (the spec's "shown and flagged, not classed" can be read more strictly); `origin` values `inherited` and
  `unknown` (only `de_novo_candidate` is the spec's); INS and BND use `COMPLEX_REARRANGEMENT`; `NOT_QUERIED` when no frequency table was injected; the extra input keys `caller_names` and `decisions`.

## Decisions for the owner

D-S20-1 (read ClinGen and gnomAD-SV terms, O3, ClassifyCNV as a developer-CI oracle), D-S20-2 (E3 upload through AnnotSV on a worker), D-S20-3 (non-commercial for SvAnna), D-S20-4
(ExpansionHunter import-only or a v5.0.0 worker), D-S20-5 (DECIPHER), D-S20-6 (edits to S02 to S06). Until they are made, every non-synthetic resource is refused with `LICENCE_DENIED`
unless a decision label is supplied in `decisions`.
