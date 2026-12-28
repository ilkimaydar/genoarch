# genoarch_safety_ext

Step 14 leftovers (task pool R13-21, output IMP70). Research use only: this package returns flags and typed gaps from replayed source answers, never a verdict.
It is built around `genoarch_safety` (IMP45) by import and changes nothing in it.

The tasks that R12 skipped because they wait on an owner decision (flag OWNER) or on a licence reading (flag LICENCE) are built here under the
default that the spec names. Every output, row and table that rests on such a default carries its decision id and the label `DEFAULT_ASSUMED`; the choice sits
in one frozen object, `Settings`, and a test per field shows that another value changes the output. A source whose terms are unread is read from
SYNTHETIC fixtures only and stays UNVERIFIED. Nothing here opens a connection, accepts terms, records a sign-off, or sends, files or publishes anything:
every output is a local draft.

## Task table

Spec: S14 (Safety and liability screen), section 10. "R12 state" is the line of the IMP45 report; "Status" is what this package adds.

| Task | Status | R12 state (IMP45) | What this package adds | Decision |
|---|---|---|---|---|
| B2 | BUILT | BUILT_IN_R12 (engine table in `genoarch_safety`) | A second, independently typed kind and direction table with a digest, invariants, a row-by-row comparison with the engine, and a sign-off record that binds to the digest | `S14:O1` DEFAULT_ASSUMED |
| B4 | PARTIAL | PARTIAL_IN_R12 | The read policy only: request limits, a quota plan, the as-of window text, and the raw-search second read of a label. No live client | `S14:O2` DEFAULT_ASSUMED |
| B5 | PARTIAL | PARTIAL_IN_R12 | A reader for the official table layout on a column map; fixtures only. Real column names and the licence line are UNVERIFIED | `IFC04:TH09` DEFAULT_ASSUMED |
| B6 | PARTIAL | PARTIAL_IN_R12 | A locus-context list for rows that make no flag, and an organ-table type; no organ table ships because S14 gives none | `IFC04:TH09` DEFAULT_ASSUMED |
| B7 | PARTIAL | BUILT_IN_R12 (dropped) | Only the label of the vital-organ panel under its decision; the exposure flags stay in `genoarch_safety` | `S14:O1` DEFAULT_ASSUMED |
| B10 | PARTIAL | PARTIAL_IN_R12 | A stop-reason ledger that lists the trials no rule placed, and a deterministic review sample. No reviewed sample exists | `IFC04:TH09` DEFAULT_ASSUMED |
| B12 | PARTIAL | PARTIAL_IN_R12 | A label-history reader on replay fixtures, the dated `label_change` flag, and the as-of completeness field. No SrLC reader | `IFC04:TH07` DEFAULT_ASSUMED, `IFC04:TH09` DEFAULT_ASSUMED |
| B13 | PARTIAL | BUILT_IN_R12 (dropped) | A wider wording guard on top of the base one, applied to every block this package emits | `S14:O3` DEFAULT_ASSUMED |
| B14 | PARTIAL | PARTIAL_IN_R12 | Licence wiring from the register with three authorities, relabelling, a gate with typed gaps, and a taint check that stops a run | `IFC04:TH08` DEFAULT_ASSUMED, `IFC04:TH09` DEFAULT_ASSUMED, `S14:D1` DEFAULT_ASSUMED |

Not built, and why: B15 (a golden set of 20 drugs and 20 targets needs a pharmacology reviewer and real frozen sources), B16 (replay harness and baselines need
frozen real sources), B17 (the graph-edge shape is not given), and every live client (no network, no key, no account in this wave).

## Assumed defaults

One row per open decision. The label stays `DEFAULT_ASSUMED` while the default stands and becomes `SET_BY_CALLER` when a setting was changed.

| Decision | Label | Assumed value | Where the choice sits | Tasks |
|---|---|---|---|---|
| `IFC04:TH07` | DEFAULT_ASSUMED | The full, partial or not_reproducible value travels in a separate completeness field beside the case date | `case_asof_fields` | B12 |
| `IFC04:TH08` | DEFAULT_ASSUMED | A source of unresolved licence class is not read (it fails closed) | `Settings.unresolved_class` | B14 |
| `IFC04:TH09` | DEFAULT_ASSUMED | Where S14 and the register disagree, the register wins; no register row means not read | `Settings.licence_authority` | B5, B6, B10, B12, B14 |
| `S14:D1` | DEFAULT_ASSUMED | The share-alike panel is off | the `share_alike_panel` input parameter | B14 |
| `S14:O1` | DEFAULT_ASSUMED | Levels and directions as printed in S14 4, panel v1, no sign-off on record | `Settings.kind_table_signoff`, `Settings.vital_panel` | B2, B7 |
| `S14:O2` | DEFAULT_ASSUMED | No platform key, so the unkeyed daily cap applies | `Settings.openfda_platform_key` | B4 |
| `S14:O3` | DEFAULT_ASSUMED | The fixed templates of S14 5 stand as written | `Settings.wording_reviewed` | B13 |

This package records no decision for the owner. A sign-off is data that a person supplies (`SignOff`, a reviewer role, a date and the digest of the table it
covers); a table that changes afterwards makes it stale and the default applies again. The package cannot tell whether a review took place.

## Worked example

The input `examples/s14_ext_input.synthetic.json` holds four invented subjects: GENE_C and GENE_E (targets with a direction), SYNTHAMIDE (a compound), and
GENE_D (a target with an undetermined direction). Every identifier is invented; the replay fixtures under `examples/fixtures/` are SYNTHETIC, and so are
`examples/clingen_table.synthetic.tsv` and `examples/organ_table.synthetic.json`. The packages are not installed, so the command sets `PYTHONPATH` to the package directory
and its five sibling packages (the list that `conftest.py` sets for the tests). From the package directory (`packages/genoarch_safety_ext` of the repository), run:

```
PYTHONPATH=.:../genoarch_schema:../genoarch_connectors:../genoarch_resources:../genoarch_prov:../genoarch_safety python -m genoarch_safety_ext examples/s14_ext_input.synthetic.json --fixtures examples/fixtures --clingen-table examples/clingen_table.synthetic.tsv --organ-table examples/organ_table.synthetic.json
```

The installed `pydantic` package is the only other requirement. A test runs this command line as written and compares the whole output with the golden file.

The first lines of the output (the full text is `examples/golden/ext_default.golden.txt`):

```text
SYNTHETIC, not a real person

genoarch_safety_ext 0.1.0: research use only. Flags, not a verdict. Every output here is a local draft; nothing is sent or filed.

Assumed defaults (DEFAULT_ASSUMED while the default stands, SET_BY_CALLER when a setting was changed):
  IFC04:TH07 [DEFAULT_ASSUMED] Name and type of the as-of fields: The full, partial or not_reproducible value of S14 travels in a separate completeness field beside the case date.
```

What to read in it, in this order:

1. The assumed defaults come first, each with its decision id and label.
2. The licence wiring comes next. Under the default (the register wins) three sources are not read because of the register, and each coverage row says
   why: the ClinGen table and FinnGen have an unresolved class there, and DailyMed has no row. The ChEMBL rows stay off under `S14:D1` (share-alike
   panel off). A gap is not a finding.
3. Each subject then shows the Step 15 text of `genoarch_safety` (notice, headline, coverage first, flags in level order) and the extension blocks:
   the as-of fields, the locus context, the trial ledger, the review sample, and the label-history state.
4. GENE_D has no flag. Its headline says that this does not show safety, and the coverage list shows which sources were not assessed.

Add `--licence-authority spec` to let the class of S14 3 stand instead; then the table, the second catalogue and the label history are read, the
`IFC04:TH09` row changes to `SET_BY_CALLER`, and `examples/golden/ext_spec_classes.golden.txt` is the output. The two `.json` goldens hold the same runs
as data. To rewrite a golden after a deliberate change, redirect the command above into the file; a test compares the bytes.

## Public API

| Group | Names |
|---|---|
| Settings and decisions | `Settings`, `DEFAULTS`, `SignOff`, `Decision`, `DECISIONS`, `ASSUMED_LABEL`, `SET_LABEL`, `assumption_rows` |
| Kind table and panel (B2, B7) | `REVIEWED_KIND_TABLE`, `KindRow`, `table_digest`, `invariants`, `compare_with_engine`, `review_state`, `panel_label` |
| Licence wiring (B14) | `build_wiring`, `WiringRow`, `LicenceWiredReader`, `relabel`, `taint_violations`, `WiringError` |
| openFDA read policy (B4) | `LIMITS`, `OpenFdaLimits`, `QuotaPlan`, `plan_quota`, `make_quota`, `window_query`, `RawSearchReader` |
| ClinGen table (B5) | `parse_table`, `ClinGenTable`, `ClinGenRecord`, `ColumnMap`, `ClinGenTableReader`, `TableError`, `shown_not_flagged` |
| PheWAS context (B6) | `locus_context`, `OrganTable`, `OrganTableReader` |
| Trial ledger (B10) | `stop_reason_ledger`, `StopLedger`, `review_sample`, `summarise_review` |
| Label history (B12) | `DailyMedHistoryAdapter`, `HistoryReader`, `HistoryOutcome`, `LabelHistory`, `LabelVersion`, `apply_label_history`, `case_asof_fields` |
| Wording guard (B13) | `lint_ext`, `check_text`, `check_tree`, `safe_term_ext`, `WordingRefused` |
| Pipeline | `screen_ext`, `render_ext_text`, `ExtResult`, `ExtSubject` |
| Version | `__version__` |

`screen_ext(inp, reader, clock=..., register=..., settings=..., clingen_table=..., organ_table=..., transport=...)` wraps `genoarch_safety.screen` behind the
readers above and returns an `ExtResult`; `ExtResult.to_dict()` is plain JSON data and is byte-stable for a fixed clock.

## What this does not do

- It calls no service: no network, no download, no key and no account. Every source answer is a SYNTHETIC replay fixture in this package's own envelope.
- It gives no verdict about a person or a product, no advice and no amounts. A flag is a reason to look closer, not a prediction of harm.
- It never reads an absent record as safety: no flag means nothing was found in the sources listed under coverage, and every gap is typed.
- It computes no composite figure and no ordering of candidates, and no output field holds a value of that kind.
- It records no sign-off and no owner decision; a sign-off is data that a person supplies.
- It accepts no terms, reads no terms page and decides no licence class for the owner; the register is read and never changed.
- It sends, files, pushes and publishes nothing; every output is a local draft.
- It designs and changes no compound and makes no claim about what a compound does in a body.
- It keeps no older label text: a history dates versions only, so no heading of an older version is known.
- It has no SrLC reader, no live openFDA, DailyMed or ClinGen client, no PRR or ROR, no golden set (B15), no replay harness (B16) and no graph edges (B17).
- It edits no other package; a change that another package needs is a proposed diff in `docs/impl/IMP70/PATCH_NOTES.md`.

## UNVERIFIED

- The request parameters of the raw-search label read and the wire format of the as-of window (no live response was read).
- The column names and the header-date line of the official ClinGen table, and its licence line (absent).
- The hosts and terms of the GWAS Catalog and FinnGen; no organ table is given by S14, so none ships.
- The stop-reason keyword table (it is the one of `genoarch_safety`, its own pick); no reviewed sample exists.
- The response shape and terms of the DailyMed history endpoint; SrLC terms.
- The terms of ToxCast, AOP-Wiki, ClinPGx, DepMap and GTEx; the register decides until the owner does.
- The envelope and block field names of every fixture are this package's own.

## Integration shims

None. The inputs of S09 (direction) and S11 (compounds) are fields of each subject, as in `genoarch_safety`. The interface themes used are `IFC04:TH07`, `IFC04:TH08` and `IFC04:TH09`.

## Layout and tests

`genoarch_safety_ext/` holds the modules (one per task group), `tests/` the suite, `examples/` the SYNTHETIC input, tables, fixtures and goldens, and
`conftest.py` puts the sibling packages on the path and refuses every outgoing connection. From the repository root, one interpreter at a time:

```
python -m pytest -q -p no:cacheprovider packages/genoarch_safety_ext
```
