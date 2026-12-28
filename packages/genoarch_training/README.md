# genoarch_training

Layer L11 of the Undiagnosed Disease Platform (spec SL11, "Documentation, training cases and accessibility"). Status: draft, version 0.1.0 (task IMP49).
Research use only. Not a clinical tool. It gives no diagnosis, treatment, dose or clinical classification, and no accuracy claim. Every case, record and output in this
package and in its examples is SYNTHETIC: invented or drawn from disease-level annotations, never from a person. Python 3.10 or newer. No network, no browser, no GPU.

It builds the offline, deterministic parts of SL11 (backlog numbers B1 to B18 are the spec's own, section 10):

* **Demo cases with expected outputs** (B2, B3, B7): a synthetic-case policy lint, a typed `DemoCase` record, a seeded generator for kind A cases, three shipped cases
  (`SYNTH-0001` is the spec's example; `SYNTH-0002` is a clear case; `SYNTH-0003` is an abstaining case) and a manifest that lists, for each case, its purpose,
  review status and the digest of each stage's expected output.
* **A runner** that checks a stage's output against a case's expected output and says plainly what matched (B11, acceptance test AT3, gate row DG02).
* **Documentation generated from a stage registry** (B8, B12, B15 script): a small registry model that mirrors the stage list, a sync check against `genoarch_dag`'s
  `StageRegistry`, and Markdown method cards, a known-limitations page, the "understanding results" page and the manual accessibility script. Markdown only: the package
  writes no HTML, and every value that comes from data is escaped.
* **The plain-language explanation store** (B9, B10 text part): written once (`data/abstention_catalogue.json`), checked for coverage, wording and consistency with the
  single abstention-code map of `genoarch_qa`, and rendered the same way for the product and for the docs. A confidence number gets a natural-frequency sentence
  generated from a reliability table.
* **Citation text for a run** (B13 text part): "Cite this run" built from a run record and its verified provenance events (`genoarch_prov`).
* **The documentation gate** (B16, offline rows): rows DG01 to DG15 as a `genoarch_qa` registry, and `run_docs_gate`, which the L10 release gate can call.

## Run it

From the repository root (the tests put the sibling packages on the path themselves; they refuse network access):

```
python -m pytest -q -p no:cacheprovider packages/genoarch_training
GENOARCH_SPEC_DIR=<path to plan/stages> python -m pytest -q -p no:cacheprovider packages/genoarch_training   # also compares with the spec's own example files
```

The command line (run it with the package directory and the sibling packages on `PYTHONPATH`; it reads files and prints, and only `cards` writes):

```
python -m genoarch_training lint FILE...                        # policy lint of demo-case files
python -m genoarch_training gallery [DIR]                       # the demo-case folder against its manifest
python -m genoarch_training check OUTPUTS.json [--dir DIR] [--strict]
python -m genoarch_training cards OUT_DIR [--registry FILE] [--draft]
python -m genoarch_training cite RECORD.json [--citations FILE] [--spec-hash HASH] [--case-id ID] [--synthetic]
```

Exit status: 0 when nothing failed, 1 when a check found a problem (a mismatch, an incomplete card, a lint finding), 2 for a file or usage error.

## Worked example (all inputs SYNTHETIC; the outputs below are the golden files in `examples/`)

**1. Check three stage outputs against the demo cases.** `examples/stage_outputs.synthetic.json` holds one output for each shipped case, keyed `<case id>.<stage>`:
`SYNTH-0001` equals its stored expectation, `SYNTH-0002` has two ids swapped and one value moved far, `SYNTH-0003` has one value moved inside the tolerance.

```
python -m genoarch_training check examples/stage_outputs.synthetic.json
```

Output (`examples/check_report.golden.txt`; the command exits with status 1 because of the mismatch):

```
PASS SYNTH-0001 phenotype_rank (digest identical)
MISMATCH SYNTH-0002 phenotype_rank (digest differs; 3 of 25 field rules fail)
  top5[0].id exact: value differs; expected "ORPHA:100", actual "OMIM:617425"
  top5[0].posterior abs_tol: outside the tolerance; expected 0.2688, actual 0.2788
  top5[1].id exact: value differs; expected "OMIM:617425", actual "ORPHA:100"
PASS_WITHIN_TOLERANCE SYNTH-0003 phenotype_rank (digest differs; all 25 field rules pass)
SUMMARY 1 pass, 1 pass within tolerance, 1 mismatch, 0 not run
```

PASS means the canonical-JSON digest is identical. PASS_WITHIN_TOLERANCE means the digest differs but every field rule passes (ids and ranks exactly, rounded numbers
within a tolerance). MISMATCH names each failing field with its rule, expected value and actual value. NOT_RUN means no output was supplied for that case and stage; it
is never a pass. The comparison is the one of `genoarch_qa` (SL10 section 4.1).

**2. Build method cards from a registry.** `examples/registry.synthetic.json` lists three invented stages with every card field filled.

```
python -m genoarch_training cards out --registry examples/registry.synthetic.json
```

This writes one `method_card_<stage>.md` per stage, `index.md` and `known_limitations.md`. The first lines of the card for `toy_rank` (the whole file is
`examples/method_card_toy_rank.golden.md`):

```
# Method card: `toy_rank`

Research use only. This page describes software for researchers; it gives no clinical advice.

SYNTHETIC example stage: invented for tests and the worked example, not a platform stage.

| Item | Value |
|---|---|
| Step | 1 |
| Tier | `t1_cpu` |
| Typical cost | 0 credits (invented) |
| Version | 1.0.0 |
```

With the shipped mirror of the platform's stage list, `cards` stops with `build failed` (gate row DG01), because nothing read for this package states the other card
fields; `--draft` writes the pages anyway and each empty field says UNVERIFIED.

**3. Cite a run.** `examples/run_record.synthetic.json` is a trimmed, invented run record (three pins, one of them refused); `examples/citations.synthetic.json` holds one
invented citation.

```
python -m genoarch_training cite examples/run_record.synthetic.json --citations examples/citations.synthetic.json \
    --spec-hash sha256:dddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddd --case-id SYNTH-0001 --synthetic
```

Output (`examples/cite_this_run.golden.txt`):

```
Cite this run. <PLATFORM> version <release tag>, <version DOI minted by Zenodo at release>.
Run run_synthetic0001, case SYNTH-0001, spec hash sha256:dddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddd, knowledge as of 2026-11-30.
Stages that produced an output: toy_rank, toy_report.
Resources used:
- synthetic_dated_archive, pinned synthetic-synthetic_dated_archive (release_tag). UNVERIFIED: no citation is on file for this resource UNVERIFIED: no attribution statement is on file for this resource
- synthetic_release_db, pinned synthetic-synthetic_release_db (release_tag). SYNTHETIC citation: Invented Authors. An invented database. No year, no journal. SYNTHETIC statement: this product uses an invented database. Terms: SYNTHETIC terms: attribution only
Not cited: synthetic_live_api_expired (the as-of mode was refused, so no output used this pin).
Research use only. Not for clinical use.
Results are ranked hypotheses for research, not clinical findings.
Synthetic case: not a person.
```

A pin whose as-of mode was refused is named under "Not cited". A resource with no citation on file says UNVERIFIED and is never filled in. The run record's case
reference, governance id and input hashes never appear.

## Register a stage's demo output

A stage package adds its own expected output to a demo case in three steps: write the output file into the demo-case folder, make its manifest entry, write the
manifest. The folder is a copy you own (the shipped one is read-only package data).

```python
import json
from pathlib import Path
from genoarch_training import FieldRuleSpec, check_outputs, expectation_from_output, load_manifest, verify_manifest, with_expectation, write_manifest

folder = Path("my_demo_cases")  # a copy of genoarch_training/demo_cases
output = {"case_id": "SYNTH-0001", "toy": {"score": 0.5}}  # your stage's output for that case; it must carry the case id
name = "demo_case_SYNTH-0001.expected_toy.json"
(folder / name).write_text(json.dumps(output, indent=2) + "\n", encoding="utf-8")
entry = expectation_from_output("SYNTH-0001", "toy_stage", "S99", output, name, [FieldRuleSpec(path="toy.score", rule="abs_tol", abs_tol=0.01)])
write_manifest(with_expectation(load_manifest(folder), "SYNTH-0001", entry), folder)
assert verify_manifest(folder) == []  # labels, lint, digests, no unlisted file
reports = check_outputs({"SYNTH-0001.toy_stage": output}, folder)
```

The stage name is the stage's name in the registry; `S99` is the spec id. Rules are `exact`, `abs_tol` or `rank_set` (SL10 section 4.1); the value is read from the
expected file, which stays the single source of truth. `replay_case(case_id, {stage: function})` runs each function on the stored case and checks it. Changing a stored
expected value later is a reviewed change (`genoarch_qa.apply_update`), never an edit of the file. `golden_manifest()` returns the same cases as a `genoarch_qa`
`GoldenManifest` (tier T1, synthetic, `regression_only`), so the L10 golden comparison can use them. `genoarch_training.step1` shows the hook for Step 1:
`project_step1` trims the repository engine's result to the stored shape (the test that replays the three cases through the engine needs `web/data/index.json.gz` and
`core/`, and skips without them).

## Public API (importable from `genoarch_training`)

| Name | What it is |
|---|---|
| `lint_envelope`, `LINT_RULES`, `Problem`, `load_policy`, `spec_hash_of` | the policy lint DC-01 to DC-13 of a demo-case file; findings name a rule and a path, never a value |
| `DemoCase`, `parse_demo_case`, `load_demo_case`, `DemoCaseError`, `democase_json_schema` | the typed record (kind A only), its parser and JSON Schema |
| `sample_case`, `build_envelope`, `IndexProfiles`, `load_index`, `check_overlap`, `jaccard`, `PolicyError` | the seeded generator and the near-duplicate check |
| `load_manifest`, `write_manifest`, `verify_manifest`, `golden_manifest`, `digest_of`, `expectation_from_output`, `with_expectation`, `new_case_entry` | the manifest |
| `check_outputs`, `replay_case`, `render_report`, `CheckReport` | the runner and its report |
| `load_catalogue`, `coverage_problems`, `sync_problems`, `wording_problems`, `map_problems`, `render_card`, `status_label`, `confidence_text`, `load_reliability` | the explanation store |
| `load_registry`, `StageEntry`, `check_complete`, `sync_with_dag`, `render_method_cards`, `render_limitations`, `render_understanding_results`, `render_manual_script` | the docs registry and the generated pages |
| `build_cite_block`, `CiteBlock`, `render_plain_text`, `render_markdown`, `CitationTable`, `CiteError` | citation text |
| `docs_gate_registry`, `DocsGateInputs`, `run_docs_gate`, `evaluate_docs_gate`, `gate_sync_problems` | the documentation gate |

## Integration shims

Where a neighbour has no module (or lacks a field) a small local stand-in, called an integration shim, is used and marked here. Nothing was copied from another package. The library imports
`genoarch_schema` (canonical JSON, `CaseSpec`), `genoarch_qa` (golden comparison, registry, evaluate, abstention map, wording checks) and `genoarch_prov` (`verify_events`);
the tests also use `genoarch_dag` (its worked example and `StageRegistry`). `genoarch_resources` was read (its `Resource` has no citation fields, hence the shim) but is not
imported, and no import of `genoarch_connectors`, `genoarch_interop`, `genoarch_phenotyping`, `genoarch_gov` or `genoarch_privacy` was needed in this layer.

| Shim | Why |
|---|---|
| `A10CaseSpecV1` (`democase.py`) | SL11 section 2 cites the `CaseSpec` of A10 section 2.1; `genoarch_schema` holds version 2 (`DemoCase.to_case_spec_v2` maps one onto the other) |
| `ResourceCitation`, `CitationTable` (`cite.py`) | A10's resource table has `citation` and `attribution_req`; `genoarch_resources.Resource` has neither |
| `Step1Expected` (`step1.py`) | the stored record is the engine's output trimmed for replay; the S01 spec defines no such model; no S01 package consumes it yet |
| `ReliabilityBin` (`catalogue.py`) | the shape of `web/data/eval_reliability.json`; no spec defines it |
| the docs-gate rows in `docs_gate_registry()` | SL10 section 8.1 gains this gate only as a proposed amendment ("not applied"); release target R1 is this package's choice (UNVERIFIED) |

## Spec conflicts (followed: SL11; the differences are listed, not resolved)

| Where | Wording A | Wording B |
|---|---|---|
| `genoarch_schema` `AbstentionReason` against SL11 section 4.3 and A10 section 2.3 | seven values; adds `evidence_conflict` | eight A10 reasons; includes `licence_forbids` and `insufficient_credits`, which the schema lacks |
| `genoarch_schema` `StageStatus` against SL11 section 4.3 and A10 | eleven values; adds `CANCELLING` and `CANCELLED` | nine statuses; the catalogue labels those (`unlabelled_statuses` reports the two extra) |
| SL11 section 2 `spec_hash` against `genoarch_schema.CaseSpec.spec_hash()` | the shipped demo files hash the whole `case_spec` (`sha256:335f8176...`) | the v2 `spec_hash()` hashes the question view (a different value for the same case) |
| SL11 section 2 `CiteBlock` against the SL11 example file | `platform:{version, doi}`, `run:{run_id, spec_hash, as_of}` | the example adds `platform.name`, `platform.citation_file`, `run.case_id`, `run.stages_run`, `statements`; all are kept as optional or extra fields |

## UNVERIFIED and open decisions

* Tolerances 0.0002 (posteriors, p-values) and 0.002 (information gain) are this package's pick: two units of the last stored digit. Licence class "B" for the golden cases
  is a reading of the HPO and Orphadata terms. Release target R1 for the gate rows. The wording of "No next step was reported by this step" and of the citation
  statements. The required key set of `CITATION.cff`. The Orphadata citation string. Whether a near-duplicate check against Phenopacket Store would pass (it was not run).
* Decisions only the owner can take (SL11 section 10): D-SL11-1 (gallery composition and review), D-SL11-2 (docs tooling), D-SL11-3 (edits to `web/`, in-product cards),
  D-SL11-4 (background for kind C), D-SL11-5 (reader study), D-SL11-6 (accessibility claims), D-SL11-7 (Phenopacket Store pin), D-SL11-8 (citation and DOI timing; the
  platform name, version and DOI in the block stay placeholders until then).
* The cases and cards are unreviewed drafts: the shipped cases carry `human_review: none`, and the golden manifest says so in `approved_by`.

## Backlog status (SL11 section 10)

| Task | Status | Note |
|---|---|---|
| B1 | NOT BUILT | docs tooling spike: three candidate tools, axe and keyboard checks in a browser (D-SL11-2) |
| B2 | BUILT | policy, lint, typed record, JSON Schema |
| B3 | PARTIAL | generator and three unreviewed cases; five reviewed cases need a person (D-SL11-1) |
| B4 | PARTIAL | the Jaccard overlap function and its threshold test; ancestor closure, the threshold study and the pinned Phenopacket Store (D-SL11-7) are not done |
| B5 | NOT BUILT | kind B (real published individuals; download and clinical review) |
| B6 | NOT BUILT | kind C (spiked genotype; external PhEval process, D-SL11-4, S02 and S05 absent) |
| B7 | BUILT | expected-output store, digests, `GoldenManifest` (kind A as tier T1, `regression_only`); kind B (tier T2) has no cases |
| B8 | BUILT | registry model, sync with the DAG registry, Markdown method cards; the real stage fields are empty by design |
| B9 | BUILT | catalogue, coverage, sync, wording and map consistency; six spec-exact cards (S01, S08, S15) plus the eight generic reasons |
| B10 | PARTIAL | card, status and natural-frequency text; the in-product UI is not built (D-SL11-3) |
| B11 | PARTIAL | the replay runner; tutorials, glossary and FAQ are not written |
| B12 | PARTIAL | the limitations page; the UNVERIFIED register and the abstention ledger inputs are absent; reading-grade smoke test present |
| B13 | PARTIAL | "Cite this run" text; `CITATION.cff` and the Zenodo hook are not built (D-SL11-8) |
| B14 | NOT BUILT | accessibility audit in a browser |
| B15 | PARTIAL | the manual script as Markdown; the accessibility CI and the statement page are not built |
| B16 | PARTIAL | DG01 to DG07, DG11 and part of DG13 and DG14 run; DG08, DG09, DG10, DG12 and DG15 are not built |
| B17 | NOT BUILT | in-product report form (UI; depends on A9) |
| B18 | NOT BUILT | readability study with people (D-SL11-5) |

## What it does not do

It makes no accuracy claim: kind A cases are drawn from the same annotations the engine reads, so a result on them is a workflow demo, not a measurement. It does not
decide a release: `run_docs_gate` returns measurements and `evaluate_docs_gate` hands them to `genoarch_qa.evaluate`, which abstains while a blocker row (DG08, DG09, DG10,
DG12, DG15) has no test. Where a headline accuracy figure is ever quoted next to this package's text, the strict leave-publication-out figures must sit beside it
(disease 0.613 and gene 0.658 against strict 0.232 and 0.305); the explanation store quotes none. It writes no HTML, so the WCAG 2.2 AA checks belong to whatever turns
the Markdown into pages. Its reading-grade check is a smoke test, not WCAG 3.1.5.

## Rule ids

The ids DC-01 to DC-13 (case lint), DM-01 to DM-06 (manifest), CT-01 to CT-09 (catalogue) and RG-01 to RG-06 (registry) are this package's own; the spec numbers its
checks DG01 to DG15 and its tests AT1 to AT10. Each rule has a negative test.

## Layout

`genoarch_training/` holds the library; `data/` holds copies of the SL11 example files (policy, catalogue, gate) and the registry mirror; `demo_cases/` holds the manifest, the
three cases and their expected outputs; `schemas/` the JSON Schema; `examples/` the worked example and its golden files; `tools/` two scripts that regenerate the extra demo
cases and the examples (they need the repository's `core/` and index); `tests/` the suite.
