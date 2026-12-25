# Limitations of Genoarch

Genoarch is for research use only. It is not a medical device. It gives no diagnosis, no clinical advice, and no examination or treatment orders. The platform designs no compounds and discovers no drugs.
One AI model family (Anthropic Claude) wrote this file, and no person has reviewed it. This page says what was measured, what was not, and what Genoarch cannot tell you. Words that are new to you are explained in [GLOSSARY.md](GLOSSARY.md). Every accuracy figure here is a provisional run by AI agents. Where a figure appears, its strict partner is beside it.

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

## Limits found when the steps were chained

The packages were built one at a time from separate specifications. In the last integration the steps were chained in one run on one synthetic case. The record of that run is in the planning folder of the project, outside this repository, and this guide did not re-run it. Each limit below names a file in the repository that shows it. [WHAT_IS_BUILT.md](WHAT_IS_BUILT.md) lists the packages.

### Five direct hand-offs between steps are refused

The output of one step cannot be handed straight to the next step in five places: the intake case to the variant-quality step (S19 to S02), S02 to S03, S03 to S04, S04 to S05, and a step's output to the research report step (S17). Each receiving step refuses what it is given. Small adapter packages change the shape of one step's output into the shape the next step reads. They refuse when they would have to guess.
The run record says that, through the adapters alone, two of the five hand-offs compose in full and two compose in part, and one does not compose. So the steps do not yet run as one chain without help.
Files that show it: `packages/genoarch_handoff_chain/README.md` says the outputs of the stage packages "do not connect as written". `docs/impl/IMP50/PATCH_NOTES.md` lists the gaps that an adapter cannot close. `packages/genoarch_annotate/genoarch_annotate/inputs.py` holds S03's own refusal code IN_BAD_VARIANT.

### One step cannot yet build the object the next step needs

The variant-quality step (S02) reads an object called `Declared`, which holds the genome build, the sex, the assay and the family members as named in the file. No adapter package builds it from the intake case. In the run record, the first hand-off fails with an error because the intake case object has no attribute named `build`, so it stops before S02 runs. A change to a specification or to a package is needed, and the project owner decides which.
Two related gaps exist. No step produces the table of gene identifiers that the target step (S09) reads, so S09 refuses a hypothesis from S05 with the code HO_GENE_UNMAPPED. The evidence step (S04) can leave its points tier empty when it abstains, and the report step (S17) requires a text value there, so an abstaining S04 cannot be reported as it is.
Files that show it: the class is defined in `packages/genoarch_variants/genoarch_variants/models.py`, and the three hand-off packages `packages/genoarch_handoff_chain`, `packages/genoarch_handoff_report` and `packages/genoarch_handoff_target` do not mention it. The gene table refusal is in `packages/genoarch_handoff_target/genoarch_handoff_target/ids.py`. The points tier is empty-able in `packages/genoarch_evidence/genoarch_evidence/engine.py` and required in `packages/genoarch_report/genoarch_report/model.py`.

### Abstention is the default when ancestry is not declared

If the intake says that ancestry is not declared, or that the person declined to say, the hand-off passes an unknown source and no group weights to S03. S03 then cannot judge how common a variant is in the person's group. In the run record, a variant run with ancestry not declared gave a partial S03 verdict with five ANCESTRY_UNDERREPRESENTED abstentions, and S04 abstained on all 24 variants with the code NO_EVIDENCE. The default run in the same record assumed a self-declared ancestry, because the synthetic intake case carried none.
An abstention is a result and not an error. It does mean that, in that run, a case without a declared ancestry got no variant classification. An ancestry written from a laboratory report is refused outright until the owner decides how to read it.
Files that show it: `packages/genoarch_handoff_chain/genoarch_handoff_chain/feeds.py` (the ancestry hand-off), `packages/genoarch_annotate/genoarch_annotate/codes.py` (the S03 codes) and `packages/genoarch_evidence/README.md` (the NO_EVIDENCE code).

### A default marked DEFAULT_ASSUMED is an unconfirmed owner choice

Many specifications leave a choice to the project owner. Where nobody has answered, a package builds the recommended default and labels the output DEFAULT_ASSUMED. The label says that the owner has not confirmed the choice. It does not say that the choice was tested, and it is not a result. [WHAT_IS_BUILT.md](WHAT_IS_BUILT.md) counts the decisions each package names.
Files that show it: `packages/genoarch_handoff_target/README.md` (a table of each setting, its default and its other value) and `docs/impl/IMP50/PATCH_NOTES.md` (section 2, the owner decisions that the defaults stand in for).

### NOT_CALIBRATED_V0 means not yet calibrated

The triage output of the intake step carries a field named `calibration`, and its value is always the fixed word NOT_CALIBRATED_V0. It means that the triage rules have not been fitted to data or checked against outcomes. Nothing that step prints is a probability or a measured rate. This is a different matter from the Step 1 confidence, which has a fitted temperature, a calibration slice and the strict figures described above.
Files that show it: `packages/genoarch_schema/genoarch_schema/intake.py` (the field), `web/js/intake_rules.js` (the page code that sets it) and `packages/genoarch_intake_ext/README.md`.

### Two steps have no package

The README of the hand-off package says that steps 12 and 13 have no package. That package marks them with a stub status. The default stub status is ABSTAINED, and the specification text says SKIPPED. Both are choices that the owner has not confirmed. Files that show it: `packages/genoarch_handoff_target/genoarch_handoff_target/settings.py` and `packages/genoarch_handoff_target/README.md`.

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
