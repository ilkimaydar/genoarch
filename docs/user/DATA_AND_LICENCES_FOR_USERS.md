# Data and licences, in plain words

This page is a plain-language reading of two project files: the licence register in this repository ([docs/LICENCE_REGISTER.md](../LICENCE_REGISTER.md)) and the project's dataset register, version 6 (it lives in the project's planning folder, outside this repository).
It is not legal advice and it is not in force. One AI model family (Anthropic Claude) wrote this file, and no person has reviewed it. It states no licence that the registers do not state. UNVERIFIED means a register says the provider's own terms were not read. Genoarch is for research use only. Words that are new to you are explained in [GLOSSARY.md](GLOSSARY.md).

## What the site's index is made from

The Analyze page loads one derived file, `web/data/index.json.gz`. It is built from Human Phenotype Ontology (HPO) release files and is not a copy of them. The full release files are not redistributed in this repository, and `scripts/fetch_data.sh` downloads and checks them. The processing steps are in [docs/DATA_CARD.md](../DATA_CARD.md).

| Source | What Genoarch takes from it | What the registers say | Status |
| --- | --- | --- | --- |
| HPO ontology (terms, labels, synonyms, links) | The phenotype terms and their parents | Custom HPO terms, not a Creative Commons licence: cite and acknowledge, show the version, do not alter content or logical relations. Commercial use is UNKNOWN. | Verified open as recorded on 2026-12-23 |
| HPO disease annotations (phenotype.hpoa) | Links from diseases to terms, with frequencies | HPO terms apply, and rows derived from OMIM need OMIM's permission. The two registers class it differently (UNKNOWN, and RESTRICTED_DUA in row DSM-0033 of the dataset register) and agree it waits for an owner decision. | Restricted, owner action open |
| OMIM | Disease identifiers, names and annotations as the HPO file distributes them | Terms page not read. | UNVERIFIED, owner action open |
| Orphanet | Disease identifiers, names, annotations and gene links as the HPO file distributes them | Orphadata products are recorded as CC BY 4.0, and other products as conditional access. Which terms govern the rows in the HPO file is not stated. | Mixed, UNVERIFIED for these rows |
| DECIPHER | 47 disease entries as the HPO file distributes them | Terms of use with extra privacy restrictions, and bulk access by agreement. | Restricted, owner action open |
| Phenopacket Store 0.1.27 | Nothing is bundled. Only fitted numbers and results computed from it | The code repository is BSD-3-Clause. The repository's own register lists it UNVERIFIED, because no licence for the case data was read. The newer dataset register (row DSM-0001, checked 2026-12-23) lists it as verified open under BSD-3-Clause and says no separate licence is stated for the case data. | The two registers differ |

Three facts matter for users.

- The index file does contain identifiers, names and annotations that came from OMIM, Orphanet and DECIPHER through the HPO annotation file. The NOTICE file says the maintainers have not verified the terms for these three sources. Check their terms before any commercial use.
- The MIT licence covers the code only. It does not cover the data files.
- Genoarch displays the HPO release dates and a statement that it uses the HPO. If you reuse the index or its results, keep that statement and cite the HPO paper (see [FAQ.md](FAQ.md)).

## What the licence classes mean

The register groups sources into classes. The letters are the platform's own labels.

| Class | Plain meaning | Rows in the licence register |
| --- | --- | --- |
| A, public domain (CC0) | No conditions on reuse. | 8 |
| B, attribution (CC BY or other attribution terms) | Reuse is allowed if you credit the source and follow its notes. | 53 |
| C, share-alike | Reuse is allowed, and adapted versions must carry the same licence. | 7 |
| D, restricted (non-commercial only, academic only, or a data-use agreement) | Needs the provider's permission or an agreement before use. | 35 |
| U, unresolved (UNKNOWN) | Treated as closed until someone reads the terms. The register is built to fail closed. | 26 |

The register has 129 rows in total: 54 are verified open, 29 are UNVERIFIED candidates, and 46 are restricted and wait for the owner. The platform's own agents list controlled-access data for the owner. They never request it, never use it and never bundle it.
The project's dataset register, version 6, holds 742 rows: 171 verified open, 444 candidates, 94 restricted and waiting for the owner, 23 rejected and 10 superseded. For cost it records 289 rows as free, 15 as free for academic users, 11 as free with registration, and 427 as unknown. It records no row as paid.

## Sources named for later steps

None of these is used by the site today. They are named for steps that are specified but not built, so this is a plan and not a promise. All class and status values are copied from the licence register.

| Register id | Source | Class | Status | Plain reading |
| --- | --- | --- | --- | --- |
| L02A-01 | gnomAD | OPEN_SHAREALIKE (C) | VERIFIED_OPEN | Open database licence: credit it, and offer adapted versions under the same licence. |
| L02A-02 | ClinVar | OPEN_ATTRIBUTION_OTHER (B) | VERIFIED_OPEN | Credit requested. Not intended for direct diagnostic use, and submitters may claim rights in their records. |
| L02A-10 | GenCC | OPEN_CC0 (A) | VERIFIED_OPEN | No conditions. Credit is requested, not required. |
| L02A-15 | Human Protein Atlas | OPEN_CC_BY (B) | VERIFIED_OPEN | Credit the source. Third-party exceptions are listed. |
| L02A-17 | Reactome | OPEN_CC0 (A) | VERIFIED_OPEN | No conditions for the data. |
| L02A-18 | STRING | OPEN_CC_BY (B) | VERIFIED_OPEN | Credit the source and name its version. |
| L02A-38 | ChEMBL | OPEN_SHAREALIKE (C) | VERIFIED_OPEN | Share-alike. The web interface has its own terms. |
| L02A-08 | MONDO | OPEN_CC_BY (B) | **UNVERIFIED** (CANDIDATE) | The project page states CC BY 4.0, and nothing else was read. |
| L02A-26 | UniProt | OPEN_CC_BY (B) | **UNVERIFIED** (CANDIDATE) | CC BY 4.0 is recorded, and the provider's page was not confirmed. |
| L02A-59 | Phenopacket Store | OPEN_ATTRIBUTION_OTHER (B) | **UNVERIFIED** (CANDIDATE) | See the table above. |
| L02A-06 | Orphanet / Orphadata, conditional products | RESTRICTED_DUA (D) | RESTRICTED_OWNER_ACTION | Access depends on who you are and what you use it for. Academia needs at least a data transfer agreement. |
| L02A-07 | OMIM | RESTRICTED_DUA (D) | RESTRICTED_OWNER_ACTION | UNVERIFIED: the terms page was not readable. |
| L02A-12 | DECIPHER | RESTRICTED_DUA (D) | RESTRICTED_OWNER_ACTION | Bulk access by agreement. |
| L02A-13 | PanelApp | NONCOMMERCIAL_ONLY (D) | RESTRICTED_OWNER_ACTION | Non-commercial. Commercial or healthcare use needs a written agreement. |
| L02A-40 | DrugBank | NONCOMMERCIAL_ONLY (D) | RESTRICTED_OWNER_ACTION | Non-commercial research use only. |

## What this means for you

- To read results on the site you need no licence and no account.
- To reuse the index, the fitted numbers or the exported results, follow the HPO conditions above, and check OMIM, Orphanet and DECIPHER terms yourself.
- To use Genoarch's data commercially, take advice first. The registers leave commercial use of the HPO, OMIM, Orphanet and DECIPHER content unresolved.
- The owner still has to decide which restricted sources, if any, to apply for. Until then only public data are used, and no application has been made.
