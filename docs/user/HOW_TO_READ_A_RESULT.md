# How to read a Genoarch result

This guide follows the Analyze page from top to bottom, in the order the page prints each part. It says what each label means and what it does not mean. A term from the Human Phenotype Ontology (HPO) is a standard name and identifier for one clinical feature, such as Arachnodactyly. Words that are new to you are explained in [GLOSSARY.md](GLOSSARY.md).
Genoarch is for research use only. It is not a medical device, and a result is a research lead, not a diagnosis. One AI model family (Anthropic Claude) wrote this file, and no person has reviewed it.
The accuracy figures here are provisional runs by AI agents on solved, published cases. They are not measurements on undiagnosed patients.

## The two kinds of accuracy figure

Whenever this guide gives an accuracy figure, it gives two. The first is the headline figure, measured with each case's own source paper still in the index. That paper is cited by the annotation rows of the case's own disease for 79.5% of the test cases (5,346 of 6,726), so the headline figure is inflated by source-publication overlap.
The second is the strict figure: each case's own paper is withheld from the evidence before the case is ranked. Use the strict figure when you quote accuracy.

Strict removal, in plain words: for each test case, take the paper that reported the case. In the annotation rows of that case's disease, delete that paper as a source. A row that cites other papers stays. A row left with no source paper is removed. A disease left with no annotation leaves the index, and its cases count as misses. Then rank the case again.

| Measure (6,726 test cases from 537 diseases) | Headline: case's own paper in the index | Strict: case's own paper withheld |
| --- | --- | --- |
| Disease top-1 | 0.613 (0.557 to 0.667) | 0.232 (0.175 to 0.284) |
| Gene top-1 | 0.658 (0.609 to 0.707) | 0.305 (0.244 to 0.360) |
| Disease top-3 | 0.695 (0.638 to 0.750) | 0.316 (0.250 to 0.376) |
| Gene top-3 | 0.737 (0.688 to 0.785) | 0.392 (0.326 to 0.453) |
| Disease top-10 | 0.764 (0.709 to 0.815) | 0.393 (0.324 to 0.453) |
| Gene top-10 | 0.818 (0.775 to 0.859) | 0.489 (0.424 to 0.549) |

Top-1 means the true disease or gene was the first row. Top-10 means it was among the first ten rows. The intervals are 95% intervals from a bootstrap (a resampling of the 537 test diseases many times to see how far the figure moves).
Under strict removal, disease top-1 is 0.232 and gene top-1 is 0.305, against 0.613 and 0.658 with the paper left in. The strict figures can still be optimistic for cases that are not yet published, because some annotation rows name no source paper.
The strict run is experiment E0b, an internal re-evaluation of 23 December 2026 that has not been peer reviewed. See [LIMITATIONS.md](LIMITATIONS.md) and [docs/EVALUATION.md](../EVALUATION.md).

## Score, probability and confidence

- **Score.** For each disease the engine computes a similarity score between your terms and the disease's annotated terms (a best-match average of information content). The score sets the order of the rows. The page does not print the score. The exported file holds it. The z column is the score standardised against random patients, not the score itself.
- **Probability.** The Probability column holds the reported probability. For a disease it is the softmax of the score divided by a temperature T over all diseases in the chosen sources. The default T is 0.1736. For a gene it is the sum of the probabilities of its linked diseases, each shared equally across that disease's genes.
- **Model confidence.** This is the page's name for the top-1 probability. It is a number the model reports. It is not a measured chance that the row is right.
- **Calibration.** T was fitted on a separate slice of 3,619 solved cases, with each case's own paper in the index. With the paper withheld the confidence runs too high: the mean top-1 confidence is 0.318 against a strict disease top-1 accuracy of 0.232. The headline run shows the reverse, 0.501 against 0.613. A refit of T under strict removal gives 0.2478. The site still uses 0.1736.
- **The word "calibrated".** The page does not call its confidence calibrated. The word appears in two places, and neither is a claim of reliability. One is an exported field. It used to be named `calibrated`, a name that made no claim that the confidence was shown to be right, and it is now named `fitted_values`. It is true when T, the absent weight and the blend weight are the fitted defaults. For one release the file also carries the old key, with the same value and marked deprecated, so that older readers keep working. The Settings row shows the value as "fitted values". The other place is the roadmap name of planned layer L1, which is not built and states a goal.
- **Expected calibration error.** This is the average gap between confidence and accuracy over 15 bins: 0.119 (0.087 to 0.152) for the headline run and 0.090 (0.065 to 0.126) for the strict run. The lower strict value is not better calibration. The same run shows confidence above accuracy.

## What the page prints, in order

### Before the tables

1. **Status line.** Warnings about input: a term that was not used, an obsolete identifier replaced, an ancestor folded into a more specific term.
2. **Results heading and the knowledge line.** The line reads "Knowledge as of" a date, then the HPO ontology release and the annotation release behind the result. The page holds one data release at a time.
3. **Provisional notice.** Shown until the abstention test has run. The test starts when you stop editing and takes a few seconds. The button Run abstention test now starts it at once. If you tick "Run the abstention test only when I press the button", the button is the only way to start it. No top gene or disease is named and export is blocked until the test has finished.
4. **Refusal block.** Shown only when the test abstains. It replaces the Top gene and Top disease rows, folds the ranked tables away, and offers the button "Show candidates anyway".

### The summary block

| Row | What it says |
| --- | --- |
| Top gene | The first gene and its probability, which is derived from disease probabilities. |
| Top disease | The first disease, its identifier and its probability. |
| Open-world test | The result of the abstention test: "Better than random phenotype sets" or "Not better than random sets", with p and the number of random patients. A p within the sampling error of the 0.05 cutoff is marked borderline. One sentence under it gives the abstain rate on the 200 evaluation cases, 0.245 with the case's own paper in the index and 0.300 with it withheld, and says what the test does not show. |
| Entropy and margin | Entropy in bits and as a share of the maximum, and the top-1 margin, the gap between the first and second disease. Low entropy with a large margin means one disease stands out. |
| Without a linked gene | The share of disease probability on diseases that have no gene in the index. That share goes to no gene. |
| Phenotypes | How many terms are Present and Absent, which identifiers were replaced, and which terms are too broad to inform. |
| Settings | Similarity mode, number of diseases, T, absent weight, and "fitted values" or "user override". |

### How to read this

Four sentences under the summary repeat the key points. The first says that a percentage is a model confidence, not a diagnosis. The second says that the strict accuracy is lower than the headline. The third says that the gene value is derived from disease probabilities. The fourth explains entropy, margin, T and the absent weight. The page fills in its figures from its own files. If a figure is missing it prints the word "unknown".
One line below it says that the confidence was fitted with the case's own paper in the index and runs too high without it.

### The tables

| Table | Columns, in order, separated by semicolons | Notes |
| --- | --- | --- |
| Genes | Rank; Gene; Probability; Linked diseases | Up to 15 rows. Shows the first two linked diseases and a count of the rest. |
| Diseases | Rank; Disease; Identifier; Genes; Probability; z; Action (a Rule out button) | Select a row to fill the Evidence table. "No linked gene" and "possible duplicate" mark rows that need care. |
| Terms that would most change the ranking | Phenotype; Identifier; Expected gain, bits; Probability present; Record (Present and Absent buttons) | A research hypothesis about which answers would separate the top diseases. It is not an examination order. |
| Gene hypotheses | Gene; Matching terms; Evidence | Genes outside the top ten diseases that share at least two specific terms with your list. Leads, not associations. |
| Evidence | Patient phenotype; Closest disease annotation; Shared ancestor; IC (nats); Frequency in disease | Shows why the selected disease matches. Absent terms that the disease lists appear in their own section. |

### Provenance and export

The block called Provenance of this result lists Status, Engine, HPO ontology release, HPO annotation release, Index build date, Index contents, Source file hashes and Calibration (when the fit was made, on which data, how many cases and which variant). The word "unknown" means the loaded files record no value. Nothing is estimated.
Download JSON, Download CSV and Copy results as JSON make the same block part of the file, with the research-use-only sentence. The page marks a result computed from a built-in example in its text. The exported JSON file holds that mark as `input.source`, and the CSV file holds one line that starts with `# input_source:`, for as long as the phenotype list is exactly the example set.
"Cite this" at the foot of the page gives the software and data citations.

## Abstention: when the tool answers "no answer"

The engine always has a top row, because probabilities must add up to one. Without a second check, every input would look like an answer. The abstention test is that check.
It compares the best standardised disease score for your terms with the best standardised score of each of 100 random phenotype sets. A random set replaces every term of yours with a random term of similar specificity. If your terms do not beat the random sets (p above 0.05), the tool says so and names no top row.
That is a feature: a clear "no answer" is better than a confident-looking ranking of nothing.

Three limits apply. First, passing the test does not show that the top disease is correct. Second, abstaining does not show that no disease fits. Third, the test rarely notices a missing disease when similar diseases exist. On 200 test cases it abstained for 0.245 (0.191 to 0.309) with the case's own paper in the index, and for 0.300 (0.241 to 0.367) with it withheld. Both are abstention rates, not accuracy.
The strict accuracy of the ranking itself is 0.232 for disease top-1 and 0.305 for gene top-1, against 0.613 and 0.658 for the headline run. The abstention test does not register that loss.

## What a hit in the top ten does not mean

A true disease in the first ten rows is a benchmark event on solved cases. For a new case it is a lead, and it does not mean any of the following.

- It does not mean the patient has that disease. Under strict removal the true disease was in the first ten rows for 0.393 of disease cases and the true gene for 0.489 of gene cases, against 0.764 and 0.818 in the headline run. The rest were not in the first ten.
- It does not mean the order of the rows is reliable. In the worked example in [GETTING_STARTED.md](GETTING_STARTED.md), four diseases sit within about four percentage points of each other.
- It does not mean ten different conditions. The index lists OMIM, Orphanet and DECIPHER entries separately and does not merge them, so one condition can fill two rows.
- It does not mean a gene is linked to the person whose terms you entered. A gene hypothesis is a phenotype overlap, and the strict top-10 gene figure of 0.489 holds for solved, published cases only.
- It does not replace variant analysis, family data, an examination or a clinician. Genoarch uses phenotype terms only in this version.

## The Method view, column by column

The Method view prints a table of accuracy figures with two figure columns. The column "Case's own paper in the index" is the headline run, and each figure in it carries its 95% interval from the E0b file. The column "Case's own paper withheld" is the strict run. The strict column stands beside the headline column for every row.
Where the E0b run did not measure a row, the headline column prints "not measured in E0b" and the strict column prints "not measured". Three rows are marked this way: the negative log-likelihood, the expected calibration error before temperature scaling, and the gene expected calibration error. The page used to print a number in these places.
The sentence that explains a percentage says the same about the gene value: it was not measured in E0b. Read such a cell as "no figure exists to compare". It is not a good result and it is not a bad one.
