# Notes for a JavaScript port of 1a, 1b and 1d

There is no browser port in IMP05 (the brief says none is to be built). This file lists what a port must replicate and the golden files it must
reproduce, so that the Python and the JavaScript decide identically. The repository's `web/js/engine.js` already has `normalizeHpoId`, `resolve` and
`prepare`, which 1b calls; a port adds the modules below and reads the same data files.

The package is lexical and rule-based and makes no clinical accuracy claim. A port inherits that: a faithful port reproduces the Python's output on
the golden files, which says nothing about real clinical text.

## 1. Files a port reads (all JSON, all checked in)

| File | What it is |
| --- | --- |
| `web/data/index.json.gz` (repository) | the HPO-derived index: term ids, labels, synonyms, `ic6` (information content in millionths), parents, ancestors. Ontology 2026-09-01 |
| `genoarch_phenotyping/data/assertion_rules.json` | cue classes, windows, pseudo phrases, terminators; version 2 |
| `genoarch_phenotyping/data/aspects.json` | inheritance, onset and modifier term ids and labels, from HPO release 2026-12-09 |
| `genoarch_phenotyping/data/replaced_by.json` | obsolete id to replacement (one hop each), and the obsolete ids that name none, from HPO release 2026-12-09 |
| `genoarch_phenotyping/schemas/s1a.schema.json`, `s1b.schema.json`, `s1d.schema.json` | JSON Schema (draft 2020-12) of the three outputs; validate port output against them |
| `tests/golden/synthetic_calibration.json` | the synthetic calibration the 1d golden cases use (format `genoarch-gate-calibration`) |

## 2. What must be replicated, in order

### 2.1 Text layer (`text.py`)

* **Word regex.** Letters and digits `0-9A-Za-z` and `\u00C0-\u00D6`, `\u00D8-\u00F6`, `\u00F8-\u024F`, optionally joined by `'` or `\u2019` between letter runs.
  In JavaScript use the `u` flag. Offsets in the output are Python code points; a JavaScript string indexes UTF-16 code units. They differ for any
  character outside the Basic Multilingual Plane (emoji), so convert (iterate with `for...of` or `Array.from` to count code points).
* **Lower-casing.** `toLowerCase()` agrees with Python's `str.lower()` on this letter range, including U+0130 (it becomes two code points in both).
  Apostrophes are then deleted and `SPELLING_RULES` are applied in the listed order, then the `-ised` and `-isation` rewrites (lengths 6 and 8).
* **Stem.** The rules of `text.stem`, in order; `feet`, `teeth`, `children` irregular. All-digit words are kept.
* **Upper-case word** (abbreviation candidate): two or more letters, none lower-case. Python tests `c == c.upper()` per letter; use
  `c === c.toUpperCase()` with a letter test of `\p{L}`.
* **Sentences.** The splitter of `text.split_sentences` exactly: ends at `\n`, `\r`, `;`; at `!` and `?` before whitespace or the end; at `.` before whitespace or
  the end unless the word before it (letters and dots, lower-cased) is in the abbreviation list; the ending character belongs to its sentence;
  blank ranges are dropped.

### 2.2 Dictionary (`lexicon.py`)

* One key per phrase (label, then each synonym in order): the tuple of word stems. Skip a phrase with no word, with more than 24 words
  (`MAX_PHRASE_TOKENS`), or made only of stop words. A single upper-case word of 2 to 6 letters (`isalpha`) becomes an abbreviation key, matched
  case-exactly against the raw text word.
* Several terms can share a key: keep the best entry per term (a label beats a synonym), and rank terms by (label before synonym, `ic6` ascending,
  term index ascending). The first is the match; the number of terms is the ambiguity count.
* `first_max[stem0]` is the longest key that starts with that stem; the matcher uses it to bound the search.
* `ic6` comes straight from the index (`terms.ic6`). Python computes `int(round(ic * 1e6))`, which rounds half to even; the index stores integers, so
  reading them directly avoids the difference.
* Check: `Lexicon.fingerprint()` is SHA-256 over `id TAB label TAB synonym ... LF` for every term in order (UTF-8). Every golden file stores it
  (`lexicon_sha256`); a port that gets another value is reading another index.

### 2.3 Matching and cues (`proposer.py`, `assertion.py`, `rules.py`)

* Per sentence: all dictionary matches at every word start, lengths from `min(first_max, remaining)` down to 1, plus abbreviation matches; sort by
  (length descending, start ascending, abbreviation after ordinary); take a candidate when none of its words is taken.
* Cues: for every free word, every phrase length up to `max_len` that touches no concept word; look the word tuple up in the trigger table (the
  rule file's phrases cut into words by the same tokeniser; loading refuses a phrase in two classes); sort by (length descending, start ascending);
  non-overlapping. A pre cue acts on a concept that starts after it, a post cue on one that ends before it, when the words between are at most
  the class window and no terminator lies between (family cues also stop at `family_terminators`). A `?` glued to the end of the mention (also
  after one space) or ending the text before it makes it uncertain. The reasons come out in the order negation, uncertain, hypothetical, family.
* Mention confidence (`confidence.py`) is integer arithmetic; the constants are printed in `docs/lexical_rules.md`. Review reasons come out in the
  order negation, uncertain, hypothetical, family, low_confidence, ambiguous.
* Grouping key (term, excluded, family). Group confidence: the maximum over the mentions that need no review, or over all when none is clean.
  Spans: the sorted distinct (start, end) pairs. Terms sort by (first start, id, assertion, needs_review). `conf` is `milli / 1000`.
* `abstain` is `TOO_LITTLE_TEXT` when the count of present, clean terms with `conf >= 0.700`, plus the number of typed terms, is below 2.

### 2.4 1b (`normalise.py`, `aspects.py`, `chains.py`)

For each finding in input order: normalise the id with the engine's `normalizeHpoId` (unparseable: raw text, control characters replaced by a space,
trimmed and cut to 120 characters, goes to `unresolved`); a finding with review reasons whose id is not in `accepted` is flagged (`family_history` when
`family` is among its reasons, else `low_confidence`) and not ranked; ids the index resolves go to present or absent (flag `obsolete_mapped` for an
alternative id); other ids follow the `replaced_by` table (at most five hops, a repeat is a cycle, an obsolete id without replacement is an error: the raw
input goes to `unresolved` and the id is flagged with the error code), then are looked up in the aspect table (by id, or by label for an alternative
id that the index lists as a term outside the Phenotypic abnormality subtree): a present metadata term goes to `passthrough`, an excluded one is only
flagged `non_phenotypic_aspect`; a term the index calls not a phenotype is flagged `non_phenotypic_aspect`; anything else is unresolved.

Then: a term that is both present and excluded after resolution abstains with `CONTRADICTORY_FINDINGS` (the message names the first such term by id
order, as `Label (HP:id)`; the lists are withheld). Otherwise call `prepare(present, absent)` with ids in index order. `s1b.present` and `.absent` are its `present_used` and
`absent_used`, in its order. `folded` pairs each folded present term with each kept descendant. Flags added afterwards: `absent_implied_by_present`,
`absent_folded`, `over_general` (kept present terms with `ic6 < 2,000,000`) and `antonym_pair` (kept present terms that share a parent and whose
lower-case names are the same after swapping a prefix pair of `ANTONYM_PREFIX_PAIRS`). Flags are unique (id, code) pairs sorted by id then code (plain
string order, not a locale order). `unresolved` keeps first occurrences only.

### 2.5 1d (`conformal.py`, `verdict.py`, `selective.py`)

* Upstream abstention first: 1a's, then 1b's, gives `UPSTREAM_ABSTAINED` with the upstream message (`next_evidence` is `[{type: "text"}]` for 1a only).
* Stratum label `regime|nbin|tertile`: regime `text` when there was text, else `terms`; bins `n1-3`, `n4-6`, `n7-12`, `n13+`; tertile from the two IC-mass
  cut points of the calibration (`ic_mass` is the sum of `ic6` of the kept present terms). Merge order: the label, `regime|nbin|*`, `regime|*|*`, `*|*|*`,
  the first with at least `min_stratum` (100) calibration cases, scores pooled over the fine strata the pattern matches.
* `k = ceil((n + 1) * (1 - alpha) - 1e-9)`; `q_hat` is the k-th smallest score, or 1.0 when `k > n`. A disease is in the set when
  `(1 - posterior) <= q_hat + 1e-12`. The ranking must reach past the threshold or cover the universe (else an error).
* Size 0 abstains `SET_EMPTY`; size at most `k_max` proceeds `SET_WITHIN_KMAX` (with `diseases`, sorted `genes`, `selection_record`; `alpha_spent` is `alpha`);
  larger abstains `SET_TOO_LARGE` with the message of S01 section 5. No calibration, or no stratum big enough: `GATE_NOT_CALIBRATED`. Rule B
  compares `score` with `tau`. The up-to-three `next_evidence` items and the message tail use the ranking's `next_phenotypes` in order.
* The messages are constants in `constants.py`; the three of S01 section 5 are verbatim.

### 2.6 Output form

Keys are exactly those of the three schemas; optional keys (`abstain`, `conformal_set.diseases`, `.genes`, `next_evidence[].id`, `.gain`, `conformal_set`,
`selection_record`) are absent, not null, when empty; `s1d.score` and `.threshold` are `null` when there is none. Compare with the golden files by canonical JSON (the IMP01 rule in
`genoarch_schema/canonical.py`: keys sorted by UTF-16 code unit, floats by the ECMAScript Number-to-String rule, no whitespace) and by the stored `output_sha256` (SHA-256 of that text).

## 3. Golden files a port must reproduce

Each file holds `input` (text, typed ids, accepted ids, alpha, `k_max`, whether a calibration is used, and the whole ranking written out), `output` (the
s1a, s1b and s1d blocks) and `output_sha256`. All are SYNTHETIC: the ranking and the calibration are invented by `tests/phen_synthetic.py`, and only s1a and s1b come
from the real index. Regenerate with `python tools/make_golden.py` (review the diff: a change is a change in behaviour).

| File | Covers |
| --- | --- |
| `tests/golden/g01_worked_example.json` | the S01 worked example text with a typed onset term: five spans, one negation accepted by the reviewer, onset passthrough, `SET_WITHIN_KMAX` in stratum `text\|n4-6\|mid` |
| `tests/golden/g02_variant_b_abstain.json` | one typed term, a set of 37 diseases: the exact S01 abstain message, stratum `terms\|n1-3\|low` |
| `tests/golden/g03_contradiction.json` | "No seizures were observed." with Seizure also typed as present and the negation accepted: `CONTRADICTORY_FINDINGS`, lists withheld, `UPSTREAM_ABSTAINED` with that message |
| `tests/golden/g04_too_little_text.json` | text with no phenotype: `TOO_LITTLE_TEXT`, then `UPSTREAM_ABSTAINED` with that message and `next_evidence` `[{type: text}]` |
| `tests/golden/g05_held_for_review.json` | relative, uncertain, hypothetical and negated mentions held back (flags `family_history`, `low_confidence`); merged stratum `text\|n1-3\|*` |
| `tests/golden/g06_typed_ids.json` | typed ids only: a loose id form, an obsolete id the index maps, unknown and malformed ids in `unresolved`, inheritance, onset and clinical-course terms passed through, non-phenotype flags, an excluded root implied by present terms, folding, an antonym pair, merged stratum `terms\|*\|*` |
| `tests/golden/g07_not_calibrated.json` | the worked example with no calibration: `GATE_NOT_CALIBRATED` |
| `tests/golden/synthetic_calibration.json` | input to the 1d cases above (not an output) |

The schema files (`genoarch_phenotyping/schemas/s1a.schema.json`, `s1b.schema.json`, `s1d.schema.json`) validate every `output` block. The data files named in
section 1 (`aspects.json`, `replaced_by.json`, `assertion_rules.json`) must be read as they are, not rebuilt.

## 4. Where a port is most likely to differ

* Offsets in UTF-16 code units instead of code points (only when the text has characters outside the Basic Multilingual Plane).
* `Math.round` and Python's `round` on `ic * 1e6` (read `ic6` instead).
* Sorting with a locale-aware comparison (use plain `<` on strings and numbers).
* `\w` and `\b` in regular expressions (the Python code never uses them for words; use the explicit class of 2.1).
* Printing floats: write `milli / 1000` and let the canonical rule print it (0.91, not 0.9100000000000001).
* Treating an absent optional key as `null`, or the reverse.
