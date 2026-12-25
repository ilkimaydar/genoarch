# genoarch_omics

Step 7 "multi-omics corroboration" (S07) with its sub-steps 7d (methylation episignatures) and 7e (long-read evidence) of SB6.
Research use only. Nothing here gives clinical advice, and every example is synthetic and says so.

The package turns a researcher's candidate-level omics results into likelihood ratios, updates the candidates' posterior, and applies the
**calibrated-power rule**: a clean result counts against a candidate only when the assay had enough calibrated power to see the expected effect.
When it did not, the candidate keeps its rank and the output says why, with the exact `S07-ABSTAIN-POWER` message and the evidence that would test it.

Specs: `S07 - Multi-omics corroboration.md` and `SB6 - Multi-omics sub-steps 7d and 7e.md` (sections cited as S07 n / SB6 n below).
Numbers for the spec's own examples are reproduced by the tests (see "Tests").

## Worked example

Inputs are in `examples/` (every file starts with a SYNTHETIC header; the counts are the invented numbers of the S07 worked example):

```
R=<clone root>      # the absolute path of this repository
PYTHONPATH=$R/packages/genoarch_omics:$R/packages/genoarch_schema:$R/packages/genoarch_interop:$R/packages/genoarch_resources:$R/packages/genoarch_prov \
  python -m genoarch_omics example          # prints the summary; add --json for the S07 output
```

An excerpt of `examples/worked_example.golden.txt` (the file goes on with 7d for 14 candidates in both release modes, and 7e for 5 long-read sets):

```
S07 verdict: partial; K = 3 pre-specified tests; calibration table syn-cal-0.1 (SYNTHETIC).
  c1 GENE_A (LoF_NMD): prior 0.45 -> LR 0.3114 (supporting_against; contradicted) -> posterior 0.063; rank 1 -> 3
  c2 GENE_B (GoF_DN):  prior 0.3  -> LR 1.0 (indeterminate; uninformative)         -> posterior 0.1349; rank 2 -> 2
  c3 GENE_C (splice):  prior 0.15 -> LR 11.2251 (moderate_for; corroborated)       -> posterior 0.7571; rank 3 -> 1
  abstention: S07-ABSTAIN-POWER: allelic of cultured_fibroblast cannot test GENE_A for LoF_NMD. ... its rank is unchanged. ...
  next evidence deeper_rna_coverage: c1 allelic lane: at least 40 reads at the variant site; model power 0.9568; EIG 0.1757 bits
```

Walk-through. (1) Three tests are pre-specified, so K = 3 and a lane row is a hit when `min(1, 3p) <= 0.05`. (2) c1 expression: no hit; model power 0.9907,
calibrated power lower bound 0.93 (injected power map), cell sensitivity 34 of 40 gives a lower bound 0.7515, so `s_lo = 0.6989`; the noise-hit rate upper
bound is 0.0331, so `LR- = (1 - 0.6989) / (1 - 0.0331) = 0.3114`. (3) c1 allelic: 8 reads give model power 0.1678 and a calibrated bound of 0, below the gate 0.5,
so the lane is `not_testable` with LR 1 and the exact message. (4) c2 is `GoF_DN`: no expected signature, LR 1 always (S07 AT6). (5) c3 splicing is a hit,
`LR+ = 0.7354 / 0.0655 = 11.23`. (6) The posterior is `prior x LR`, normalised with none-of-the-above fixed at LR 1. (7) The risk ledger carries
`1 - s_lo = 0.3011` for the strongest contradiction in force. The golden JSON is `examples/S07_output.golden.json` (the output under a SYNTHETIC header; the strict output model itself has no header field).

## Public API

| Name | What it does |
| --- | --- |
| `S07Input`, `Candidate`, `Lane`, `LaneRow`, `Reference`, `parse_model` | strict input contract (S07 section 2); any extra field refuses the whole bundle with `S07-BUNDLE-INVALID`, naming places and never values |
| `CalibrationTable`, `CalibrationCell`, `PowerStep` | injected calibration: cell counts, release flag, power map (empty at release, so nothing is down-ranked) |
| `run_s07(bundle, calibration, sample=, methylation=, long_read_evidence=, config=)` | LR conversion, calibrated-power rule, combination, posterior, abstentions, next evidence, risk ledger |
| `S07Output`, `CandidateVerdict`, `LaneVerdict`, `AbstentionRecord`, `NextEvidence`, `RiskLedger` | outputs; `output_hash()` is the SHA-256 of the canonical JSON |
| `combine_lanes`, `update_posterior`, `rank_order`, `expected_information_gain` | combination and posterior arithmetic |
| `load_registry`, `load_methylation_case`, `run_7d`, `lane_verdict_from_7d`, `by_candidate` | 7d: signature registry (injected), gates in fixed order, LR, closed `resolves_with` lists |
| `load_long_read_case`, `run_7e`, `phase_call` | 7e: pipeline, build and identity gates, concordance labels, strict phase rule; no score |
| `persistence_decision`, `effective_class`, `class_letter` | class D content is never persisted (S07 AT8); descriptors are |
| `candidates_from_s05`, `S05Ranked`, `S05Hypothesis` | integration shim for Step 5 |
| `emit_provenance` | `stage_started` and one terminal event through `genoarch_prov` |
| `betainc`, `binom_cdf`, `nb_cdf`, `cp_lower`, `cp_upper`, `nb_power_lower`, `binom_power_lower`, `entropy_bits` | numpy-only statistics |
| `lint_tree`, `lint_wording` | forbidden-wording lint over any output |
| `python -m genoarch_omics.export --write DIR` / `--check DIR` | JSON Schemas in `schemas/` |

Compositions by import only: `genoarch_schema` (hash, `Denial`), `genoarch_interop` (variant and contig normalisation, abstention conversion),
`genoarch_resources` (licence class letters), `genoarch_prov` (events). Not imported, and why: `genoarch_dag` (it makes run records; events are written directly),
`genoarch_gov` and `genoarch_privacy` (the strict schema has no free-text field to govern), `genoarch_connectors` (nothing is fetched), `genoarch_phenotyping` (Step 1 is not consumed).

## What it does not do

- It runs no outlier pipeline, no methylation classifier and no long-read caller; the researcher's pipelines run at the researcher's site and only rows arrive.
- It ships no real calibration table, no real signature registry and no real long-read pipeline registry. At release the calibration flag is off, so a clean result
  never lowers a rank and a hit is corroboration capped at 4.3 (S07 section 5). The numbers in `examples/` are invented.
- It gives no probability for 7e (`p_calibrated` is null, `guarantee` is `none`), and a long-read result never changes a rank.
- It gives no clinical advice, no treatment information and no classification of a variant for care. It never turns an abstention into a positive.

## Integration shims

| Shim | Stands in for | Where | Replace by |
| --- | --- | --- | --- |
| `S05Ranked`, `S05Hypothesis`, `candidates_from_s05` | Step 5 output (IMP27 has no package yet); the fields S07 reads; mechanism defaults to `unknown` (cannot contradict) | `genoarch_omics/shims.py` | an import of the S05 types |
| `SampleDescriptor` | the sample's own build, annotation, strand, pairing, library (S07 section 2 has only `tissue`); field names UNVERIFIED | `genoarch_omics/models.py` | an S07 contract field |
| `CalibrationTable` | the calibration release (S07 section 5): cells, flag, power map | `genoarch_omics/calibration.py` | the registry file that task 9 and 11 produce |

## Spec conflicts (both wordings; the package follows S07 and SB6 as stated in the first column)

| Where | Wordings | Package |
| --- | --- | --- |
| S07 section 4 text and SB6 conflict row 3 against `S07_output.synthetic.json` and `s07_worked_example.py` | `LR- = (1 - s_lo) / (1 - f_hi)` against the example's 0.3027, which divides by `1 - f_lo` (0.9945) | follows f_hi: 0.3114, posterior 0.063, EIG 0.1757 bits; the f_lo numbers (0.3027, 0.0614, 0.7585, 0.1351, 0.1722) are reproduced by a test |
| S07 section 2 `variant: HgvsG` against S05 `chrom-pos-ref-alt` | two forms | opaque validated label, both accepted |
| S07 lane enum against SB6 | no methylation lane against a `methylation` lane | `methylation` is a lane of the output only; the input enum is unchanged |
| SB6 `Signature.source_doi` against the fixture `source` | two names | both accepted, one required |
| SB6 section 2 `LongReadEvidence` against `expected_7e` | `p_calibrated` and `guarantee` per set against once at top level | per set |
| strength words: S07 `moderate_for`, `supporting_against`, `indeterminate` against SB6 `moderate`, `supporting`, `none` | two vocabularies | S07 words per candidate, SB6 words per 7d lane record |

## UNVERIFIED (picked here, no spec value)

Codes `S07-ABSTAIN-REF` and `S07-ABSTAIN-ASOF`; the wording of the swap, reference and as-of messages (the power message is exact); default LR 4.3 for a hit with no
cell counts (set `EngineConfig.uncalibrated_hit_lr` to 1.0 to switch off); wrong-direction hit gives `not_testable`; net LR of a discordant candidate is the clipped
product; metabolite-lane signature rules; protein and metabolite cell-id abbreviations; the expected allelic alt fraction 0.2 and the read-depth ladder (10 to 320);
`GENOTYPE_NOT_SUPPORTED` reason; stage name `multi_omics_corroboration`; the mapping of 7d codes to A10 abstention reasons; the S07 stage's `n_min` rule applied to both arms of a cell.

## Decisions for the owner

1. Which wording does the spec keep for LR-: f_hi (section 4) or f_lo (the example)? 2. Who writes the S05 contract field for `mechanism`, `s04_bin` and `expected_fc`?
3. Real calibration needs the labelled data of S07 tasks 10 and 11; until then the release flag stays off. 4. Where do the 7d registry (SB6-03) and the 7e pipeline registry (SB6-04) live?

## Tests

`python -m pytest packages/genoarch_omics` from the repository root: 279 tests pass on Python 3.12 and on 3.13 in the run of 2026-12-25 (4.74 s to 9.49 s on 3.12 and 5.54 s to 9.03 s on 3.13 on a shared machine; the count is
that of the runs, not a promise for later changes); no network, no browser, no GPU, no environment variable. Ruff 0.17.8 and 0.4.0 report no findings.
Statistics are tested against hand-computed values (exact sums, closed forms) and the numbers that the specs print. Lint: ruff, line length 160, rules E, F, W, I.
`tests/test_acceptance_map.py` ties `acceptance.py` to the S07 criteria registered in `genoarch_qa`; BLOCKED items need real data that this package must not invent.
