> **DRAFT FOR COUNSEL ONLY. NOT IN FORCE. NOT LEGAL ADVICE.**
> This text is a draft written by an AI assistant for review by a qualified lawyer. It is not legal advice and it is not in force.
> Each clause repeats what the repository already says today and names the file it comes from. It decides no question that belongs to the project owner or to counsel. Open questions are listed at the end.
> One AI model family (Anthropic Claude) wrote this file, and no person has reviewed it.

# Terms of use (draft for counsel)

These draft terms cover the Step 1 Analyze page of Genoarch and its documents, and clause 15 mentions the preview pages. Genoarch is for research use only. It is not a medical device.
A clause in square brackets is a placeholder. The repository holds no text for it.

## 1. Clauses and where each comes from

| No. | Draft clause | Basis in the repository today |
| --- | --- | --- |
| 1 | **Research use only.** Genoarch is a research tool. It is not intended for diagnosis, treatment, screening or any clinical decision, and its output must not be used to make or confirm a diagnosis. | Legal view in `web/index.html`; `README.md`; `web/data/method_card.json` |
| 2 | **No medical device.** Genoarch is not a medical device. | Legal view in `web/index.html`; page footer |
| 3 | **What you may enter.** Enter Human Phenotype Ontology terms. Do not enter patient names, dates of birth, record numbers or other identifiers, and do not put patient data into an issue or a pull request. | `README.md`; `CONTRIBUTING.md`; `SECURITY.md` |
| 4 | **Results can be wrong.** Rankings reflect similarity between phenotype terms and published annotations. They can be wrong, incomplete or biased by gaps in the annotation data. Gene hypotheses are leads for research and not evidence of causality. | Legal view in `web/index.html` |
| 5 | **How to quote accuracy.** The reported accuracy comes from solved, published cases and is not a measurement on undiagnosed patients. Quote the strict figure, with the case's own paper withheld, and show the headline figure beside it with its label. | `docs/EVALUATION.md`; `docs/MODEL_CARD.md` |
| 6 | **Third-party data.** The index is derived from the Human Phenotype Ontology and from OMIM, Orphanet and DECIPHER entries distributed in the HPO annotation file. Each source keeps its own terms. The terms of OMIM, Orphanet and DECIPHER have not been verified for this site. | `NOTICE`; `docs/DATA_CARD.md`; `docs/LICENCE_REGISTER.md` |
| 7 | **Attribution.** This product uses the Human Phenotype Ontology (ontology release 2026-09-01, annotation release 2026-09-02). Cite the Human Phenotype Ontology as its project asks. | `NOTICE`; Legal view in `web/index.html` |
| 8 | **Code licence and no warranty.** The software is provided under the MIT licence, "as is", without warranty of any kind. The licence covers the code only and not the data files. | `LICENSE`; `NOTICE`; Legal view in `web/index.html` |
| 9 | **AI-use disclosure.** The code, documentation and evaluation scripts were written with assistance from an AI model (Anthropic Claude) under the direction of the project owner. | `README.md`; Legal view in `web/index.html` |
| 10 | **No accounts, no payment.** The website has no accounts and takes no payment. A separate simulation of accounts and plans is not a service and takes no real payment. | `README.md` |
| 11 | **No promise of service.** Maintenance is on a best-effort basis and no response time is promised. Release targets in the roadmap are planning labels and not dates or promises. | `SECURITY.md`; `README.md` |
| 12 | **Reporting.** Report a problem on the issue tracker of the source repository. Report a security problem by the route in the security policy and not in a public issue. | `README.md`; `SECURITY.md` |
| 13 | **Limitation of liability, indemnity, governing law, disputes, changes to the terms.** [NO TEXT IN THE REPOSITORY. COUNSEL TO ADVISE WHETHER AND HOW.] | none |
| 14 | **Responsible party and contact.** [TO BE SUPPLIED BY THE OWNER.] | none; the repository names no entity |
| 15 | **Preview pages.** The pedigree, curation, limits, report and case board pages show made-up examples in your browser tab. They are previews and not services. Their own text says that they run no step and are connected to nothing. Use only made-up data on them. | `web/pedigree.html`; `web/curation.html`; `web/limits.html`; `web/report.html`; `web/board.html` |

## 2. Wording rules for any later version

- Keep the research-use-only sentence on every page and in every export.
- Never show the headline accuracy without the strict figure beside it.
- Do not describe the tool as giving a diagnosis, clinical advice, or any treatment or examination order.
- Do not describe a specified or previewed step as available. Only part of Step 1 runs today as a working page.

## 3. Questions counsel must answer

1. Do these terms need to be a click-through agreement, or is a notice enough for a site with no accounts?
2. Does the MIT licence of the code, with data files outside it, need a clearer split in the terms?
3. Are the terms of OMIM, Orphanet and DECIPHER, which the maintainers have not verified, a barrier to the index file as shipped? The owner decides what to do next.
4. How should the research-use-only limit be worded so that it holds in each jurisdiction, and should it name professional users?
5. What disclaimer, if any, should cover the strict and headline accuracy figures, which are provisional AI-agent runs?
6. What limitation of liability and governing law fit a free research tool run by an individual or a university?
7. Does the AI-use disclosure need to say more than it does now?
8. Do the terms of GitHub Pages, as the site's host, limit what the site may do? The repository records that a signed-in or paid product cannot use that host.
9. Who is the contracting party, and does the owner's institution need to review or approve this text?
10. What should the terms say about the separate simulation, and about the older copy on Hugging Face?
11. Do the five preview pages need terms of their own, and does clause 15 say enough about made-up data?
12. The pedigree page asks a user to tick a sentence that the family is made up or that the user may share its data. Who carries the duty if the sentence is not true?
