# Genoarch interface design

The interface is a tool page, not a product page: the analysis workspace is the home route and nothing sits between
the visitor and it. This file records the rules that `web/css/app.css`, `web/index.html` and `web/js/app.js` follow,
so that later changes stay consistent. The case intake page (`web/intake.html`, `web/css/intake.css`) builds on the same tokens and rules.

## Principles

1. Tool first. `#analyze` is the default route; `#home` and unknown hashes open it. One descriptor line and one
   data-version line precede the workspace.
2. Quiet and dense. Every ranked result is a table; structure comes from thin rules, not boxes or shadows.
3. Numbers are the content. Identifiers, scores and release tags are set in the monospace face with tabular numerals.
   A thin bar next to a probability is a secondary cue, never the only one.
4. State is stated. Present is accent-filled and Absent is ink-filled; a ruled-out disease moves to a list and can be
   restored. The abstain note and errors are the only places that use the warning colours.
5. Plain wording. The research-use-only statement appears in the descriptor line, the footer and the Legal page.

## Tokens

Defined once in `:root`. The only colour literal in the stylesheet outside it is the suggestion-list shadow.

| Token | Value | Use |
| --- | --- | --- |
| `--bg` | `#ffffff` | page, inputs, text on filled controls |
| `--surface` | `#f6f7f8` | input panel, table headers, notices |
| `--ink`, `--ink-2`, `--ink-3` | `#14171a`, `#4a5159`, `#5f666f` | text, secondary text, placeholders and control borders |
| `--rule`, `--rule-strong` | `#d9dde1`, `#b7bec6` | dividers; table header rule, neutral button borders |
| `--accent`, `--accent-tint` | `#1f4e79`, `#e8eef5` | links, focus ring, Present; selected row, hover |
| `--warn`, `--warn-tint` | `#8a4b00`, `#fbf1e3` | abstain note and errors only |

Contrast (WCAG 2.x, computed from these values): ink 17.99:1 on bg, ink-2 8.04:1, accent 8.66:1, warn 6.09:1 on
warn-tint, ink-3 5.81:1 on bg, 5.41:1 on surface, 4.97:1 on accent-tint and 5.20:1 on warn-tint (tests/core/test_a11y_contrast.py).
Control borders use ink-3 because rule-strong is 1.88:1 against bg. Light theme only.

## Type

IBM Plex Sans 400, 500, 600 and IBM Plex Mono 400, 500, latin subset, woff2, self-hosted in `web/fonts/` under the
SIL Open Font License 1.1 (`web/fonts/OFL.txt`). `dist/genoarch.html` embeds them as data URIs. Base size 15px on a
1.55 line; h1 24px, h2 17px, h3 15px, all weight 600; secondary text 13px. Tabular numerals are on by default.

## Layout

- Page width at most 1360px; side padding 24px, 16px at 560px and below.
- Analyze: input panel 320px on the left, results to its right, 32px gap. At 1100px and below the panel stacks above
  the results (two columns inside it from 721px); the summary list becomes one column at 860px and below.
- Results order: summary list, Genes, Diseases, Terms that would most change the ranking, Gene hypotheses, Evidence, copy as JSON.
- Tables scroll inside their own container so the page itself does not scroll sideways (checked at 390, 768, 1024
  and 1440px). The Evidence table is height-bounded with a sticky header.
- Routes, in nav order: Analyze (default), Method, Literature, About, Legal. Unknown hashes open Analyze. The hash holds the route
  only; filter and sort state stays in memory. The navigation also carries a plain link to the Roadmap page (`roadmap.html`, between
  Literature and About). It is a page of its own, not a route: the link has no `data-route`, and the page repeats the masthead with
  its own link marked `aria-current="page"`.
- Method, About, Legal and the text above the Literature table use a 44rem text column. Corner radius is 0 to 2px.
- Keyboard: skip link first; rows and toggles are real buttons (`aria-pressed`); 2px accent focus ring with a 2px
  offset; focus stays on the control after keyboard activation. `prefers-reduced-motion` is honoured.

## Literature table

`#literature` is a text column (44rem: the statement and the data-version line "N records. Last checked <date>.") above the
controls and one table. The data comes from `web/data/literature.json`; with no records the page shows "No records are loaded."
and nothing else.

- Columns: Year, Reference, Venue, Topic and role, Access, Links, Checked. The Reference cell has authors and title on the first
  line (the title is the text of the DOI link, else of the PubMed link) and the note on a second line in secondary text (13px,
  `--ink-2`). The table scrolls inside its own container (minimum width 64rem, so it scrolls at 390, 768 and 1024px and fits at
  1440px; derived from the CSS, not measured in a browser).
- Sort: real buttons in the Year, Reference (first author) and Topic and role headers; `aria-sort` on the header cell; the active
  button is ink-coloured with a 2px accent underline, no arrows or icons; the caption states the sort in words. Default is year,
  newest first. Sorting is stable: ties keep the order of the data file (year descending, first author, id).
- Filters: text (title, authors, venue, note; every word must match), topic and role selects with counts, and "Free full text
  only" (PMC, publisher or preprint access). A "Showing X of N" line sits in a polite live region; Reset restores filters and sort.
- Links: DOI, PubMed, PMC and arXiv, each built in `web/js/literature.js` (`linkUrl`) from the record fields after a pattern
  check; plain anchors in the same tab with `rel="noopener noreferrer"` and `referrerpolicy="no-referrer"`. They are anchors to
  other hosts, which the resource rule allows; every resource stays relative.
- Copy shown records as CSV or RIS: clipboard only, no download.

## Roadmap page

`roadmap.html` shows the status of every foundation, step and layer from `web/data/roadmap.json`, the data file that also produces the
README tables (`make roadmap`). It follows the same grammar as the Literature page and adds no new component.

- Order: page head (h1 and the research-use-only banner in the `ruo-strong` style), a 44rem text column (scope statement, what
  exists today, one count line), two filters, one table, then the legend of the labels and the source line.
- Status is words only: Built, Specified or Planned. No pills, badges or icons. The single built row is set in the accent colour
  and weight 600, and the word says the same, so colour is never the only cue.
- Filters: Phase and Status selects with counts in the option text and a Reset button, each with a visible label. The count line
  ("Showing X of N items.") is a polite live region and the table caption states the filter in words. Everything works from the
  keyboard: native selects and buttons, a focusable scroll container for the table (minimum width 62rem), a skip link first.
- No script means no table: the page then says so and points to the README. The data request is one same-origin fetch of
  `data/roadmap.json`; the page loads nothing from other hosts, which `tests/core/test_web_static.py` checks.

## Deliberately avoided

- Hero sections, feature grids, step strips, pricing, calls to action.
- Gradients, glass effects, shadows (one 1px-bordered suggestion list is the single exception).
- Pills, badges, icons, emoji, illustrations, corner radius above 2px.
- A second accent colour (no violet, no pink), dark mode, decorative animation.
- Uppercase or letter-spaced labels, centred headings.
- Any third-party resource: fonts, scripts, analytics, images. `tests/core/test_web_static.py` fails on one.

## Reference review

Computed styles were read in a browser on 2026-11-27 from five public research tools and two company home pages. The
pages read were the FBN1 gene page on gnomAD, a PubMed search-results page, and the home pages of Monarch Initiative,
the Human Phenotype Ontology site, Semantic Scholar, GeneDx and Elicit. These are style measurements, not screenshot
comparisons; the pane used was too narrow to compare layouts by eye. The font figures are counts of the first
elements sampled on each page.

| Site | Typeface | Body text | Links and controls | Tables |
| --- | --- | --- | --- | --- |
| gnomAD | system sans stack, `-apple-system` first | 14px, black on `rgb(250, 250, 250)` | black buttons, 7px radius; grey fills `rgb(248, 249, 250)` | collapsed, 1px black rules, bold header without fill, cell padding 7px 10px 7px 0 |
| PubMed | system sans stack, `BlinkMacSystemFont` first (490 elements); Merriweather (10) | 16px, `rgb(33, 33, 33)` on white | links `rgb(0, 113, 188)` without underline; buttons `rgb(32, 85, 138)` | header fill `rgb(241, 241, 241)`, bold; cell padding 10px 15px; 1px rules `rgb(91, 97, 107)` |
| Monarch Initiative | Poppins (470 elements) | 16px, black; h1 28px at weight 600 | teal `rgb(0, 140, 153)` for links (underlined) and buttons | no table on the page read |
| Human Phenotype Ontology | Titillium Web (229), Roboto (25), Material Icons (13) | 14px, black | orange `rgb(236, 151, 54)` and pink `rgb(255, 64, 129)` | no table on the page read |
| Semantic Scholar | Roboto (245), Helvetica (36), Roboto Slab (12) | 14px, `rgb(46, 65, 79)` | yellow `rgb(243, 210, 95)`, blue `rgb(24, 87, 182)`, navy `rgb(17, 34, 61)` | no table on the page read |
| GeneDx | IBM Plex Sans (475), IBM Plex Serif (15), one custom face (10) | 16px, `rgb(26, 26, 26)` on `rgb(247, 244, 231)`; h1 64px at weight 600 | blue `rgb(71, 96, 231)`, lilac `rgb(191, 189, 255)`, green `rgb(44, 103, 93)`, yellow `rgb(251, 225, 70)` | no table on the page read |
| Elicit | Special Gothic Variable (54), Martina Plantijn Regular (11), DM Mono (4); generic sans-serif on 428 | body element 12px, black on `rgb(252, 252, 248)`; h1 64px at weight 400, `rgb(8, 61, 68)` | teal `rgb(8, 61, 68)` and `rgb(2, 99, 112)`, lime `rgb(229, 255, 151)` | no table on the page read |

What this changes in the interface: nothing. The two tools that serve ranked result tables (gnomAD, PubMed) use a white
or near-white page, near-black text at 14 to 16px, one blue or black control colour, and 1px table rules with a plain or
lightly filled header. That is the arrangement already in the tokens above (15px base, one accent, `--surface` table
headers, `--rule` dividers). The three research-tool home pages with a web typeface carry one to three saturated brand
colours, and the two company home pages open on a 64px hero heading over a tinted page with three to four brand colours;
the interface keeps one accent, no brand colour and no hero, and opens in the tool. One choice differs from the two
comparators and stays: the self-hosted IBM Plex faces, kept for tabular numerals in identifiers and scores, where gnomAD
and PubMed use the system stack. GeneDx also sets IBM Plex Sans, so the typeface is not what separates a product page
from a tool page; the hero, the tint and the brand colours are.
