# Notes for the browser Worker (a port of genoarch_privacy)

ENG01 plans a Worker that runs these checks in the browser, so that nothing is sent before it has been checked. That Worker has not been built. This
file says what a port has to reproduce. The Python code is the source of truth, and `tests/golden/js_vectors.json` is the parity test: a port is
done when it produces every vector in that file, byte for byte, plus the four example reports in `tests/golden/report_*.json`.

Nothing in this file is a measurement of a JavaScript implementation. Where it says that something differs between Python and ECMAScript, that comes
from reading the language rules, not from running a port (UNVERIFIED until a port exists).

## Shape of the Worker

- One function, `assess(request, corpus, context)`, as in Python; pure, no clock, no network, no storage. The Worker keeps no copy of a request, a
  text or a report after it has answered, and writes nothing to a log (the canary tests of this package are the model for a JavaScript one).
- Messages (a suggestion; ENG01 decides): `{type: "assess", id, request}` in, `{type: "report", id, report}` out; both plain JSON. An invalid request gives a report with
  `PRIV_BLOCKED` (it never throws a value that echoes the input). A key of the request that is not known is never repeated in the report.
- Static data loaded once at start: the word lists in `genoarch_privacy/data/*.json`, the label table (built from the repository's `index.json.gz` as
  `labels.py` does, with its source stamp), and the reference set (`genoarch-privacy-corpus/1`, injected by the caller).
- Randomness only for case ids, from `crypto.getRandomValues`; keyed hashes with WebCrypto HMAC-SHA-256.

## Strings and offsets

- Spans are offsets in Unicode code points. A JavaScript string is indexed in UTF-16 code units, so a port either iterates by code point
  (`Array.from(text)`) and reports code points, or reports UTF-16 offsets and converts at the boundary. The vectors give both (`start`, `end` and
  `start16`, `end16`); the report model of the Python package only holds code points, so convert before you build the report.
- Folding (`fold_text`) keeps the length in code points: each character becomes one character. Full-width ASCII (U+FF01 to U+FF5E) shifts down by
  0xFEE0; the dash set `U+2010 to U+2015, U+2212, U+FE58, U+FE63, U+FF0D` becomes `-`; the space set `U+00A0, U+1680, U+2000 to U+200A, U+202F,
  U+205F, U+3000` becomes a space; any other decimal digit (category Nd) becomes its ASCII digit. The last step needs the digit value of each Nd
  character: build a table of Nd block starts from the same Unicode version the Python build used (a risk when the versions differ; the vector
  `nbsp_and_fullwidth` covers full-width and a no-break space, and a test with Arabic-Indic digits is in `tests/test_detect_residual.py`).
- Tokens are runs of `[A-Za-z\u00C0-\u00D6\u00D8-\u00F6\u00F8-\u017F]` with at most one internal apostrophe part (`'` or U+2019). `base_form` lower-cases
  and removes a trailing `'s` or U+2019 `s` when the token is longer than three characters. Capitalisation tests use the first letter only
  (`is_capitalised`) or every letter (`is_all_caps`, at least two letters).

## Rules, dates and ages

- `rules_manifest.json` (golden) lists every pattern as the string Python compiles, with flags, group, check name and note. The patterns use explicit
  `[0-9]` and `[A-Za-z0-9_]` classes and look-behind of fixed length. Use the `u` flag (with `i` where the rule says `i`), and `d` (hasIndices) for a
  rule that names a group other than 0 (`R-PHONE-LABEL`, and the age rules that say `group` in `temporal_manifest.json`): the span is the group's span.
- Case-insensitive rules: Python's `re.IGNORECASE` on a str folds U+017F and U+212A to `s` and `k`; JavaScript does the same only with the `u` flag.
- Checks that follow a match are code, not regex: `trim_tail` (remove trailing sentence punctuation from a URL), `has_digit`, `digits_7_15`,
  `digits_8_15`, `not_unit_follower` (the unit list is in the manifest) and `ipv6_valid`.
- Dates and ages (`temporal_manifest.json`): numeric order is decided as day-first or month-first by which is possible; when both are possible and
  differ, the result is the year only. A two-digit year up to 30 is 20xx, 31 and above is 19xx. A date that does not exist is `UNRESOLVED` (review).
  Day offsets count days between calendar dates: use `Date.UTC` so that a daylight-saving change cannot move a day. Age bands are five years wide, and
  90 and above is one band.
- `risk_score(k)` is `round(1/k, 4)` with Python's `round`, which rounds the exact binary value half to even; `toFixed(4)` rounds half up, so k = 32 gives
  0.0312 in Python and 0.0313 in a naive port. The vectors hold the table for k = 0 to 130 and a few larger values.

## Detection pipeline

For one text, in this order (`detect.py`): record the positions of existing placeholders; mask them with a filler character; fold; cut into chunks of at
most 20,000 characters at a line break (else at the last space, else at the limit); on each chunk run the rule hits, date hits, age hits, family words,
dictionary hits, context hits (title, label, weak role word), eponym hits and gene hits, then the residual detector (it sees every hit's interval except
the family words'); shift the offsets by the chunk start; cut each hit around the placeholders it overlaps (a hit never swallows a placeholder and never
escapes through one); resolve.

- A placeholder is exactly what redaction writes, and nothing wider (`PLACEHOLDER_PATTERN` in `constants.py`): a class name, an underscore and 1 to 6
  digits, and for a date one of `: day -?[0-9]{1,7}`, `: [0-9]{1,4}` or `: no year`. Anything else in brackets is scanned like any other text.
- Order of the hits as appended matters only for ties; the sort is stable, so append in the order above.
- `resolve`: sort by strength descending (tier of the rule prefix, then class priority, then length, then earlier start); an accepted hit that
  contains the new one drops it; a partial overlap becomes the union, labelled `M-MERGED` with the class of the longest non-keep member; the result is
  sorted by start. Tier and class priority tables are in `detect.py` and `hits.py`.
- Redaction (`redact.py`) numbers placeholders per class in order of first appearance across the texts of the request, with a normalised key (lower
  case, one space, no possessive; digits only for a phone number and the lower-case text for an address; letters and digits only for an ID; the parsed value for a date).
- The language gate (`language_problem`) is part of the contract: a text that is not English by tag, script, function-word ratio or noise ratio is
  not scanned and is left out of the output, with a notice.

## Report, hashes and fields

- Verdict order, abstention messages and `resolves_with` lists are in `assess.py` and `messages.py`; copy the strings. The model validators PR-01 to
  PR-06 and RP-01 to RP-10 (`models.py`) are what the JSON Schemas in `schemas/` cannot say; re-implement them and run them on every report before it
  is returned.
- `resources` holds hashes of the rules, the dictionaries, the label table and the corpus. They are SHA-256 of the canonical JSON of
  `genoarch_schema.canonical` (sorted keys by UTF-16 order, no whitespace, floats by the ECMAScript rule): a port needs that same function. The
  keyed hash is `hmac-sha256:` plus the HMAC of the canonical JSON of `{purpose, value}`; the vectors hold five objects with their hashes under a
  throwaway key (hex in the file; it is not a secret).
- Field policy (`fields.py`): rows come in a fixed order; a key that is not on the allow-list is written as `<unlisted_field_n>` (numbered in sorted key
  order), never as it was written; values pass by shape (`SAFE_CODE`, sex codes, taxon ids, gene symbols, variant strings, the year of a date).
- A case id is `case_` plus 16 characters of `[0-9a-z]` with a letter at positions 3, 7, 11 and 15 (counting from 0); draw again (up to eight times)
  when the id would look like an identifier by the rule of `genoarch_schema.case.identifier_shape`.

## What to run to say that a port is done

1. Every vector of `js_vectors.json` (spans in both offset kinds, rule ids, replacements, redacted text, gate result, score table, hashes).
2. The four example requests of `tests/fixtures/examples/` against `tests/golden/report_*.json` (a port that builds the same label table; the goldens use
   the synthetic one).
3. A canary test of its own: strings planted in a request must not appear in the report, in `resources`, in a log line, in storage or in any cache.
4. A property test that redacting its own output changes nothing, and that every offset slices the text it was found in.

Not covered by anything here: the user interface that shows the report, the way the Worker is loaded or updated, and speed. None of those has been measured.
