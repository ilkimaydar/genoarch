# The preview pages: what each shows and what it refuses

Genoarch is for research use only. It is not a medical device, and it gives no diagnosis. One AI model family (Anthropic Claude) wrote this file, and no person has reviewed it.

**What a preview page is.** A preview page shows one SYNTHETIC example in your browser and is connected to nothing. It runs no step of the platform and works on no real case. Seeing a page here is not evidence that the step behind it works. Words that are new to you are explained in [GLOSSARY.md](GLOSSARY.md).

## Which pages this file covers

Five pages sit in the `web/` folder of the branch `integration-r17-2026-12-25`. All five were added after the r6 integration. Two are linked from the menu of the Analyze page: the case board and the report viewer. The other three are the newest and are the "three new pages": the pedigree form editor, the curation workspace and the limits and unknowns view.
No menu on any other page links to those three. You open them by the name of the file: `web/pedigree.html`, `web/curation.html` and `web/limits.html`. Each of the three carries a menu with a link back to the Analyze page.

Seven more preview pages were added to `web/` after those five: `web/si1_gate.html`, `web/si1_evidence.html`, `web/si1_asof.html`, `web/si1_runs.html`, `web/si1_export.html`, `web/si1_account.html` and `web/si1_review.html`. Each shows one screen of the planned case-board design on SYNTHETIC example data, and each says in its title that it is a preview. No menu links to them, and each is connected to nothing. The table below does not copy their text, and nobody has opened them in a browser yet, so how they look and behave is UNVERIFIED.

## What the text of each page says

The table below is made by a script. The script reads the page's HTML and its script file. It copies sentences from there and does not paraphrase them. Where a cell is empty, the page has nothing to copy for it.

<!-- pages-run:start -->
| Page (file) | What the page says it is, in its own words | What it refuses or does not do, in its own words | Status words in the page or its script | Words it prints for a state or a choice | Codes in its script |
| --- | --- | --- | --- | --- | --- |
| Pedigree form editor (`web/pedigree.html`) | Preview with one SYNTHETIC family (SYN-F1: made up, not a real person). The page is connected to nothing: it makes no network request, stores nothing, and has no download or copy button. | Text that looks like a name, a date or an identifier is refused, and a refusal names row numbers and codes, never the text. It has no field for a name, a birth date or free text, no age in years, and no download, copy or share control (export off). | DEFAULT_ASSUMED, UNVERIFIED, SYNTHETIC | "male", "female", "sex not stated", "affected", "unaffected", "status unknown", "Error", "Warning", "Note", "yes", "no", "not stated" | 24 check and refusal codes, such as E_CAP_PEDIGREE, E_CYCLE, E_DUPLICATE_ID |
| Curation workspace (`web/curation.html`) | Preview. This page shows SYNTHETIC evidence items and a SYNTHETIC history in this browser tab. | There is no free-text note on this page. A draft decision is only checked against the rules and shown here; it is not saved, not sent and does not change any count. | DEFAULT_ASSUMED, UNVERIFIED, SYNTHETIC | "Accept", "Modify (lower the points)", "Reject", "Defer (decide later; no reason needed)", "Endorse (a second person confirms an accepted item)", "Withdraw", "Pending, not counted", "Accepted", "Accepted and endorsed", "Rejected", "Withdrawn", "Stale: evidence changed after acceptance", "Not in the pending lane" | ACTION_NOT_ALLOWED_IN_STATE, MODIFIED_POINTS_INVALID, NOT_ACCEPTED, NOT_IN_LANE, NO_ACTION_CHOSEN, POINTS_MISSING, RAISE_NOT_ALLOWED, REASON_NOT_IN_LIST, RULESET_MAX_UNKNOWN, STALE_BOUND_HASH, UNKNOWN_ACTION, UNKNOWN_ITEM |
| Limits and unknowns view (`web/limits.html`) | Preview. This page joins one SYNTHETIC example (fixed sentences, plain-language cards and a made-up list of limits) in this browser tab. | An output made for any other audience is not shown. Wording check refused: a template sentence fails the wording check, so no page is built. An output is shown only if it passes the checks below; otherwise nothing from it is shown. | DEFAULT_ASSUMED, ABSTAINED, ANSWERED, SYNTHETIC | "Pass", "Fail", "Note" | S17F-NOCARD (a card is missing), S17F-LINT (the wording check refused) |
| Report viewer (`web/report.html`) | Preview. This page shows one SYNTHETIC example report by default. | Nothing is uploaded, saved or sent. A report is shown only if it passes the checks below; otherwise nothing from it is shown. | ANSWERED, SYNTHETIC | "Answered", "Candidate, answer withheld", "Abstained, answer withheld", "Live review", "Stale review", "Not reviewed", "Needs second review", "Assessed, adequate", "Assessed, with gaps", "Not assessed", "Coverage unknown" | none |
<!-- pages-run:end -->

## The case board

The case board shows eight example cards for one SYNTHETIC case called SYN-0001, and each card is in a different state. Its own text says that the page is connected to nothing and that every name, count and figure on it is invented. It gives each card one of these labels: Ready, Waiting, Not needed, Not run, Cancelled, Running, Cancelling, Answered, Declined to answer, Not allowed, Error, Out of date, and Replaced by a newer run.
The page says that every state has a text label, that the border style is a second cue and that the colour is a third. A card labelled "Declined to answer" is a finished result and not an error.
The run buttons on the board are inactive and say so. Nothing can start, be cancelled or be retried there. The board's data are in `web/js/board_data.js`.

## What the pages have in common

- **The page's script is told to make no request.** The HTML of each of the five pages carries a content security rule with `connect-src 'none'` and `form-action 'none'`. That rule tells a browser to refuse a request made by the page's script and to refuse a form submission. A page still loads its own style sheet and script files from the site.
- **No network call and no storage in the scripts.** A static test for each page reads its script and fails on a network call or on storage. The test for the pedigree page also fails on an export. The test for the case board also fails on a timer and a clock. [PRIVACY_DRAFT.md](PRIVACY_DRAFT.md) names the tests.
- **Two pages read a file you choose.** The limits view and the report viewer read a JSON file from your computer, inside the browser tab. The script of each page sets the largest file it opens at 2,000,000 bytes.
- **Reloading clears the page.** The pedigree page says that reloading clears the form.
- **This file did not run the pages in a browser.** The statements above are about the code and its static tests. They are not a recorded network trace.

## Choices built in that nobody has confirmed

Some limits on these pages are owner choices that the specification left open. The page code builds the recommended default and marks it DEFAULT_ASSUMED. A default is not a result, and no owner has confirmed it.

| Page | Choice built in | Decision | Script file |
| --- | --- | --- | --- |
| Pedigree form editor | At most 12 people in a family; an attestation before a PED text is read; form and import first; no download or copy; no segregation computed in the page | D-S16-8, D-S16-7, D-S16-6 | `web/js/pedigree.js` |
| Curation workspace | One reviewer's acceptance counts (policy single); a reviewer may lower a strength and not raise it | SB4-D6, SB4-D7 | `web/js/curation.js` |
| Limits and unknowns view | A limit with no plain-language card gives a fixed line, marks the page a draft and blocks release | SX3-D7 | `web/js/limits.js` |

## What changed on the pages since the r6 integration

This section comes from a comparison of the r6 tip with this branch for every file in `web/`. These are the changes that a visitor can see on the pages that existed at r6.
Already followed by the r8 update of these guides:

- The page title is now "Analyze | Genoarch".
- The table of terms that could be added to the case has a new name, "Terms that would most change the ranking". It says that it is a research hypothesis and not an examination order. The About text says the page "lists the terms that would most change the ranking".
- The scope text says that the platform extends to existing-compound and repurposing hypotheses from public data and designs no compounds.
- The abstention sentence gives the abstain rate with the case's own paper withheld beside the rate with the paper in the index.
- The Settings row reads the field `fitted_values`, and an exported file marks a built-in example in `input.source`.
- The Cite this section has a note for a browser with JavaScript off.

Changed after that update, and described here for the first time:

- The Analyze menu gained two links, "Case board" and "Report viewer". It has no link to the pedigree, curation or limits page.
- The Method view prints "not measured in E0b" for the rows that the E0b run does not measure: the negative log-likelihood, the expected calibration error before temperature scaling, and the gene expected calibration error. [HOW_TO_READ_A_RESULT.md](HOW_TO_READ_A_RESULT.md) explains the two figure columns.
- The first-use explanation no longer prints a gene expected calibration error. It says that this value was not measured in E0b.
- The structure viewer calls a probability a "reported probability" and adds the word "uncalibrated" unless the loaded file names a calibration id.
- The Models and services page puts its wide tables in boxes that a keyboard can reach. It also words the CellGemma adapter differently: the adapter takes a ChEMBL identifier or a gene symbol and nothing else, and it looks nothing up.
- The five pages above were added, with their style sheets and scripts.

Changed after the r13 integration, by the R14 wave (each of these is a change of words or of what a page shows, and none changes a result):

- The pedigree page now says "give one family per case" when the rows name more than one family. After a refusal of an id shape it adds one sentence that says to rename each person to P, F, M or S1 to S99 and the family to a short code such as FAM1. A text longer than 20000 characters is refused; that number is this page's own limit and not a value of the specification.
- The limits page says what its stand-in wording check lets through: a flagged word that has a negator such as not or no within 60 characters of it. The production check is the shared lint, not this page.
- The case board shows the sentence "This page could not start: its embedded data failed its own check" when its data script is missing or fails its own check; before, it showed nothing in that case. The name that a screen reader reads for its roadmap table is now "Steps and roadmap status, table".

## What these pages cannot do

- They compute nothing about a real person. The examples are fixed text and made-up values.
- The pedigree page checks the structure of a family. It computes no segregation and no risk figure for anyone, and it says so.
- The curation workspace checks a draft decision against rules. It saves nothing, so no decision is recorded.
- The limits view and the report viewer show a file only if it passes their checks, and otherwise show nothing from it. The limits view also refuses an output made for any audience other than research staff and advocates.
- The intake suggestions on the pedigree page are UNVERIFIED against the specification of the intake step. The page says so itself.
- Whether any of these pages is on the public site is UNVERIFIED. The state of record last read on 2026-12-24 does not list them.
