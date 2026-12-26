# genoarch_landscape_ext: Step 21 leftovers (IMP73, task pool R13-24), research use only

Built 2026-12-25 for Genoarch step S21 (indication and unmet-need landscape), from the spec `S21 - Indication and unmet-need landscape.md` and the R12 package
`genoarch_landscape` (IMP46), which it imports and never copies. Version 0.1.0. It adds what the R12 package left open: ingest of Orphadata releases and of an
FDA designation export, treatable-seed checks, a hard stop with acknowledgement, a gene-level ClinVar list through `genoarch_connectors`, edges from S05 and
S09, and a query audit with a stricter wording lint. It does **not** recommend a therapy, estimate a benefit, diagnose, give a dose or design a compound. Every
disease, gene, count, file and identifier in this package is invented (SYNTHETIC); no real Orphadata, FDA, treatable-seed or ClinVar content was read.

Several tasks carry a spec flag OWNER or LICENCE. They are built under the spec's recommended default, and every output, row and report line that depends on
such a choice carries the label `DEFAULT_ASSUMED` with the decision id (see "Decisions built under a default"). Nothing here is an owner decision.

## Worked example

Input, raw files and golden outputs are in `examples/`. Every text file starts with the line `SYNTHETIC, not a real person`; the JSON files carry the field
`synthetic_notice`. From the repository root:

```
export PYTHONPATH=packages/genoarch_schema:packages/genoarch_prov:packages/genoarch_dag:packages/genoarch_connectors:packages/genoarch_landscape:packages/genoarch_resources:packages/genoarch_dossier:packages/genoarch_landscape_ext
python3 -m genoarch_landscape_ext summary --input packages/genoarch_landscape_ext/examples/input.synthetic.json
python3 -m genoarch_landscape_ext report  --input packages/genoarch_landscape_ext/examples/input.synthetic.json
```

`summary` prints `examples/golden/summary.golden.txt` and `report` prints `examples/golden/report.golden.json` (tests compare both byte for byte, twice, and
the output does not depend on the clock, the environment or the network). The walk-through:

1. The input names two Orphadata release files, one designation export, two keyings of the treatable seed and one held-out list (all raw files in
   `examples/raw/`), the as-of and retrieval dates, and the settings (all at their recommended defaults).
2. Both releases pass the format contract test; the December release is used (22 days old on the retrieval date); the diff to the July release is listed.
3. The designation export is hashed (SHA-256 of its exact bytes) and its texts are matched to identifiers by exact synonym; the review queue is empty.
4. The seed is parsed, the second keying agrees, and the overlap with the held-out list is reported as a rate, not judged.
5. The R12 engine runs node 1 and node 2 over these sources. The three landscape lines and the three population lines equal those of the R12 worked example
   (test); only the snapshot digest and the Orphadata `asof_support` differ, and both differences are explained in a test.
6. ClinVar gene lists come through a replay transport: two requests per gene, only the gene symbol leaves, and the request audit finds nothing.
7. The stop gate runs on the node-1 outputs. In the default soft mode the abstained candidate C shows a banner and Step 9 may still run; with `--stop-mode hard`
   Step 9 waits for that candidate until a matching acknowledgement exists.

Regenerate the example files with `python3 -m genoarch_landscape_ext.synthetic --out DIR` (byte-identical to `examples/`, tested).

## Task status (pool R13-24, spec section 10)

| Task | Status | Module | Note |
| --- | --- | --- | --- |
| B1 edges and models | PARTIAL | `upstream` | S09 nested names to the flat S21 block (IFC03-A08, TH29); S05 hypotheses to candidates with a caller-supplied symbol-to-Ensembl table (TH04, option a). NOT built: the S08 edge (no S08 output names a candidate list; `candidate_from_ranked` is the shim), the `optional` flag of `StageSpec` (PATCH_NOTES). D-S21-1: DEFAULT_ASSUMED (two nodes), no setting because the adapters do not depend on the placement; labelled in the report and the summary (`applied_labels`, VER23-006) |
| B2 Orphadata ingest | PARTIAL | `orphadata`, `files` | parser, format contract test, release pin, diff of two releases, fall back to the older release with its age. Element names are a stand-in (UNVERIFIED); the real December 2026 format and the AI-use statement are unread (LICENCE) |
| B4 designation export | PARTIAL | `oopd` | parser on a stand-in layout, hash, drift refusal, review queue as TSV, applier of a reviewer's decisions, acquisition modes (D-S21-4 DEFAULT_ASSUMED). Real columns, date fields and terms unread (LICENCE) |
| B6 treatable seed | PARTIAL | `seed` | keyed-table parser, second-person check, held-out comparison, completeness against 116, leakage guard date, policy (D-S21-5 DEFAULT_ASSUMED). Tables 2 and 3 not read (LICENCE, UNVERIFIED) |
| B7 triage 21a | BUILT_IN_R12 | `genoarch_landscape.triage` | dropped; D-S21-3 (no class C source, `drugcentral=false`) was built there without a label; it is now labelled here in the report and the summary (`applied_labels`, VER23-006) |
| B8 strata engine | BUILT_IN_R12 | `genoarch_landscape.maturity` | dropped; D-S21-6 thresholds (5 hits, factor 5) are the spec's own picks, DEFAULT_ASSUMED (OD-089), built there without a label; now labelled here in the report and the summary (`applied_labels`, VER23-006) |
| B9 stop rule | PARTIAL | `stopgate` | hard stop with acknowledgement and context text (D-S21-2 DEFAULT_ASSUMED); the soft stop and the runner guard are R12. The A10 runner change is a proposed diff only |
| B10 node 2 | PARTIAL | `clinvar` | gene-level fetch through `genoarch_connectors`, local join for several variants, cut-offs from settings (D-S21-7 DEFAULT_ASSUMED). ClinVar field names and spellings UNVERIFIED; replay only |
| B13 wording and audit | PARTIAL | `audit` | request audit, stricter lint after Unicode normalisation, label guard, scan of emitted words. Templates, banner and statements are R12; A9 review pending |

## Decisions built under a default (DEFAULT_ASSUMED)

Each choice sits in `defaults.Settings`; a value other than the default is validated and labelled `OVERRIDDEN`, and one test per decision shows that it changes
the output.

| Decision | Register | Setting | Default (recommended) | Another value changes |
| --- | --- | --- | --- | --- |
| D-S21-2 stop rule | OD-086 | `stop_mode` | `soft` (banner, Step 9 runs) | `hard` blocks Step 9 until acknowledged |
| D-S21-4 designation data | OD-087 | `oopd_acquisition` | `manual_export` | `scripted_after_terms_read` gives NOT_ASSESSED_LICENCE; no scripted fetch exists |
| D-S21-5 treatable seed | OD-088 | `seed_policy` | `static_dated_table` | `drop_seed` removes the route; `maintained_feed` is refused |
| D-S21-7 "few" cut-offs | OD-089 | `individualized_max`, `cluster_max` | 2 and 9 | other cut-offs move the frame label |
| echo of a free-text label | none registered (VER16-05, VER16-06) | `safe_label` | use the identifier when the label trips the lint | open question for the owner |

Three more decisions are applied inside the R12 package `genoarch_landscape` with its own constants, so they are not `Settings` fields (the engine would not read
one). Each has one named constant for the recommended value in `defaults`, and `applied_labels()` reads what the R12 package holds now: the label is
`DEFAULT_ASSUMED` while the two agree and `OVERRIDDEN` when they do not. The report prints the records as `decisions_applied_in_r12` and the summary prints one
`decision` line each (finding VER23-006). Which register row decides D-S21-1 (OD-044 or OD-050) is UNVERIFIED.

| Decision | Register | Constant | Recommended | Where applied | Another value changes |
| --- | --- | --- | --- | --- | --- |
| D-S21-1 two-node placement | OD-044;OD-050 | `RECOMMENDED_NODES` | two nodes: `addressable_population`, `indication_landscape` | `registry.build_registry` | the node names the registry lists |
| D-S21-3 class C source | OD-017 | `RECOMMENDED_CLASS_C_SOURCE` | `False` (no DrugCentral route) | `LandscapeParams.drugcentral` | `True` requests the route, and a candidate with no other therapy row reads NOT_ASSESSED_LICENCE |
| D-S21-6 strata thresholds | OD-089 | `RECOMMENDED_STRATA_THRESHOLDS` | `pubs_min` 5, `discordance_ratio` 5 | `maturity.PUBS_MIN`, `epidemiology.DISCORDANCE_RATIO` | a disease with 3 hits moves from K0 to K1 at `pubs_min` 3 |

## Public API

| Name | What it does |
| --- | --- |
| `Settings`, `DECISIONS`, `DEFAULT_ASSUMED` | the settings object, the decision table, the label text |
| `parse_release`, `check_contract`, `select_release`, `diff_releases`, `release_pin` | Orphadata release ingest (B2) |
| `parse_export`, `review_queue`, `queue_tsv`, `apply_reviews`, `acquire`, `select_snapshot` | designation export snapshot (B4) |
| `parse_seed`, `second_person_check`, `held_out_comparison`, `completeness`, `to_replay_seed` | treatable seed checks (B6) |
| `gate_candidate`, `gate_run`, `Acknowledgement`, `blocked_disease_ids` | hard stop and acknowledgement (B9) |
| `fetch_gene_list`, `frame_for_target`, `ClinVarTransportSources`, `TargetFrame` | node 2 leftovers (B10) |
| `population_target_from_s09`, `candidates_from_s05`, `candidate_from_ranked`, `s09_flat_block` | edges into S21 (B1) |
| `QueryAuditTransport`, `audit_requests`, `lint_strict`, `safe_label`, `scan_emitted` | query audit and wording (B13) |
| `pipeline.run_pipeline`, `summary_lines`, `dump_report` | the worked example end to end |

Errors carry a closed code (`FormatError`, `ExportError`, `UpstreamShapeError`, `ExampleFileError`) and never repeat the offending text: it is third-party data.

## Integration shims

| Shim | Where | Assumed (UNVERIFIED) |
| --- | --- | --- |
| S08 candidate list | `upstream.candidate_from_ranked` | field names of spec section 2; no S08 output names a candidate list |
| Orphadata, designation export, seed layouts | `FormatContract`, `ExportContract`, `SEED_COLUMNS` | stand-in element and column names; one change point each when the real files are read |
| R12 shims (S05 list, S09 decision, handoff block, S15 snapshot id) | `genoarch_landscape` | unchanged; see its README |

## Spec conflicts and choices

| Where | One reading | Other reading | This package |
| --- | --- | --- | --- |
| S21 section 2 against S09 section 2 (VER16-22, TH29) | flat `mechanism_set`, `modalities_supported` | nested `mechanism.set`, `modalities.supported` | adapter reads the nested names and writes the flat ones |
| S21 section 6 against its example JSON | Orphadata `asof_support` approximate | `exact` in the example | approximate (pin); the difference to the R12 replay is tested |
| S21 section 3 against `FormatContract` | epidemiology, names and genes in several files | one stand-in file | one parser; the real split changes only the contract |
| S21 section 4.8 | counts per variant | no rule for several variants of one target | the label of the largest lower bound; `TargetFrame.to_plain()['counts']` (unit, lower-bound flag, two counts) takes the largest lower bound of each count the same way (UNVERIFIED reading; VER23-011) |
| R12 README against R12 code | names `triage_routes`, `assess_maturity` | code has `triage.triage`, `maturity.assess` | the code names are used |
| S21 B6, size of the treatable seed | the table is complete at the 116 rows the spec reports | a longer table is complete too | a table longer than 116 rows is reported as not complete: a pick that no document decides (UNVERIFIED), pinned by `test_116_rows_are_complete_and_115_and_117_are_not` |

## What this does not do

* No diagnosis, no ranking of diseases, no treatment recommendation, no dose, no eligibility, no compound design. A stratum or frame is not a probability.
* No network, no download, no scraping, no browser step, no account, no key, no model run. A live transport refuses unless `GENOARCH_ALLOW_NETWORK=1`.
* No real Orphadata, FDA, treatable-seed or ClinVar file was read; the real formats, columns, date fields and licence terms are UNVERIFIED.
* No S08 edge, no A10 runner change, no European designations (`NOT_ASSESSED_LICENCE`), no DrugCentral, no evaluation harness T1, T2 or T6 (B12 is not in this pool).
* The wording and the lint are stand-ins and wait for the A9 wording review; the lint is a phrase list, not a clinical-claim detector.

## Tests

`python3 -m pytest -q -p no:cacheprovider packages/genoarch_landscape_ext` runs 260 tests on Python 3.12 and 3.13 (under 20 seconds); every test refuses sockets, a
fresh interpreter runs the whole example with connection attempts recorded (none), and a scan finds no scope word, address, key, proxy host or workspace path in
the files. Lint: ruff 0.17.8 and 0.4.0 clean (line length 160; rules E, F, W, I).
