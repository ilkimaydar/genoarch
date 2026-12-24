# genoarch_qa

The release-1 slice of the quality gate described in spec SL10 (Genoarch Undiagnosed Disease Platform). It holds the criterion registry for
stages S01 to S15 and the gate's own rows, the verdict engine with SL10's exact rules, golden-case comparison, an abstention-code map, the
leakage record and its gate rule, wording checks for headline figures and release notes, a runner over the stage specs' own synthetic
examples, and a generator for the "Numbers that moved" section of release notes.

Research use only. Nothing here gives clinical advice, and every fixture is invented. A green result means a release candidate met the
registered acceptance criteria that could be measured; it is not a statement about patients.

## Install and run

The package sits beside `packages/genoarch_schema` (typed contracts and canonical hashing) and imports it.

```sh
# without installing: put both package folders on the path
export PYTHONPATH=packages/genoarch_qa:packages/genoarch_schema
python -m genoarch_qa --help

# or install both, schema first (the tests need pytest, hypothesis and jsonschema: the `test` extra)
pip install -e packages/genoarch_schema -e "packages/genoarch_qa[test]"
```

The package imports only pydantic and `genoarch_schema`. The T1 runner runs the stage specs' own example scripts, which import numpy and scipy (and
jsonschema for S09); the environment that runs `t1` must have them, or the rows that need them are NOT_RUN with a note, never PASS.

Commands (each reads files and prints; none uses the network, and none writes into a spec directory):

| Command | What it does |
| --- | --- |
| `validate FILE` | validates a gate verdict, golden manifest or leakage record file against its typed contract and prints the rule ids that fail |
| `t1 SPEC_DIR [--target R1\|R2]` | runs the T1 runner over the spec-owned examples and prints the gate verdict and the PASS, FAIL and NOT_RUN counts |
| `headline FILE...` | finds a headline figure (disease top-1 0.613, gene top-1 0.658) that is not beside its strict sibling (0.232, 0.305) |
| `registry-sync SPEC_DIR` | checks every registry quote against the spec text and reports a missing quote or a changed spec |
| `numbers-moved OLD NEW REGISTER` | prints the "Numbers that moved" section for two golden manifests and a numbers register |

## A runnable example

`tests/test_readme.py` runs this block and compares its output with the block after it.

```python
from genoarch_qa import Measurement, evaluate, load_registry

registry = load_registry()
pins = {"hpo": "release B (synthetic)"}
measurements = [
    Measurement(criterion_id="S04-A1", status="PASS", measured="mismatch only at point 6", pins=pins),
    Measurement(criterion_id="S04-A2", status="FAIL", measured="103 of 104", pins=pins),
]
verdict = evaluate(registry, "R1", "R1-example", pins, measurements)
print(verdict.verdict, len(verdict.rows))
print([row.criterion_id for row in verdict.rows if row.status == "FAIL"])

only_one = evaluate(registry, "R1", "R1-example", pins, measurements[:1])
print(only_one.verdict)
print(only_one.message)
```

```text
HOLD 108
['S04-A2']
ABSTAINED_NO_DECISION
Release not decided: criterion S01-A1 has no valid measurement on this candidate (NOT_RUN). No release was declared and the previous release stays current. This is not a test failure.
```

A criterion with no measurement is NOT_RUN, so the second candidate is not decided; the first has a failing blocker, so it is held.

## The verdict rules

SL10 section 2: HOLD for a failing blocker or a golden change nobody can attribute (HOLD wins), ABSTAINED_NO_DECISION for a NOT_RUN blocker, an
unallowed BLOCKED row or a measurement taken on other pins (PIN_DRIFT), RELEASE otherwise. The abstention message is the exact SL10 section 5
sentence. Where SL10 is silent the rules module chooses the safer reading; these four choices are for the owner to confirm:

1. A FAIL on a `fail_closed` or `blocked_allowed` row also holds the release (SL10 names only the blocker).
2. A NOT_RUN on a `fail_closed` or `blocked_allowed` row abstains (the example file's RELEASE rule reads "no NOT_RUN or unallowed BLOCKED row").
3. A `report_only` row never changes the verdict, except that a stale measurement (PIN_DRIFT) abstains, because that clause has no class qualifier.
4. BLOCKED is allowed only on a `blocked_allowed` row.

The engine also turns two situations into NOT_RUN rather than a guess: a criterion whose threshold is UNSET in the registry cannot be judged
(OWNER_INPUT_MISSING), and a measurement with pins unlike the candidate's is voided (PIN_DRIFT). A threshold edited in the same change as the
code under test, or two tags of one resource in one evaluation, makes the gate refuse to decide (`gate_refusals`, SL10 section 7).

## The registry

`genoarch_qa/data/criteria.json` holds 132 criteria: S01 to S15 acceptance criteria as the specs state them, one `STEP-*` row for each sub-step
that has no test yet (NOT_RUN until a test exists, SL10 D-SL10-8), and SL10's own rows. Ids and thresholds are copied from the specs; a
threshold the spec leaves open is UNSET with the reason; where a spec gives no id the registry derives one and says so (`id_source`). The
file is built by `tools/build_registry.py SPEC_DIR`, which cuts each quoted threshold out of the spec by literal markers, and `registry-sync`
repeats the check, so a spec that changes after the build shows up as a missing quote or a changed hash. Class and release-target readings
that the spec does not state are recorded in `class_basis`.

## Golden comparison

A golden case is compared in two steps (SL10 section 4.1): the canonical-JSON hash of the output first, then the case's per-field rules.

* `exact`: the canonical JSON of the actual value equals the expected one, so 1 and 1.0 are the same value and `true` and 1 are not.
* `abs_tol`: both are finite numbers and `abs(actual - expected) <= abs_tol` in binary floating point, with no epsilon. The boundary is
  inclusive; a value one ulp over fails. A boolean is not a number. A number too large to compare fails instead of raising.
* `rank_set`: the same set of items in any order; a repeated or missing item fails.

A path missing from the output fails every rule. An update of an expected value is an explicit call (`apply_update`) that names the approvers
and the reason, and refuses to run in the commit that holds the code under test (D-SL10-3); the number of approvers it requires
(`min_approvers`, default 1) is the owner's decision. A changed output is attributed to a data pin, code, model, calibration or nothing
(`attribute_change`, over the S08 release delta); nothing means HOLD.

## Leakage record and wording

* `LeakageRecord` carries SL10 section 8.2 items 1 to 5. Its stored guard result must equal the one its contents give. A record that does not
  declare items 1 to 4 and add the overlap and no-overlap strata is LEAKAGE_UNSTRATIFIED, which abstains with the exact message. A golden case
  marked `accuracy` needs a record that allows an accuracy claim, or the leakage row fails.
* `check_headline_pair` (text files) finds a headline figure without its strict sibling of the same metric within a window of characters, or
  without a label saying which kind of number it is (decision D-130; SX1 17e).
* `lint_release_notes` checks release-note text for the approved research-use-only notice, no other research-use-only wording, the pinned HPO
  version and date, and the required headings. The approved notice is a parameter: spec A9's notice is a draft awaiting legal review, so none
  is built in and the lint reports RUO_NOTICE_UNSET (NOT_RUN, OWNER_INPUT_MISSING) until the owner supplies it.

## The T1 runner

`python -m genoarch_qa t1 SPEC_DIR` runs the reference functions the stage specs ship with their synthetic examples, in a throwaway copy of each
example folder (`python -I -B`, a minimal environment, low priority, a time limit), so the spec directory is never written to; it then builds
a gate verdict. Ten criteria have a binding (S03-A1, S03-A2, S04-A1, S04-A2, S09-AT1, S13-2, S14-AT1, S15-ACC1, S15-ACC2, S15-FALSE-REFUSALS).
A binding that cannot cover the whole criterion reports NOT_RUN with a note, never PASS. PASS here means that the spec's reference function
reproduces the criterion on the spec's own invented example, not that production code was validated. Every other criterion is NOT_RUN, so a
blocker verdict is ABSTAINED_NO_DECISION until real measurements arrive. The fixtures are not tuned to pass.

## Release notes

`render_numbers_moved(old_manifest, new_manifest, register, causes)` writes one sentence for each registered number whose expected value
moved: the old and new value, the as-of label, the cause, and whether the old number may still be quoted. The output is sorted and
byte-stable.

## Tests

```sh
cd packages/genoarch_qa
python -m pytest tests -q                                 # unit, property, golden-file and hygiene tests; no network
GENOARCH_SPEC_DIR=/path/to/plan/stages python -m pytest tests -q   # adds the tests that read the spec-owned examples
GENOARCH_QA_REGEN=1 python -m pytest tests/test_golden_files.py    # rewrites the golden files; read the diff, record approver and reason
python tools/selfcheck.py                                 # seeded-mutation self-check (minutes; run it under nice, with a log)
```

Every test refuses outgoing connections. Each package needs its own pytest call (two packages that each have a `tests` package cannot be
collected in one session). `tools/selfcheck.py` changes one rule at a time in a temporary copy (a threshold off by one, a status mapped to the
wrong verdict, a check dropped) and runs the suite; a mutant that leaves the suite green is a rule no test pins down, and the script lists it.

## What this does not do

* No CI wiring: nothing here edits a workflow, a Makefile or a requirements file (see `docs/impl/IMP18/PATCH_NOTES.md`).
* No live canaries: no scheduled or networked check of a running service.
* No T2 or T3 fetching: golden cases of those tiers are typed and compared, but nothing downloads a Phenopacket Store tag or replays an as-of date.
* No SBOM, no signing, no Zenodo deposit.
* No registry rows for the SF and SL specs other than SL10, or for S16 to S22, and none for the acceptance criteria of the specs still running
  when the registry was read (F1 to F6, 16, 17): those appear as `STEP-*` rows that stay NOT_RUN.
* The abstention-code map holds only the twelve pairings a source gives; every other stage code is UNMAPPED and raises (V01 F15 is open).
* No approved research-use-only notice is built in.
* Python 3.10 syntax is checked with `ast`; the tests ran on a newer Python only.
