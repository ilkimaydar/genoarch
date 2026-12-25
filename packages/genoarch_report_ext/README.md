# genoarch_report_ext

Report and pedigree leftovers of the R12 wave (tasks of S16 and S17 that the Task selection rule excluded). Research use only: nothing here gives a diagnosis,
a treatment, a dose or a recommendation, and every output that rests on an owner decision carries the label `DEFAULT_ASSUMED` with the decision id.
Every example is synthetic and says so. No network, no clock, no random value: golden files are byte-stable.

## Tasks (spec and task id; hours are the specs' estimates)

| Task | Module | State | Owner decision (default assumed) |
|---|---|---|---|
| S16-06 BF to points, caps, as-of rulesets | `genoarch_pedigree` (R12) | BUILT_IN_R12, dropped; the D-S16-4 options are applied in S16-13 | D-S16-4 |
| S16-08 worker fallback | `s16_worker` | PARTIAL: route, job and attestation check built; the worker is an in-process stand-in | D-S16-6 browser first, D-S16-8 browser only, cap 12 |
| S16-13 hand-offs to S03, S04, S05 | `s16_links` | PARTIAL: S04 proposal and S05 rows built; S03 only as a parse check; the S05 `source` list does not admit S16 | D-S16-4 prefill with confirmation, D-S16-8 |
| S16-16 GA4GH Pedigree mapping | `s16_ga4gh` | PARTIAL: deferred by default; table-driven mapper, target names UNVERIFIED | D-S16-3 Family now |
| S17-1 shared core, pin boundary | `s17_core` | PARTIAL: notice check, `PinRef` adapter | D-S17-1 share |
| S17-3 status hand-off to S08 and S09 | `s17_status` | BUILT (the rule is `genoarch_report`'s) | D-S17-2 S17 composes, downgrade only |
| S17-5 fixed statements, lint, corpora, review | `s17_wording` | PARTIAL: outside-use gate and corpus runner; the lint is excluded by the brief | D-S17-4 internal only until reviewed |
| S17-10 Phenopacket fragment, opt-in gate | `s17_fragment` | PARTIAL: opt-in gate and local rebuild check; phenopacket-tools not run | D-SF4-3 no Diagnosis |
| S17-12 methods, references, checklists | `s17_methods` | PARTIAL: link-out skeletons only, item text UNVERIFIED | licence UNVERIFIED |
| S17-13 release packager, deposit guard | `s17_release` | PARTIAL: packager, local structure check and deposit guard; community validator not run | D-S17-6 crate 1.3, D-S17-7 synthetic or aggregate |

The choices sit in one object, `decisions.Settings`. A test per decision shows that another value changes the output; an option whose code is not built
(`clingen_integer_table`, `store_pseudonymous_pedigree`, `copy`, `s08_reevaluates`, `level2_diagnosis`) is refused with `OPTION_NOT_BUILT`, never approximated.

## Worked example

```
cd packages/genoarch_report_ext && python -m genoarch_report_ext   # reads examples/, prints the summary
```

The inputs are in `examples/` (each file carries `synthetic_notice`): the nine-person synthetic family of S16, a synthetic S17 report, release metadata and a
person's opt-in record. The summary is `examples/worked_output.json` (golden file, compared byte for byte by a test). It shows: the pedigree phase 1 result and the
route (`browser`); the S04 proposal (a `moderate` strength and 3.2 points of S16, 2 whole points for S04, human confirmation required); the S05 rows and the
unadmitted `source`; the GA4GH mapping deferred; the status hand-off (`candidate`, no number); the fragment released with an opt-in (digest); the six release files
with their digests and an empty problem list; the first methods lines; the checklist sizes.

## Integration shims

`s17_status.S08_CEILING` is a one-word table (`ANSWERED`): S08's other status words are not in the files read (UNVERIFIED), so the ceiling is then unknown and
the output says so. Every other stage is imported from its package: genoarch_pedigree, genoarch_annotate (S03), genoarch_evidence (S04), genoarch_reconcile (S05),
genoarch_report, genoarch_dossier, genoarch_schema, genoarch_prov.

## What this does not do

No live worker (the default transport refuses every job), no pedigree editor, no sign-off store, no HGVS service, no wording lint of its own, no phenopacket-tools or
RO-Crate validator run, no DOI, no publication: the package prepares files and the owner presses publish. No checklist is ever marked satisfied. A fragment never
carries a diagnosis, a disease or a solved status. Mitochondrial, imprinted and digenic models stay out (S16 section 4.7).

## Run the tests

`python -m pytest -q -p no:cacheprovider packages/genoarch_report_ext` from the repository root (Python 3.12 or 3.13, no network, about 25 seconds).
