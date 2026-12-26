# Model card: Genoarch engine 0.1.0

## Summary

A phenotype-similarity ranker with a fitted temperature. Inputs: HPO terms marked present or absent. Outputs:
probabilities over diseases and genes, uncertainty measures, an open-world (abstain) flag, the terms that would most
change the ranking (a research hypothesis) and gene hypotheses. No neural network and no patient data are part of the model; the only fitted
parameters are the blend weight w, the absent-term weight beta and the temperature T.

## Intended use

Research prioritisation in undiagnosed disease studies. Not for diagnosis, screening, treatment or any
clinical decision. Not a medical device.

## Parameters

Fitted on the calibration slice (3,619 Phenopacket Store cases from a disease-disjoint split), per mode and
disease universe. In that slice 2,368 of 3,619 cases (65.4%) have their own source paper cited by the annotation rows
of their disease, so the fits saw evidence that includes the case's own paper (see [EVALUATION.md](EVALUATION.md)):

| Mode | Universe | w | beta | T |
| --- | --- | --- | --- | --- |
| blended (default) | all (default) | 0.05 | 0 | 0.173602 |
| blended | omim | 0.10 | 0 | 0.172491 |
| asymmetric | all | 0 | 0 | 0.18215 |
| asymmetric | omim | 0 | 0 | 0.19002 |
| symmetric | all | 0.5 | 0 | 0.203571 |
| symmetric | omim | 0.5 | 0 | 0.196938 |

Selection: w and beta by disease mean reciprocal rank on a grid (w in {0.02, 0.05, 0.1, 0.2, 0.3}; beta in
{0, 0.02, 0.05, 0.1, 0.25, 0.5, 1}); T by minimum negative log-likelihood of the true disease; default mode and
universe by gene mean reciprocal rank on the calibration slice. Fixed constants: alpha 0.05, 100 null patients,
eps 0.05, q_max 0.99, information gain over the top 50 diseases, hypotheses outside the top 10 diseases with at
least 2 matches of IC >= 3.

With each case's own paper withheld from the evidence, a refit of T by the same procedure on the calibration slice
gives 0.2478 for the default configuration (fitted: 0.1736), and the best blend weight moves from 0.05 to 0.2 with a
change of +0.001 in calibration MRR, which the experiment judged immaterial (EVALUATION.md). The six refit temperatures
(all other values unchanged) are stored in `web/data/calibration_strict.json`, an optional file that the page does not
load by default; using it is a project decision (copy it over `web/data/calibration.json` and run
`scripts/build_static.py` to regenerate the method card). The page stops with an error message, and shows no
confidence values, when `data/calibration.json` is missing or invalid; it never falls back to other values.

## Evaluation (test slice: 6,726 cases, 537 diseases)

**Correction (December 2026): the accuracy, calibration and abstention figures in the first table and in the paragraphs after
it were measured with the case's own paper in the index (inflated by source-publication overlap).** For 5,346 of the 6,726
test cases (79.5%) the case's own source paper is cited by the annotation rows of the case's own disease, and the
disease-disjoint split does not remove those rows from the index. With that paper withheld (strict leave-publication-out),
the default configuration gives disease top-1 0.232 and gene top-1 0.305, against 0.613 and 0.658 in the first table; use the
withheld figures when quoting accuracy. They come from an internal re-evaluation (23 December 2026) that has not been peer
reviewed, and they can still be optimistic, because some annotations name no source paper. The full withheld table follows the
first table and the paragraph after it. Method, intervals, the date-restricted variant and what was not tested:
[EVALUATION.md](EVALUATION.md).

Case's own paper in the index (reported; inflated by source-publication overlap). The NLL column reads "not measured in E0b" for every
configuration: the E0b results file holds no negative log-likelihood, so no value is printed; the logged run's values stay in
`web/data/calibration.json` and `docs/evaluation/summary.json` and are not shown as results:

| Configuration (case's own paper in the index) | Gene top-1 | Gene top-10 | Disease top-1 | Disease top-10 | ECE | NLL |
| --- | --- | --- | --- | --- | --- | --- |
| blended / all (default) | 0.658 | 0.818 | 0.613 | 0.764 | 0.119 | not measured in E0b |
| blended / omim | 0.649 | 0.812 | 0.629 | 0.780 | 0.105 | not measured in E0b |
| asymmetric / all | 0.638 | 0.809 | 0.601 | 0.763 | 0.121 | not measured in E0b |
| asymmetric / omim | 0.638 | 0.799 | 0.609 | 0.772 | 0.107 | not measured in E0b |
| symmetric / all | 0.475 | 0.768 | 0.393 | 0.698 | 0.157 | not measured in E0b |
| symmetric / omim | 0.466 | 0.758 | 0.404 | 0.713 | 0.136 | not measured in E0b |

Case's own paper withheld (strict leave-publication-out), 95% cluster-bootstrap intervals over the 537 test diseases; the
NLL was not computed for this variant:

| Configuration | Gene top-1 | Gene top-10 | Disease top-1 | Disease top-10 | ECE |
| --- | --- | --- | --- | --- | --- |
| blended / all (default) | 0.305 (0.244-0.360) | 0.489 (0.424-0.549) | 0.232 (0.175-0.284) | 0.393 (0.324-0.453) | 0.090 (0.065-0.126) |
| blended / omim | 0.285 (0.224-0.338) | 0.456 (0.388-0.517) | 0.258 (0.199-0.311) | 0.413 (0.346-0.475) | 0.092 (0.065-0.130) |
| asymmetric / all | 0.298 (0.237-0.354) | 0.485 (0.419-0.544) | 0.229 (0.169-0.282) | 0.395 (0.320-0.467) | 0.086 (0.062-0.123) |
| asymmetric / omim | 0.276 (0.216-0.335) | 0.443 (0.376-0.504) | 0.246 (0.186-0.300) | 0.410 (0.335-0.480) | 0.087 (0.063-0.125) |
| symmetric / all | 0.192 (0.152-0.229) | 0.453 (0.390-0.513) | 0.118 (0.087-0.148) | 0.344 (0.281-0.403) | 0.144 (0.121-0.171) |
| symmetric / omim | 0.173 (0.134-0.210) | 0.423 (0.359-0.484) | 0.128 (0.096-0.159) | 0.363 (0.299-0.423) | 0.165 (0.140-0.193) |

Default configuration, further metrics, case's own paper in the index (reported; inflated by source-publication
overlap): gene top-3 0.737, disease top-3 0.695, gene MRR 0.712, disease MRR 0.667,
Brier score of the top-1 0.152, AUROC of top-1 confidence for a correct top-1 0.891; 47.9% of cases have confidence of at
least 0.5 and 91.0% of those are correct. The reliability diagram shows under-confidence between 0.1 and 0.5 (for example,
bin 0.1-0.2: mean confidence 0.146, accuracy 0.363). With the case's own paper withheld (strict), at the same temperature:
gene top-3 0.392, disease top-3 0.316, gene MRR 0.367, disease MRR 0.289, AUROC 0.824; 24.9% of cases have confidence of at
least 0.5 and 57.0% of those are correct; the mean top-1 confidence is 0.318 against a disease top-1 accuracy of 0.232, so
the posteriors are over-confident.

Open-world test (200 test cases, 100 null patients each), case's own paper in the index: abstain rate 0.245 when the true
disease is in the index, 0.285 after removing every disease linked to the causal gene, and 0.960 for random phenotype sets
of the same size and specificity. AUROC of the p-value for "gene removed" vs "in index": 0.538. The test keeps its 0.05
level under the null (random phenotype sets abstain 0.960 of the time) but is a weak detector of missing diseases when
similar diseases exist. This is a statement about the p-value, not about the confidence values, which run too high without the
case's own paper in the index. With the case's own paper withheld
the abstain rate on the same 200 cases is 0.300 (Wilson 95% interval 0.241-0.367; 0.279 for the 43 whose disease left the
index). The test asks whether a phenotype set resembles any disease more than random sets do, not whether the right
disease is present, so it does not register the loss of accuracy.
The random patients are seeded from the similarity mode, disease sources, weights and present terms only. Absent terms are
not part of the seed (earlier builds included them), so at the fitted absent weight 0 marking a phenotype absent leaves the
ranking and p unchanged. p is a fraction of R random patients, so it carries binomial sampling error; near the 0.05 cutoff it
is sqrt(0.05 x 0.95 / R), which is about 0.022 for R = 100. The page marks a p-value within that distance of the cutoff as
borderline, with the distance computed from the sample count. The open-world figures above were measured with the earlier seed and
have not been re-run with the present-terms-only seed; the cases that carry absent terms would draw different random patients.

Next-phenotype simulation (192 cases, start from half of the present terms, one question): the top suggestion
could be answered from the full record in 54 cases and improved the true disease's rank in 44.4% of them (mean
log2 rank gain 0.207); a random candidate could be answered in 15 cases and improved the rank in 6.7% of them
(mean gain -0.026). This simulation ran with the case's own paper in the index and was not repeated without it.

Logs of run `run_20261118T224839Z`: summary.json is committed as [evaluation/summary.json](evaluation/summary.json);
test_cases.jsonl, open_world_cases.jsonl, next_phenotype_sim.jsonl and run.log are not in the repository (see
[evaluation/README.md](evaluation/README.md)); the script is `scripts/calibrate_evaluate.py`.

## Design decision log

* Open-world null: an earlier variant standardised null patients in-sample. On 150 cases it abstained on only
  78.7% of random phenotype sets (expected about 95%). Leave-one-out standardisation with a pooled variance floor
  gave 96.7% on random sets with 21.3% on in-index cases. The prototype log is not in the repository (see
  [evaluation/README.md](evaluation/README.md)).
* Absent terms: every beta > 0 lowered calibration MRR (see the grid in summary.json), so beta = 0 by default.

## Caveats

* The evaluation uses solved phenopacket cases (Phenopacket Store 0.1.27) as a retrospective proxy for undiagnosed
  cases; no open cohort of truly undiagnosed patients is available to us, so the reported metrics describe solved,
  published cases. Performance on undiagnosed cohorts is expected to be lower.
* The reported metrics were measured with the case's own source paper in the index (inflated by source-publication
  overlap). With that paper withheld, disease top-1 is 0.232 and gene top-1 is 0.305 instead of 0.613 and 0.658, and the
  fitted temperature leaves the posteriors over-confident. The strict figures can still be optimistic for cases not yet
  published; what was not tested is listed in [EVALUATION.md](EVALUATION.md).
* Duplicate OMIM and Orphanet entries split probability in the "all" universe. The index does not merge entries of different sources and holds no link between
  them, so the page can only compare names: it marks a ranked disease as "possible duplicate" when the index holds an entry of another source, one of the sources the
  ranking uses, with the same name (letters and digits, case ignored), and marks a disease with no linked gene as "no linked gene". The probability of such a disease goes to no gene, so the
  gene probabilities together fall short of 100% by the "Without a linked gene" share shown in the summary. A name match is not proof of the same condition.
* Ties in the asymmetric score are broken by disease position; the blended mode reduces such ties.
* Gene hypotheses reflect phenotype overlap only.
