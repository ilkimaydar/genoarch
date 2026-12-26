# Getting started with Genoarch

- **What it is.** A research tool that runs in your browser. You give it Human Phenotype Ontology (HPO) terms for one case, and it ranks candidate diseases and genes.
- **What it returns.** A ranking, a model confidence for each row, and an abstention flag that can answer "no answer".
- **Research use only.** Genoarch is not a medical device. It gives no diagnosis, and it gives no treatment or examination orders.
- **What it is not.** It has not been tested on undiagnosed patients, and no person has yet reproduced its evaluation.
- **How much exists.** Only the ranking part of Step 1 runs today as a working page. Later steps are first-draft specifications. Some have a package or a preview page on a local branch, and none has been run on a real case.

This is a draft guide. One AI model family (Anthropic Claude) wrote it for the project owner to review, and no person has reviewed it. It sits on a local branch and is not on the public site.
The accuracy figures in this guide are provisional runs by AI agents. Read [HOW_TO_READ_A_RESULT.md](HOW_TO_READ_A_RESULT.md) before you quote any of them.

## Which version this guide describes

This guide describes the Step 1 page and the preview pages on the branch `integration-r17-2026-12-25`. The guide was written against the merge commit 7e08f41ba638db540dfc3abe4065fbaf4ea85733, the last merge of round 16; later rounds add merges and commits above it. The branch holds 67 packages and is built on the commit 61a401d5928bc1e60b479df041dd8292c59e58c7. From that base commit up to the merge commit there are 55 commits, seven of them merges. A guide cannot hold the hash of the commit that contains it, so the commit of this guide is named in the integration report and not here.
The state of record read on 2026-12-24 says the public Analyze page was older: it still used the old wording for its confidence and showed no strict figures. Whether the public site has changed since then is UNVERIFIED.
If the page you see differs from this guide, trust the page's own Method view for its numbers and use [LIMITATIONS.md](LIMITATIONS.md) for what they mean. [PREVIEW_PAGES.md](PREVIEW_PAGES.md) lists what changed on the pages since the r6 integration.

## What you need

- A current desktop browser. The page checks its own features and names the missing one if it cannot run. The only browser used in a test run was Chrome 159 under automation. Firefox, Safari, Edge and phones were not tried.
- Nothing to install and no account. When the page opens it loads its data files from the same website. The main one, the disease index, is about 1.45 MB compressed.
- HPO terms that describe the person or the case. Genoarch does not read clinical notes. Turning text into HPO terms is a specified step that has not been built.
- Synthetic or fully de-identified input only. Do not type names, dates of birth or record numbers into the page, an issue or a pull request.

## Step by step

1. Open the site. Its address is the Website link at the top of `README.md`. The Analyze page is the home page. Until you add a term it shows a "Getting started" panel and a worked example.
2. Add phenotypes. Type a term name or an identifier in the search box, or paste a list. The next section shows what you can paste.
3. Mark each term Present or Absent. Terms start as Present. At the default settings an Absent mark does not change the ranking, because the weight of absent terms was fitted to 0.
4. Wait a few seconds. The page ranks at once and then runs the abstention test with 100 random patients. Until that test ends, the page says the ranking is provisional, names no top gene or disease, and blocks export.
5. Read the result with [HOW_TO_READ_A_RESULT.md](HOW_TO_READ_A_RESULT.md). The page repeats the key points in a block called "How to read this".
6. Save what you need. Download JSON, Download CSV and Copy results as JSON make a file in your browser. "Make a link to this list" puts the list in the address after the # sign.

## How to paste phenotypes

| You paste or type | What the page does |
| --- | --- |
| An identifier such as HP:0001166, HP_0001166 or HPO:0001166 | Adds the term. An obsolete or alternate identifier is replaced by the current one, and the page says so. |
| A term name or synonym, one per line | Matches each name against the HPO labels and synonyms. A line it cannot match is reported as not used. |
| A GA4GH Phenopacket in JSON | Adds the terms it holds. Check the status line under the search box to see what was added. |
| A phrase such as "no seizures" | Is not read as a negation. Add "seizures" and press Absent. |

The line under the search box always says what the box did with your input. If you leave the box with text in it, the page says that text was not added.
A term that is an ancestor of another term in your list is folded into the more specific term, and the page names it.

## Worked example

Choose the example named "Marfan-like" in the Examples list beside the phenotype box. It fills the list with five terms chosen for the page. It is not a patient.
The tables below were produced by running the engine in this repository on those five terms, with the page's default settings.
A test in `tests/docs_user/test_docs_user.py` runs the engine again and fails if the tables here differ from a fresh run.

<!-- example-run:start -->
**Input.** The button "Marfan-like" loads 5 present terms and no absent terms.

| HPO identifier | Term name |
| --- | --- |
| HP:0001166 | Arachnodactyly |
| HP:0001083 | Ectopia lentis |
| HP:0002616 | Aortic root aneurysm |
| HP:0001519 | Disproportionate tall stature |
| HP:0000545 | Myopia |

**Summary block** (the rows the page prints for this result; the Phenotypes row only counts the terms).

| Row | What the page prints |
| --- | --- |
| Top gene | FBN1, 26%, probability derived from disease posteriors |
| Top disease | Marfanoid habitus with situs inversus (OMIM:609008), 26% |
| Open-world test | Better than random phenotype sets (p = 0.010, 100 random patients) |
| Entropy and margin | 2.43 bits (18% of the maximum); top-1 margin 3.4% |
| Without a linked gene | 49% of the disease probability |
| Settings | Blended best-match average, 12,865 diseases, T 0.174, absent weight 0.00, fitted values |

**Genes table**, first five rows.

| Rank | Gene | Probability as printed | Posterior | Linked diseases |
| --- | --- | --- | --- | --- |
| 1 | FBN1 | 26% | 0.2623 | Marfan syndrome; Marfan lipodystrophy syndrome; 15 more |
| 2 | FBN2 | 23% | 0.2314 | Contractural arachnodactyly, congenital; Congenital contractural arachnodactyly; 1 more |
| 3 | CBS | 1.2% | 0.0124 | Homocystinuria due to cystathionine beta-synthase deficiency; Homocystinuria, B6-responsive and nonresponsive types |
| 4 | COL1A2 | 0.2% | 0.0018 | Cardiac-valvular Ehlers-Danlos syndrome; Arthrochalasia Ehlers-Danlos syndrome; 7 more |
| 5 | SMAD3 | <0.1% | 0.0009 | Loeys-Dietz syndrome 3; Loeys-Dietz syndrome; 2 more |

**Diseases table**, first five rows.

| Rank | Disease | Identifier | Genes | Probability as printed | Posterior | z |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | Marfanoid habitus with situs inversus | OMIM:609008 | no linked gene | 26% | 0.2586 | 6.6 |
| 2 | Marfan syndrome | ORPHA:558 | no linked gene | 22% | 0.2244 | 5.3 |
| 3 | Contractural arachnodactyly, congenital | OMIM:121050 | FBN2 | 22% | 0.2242 | 5.8 |
| 4 | Marfan syndrome | OMIM:154700 | FBN1 | 22% | 0.2180 | 5.6 |
| 5 | Marfan lipodystrophy syndrome | OMIM:616914 | FBN1 | 4.2% | 0.0417 | 5.5 |
<!-- example-run:end -->

What to notice in this run:

- Two rows are named "Marfan syndrome", one from Orphanet and one from OMIM. The index does not merge entries of different sources, so the page marks a name shared by two sources as a possible duplicate. The Orphanet entry has no linked gene, so its probability goes to no gene.
- The top disease and the top gene each hold about a quarter of the probability. Four diseases sit within about four percentage points of each other, so the order of the first four rows is not stable evidence of anything.
- Almost half of the disease probability sits on diseases with no linked gene. The gene probabilities therefore add up to less than 100%.
- The abstention test said "better than random sets". That does not show that the top disease is correct.

## What a refusal looks like

There are two kinds. The first is the tool's own "no answer". The second is a refusal of input that cannot be used.

The example "Nonspecific delay" has two very general terms. The block below is also a fresh run of the engine.

<!-- refusal-run:start -->
**Input.** The button "Nonspecific delay" loads 2 present terms: HP:0001263 Global developmental delay; HP:0001249 Intellectual disability.

| Row | What the page prints |
| --- | --- |
| Open-world test | Not better than random sets (p = 0.980, 100 random patients) |
| Entropy and margin | 12.03 bits (88% of the maximum); top-1 margin <0.1% |
| Without a linked gene | 18% of the disease probability |
| Settings | Blended best-match average, 12,865 diseases, T 0.174, absent weight 0.00, fitted values |

The result status is abstained. The p-value is 0.9802, above the cutoff of 0.05. The page shows the sentence "These phenotypes match no disease better than random phenotype sets do, so no top gene or disease is shown."
<!-- refusal-run:end -->

When the test abstains, the page replaces the top gene and top disease rows with one sentence and folds the ranked tables away. The button "Show candidates anyway" opens them again.
An abstention is a result. It means these terms match no disease better than random phenotype sets of the same specificity. It does not mean that no disease fits.

| Situation | What you see |
| --- | --- |
| No valid term in the list | The engine stops with the message that at least one valid present HPO term from the Phenotypic abnormality subtree is required. |
| A term it cannot use | A line in the status area names the input and says it was not used. |
| The abstention test has not finished | A "Provisional ranking" notice, no top gene or disease, and export is blocked until the test ends or you press "Run abstention test now". |
| The calibration file or the index will not load | The controls are turned off, the message says why, and a Retry button appears. No confidence value is shown without the calibration file. |
| The browser lacks a needed feature | A message names the feature and the first browser versions that have it. |

## Where to go next

- [HOW_TO_READ_A_RESULT.md](HOW_TO_READ_A_RESULT.md): every label on the result, and what a number does and does not say.
- [LIMITATIONS.md](LIMITATIONS.md): what was measured, what was not, and what Genoarch cannot say.
- [FAQ.md](FAQ.md) and [GLOSSARY.md](GLOSSARY.md): quick answers and plain definitions.
- [WHAT_IS_BUILT.md](WHAT_IS_BUILT.md): every package on the branch, with what its README says and how many unconfirmed owner choices it names.
- [PREVIEW_PAGES.md](PREVIEW_PAGES.md): the case board, the report viewer and the three newest preview pages.
- [INDEX.md](INDEX.md): the reading order for all the user documents.
