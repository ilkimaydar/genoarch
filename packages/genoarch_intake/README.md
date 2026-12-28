# genoarch_intake

The S19 intake and completeness engine beyond IMP01 (task IMP17): a YAML rule table with a safe rule engine, the intake ledger and restart plan, the
prior-variant order and the c. to g. hand-off contract, an age-to-onset-class helper, a bridge from the browser page's case file, and a synthetic case
generator with golden files. **Research use only.** Nothing here is a medical device or gives clinical advice.

It builds on the shipped contracts of `genoarch_schema` (IMP01): `CaseSpec`, `CaseIntake`, `completeness_triage`, `triage_raw`, `TriageConfig`,
`TriageResult`. Those are imported, never copied or edited. Python 3.10 syntax; no network call is made by the package or its tests.

## Run it

From `packages/genoarch_intake` (the package tests put it and `genoarch_schema` on `sys.path`, so nothing needs installing):

```python
import json
from pathlib import Path

from genoarch_intake import classify_age, convert, triage
from genoarch_intake.handoff import Handoff
from genoarch_intake.ledger import DeclineRecord, build_ledger, partition_requests, restart_plan
from genoarch_intake.priors import plan_prior_variants

doc = json.loads(Path("tests/fixtures/s19_reference/example_incomplete.input.json").read_text(encoding="utf-8"))  # SYNTHETIC, S19 reference shape
bridged = convert({"case_spec": doc["case_spec"], "case_intake": doc["case_intake"]})  # to the shipped CaseSpec and CaseIntake
case, intake = bridged.case, bridged.intake
result = triage(case, intake)  # the same bytes as genoarch_schema.completeness_triage
print("verdict", result.verdict, "requests", [r.rule for r in result.requests])
ledger = build_ledger(case, intake, result, [DeclineRecord(key="ancestry")])
open_requests, suppressed = partition_requests(result, ledger)
print("declined", [d.key for d in ledger.declined], "suppressed", [r.rule for r in suppressed])
plan = restart_plan(case, result)
print("restart from", plan.restart_from, "era outcomes", plan.era_outcomes)
print("re-interpret", [(row.rank, row.variant_id, row.priority) for row in plan_prior_variants(result.prior_variants)])
print("hand-off", [(o.variant_id, o.status, o.code) for o in Handoff().run(case, intake).outcomes])
print("onset at 3 years", classify_age("P3Y").class_id)
```

which prints (the example case is SYNTHETIC; a test runs this block and compares):

```text
verdict READY_WITH_LIMITS requests ['R10', 'R15', 'R14', 'R09', 'R18', 'R06', 'R11', 'R20', 'R17', 'R13']
declined ['ancestry'] suppressed ['R18']
restart from ['S01', 'S03', 'S04'] era outcomes {'NOT_COMPUTED': 2}
re-interpret [(1, 'V01', 'HIGH')]
hand-off [('V01', 'ABSTAINED', 'HANDOFF_NO_TRANSCRIPT_SNAPSHOT')]
onset at 3 years HP:0011463
```

Tests and checks (each package needs its own pytest call, because two packages that both have a `tests` package cannot be collected together):

```text
cd packages/genoarch_intake
python -m pytest -q                                   # the package suite
python -m genoarch_intake.equivalence                 # engine against the shipped triage, byte for byte (exit 1 on a difference)
python -m genoarch_intake.corpus CORPUS_JSON DIR      # the 177 IMP06 reference cases through the bridge
python -m genoarch_intake.synth --help                # synthetic cases and golden files
python -m genoarch_intake.onset STORE_DIR             # read-only onset scan of a local Phenopacket Store folder
```

Environment switches (all optional): `GENOARCH_ALLOW_NETWORK=1` lifts the tests' refusal of outgoing connections (no test needs it);
`GENOARCH_PHENOPACKET_STORE_DIR` names a local, read-only Phenopacket Store folder for `tests/test_onset_store.py` (skipped when it is not set);
`GENOARCH_UPDATE_GOLDEN=1` rewrites the golden files under `tests/golden/` from the current engine (review the diff before committing it).

## What is in it

| Module | What it does |
| --- | --- |
| `expr` | A small expression language for rule conditions, parsed and evaluated without `eval`, with size and depth limits and the macros exists, all, count, filter, map. |
| `table` | `data/s19_rules.yaml` (rules R01 to R20, requests, ledger, prior-variant flags), its validating loader and compiler; `TableError` lists every problem. |
| `engine` | `RuleEngine`, `triage`, `triage_raw`: the table-driven engine, byte-identical to the shipped `completeness_triage` on all examples and on seeded cases. |
| `equivalence` | The comparison run: 600 seeded cases and the 42 checks, bytes compared; a difference is a finding, not a failure to hide. |
| `synth` | Seeded SYNTHETIC cases: the 42 checks as data, pairwise rule combinations, random cases, golden files. Every case is marked SYNTHETIC. |
| `bridge` | `convert`, `convert_text`, `triage_file`: the browser page's case file (S19 reference shape, page version 1.0) to `CaseSpec` and `CaseIntake`; refusals carry a code. |
| `corpus` | Runs the IMP06 reference corpus (177 cases) through the bridge and the engine and prints counts. |
| `ledger` | `build_ledger` (answers, declines, what was done), `partition_requests` (open and suppressed), `restart_plan`, `assess_era`, the era table (`data/s19_eras.yaml`). |
| `priors` | `plan_prior_variants`: the order in which reported variants are re-interpreted, with the ground of each flag. |
| `handoff` | `Handoff`, `HandoffRequest`, `TranscriptMapper`: the c. to g. contract with S04 and F4; abstains until a transcript snapshot is supplied. |
| `onset` | `classify_age`, `classify_gestational_age`, `resolve_onset`, `not_yet_expected`: age to the HPO onset classes (`data/hpo_onset.yaml`). |

The package root exports `triage`, `triage_raw`, `RuleEngine`, `RuleTable`, `TableError`, `compile_table`, `default_table`, `load_table`, `parse`, `evaluate`,
`ExprError`, `convert`, `convert_text`, `triage_file`, `BridgeResult`, `classify_age`, `classify_gestational_age`, `resolve_onset`, `not_yet_expected` and
`OnsetResolution`. The ledger, prior-variant and hand-off modules are imported by name (`genoarch_intake.ledger`, `.priors`, `.handoff`).

## What this does not do

- It makes no clinical judgement: no diagnosis, no variant classification, no advice. The order of re-interpretation ranks work, it says nothing about a variant.
- It has no browser form: the page is IMP06. This package only reads the file the page writes.
- It has no Phenopacket exporter. The onset scan only reads a local Phenopacket Store sample, prints counts and copies nothing.
- It makes no tracker edits and no Drive, GitHub or Hugging Face changes, and pushes nothing.
- It has no transcript mapper and no liftover. The c. to g. contract is an interface; with no snapshot it abstains.
- It does not compute the technology-driven restart (2a): the era table has no verified boundary year, so that outcome is reported as not computed.
- It does not add a restart for family history added since a test: S19 has no field for it.
- It does not read real patient data. Every example, fixture and generated case is SYNTHETIC.

## UNVERIFIED and owner decisions

- Every boundary year of the era table (none was found). The trigger itself is verified: Austin-Tse et al. 2022, Table 2 (PMC8993917), read through Europe PMC on 2026-12-23.
  The reading that the trigger applies to the five sequencing-based methods only is mine.
- Eleven of the 22 HPO onset windows are definition-stated; the other eleven are my picks, and so are the inclusivity of each limit, the year length of
  365.25 days and the month as one twelfth of a year. 12 percent of the age onsets in the local Phenopacket Store sample sit on a window limit. The HPO release of
  2026-09-01 was not available locally; the releases of 2026-06-23 and 2026-12-09 have the same definitions.
- The restart stage order (2a, S01, S03, S04), the order of prior-variant re-interpretation and the answer classes of the ledger are picks of this package.
- The shape of the transcript snapshot and of the mapper has not been agreed with S04 or F4.
- A derived `case_id` (letters only, from the F1 reference), the default `requested_stages` of `["case_intake"]`, and `nocall` as the proband call of a variant
  are the bridge's choices. Duplicate phenotype terms are refused, not merged.
- PyYAML is a runtime dependency of this package (the rule table is YAML); the brief had it as tooling only. Owner decision.
- Python 3.10 itself was not available; the 3.10 syntax check is a grammar check made with `ast` on a newer interpreter.
- The golden files hold on other Python versions only by design (the generator draws only `random.Random(seed).random()`); it was run on one version.

## Packages

pydantic 2.14.4 (pydantic-core 2.50.5), PyYAML 6.0.5, and for tests pytest 9.2.0, hypothesis 6.177.3, jsonschema 4.26.0 (used by `genoarch_schema`), ruff 0.17.8;
Python 3.13 was used to run everything. `pyproject.toml` asks for pydantic 2.5 or later, PyYAML 6 or later and `genoarch-schema`.
