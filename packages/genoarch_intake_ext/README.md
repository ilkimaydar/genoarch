# genoarch_intake_ext

The leftovers of the S19 case intake step (R13-05, IMP54): a mapper for the c.-to-g. hand-off contract, a gene-symbol guard, the `UDPINT` code system,
the consumer adapters for S01, S02 and 2b, S03, S04 and S08, the L4 adapter, and a CI job plan for the Phenopacket validator. It sits on top of
`genoarch_schema` (models, rule inputs) and `genoarch_intake` (rule table, ledger, priors, hand-off, onset helper, synthetic generator), which it imports and
never copies. **Research use only.** Every output is a rule result for a researcher to read: not a probability, not advice about any person, and not a claim
that an intake is correct. Version 0.1.0, Python 3.10 or newer, built and tested offline; no function opens a connection or reads a clock.

Specification: `S19 - Case intake and completeness triage.md` (sections are cited in the code). The interface rows are the IFC01 contract table and the IFC04
themes TH17 and TH21 (file names only; those files are not part of the repository).

## Run it

`examples/example_incomplete.synthetic.json` is one invented case (it carries `synthetic_notice`, and every name in it is a placeholder). From this folder,
with the sibling packages on the path (nothing is installed):

```bash
PYTHONPATH=.:../genoarch_schema:../genoarch_intake:../genoarch_annotate:../genoarch_interop \
  python -m genoarch_intake_ext assess examples/example_incomplete.synthetic.json
```

That prints the whole assessment as canonical JSON; `examples/example_incomplete.golden.json` holds the same bytes and a test fails if they differ. The short
script below reads the same file and prints the parts worth looking at. The block after it is its output, and `tests/test_readme.py` runs the script and compares.

```python
import json
from pathlib import Path

from genoarch_intake_ext import assess_document

form = json.loads(Path("examples/example_incomplete.synthetic.json").read_text(encoding="utf-8"))
result = assess_document(form)
print("verdict:", result.verdict)
for outcome in result.handoff.outcomes:
    print("hand-off", outcome.variant_id, outcome.status, outcome.key or outcome.code)
print("S03:", result.s03.abstention.code if result.s03.abstention else result.s03.ancestry_source)
print("S02 coverage unknown:", [item.test_id for item in result.s02.coverage_unknown])
print("suppressed by a recorded decline:", result.suppressed_request_codes)
print("restart from:", result.restart.restart_from)
print("next-evidence items:", len(result.next_evidence.items), "first:", result.next_evidence.items[0].detail)
top = result.reinterpretation[0]
print("first reinterpretation row:", top.variant_id, top.rank, top.priority)
print("assumptions:", [(row.setting, row.value) for row in result.assumptions])
```

```text
verdict: READY_WITH_LIMITS
hand-off V01 MAPPED 1-61-A-C
hand-off V02 MAPPED 2-331-C-A
hand-off V03 ABSTAINED HANDOFF_LIFTOVER_NEEDED
S03: ADAPT_ANCESTRY_FROM_LAB_UNMAPPED
S02 coverage unknown: ['T02']
suppressed by a recorded decline: ['ASK_PARENTS']
restart from: ['S01', 'S03', 'S04']
next-evidence items: 11 first: ASK_COVERAGE:T02: S02 abstains on candidate-gene coverage; negatives not exclusions
first reinterpretation row: V01 1 HIGH
assumptions: [('ancestry_from_lab', 'REFUSE'), ('other_universe_lists', 'ALL'), ('s05_new_values', 'PROPOSE'), ('udpint_status', 'PROJECT_OWNED'), ('validator_placement', 'CI_ONLY')]
```

Reading it: the intake is usable with limits (READY_WITH_LIMITS). The two c.-form variants map to keys through the annotation step's transcript mapper, using the
embedded SYNTHETIC reference; the third is a g.-form on another assembly and abstains. The ancestry statement came from a laboratory report and S03 has no
matching word, so the adapter abstains instead of guessing. One request is held back because the form records a decline. The restart plan names the stages
that a re-run would start from. The era table is not computed, because no boundary year in it is verified.

## What is in it

| Module | What it does | Spec |
|---|---|---|
| `assessment` | `assess` and `assess_document`: one pass from a case and an intake to an `IntakeAssessment` (verdict, the five feeds, L4 items, suppressed requests, restart plan, reinterpretation rows, hand-off report, stamped assumptions). `assessment_text` is canonical JSON; `assessment_digest` its `sha256:` hash. `assess_document` reads only a form that carries `synthetic_notice`; use `assess` for any other input. A `case_spec` or `intake` that breaks the schema (or a form with no `case_spec`) gives a HOLD with the code HOLD_SCHEMA, the field paths of the shipped triage and no value; every feed abstains with ADAPT_INTAKE_HELD (a bad `declines` entry still raises). | S19 sections 2, 4, 5 |
| `policy` | `AdapterPolicy`: the five owner choices in one frozen object (`DEFAULT_POLICY` holds the defaults); `assumptions()` stamps each as DEFAULT_ASSUMED with its decision id. `AdapterAbstention` carries a fixed code and a fixed message. | S19 section 10; TH17, TH21 |
| `s01` | `to_s01`: term list with excluded flags, universe word, context flags (R04 thin-phenotype travels beside the terms). `findings` builds `genoarch_phenotyping.Finding` rows. | S19 section 2 feeds; IFC01-S01TERMS, S01UNIV |
| `s02` | `to_s02`: declared build and sex, test ids with unknown coverage (the S02 code `COVERAGE_UNKNOWN`), and `SB1ThinTest` rows (a shim). `declared_for_s02` builds `genoarch_variants.Declared`. | S19 sections 2, 7; IFC01-S02FEEDS, S02COV |
| `s03` | `to_s03`: ancestry source word, family block, prior negative test ids. `ancestry_for_s03` builds `genoarch_annotate.inputs.Ancestry`. | IFC01-S03ANC |
| `s04` | `to_s04`: one prior-report row per prior test (`S04PriorReport`, a shim: S04 has no input slot for them). | IFC01-X_S19S04 |
| `s08` | `to_s08`: the watch baseline. `trigger_events` turns it into trigger events through `genoarch_routing.triggers.make_event`; the date is an argument. | S19 section 4.2; SB7 8h |
| `l4` | `to_next_evidence`: open requests as next-evidence items, HIGH then MEDIUM then LOW, each with the effect of leaving it open. `merge_before_assays` puts them before assay items. `to_s05_model` builds the S05 model, or abstains while S05 does not accept source S19. | S19 section 5; TH21 |
| `mapper` | `AnnotateTranscriptMapper`: the c.-to-g. mapper the hand-off contract was waiting for, over `genoarch_annotate`. `snapshot_for`, `key_to_hgvs_g`. | S19 task 5 |
| `allowlist` | `GeneAllowList`, `screen_genes` (paths only, never values) and `guarded_triage`: a gene token outside the list gives HOLD_SCHEMA without echoing it. | S19 section 7 |
| `udpint` | The local `UDPINT` method code system (16 codes), the method-to-status table, `code_system_document`, `publish_text`, and `data/udpint.json`. No OBI identifier is written. | S19 sections 3, 4.4 |
| `ci_job` | `plan_job` and `run_job`: which files a CI validator job would check, with digests, and one verdict per file from an injected runner. The validator itself is never imported. | S19 section 3 |

Public names are the 24 in `genoarch_intake_ext.__all__`; the functions that build another package's class (`findings`, `declared_for_s02`,
`ancestry_for_s03`, `to_s05_model`) and the job and code-system helpers (`plan_job`, `run_job`, `code_system_document`, `publish_text`) are imported from their
module. The `genoarch_phenotyping`, `genoarch_variants`, `genoarch_reconcile` and `genoarch_routing` packages are imported only inside the functions that need
them, so they must be on the path only when those functions run.

## Status of the S19 pool tasks

| Task | Status | Where |
|---|---|---|
| 1 Models and schemas | BUILT_IN_R12 | `genoarch_schema` (`CaseIntake`, `TriageResult`; see spec conflicts) |
| 2 Code systems, gene allow-list | PARTIAL: `UDPINT` and the allow-list guard built here, DEFAULT_ASSUMED D-S19-4; the OLS search and the HGNC list are NOT BUILT | `udpint`, `allowlist` |
| 3 Rule engine | BUILT_IN_R12 | `genoarch_intake` |
| 4 Ledger and restart | PARTIAL_IN_R12; the technology-era boundary years are NOT BUILT (UNVERIFIED, D-S19-6) | `genoarch_intake` |
| 5 Prior-variant flags, c.-to-g. contract | PARTIAL_IN_R12, completed here with the mapper (SYNTHETIC reference only) | `mapper` |
| 6 Age-to-onset helper | BUILT_IN_R12 | `genoarch_intake.onset` |
| 8 Validator job in CI | PARTIAL: the job plan is built (DEFAULT_ASSUMED D-S19-5); the workflow file is a proposed diff | `ci_job`, `docs/impl/IMP54/PATCH_NOTES.md` |
| 9 L4 adapter | BUILT under the default TH21; the S05 edit is a proposed diff | `l4` |
| 10 Consumer adapters | BUILT; contract tests run against the real consumer classes where they exist | `s01` to `s08` |
| 11 Tracker and spec edits | PARTIAL: proposed rows and text only; no tracker was written | `docs/impl/IMP54/` |
| 14 Generator and golden files | BUILT_IN_R12 (`genoarch_intake.synth`); this package adds one golden assessment | `examples/` |

## DEFAULT_ASSUMED choices

All five sit in `AdapterPolicy` (`policy.py`), are stamped into every assessment, and each has a test showing that the other value changes the output.

| Setting | Default | Other value | Decision | Effect of the other value |
|---|---|---|---|---|
| `ancestry_from_lab` | `REFUSE` | `AS_UNKNOWN` | TH17 | S03 gets the word `unknown` instead of an abstention |
| `other_universe_lists` | `ALL` | `REFUSE` | TH17 | a list other than OMIM alone is refused instead of mapped to `all` |
| `s05_new_values` | `PROPOSE` | `REFUSE` | TH21 | no intake items are offered to the reconciliation step |
| `udpint_status` | `PROJECT_OWNED` | `OWNER_UNDECIDED` | D-S19-4 | the published code-system text says the owner has not decided |
| `validator_placement` | `CI_ONLY` | `NOT_USED` | D-S19-5 | the job plan abstains and lists no file |

## Integration shims

| Shim | Why | Replace when |
|---|---|---|
| `s02.SB1ThinTest` | `genoarch_variants` has no `ThinTest` class | S02 gains the class (SB1 section 2b names its fields) |
| `s04.S04PriorReport` | `genoarch_evidence` has no prior-reports input slot | S04 adds the slot |
| `l4.S19NextEvidence` | the S05 `NextEvidence` model does not list source `S19` (its kind list already holds `intake_item`) | the S05 edit in `PATCH_NOTES.md` is applied |

## What this does not do

- It does not decide what an intake means for a person. Output is a rule result for a researcher; nothing here is a clinical statement.
- It does not call a service. No OLS search, no HGNC download, no OBI lookup, no phenopacket-tools run: the validator is only planned, and a test checks that
  the module imports no validator.
- It does not read a report, a file inventory or free text. Fields are coded; unknown is a value.
- It does not lift coordinates between assemblies, check an HGVS string against a real transcript set, or use a real transcript snapshot. The mapper works on
  the snapshot it is handed; the only one in this folder is SYNTHETIC.
- It does not write the Phenopacket exporter or importer (task 7), the browser form (task 12), the compliance review (task 13), the field help (task 16) or
  the panel-masking simulation (task 17).
- It does not edit S05, the CI workflows, the Makefile or the tracker. Those are proposed diffs in `docs/impl/IMP54/PATCH_NOTES.md`.
- It is not calibrated: `calibration` stays `NOT_CALIBRATED_V0`, and `IntakeAssessment.calibration` carries that label in every assessment (copied from the shipped triage result; no other value is accepted).

## UNVERIFIED and owner decisions

- The era table has no verified boundary year, so `era` outcomes stay NOT_COMPUTED (D-S19-6, clinician review). Nothing here fills them in.
- The ancestry word table (`DECLARED_SELF` to `self`, `NOT_DECLARED` and `DECLINED` to `unknown`) follows the IFC01 sketch; the sketch itself is UNVERIFIED.
- The coverage words are passed through unmapped; no table from S19 coverage words to SB1 coverage kinds exists.
- A runner exit code of 0 is read as PASSED. That is an assumption about the validator, not a read of its documentation.
- The `UDPINT` licence is UNVERIFIED (D-S19-4). No OBI identifier appears anywhere in the code system, because none was read.
- The method words `EXOME`, `GENOME_SHORT_READ`, `RNA_SEQ` and `METHYLATION` are paired with the five OBI classes the spec reports as found; the pairing is
  mine. The case model has no array-CGH word, so `CMA` takes the status of the errored array-analysis query, although the spec also lists an array CGH class.
- Agreement of the mapper with S04 and F4 normalisation is UNVERIFIED; the reference used here is invented.
- Owner decisions the defaults stand in for: D-S19-4, D-S19-5, D-S19-6, TH17, TH21, and the S05 edit of task 9.

## Spec conflicts found

| Where | One side | Other side |
|---|---|---|
| S19 section 2 and `genoarch_schema` | the output object is called `S19Output` | the package calls it `TriageResult` |
| S19 section 2 and `genoarch_schema` | `CaseSpec` stays unchanged and prior tests sit in the sibling `CaseIntake` | the shipped `CaseSpec` already holds `prior_tests_status` and `prior_tests` |
| S19 section 2 feeds and the S01 package | feeds give counts and flags | S01 takes term lists, so `s01` builds them |
| S19 section 2 and S04 | S19 feeds S04 prior reports | S04 has no slot for them |
| S19 section 5 and S05 | kind `intake_item`, source `S19` are proposed values | the S05 kind list has the kind, the source list lacks S19 |
| S19 section 4.1 R04 and S01 | fewer than 3 terms is a limit | S01 section 5 abstains when 1a yields fewer than 2 terms |
| Build words | the case model spells the third build `T2T_CHM13`, and `CaseSpec.assembly` holds GRCh37 and GRCh38 only | S02 spells it `CHM13` (IFC04 TH05 puts the one map at S02) |

## Packages

Imported by this package: `genoarch_schema`, `genoarch_intake`, `genoarch_annotate`, `genoarch_interop` at import time; `genoarch_phenotyping`,
`genoarch_variants`, `genoarch_reconcile`, `genoarch_routing` lazily. Third party: `pydantic` 2.14.4 (2.5 or newer is required). Tested on Python 3.12.3 and
3.13.18. The tests refuse network connections unless the environment sets `GENOARCH_ALLOW_NETWORK=1`; no test needs it, and no test reads the plan folder.

Tests, from the repository root (the package's own `conftest.py` sets the paths):

```bash
python -m pytest -q -p no:cacheprovider packages/genoarch_intake_ext
```

`tests/make_fixtures.py` regenerates the SYNTHETIC reference and the example files byte for byte (`python -I tests/make_fixtures.py` from this folder).
