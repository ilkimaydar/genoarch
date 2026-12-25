# genoarch-reconcile

Step 5 of the platform: phenotype-genotype reconciliation (S05) and its three sub-steps, 5a reverse phenotyping, 5b next-best-test selection and 6a functional assay intake (SB5). Research use only: nothing here produces a diagnosis, a treatment suggestion, points or a verdict, and an abstention is never turned into a positive. The shipped examples are synthetic ("SYNTHETIC, not a real person") and no step has been calibrated on real data.

Specs: the platform plan's stage specs "S05 - Phenotype-genotype reconciliation" and "SB5 - Reconciliation and assay sub-steps 5a 5b 6a". This is package version 0.1.0 with no trained weights (`MODEL_VERSION` says so).

## What it does

| Step | Function | In one line |
|---|---|---|
| S05 | `reconcile(inp, resources, certificate)` | Builds one feature table per hypothesis (disease, gene, variants), scores each as a log-odds against "none of the above", takes the softmax at the certificate's temperature, and answers only if the top hypothesis clears the calibrated threshold, a hypothesis (not NOTA) leads, and the certificate matches the run's resource pins. Otherwise it abstains with `below_threshold`, `nota_leads` or `calibration_void` (A10 reasons `below_threshold`, `no_evidence_found`, `input_out_of_domain`), or `upstream_abstained` when both inputs are missing. |
| 5a | `build_checklist(inp, ontology)` | Compares the recorded HPO terms with a disease's annotation rows and sorts each expected feature as `matched`, `contradicted`, `refinement`, `not_yet_expected` or `unexamined`. Unexamined is never absent. Shrunk frequencies, a consistency interval, the IEA policy and the sparse-annotation abstention are as in SB5 section 3. |
| 5b | `rank_candidates(inp)` | Ranks candidate tests by expected reduction of uncertainty in S05's own posterior (`eig_bits_s05`) next to the Bayes mutual information (`eig_bits_bayes`), flags temperature sensitivity, drops items under a per-candidate noise floor and items the prior-testing ledger already lists, and keeps cost classes C0 to C4 ordinal. Rule items carry their producer's number and unit unchanged. |
| 6a | `run_6a(inp)` | Turns a functional assay record into a draft evidence line under the Brnich 2019 rules (nine codes, OddsPath bands or the control-count route, stacking without summing). Drafts are always `confirmed: false` and need a human attestation. |

`select_threshold` (module `genoarch_reconcile.calibration`) is the fixed-sequence threshold search for the S05 gate (Hoeffding or binomial bound, the unit being the source article). It runs on synthetic cases in the tests; calibration on real reference data is not part of this package.

## Run the worked example

The input `examples/worked_case.input.json` is a synthetic case: one recessive gene with a single likely-pathogenic allele, a variant of uncertain significance with unresolved ancestry in a dominant gene, and a third disease with no variant. Run from the package directory with `core/` and the four sibling packages on `PYTHONPATH` (`genoarch_phenotyping` imports `genoarch_core`; the package's `conftest.py` sets the same path for the tests):

```
PYTHONPATH=../../core:../genoarch_schema:../genoarch_phenotyping:../genoarch_interop:../genoarch_dag python -m genoarch_reconcile reconcile examples/worked_case.input.json --resources examples/s05_resources.synthetic.json --certificate examples/s05_certificate.synthetic.json
```

The output equals `examples/golden/worked_case.json`. In short:

* mode `phenotype_and_genotype`; three hypotheses (`SYNTH:0101` / `SYNTHG101`, `SYNTH:0102` / `SYNTHG102`, `SYNTH:0103` with no gene), posteriors 0.732, 0.1308, 0.0282 and a NOTA mass of 0.1091 at the certificate's temperature 2.0;
* the gate does not answer: confidence 0.732 is below the threshold 0.9 that the certificate gives for this mode and stratum at the 0.10 error budget, so `withheld_because` is `below_threshold` and the message is the S05 template ("No single diagnosis can be named at your error budget ...");
* `carry_forward` is `[1, 2]` (up to three hypotheses with posterior at least 0.05, provisional), and `next_evidence` lists parental genotypes (S04 resolving test, 0.18 in S04's own units), extra HPO terms (S01) and ancestry-matched frequencies (S03);
* the result flag `NEXT_EVIDENCE_KIND_NOT_IN_S05:second_allele_search` says a fifth trigger (a recessive gene with one allele) fired but its kind is not in S05's closed list; pass `extended_kinds=True` to keep it (see SB5 conflicts, item 1).

Check every shipped example against its golden file: `python -m genoarch_reconcile check-examples` (prints PASS or FAIL per example, then a SUMMARY line). Spec example files are copied byte for byte and keep their SYNTHETIC headers: `5a.input.json`, `5b.input.json`, `6a.input.json`, `s05_answered.input.json`, `s05_abstained.input.json`, `hpo_slice_v2026-09-01.json`; the spec's own expected outputs are under `tests/fixtures/spec/`. `examples/make_examples.py` regenerates the package's own files.

## Public API

| Name | Where | Purpose |
|---|---|---|
| `reconcile`, `S05Input`, `S05Output`, `S05Result`, `S05Resources`, `CalibrationCertificate`, `ScoreWeights` | `reconcile.py`, `models_s05.py` | S05 contract and the call above |
| `build_features`, `certificate_problem`, `softmax` | `reconcile.py` | feature table, certificate check, temperature softmax |
| `build_checklist`, `parse_frequency`, `shrunk_frequency`, `S5aInput`, `S5aOutput`, `OntologyView` | `reverse.py`, `ontology.py` | 5a |
| `rank_candidates`, `eig_s05`, `eig_bayes`, `noise_floor`, `second_allele_candidates`, `S5bInput`, `S5bOutput` | `nextbest.py` | 5b |
| `run_6a`, `assess_assay`, `oddspath_band`, `oddspath_values`, `stack`, `S6aInput`, `S6aOutput` | `assay.py` | 6a |
| `select_threshold`, `CalibrationCase` | `calibration.py` | fixed-sequence threshold search (synthetic cases) |
| `s01_evidence_from_step1`, `gene_links_from_ranking`, `ledger_from_case`, `s05_ref_from_result`, `candidates_from_s01_next`, `candidates_from_s04` | `adapters.py` | glue to S01 (`genoarch_phenotyping`), S19 (`genoarch_schema`), S04 rows and the S05 to 5b hand-off |
| `build_registry`, `stage_outputs`, `STAGE_IDS` | `stages.py` | the four steps as `genoarch_dag` stages |

All models are closed (`extra="forbid"`, frozen). Python 3.10 syntax.

## Packages composed by import (nothing copied or edited)

| Package | Used for |
|---|---|
| `genoarch_schema` | `Abstention`, `AbstentionReason`, `ResolveWith`, `CaseSpec` and its prior-testing ledger |
| `genoarch_phenotyping` | `Ranking`, `RankedDisease`, `NextPhenotype`, `S1dResult`, `ReplacedBy` and `selective.fixed_sequence_stop` |
| `genoarch_interop` | the canonical variant key check |
| `genoarch_dag` | stage registry, runner and gate for `stages.py` |
| `genoarch_prov` | the hash-chained provenance log; used by the tests as the runner's sink |
| `genoarch_core` (`core/`) | reached through `genoarch_phenotyping`; `OntologyView.from_core` also wraps a `genoarch_core` ontology the caller passes in |

Not used, with reasons: `genoarch_resources` and `genoarch_connectors` (fetching releases and files is outside this package; resources arrive as local files), `genoarch_gov` and `genoarch_privacy` (the governance gate and the egress guard sit in the workflow engine, and this package reads no network), `genoarch_qa` (its cases are not needed by these steps).

## Integration shims

Stages without a package get local models named after the stage. They carry only the fields S05 reads and must be replaced by the stage packages' own models when those land.

| Shim | Stands in for | Spec |
|---|---|---|
| `S01Disease`, `S01Evidence` | S01 output rows and verdict (`genoarch_phenotyping` is imported for the Step 1 ranking, but its `s1c` disease rows carry no gene lists) | S05 section 2 |
| `S04Variant` | S03 and S04 outputs joined by variant id, with S04's `vus_resolution` rows | S05 section 2, request R2 |
| `S03GeneModel` | S03 gene models | S05 section 2 |
| `S04UserEvidenceDraft` | the S04 hand-off record of an assay draft, always `confirmed: false` | SB5 section 5 |

## Choices that are this package's own (UNVERIFIED)

The spec leaves these open or gives no number; each is marked in the code and listed in the report.

* The score is a v0 untrained one: weights 1.0, phenotype log-odds against `no_known_gene_mass + open_world_p`, genotype log-odds from the best qualifying variant (the weaker of the two best for recessive genes), neutral 0 when a side is absent. No weight has been fitted.
* The temperature is 1.0 when no certificate is given; the posterior floor for an absent phenotype is 0.01; recessive means `AR` or `XLR`.
* Shapes the spec does not give: `S05Resources` (gene-disease links, MONDO crosswalk, pins), `CalibrationCertificate`, the evidence-code to kind map for S04 rows, the ledger key convention (lower-case method), stage ids and placement (`t1_api` against S05's `t1_cpu`).
* Mappings to A10 reasons: sparse annotation to `input_out_of_domain`, no item above the noise floor to `no_evidence_found`.
* A declined S05 gate ends as ABSTAINED in the workflow engine without the ranked list (the engine's abstention has no payload); call `reconcile` directly for the list.
* The gate message shows the lead disease name as quoted data, `disease name from the input: "..."` (cut at 80 characters, a double quote inside becomes a single quote), and a gene or disease id that is not one identifier-shaped token the same way; the template of S05 section 5 is unchanged and an identifier stays bare. That the quoting lives here and not in a wrapper is DEFAULT_ASSUMED under the review ids V21-T01 and V21-T02 (finding VER21-011). Reach, read from this tree: only `reconcile` builds the message and nothing outside the packages (no page, no API route, no script) calls it; the name enters through `S01Disease.name` (any text of 1 to 200 characters) or the `names` argument of the S01 adapter, so a direct caller of the library can type one.

## What it does not do

No calibration on real data, no fitting of weights or temperature, no download or pinning of resources, no sidecar built from the HPO annotation file, no browser panel, no registration of the stage ids in A10, no assay data from MaveDB, and nothing that names a diagnosis, a treatment or a dose.

## Tests and lint

```
python -m pytest -q -p no:cacheprovider packages/genoarch_reconcile
ruff check packages/genoarch_reconcile
```

No test uses the network, a browser, a GPU or an environment variable; the suite takes a few seconds. Property tests need `hypothesis` (skipped with a reason if it is absent).

## Layout

`genoarch_reconcile/` library; `examples/` synthetic inputs, goldens and the generator; `tests/` suite with `fixtures/spec/` (copies of the spec's expected outputs); `conftest.py` puts the sibling packages on the path and refuses network access.
