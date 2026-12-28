# genoarch_dossier_blocks_ext

Research use only. This package holds the leftover tasks of the translation sub-block (SB12, blocks 15b to 15g). It builds on `genoarch_translation`
(IMP41) by import and never copies it. Every output is a draft for a person to read. Nothing is sent, no live service is called, and no step here
gives advice about a person's care.

Created 2026-12-25 by IMP72 (R13-23). Status: edited, unverified (author-run tests only; no second-agent check).

## Run the worked example

All inputs are synthetic and every example file starts with the line `SYNTHETIC, not a real person`. From the repository root:

```
PYTHONPATH=packages/genoarch_dossier_blocks_ext:packages/genoarch_translation:packages/genoarch_connectors:packages/genoarch_resources:packages/genoarch_prov:packages/genoarch_schema python -m genoarch_dossier_blocks_ext --out OUT_DIR
```

The command writes six files that match `examples/golden` byte for byte: the acceptance self-check, one JSON report and four draft worksheets
(for a trial methodologist, a registry partner and a qualified reviewer, plus a reader-study stimulus list). The package is not installed by this
command, so the path list above is needed (review finding VER14 F19 for the sibling package asked for the same note).

### Walk-through of the example

The inputs are the files in `examples/data` (invented ids only: a ClinicalTrials.gov-shaped snapshot of five studies, directory sources, a regulatory
table with its criteria, a patent-source response, a Grants.gov-shaped response and a lint corpus) and `examples/ext_example_input.synthetic.json`
(lexicon, person labels, gold items, aggregate counts, a link-out file with defects, terms records and resource records). One run writes:

1. `acceptance_checks.txt`: one PASS or FAIL line per machine-checkable gate of AT-15B to AT-15F and two of AT-15G, ending in `SUMMARY: 42 PASS, 0 FAIL`.
2. `ext_report.synthetic.json`: one section per task area, all under the recommended defaults (`acceptance`, `at15b`, `cards`, `classification`, `defaults`,
   `directory`, `grants`, `lint_gate`, `outcomes_block`, `outcomes_run`, `patents`, `programmes`, `resources`, `scope`). It shows, for example, that the lint
   gate stays open because the corpus author is not independent, that no outcome class is applied, that 15c moves to release 2, that no patent source has a
   terms record and that probe records are excluded.
3. Four tab-separated draft worksheets, each starting with the SYNTHETIC line, for the people who do the human halves of the tests: a trial methodologist
   (a 20-row sample), a registry partner, a qualified reviewer (criteria in the reviewer's own words) and a reader-study stimulus list. Nothing is sent.

## Tasks of the pool (SB12 leftovers)

| Task | Module | What is built | State |
|---|---|---|---|
| SB12-03 | `lint_gate` | extension rules over the stand-in lint, injectable shared module, corpus gate (recall 0.90, at most 5% false refusals, 40 neutral texts) | PARTIAL: the gate stays OPEN until a second author writes the corpus; decision OD-136 DEFAULT_ASSUMED (option A) |
| SB12-04 | `cards` | the 23 text cards of SB12 section 5, gates C23 and C24, credit line, reading-grade report | PARTIAL: the stage heuristic for the grade bound was not read |
| SB12-05 | `outcomes_client` | study client on replay fixtures, 0.5 s spacing, back-off, FAILED run without a partial list, credit data | PARTIAL: no live call; field names UNVERIFIED; L02A-45 DEFAULT_ASSUMED |
| SB12-08 | `classify` | no class by default, person labels, lexicon rule only after an accepted second-author gold set | PARTIAL: SB12-D8 DEFAULT_ASSUMED (`none_link_out`); the spec names no agreement threshold |
| SB12-09 | `at15b` | reconciliation with aggregate counts, 20-row sample, draft worksheet | PARTIAL: the methodologist's comparison is owner work |
| SB12-10 | `directory` | directory report, double-listed names | PARTIAL: no Orphadata file reader (name, location, rhythm UNVERIFIED) |
| SB12-11 | `directory` | link-out file checks (terms date, https, no contact keys), terms ledger from the file | PARTIAL: a person must read each registry's terms |
| SB12-12 | `directory` | SB12-D3 option handling, partner worksheet | PARTIAL: SB12-D3 DEFAULT_ASSUMED (no partner named, 15c moves to R2) |
| SB12-16 | `programmes_ext` | criteria gaps, reviewer worksheet, criteria file checks | PARTIAL: SB12-D7 DEFAULT_ASSUMED; a reviewer reads the official pages |
| SB12-17 | `programmes_ext` | the three SB12-D7 options, reader-study stimulus list | PARTIAL: the study needs an ethics review first |
| SB12-18 | `patents_ext` | block gated by a person-entered terms ledger, rights statement, the three SB12-D4 options | PARTIAL: SB12-D4 DEFAULT_ASSUMED (`later`); no source terms read |
| SB12-19 | `grants_client` | search client on replay fixtures, two queries, skip and failure paths | PARTIAL: SB12-D10 DEFAULT_ASSUMED (`later`); wrapper key UNVERIFIED; RePORTER not built |
| SB12-23 | `resources_ext` | fixture readers for three databases, probe records kept out by default, share-alike taint | PARTIAL: SB12-D9 DEFAULT_ASSUMED; sources are fixtures only |

Tasks 14, 20, 21 and 22 are built in `genoarch_translation` (BUILT_IN_R12) and are not rebuilt here.

## Defaults

One `DefaultSettings` object holds every recommended default (`defaults.py`). Output carries a `DEFAULT_ASSUMED` label with the decision id while the
value equals the recommended one, and an `OWNER_SETTING` label otherwise. Sources whose terms nobody has read carry a `DEFAULT_ASSUMED` licence label
(`L02A-45`, `LICENCE:grants.gov`, `LICENCE:patent_sources`, `LICENCE:cellosaurus_impc`, `LICENCE:hpscreg`, `LICENCE:probes_portal`,
`LICENCE:orphadata_expert_centres`) and stay UNVERIFIED. Each default has a test showing that another value changes the output.

## What it does not do

- It makes no live call. Clients run against replay fixtures only; a network call needs a person to inject a transport and to set an environment flag.
- It reads no terms page. A source counts as read only when a person enters a record with a date.
- It holds no contact, person or eligibility field, ranks nothing, and states no class for an outcome measure unless a person or an accepted gold set did.
- It does not replace the human halves of the acceptance tests (second-author corpus, methodologist, registry partner, reviewer, ethics review).

## Integration shims and spec conflicts

- `resources_ext.ProbeRecord` is an integration shim: the closed resource-database list of SB12 section 2 has no value for the Chemical Probes Portal that
  sections 3 and 4.7 name (conflict). Probes stay excluded by default (SB12-D9).
- `terms.TermsLedger` is a local shape for person-entered terms readings until a shared one exists.
- `lint_gate.LintGate` composes the stand-in lint with extension rules; the shared forbidden-content module (V04 SG-1) does not exist yet and is accepted by the constructor.
- The review VER14 findings F17, F14, F18, F01 and F02 on the sibling packages are not applied here; see `docs/impl/IMP72/PATCH_NOTES.md`.

## Checks

```
PYTHONPATH=... python -m pytest -q -p no:cacheprovider packages/genoarch_dossier_blocks_ext
```

The suite refuses sockets, needs no environment variable, scans the package text for forbidden wording and absolute paths, and compares the golden files byte for byte.
Three test files hold the cross-cutting gates: `test_ext_scope_guard.py` (the wording scan over every string literal of the code, every README line, every
card, golden file and example input; the only exceptions are quoted registry titles and the lint corpus's seeded detector inputs, each named in the test),
`test_ext_hygiene.py` (synthetic notices on every example, no workspace path, email address, proxy host or token, no network module added at import in a
fresh interpreter, no default transport) and `test_ext_example_golden.py` (the golden files in process and through the README command under two hash seeds,
and the 42 acceptance checks). The sibling `genoarch_connectors` imports `urllib.request` and `http.client` for its own live transport (refused unless
`GENOARCH_ALLOW_NETWORK=1`); the import test therefore takes the sibling packages as its baseline.
