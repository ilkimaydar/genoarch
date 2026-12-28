> **DRAFT FOR COUNSEL ONLY. NOT IN FORCE. NOT LEGAL ADVICE.**
> This text is a draft written by an AI assistant for review by a qualified lawyer. It is not legal advice and it is not in force.
> It describes what the code in this repository does today. It decides no question that belongs to the project owner or to counsel. Every open question is listed at the end.

# Privacy notice (draft for counsel)

Genoarch is a research-use-only tool. It is not a medical device. It works on terms from the Human Phenotype Ontology (HPO), a standard list of named clinical features. This draft covers the Step 1 Analyze page as it stands on the branch `integration-r6-2026-12-24`, plus the pages linked from its menu. It does not cover the public site as deployed today, which is older (UNVERIFIED in detail).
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
