# genoarch_landscape: Step 21, indication and unmet-need landscape (research use only)

Built 2026-12-25 for Genoarch step S21, from `plan/stages/S21 - Indication and unmet-need landscape.md` (the spec) and its SYNTHETIC examples. Version 0.1.0.
It labels how well a candidate rare disease is documented and how many reported observations a gene-disease target has. It does **not** recommend a
therapy, estimate a benefit, diagnose, give a dose or design a compound. Every disease, gene, count and identifier in this package is invented.

Two nodes, both offline and deterministic (no clock, no random, no network, no environment variable):

* `indication_landscape` (node 1, optional): per candidate disease, a prevalence band, dated counts, a direction-independent treatability triage (21a), a
  knowledge-maturity stratum K0 to K4, and a stop rule for Step 9.
* `addressable_population` (node 2, 21b): a frame label (`individualized`, `cluster`, `broader`, `not_assessable`) as a lower bound.

Every number carries source, version, retrieval time and an as-of date; a model refuses to build without them (`UndatedKnowledgeError`). A source that cannot
answer gives a typed status and a lower-bound stratum (`floor_only`), never a zero and never "none found".

## Worked example

Input and answers are SYNTHETIC files in `examples/`. From the repository root:

```
export PYTHONPATH=packages/genoarch_schema:packages/genoarch_prov:packages/genoarch_dag:packages/genoarch_connectors:packages/genoarch_landscape
python3 -m genoarch_landscape summary --input packages/genoarch_landscape/examples/s21_input.synthetic.json \
    --fixture packages/genoarch_landscape/examples/s21_replay_fixture.synthetic.json
```

prints (this is `examples/golden/summary.golden.txt`; a test compares the two):

```
1 SYNTH:DIS_A SUCCEEDED mapping=exact stratum=K4 stop=proceed_with_context
2 SYNTH:DIS_B SUCCEEDED mapping=exact stratum=K3 stop=proceed
3 SYNTH:DIS_C_GROUP ABSTAINED mapping=ambiguous stratum=none stop=stop_for_review
GENE_B group=variant frame=cluster (F2.some_observations)
GENE_D group=mechanism_group frame=broader (F3.many_observations)
GENE_E group=variant frame=individualized (F1.few_observations)
banner: US designations only
```

`run` prints every output as JSON (`examples/golden/run.golden.json`), `render` prints the dossier section as Markdown (`examples/golden/section.golden.md`), and
`python3 -I examples/selfcheck.py` prints one PASS or FAIL line per gate (`examples/golden/selfcheck.out.txt`, 14 gates). The three landscape outputs and the three
population outputs equal those of the spec's own worked example (`tests/spec_examples/`, unchanged copies) field for field. Disease A has only a seed therapy
record and no literature or trial rung, so it is K4 and flagged `off_sequence`; disease B has designations (K3); disease C maps to two identifiers and the node
abstains and stops for review. `examples/s21_input.synthetic.json` carries the header "SYNTHETIC, not a real person". Regenerate the example files with
`python -m genoarch_landscape.synthetic --out DIR` (byte-identical, tested).

## Public API

| Name | What it does |
| --- | --- |
| `run_landscape(input, sources, config)` | node 1 over up to `max_candidates` candidates in rank order; returns a `LandscapeRun` (outputs, human queue, banners) |
| `run_landscape_guarded(...)` | the runner guard: a failure becomes a banner and the error class name only (Step 9 still runs); `None` input is `SKIPPED` |
| `run_population(input, sources)` | node 2 for each target; never abstains; counts are lower bounds |
| `LandscapeInput`, `PopulationInput`, `LandscapeOutput`, `PopulationOutput` | strict, frozen pydantic models; `to_plain()` gives the JSON of the schema |
| `ReplaySources(fixture)` | injected SYNTHETIC answers; the `Sources` protocol is the seam for a live client (not built) |
| `band`, `discordant`, `assess_maturity`, `stop_rule`, `group_definition`, `classify_frame`, `join_gene_list`, `triage_routes` | the pure rules |
| `min_cases`, `merge_sparse_strata` | the merge rule `ceil(1/alpha)-1` (9 at alpha 0.10) in exact decimal arithmetic |
| `resolve`, `Alignment` | disease identifier resolution (rules R-M1 to R-M5) |
| `dated_numbers`, `render_markdown`, `section` | the dated-number walk and the dossier section |
| `genoarch_landscape.verify`, `.evaluation` | recomputation of stored values; harness T3, T4, T5 rule checks |
| `genoarch_landscape.provenance`, `.registry`, `.connectors_bridge` | stage envelope and hash-chained events; registry nodes; PubMed counts through `genoarch_connectors` |

## Rules with a negative test

`S21-O-01` to `S21-O-13` (landscape output) and `S21-P-01` to `S21-P-05` (population output) run when a model is built; `models.RULES` lists them in words.
Inputs refuse variants, phenotypes, age, extra fields, bad identifiers and identifier-shaped labels. Outbound queries use the closed key list (disease term,
disease id, gene symbol, gene id, NCT id); the case id and the case variants never leave the process (a recording source proves it).

## Backlog status (spec section 10)

| Task | Status | Note |
| --- | --- | --- |
| B1 models, nodes | PARTIAL | models and two registry nodes built; no `optional` flag in `StageSpec` (PATCH_NOTES); upstream edges are shims |
| B2 Orphadata | PARTIAL | band, rows, release pin on injected rows; XML ingest and the December 2026 format test NOT BUILT (format UNVERIFIED; AI-use statement) |
| B3 resolver | PARTIAL | rules over injected alignments; real alignment and xref ingest NOT BUILT |
| B4 OOPD | PARTIAL | normaliser, exact-synonym map, M1 to M3, human queue on synthetic rows; export NOT BUILT (terms unread, D-S21-4) |
| B5 trials, literature | PARTIAL | two keys, union, first-posted filter, PubMed through `genoarch_connectors`; live clients NOT BUILT |
| B6 treatable seed | NOT BUILT | the seed route and its leakage guard run on synthetic rows; Tables 2 and 3 are not read (LICENCE, D-S21-5) |
| B7 triage | BUILT | statuses, scope, fixed statements (conservative aggregation is UNVERIFIED, D-S21-3, D-S21-6) |
| B8 strata | BUILT | strata, floor, off-sequence, merge rule, risk ledger |
| B9 stop rule | PARTIAL | soft stop, context text, runner guard; hard stop NOT BUILT (D-S21-2); S09 input is a shim |
| B10 node 2 | PARTIAL | local join, frame rules, hint on synthetic lists; live ClinVar fetch NOT BUILT (fields UNVERIFIED) |
| B11 as-of | PARTIAL | pins, replay filters, seed guard, fixtures; Open Targets and ClinVar replay need real snapshots |
| B12 harness | PARTIAL | T5, T3 and T4 rule checks; T1, T2, T6 NOT BUILT (reviewers, real data, clinical review; D-S21-8) |
| B13 templates | PARTIAL | templates, stand-in lint, RUO banner, Orphadata statement, query audit; A9 wording review pending |
| B14 EU route | NOT BUILT | a spike on formats and terms (LICENCE, D-S21-9) |

## Integration shims (no package yet for these stages)

| Shim | Where | What is assumed (all UNVERIFIED) |
| --- | --- | --- |
| S05, S08 candidate list | `LandscapeInput.candidates`, registry artifact `candidate_diseases` | field names follow the spec's example input |
| S09 decision | `S09Decision` in `models.py` | `decision`, `mechanism_set`, `modalities_supported`; only `allele_selective_reduction` is read |
| handoff block | `handoff` in the output (`s09`, `s15`, `l1`) | taken from the spec example; S09, S15 and L1 consumers not read |
| S15 snapshot id | `Sources.snapshot_id` | returned by the fixture |
| dossier section | `render.section` | the dossier package covers S01 to S16 only; S21 is not registered there |

## Spec conflicts and choices

| Where | One reading | Other reading | This package |
| --- | --- | --- | --- |
| spec 6 vs example JSON | Orphadata as-of support "approximate" | `asof_support: "exact"` in the example | follows the example for the pin; catalogue says approximate |
| `s21_rules.maturity` vs spec 4.6 | floor ignores an unknown gene association | "an unavailable source could only have raised the stratum" | also floors when the association is unknown (tested as a deviation) |
| schema `trials.union_n` | integer | none when not assessed | nullable when not assessed |
| schema population `status` | ABSTAINED allowed | spec 5: node 2 never abstains | SUCCEEDED only |
| schema abstained output | epidemiology and literature allowed | spec 5: no counts shown | forbidden |
| spec 4.8 templates vs dossier wording guard | spec fixes "naming a therapy" word for word | the guard's `treatment_word` rule flags it | spec text kept; test records the one flagged template |
| `StageSpec` | spec 2 "registered optional" | no `optional` field | proposed in PATCH_NOTES |

## What this does not do

* No diagnosis, no ranking of candidates, no treatment recommendation, no dose, no eligibility, no compound design; a stratum is not a probability.
* No network, no scraping, no download, no browser step, no account, no key; no live Orphadata, OOPD, ClinicalTrials.gov, ClinVar or treatable-seed ingest.
* No European designations (always `NOT_ASSESSED_LICENCE`), no DrugCentral (a licence decision, D-S21-3), no manifestation-directed therapies.
* No calibration on real data: `risk_ledger.guarantee` is always `none`; `n_cal` and `alpha_spent` stay null. The merge rule is arithmetic only.
* Node 2 handles one variant per target and does not run in replay (no ClinVar replay rule in the spec); both give `not_assessable`.

## UNVERIFIED and open

Thresholds PUBS_MIN 5, discordance ratio 5 and cluster limit 9 are the spec's own picks (D-S21-6, D-S21-7). The triage aggregation, the exact-variant count without a
classification filter, the S09 field names, the date fields of the OOPD and trial rows, and the ClinVar value spellings are this package's reading and are unverified.
Wording not fixed by the spec (out-of-domain, mapping-not-exact, node-failed banner, Orphadata and ClinicalTrials.gov statements, stratum and count limits, floor and
off-sequence notes) needs the A9 review (`templates.OWN_TEXTS`). The wording lint is a stand-in, not the production guard.

## Tests

`pytest packages/genoarch_landscape` runs 176 tests on Python 3.12 and 3.13 (25 to 40 s); every test refuses sockets. The spec's reference validator runs in isolated mode, all 21 of its
broken copies are rejected by both the spec schema and these models, and differential tests compare each rule with `s21_rules.py` over grids of inputs. Lint:
ruff 0.4.0 and 0.17.8 clean (line length 160; rules E, F, W, I).
