# Accessibility statement

Status: short statement of 2026-12-23 for the Genoarch web page (`web/index.html`, `web/js`, `web/css`). It lists what was changed for keyboard and screen-reader use, what was
tested and with what, what was not tested, and the gaps that are known. **It does not claim conformance with WCAG or with any other standard.** Research use only.

## What the page does for keyboard and assistive-technology users

* A "Skip to content" link is the first stop of the page. A "Skip to results" link is the next stop after the search box and moves focus to the Results heading, or to the
  results block while no ranking is shown. A "Skip past the literature table" link comes before the table on the Literature view.
* Each phenotype in the list is three Tab stops (the link to the HPO term, the Present / Absent radio group, Remove); the arrow keys move between Present and Absent.
* The phenotype list is not a live region. A hidden status line says a removal, a changed status, Clear all and a loaded example; the line under the search box says what
  was added, the count of suggestions and "No HPO term matches ...".
* The phenotype panel and the results block are sections named by their headings (no unnamed element carries a name).
* The text colours have a contrast of at least 4.5:1 on the backgrounds they are drawn on (the lowest rendered pair measured in Chrome is 5.41:1).
* The Remove button and the Present and Absent options declare a size of at least 24 by 24 CSS pixels.
* The Literature view draws 50 records at a time (619 rows and 2,256 links at once before), with a pager above and below the table.
* When the index or the calibration file cannot be loaded, the phenotype controls are turned off, a Retry button appears and the message is plain. A browser that lacks a
  feature the page needs is told which one. With JavaScript off the loading texts are hidden and one message says that JavaScript is needed.

## What was tested, and how

| What | How | Where |
|---|---|---|
| Tab presses from the search box to the results: 28 to 24 with 5 terms, 168 to 129 with 40 terms | real Tab key presses in Chrome for Testing 159 (Playwright), and a tab-order model run on the DOM in jsdom 31.3.0 that gives the same counts | `tests/js/test_a11y_keyboard.py` |
| Skip links, radio groups, focus after a change | jsdom | `tests/js/test_a11y_keyboard.py`, `tests/js/test_a11y_literature_pages.py` |
| Text of the list status and of the line under the search box | jsdom (the text only) | `tests/js/test_a11y_announcements.py` |
| Section names, no name on a generic element | HTML parsed in a test, no browser | `tests/core/test_a11y_static.py` |
| Contrast of the colour tokens and of every rendered text node on the five views | WCAG 2.x formula; jsdom sweep; the same sweep in Chrome | `tests/core/test_a11y_contrast.py`, `tests/js/test_a11y_contrast_dom.py` |
| Size of Remove and of the options | declared sizes in jsdom (no layout there); boxes measured in Chrome | `tests/js/test_a11y_target_size.py` |
| Failure states, Retry, JavaScript off, feature detection | jsdom, Node, and Chrome | `tests/js/test_a11y_failure_states.py`, `tests/js/test_browser_support.py` |
| The ranking shown by the page is unchanged | 13 SYNTHETIC lists compared with the page before these changes, down to the hash of the export | `tests/js/test_page_ranking_unchanged.py` |

## Not tested

* **No screen reader was used**: not NVDA, JAWS, Narrator, VoiceOver or TalkBack. What a screen reader says for the status lines, the radio groups, the sections and the
  combobox is unverified; the tests check the text and the attributes, not the speech.
* No browser other than Chrome for Testing 159 (and jsdom): not Firefox, Safari or Edge, and no phone or tablet. The browser table in `docs/DEPLOY.md` gives the first versions that
  have each feature the scripts use, not versions on which the page was run.
* No automated accessibility checker (axe-core or similar) was run. Reflow and zoom to 400 percent (WCAG 1.4.10), text spacing after these changes (1.4.12), forced-colours mode
  (a rule exists for the selected option and was not looked at), voice control and switch access were not tested.
* The text of the Method, About and Legal pages was not reviewed for reading level or plain language.

## Known gaps

* Many controls are smaller than 24 by 24 CSS pixels on their own. Measured in Chrome on the Analyze view at 1280 pixels: 54 of 113 interactive elements (15 text buttons such
  as Clear all phenotypes and the example buttons, 18 links, 13 buttons that select a disease row, 5 term-id links, 1 summary and the 2 radios under Settings). Whether the spacing around
  them is enough was checked only with an approximate script (0 failures at 1280 pixels, 16 at 390 pixels, the same before and after these changes; scroll containers inflate it) and
  was not checked by hand. The new skip link is 1 pixel until it has focus.
* The summary list (`dl`) keeps an `aria-label`; whether ARIA allows a name there was not checked.
* The suggestion list under the search box follows the combobox pattern but was not used with a screen reader.
* A page of the Literature table is still 50 rows with about three links each; a long page is a long Tab path, and the skip link is the way past it.
* The statement link in the footer points to this file in the source repository and works only once the file is on the default branch.

## Reporting a problem

Use the issue tracker linked in the footer of the page. Please say which browser and which assistive technology you used.
