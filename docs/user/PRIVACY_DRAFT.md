> **DRAFT FOR COUNSEL ONLY. NOT IN FORCE. NOT LEGAL ADVICE.**
> This text is a draft written by an AI assistant for review by a qualified lawyer. It is not legal advice and it is not in force.
> It describes what the code in this repository does today. It decides no question that belongs to the project owner or to counsel. Every open question is listed at the end.
> One AI model family (Anthropic Claude) wrote this file, and no person has reviewed it.

# Privacy notice (draft for counsel)

Genoarch is a research-use-only tool. It is not a medical device. It works on terms from the Human Phenotype Ontology (HPO), a standard list of named clinical features. This draft covers the Step 1 Analyze page as it stands on the branch `integration-r17-2026-12-25`, plus the pages linked from its menu and the pedigree, curation and limits pages that no menu links to. It does not cover the public site as deployed today, which was older when the state of record was last read on 2026-12-24 (UNVERIFIED since then).
Each row below says what the code does, and where the sentence comes from. Where a fact was not checked, the row says UNVERIFIED. Bases that start with UX01 or UX03 are review notes of the project that are kept outside this repository; they are not files that you can open here.

## 1. What the page does with what you enter

| What | What the code does today | Basis |
| --- | --- | --- |
| Phenotype terms you type, paste or choose | They are processed in your browser. They are not sent anywhere by the website. | Legal view in `web/index.html`; `README.md`; test `tests/core/test_web_static.py` |
| Requests the page makes | The page asks its own site for files with GET requests: the page, scripts, styles, fonts, the index, the calibration file, the method card, a build-information file and, when the Literature view opens, the literature records. It makes no POST request and no request to another host. | UX03 review of the integrated page (no request left the local server); UX01 review of the older page (13 first-load requests, all same origin) |
| Build-information file | The page asks for a small build-information file on every load. The repository ships a placeholder that says "unknown", so a copy of the site built from it answers the request and draws no error, and the footer says "unknown" until a deploy writes the real identifier over the file. A host that serves a copy without the file answers 404. | UX03-13; UX04-08; `docs/DEPLOY.md`; `tests/core/test_build_info_file.py` |
| Third-party content | None. No third-party scripts, fonts, images or analytics. Typefaces are served from the same site. | `README.md`; Legal view in `web/index.html` |
| Cookies | None are set by the page's own scripts. A search of the page scripts found no cookie access. Whether the host sets any is UNVERIFIED. | search of `web/js` for this draft; UX01 review |
| Browser storage on the Analyze page | None. A search of the page scripts found no use of local storage, session storage or indexed storage. | search of `web/js` for this draft; UX01 review |
| Browser storage elsewhere | The intake preview page writes to session storage only when you press "Save in this browser tab", reads it to offer a Restore button, and removes it with Forget. The Models preview page reads one local-storage key that the separate simulation writes, to show a read-only credits view, and writes or removes nothing. No page script sets a cookie or uses indexed storage. | a script scan of `web/js` and the page files (`tests/docs_user/test_docs_user_int08.py`); `web/js/intake.js`; `web/js/modelhub.js` |
| The five preview pages: network requests | The HTML of the pedigree, curation, limits, report and board pages carries the rule `connect-src 'none'` and the rule `form-action 'none'`. They are written to stop a request made by the page's script and a form submission. A static test of each page's script finds no network call in it. A page still asks its own site for its own files when it loads. This draft did not run the pages in a browser and holds no network trace. | `web/pedigree.html`; `web/curation.html`; `web/limits.html`; `web/report.html`; `web/board.html`; `tests/core/test_pedigree_static.py`; `tests/core/test_curation_static.py`; `tests/core/test_limits_static.py`; `tests/core/test_report_static.py`; `tests/core/test_board_static.py` |
| Every page in the web folder: the guard test | A guard test applies the repository's rules to every page, style sheet and script in `web/` and to a fresh static build. It fails if anything loads from another host, or if a script makes a network call other than a same-origin fetch of a relative path. The five preview pages are among the files it reads. It reads files and does not run a browser. | `tests/guards/test_guard_no_network.py`; `tests/core/test_web_static.py` |
| The five preview pages: storage | None. A static test of each page's script finds no use of local storage, session storage, a cookie or indexed storage in it. The pedigree page says that reloading clears its form. | the same five test files; `web/pedigree.html` |
| Files you choose on the limits and report pages | The limits view and the report viewer read a JSON file that you choose, inside the browser tab. The script of each page sets the largest file it opens at 2,000,000 bytes. The scripts that read it have no network call. | `web/limits.html`; `web/js/limits.js`; `web/js/report_view.js` |
| What the pedigree and curation pages take in | The pedigree form has no field for a name, a birth date or free text. A separate box takes pasted text in a six-column layout, and the page refuses pasted text that looks like a name, a date or an identifier. The page's script says that this check is a format filter and not a detector of personal data. A refusal names row numbers and codes and does not repeat the text. The page asks you to tick a sentence that says the family is made up or that you may share its data. The curation page has no free-text note, and it does not save a draft decision. | `web/pedigree.html`; `web/js/pedigree.js`; `web/curation.html`; `tests/core/test_pedigree_static.py` |
| Menu links to the three newest pages | No menu on the Analyze page links to the pedigree, curation or limits page. A person reaches them by the name of the file. | `web/index.html` |
| What the outgoing-call guard covers | The repository's guard for outgoing calls reads Python files with `ast`. It does not read the JavaScript of the web pages, and its own text says it is a lint and not a security boundary. | `packages/genoarch_gov/scripts/check_gov_calls.py` |
| A link to your list | "Make a link to this list" writes the list into the part of the address after the # sign. A browser does not send that part to a server. Anyone who has the link can read the list, and your browser history keeps it. No link is made unless you press the button. | note under the phenotype box in `web/index.html` |
| Downloads and copies | Download JSON, Download CSV and Copy results as JSON are made in your browser from the result on the screen. They are not sent anywhere. The file holds your phenotype list and a provenance block. | export note in `web/index.html`; `docs/DATA_CARD.md` |
| Links to other sites | A link from a term to the HPO site opens in a new tab. That site receives the address you open, which names one term, and your browser's usual connection details. | Legal view in `web/index.html` |
| The host's own logs | The host that serves the page may keep ordinary web-server logs of the files it sends, under its own policy. The page cannot see them. How long they are kept is UNVERIFIED. | Legal view in `web/index.html` |

## 2. Optional server mode

The page asks a server to compute only if the host adds a meta tag named `genoarch-server` with the value `detect`. The shipped page has no such tag, so a static host sees no request for it.
Where the tag is present, the page requests `health`, and when you choose "Genoarch server API" it sends a POST request named `analyze` with the terms and settings. The Legal view says the terms are then used for the request only and are not stored by the application.
The API code has no logging of its own. What the web server in front of it records is UNVERIFIED. The API allows requests from any origin for GET and POST.

## 3. What the page does not ask for

The page has no accounts, no sign-in and no payment. It asks for no name, address, date of birth or record number. It takes HPO terms, and it also accepts a pasted GA4GH Phenopacket.
Nothing in the page stops you from typing identifying text into the search box or pasting a Phenopacket that holds a subject name or date. The page reads only the term and the excluded flag of each phenotypic feature. A test pasted a synthetic Phenopacket whose subject fields held marker strings and found none of them in the exported result or in the lines the page printed; the rest of the page's memory was not searched.
The project's guidance is to use synthetic or fully de-identified input only, and to put no patient data into an issue or a pull request.

## 4. Keeping and deleting

The page keeps your list in memory. Closing the tab discards it. Nothing is stored by the page unless you make a link, a download or a copy, or use the intake preview's save button. Deleting a download or a link is up to you. Your browser history may hold a link.
"Load saved results" reads a file you choose, in your browser, and does not send it anywhere.

## 5. Other services you may meet

- The source repository and its issue tracker are on GitHub. Anything you post there is public and is handled under GitHub's own terms. Do not post patient data or identifiers.
- The Hugging Face Space named in the README holds an older static copy of the site. It may show older text. Its own host policy applies.
- The separate simulation of accounts and plans runs in your browser, keeps its state in local storage under one key, and takes no real payment. It is not part of the Step 1 page.

## 6. Contact and responsible party

The repository names no legal entity and no contact address for privacy questions. It deliberately holds no e-mail address. Reports go to the issue tracker of the source repository, and security problems follow `SECURITY.md`.
Controller name: [TO BE SUPPLIED BY THE OWNER]. Privacy contact route: [TO BE SUPPLIED BY THE OWNER].

## 7. Questions counsel must answer

1. Is a list of phenotype terms for a real patient personal data or health data in the jurisdictions that matter, even though the page never sends it anywhere?
2. Does the page need a cookie or consent notice, given that its own scripts set no cookie and the host's behaviour is UNVERIFIED?
3. Who is the controller or the responsible party, and which contact route should the notice name?
4. Does a link that holds a phenotype list in its address create any duty, since the list stays in browser history and can be shared by the user?
5. What must the notice say about the host's server logs, which the project cannot see or control, and about the link to the HPO site?
6. Does optional server mode need its own notice, retention statement or processing agreement, and what does the host in front of the API record?
7. How should the notice treat a pasted Phenopacket that may hold direct identifiers, given that the page has no technical block?
8. Are any rules for children, research ethics or health-data transfer triggered by use in a clinic or a research group?
9. Which jurisdictions apply to a site that is open to anyone, and which rights notices follow?
10. What should the notice say about the Hugging Face Space copy and about the separate simulation?
11. Should the owner's decisions on the intake preview page, which can save to session storage, change this text before it is shown to the public?
12. Does the research-use-only line need more formal wording to hold in each jurisdiction?
13. The five preview pages are written to make no request and to store nothing. If a menu links to them later, or a server is connected, which text must change first?
14. The limits view and the report viewer read a file that a user chooses. Does a file that could hold personal data need a statement, given that the page script makes no request?
15. The pedigree page asks a user to tick a sentence that the family is made up or that the user may share its data. Does counsel want that wording changed?
