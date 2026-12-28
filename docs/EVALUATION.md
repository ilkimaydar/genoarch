# Evaluation: what the reported accuracy shows and what it does not

Prepared 2026-12-23 from two internal analyses of the Step 1 evaluation: E0 (audit of source overlap) and E0b
(re-evaluation with each case's own paper withheld). Neither analysis changed the model, the data, the weights or the
index. Both are internal analyses produced within the project (with the AI assistance disclosed in the README); both
reports were marked as drafts when this page was prepared, and neither has been peer reviewed. Research use only.

## Summary

* The figures in the README, the Model card and the Method page (disease top-1 0.613, gene top-1 0.658) were measured with
  the case's own paper in the index (inflated by source-publication overlap). For 5,346 of the 6,726 test cases (79.5%) the
  case's own source paper is cited by the annotation rows of the case's own disease, and the disease-disjoint split does
  not remove those rows from the index.
* With that paper removed from the evidence (strict leave-publication-out), disease top-1 is 0.232 (95% CI 0.175-0.284)
  and gene top-1 is 0.305 (0.244-0.360). Under two-fifths of the reported disease top-1 and under half of the reported
  gene top-1 remain. For papers published in 2020 or later: 0.143 and 0.183.
* The temperature fitted on the calibration slice (0.1736) leaves the strict posteriors over-confident (mean top-1
  confidence 0.318 against disease top-1 accuracy 0.232). A refit under the same removal gives 0.2478.
* The strict figures can still be optimistic for cases not yet published (see What was not tested). None of the figures is a
  measurement on undiagnosed patients: Phenopacket Store holds solved, published cases and no open cohort of truly
  undiagnosed patients is available to us.

## How to quote the figures

Quote the strict pair with its interval: "disease top-1 0.232 (95% CI 0.175 to 0.284) and gene top-1 0.305 (0.244 to 0.360)
on 6,726 solved, published test cases, each case's own paper withheld from the evidence; for papers published from 2020 on,
0.143 (0.083 to 0.208) and 0.183 (0.117 to 0.254)". Where 0.613 and 0.658 are shown, label them "case's own paper in the
index (inflated by source-publication overlap)". Do not describe either pair as accuracy on unseen or undiagnosed cases.

## E0: the case's own paper is usually in the index

E0 compared the source paper of each Phenopacket Store case with the references of the HPO annotation rows that enter the
index. The case's paper is the single PMID in the phenopacket's `metaData.externalReferences`. A case overlaps when that
PMID is among the PMIDs in the `reference` field of the index rows of the case's own disease.

| Case set | Cases | Overlapping | Rate |
| --- | --- | --- | --- |
| Test (reported metrics) | 6,726 | 5,346 | 79.5% |
| Calibration | 3,619 | 2,368 | 65.4% |
| Evaluated (both) | 10,345 | 7,714 | 74.6% |

* The overlap is a lower bound: 46,985 OMIM rows cite no PMID and 115,745 Orphanet rows cite only ORPHA ids, so they cannot
  be traced to papers.
* In all 5,346 overlapping test cases a matching row has evidence code PCS (published clinical study), and 94.1% of the
  patients' HPO terms (45,368 of 48,204) are exact terms on rows citing the same paper. This is consistent with the same
  published cases feeding both resources; it does not prove that the same individuals were counted.
* On the full index, split by overlap, disease top-1 is 0.736 for the 5,346 overlapping test cases and 0.138 for the other
  1,380, and gene top-1 is 0.753 against 0.262. That gap is not the size of the leakage, because the two groups also differ
  in disease and paper. Within the 57 diseases that have both kinds of case, the difference in disease top-1 is +0.365
  (95% CI 0.234 to 0.489).

## E0b: strict leave-publication-out

### Method

The unit is a (PMID, disease) pair: 1,310 on the test slice (988 overlapping) and 466 on the calibration slice. In the
case's disease, each `phenotype.hpoa` row loses the case's PMID from its `reference` field. A row that names another PMID
stays, with its recorded frequency. A row left with no PMID is removed, even if OMIM, ORPHA or URL tokens remain. A
disease-term pair disappears when no row is left, the remaining rows are re-pooled by the repository's rule, and a disease
with no pair left leaves the index, so its cases count as misses. Of 22,444 rows citing the case papers in test units,
13,224 were removed and 9,220 trimmed; 556 overlapping cases are unchanged.

Checks: for 38 units the patched index was compared with a full rebuild by the repository's `build_index.py` (scores, ranks,
posteriors, information content, annotation blocks) and was bit-identical in 38 of 38 (217 cases). On the unchanged index the
harness reproduces 90 of 90 reported test metrics. Holding information content at full-index values changes disease top-1
from 0.2324 to 0.2328, which is immaterial.

Intervals are 95% percentile intervals from a cluster bootstrap over the 537 test diseases (2,000 resamples). Gene metrics
use the 6,584 cases whose gene is in the full index; a gene lost under strict removal is a miss. Abstain means a top-1
posterior below 0.5; ECE uses 15 equal-width bins.

### Disease (default configuration, T 0.1736; 6,726 cases, 1,380 of them non-overlapping)

| Index | top-1 | top-3 | top-10 | MRR |
| --- | --- | --- | --- | --- |
| Full index (reported) | 0.613 (0.557-0.667) | 0.695 (0.638-0.750) | 0.764 (0.709-0.815) | 0.667 (0.612-0.720) |
| Strict leave-publication-out | 0.232 (0.175-0.284) | 0.316 (0.250-0.376) | 0.393 (0.324-0.453) | 0.289 (0.228-0.344) |
| Date variant (a floor, not a headline) | 0.025 (0.012-0.040) | 0.048 (0.027-0.073) | 0.087 (0.053-0.128) | 0.046 (0.028-0.067) |
| Non-overlapping cases, full index | 0.138 (0.093-0.201) | 0.230 (0.162-0.316) | 0.333 (0.249-0.435) | 0.208 (0.152-0.281) |

### Gene (6,584 cases, 1,264 of them non-overlapping)

| Index | top-1 | top-3 | top-10 | MRR |
| --- | --- | --- | --- | --- |
| Full index (reported) | 0.658 (0.609-0.707) | 0.737 (0.688-0.785) | 0.818 (0.775-0.859) | 0.712 (0.666-0.758) |
| Strict leave-publication-out | 0.305 (0.244-0.360) | 0.392 (0.326-0.453) | 0.489 (0.424-0.549) | 0.367 (0.307-0.423) |
| Date variant (a floor, not a headline) | 0.122 (0.085-0.162) | 0.188 (0.139-0.238) | 0.277 (0.218-0.336) | 0.175 (0.132-0.218) |
| Non-overlapping cases, full index | 0.262 (0.184-0.344) | 0.367 (0.278-0.459) | 0.514 (0.412-0.611) | 0.344 (0.262-0.429) |

The date variant removes, in addition to the strict removal, the rows of the case's disease whose earliest `biocuration`
date is on or after the paper's first publication date. Publication dates were looked up in Europe PMC by PMID (all 1,729
found; 25.9% fall on the first of a month, often month-only precision). Curation is recent: 61% of rows have an earliest date
in 2022 or later, so the diseases of 3,750 cases are emptied. It is a floor for a newly described disease, not a
headline.

### Abstention and calibration (answer when confidence is 0.5 or more)

| Index and T | Abstain | Accuracy when answering | AUROC | ECE |
| --- | --- | --- | --- | --- |
| Full, 0.1736 (reported) | 0.521 (0.469-0.571) | 0.910 (0.875-0.940) | 0.891 (0.865-0.913) | 0.119 (0.087-0.152) |
| Strict, 0.1736 | 0.751 (0.706-0.794) | 0.570 (0.454-0.656) | 0.824 (0.783-0.859) | 0.090 (0.065-0.126) |
| Strict, refit 0.2478 (NLL) | 0.869 (0.828-0.905) | 0.687 (0.541-0.786) | 0.806 (0.753-0.851) | 0.059 (0.041-0.095) |
| Non-overlapping, full, 0.1736 | 0.800 (0.713-0.870) | 0.341 (0.191-0.506) | 0.740 (0.640-0.821) | 0.134 (0.087-0.194) |

The reported temperature leaves full-index posteriors under-confident (mean top-1 confidence 0.501, accuracy 0.613) and
strict posteriors over-confident (0.318 against 0.232). The refit uses the repository's minimum-NLL grid on the calibration
slice under its own strict index (3,026 of 3,619 cases; the 593 whose disease vanished cannot enter an NLL) and raises T
from 0.1736 to 0.2478; a binary cross-entropy refit that includes them gives 0.2253. The rule answers 47.9% of cases on the
full index (91.0% correct), 24.9% under strict removal with the reported temperature (57.0% correct) and 13.1% after the
refit (68.7% correct).
The strict share of cases answered, 0.249 (0.206-0.294), is one minus the strict abstain rate of the table (0.751, interval 0.706-0.794): the
intervals are percentile bootstrap intervals, which map to one minus their two ends (E0b_results.tsv, the abstain row of the strict, reported-temperature
configuration).

The open-world test (100 null patients, abstain when p is above 0.05; the repository's 200-case subsample) abstains for
24.5% of cases on the full index and 30.0% under strict removal (Wilson 95% interval 24.1% to 36.7%), and for 27.9% of the
43 of those cases whose disease left the index. It asks whether the patient resembles any disease more than random phenotype sets do,
not whether the right disease is present, so it does not register the loss.

### By publication date of the case's paper (disease and gene top-1, full / strict)

| Paper published | Cases | Disease left the index | Disease top-1 | Gene top-1 |
| --- | --- | --- | --- | --- |
| before 2010 | 948 | 3.5% | 0.596 / 0.388 | 0.681 / 0.485 |
| 2010-2014 | 723 | 8.4% | 0.732 / 0.380 | 0.786 / 0.509 |
| 2015-2019 | 1,700 | 5.1% | 0.504 / 0.258 | 0.555 / 0.362 |
| 2020 or later | 3,355 | 37.2% | 0.647 / 0.143 | 0.678 / 0.183 |

### Where the loss comes from

* 1,430 cases (21.3%, 194 diseases) sit in diseases whose whole annotation rests on the case's paper. Those diseases leave
  the index and count as misses (full-index disease top-1 on them: 0.799). They account for 0.170 of the 0.381 loss in
  disease top-1 (95% CI of the loss 0.328 to 0.440); thinner annotation of the other diseases accounts for 0.211. The loss in
  gene top-1 is 0.353 (0.302 to 0.413).
* On the 5,296 cases whose disease stays in the index, strict top-1 is 0.295 (0.228 to 0.355) for disease and 0.388
  (0.320 to 0.450) for gene, against 0.563 and 0.624 on the full index.

### Is the overlap advantage gone?

Within the 57 diseases that have both overlapping and non-overlapping cases, the Mantel-Haenszel advantage of overlapping
cases was +0.365 (0.234 to 0.489) for disease top-1. After strict removal it is +0.018 (-0.116 to +0.142); for gene top-1,
+0.336 becomes +0.041 (-0.101 to +0.168). No residual advantage is detectable, but 57 diseases cannot exclude one up to
about 0.14.

### Sensitivity

* Removing the PMID from every disease that cites it, not only the case's disease, gives disease and gene top-1 of 0.233 and
  0.303.
* Removing every row that cites the PMID (whole-row removal) gives 0.034 (0.024-0.047) and 0.129 (0.095-0.172). That also
  removes support that other papers give, so it is a floor, with strict removal the matching ceiling.
* The share of the patients' terms that are directly annotated to the case's disease is 95.4% on the full index for
  overlapping cases, 40.5% under strict removal and 1.9% under whole-row removal; for non-overlapping cases it is 42.8%.

## What was not tested

* **Citations that cannot be resolved to a paper.** After strict removal, 18.7% of the remaining disease-term pairs of
  surviving diseases (median 3.2%; 14.8% before) carry no PMID. If any of that evidence comes from the case's own paper,
  nothing here removes it and the strict figures stay optimistic. Retained rows that cite several PMIDs may also pool the
  paper's patients in their frequencies; whole-row removal brackets this. Gene top-1 on the 1,430 cases whose disease left is
  0.4%, so other entries rarely rescue them.
* **The same individual in several papers.** PMIDs cannot reveal one patient reported in more than one paper. A weak proxy
  (same disease and an identical set of present terms under another PMID) finds 121 cases with at least 3 terms (40 on
  test), 27 with at least 5 (3 on test) and none with 8; 18 PMIDs occur in both slices.
* **Newly discovered genes.** Gene-disease links stay in the index, so the gene metrics say nothing about newly discovered
  genes.
* **Split by paper or time.** The split is by disease, not by paper or date. The blend weight and temperature were chosen on
  the calibration slice with each case's own paper in the index; the temperature refit is above, and the best blend weight
  moves from 0.05 to 0.2 with a change of +0.001 in calibration MRR, which the experiment judged immaterial.
* **A residual advantage of up to about 0.14.** The within-disease comparison uses 57 diseases and cannot exclude one.
* **The reference group.** The non-overlapping cases (disease top-1 0.138, gene top-1 0.262) have no resolved citation to
  their paper but are not a random sample: Glass syndrome supplies 157 of the 1,380.
* **Dates.** Publication dates were looked up in Europe PMC and not cross-checked against a second source.
* **What E0 did not check.** The overlap audit did not check the licence terms of HPO, Phenopacket Store and OMIM, the
  GitHub-side asset digests of the downloads or the run commit named in the repository documents; E0b leaves these caveats
  in place.
* **Undiagnosed patients.** No evaluation here uses cases that are not yet published.
* **Terms that would most change the ranking (a research hypothesis).** The simulation reported in the Model card ran with the case's own paper in the index;
  E0b did not repeat it without that paper.

## Sources and provenance

The figures above are copied from the following files, which are held by the maintainers outside this repository together
with the E0b scripts, per-case results and checksums. The strict figures therefore cannot be re-run from this repository
alone.

Thirteen of the strict values of the default configuration (blended, all sources), with their intervals, are copied into
`web/data/strict_evaluation.json` by `scripts/build_strict_evaluation.py`, which refuses an `E0b_results.tsv` whose checksum differs
from the one below. The method card serves them as its `strict_leave_publication_out` block, and every headline key of the card
names its strict partner in `evaluation_labels`.

| File | Bytes | sha256 |
| --- | --- | --- |
| `E0_leakage_audit.md` (E0 report) | 11,565 | `ff7c729569853c6ab55940a17b18012b3020c01b6c38a819af7f07995b284aa6` |
| `E0_overlap_by_case.tsv` (per-case overlap flags) | 1,871,908 | `a10e767e1759f48d4261bcbfa5f0c51ced16ecf9fe7ffe7d44b3f19a9c5fa190` |
| `E0b_report.md` (E0b report) | 11,088 | `7a44103ea4627ae1740a2f9644b14763cc4aa33da0d18fad28d021e2ebd1d796` |
| `E0b_results.tsv` (one row per variant, stratum, temperature, configuration and metric) | 840,604 | `1af29794fde1b46d705e312fc9d50a477fbd47208c16bb5425095364a82dab39` |

Inputs: HPO ontology release 2026-09-01 and annotation release 2026-09-02, Phenopacket Store 0.1.27 and the committed index
`web/data/index.json.gz` (sha256 `9ff8cc6bf2fa9d8bd64a65e56aecf49e15ca48e7d3eb10f1e20bd88c53aade02`); E0 rebuilt the index
from the pinned downloads with `scripts/build_index.py` and obtained a byte-identical file. The point values in the
first column of the README table come from the logged run `run_20261118T224839Z` (see
[evaluation/README.md](evaluation/README.md)); E0b reproduces them on the unchanged index.

## Reproducing the evaluation

The E0 and E0b scripts, the input manifest, the per-case results and checksums are collected in a research archive with the
planned title "Research archive: E0 leakage audit and E0b strict leave-publication-out evaluation of Genoarch Step 1" and the
identifier DOI_TO_BE_ASSIGNED. **The archive has not yet been deposited**: the identifier does not exist and nothing can be
fetched from it yet. When it is deposited, its `README.md` explains how to rerun both analyses from the pinned inputs, and
this section will give the identifier.

The figures it is meant to reproduce, from the E0b report (default configuration, blended, all sources, T 0.1736; 6,726 test
cases from 537 diseases; 95% intervals by cluster bootstrap over diseases):

| Index | Disease top-1 | Gene top-1 |
| --- | --- | --- |
| Case's own paper in the index (inflated by source-publication overlap) | 0.613 (0.557-0.667) | 0.658 (0.609-0.707) |
| Strict leave-publication-out, case's own paper withheld | 0.232 (0.175-0.284) | 0.305 (0.244-0.360) |

Status: provisional. Both analyses were run by AI agents, and no person has reproduced them. Quote the two rows together.
