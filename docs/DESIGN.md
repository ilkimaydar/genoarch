# Genoarch interface design

The interface is a tool page, not a product page: the analysis workspace is the home route and nothing sits between
the visitor and it. This file records the rules that `web/css/app.css`, `web/index.html` and `web/js/app.js` follow,
so that later changes stay consistent.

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
| `--ink`, `--ink-2`, `--ink-3` | `#14171a`, `#4a5159`, `#6b727b` | text, secondary text, placeholders and control borders |
| `--rule`, `--rule-strong` | `#d9dde1`, `#b7bec6` | dividers; table header rule, neutral button borders |
| `--accent`, `--accent-tint` | `#1f4e79`, `#e8eef5` | links, focus ring, Present; selected row, hover |
| `--warn`, `--warn-tint` | `#8a4b00`, `#fbf1e3` | abstain note and errors only |

Contrast (WCAG 2.x, computed from these values): ink 17.99:1 on bg, ink-2 8.04:1, accent 8.66:1, warn 6.09:1 on
warn-tint, ink-3 4.86:1 on bg. ink-3 is used for text on bg only (4.16:1 on accent-tint). Control borders use ink-3
because rule-strong is 1.88:1 against bg. Light theme only.

## Type

IBM Plex Sans 400, 500, 600 and IBM Plex Mono 400, 500, latin subset, woff2, self-hosted in `web/fonts/` under the
SIL Open Font License 1.1 (`web/fonts/OFL.txt`). `dist/genoarch.html` embeds them as data URIs. Base size 15px on a
1.55 line; h1 24px, h2 17px, h3 15px, all weight 600; secondary text 13px. Tabular numerals are on by default.

## Layout

- Page width at most 1360px; side padding 24px, 16px at 560px and below.
- Analyze: input panel 320px on the left, results to its right, 32px gap. At 1100px and below the panel stacks above
  the results (two columns inside it from 721px); the summary list becomes one column at 860px and below.
- Results order: summary list, Genes, Diseases, Phenotypes to examine next, Gene hypotheses, Evidence, copy as JSON.
- Tables scroll inside their own container so the page itself does not scroll sideways (checked at 390, 768, 1024
  and 1440px). The Evidence table is height-bounded with a sticky header.
- Method, About and Legal use a 44rem text column. Corner radius is 0 to 2px.
- Keyboard: skip link first; rows and toggles are real buttons (`aria-pressed`); 2px accent focus ring with a 2px
  offset; focus stays on the control after keyboard activation. `prefers-reduced-motion` is honoured.

## Deliberately avoided

- Hero sections, feature grids, step strips, pricing, calls to action.
- Gradients, glass effects, shadows (one 1px-bordered suggestion list is the single exception).
- Pills, badges, icons, emoji, illustrations, corner radius above 2px.
- A second accent colour (no violet, no pink), dark mode, decorative animation.
- Uppercase or letter-spaced labels, centred headings.
- Any third-party resource: fonts, scripts, analytics, images. `tests/core/test_web_static.py` fails on one.
