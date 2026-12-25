# genoarch_variants

Step 2 of the platform: **variant ingestion and QC** (spec S02) with its sub-steps 2a to 2c (spec SB1), as an offline, deterministic Python package.
Output ID IMP22, version 0.1.0.

**Research use only.** The package gives a technical triage of a variant file. It makes no diagnosis, no clinical classification and no treatment or dose statement,
and when it cannot answer it abstains with a reason and a way forward. **Every input shipped here is synthetic** and says so on its first line
(`SYNTHETIC, not a real person`). This release reads only files that carry that marker, so no real person's genotype lines can enter it by accident.
Nothing is sent anywhere: there is no network call, no `bcftools`, no `htslib`, no liftOver chain file.

## What it does

`run_s02(text, ...)` takes VCF-style text (a string, a list of lines or a file object) and:

1. reads it (`vcf.py`), keeps only contig lengths from the header, counts every other header line by class and drops it, and renames the samples `S1`, `S2`, ...;
2. tests the genome build from the reference alleles at the pinned probe-panel positions with an exact binomial test (S02 section 4.3), and abstains with
   `BUILD_CONFLICT` or `BUILD_UNDETERMINED` using the fixed texts of S02 section 5 (the header is a hypothesis, never proof);
3. splits multiallelic records, trims and left-aligns each allele with `genoarch_interop.normalise_variant` against the pinned reference slices, and gives **every record
   one disposition (kept, flagged, dropped) and a reason code** from named, versioned thresholds (`QcThresholds`, `s02-r1-defaults` 0.1.0);
4. computes the eight QC metrics per sample and tests each against a reference cohort with a split-conformal p-value and a Holm step-down (S02 section 4.6, 4.7), then sets
   tier A, B or C or abstains;
5. checks the sample against the declared sex (needs an injected allele-frequency source) and, for a declared trio, Mendelian errors and kinship (section 4.8);
6. reads the SB1 2a pipeline fingerprint from the header (caller, aligner, merger stamps, reference flavour, calling mode, discarded-line counters);
7. returns an egress-safe `S02Report` (no coordinates, names, per-sample vectors or digests of a person's data), its canonical JSON, a `genoarch_schema.StageResult`,
   and a memory-only `VariantSet`; every report passes a lint and, when a governance record is given, the `genoarch_gov` gate (level E0) and the `genoarch_privacy` detector first;
8. writes `genoarch_prov` events (`stage_started`, `stage_succeeded` or `stage_abstained`, `report_emitted`) with counts and codes only;
9. separately, `coverage_for_run` builds a callable mask from a gVCF's reference blocks and variant sites and returns exon and gene coverage lenses for the current run
   against a pinned exon table (SB1 2c, current-run lens only), with limitation payloads, abstentions and device-only regions kept apart from the report.

## Worked example (synthetic)

The input `examples/synthetic_single_grch38.vcf` is one invented sample on the invented reference in `examples/synthetic_reference.tsv`, with a few deliberately bad
records (a failed filter, low depth, a symbolic allele, a wrong REF, a duplicate, an unknown contig, one multiallelic record, one indel in a repeat).
The register `examples/synthetic_register.tsv` pins the three synthetic assets by SHA-256; a changed byte leaves that asset out and caps the tier at B.

Run the two examples below from the repository root, with this package and the six siblings that it imports on the path (the tests put them there in `conftest.py`; outside pytest set it yourself):

```bash
export PYTHONPATH=packages/genoarch_variants:packages/genoarch_schema:packages/genoarch_prov:packages/genoarch_resources:packages/genoarch_interop:packages/genoarch_gov:packages/genoarch_privacy
```

```python
from pathlib import Path

from genoarch_resources import Register
from genoarch_variants import Declared, load_bundle, run_s02

here = Path("packages/genoarch_variants/examples")
register = Register.from_files([here / "synthetic_register.tsv"])
bundle = load_bundle(
    register,
    here,
    reference=("SYN-V01", "synthetic_reference.tsv"),
    panel=("SYN-V02", "synthetic_panel.tsv"),
    qc_reference=("SYN-V03", "synthetic_qc_reference.json"),
)
run = run_s02(
    (here / "synthetic_single_grch38.vcf").read_text(encoding="utf-8"),
    at="2026-12-25T00:00:00.000Z",
    run_id="run_readme",
    declared=Declared(assay="WES"),
    bundle=bundle,
)
r = run.report
print(r.verdict, r.qc_tier, r.build.determined, r.build.verified)
print(r.counts.records, r.record_qc.kept, r.record_qc.flagged, r.record_qc.dropped)
print(sorted(r.record_qc.by_reason.items()))
print([f"{q.metric}:{q.state}" for q in r.qc])
print(r.permits)
```

Printed result (the test `tests/test_var_readme.py` runs this block and compares):

```text
pass B GRCh38 True
92 87 5 7
[('DROP_DUPLICATE_KEY', 1), ('DROP_INVALID_ALLELE', 1), ('DROP_REF_MISMATCH', 3), ('DROP_SYMBOLIC_ALLELE', 1), ('DROP_UNKNOWN_CONTIG', 1), ('FLAG_FILTER_NOT_PASS', 1), ('FLAG_HET_BALANCE', 1), ('FLAG_LOW_DEPTH', 1), ('FLAG_LOW_GQ', 1), ('FLAG_UNNORMALISABLE', 1), ('KEPT_ALL_GATES', 87)]
['titv:ok', 'het_hom_ratio:ok', 'indel_ratio:ok', 'f_roh:unassessable', 'variant_count:ok', 'mean_dp:ok', 'allele_balance_het:ok', 'contamination:unassessable']
{'singleton': True, 'recessive': True, 'denovo': 'n/a', 'segregation': 'n/a', 'mito': 'n/a'}
```

Reading it: the build is GRCh38 and verified by content (57 of 60 panel sites match, `n_min` 49 at the default design); the verdict is pass at tier **B**, not A, because
`f_roh` is not built (no runs-of-homozygosity module) and S02 section 5 requires all eight checks for A; 92 alleles were passed on after splitting (87 kept, 5 flagged)
and 7 were dropped, each with its reason. The full canonical report is the golden file `tests/golden/single_report.json`. Two more examples run the same way:
`synthetic_trio_grch38.vcf` (a declared trio: kinship and Mendelian checks pass, `denovo` and `segregation` are permitted; golden `trio_report.json`) and
`synthetic_conflict_rewritten_header.vcf` (the header says GRCh38 but the reference alleles match GRCh37: `BUILD_CONFLICT`, no variants passed on; golden `conflict_report.json`).

### Second example: the coverage lens of the current run (SB1 2c, synthetic)

```python
from pathlib import Path

from genoarch_variants import ExonTable, coverage_for_run, parse_vcf

sb1 = Path("packages/genoarch_variants/examples/spec_copies/SB1/data")
table = ExonTable.from_text((sb1 / "synthetic_exons.tsv").read_text(encoding="utf-8"))
parsed = parse_vcf((sb1 / "synthetic_sample.g.vcf").read_text(encoding="utf-8"), require_synthetic_marker=False)
result = coverage_for_run(parsed, table, ["SYN_GENE_A", "SYN_GENE_B", "SYN_GENE_C", "SYN_GENE_D", "SYN_GENE_X"])
print(result.verdict, [(lens["gene"], lens["state"], lens["callable_fraction"]) for lens in result.lenses])
print([a["code"] for a in result.abstentions])
```

```text
partial [('SYN_GENE_A', 'assessed_with_gaps', 0.6536), ('SYN_GENE_B', 'assessed_with_gaps', 0.2719), ('SYN_GENE_C', 'assessed_adequately', 1.0), ('SYN_GENE_D', 'coverage_unknown', None)]
['GENE_NOT_RESOLVED', 'COVERAGE_UNKNOWN']
```

The SB1 data files carry their own synthetic marker (`##SYNTHETIC=true` in the gVCF, `SYNTHETIC` on the first line of the exon table), not the S02 marker line, so this example tells the reader not to demand the S02 one; the exon table reader still refuses a table that does not say SYNTHETIC. The four lenses equal the `RUN` lenses of the SYNTHETIC expected report `example_2c_report.json` field by field (tests in `tests/test_var_coverage.py`). Gene A exon 2 has 80 of 102
assessed bases callable; gene D lies on a contig with no record, so its coverage is unknown, never zero.

## Public API

| Name | What it is |
|---|---|
| `run_s02(source, *, at, run_id, declared, pipeline_declared, thresholds, bundle, log, allele_freq, hmac_key, governance_record, now)` | the whole step; returns `S02Run(report, report_json, result, variant_set, egress, fingerprint)` |
| `parse_vcf`, `VcfFormatError` | the reader; fixed error codes, no file content in a reason |
| `load_bundle`, `load_pinned_asset`, `ResourceBundle`, `ReferenceSlices`, `BuildPanel`, `PinError` | pinned synthetic assets checked against a `genoarch_resources` register |
| `test_builds`, `decide_build`, `n_min_table`, `binom_sf`, `binom_cdf`, `round_sig` | build detection and its design table (reproduces the six cells of S02 section 5) |
| `normalise_records`, `RECORD_REASONS` | split, trim, left-align, one disposition and reason per record |
| `QcThresholds`, `conformal_p`, `holm_reject`, `min_reference_size` | named thresholds and the outlier engine |
| `mendel_error_rate`, `kinship_king` | trio checks |
| `HeaderClassifier`, `build_fingerprint`, `PipelineDeclared`, `PipelineFingerprint` | SB1 2a |
| `coverage_for_run`, `ExonTable`, `CoverageRunResult`; module `intervals` (`normalise`, `union`, `intersect`, `subtract`, `length`) | SB1 2c current-run lens and its interval engine |
| `make_abstention`, `to_stage_abstention`, `TEMPLATES`, `A10_REASON` | abstention records with the fixed texts |
| `lint_report`, `screen_report`, `assert_egress_safe`, `EgressViolation` | the egress screen |
| `S02Report`, `S02Variant`, `VariantSet`, `Declared`, `PedMember`, `LabQc` | models; `VariantSet` refuses pickling and serialising |
| module `schema_export` (`s02_report_schema`, `s02_report_schema_text`); file `schemas/s02_report.schema.json` | the JSON Schema of the S02 report, exported from the model (S02 T-01); model-derived, not the spec's own wording (UNVERIFIED); `tests/test_var_schema_export.py` checks it against the model and the three golden reports |

## Integration shims

| Shim | Why | Where |
|---|---|---|
| `S02Variant`, `SampleCall`, `VariantSet` (local models) | the S03 package (`genoarch_annotate`) exists but this package does not import it, so S02 hands over this shape (S02 section 2, `VariantSet.variants`); replace by the S03 type when it is wired in | `models.py` |
| `StageResult` stage token `variant_ingest_qc` | the stage token is this package's choice (the specs name no token) | `pipeline.py` |
| synthetic reference slices, probe panel and QC cohort | the real assets need licence checks (S02 T-04, T-09) | `examples/` |

No stage package is imported that does not exist.

## What it does not do (and why)

- No BCF, gzip or streaming reader (text only); no `bcftools` parity run; no liftOver (chain-file licence is an owner step); no ancestry, ROH or CHARR contamination
  estimate; no browser or UI; no real reference cohort. Each is a backlog task listed in `IMP22_report.md`.
- It does not verify a declared sex, build, assay, pedigree or lab contamination; these are attested inputs and the report says so.
- SB1 2b (prior-test coverage kinds: BED, region thresholds, per-gene tables, coded statements) is not built. SB1 2c is built for the current run only (the `GVCF_BLOCKS` lens);
  `next_evidence`, calibration, the `PARALOG_RISK` and `DARK_REGION` flags and the limitation text of `not_assessed` genes are not built.

## Spec conflicts and gaps (summary; details in `IMP22_report.md`)

- S02 gives one `qc_tier` per file; for a multi-sample file this package reports the least favourable tier over samples (decision for the owner).
- S02 section 5 lists six abstention codes; the package also uses `QC_FAILED` (two or more technical checks rejected, section 5 tier rule) and `PIPELINE_UNDECLARED` (SB1 section 5).
- SB1 limits `denovo_permit` to ok, limited and not_assessed; S02's `permits.denovo` is boolean or `"n/a"`. The package keeps the two separate.

## Known limits

- `coverage_for_run` with an empty gene list returns the verdict `abstained` with no abstention record (VER11-031). SB1 section 5 and its schema enum name no code for it, so adding a record needs a spec decision (a new code, or an input error instead of a verdict). `tests/test_var_coverage_empty_genes.py` records it as a strict expected failure (IMP83-N02).
- The lenses, limitation payloads, abstentions and parameters of `coverage_for_run` validate against the SB1 coverage report schema (a byte copy of the spec's file in `examples/spec_copies/SB1/schemas`, checked by `tests/test_var_sb1_schemas.py`; SB1-14, schemas part). The report envelope, the next-evidence kinds and the S17 hook are not built.

## UNVERIFIED in this package

Record reason-code names (S02 section 4.7 asks for reasons but lists none); the kinship formula and the Mendelian error limit (placeholders, `QcThresholds`);
the X pseudoautosomal intervals (from memory, used only with an injected allele-frequency source); the indel ratio definition (insertions over deletions);
the genotype recoding of split records (bcftools parity not run); the A10 reason picked for each S02 abstention code; the DP, GQ and balance defaults (taken from S03 section 4.5, which marks them
engineering defaults). Every threshold carries its source in `genoarch_variants.models.THRESHOLD_SOURCES`.

## Run the tests

From the repository root, with the shared environment (no install, no network):

```
nice -n 10 <python> -m pytest -q -p no:cacheprovider packages/genoarch_variants
```

`GENOARCH_UPDATE_GOLDEN=1` rewrites the golden files; review the diff before committing it.
