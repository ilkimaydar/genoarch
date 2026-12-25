# Frequently asked questions

Genoarch is for research use only. It is not a medical device and gives no diagnosis. One AI model family (Anthropic Claude) wrote this file, and no person has reviewed it. These answers come from the project's own files. Where a file does not say, the answer says UNVERIFIED. Words that are new to you are explained in [GLOSSARY.md](GLOSSARY.md).

## About the tool

### What is Genoarch?
Genoarch is a research tool that ranks candidate diseases and genes from Human Phenotype Ontology (HPO) terms. It runs in your browser. Only the ranking part of Step 1 runs as a working page today. Later steps are first-draft specifications, and some have a package or a preview page on a local branch.

### Who is it for?
It is written for bioresearchers and clinician-scientists who study undiagnosed and rare disease. It is a research aid for forming hypotheses. It is not for patients or families to use on their own.

### Can I use it to diagnose a patient or choose a test or treatment?
No. Genoarch is not a medical device, and its output must not be used to make or confirm a diagnosis or to choose an examination or a treatment. A ranking is a research lead that needs checking by other means.

### How is it different from other tools?
In kind, it takes phenotype terms only, runs in your browser, can answer "no answer", and prints the strict accuracy beside the headline accuracy. Other tools exist, and the Literature page lists published work, with inclusion not meaning endorsement. No other tool was run on the same cases, so this guide makes no claim that Genoarch ranks better or worse than any of them.

### What does it not do?
It does not read clinical notes, interpret variants, use inheritance or family data, or suggest treatments. The platform designs no compounds and discovers no drugs. [LIMITATIONS.md](LIMITATIONS.md) lists what it cannot say.

## Using it

### What do I need to start?
You need a current browser and a list of HPO terms for one case. There is nothing to install and no account. Use only synthetic or fully de-identified input.

### How do I enter phenotypes?
Type a term name or an identifier such as HP:0001166 in the search box, or paste a list of identifiers, term names or a GA4GH Phenopacket. Mark each term Present or Absent. [GETTING_STARTED.md](GETTING_STARTED.md) has a worked example.

### Does it read free text or clinical notes?
No. It takes HPO terms, not sentences. A phrase such as "no seizures" is not read as a negation, so you add "seizures" and press Absent. Turning clinical text into HPO terms is a specified sub-step that has not been built.

### Does it use genetic variants or a genome?
No. Step 1 ranks from phenotype terms only. Variant ingestion, annotation and pathogenicity steps are specified, and tested library packages for them exist in the repository (`packages/genoarch_variants`, `packages/genoarch_annotate` and `packages/genoarch_evidence`), but the page and the API do not use them and none of them has been run on a real case.

### Can I save or share a result?
Yes. Download JSON, Download CSV and Copy results as JSON make a file in your browser from the result on the screen. "Make a link to this list" puts the list in the address after the # sign. Anyone with the link can read the list, and your browser history keeps it.

### Which browsers work?
The page checks its own features when it starts and names the missing one if it cannot run. The first versions that have every feature it uses are Chrome 80, Edge 80, Firefox 113 and Safari 16.4, from the table in `docs/DEPLOY.md`. A test run used only Chrome 159 under automation, so the others are UNVERIFIED in practice.

### Does it work offline?
The live page needs a connection to load its data once. The single-file build made by `make static` (the file genoarch.html in the dist folder, which the build creates and the repository does not store) holds the index, the calibration file, the method card and the typefaces inside it. It was opened by its file address in Chrome 159 under automation with every network request refused, and it computed the worked example and a result with no request outside the file (`tests/browser/test_offline_single_file.py`, which runs only when `GENOARCH_BROWSER_TESTS=1` is set). Other browsers and versions, and phones, were not tried, so for them the claim is UNVERIFIED.

### Is it accessible?
The page has skip links, labelled controls, keyboard operation and text contrast of at least 4.5:1 in the tests that were run. No screen reader was used, no automated accessibility checker was run, and the project claims no conformance with WCAG. See [docs/ACCESSIBILITY.md](../ACCESSIBILITY.md).

## Reading results

### What does the percentage mean?
It is the model's reported probability, softmax of a similarity score divided by a fitted temperature. It is not the chance that the patient has that disease. With the case's own paper withheld the confidence runs too high: the mean top-1 confidence is 0.318 against a strict disease top-1 accuracy of 0.232, and 0.501 against 0.613 for the headline run.

### How accurate is it?
On solved, published test cases, disease top-1 is 0.232 (0.175 to 0.284) and gene top-1 is 0.305 (0.244 to 0.360) when each case's own paper is withheld. With the case's own paper left in the index (the headline run) they are 0.613 (0.557 to 0.667) and 0.658 (0.609 to 0.707). These are provisional runs by AI agents, and none is a measurement on undiagnosed patients.

### Why are there two sets of accuracy numbers?
The first set was measured with each case's own source paper in the index, which inflates it by source-publication overlap. The second set withholds that paper and is the one to quote. Both are shown so that nobody sees the inflated pair alone.

### Has anyone reproduced the results?
No person has. A second AI implementation of the same model family reproduced two comparison tables from their written methods. That is not a human reproduction.

### What does "abstain" mean?
The tool compares your terms with random phenotype sets of the same specificity. If your terms do not match any disease better than those sets do, it abstains: it names no top gene or disease and folds the tables away. Passing the test does not show the top disease is right, and abstaining does not show that no disease fits.

### Why do I see the same disease twice?
The index lists OMIM, Orphanet and DECIPHER entries separately and does not merge them. When two sources use the same name, the page marks the row "possible duplicate", and each entry keeps its own probability. A name match is not proof that they are the same condition.

### Why do the gene probabilities add up to less than 100%?
Some diseases have no gene linked in the index. Their probability goes to no gene, and the "Without a linked gene" row shows that share. A gene's probability is the sum of its linked diseases' probabilities, each shared equally across that disease's genes.

### What is the z column?
It is the disease's score standardised against the random patients of the abstention test. It is empty when the test is off. It is a measure of how far the score sits above random sets, not a probability.

### How current is the knowledge?
Each result prints "Knowledge as of" a date. The page holds HPO ontology release 2026-09-01 and annotation release 2026-09-02, and it cannot switch to another release.

## Data, privacy and licences

### Where does the data come from?
The index is derived from the Human Phenotype Ontology files, with disease names and identifiers from OMIM, Orphanet and DECIPHER as the HPO annotation file distributes them. The Phenopacket Store is used only to fit and test the confidence. [DATA_AND_LICENCES_FOR_USERS.md](DATA_AND_LICENCES_FOR_USERS.md) says which terms are verified and which are not.

### Is my pasted input private? Is anything sent to a server?
On the website the analysis runs in your browser, and the terms you choose are not sent anywhere. The page makes no request to other hosts and loads no third-party scripts, fonts or analytics. The host that serves the page may keep ordinary web-server logs under its own policy, which the page cannot see. [PRIVACY_DRAFT.md](PRIVACY_DRAFT.md) lists the details and the open questions for counsel.

### Is there an optional server mode?
Yes, but only when the page is served by the Genoarch API and the host enables it. The terms are then sent to that API for the request and are not stored by the application. The public site does not turn this on.

## Cost and plans

### Does it cost anything?
The website is free to use and has no accounts, sign-in or payment. Accounts, plans and usage metering are specified but not built.

### What are the free and paid plans I have seen?
They belong to a separate simulation on another branch of the repository, labelled as a simulation on every screen. It shows a Free plan with 300 credits a month, a Researcher plan at 12 US dollars a month with 4,000 credits, and a Lab plan at 45 US dollars a month with 20,000 credits and 5 seats. No account service or payment provider exists and no real payment is taken. The figures are those shown in the simulation's own catalogue file, and the planning notes that file cites were not read for this guide (UNVERIFIED).

## Packages, previews and labels

### What does "built" mean in WHAT_IS_BUILT.md?
It means that code and tests for a package exist on a local branch that is not published, and that its inputs are synthetic. It does not mean that the package is accurate, that it runs on real cases, or that it is connected to the Step 1 page. [WHAT_IS_BUILT.md](WHAT_IS_BUILT.md) has one row for each package.

### Can the steps be chained into one run today?
Not without help. Five direct hand-offs between steps are refused, and small adapter packages are needed to change one step's output into the shape of the next. In the last integration run, two of the five hand-offs composed in full, two in part and one did not. See [LIMITATIONS.md](LIMITATIONS.md).

### What does DEFAULT_ASSUMED mean?
It marks a choice that a specification left to the project owner and that nobody has confirmed. The package builds the recommended default and labels its output. A default is not a result and not a tested choice.

### What do ABSTAINED and SKIPPED mean?
ABSTAINED means that a step gave no answer on purpose, and SKIPPED means that it was not run. The hand-off package uses ABSTAINED by default for steps 12 and 13, which its README says have no package, and the specification text says SKIPPED. The owner has not confirmed either word.

### What does NOT_CALIBRATED_V0 mean?
It is a fixed word in the output of the intake triage. It means that the triage rules have not been fitted to data or checked against outcomes. It is separate from the Step 1 confidence, which has a fitted temperature and the strict figures beside it.

### What are the pedigree, curation and limits pages?
They are preview pages that show one made-up example in your browser tab and are connected to nothing. The pedigree page checks the structure of a family, the curation page checks a draft decision against rules, and the limits view lists the limits of one example analysis. No menu links to them, and [PREVIEW_PAGES.md](PREVIEW_PAGES.md) says what each shows and refuses.

### Do the preview pages send what I type anywhere?
Their code says no. The HTML of each page carries a rule against requests from the page's script, and a static test of each script finds no network call and no storage. This guide did not run the pages in a browser, so it holds no network trace, and [PRIVACY_DRAFT.md](PRIVACY_DRAFT.md) lists the files.

### Why does a case with no declared ancestry get no variant answer?
When ancestry is not declared, the hand-off gives the frequency step no group weights, and in the integration run the later evidence step abstained on every variant. An abstention is a result and not an error. The run record is outside the repository, and [LIMITATIONS.md](LIMITATIONS.md) names the files that show the rule.

## Reuse and reporting

### How do I cite it?
No archived release and no DOI exist yet. Cite the repository address, the commit you used and the access date. Cite the HPO paper (Gargano et al., Nucleic Acids Research 2024, 52(D1):D1333-D1346, doi:10.1093/nar/gkad1005) and the Phenopacket Store as those projects ask. The page's "Cite this" block repeats this.

### What licence covers the code and the data?
The code is under the MIT licence, which covers the code only. The data sources have their own terms, listed in the NOTICE file and in [docs/LICENCE_REGISTER.md](../LICENCE_REGISTER.md). The terms of OMIM, Orphanet and DECIPHER have not been verified for this site.

### Who wrote it, and was AI used?
The repository is the project owner's. The code, documentation and evaluation scripts were written with assistance from an AI model (Anthropic Claude) under the owner's direction, and so was this guide. Every reported number comes from a logged run. The author list in the citation file is a placeholder.

### How do I report a problem?
Use the issue tracker of the source repository, which `README.md` and `CITATION.cff` link, and put no patient data or identifiers in it. Security problems follow `SECURITY.md` and not a public issue.

### Will Genoarch design drugs?
No. The roadmap extends toward existing-compound and repurposing hypotheses from public data. The platform designs no compounds, discovers no drugs, and gives no clinical advice. Only retrieval code exists for that part, on a local branch, and it has been run on synthetic inputs only (see [WHAT_IS_BUILT.md](WHAT_IS_BUILT.md)).
