# genoarch_mechanism (IMP28): Step 6, mechanism and functional evidence

**Research use only.** This package screens whether a candidate gene has mechanism evidence that fits a phenotype. It is not a clinical report, gives no
diagnosis, no treatment or dose advice and no compound design, and every example here is SYNTHETIC, not a real person. Where evidence is thin it abstains
and says why. Status words follow the closure rule: what is written here is "built and tested offline on SYNTHETIC data", not "validated".

Specification: `plan/stages/S06 - Mechanism and functional evidence.md` (sections 2, 4, 5, 6 and 10). Version 0.1.0, Python 3.10 or newer, one dependency
(`pydantic>=2.5`) plus the sibling packages `genoarch_schema`, `genoarch_prov`, `genoarch_resources`, `genoarch_connectors` and `genoarch_interop`, which are
imported, never copied. Nothing is installed by this package; run it with `PYTHONPATH` pointing at the packages (see below). It has no live mode: the only
transport it ships is the replay one, so a run makes no network call.

## What it does

For each candidate gene it builds up to four evidence families (section 2), turns each score into a log likelihood ratio through a calibration table, adds
one vote per family, and issues one of three verdicts (section 4.6):

* **plausible**: the 80% interval of the summed LLR lies above 0, the likelihood ratio is at least `lr_plausible` (4), at least `min_families` (2) families
  voted, and one of them is not the network family.
* **implausible**: the summed LLR falls below the stratum's conformal threshold, the expression coverage weight is at least 0.8, enough families voted, and
  the stratum holds at least 100 calibration cases. It spends `alpha6` (0.05) in the risk ledger.
* **unassessable**: everything else, with one of five codes: `TISSUE_NOT_COVERED`, `FAMILY_COVERAGE_LOW`, `INCONCLUSIVE`, `IMPLAUSIBLE_WITHHELD`,
  `LICENCE_GATE`. The wording is the section 5 table's own text.

The S01 posterior (`prior`) is passed through and never used: the evidence never depends on it (tested).

## Worked example (SYNTHETIC)

Input: `examples/case_scenario1.synthetic.json`, the input block of scenario 1 of the specification's own worked example, with a SYNTHETIC header. Three
invented genes (`GENE_A` to `GENE_C`), neonatal-onset neurological terms, operator profile `commercial`, knowledge date 2026-12-23. All responses come
from the replay fixtures in `examples/fixtures/synthetic/`; the reference tables and the score-to-LLR tables are hand-set and labelled SYNTHETIC.

<!-- readme-test:run -->
```python
from datetime import datetime, timezone
from pathlib import Path

from genoarch_connectors import ReplayTransport
from genoarch_mechanism import CalibrationTables, RunContext, S06Input, load_bundle, output_digest, run_s06
from genoarch_mechanism.reference import load_json

root = Path("packages/genoarch_mechanism/examples")
context = RunContext(
    transport=ReplayTransport.from_directory(root / "fixtures"),
    clock=lambda: datetime(2026, 12, 25, 12, 0, 0, tzinfo=timezone.utc),
    bundle=load_bundle(root / "reference" / "reference.synthetic.json"),
    tables=CalibrationTables.model_validate(load_json(root / "reference" / "calibration.synthetic.json")),
    min_null_size=20,
)
out = run_s06(S06Input.model_validate(load_json(root / "case_scenario1.synthetic.json")), context)
for v in out.verdicts:
    print(v.gene, v.verdict, v.llr, [a.code for a in v.abstentions if a.code != "LICENCE_GATE"])
print(out.risk_ledger.guarantee, out.risk_ledger.stratum, out.risk_ledger.n_cal)
print(output_digest(out))
```

<!-- readme-test:expect -->
```text
GENE_A plausible 3.1 []
GENE_B unassessable None ['FAMILY_COVERAGE_LOW']
GENE_C unassessable -0.9 ['IMPLAUSIBLE_WITHHELD']
none nervous_system 62
d06a729c6c822c50f3de3fa3e51dab3de2b7ba8839d20cd8961cc3e83d272eaa
```

The same run from the command line (from the repository root; the full JSON goes to the file, the digest to stderr):

```sh
P=packages
PYTHONPATH=$P/genoarch_mechanism:$P/genoarch_schema:$P/genoarch_prov:$P/genoarch_resources:$P/genoarch_connectors:$P/genoarch_interop \
  python3 -m genoarch_mechanism run --case $P/genoarch_mechanism/examples/case_scenario1.synthetic.json \
  --examples-dir $P/genoarch_mechanism/examples --out /tmp/scenario1.json
```

`examples/golden_scenario1.synthetic.json` is that output, byte for byte (a test compares them). Reading it:

| Gene | Verdict | Total LLR (80% interval) | Families that voted (LLR) | Why |
|---|---|---|---|---|
| GENE_A | plausible | 3.1 (2.03 to 4.18) | expression 1.1, network 0.7, organism 1.3 | three families agree; the coding variant has no splice or regulatory module, so `variant_effect` says so |
| GENE_B | unassessable | none | expression 0.3 | `FAMILY_COVERAGE_LOW`: no exact STRING match, no ortholog, and under `commercial` the splice predictors are blocked (four `LICENCE_GATE` entries) |
| GENE_C | unassessable | -0.9 (-1.73 to -0.02) | network -0.4, organism -0.5 | `IMPLAUSIBLE_WITHHELD`: the evidence points against, but the nervous-system stratum holds 62 calibration cases, below 100 |

The risk ledger says `guarantee: none` and spends no budget, because no implausible verdict was issued. `run_flags` lists `licence_taint:
CC-BY-SA-3.0` (the Human Protein Atlas was used, class C), and the blocked modules with their reasons: GTEx (`input_out_of_domain`: no as-of replay,
section 6), SpliceAI, AlphaGenome, Pangolin and SpliceVault (licence). Change `operator_profile` to `non_commercial_org` and GENE_B becomes plausible
through the SpliceAI table (variant-effect LLR 1.5); the profile gate fails closed for Pangolin and SpliceVault under every profile (their licences were not
read: UNVERIFIED).

Differences from the specification's worked example, all kept on purpose (details under "Spec conflicts"): GENE_C's expression vote is 0.0, not -0.9,
because section 4.1 says absence never counts for neonatal onset (its total is -0.9, not -1.8); blocked modules are all listed; null families appear with
a reason; coverage has no CELLxGENE entry because the CellGuide client is not built.

Other cases run by the tests: a tissue no dataset measures (`tissue_override` `SYNTH:TISSUE_X`) gives `TISSUE_NOT_COVERED` for every gene (E6, 100 cases); a
musculoskeletal case with weak evidence gives `implausible` with `guarantee: stratum`, `n_cal` 140 and `alpha_spent` 0.05; an as-of date of 2025-12-31 reads
Human Protein Atlas release 25.0 and blocks the Alliance module (`stage_denied`: no pin that early in the SYNTHETIC table).

## Public API

| Name | Module | Purpose |
|---|---|---|
| `S06Input`, `S06Output` | `models` | The section 2 contract as frozen pydantic models; JSON key `_prov` is the field `prov`, `from` is `from_`; `to_jsonable()` writes the contract's JSON |
| `run_s06(inp, ctx)` | `engine` | Run one case; deterministic for the same input, fixtures, tables, clock and seed |
| `RunContext` | `modules` | Injected transport, clock, reference bundle, calibration tables, optional `ProvenanceLog`, seed, null size, switch `persist_class_d_derived` (decision S06-D2) |
| `output_digest(out)` | `engine` | SHA-256 of the canonical JSON of an output |
| `CalibrationTables`, `ModuleTable`, `Bin` | `calibration` | Validated score-to-LLR tables and per-stratum calibration cases |
| `fit_bin_table`, `conformal_index`, `conformal_threshold`, `miss_rate_bound`, `combine_interval`, `max_residual_correlation` | `calibration` | Table builder (Jeffreys, isotonic, Dirichlet intervals), the conformal rule of the demonstration script, seeded Monte Carlo over families |
| `ReferenceBundle`, `load_bundle` | `reference` | Organ table, stage table, tissue coverage, versioned ids, seeds, null sets, orthologs, pin tables, splice rows: reference data, not code |
| `map_affected`, `AffectedSet` | `affected` | HPO terms to tissues, cell types, onset stage, coverage weights (section 4.1) |
| `GtexMedianExpression`, `HpaGene`, `StringGetIds`, `StringNetwork`, `StringVersion`, `AlliancePhenotypes`, `UcscTrackData` | `sources` | `genoarch_connectors` adapters with policies; request validation; replay parsing |
| `MODULES`, `gate`, `resolve_pin`, `render_attribution`, `register_crosscheck`, `hpa_resources` | `registry` | Module classes, operator-profile gate, as-of pins (section 6), attribution, comparison with the seed register rows |
| `tissue_not_covered`, `family_coverage_low`, `inconclusive`, `implausible_withheld`, `licence_gate` | `abstain` | The section 5 messages and resolvers |
| `json_schemas`, `stage_result`, `cascade_record`, `dump_json` | `export` | JSON Schemas, the `genoarch_schema.StageResult` envelope, the record `genoarch_interop` checks |
| `S01Candidate`, `S03Variant`, `build_candidates`, `consumer_view` | `shims` | Integration shims (below) |
| `auroc`, `e1_passes` to `e7_passes`, `AuditTransport` | `evaluate` | Section 8 harness skeleton; run on invented numbers only |
| `forbidden_hits` | `lint` | Stand-in wording lint for outputs (the production guard is the scope-guard module, not this) |

## How it composes with the other packages

Imported (never copied): `genoarch_connectors` (adapters, replay transport, fixture rules), `genoarch_prov` (one `resource_called` event per call, plus
`stage_started` and `stage_succeeded`; each evidence item carries the event number as `_prov`), `genoarch_resources` (`Resource` rows for the Human Protein
Atlas releases and `select_release` for as-of choice; `register_crosscheck` reads the L02A and L02B rows), `genoarch_schema` (`StageResult`, `PinRef`,
stage name `mechanism_context`, the A10 abstention reasons), `genoarch_interop` (the canonical variant key check, `export_stage_entries`, `check_cascade`).
Not imported, with reasons: `genoarch_dag` (no S06 stage is registered there; events go straight to the provenance log), `genoarch_gov` (its operator
profile is a richer record; S06's two-value `operator_profile` stays local, and the two enums that gate the same sources are open item SB4-D2), `genoarch_phenotyping`
(no S06 input needs it), `genoarch_privacy` and `genoarch_qa` (not needed for this slice).

### Integration shims

| Shim | Stands in for | Where |
|---|---|---|
| `S01Candidate` | S01 posterior per gene (no S01 package) | `shims.py` |
| `S03Variant` | S03 variant list with consequence and optional `splice_dist` (no S03 package; `splice_dist` is UNVERIFIED in S03) | `shims.py` |
| `consumer_view` | What Steps 4 and 5 may read from S06 (no S04 or S05 field reads S06 today; a proposal for the integration step) | `shims.py` |

All three are `integration shim` items: replace each with an import when the stage's package exists.

## Tests

From the repository root, with the shared Python 3.12 or 3.13 environment (nothing is installed):

```sh
nice -n 10 python -m pytest -q -p no:cacheprovider packages/genoarch_mechanism
```

The suite runs offline (a fixture refuses every socket call), takes a few seconds, and holds: one failing case per validation rule, the section 5 wording
character for character, the conformal bound against the demonstration script's numbers (within 0.003), golden bytes, as-of selection, the profile gate
(E7), 100 `TISSUE_NOT_COVERED` cases (E6), replay identity (E5), provenance numbers, hypothesis properties, a fresh-interpreter check that importing the
library adds no network module (the comparison is of `sys.modules` before and after the import) and that a full run works with every socket entry point
disabled, a scan of every file for addresses, credential-like text, proxy hosts and local paths, and this README's example block.

## What this does not do

* No real calibration. Every table, organ mapping, seed list, null set and ortholog table is SYNTHETIC or hand-set. No accuracy of any kind is claimed
  or measured; E1 to E4 need Phenopacket Store folds, ClinVar splits and matched decoys that this package does not have.
* No live calls. The adapters' response shapes were written for the SYNTHETIC fixtures and not read from any service (UNVERIFIED in each policy); the
  `genoarch_connectors` live host allow-list does not hold the S06 hosts, so a live run would need a reviewed change there (see
  `docs/impl/IMP28/PATCH_NOTES.md`).
* No assay, structure or variant-effect-map intake. Section 2 of the specification defines four families only (expression, network, organism,
  variant effect); a fifth intake is not built because none is specified.
* No sequence-to-function model, no Borzoi worker, no AlphaGenome adapter (display-only slots, gated), no logistic stack (a run stops with
  `CalibrationNotAdmissible` if the residual correlation between families exceeds 0.3).
* No clinical use: no diagnosis, no classification of variants, no treatment, dose or compound advice.

## Backlog status (specification section 10)

| # | Task | Status |
|---|---|---|
| 1 | Schemas, validators, fixtures | BUILT |
| 2 | Resource registry, attribution, taint, as-of | PARTIAL: built; human licence reads, decision D1 and the GTEx publication dates are open |
| 3 | HPO to affected-set mapper | PARTIAL: mapper and coverage on a SYNTHETIC organ table; real table and clinician review open |
| 4 | Expression clients | PARTIAL: GTEx and HPA adapters and the versioned-id table; CellGuide not built |
| 5 | Network clients and null | PARTIAL: STRING and the matched-null z score; IntAct, OmniPath, Complex Portal, Reactome not built |
| 6 | Alliance and Monarch | PARTIAL: Alliance and exact-term Jaccard; Monarch semsim not built (host UNVERIFIED) |
| 7 | Splicing module | PARTIAL: splice-score slot, MANE flag, licence gate; no predictor clients |
| 8 | Regulatory module | PARTIAL: UCSC client and display-only slots; Borzoi worker and AlphaGenome adapter not built (GPU, S06-D1) |
| 9 | Calibration builder | PARTIAL: bin builder; Phenopacket Store, matched decoys, ClinGen step not built |
| 10 | LLR tables, combination, conformal, ledger | PARTIAL: built; no S03 code to reuse, no stack |
| 11 | Abstention messages and resolvers | BUILT; clinician wording review open |
| 12 | Evaluation harness | PARTIAL: E5 to E7 run on SYNTHETIC data; E1 to E4 functions only |
| 13 | Privacy review of third-party calls | NOT BUILT (owner decision); policies state that only gene ids or coordinates are sent |

## UNVERIFIED

The response shape of every adapter; the licence of Pangolin, SpliceVault and AlphaGenome (blocked, fail closed); the list of non-coding consequence terms
(written from memory); the neonatal and prenatal stage labels beyond the worked example; `unknown_onset` blocks absence (fail closed); the network z score
uses a standard-deviation floor of 1.0; the null set size is 200 by default (the example uses 20); the A10 reason chosen for each code; the Monte Carlo
draw count and seed; all HPA release host names except the ones in the fixtures. Each is also stated in the module that uses it.

## Spec conflicts (followed: S06 itself)

1. S06 section 2 defines four families; the task text also names assay, structure-derived and variant-effect-map readouts, and SB5 (6a) says S06 has no
   assay intake. Built: four families.
2. The section 5 message table and the worked example's JSON differ in wording for `IMPLAUSIBLE_WITHHELD` (the example adds the 80% interval and says "only 62 calibration
   cases exist for this phenotype stratum"; the table says "this stratum has {n} calibration cases"). Built: the table.
3. The worked example gives GENE_C an expression vote of -0.9 at neonatal onset; section 4.1 says absence never counts then. Built: section 4.1.
4. The worked example has an as-of date and uses GTEx; section 6 excludes GTEx from as-of runs. Built: section 6.
5. The example lists only two blocked modules and no `LICENCE_GATE`; here every blocked module is listed and gated.
6. The A10 stage table prices stages 5 and 6 apart; S09 prices them together; here there is one stage, `mechanism_context`.
7. S04 `licence_mode` and S06 `operator_profile` are two enums that gate the same sources (SB4-D2).

## Owner decisions this package waits on

S06-D1 (is a credit-charging service on a university deployment non-commercial? it gates SpliceAI and AlphaGenome), S06-D2 (may an LLR derived from class D
GTEx data be persisted? the switch `persist_class_d_derived` defaults to the worked example's reading), D1 (the Human Protein Atlas licence: class C here,
CC BY 4.0 in the register; `register_crosscheck` lists the difference), and the clinician review of the abstention wording.
