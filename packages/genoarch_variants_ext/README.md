# genoarch_variants_ext

The ingestion leftovers of Step 2 (variant ingestion and QC), built on `genoarch_variants` by import: nothing from that package or the other siblings is copied.
Research use only; this release reads synthetic inputs only. Nothing here is a clinical tool or gives a diagnosis, a treatment or a dose.

Every output built under a choice that the owner has not made yet carries `DEFAULT_ASSUMED:<decision id>` (table below). Tasks that the owner
left out of the first build (R12) are built here under the spec's recommended default; the real sources they would read (UCSC chains, 1000 Genomes and GIAB
sites, vendor design files, licence-flagged registries) are not read: they stay UNVERIFIED and only synthetic stand-ins run.

## Tasks

| Task | What it is | Module | Status |
|---|---|---|---|
| SB1-01 | S02 amendments: `upstream` name, de novo mapping, `callable` handle | `amend` | PARTIAL: wrappers; `genoarch_variants` itself is not edited (diff in PATCH_NOTES) |
| SB1-06 | pipeline registry and matcher, links only | `registry` | BUILT on fixtures; no licence is read |
| SB1-07 | pointer handles, drop test | none | BUILT_IN_R12 (in `genoarch_variants`; not repeated) |
| SB1-09 | seven coverage parsers, thin ledger | `ingest`, `ledger` | BUILT (R1 slice; positional combination is SB1-13) |
| SB1-10 | gene-level lens, limitations, S19 feeds | `lens` | BUILT (gene level) |
| SB1-11 | pinned exon table, assessed intervals, published BED | `exon_pin` | BUILT (synthetic table only) |
| SB1-15 | consumer edits for S05, S17, S19, SB5 | `consumers` | PARTIAL: functions here; the consumers are not edited |
| T-04 | probe-panel builder, eps0, n_min, self-check | `panel` | PARTIAL: synthetic data only |
| T-07 | chain liftover, REF check, swap recovery, two rates | `liftover` | PARTIAL: synthetic chain only |
| T-13 | sealed export and import | `sealed` | PARTIAL: cipher is injected, none ships |
| T-15 | local companion | `companion` | PARTIAL: no container image, nothing is run |

## Worked example

`examples/inputs/` holds a synthetic case (text files start with `SYNTHETIC, not a real person`, JSON files carry `synthetic_notice`; `register.tsv` keeps the
register's fixed header line first). `examples/make_examples.py` rewrites the inputs and `examples/golden/worked_example.json` (the bytes never change).
Run it with the package folders on `PYTHONPATH` (the tests do that in `conftest.py`), from the repository root:

```python
from pathlib import Path

from genoarch_variants_ext import walkthrough

out = walkthrough.run(Path("packages/genoarch_variants_ext/examples/inputs"))
print(out["registry"]["short_read_grch38"][0])
print([(e["test_id"], e["gene"], e["kind"]) for e in out["coverage"]["next_evidence"]][:3])
print(out["lift"]["status"], out["lift"]["counts"]["failed"], out["lift"]["abstention"]["code"])
second = out["lift_without_gap_variant"]
print(second["status"], second["counts"]["lifted"], second["counts"]["swapped"], second["counts"]["held_out"])
print(out["panel"]["sites"], out["panel"]["size_bytes"]["GRCh38"], out["panel"]["self_check"]["within_limit"])
print(out["companion"]["wgs"]["route"], out["companion"]["wes"]["route"], out["sealed"]["status"])
```

```text
{'match_codes': ['PLATFORM_MATCH', 'BUILD_MATCH'], 'registry_id': 'SYN_PIPELINE_1'}
[('T01', 'SYN_GENE_B', 'prior_test_coverage_request'), ('T01', 'SYN_GENE_D', 'prior_test_coverage_request'), ('T02', 'SYN_GENE_D', 'prior_test_coverage_request')]
abstained 1 LIFT_FAILURE
lifted 3 1 1
{'CHM13': 90, 'GRCh37': 85, 'GRCh38': 82} 492 True
companion browser not run: no cipher supplied
```

Walk-through: the registry matches two open pipelines on platform and build and never ranks them. The coverage step pins the exon table by SHA-256, reads a
region file and coded statements, and turns missing evidence into requests (`prior_test_coverage_request`), never into a statement that a gene was fine.
Liftover of the five attempted variants abstains because one lies over a gap in the chain (1 of 5 is above the 2% limit); without it, three variants lift
and one is recovered by swapping REF and ALT; chrM is held out and listed. The panel builder keeps sites where the builds disagree on the REF base and the
self-check on synthetic files finds no wrong build. WGS is routed to the companion, WES to the browser. Sealing is not run because no cipher was supplied.

## Public API

| Name | What it does |
|---|---|
| `ingest(kind, payload, test_id=, build=)` | read one of the seven source kinds into a `SeenMap`; `summary()` is the shareable record |
| `validate_thin_ledger`, `to_prior_test`, `ledger_as_of`, `link_source` | the thin ledger (six S19 fields) and its link to a source |
| `gene_level_lenses`, `abstentions_from_feeds` | gene-level states, limitation texts, `COVERAGE_UNKNOWN` from the S19 feeds |
| `pin_exon_table`, `lens_from_named_counts`, `published_bed`, `exon_pin_resource_row` | pinned MANE-style exon table and exon-level lenses |
| `load_registry`, `recommend`, `attach_recommendations` | registry of open pipelines, matched on platform, build and entry point |
| `amend_report`, `CallableHandle`, `denovo_mapping`, `apply_denovo` | S02 amendments as wrappers |
| `next_evidence_from_lenses`, `s17_coverage_rows`, `s17_coverage_source`, `feeds_s02_from_ledger`, `s19_request_code` | consumer-side helpers |
| `build_panel_report`, `discriminating_sites`, `choose_eps0`, `hits_per_assay`, `simulate_valid_files` | probe-panel builder and its self-check |
| `parse_chains`, `lift_variants`, `lift_one`, `flip_gt`, `select_chain`, `lift_policy` | chain liftover |
| `seal`, `open_sealed`, `intersect_with_feed` | sealed bundle with an injected cipher |
| `route`, `check_isolation`, `docker_run_argv`, `run_job` | local companion |

## Choices waiting for the owner (all `DEFAULT_ASSUMED`)

| Id | Setting (`Assumptions`) | Default | Another value |
|---|---|---|---|
| D26 | `operator_profile`, `chain_licence_record` | `academic_nc`, no record | a UCSC chain lifts only with the profile and a record; otherwise liftover is off and GRCh37 passes through with a notice |
| D29 | `companion_assays` | WGS, GVCF | an empty tuple drops the companion route |
| D31 | `legal_review_record` | none | sealing refuses (SEALED_NOT_ENABLED) until a record is set |
| D166 | `ledger_home` | thin ledger in 2b | `s19`: this package raises no coverage abstention from the feeds |
| D167 | `missing_pipeline` | `scoped_cap` | `block` abstains; `ignore` adds no cap |
| D169 | `exon_table_builds` | GRCh38 | adds builds for which a table may be pinned |
| D170 | `registry_max_entries`, `registry_links_only` | 10, links only | a larger registry; non-link use is refused |
| D172 | `prior_report_input` | coded entry only | another code names that no parser is built |
| D173 | `design_bed_source` | user supplied | a vendor-registry file is accepted when set |
| D174 | `release_split` | 2a, 2b in R1; 2c in R2 | the label disappears |
| D175 | `transcript_basis` | MANE Select | adds the optional second MANE set |
| D25, D30 | `panel_source_denylist` | gnomAD | sources may feed a panel when removed |

## Integration shims and what is not here

`genoarch_variants` (run, fingerprint, intervals), `genoarch_schema` (`PriorTest`, feeds), `genoarch_report` (`CoverageRow`, `CoverageSource`) and
`genoarch_resources` (register, pins) are imported as they are. No shim package is needed. `genoarch_reconcile.NextEvidence` has no coverage kinds, so
`next_evidence_from_lenses` returns plain dictionaries (SB5-10 would add the kinds; see PATCH_NOTES).
Not here: positional combination of gene-level and exon-level evidence (SB1-13), a real MANE table, real chain files, real panel sites, an AES-GCM
implementation, a container image, any network call.

Known limits, each pinned by a test:

- `run_job` turns any runner error into the refusal `RUNNER_FAILED` with fixed text (VER20-20,
  `test_a_pipeline_error_of_any_kind_becomes_one_fixed_refusal_that_repeats_nothing`); the code name is this package's own and UNVERIFIED in the spec.
- `docker_run_argv` is a deny list: it refuses the network and privilege flags it names and an image whose name starts with a dash
  (`test_an_image_name_that_starts_with_a_dash_is_refused_because_docker_would_read_it_as_a_flag`), and it does NOT refuse other flags such as `-v`, `--cap-add` or `--pid`.
  An allow list of the flags the companion needs is the proposed fix (VER20-19) and is not built, because the list of flags is a design choice. Nothing in this package
  runs the argument list.
- `exon_pin` imports the sibling's gene-state rule, `genoarch_variants.coverage.gene_state`, and keeps no copy of it (VER20-21,
  `test_the_gene_state_rule_is_the_sibling_function_and_not_a_copy_of_it`). The name is public there since U566 (INT12A); the old private name `_gene_state` stays as an alias for one release.
- The build value `NOT_APPLICABLE` (array and RNA tests) is refused as `BUILD_UNKNOWN` (VER20-23,
  `test_the_build_value_not_applicable_is_refused_as_an_unknown_build`). Giving it a state of its own needs IFC01-S02BUILD decided.

## UNVERIFIED

The chain file layout (written from memory); the Docker flag spellings; the `denovo_permit` to `permits.denovo` mapping (IFC01-X_SB1); the word-to-kind mapping
of `Coverage` (IFC01-S02COV); the eps0 rule (upper bound at 97.5%, rounded up to the S02 grid); the notice and refusal wordings; `ENTRY_MATCH` and the QC row name
`denovo_read_support`; held-out chrM not counting as attempted. Each is also marked where it is used.

## Tests

`python -m pytest -q -p no:cacheprovider packages/genoarch_variants_ext` (Python 3.10 or later syntax; hypothesis tests are skipped when it is missing).
