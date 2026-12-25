# IMP31 patch notes: changes the integration agent should make to shared files

IMP31 added only `packages/genoarch_entry/` and this file. It edited no shared file. Everything below is a proposal; none of it is needed for the package's own
tests, which run from the repository root with `python -m pytest -q packages/genoarch_entry` or from the package directory. Every example is SYNTHETIC.

## 1. Run the package tests and lint in CI

Same as the note of IMP04: the root `pytest` config collects `tests/` only, and `ci.yml` and the Makefile lint `core api scripts tests packages` or a shorter list.

- `Makefile` target `test`: add `$(PY) -m pytest -q packages/genoarch_entry`. The package suite is 489 tests (44 compare with the specification's reference files and skip unless `GENOARCH_SPEC_DIR` names the specification folder) and takes about
  4 s on an idle machine (about 150 s at a load average of 35 on the shared workspace), with no network, browser or GPU. If CI has a time limit, run it on an unloaded runner.
- The tests live in `packages/genoarch_entry/tests/` with relative imports (`from ._helpers import ...`) and a `tests/__init__.py`. Another package that also has a `tests`
  package would clash if both were collected in one pytest run, so run each package in its own invocation, as the line above does.
- Lint: `ruff check packages/genoarch_entry` is clean at ruff 0.4.0 and at 0.17.8 with the repository settings (line length 160, rules E, F, W, I).

## 2. `genoarch_schema`: freeze `cgr/1.1` (SX1-02, OWNER SX1-D3) and drop the local shim

`genoarch_entry.qrecord.QuestionRecord` is a local model because `GovernanceRecord` has `schema_version: Literal["cgr/1.0"]` and a required `case_id`
(`packages/genoarch_schema/genoarch_schema/governance.py`, class `GovernanceRecord`). A test of IMP31 pins that conflict, so the shim can be removed on purpose when this lands.
Proposed change (not applied; the field list is the one the SX1 reference file `sx1_ref.py` checks, the legal basis and retention picks are UNVERIFIED):

```diff
-    schema_version: Literal["cgr/1.0"]
+    schema_version: Literal["cgr/1.0", "cgr/1.1"]
+    kind: Literal["case", "question"] = "case"
-    case_id: CaseId
+    case_id: Optional[CaseId] = None       # absent exactly when kind == "question"
+    question_id: Optional[QuestionId] = None   # q_ plus 8 to 26 of [0-9a-z]; present exactly when kind == "question"
```

plus the five invariants as a `model_validator`: INV-Q1 (kind question, a question id, no case id), INV-Q2 (class C0, ceiling at most E1), INV-Q3 (every `contains` flag false),
INV-Q4 (sharing level 0, no reanalysis watch, no method development, no ancestry stratification), INV-Q5 (first attestation scope `no_patient_data`, interactive human session).
The wording of INV-Q1 to INV-Q5 is not in the specification text, only in the reference file; the owner or counsel should confirm it. After the change, `genoarch_gov.seal`
and `check` should be run on a question record (the shim is not sealed or chained: a question record has one version).

## 3. `genoarch_schema.ResolveWith`: field name `kind` or `action`

SX1 section 2 writes `resolves_with: [{kind: "enter_case"}]`. The shipped model is `ResolveWith(action, quantity?, provider?)` and its own docstring says SX1 uses
`{action, quantity?}`. IMP31 follows the SX1 text in the dossier envelopes (`kind`). One of the two should change in the specification or in the schema before the dossier
is read by another package. `enter_case` is already in `KNOWN_RESOLVE_ACTIONS`.

## 4. SF2 audit registry (SX1-01, OWNER SF2 registry)

`genoarch_entry.audit.registry()` returns the 28 names of the SF2 draft SQL (`gov.audit_action`) plus the SX1 additions: five names, the class `guard` (12 classes in all) and two
detail keys on `run.start`. When the SF2 audit writer exists, add those rows to the seed and delete `SX1_ADDITIONS` from `audit.py`. The test `test_the_registry_reproduces_the_sf2_draft_sql_when_the_specification_folder_is_available`
compares the two when `GENOARCH_SPEC_DIR` points at the folder that holds `sf2_governance.draft.sql`; it skips otherwise.

Two differences from the SQL function are deliberate and are listed in the report: the detail-token pattern here allows no `@` or `+` and no empty value (the SQL allows
all three; SX1 F1C-5 says token only), and the row hash is the SHA-256 of canonical JSON, not the SQL text form. Decide which side moves before the two logs are joined.

## 5. Step clients, the dossier layer, the intake engine and the text guard

- `ReplayStepClient` is SYNTHETIC. S06, S09, S11, S14 and 4c have no client yet; the real clients must meet `StepClient` (one `call(stage, ids, knowledge_asof=..., mechanism_set=...)`
  per step) and must be called only through `guarded_call`, so the outbound check and the capture cannot be skipped.
- The 14 dossier envelopes are built here as plain dictionaries because the S15 dossier layer has no package. When S15 lands, wrap `run.dossier["envelopes"]`.
- `genoarch_intake` (Step 19) is imported by `tests/test_intake_composition.py` only: the `enter_case` way out of a question runs the intake engine on its own SYNTHETIC example. The
  library does not import it. If the integration agent wants a library-level hand-over (for example a question seeding a case), that is a new SX1 decision, not in section 2.
- `tests/_helpers.py` holds a small stand-in text lint. It is not the shared output guard (SX1-17, F2b, another agent's). When that guard exists, run it over
  `genoarch_entry.texts.all_texts()` in CI and delete the stand-in.

## 6. Settings that the integration agent should keep as they are

- The fixed texts are PROPOSED_TEXT_PENDING_COUNSEL_REVIEW_OD-013; five texts (`needs_mfa`, `not_permitted`, `GOV_NOT_ACTIVE`, `not_due`, `audit_unavailable`) were written by the
  implementation agent because `sx1_messages.json` has none for them (UNVERIFIED placeholders). Do not ship either set to users before counsel has read them.
- The package never deletes anything. It queues a purge with a due date seven days after the event and flags a purge that missed its window; the sweep belongs to SF2.
- Do not give a script, a key or the platform itself the right to enter a consent event. Only the expiry timer may act as `system`, and only for `expired`.
