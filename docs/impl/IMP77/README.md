# Pedigree form editor v0 (IMP77), release R1 preview

A separate page, `web/pedigree.html`, where a person fills in a small family as a **form** (one row per person: sex, status, father, mother, identical twin), reads PED text, sees the structure checks of
`packages/genoarch_pedigree` as a list, a diagram and the pseudonymous member list that the case file uses. It is a **preview that is connected to nothing**: no network request, nothing stored,
no download, copy or share button; reloading clears the form. **Research use only.** It gives no diagnosis, no risk figure for any person and no advice, and it is not a medical device. It computes no segregation.

There is no slot for a name, a date or free text. People are coded `S1` to `S99`; the page makes the codes. Text that looks like a name, a date or an identifier is refused, and a refusal names row numbers and
codes, never the text.

## Walk-through with the synthetic family

SYNTHETIC, not a real person. The made-up family SYN-F1 is the nine-person worked example of the S16 spec (`docs/impl/IMP77/pedigree_demo.synthetic.json`, golden output `pedigree_demo.golden.json`).

1. Open `pedigree.html`. Press **Load the synthetic example (SYN-F1)**. The form shows nine rows `S1` to `S9`; the proband is `S6`.
2. **Checks** shows no finding: 9 people, 4 affected, no loop, no declared relatedness. Give `S5` the father `S1` and findings appear, each with its code, a word for its severity and a hint (a one-parent warning, a loop note and three notes that the parents of a child are related).
3. **Diagram**: squares are male, circles female, diamonds not stated; a filled symbol is affected, a `?` is not known; a double line joins parents who are blood relatives. The same facts are in a table below it.
4. **Family block** shows the PED text the page would write and the CaseSpec members: proband `S6` becomes `P`, its father `S5` becomes `F`, its mother `S3` becomes `M`, the others `S1` to `S6` in the order of their sorted ids,
   with the id map beside them (nothing is sent anywhere).
5. **For the intake form** suggests, for the case form (`intake.html`): pedigree `STRUCTURED_AVAILABLE`, affected relatives `TWO_OR_MORE`, parents related by blood `UNKNOWN`. It does not suggest "parents available",
   which is about samples, not about the tree. These are suggestions the person types in; nothing is filled in for them.
6. **Read PED text**: tick the confirmation, paste six-column PED text, press **Read this PED text**. The page refuses what the form cannot hold (ids that are not coded, duplicates, a parent that is not in the family,
   a person who is their own parent, more than 12 people) and names the codes and rows.

## What was built, and under which default

| Setting (`DEFAULT_SETTINGS`, `DEFAULT_ASSUMED` in the script) | Value | Decision | A test shows another value changes the output |
|---|---|---|---|
| `sizeCap` | 12 people | D-S16-8 (browser only, cap 12) | yes: with cap 20 a 13-person family is read, with 12 it is refused |
| `attestationRequired` | true | D-S16-8 (attestation before import, export off) | yes: the import is refused without the tick; with the setting off it is read |
| Form and import first, no canvas editor, no GPL code | form | D-S16-7 | n/a (a design choice: no drag-and-drop editor was built; no third-party code was copied) |
| Browser first, no segregation on the page | yes | D-S16-6 | n/a |
| Person ids | coded member ids (`P`, `F`, `M`, `S1` to `S99`) | IFC04 TH03 option a | the parity tests show the package accepts any short token and the page does not |

All of these are the spec's recommended defaults, **assumed, not decided by the owner**.

## Public API (`window.GenoarchPedigree`, also `module.exports` under Node)

| Name | What it does |
|---|---|
| `DEFAULT_SETTINGS`, `DEFAULT_ASSUMED` | The frozen settings object and the labels of the defaults. |
| `DEMO`, `SYNTHETIC_NOTICE` | The synthetic example and its label. |
| `newFamily`, `cloneFamily`, `addPerson`, `removePerson`, `nextId` | Form model; ids are `S1` to `S99`. |
| `parsePed`, `toPed`, `importPed` | Six-column PED text in and out; `importPed` applies the form's refusal rules. |
| `validate`, `summarize`, `countBySeverity`, `hasLoop`, `CHECK_TABLE` | The 19 structural checks (a port of `genoarch_pedigree.validate`), findings in the package's order. |
| `buildCaseSpecMembers` | Members with ids `P`, `F`, `M`, `S1` ..., the id map, and the package's refusal codes. |
| `intakeSuggestion` | Suggested values for three family questions of the intake form. UNVERIFIED mapping. |
| `drawingLayout` | Generation and order of each person for the diagram. |
| `initPage(document, {settings})` | Starts the page; the module starts itself unless `GenoarchPedigreeNoBoot` is set. |

## Files

| File | Role |
|---|---|
| `web/pedigree.html`, `web/js/pedigree.js`, `web/css/pedigree.css` | The page (strict policy, no inline script or style, own colour tokens). |
| `tests/js/pedigree_check.mjs`, `tests/js/pedigree_dom_check.mjs`, `tests/js/pedigree_parity_run.mjs` | Pure checks, jsdom checks, and the runner of the parity, golden and sample modes. |
| `tests/core/test_pedigree_static.py` | Policy, ban lists, contrast, wording, builds, Node runners, parity with the package on 30 families, and the join with the producing packages' PED samples. |
| `tests/js/intake_s19_form_check.mjs`, `tests/core/test_intake_static.py` | Audit of the intake page that already exists (see below) and the join with the editor. |
| `docs/impl/IMP77/PATCH_NOTES.md` | Lines for shared files (not applied), the join table, decisions. |

## The intake form

`web/intake.html`, `web/js/intake.js` and `web/css/intake.css` **already exist** (IMP06, before R12). They are not rebuilt. The audit finds: every family, earlier-test and ancestry list has the contract's values and
an explicit "Not known"; "none done", "none reported" and "declined" are their own values; the page asks for no name, date or contact detail. Against S19 task 16 (field help) it finds twelve controls without a hint
paragraph, among them the Pedigree list; one change is proposed in the patch notes (a hint under that list and a link to this page), which leaves eleven. The clinical reviewer pass of task 16 is an owner action and is not done.

## What it does not do

No canvas or drag-and-drop editor, no name, date, age or free text, no genotype columns, no segregation, no risk figure, no export, no storage, no network. No claim about accuracy or use in care.
Symbols follow common pedigree drawing practice; **UNVERIFIED** against a published standard here. The intake suggestion mapping is **UNVERIFIED** and needs the S19 owner to confirm it.

## How it was checked

Node 22 and jsdom run the pure, DOM and join tests. One run in Chrome for Testing 159 (a scratch script kept outside the repository, loopback only, SYNTHETIC family only) loaded this page and the intake page at 1280 and 320 px: no console message, no policy violation, no request except the page's own files, no sideways scroll, a visible focus ring on the first 14 tab stops, and axe-core 4.14.1 found no violation on either page (for this page it marked the contrast of the SVG labels as needing review; the Python test measures those colour pairs instead). Not done: Firefox, Safari, a real screen reader, a genuine forced-colours rendering, a pass by a second agent.
