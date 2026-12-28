# IMP103 PATCH_NOTES (R15-03, genoarch_gov and genoarch_privacy, pin tests)

Everything on this branch is a test or a note. No source file, README, golden file or shared file is changed.

## 1. Shared-file lines

None. No line is proposed for a README, the tracker or any shared file.

## 2. Item 8 (VER26-002) changes that another branch may also touch

Two existing test files of genoarch_gov changed so that a wrong spec folder skips with one sentence instead of failing at setup:
`packages/genoarch_gov/tests/test_differential.py` and `packages/genoarch_gov/tests/test_golden.py`.
If another branch edits the same two files (INT12A or a later fix), keep both edits: the sentence names the SF1_examples folder.
genoarch_privacy has no test that reads GENOARCH_SPEC_DIR (Python scan of its tests), so nothing changed there.
Its one store-gated test reads GENOARCH_PHENOPACKET_STORE_DIR and was left as it is.

## 3. U277 proposal text (digest unit from the IMP56 notes, section 3; proposed text only)

INT12A_DONE exists and neither of its tables (applied, skipped) names U277, so the unit is taken here as text and no source changes.

`genoarch_privacy.detect.split_chunks` cuts a long text at a line break, else at the last space before the limit, else at the limit; the chunks do not overlap.
The unit proposes that consecutive chunks overlap by at least the longest span a pattern rule can match, and that a hit lying wholly inside the overlap of the earlier chunk is dropped.
The number of overlap characters is for the maintainers to set.
Found here: existing tests pin the non-overlapping shape (`packages/genoarch_privacy/tests/test_detect_residual.py`: chunk lengths `[120, 120, 120, 120, 20]` and `[400, 400, 200]`, and the chunks joined equal the text).
A change of the chunker therefore has to rewrite those pins in the same commit; the offset test (`text[o:o + len(c)] == c`) would still hold.
Whether a hit is lost today is UNVERIFIED here; the unit says assess refuses such text first through its language and noise check, and I did not measure it again.

## 4. U278 proposal text (digest unit from the IMP56 notes, section 4; proposed text only)

Same INT12A finding as above: U278 is in neither table.

The record-number pattern in `packages/genoarch_privacy/genoarch_privacy/rules.py` (label list, then a token) carries `check="has_digit"`; `_has_digit` accepts the token only if it holds a digit.
A letters-only token after a label is therefore left unread. Whether letters-only record numbers exist in real deployments is UNVERIFIED (the unit says so too).
If they do, the unit proposes a branch that reads the token from its context alone (a label such as MRN directly before it). The choice is for the maintainers; no test pins the letters-only case today.

## 5. Possibly dead constants (no source change; the owner or the maintainers decide whether to wire or remove them)

Each name occurs only at its definition in every Python file under packages/ (Python scan, this branch):

- LEVELS (PIN15-privacy-024), defined at scoring.py:23; the same name LEVELS in genoarch_mito_validity and genoarch_safety_ext is a separate definition
- DATE_POLICY_CHOICES (PIN15-privacy-028), defined at constants.py:21
- SPAN_ACTIONS (PIN15-privacy-035), defined at constants.py:62
- TEXT_PAYLOADS (PIN15-privacy-036), defined at constants.py:65
- PURPOSE_CONTEXT (PIN15-privacy-053), defined at keys.py:21

## 6. For the integration agent

The five new privacy test files and the one new gov test file each add two hygiene-scan tests (the hygiene test of each package is parametrised over its files), so the package totals grow by those two per file as well as by the new tests.
