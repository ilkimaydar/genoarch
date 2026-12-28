# genoarch-phenotyping-ext

Step 1 leftovers on top of `genoarch_phenotyping` (IMP53, specification S01, tasks S01-03, S01-05, S01-12, S01-14, S01-15 and S01-17). Research use
only. Nothing here is a diagnosis, and nothing here is clinical software.

`genoarch_phenotyping` (IMP05) already holds 1a (lexical text to HPO), 1b (the `Normaliser` around the core `prepare()`) and 1d (the gate). This
package wraps it through its public API, edits none of it, and builds only what was missing: the `provenance` block and the `s1c` block of the
S01 output, the input side of 1b, marginalisation over uncertain terms, the export of the selection record and the next evidence, an as-of evaluation
harness, and a report of abstention by annotation depth.

## What it adds

| Task | Status | Module | What it adds |
| --- | --- | --- | --- |
| S01-03 provenance stamping | BUILT (R12 left the `provenance` block to other tasks, as its `models.py` says) | `provenance.py`, `models.py` | the stamp of S01 section 2, the as-of guard, the run as `genoarch_prov` events |
| S01-05 1b module | BUILT (the remainder: R12 had the `Normaliser` core, BUILT_IN_R12; the input side is built here) | `inputs.py` | typed terms with `excluded` and `source` at confidence 1, the mixed text and terms rule, the confidence tables |
| S01-12 marginalisation, latency benchmark | PARTIAL (wrapper and timing harness built; draw probabilities wait for S01-10; no browser latency measured) | `marginalise.py`, `bench.py`, `step1.py` | the `s1c` block with 50 seeded draws and `rank_stability`; a benchmark that takes its clock from the caller |
| S01-14 selection export | BUILT | `export.py` | `selection_record` as an L1 ledger row, `next_evidence` as L4 items, the S05 phenotype input |
| S01-15 as-of evaluation harness | BUILT, DEFAULT_ASSUMED (decision D38) | `asof_eval.py` | per-release and latest-release tables, with and without the overlap-absent subset |
| S01-17 abstention by depth tertile | BUILT | `depth_report.py` | abstention rates by annotation-depth tertile and by source |

Not here: model and calibration tasks (S01-02, 07 to 10, 13, 16), the release registry (S01-01), the browser tasks (S01-06, 11), the Phenopacket and CSV
import and export (S01-04, built under SF4 task 6), the OMIM and licence decision (S01-18).

## What this does not do

* **No accuracy claim.** The tests use the 6-disease fixture of the repository, stub runners written for the test and, for the worked example below,
  the shipped index; none of them measures ranking accuracy, and the example shows an abstention. When ranking accuracy is mentioned anywhere, the
  strict pair stands beside the headline: with the case's own paper in the index, disease top-1 0.613 and gene top-1 0.658; with it withheld (E0b,
  provisional AI-agent run), disease top-1 0.232 (95% interval 0.175 to 0.284) and gene top-1 0.305.
* **The term confidences are not calibrated.** Marginalisation draws each text term with probability equal to the `conf` of 1a, which is a bounded sum
  of fixed weights (genoarch_phenotyping README). Until the term-confidence calibrator (S01-10) exists, `rank_stability` is arithmetic on those scores.
* **No guarantee is claimed.** The L1 row says `guarantee: none` unless the caller names the run that supports a stronger one; S01 section 4 says the
  marginal conformal guarantee does not hold given a proceed verdict, and whether the rule meets the selection-conditional conditions is UNVERIFIED.
* **No server path.** `consent.send_text_to_server` is a required field of the input; it is validated and not acted on, because only the lexical path
  exists (a test shows that `true` opens no server path). The text is held in memory for the call and is left out of every serialised form; the
  input digest holds its hash only.
* **Not measured here:** browser latency and the cost of 50-draw marginalisation in a browser (S01 section 9 lists them UNVERIFIED). The benchmark
  harness exists; a number from this machine would describe this machine under load, not the product.
* **No release registry.** `ReleaseInfo` rows are handed in. Without them `releases_behind` is null and the as-of guard says `not_checked`.

## Run it

Needs Python 3.10 or newer, `pydantic>=2.5` and `numpy>=1.24`. From a checkout the sibling packages go on the path (nothing is on an index):

    PP=core:packages/genoarch_phenotyping_ext:packages/genoarch_schema:packages/genoarch_phenotyping:packages/genoarch_prov:packages/genoarch_dag
    PP=$PP:packages/genoarch_resources:packages/genoarch_reconcile:packages/genoarch_interop
    PYTHONPATH=$PP python -m genoarch_phenotyping_ext packages/genoarch_phenotyping_ext/examples/s01_input.synthetic.json \
        --index web/data/index.json.gz \
        --registry packages/genoarch_phenotyping_ext/examples/release_registry.synthetic.json \
        --calibration packages/genoarch_phenotyping_ext/tests/fixtures/synthetic_calibration.json --accept HP:0000365

The command prints `examples/golden_output.json` (a test compares them; floats are compared to 12 significant digits, because the last digit of a float depends on the maths library of the machine). The input is the S01 worked-example case, SYNTHETIC, not a real
person. The gate calibration is the synthetic one of the phenotyping package's golden tests (run id `SYNTHETIC-NOT-A-CALIBRATION-RUN`), so the
verdict shows the mechanism and certifies nothing. The registry file names two release tags from S01 section 6; its publication days are taken from the
tag names (SYNTHETIC) because the registry task S01-01 does not exist yet.

Walk-through of the output:

1. `provenance` is the stamp: ontology release `v2026-09-01`, annotation release `2026-09-02`, the SHA-256 of the shipped index (the same value as the S01
   worked example), engine `0.1.0`, the synthetic calibration run, the lexical matcher at rules version 1, as-of date `2026-12-23`, `releases_behind` 1
   (one registry release is newer than the index and not after the as-of date). A test compares six fields (the two releases, the index digest, the
   engine, the as-of date and `releases_behind`), the model names and the key order with the specification's example; the calibration run and the model
   revision differ because they are synthetic here.
2. `run` holds the section 6 extras: the lexical path, the as-of check (`checked`), the marginalisation settings (50 draws asked, 50 used, 5 uncertain
   terms, the derived seed) and the input digest.
3. `s1a` found five terms in the text; the negated one (hearing impairment) is held for review, and `--accept HP:0000365` stands for a reviewer accepting it.
4. `s1b` keeps four present terms, one excluded term and the onset term as metadata, and flags three terms as over-general (the specification's example
   shows no flags; the phenotyping report lists this difference).
5. `s1c` is the ranking averaged over the draws. The posteriors are flat (top-1 posterior 0.002161), `rank_stability` is 0.58, and the open-world test
   reports `abstain: true` (p 0.584, z 3.344468): the profile is not set apart from random phenotype sets. The next findings come from the
   whole-profile run.
6. `s1d` abstains with `SET_EMPTY`: the conformal set at alpha 0.1 holds no disease (size 0, stratum `text|n4-6|mid`). Its message names three findings
   to examine.
7. `export.l1_row` spends no budget and claims no guarantee (an abstention); `export.l4_items` are the three findings as L4 items.

Python use, through the same functions:

```python
from genoarch_phenotyping_ext import S01Input, file_sha256, run_step1, export_selection, to_step1_evidence
run = run_step1(S01Input.model_validate(case), engine=engine, proposer=proposer, normaliser=normaliser, gate=gate, index_sha256=file_sha256(index_path))
export = export_selection(run)          # export.l1_row, export.l4_items
evidence = to_step1_evidence(run)       # the phenotype input genoarch_reconcile (S05) reads
```

## Public API

| Function or class | Task | Role |
| --- | --- | --- |
| `S01Input`, `HpoTermInput`, `Consent`, `S01Config` | S01-05 | the input of S01 section 2; the text is never serialised |
| `findings_for_case`, `findings_from_hpo_terms`, `gate_view_of_text`, `confidence_tables` | S01-05 | typed terms and text to findings; the mixed rule; the draw probabilities |
| `Provenance`, `RunExtras`, `build_provenance`, `ReleaseInfo`, `releases_behind`, `check_index_asof`, `file_sha256` | S01-03 | the stamp, the registry rows, the as-of guard |
| `stage_event_calls`, `record_run` | S01-03 | two `genoarch_prov` events per run (`stage_started`, then `stage_succeeded` or `stage_abstained`) |
| `marginalise`, `EngineRanker`, `draw_seed`, `Marginalised` | S01-12 | seeded draws, averaged posteriors, `rank_stability` |
| `time_calls`, `LatencyReport` | S01-12 | latency harness with an injected clock |
| `run_step1`, `Step1Run`, `S01Output`, `S1cResult`, `build_s1c` | S01-03, 05, 12 | the whole stage with its stamp |
| `risk_ledger_row`, `next_evidence_items`, `export_selection`, `to_step1_evidence` | S01-14 | L1 row, L4 items, the S05 input (through `genoarch_reconcile`'s own adapter) |
| `evaluate_as_of`, `snapshot_for`, `EvalCase`, `CaseOutcome`, `PublishPolicy`, `AsOfReport` | S01-15 | the as-of harness |
| `depth_report`, `DepthRecord`, `annotation_depth`, `tertile_cuts`, `source_of` | S01-17 | the abstention report |

## Differences from S01 section 2

* `provenance.releases_behind` and `provenance.calibration_run_id` may be null (no registry; no calibration run in use). `s1c.open_world.z` and `.p` may
  be null when the open-world test is off. `S01Output` adds `case_id`, `notice` and `run`. `s1a` is absent when no text was given and `s1c` when
  ranking did not run (an earlier block stopped it; the earlier blocks stay).
* A text that yields too few terms does not stop a case that also has typed terms (S01 section 7: direct term entry stays open); the case then runs in
  the `terms` regime.
* A profile whose findings are all metadata or unresolved abstains with `UPSTREAM_ABSTAINED` and its own message (author wording).
* An input with neither case text nor HPO terms is refused when `S01Input` is built: a pydantic `ValidationError` that carries the rule text S1X-01 and no input value. There is
  no abstention record for it, because `run_step1` takes an `S01Input` and none can exist for such a form; a caller that wants an abstention for an empty form checks the two
  fields before it builds the input (VER19-015).
* `provenance.ontology_release` is the tag form (`v2026-09-01`), as in the specification's example; the index stores `2026-09-01`.

## Decisions for the owner (open constants are in `constants.OPEN_CONSTANTS`)

* **D38, DEFAULT_ASSUMED.** S01-15 is flagged "owner: publish numbers". It is built under the recommended default (a): only numbers from the as-of
  condition on the overlap-absent subset are marked publishable. The choice is `PublishPolicy`; `internal_only` marks no row publishable (a test shows
  the output changes). Every report carries the label, the decision id and the strict pair.
* The definition of `rank_stability` (share of usable draws whose top-1 disease is the top-1 of the average) is this package's: S01 names the number only.
* `DEFAULT_GUARANTEE = none`, `DEFAULT_TARGET_RANKS = (1, 2)` (the ranks `genoarch_reconcile` uses for S01 items; S01's gain is not tied to ranks), and
  `NO_CALIBRATION = "none"` (what S05 receives as run id when no calibration is used) are picks, UNVERIFIED against the consumers' owners.

## Integration shims

* `ReleaseInfo` rows stand for the release registry of S01-01 (no package yet).
* `risk_ledger_row` follows the `risk_ledger` shape of S02 section 2 (and `genoarch_reconcile`'s own abstention row); no L1 allocator or ledger consumer
  exists yet (audit finding V01 F25), so this is a shape, not a connection.
* The per-release runners and the overlap probe of the as-of harness are injected callables: the per-release index (S01-02) and the gate model (S01-13) are
  not built here.

## Tests

From the repository root, with the dev requirements installed (they include `hypothesis`; without it the property tests are skipped), one pytest process at a time:

    python -m pytest -q -p no:cacheprovider packages/genoarch_phenotyping_ext

Tests refuse network access unless `GENOARCH_ALLOW_NETWORK=1` (none needs it). Tests that need the shipped index skip when it is not built.
`GENOARCH_SPEC_DIR` (the folder that holds the stage specifications and their `S01_examples` folder) enables one more test, that the copy of the
specification's example has not drifted; a folder without `S01_examples` makes that test skip, with a sentence that names the folder it expects. To regenerate the golden file
after an approved change in behaviour, rerun the command above with `> packages/genoarch_phenotyping_ext/examples/golden_output.json` and review the diff.
