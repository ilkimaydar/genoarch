# genoarch_release_gate

The leftovers of spec SL10 (quality assurance and release management) that `genoarch_qa` does not hold: the two-approver rule for changing a golden value, the coverage report for R1 rows without a test, the T3 replay wiring with the R0 integrity check, the own-source overlap library with the leakage record builder, the full release-note generator, a model and index registry, and the Phase B target registry with its event corpus.

Research use only. Nothing here gives a diagnosis, a treatment, a dose or a clinical result, and every fixture is invented. A green result says that the registered checks could be measured and were met. It does not say that an output is right.

The package opens no connection, reads no clock and uses no random number. Dates, replays and licence rows are arguments or fixtures. Two parts carry a LICENCE flag (the model registry, task 10, and the Phase B label sources, task 13): their licence data is read from a fixture and stays `UNVERIFIED`.

## Gap check first

`genoarch_qa` (built earlier as IMP18) already holds the 132-criterion registry, the verdict engine, the golden schema and comparison, the abstention-code map, the leakage record and its gate rule, the headline-pair and release-note lint, "Numbers that moved", and a T1 runner. This package imports those and builds only what was missing. The task-by-task table is in `docs/impl/IMP59/gap_check.md` (repository root) and is held by `tests/test_public_api_and_gap_check.py`.

| SL10 task | Pool id | Status here | What is new |
| --- | --- | --- | --- |
| 1 Criterion registry and verdict engine | SL10/1 | BUILT_IN_R12, leftovers built | two-approver default (`approval.py`, D-SL10-3), coverage report (`coverage.py`, D-SL10-8). Registry rows that `genoarch_qa` lists as missing (the SF specs, SL specs other than SL10, S16 to S22, and the specs still running) are NOT BUILT. |
| 2 Golden schema and compare | SL10/2 | BUILT_IN_R12, leftover built | the same approval default. The abstention map stays partial until the owner picks the open pairs (V01 F15, theme TH13). |
| 3 T1 runner | SL10/3 | BUILT_IN_R12 | no change. Bindings for further spec folders are NOT BUILT: each needs that spec's own scripts read first. |
| 5 T3 replay and R0 integrity | SL10/5 | BUILT (`t3.py`) | replay wiring by injection, the `S08-a` measurement, the R0 integrity check. |
| 6 Release-note generator | SL10/6 | BUILT (`release_notes.py`) | every section of the notes, with the lint; the Changed section has one line per changed pin (a stage version or model revision is listed when the caller carries it as a pin). The approved notice text (A9) is a parameter; none is built in. |
| 8 Leakage guard, overlap library | SL10/8 | BUILT (`overlap.py`) | overlap flags, strata, the within-disease contrast, per-stratum ECE, the record builder, the quote decision (D-SL10-4, D-SL10-2). |
| 10 Model and index registry | SL10/10 | BUILT (`model_registry.py`), LICENCE flag | versions, aliases, lineage, promotion and rollback rules, the first entry. |
| 13 Phase B targets and event corpus | SL10/13 | BUILT (`phase_b.py`), LICENCE flag | seven target rows, the corpus builder, the readiness table. |

Left out on purpose: fetch scripts, canaries and the PhEval runner (live services or model runs), SBOM, signing and Zenodo, and every network or model step.

## Install and run

The package sits beside `genoarch_schema`, `genoarch_dag`, `genoarch_qa` and `genoarch_resources` and imports them. From the repository root, without installing anything:

```sh
export PYTHONPATH=packages/genoarch_release_gate:packages/genoarch_schema:packages/genoarch_dag:packages/genoarch_qa:packages/genoarch_resources
python -m genoarch_release_gate.worked_example packages/genoarch_release_gate/examples/release_candidate.synthetic.json
```

Or install in order, with the siblings first: `pip install -e packages/genoarch_schema -e packages/genoarch_dag -e packages/genoarch_resources -e packages/genoarch_qa -e "packages/genoarch_release_gate[test]"` (this install was not run in this session, so it is UNVERIFIED; the tests and the example above use the path setup).

Tests (pytest, with hypothesis for the property tests; every test runs with outgoing connections refused):

```sh
python -m pytest -q -p no:cacheprovider packages/genoarch_release_gate
```

One test compares the package's copies of the SL10 examples with the spec files. It is skipped unless `GENOARCH_SPEC_DIR` names the folder of the stage specs, and it never writes there.

## Worked example

`examples/release_candidate.synthetic.json` is one invented release candidate (it carries `synthetic_notice`, and `tools/build_example.py` regenerates it byte for byte: `python tools/build_example.py --check`). The command above prints seven sections, and `examples/worked_example.golden.txt` holds the expected text (its first line is `SYNTHETIC, not a real person`). A test compares the two byte for byte on both supported interpreters.

1. **Decisions.** The four owner decisions in use, each labelled `DEFAULT_ASSUMED`, and the settings object that holds them.
2. **Golden comparison.** The R0 integrity check reproduces. Case SYN-014 is identical, SYN-021 changed because of a data pin. An update with one approver is refused as `SNAPSHOT_UNAPPROVED`; with two it is approved. The T3 cohort of 20 replays is identical, so `S08-a` passes.
3. **Leakage guard.** Own-source overlap per slice, the strata, the within-disease difference, ECE per stratum, and the quote decision under both values of D-SL10-4.
4. **Model registry.** Seed, promote, a promotion refused for an unresolved licence class, a second promotion, a rollback.
5. **Phase B.** Seven rows, each with `claims allowed False` because the label licences are `UNVERIFIED`. Three records are refused with a code (label not after the as-of date, no evidence timestamp, unknown row).
6. **Verdict.** The gate abstains (`ABSTAINED_NO_DECISION`) with the exact message of SL10 section 5, because one criterion has no valid measurement. That is not a test failure.
7. **Release notes.** The full notes, then the lint result. The lint reports `RUO_NOTICE_UNSET`, because the approved notice text is not supplied.

The stand-in replay in this example hands back each recorded output, so the T3 cases reproduce by construction (an **integration shim**, see below). The tests change one output to show a mismatch.

## Public API

| Name | Module | What it does |
| --- | --- | --- |
| `GateSettings`, `DEFAULT_SETTINGS`, `DECISIONS`, `DEFAULT_ASSUMED` | `constants` | the owner decisions as one frozen settings object, the table of them, and the label |
| `digest`, `with_prefix` | `hashing` | one SHA-256 over canonical JSON through `genoarch_dag` (bare hex; the `sha256:` prefix only at the edge) |
| `judge_update`, `approve_update`, `distinct_approvers`, `changes_approved`, `ApprovalOutcome` | `approval` | the two-approver rule over `genoarch_qa`'s golden update checks |
| `coverage_report`, `registry_for_gate`, `CoverageReport` | `coverage` | R1 rows with and without a test, and the registry the gate evaluates under D-SL10-8 |
| `CaseRow`, `IndexRow`, `overlap_flags`, `mantel_haenszel_difference`, `ece`, `deletion_units`, `reference_date`, `declared_from`, `overlap_label`, `build_leakage_record`, `quote_decision`, `QuoteDecision` | `overlap` | the own-source overlap library and the record builder |
| `refusing_replay`, `replay_case`, `run_t3`, `t3_measurement`, `T3Report`, `r0_integrity`, `manifest_digest`, `delta_with_integrity`, `attribute_cases`, `synthetic_t3_case`, `ReplayUnavailable` | `t3` | T3 replay by injection, the `S08-a` measurement and the R0 integrity check |
| `ModelRegistry`, `ModelVersion`, `LicenceRow`, `Lineage`, `GoldenAcceptance`, `PromotionResult`, `RegistryError`, `seed_first_entry`, `FIRST_ENTRY_NAME` | `model_registry` | versions, aliases, promotion and rollback, with coded refusals |
| `PHASE_B_ROWS`, `PhaseBRow`, `UNSET`, `LabelSource`, `EventRecord`, `Corpus`, `build_corpus`, `Readiness`, `readiness`, `readiness_table` | `phase_b` | the Phase B target rows, the event corpus and the readiness table |
| `NotesInput`, `EarlierRelease`, `render_release_notes`, `lint_notes` | `release_notes` | the full release notes and their lint |

`worked_example.run(data, settings)` returns the report text that the command prints.

## Owner decisions built as defaults (`DEFAULT_ASSUMED`)

SL10 section 10 leaves these to the owner, who has not decided them. Each is built as the spec's recommended default, lives in `GateSettings`, and has a test that shows another value changes the output.

| Decision | Setting | Built default | Another value |
| --- | --- | --- | --- |
| D-SL10-2 reference-date rule | `reference_date_rule` | `earliest` | `print_date`, `first_release` |
| D-SL10-3 who may change a golden value | `min_approvers` | 2 (owner plus a second reviewer, never in the commit under test) | any integer of 1 or more |
| D-SL10-4 quoting Step 1 accuracy before E0b | `accuracy_before_e0b` | `allow_labelled` | `block` |
| D-SL10-8 R1 rows without a test | `r1_without_test` | `no_row_without_test` | `accept_without_test` |

The release-note wording review (A9) has no decision id; the notice text is a parameter.

## Integration shims

- **integration shim, replay stand-in.** The worked example passes a replay function that returns each case's recorded output. The default replay refuses. Wire a real one (`genoarch_dag.replay` or `genoarch_replay.ReplayGate`) through the `replay` argument of `run_t3`.
- **integration shim, release delta.** The example's release delta is a mapping in the shape of S08's release-delta report, and its `integrity` value is replaced by the measured R0 integrity (`delta_with_integrity`). It is not produced by `genoarch_routing`, which this package does not import.
- **integration shim, test paths.** `conftest.py` puts the sibling packages on `sys.path`, as the other packages do, so the tests run without installing.

## Spec conflicts and open themes

- `genoarch_qa/golden.py`, `apply_update` and `update_refusals`: `min_approvers` defaults to 1. SL10 section 10, D-SL10-3: "Default: owner plus second reviewer, never in the commit under test." This package passes 2 through `GateSettings`; the patch note proposes the same default in `genoarch_qa`.
- Abstention codes (theme TH13) and V01 F15 are open: `genoarch_qa`'s map has 12 pairings and raises `UNMAPPED` for the rest. Not changed here.

## Limits

- The E0 definitions (overlap flag, Mantel-Haenszel difference, ECE with 15 bins) were read from the E0 audit and its metrics script and written again here. Equality with E0's numbers on the real data was not checked (UNVERIFIED), because no real data is used.
- How MLflow names its own versions and aliases was not read. Only SL10's wording is followed, and the refusal codes are this package's own.
- The Phase B minimums are the numbers of the SL10 section 5 table; the end-to-end minimum is `UNSET`, as in the spec. Label sources are never read from a service.
- PB-S12's three minimums (300 compounds, 50 actives, 50 inactives) are the per-target gate of S12: they must hold for the corpus totals and for every target group (`EventRecord.target_id`). A group under any of them gives `STRATA_BELOW_MINIMUM`, one event with no target, or none recorded at all, gives `STRATA_UNSET` (it belongs to a group nobody can see), and the note counts groups and never names one. The S09 mechanism-class and S10 strata still read `knowledge_maturity`; they have no field of their own yet (VER20-15).
- Phase B `claims_allowed` is always false here. A licence row is never marked verified by this package.
