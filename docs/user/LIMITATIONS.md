# Limitations of Genoarch

Genoarch is for research use only. It is not a medical device. It gives no diagnosis, no clinical advice, and no examination or treatment orders. The platform designs no compounds and discovers no drugs.
This page says what was measured, what was not, and what Genoarch cannot tell you. Words that are new to you are explained in [GLOSSARY.md](GLOSSARY.md). Every accuracy figure here is a provisional run by AI agents. Where a figure appears, its strict partner is beside it.

## What Genoarch must not be used for

- Diagnosis, screening, treatment or any clinical decision about a person. Its output must not be used to make or confirm a diagnosis.
- Choosing an examination, a test or a therapy for a patient. The table of terms that would most change the ranking is a research hypothesis, not an examination order.
- Any claim that a gene or a disease is established as the cause in a case. A gene hypothesis is a phenotype overlap and a lead for follow-up.
- Design of compounds, sequences or experiments. Genoarch retrieves and ranks from public data. It does not design anything.

## What was measured

Step 1 was evaluated on solved, published cases from Phenopacket Store 0.1.27. The split is by disease: 3,619 calibration cases and 6,726 test cases from 537 diseases. The test cases are a retrospective proxy for undiagnosed cases. No open cohort of truly undiagnosed patients was available, so none of the figures is a measurement on undiagnosed patients. Expect lower accuracy on them.

| Measure | Headline: case's own paper in the index | Strict: case's own paper withheld |
| --- | --- | --- |
| Disease top-1 | 0.613 (0.557 to 0.667) | 0.232 (0.175 to 0.284) |
| Gene top-1 | 0.658 (0.609 to 0.707) | 0.305 (0.244 to 0.360) |
| Mean top-1 confidence | 0.501 (0.457 to 0.544) | 0.318 (0.282 to 0.355) |

The headline figures include each case's own source paper. For 79.5% of the test cases that paper is cited by the annotation rows of the case's own disease. The strict figures withhold it: disease top-1 is 0.232 and gene top-1 is 0.305, against 0.613 and 0.658. Strict removal is described in [HOW_TO_READ_A_RESULT.md](HOW_TO_READ_A_RESULT.md).
At the fitted temperature the strict confidence is too high: the mean top-1 confidence is 0.318 against a strict disease top-1 accuracy of 0.232, and 0.501 against 0.613 for the headline run.

For cases whose paper appeared in 2020 or later, strict disease top-1 is 0.143 and gene top-1 is 0.183, against 0.647 and 0.678 in the headline run. Newly described diseases are the hardest case.
In addition to strict removal, a further variant removes, for each case, the rows of its disease that were first curated on or after the paper's publication date. That variant gives disease top-1 0.025 and gene top-1 0.122, against 0.232 and 0.305 for strict removal alone and 0.613 and 0.658 for the headline run. It is a floor for a newly described disease, not a headline.

A plain information-content best-match score, a simple comparator run by one AI agent, reached disease top-1 0.229 (0.169 to 0.282) on the strict index, against 0.232 for the engine and 0.613 for the headline run. The comparison is exploratory, covers one metric and was run once. The two figures are close, so on this test the blended score adds little to top-1 accuracy over a plain information-content score. The temperature does not change the order of the diseases, only the probabilities.

## What was not measured

- **Undiagnosed patients.** No evaluation uses cases that are not yet published.
- **Citations that cannot be traced.** Some annotation rows name no source paper. If any of them come from the case's own paper, nothing removes them, so the strict figures stay optimistic.
- **One patient in several papers.** A paper identifier cannot reveal the same person reported twice.
- **Newly discovered genes.** Gene-disease links stay in the index, so the gene figures say nothing about genes found after the data release.
- **A split by paper or time.** The split is by disease. The temperature and blend weight were chosen with each case's own paper in the index.
- **The open-world test without the case's own paper, in full.** On 200 test cases it abstained for 0.245 (0.191 to 0.309) with the paper in the index and 0.300 (0.241 to 0.367) with it withheld. It was not re-run after the random-patient seed changed to use present terms only.
- **The terms that would most change the ranking.** The simulation that tested them ran with the case's own paper in the index and was not repeated without it.
- **The gene reliability plot.** The page does not draw one. The data to draw it are not in the repository.
- **Reproduction by a person.** See below.
- **Real users.** No user test was run. No screen reader was used. No browser other than Chrome 159 under automation was tried, and no automated accessibility checker was run (see [docs/ACCESSIBILITY.md](../ACCESSIBILITY.md)).

## First-draft status of every later step

Only part of Step 1 runs: ranking from HPO terms, in the browser. The roadmap on the site and in the README lists 39 items as of 2026-12-23. One is built, three have a preview built on a local branch, 28 are specified and 7 are planned.
Every specification is a first draft. A "Specified" row has no code to run. Release targets are planning labels, not dates or promises.

The repository also holds tested library code for some later items, such as a case intake page, a structure viewer page, a models page and several packages. That code is not connected to the Step 1 page, was written against the specifications, and has been run on synthetic inputs and stored public responses only. It has not been run on real cases.
A step that is specified or previewed has not been evaluated. Do not read the existence of a specification as a capability.

## Nothing reproduced by a person yet

Every evaluation result in this repository came from a run by an AI agent. No person has re-run one. A second AI implementation of the same model family reproduced two comparison tables from their written methods (25 of 25 target cells in one and 31 of 31 in the other, equal to six decimals). That checks that the written method is complete. It is not a human reproduction and it is not an independent check of the science.
The scripts and per-case results of the strict evaluation are held outside this repository, and the planned research archive has not been deposited. The strict figures cannot be re-run from this repository alone.

## The same-family-agent caveat

The code, the documents and the evaluations were written with AI assistance (Anthropic Claude) under the direction of the project owner. The review and audit agents are from the same model family as the author agents. They can share blind spots, so an agreement between them is weaker evidence than a review by an independent person.
No peer review has taken place. The papers drawn from this work are drafts.

## Synthetic and real inputs

All example inputs on the page and in this guide are made up for the purpose. The evaluation uses published solved cases as a stand-in. No real patient data and no identifiable data are used anywhere in the repository. Do not enter any. If you run the tool on your own cases, you are outside what was evaluated.

## Knowledge dating

The page holds one data release: HPO ontology release 2026-09-01 and annotation release 2026-09-02. Each result prints "Knowledge as of 2026-09-02". The page cannot switch to another release and cannot replay what an earlier release would have said.
A disease or gene described after that date is not in the index. Such a case behaves like an open-world case: the right answer may be absent. The abstention test does not detect this reliably.

## What Genoarch cannot say

- It cannot say that a person has a disease, or does not have one.
- It cannot say that a gene causes a person's condition. It uses phenotype terms only: no variants, no genotype, no inheritance, no family data.
- It cannot read clinical text. It reads HPO terms, and it does not read negation in free text.
- It does not use age, sex, onset, severity or course. It does not know how common a disease is.
- It does not merge OMIM, Orphanet and DECIPHER entries, so one condition can appear twice.
- It cannot rank anything it was not given a term for. A missing or vague term lowers the quality of every row.
- It cannot rule a disease out. The Rule out button only removes a row from your own ranking.
- It does not suggest a treatment, a dose, a test or a referral. It does not discover or design any compound.
