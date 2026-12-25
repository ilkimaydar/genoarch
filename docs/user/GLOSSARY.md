# Glossary

Plain definitions of the words used on the Analyze page and in these guides. The last column names the repository file that defines the term, where one exists.
Genoarch is for research use only. It is not a medical device. One AI model family (Anthropic Claude) wrote this file, and no person has reviewed it.

| Term | Plain definition | Defined in |
| --- | --- | --- |
| Absent phenotype | A term you mark as not present in the patient. At the default settings it does not change the ranking. | `web/data/method_card.json` |
| Absent weight (beta) | How much a phenotype marked Absent lowers a disease that lists it. The fitted value is 0. | `docs/MODEL_CARD.md` |
| Abstain, abstention | The tool's own "no answer": your terms match no disease better than random phenotype sets do, so it names no top gene or disease. | `docs/MODEL_CARD.md` |
| ABSTAINED | A status word for a step that gave no answer on purpose. The hand-off package uses it by default for the two steps that have no package. | `packages/genoarch_handoff_target/genoarch_handoff_target/settings.py` |
| Adapter | A small function that changes the output of one step into the shape the next step reads. It refuses when it would have to guess. | `packages/genoarch_handoff_chain/README.md` |
| Annotation | A link between a disease and an HPO term, with a frequency where known. | `docs/DATA_CARD.md` |
| Best-match average | A similarity score that pairs each patient term with its closest disease term and averages the pairs. | `web/data/method_card.json` |
| Blend weight (w) | The share given to the disease-to-patient direction in the default blended mode. The fitted value is 0.05. | `docs/MODEL_CARD.md` |
| Blended mode | The default similarity mode, a mix of the patient-to-disease and disease-to-patient best-match averages. | `web/data/method_card.json` |
| Calibration | The step that fits the temperature on a separate slice of cases. The noun does not claim the confidence is well calibrated. | `docs/MODEL_CARD.md` |
| Calibration slice | The 3,619 solved cases used to fit the temperature. Its diseases are disjoint from the test slice. | `docs/MODEL_CARD.md` |
| Case's own paper | The publication that reported a test case. Also called its source paper. | `docs/EVALUATION.md` |
| Confidence, model confidence | The top-1 probability the model reports. It is not a measured chance of being right. | `docs/MODEL_CARD.md` |
| Curation | Research review of evidence items, in which a reviewer accepts, modifies, rejects or defers each item and gives a reason from a closed list. | `web/js/curation.js` |
| DECIPHER | A database of patient and variant data. Its disease entries reach the index through the HPO annotation file. | `docs/LICENCE_REGISTER.md` |
| DEFAULT_ASSUMED | A label on a choice that a specification left to the project owner and that nobody has confirmed. The package builds the recommended default. | `packages/genoarch_handoff_target/README.md` |
| Disease-disjoint split | A split of cases into calibration and test slices so that no disease appears in both. | `docs/DATA_CARD.md` |
| Entropy | A measure of how spread out the disease probabilities are. Low entropy means a few diseases hold most of the probability. | `web/data/method_card.json` |
| Evidence table | The table that shows, for the selected disease, each of your terms and its closest disease annotation. | `docs/DESIGN.md` |
| Expected calibration error (ECE) | The average gap between confidence and accuracy over 15 bins. | `docs/EVALUATION.md` |
| Expected information gain | How many bits of uncertainty about the top diseases a new answer would remove on average. | `web/data/method_card.json` |
| GA4GH Phenopacket | A standard JSON file for a patient's phenotypes. The page accepts one as pasted input. | `docs/DATA_CARD.md` |
| Gene hypothesis | A gene outside the top ten diseases whose known phenotypes match at least two specific terms of yours. A lead, not an association. | `web/data/method_card.json` |
| Gene probability | The sum of the probabilities of a gene's linked diseases, each shared equally across that disease's genes. | `web/data/method_card.json` |
| Hand-off | The passing of one step's output to the next step as input. Five direct hand-offs between steps are refused and need an adapter. | `packages/genoarch_handoff_chain/README.md` |
| Headline figure | An accuracy measured with each case's own paper still in the index. It is inflated by source-publication overlap. | `docs/EVALUATION.md` |
| HPO identifier | The code of a term, such as HP:0001166. | `docs/DATA_CARD.md` |
| HPO, Human Phenotype Ontology | A controlled vocabulary of phenotype terms, with links from diseases to terms. | `NOTICE` |
| Index | The file `web/data/index.json.gz`, derived from the HPO release files, that the page loads. | `docs/DATA_CARD.md` |
| Information content (IC) | How specific a term is: the natural log of the number of diseases divided by the number annotated to the term. | `web/data/method_card.json` |
| Interval | A 95% range from a bootstrap over the 537 test diseases. A wide interval means the figure is uncertain. | `docs/EVALUATION.md` |
| Knowledge as of | The later of the two HPO release dates behind a result. | `docs/DATA_CARD.md` |
| Leave-publication-out | Removing a case's own paper from the evidence before ranking it. The strict figures use it. | `docs/EVALUATION.md` |
| Linked gene | A gene that the index links to a disease. A disease without one is marked "no linked gene". | `docs/DATA_CARD.md` |
| Margin, top-1 margin | The gap between the probabilities of the first and second disease. | `web/data/method_card.json` |
| Method card | The page and file that state the method, parameters and evaluation of the engine. | `web/data/method_card.json` |
| Model card | The document that states the engine's intended use, parameters and evaluation. | `docs/MODEL_CARD.md` |
| NOT_CALIBRATED_V0 | A fixed word in the intake triage output. It means the triage rules have not been fitted to data, so nothing there is a measured rate. | `packages/genoarch_schema/genoarch_schema/intake.py` |
| Null patient, random patient | A random phenotype set matched in specificity, used by the abstention test. | `web/data/method_card.json` |
| OMIM | A catalogue of human genes and genetic conditions. Its terms for this site are not verified. | `docs/LICENCE_REGISTER.md` |
| Open-world test | The abstention test. It asks whether your terms resemble any disease more than random sets do. | `docs/MODEL_CARD.md` |
| Orphanet | A rare-disease resource. Its entries reach the index through the HPO annotation file. | `docs/LICENCE_REGISTER.md` |
| p-value (open-world) | The share of random patients that score at least as high as yours. The tool abstains when it is above 0.05. | `web/data/method_card.json` |
| Pedigree | A family structure built from coded choices: each person, sex, affected status and parents. The pedigree page holds no names and no dates. | `web/pedigree.html` |
| Phenopacket Store | A collection of solved, published cases. Used only to fit and test the confidence. | `docs/DATA_CARD.md` |
| Phenotype | An observable feature of a patient, written as an HPO term. | `docs/DATA_CARD.md` |
| Possible duplicate | A mark on a disease whose name another source also lists. The index does not merge them. | `docs/MODEL_CARD.md` |
| Posterior | The probability the model gives a disease after seeing your terms. The page calls it Probability. | `web/data/method_card.json` |
| Present phenotype | A term you mark as observed in the patient. | `web/data/method_card.json` |
| Provenance | The record of which data, settings and engine produced a result. | `docs/DATA_CARD.md` |
| Provisional ranking | A ranking shown before the abstention test has finished. It names no top row. | `web/js/app.js` |
| Reported probability | The number printed in the Probability column and in the Top gene and Top disease rows. | `docs/MODEL_CARD.md` |
| Research use only | The scope line: no diagnosis, no treatment decision, not a medical device. | `README.md` |
| Resnik similarity | A way to score two terms by the information content of their most specific shared ancestor. | `web/data/method_card.json` |
| Roadmap status labels | Built, Preview built, Specified and Planned: how far an item has got. Only Built runs on the site. | `web/data/roadmap.json` |
| Rule out | A button that removes one disease from your own ranking. It is not a statement about the patient. | `web/js/app.js` |
| Score | The similarity number that orders the rows. The page does not print it. | `core/genoarch_core/engine.py` |
| Simulation | A separate model of accounts and plans. Nothing in it is real. | `README.md` |
| SKIPPED | A status word for a step that was not run. The specification text uses it for a missing step, and the hand-off package defaults to ABSTAINED instead. | `packages/genoarch_handoff_target/genoarch_handoff_target/settings.py` |
| Softmax | The formula that turns scores into probabilities that add up to one. | `web/data/method_card.json` |
| Source-publication overlap | The case's own paper being cited by the annotation rows of its own disease. It inflates the headline figure. | `docs/EVALUATION.md` |
| Strict figure | An accuracy measured with the case's own paper withheld. The figure to quote. | `docs/EVALUATION.md` |
| Synthetic | Made up for an example or a test, with no real person behind it. A result on a synthetic case says nothing about a patient. | `docs/user/WHAT_IS_BUILT.md` |
| Temperature (T) | A number that sets how sharply scores become probabilities. The default is 0.1736. | `docs/MODEL_CARD.md` |
| Test slice | The 6,726 cases from 537 diseases used to measure accuracy. | `docs/EVALUATION.md` |
| Top-1, top-3, top-10 | The true answer was the first row, or among the first three or ten rows. | `docs/EVALUATION.md` |
| Universe, disease sources | The set of diseases ranked: OMIM, Orphanet and DECIPHER, or OMIM and DECIPHER only. | `web/data/method_card.json` |
| UNVERIFIED | A fact that was not read from a source in the session that wrote it. Treat it as unknown. | `docs/LICENCE_REGISTER.md` |
| z | A disease's score standardised against the random patients of the abstention test. | `web/data/method_card.json` |
