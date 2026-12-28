# genoarch_schema

Shared typed contracts for the Genoarch platform, as pydantic v2 models: the pseudonymous case (`CaseSpec` v2, `CaseIntake`), the case
governance record, the S19 completeness triage, the stage result and abstention envelopes, the SF6 run records, canonical JSON with hashing,
a Phenopacket v2 converter for the Step 1 subset, and one JSON Schema file per model. Research use only; nothing here is clinical.

Status: draft for owner review (task IMP01). It reads no network, no clock and no environment variable (the tests read four, listed below).
Every example in this package is synthetic and says so. Rules and fields come from the specification notes named in each module's docstring;
anything the notes do not give is marked UNVERIFIED in the code and listed at the end of this file.

## Run it

```
cd packages/genoarch_schema
python -m pip install -e ".[test]"        # pydantic is the only runtime dependency
python -m pytest -q                       # the package tests; the repository's own tests are run from the repository root as before
python -m ruff check .                    # the repository's ruff settings apply (line length 160, rules E, F, W, I)
python -m genoarch_schema.export --check  # the committed schemas/ files equal what the models generate
```

Without installing, `PYTHONPATH=.` from this folder is enough, and `pytest` finds the package through `conftest.py`.

## A worked example

Run from this folder (the output below is checked by `tests/test_readme.py`, so it stays true):

```python
import json
from pathlib import Path

from genoarch_schema import (
    CaseIntake,
    CaseSpec,
    DeterminismClass,
    completeness_triage,
    from_phenopacket,
    json_schema,
    make_stage_result,
    to_phenopacket,
)

# 1. A pseudonymous case: HPO codes, a year and an opaque reference. There is no name field and no free text.
case = CaseSpec.model_validate({
    "case_id": "case_readme001", "created_year": 2026, "f1_case_ref": "README-F1-0001", "sex": "F",
    "phenotype_terms": [
        {"hpo_id": "HP:0001263", "status": "present"}, {"hpo_id": "HP:0001250", "status": "present"},
        {"hpo_id": "HP:0001252", "status": "present"}, {"hpo_id": "HP:0001627", "status": "excluded"},
    ],
    "requested_stages": ["phenotype_rank"],
})
print(case.present_phenotypes, case.absent_phenotypes)
print(case.spec_hash())

# 2. S19 completeness triage: a pure function of the case and the intake (here the complete synthetic example).
example = json.loads(Path("examples/01_complete.synthetic.json").read_text(encoding="utf-8"))
full_case, intake = CaseSpec.model_validate(example["case_spec"]), CaseIntake.model_validate(example["intake"])
print(completeness_triage(full_case, intake).verdict, completeness_triage(full_case, None).verdict)  # no intake: fail closed
print([request.item_code for request in completeness_triage(case, CaseIntake.unknown(2026)).requests][:3])

# 3. Phenopacket v2 out and back in. The caller supplies the case id and year; the packet's own ids are never copied.
packet = to_phenopacket(case, hpo_version="2024-02-27")
imported = from_phenopacket(packet, case_id=case.case_id, created_year=case.created_year, f1_case_ref=case.f1_case_ref)
print(imported.case == case, imported.report.hpo_resource_version, imported.report.dropped)

# 4. A stage result holds a payload or an abstention, never both, with the hashes of its input and output.
result = make_stage_result("phenotype_rank", "1.0.0", case.question_view(), DeterminismClass.EXACT, payload={"genes": ["GENE1"]})
print(result.verify_output_hash(), result.output_hash[:16])

# 5. Every contract model has a JSON Schema; rules that compare fields are listed beside it.
schema = json_schema("CaseSpec")
print(schema["title"], sorted(schema["x-genoarch-rules"])[:3], "$defs" in schema)
```

```text
['HP:0001250', 'HP:0001252', 'HP:0001263'] ['HP:0001627']
sha256:1f4a0553a94698ecfab1f6f4d9e36d0f17f11d7a4ae017c5f78adbcc150a2634
READY HOLD
['ASK_F1_GATE', 'ASK_FAMILY_HISTORY', 'ASK_ONSET']
True 2024-02-27 {'id': 1, 'metaData.createdBy': 1, 'subject.id': 1}
True 5dc3b38406bfe2cf
CaseSpec ['CS-01', 'CS-02', 'CS-03'] True
```

## Public API

All names import from `genoarch_schema`. Each model is immutable (`frozen`), rejects unknown fields, and does not echo rejected input in its errors.

| Name | What it is | Source in the specification notes |
| --- | --- | --- |
| `CaseSpec`, `PhenotypeTerm`, `Member`, `VariantEntry`, `PriorTest` | The pseudonymous case: present and excluded HPO terms, onset and modifiers, family stubs, variants, the S19 prior-testing ledger, `f1_case_ref`, `knowledge_asof`, year-only `created_year` | SF4 `casespec_v2.py`, S19 `s19_contract.py`, SF3 (D-SF3-4), A10 section 2 |
| `CaseIntake`, `TriageConfig` | The S19 blocks that are not in `CaseSpec`, and the thresholds | S19 sections 4.1 to 4.3 |
| `completeness_triage(case, intake=None, *, config)` | The pure S19 triage, rules R01 to R20, returns `TriageResult` | S19 |
| `triage_raw(raw_case, raw_intake=None, *, config)` | Validates raw dictionaries, then triages; a schema failure is `HOLD_SCHEMA` with paths only | S19 |
| `GovernanceRecord`, `GovCode`, `gov_code_info`, `check_invariants` | The `cgr/1.0` record, the GOV_* codes with `resolves_with` text where the notes give it, the 24 invariant clauses INV-01 to INV-17 | SF1 sections 3 to 5, SF6 `placement_examples.json` |
| `Abstention`, `AbstentionReason`, `ResolveWith` | The abstention shape with a typed `resolves_with` | A10 section 2.3, SF6 section 4.1, S09 task B1 |
| `StageResult`, `PinRef`, `DeterminismClass`, `make_stage_result` | The stage envelope: payload XOR abstention, hashes, provenance pins | A10 section 2.2, SF6 section 2, SF5 |
| `RunRequest`, `StageRun`, `RunRecord`, `StageStatus`, `RunStatus`, `WesState`, `map_wes_state` | The SF6 run records, the status enums and the WES state mapping | SF6 sections 2 and 4.1, `wes_to_platform_states.csv`, A10 section 5.3 |
| `to_phenopacket`, `from_phenopacket`, `ImportResult` | Phenopacket v2 for the Step 1 subset, both directions | SF4, `core/genoarch_core/phenopackets.py` |
| `canonical_json`, `canonical_bytes`, `sha256_hex`, `hmac_sha256_hex` | Canonical JSON and the hashes built on it | this package (rule in `canonical.py`) |
| `export_json_schemas`, `json_schema` | One JSON Schema per model | this package |
| `identifier_shape` | The identifier screen used by the models | this package |
| `CASE_SPEC_RULES`, `INTAKE_RULES`, `INVARIANTS` | Rule ids and wording (the other tables are in `genoarch_schema.stage`, `.runs` and `.phenopacket`) | |

### Conventions

* Canonical JSON: UTF-8, no whitespace, keys sorted by UTF-16 code units, integers exact, floats by the ECMAScript Number-to-String rule, NaN, infinities,
  lone surrogates and depth over 64 rejected. It is not claimed to be RFC 8785: that text was not available (UNVERIFIED). The float rule was
  compared with Node on 12,028 values while the package was written; the tests keep golden files.
* `CaseSpec.spec_hash()` is `sha256:` plus the hash of the question view, which leaves out `case_id`, `created_year`, `f1_case_ref` and `knowledge_asof`,
  so one question asked on another date has one hash. `spec_hmac(key)` is the keyed form (`hmac-sha256:`, key of at least 16 bytes, never stored).
  Envelope hashes (`StageResult`, `StageRun`) are bare 64-character hex; whether one is plain or keyed is the caller's policy (SF6 asks for keyed hashes
  of case content), so the builders and verifiers take an optional `key`.
* Dates about a person stay at year precision (`created_year`, `report_year`, `intake_year`). The full dates in the package are `knowledge_asof`, pin dates and the
  governance record's own timestamps, which describe data and records, not people.
* Numbers and booleans are strict: `"3"`, `true` for an integer and `2026.0` for a year are refused by the models.
* Identifier screens: `case_id`, `f1_case_ref` and free-text-like fields are refused if they look like an email address, a government or record number or a
  phone number (rules CS-11, ST-01), and any field name that looks like an identifier is refused (CS-12). This is a format filter, not a PII detector.
* Cross-field rules have ids. The model reports the first rule that fails, not all of them. A JSON Schema cannot compare fields, so each schema lists
  its rules under `x-genoarch-rules` and the Python models stay the validator of record.

### Rules

| Group | Ids |
| --- | --- |
| CaseSpec | CS-01 term both present and excluded; CS-02 pedigree without proband P; CS-03 parent not in pedigree; CS-04 variant without a proband call; CS-05 call for a non-member; CS-06 duplicate variant keys; CS-07 ledger status against list; CS-08 duplicate test ids; CS-09 term caps (60 present, 120 excluded); CS-10 duplicate pedigree ids; CS-11 identifier-shaped id; CS-12 identifier-shaped field name |
| CaseIntake | IN-01 prior variant without gene or HGVS; IN-02 status LISTED against list; IN-03 duplicate variant ids |
| GovernanceRecord | INV-01 to INV-17 (24 clauses, such as INV-08a to INV-08d and INV-09a to INV-09c), error type `cgr_invariant` |
| Stage | ST-01 identifier-shaped detail; ST-02 date quality needs a date; ST-03 payload XOR abstention; ST-04 distinct provenance pins; ST-05 canonicalisable payload |
| Runs | RN-01 to RN-11, status against required fields (see `RUN_RULES`) |
| Import | PH-01 an import result holds a case with its report, or a refusal |

SF4 also asks for a CaseSpec with variants to carry an assembly. That is not a validation rule here: S19 rule R19 reports it as a limiting request
instead, so a case without an assembly is valid and is triaged `READY_WITH_LIMITS`.

## The S19 completeness triage

`completeness_triage(case, intake=None, *, config=DEFAULT_CONFIG)` is pure: same inputs, same result, no clock, no network.

Inputs: a `CaseSpec` (terms, onset, variants, assembly, prior-testing ledger, `f1_case_ref`), an optional `CaseIntake` (F1 gate flag, review year,
prior variants, family, samples, ancestry) and `TriageConfig`. Without an intake every flag is UNKNOWN, so the verdict is HOLD.

Outputs (`TriageResult`): `verdict`; `abstention` (`HOLD_F1_GATE`, `HOLD_NOTHING_TO_ANALYSE` or `HOLD_SCHEMA`); `checklist` (one item per rule and subject, with status
`PRESENT`, `MISSING`, `NOT_APPLICABLE` or `ATTESTED_UNVERIFIED`); `ledger` rows (years elapsed, strong negative, rerun reasons); `prior_variants` rows;
`requests` (coded asks, de-duplicated, ordered by priority); `feeds` for S01, S02, S03, S04, S05 and S08. The verdict is HOLD when a BLOCKING item is
missing, READY_WITH_LIMITS when a LIMITING one is, otherwise READY; ADVISORY items never change it. It is a rule result, not a probability.

| Rule | Code | Severity | Missing when |
| --- | --- | --- | --- |
| R01 | F1_GATE_NOT_OPEN | BLOCKING | the F1 gate flag is not OPEN, or the case has no `f1_case_ref` |
| R02 | NOTHING_TO_ANALYSE | BLOCKING | no present term and no variant |
| R03 | NO_PHENOTYPE_TERMS | LIMITING | no present term but variants exist |
| R04 | FEW_PHENOTYPE_TERMS | LIMITING | fewer present terms than `min_present_terms` (default 3) and at least one |
| R05 | ONSET_UNKNOWN | LIMITING | `onset_hpo` is empty |
| R06 | PHENOTYPE_REVIEW_UNKNOWN_OR_OLD | ADVISORY | no review year, or the intake year minus the review year is at least `review_stale_after_years` (default 1) |
| R07 | PRIOR_TESTS_STATUS_UNKNOWN | LIMITING | `prior_tests_status` is UNKNOWN (NONE_DONE is an answer) |
| R08 | TEST_YEAR_UNKNOWN | LIMITING | a ledger row has no `report_year` |
| R09 | TEST_BUILD_UNKNOWN | LIMITING | a panel, exome, genome, array or RNA-seq row has genome build UNKNOWN |
| R10 | COVERAGE_STATEMENT_MISSING | LIMITING | a panel, exome or genome row with a negative, VUS-only or partial result has coverage NONE or UNKNOWN |
| R11 | RAW_DATA_NOT_HELD | ADVISORY | an exome or genome row lists no VCF, GVCF, CRAM or BAM, or FASTQ |
| R12 | PRIOR_VARIANTS_NOT_LISTED | LIMITING | `prior_variants_status` is UNKNOWN, or a VUS-only or partial row has no listed prior variant |
| R13 | PRIOR_VARIANT_DETAIL_GAP | ADVISORY | a prior variant has unknown origin or zygosity (LIMITING when it has an `hgvs_g` and an unknown assembly) |
| R14 | PARENTS_AVAILABILITY_UNKNOWN | LIMITING | parents available is UNKNOWN |
| R15 | FAMILY_HISTORY_UNKNOWN | LIMITING | affected relatives or consanguinity is UNKNOWN |
| R16 | PEDIGREE_NOT_STRUCTURED | ADVISORY | relatives are affected or parents are available, and the pedigree is not STRUCTURED_AVAILABLE |
| R17 | SAMPLE_AVAILABILITY_UNKNOWN | ADVISORY | any sample flag is UNKNOWN |
| R18 | ANCESTRY_NOT_DECLARED | ADVISORY | ancestry status is NOT_DECLARED |
| R19 | SPEC_ASSEMBLY_MISSING | LIMITING | the case has variants and no assembly |
| R20 | PRIOR_RESULT_SELF_REPORTED | ADVISORY | a ledger row has neither raw data nor a report on file (status ATTESTED_UNVERIFIED) |

The three thresholds in `TriageConfig` (`min_present_terms`, `pre_acmg_year`, `review_stale_after_years`) are S19's own picks (decision D-S19-6),
not evidence-based values: UNVERIFIED, and exposed as parameters. The intake and the case are separate objects here (S19 keeps the ledger in its own
intake object; the task puts it in `CaseSpec`), and R01 is adapted: it also fires when the case has no `f1_case_ref`, because no gate can be read.
The F1 gate flag is read, never decided.

## JSON Schemas

`schemas/<Model>.schema.json` for ten models: CaseSpec, CaseIntake, GovernanceRecord, TriageResult, Abstention, StageResult, RunRequest, StageRun,
RunRecord and ImportResult (draft 2020-12, sorted keys, LF line ends). Regenerate with `python -m genoarch_schema.export` and check with `--check`; a
test fails when a committed file differs from the models. `schemas/` and `examples/` sit beside the Python package, not inside it, so they belong to a
source checkout; `export_json_schemas(directory)` and `check_json_schemas(directory)` always take the folder to use.

Where a JSON Schema validator and the models differ (all tested in `tests/test_schema_equivalence.py`):

* the schema is never stricter than the model (a property test), but it is looser where a rule compares fields (each such rule is under `x-genoarch-rules`);
* Python's `jsonschema` lets `$` match before a trailing newline, and counts `2026.0` as an integer; the models refuse both;
* a pattern checks the shape of a date, the model also checks that it exists (`2026-02-30` passes the pattern only);
* the models sort and merge lists that describe sets (terms, stages), the schema leaves them as given.

## Examples

`examples/` holds five synthetic cases, each a wrapper `{synthetic: true, example_id, title, description, expect, case_spec, intake}`:
`01_complete`, `02_sparse`, `03_conflicting_terms` (refused by CS-01, held as `HOLD_SCHEMA`), `04_missing_governance_reference` (valid, held by R01, and
the same `spec_hash` as example 01), and `05_prior_negative_exome` (a negative exome kept as a report only). `examples/invalid/` has 32 files, one per rule
outside the governance invariants (CS, IN, ST, RN and PH ids), each naming the model, the rule it breaks and why; the tests check that each breaks that
rule only. Invalid governance records are built from the six SF1 fixtures in `tests/fixtures/sf1_cgr/` in `tests/test_governance.py`.
`tests/fixtures/phenopackets/` holds two tiny synthetic Phenopackets. No file holds a real person's data, an email address or a credential (a scan test checks).

## Environment variables (tests only)

| Variable | Effect |
| --- | --- |
| `GENOARCH_SPEC_DIR` | Path to the `plan/stages` folder of the specification notes: turns on the tests that compare the models with the SF1 and SF6 example files |
| `GENOARCH_PHENOPACKET_STORE_DIR` | Path to an extracted Phenopacket Store release: turns on a test that imports a sample of its files, read only |
| `GENOARCH_UPDATE_GOLDEN` | `1` rewrites the golden files in `tests/golden/` instead of comparing |
| `GENOARCH_ALLOW_NETWORK` | `1` lifts the test guard that refuses sockets; no test here needs it, and the package has no code that opens a connection |

## What this does not do

* It does not decide consent or run the governance gate (`gov.check` is a separate package); the F1 gate is read as a flag.
* It does not check an HPO id against a release (only the `HP:` plus seven digits shape), a gene symbol against HGNC, or a variant against a reference.
* It does not validate stage-specific payloads: a `StageResult.payload` is any canonicalisable JSON object.
* It does not derive a run's overall status from its stages (no specification gives that rule) and does not call a workflow engine.
* It reads Phenopacket phenotypes and sex only: families, cohorts, variants and interpretations are refused or dropped and reported; there is no `from_v1` upgrade in this package: the upgrade of a CaseSpec 1.0 mapping lives in `genoarch_interop_ext.upgrade_v1` (decision D-SF4-1, option A only; options B and C return an abstention with the code `E_OPTION_NOT_BUILT`).
* It does not find or remove personal data in free text (the models have no free-text field) and the identifier screens are filters, not detectors.
* It does not claim RFC 8785 conformance, and it makes no accuracy, speed or clinical claim.

## UNVERIFIED and owner decisions

* The `pydantic>=2.5` floor is the repository's own; the package was tested with pydantic 2.14.4, jsonschema 4.26.0 and hypothesis 6.177.3 only.
* S19 thresholds (D-S19-6); the term caps 60 and 120 and the variant, pedigree and test limits (SF4 "my pick"); the HMAC key minimum of 16 bytes; the run id
  pattern `run_` plus 8 to 26 characters (inferred from one SF6 example); non-negative credits as numbers (A10 `numeric(10,3)`).
* The closed list of `resolves_with` actions is not read (V04 SG-7, OD-044): the field accepts any lower-case token and `KNOWN_RESOLVE_ACTIONS` is informative.
  SF6's "F6 codes" for denials are not listed anywhere, so a denial code is any well-formed code and `denial_kind` says which source it looks like.
* GA4GH WES and Phenopacket texts were not read: state names come from the SF6 CSV, field names from the SF4 sketch and Phenopacket Store files.
* On a systematic sample of Phenopacket Store 0.1.27 (every 35th file, 297 files, read only, nothing copied) 4 files were refused because they list 121 to
  132 excluded terms and the cap is 120. Raising `MAX_EXCLUDED_TERMS` in `case.py` is the owner's decision.
