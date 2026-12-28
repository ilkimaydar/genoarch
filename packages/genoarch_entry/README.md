# genoarch_entry

Research use only. The SX1 additions **F1b** (question-first entry: a question made of public gene and disease identifiers, with no patient case) and **F1c** (consent
lifecycle events and their propagation to every artefact of a case), built offline and deterministic from the specification
`SX1 - Foundation and reporting additions F1b F1c F6a F2b 17e` (sections 2 and 10). Version 0.1.0, task ids SX1-01 to SX1-11. Every input, id and example here is
**SYNTHETIC, not a real person**. Nothing here is a diagnosis, a recommendation, a dose, a compound design or legal advice (not legal advice: the fixed texts are proposals
pending counsel, OD-013). F6a, F2b and 17e are other agents' rows and are not in this package.

## What it does

- **Question validator** (`check_question`): one closed object of up to 50 HGNC gene ids and up to 10 MONDO or ORPHA ids, a mechanism list (LoF, GoF, DN), optional steps and an optional as-of date. No variant, no person field, no free text. The first failing check is the answer, with one fixed code (`QS_VARIANT_R1`, `QS_FIELD_REFUSED`, `QS_NOT_ONE_ID`, `QS_TOO_MANY`, `QS_EMPTY`, `QS_STAGE_OFF`) and one fixed text.
- **Allow-list** (`AllowList`, `allowlist_ci`): which steps a question may ask for, `question_capable`, the five gate records SG-1 to SG-5, and the purpose flag step 11 needs. An outside user is offered a gated step only while every gate record reads PASS; an owner is not held by the gates.
- **Question record** (`QuestionRecord`, `question_record`): `cgr/1.1` kind `question` with the invariants INV-Q1 to INV-Q5, built from the `genoarch_schema.governance` submodels.
- **Question dossier** (`run_question`): 14 envelopes S01 to S14, each `SUCCEEDED`, `SKIPPED` (`no_case`, `not_offered`, `not_requested`) or `DENIED` with a governance code; the 4c block under S04; one sentence ("No patient case was analysed."); a `dossier_digest`; optional provenance events; every outbound payload is checked (`check_outbound`) and captured (`EgressCapture`) before the call, and carries identifiers and the two closed values only.
- **Consent events** (`ConsentCase.apply`): `withdrawn`, `scope_changed`, `recontact_changed`, `expired`, `relative_withdrawn`. Order: actor gate, parse, replay by `event_id`, record version, next sealed version through `genoarch_gov` (`seal`, `check_amendment`), matrix plan, audit batch (fail closed), then the state swap. A refused or failed event leaves no trace except the audit row the specification names.
- **Artefact matrix** (`MATRIX`, `matrix_gaps`): event kind by 8 artefact kinds, no empty cell; a missing handler blocks the artefact, raises an alert and writes an error receipt.
- **Receipts, purge window, sent exports**: one `Receipt` per artefact, purge due 7 days after the event, `flag_overdue_purges`, and a sent export marked `consent_void` and `recipient_notice_due` (the platform never writes the researcher-owned `user_says_withdrawn`).
- **Notice and expiry timer**: an automated, content-free notice (a closed kind label, a date, counts); `run_expiry_timer` is the only system actor and fires once.
- **Audit chain** (`AuditLog`): the SF2 registry of 28 names plus 5 SX1 additions (33 names), token-only details, a hash chain, atomic batch commit through an injected sink.

## Worked example

Set the path once from the repository root, then run from the package directory. Nothing is installed: the library imports `genoarch_schema`, `genoarch_gov` and
`genoarch_prov` from the same repository, and the commands further down need only the same four folders. The test suite runs exactly this block (and, in a second test, a clean
interpreter that starts from the `export` line below) and compares the output below.

```bash
export PYTHONPATH="$PWD/packages/genoarch_entry:$PWD/packages/genoarch_schema:$PWD/packages/genoarch_gov:$PWD/packages/genoarch_prov"
cd packages/genoarch_entry
```

```python
import json

from genoarch_entry import AllowList, ConsentCase, ReplayStepClient, check_question, run_question

NOW = "2026-12-23T12:00:00Z"

# F1b: a question made of identifiers only, run on the SYNTHETIC replay client (no network, no patient case).
data = json.load(open("examples/question_run.input.synthetic.json"))
allow = AllowList.from_mapping(data["allowlist"])
verdict = check_question(data["question"], allow, data["gate_records"], "owner")
print("accepted:", verdict.ok, list(verdict.question.ids))
run = run_question(data["question"], allow, data["gate_records"], "owner", ReplayStepClient(), attestation_made=True)
print([e["stage"] + " " + e["status"] for e in run.dossier["envelopes"] if e["status"] != "SKIPPED"])
print(run.dossier["sentence"])
print(check_question(dict(data["question"], variants=[{"note": "x"}]), allow, data["gate_records"], "owner").code)

# F1c: a withdrawal by a script is refused; the same event from a signed-in admin session is applied to every artefact.
scenario = json.load(open("examples/consent_run.input.synthetic.json"))
case = ConsentCase(scenario["chain"], scenario["artefacts"])
refused = case.apply(scenario["events"]["withdrawn"], scenario["actors"]["script"], now=NOW)
print(refused.code, len(case.audit.rows), case.head.status)
done = case.apply(scenario["events"]["withdrawn"], scenario["actors"]["human_admin"], now=NOW)
print(done.ok, case.head.record_version, case.head.status, len(done.receipts), len(case.audit.rows))
print(case.use_decision("run", NOW))
print(case.apply(scenario["events"]["withdrawn"], scenario["actors"]["human_admin"], now=NOW).code)
```

Output:

```text
accepted: True ['HGNC:900001', 'MONDO:9000001']
['S06 SUCCEEDED', 'S09 SUCCEEDED', 'S11 DENIED', 'S14 SUCCEEDED']
No patient case was analysed.
QS_VARIANT_R1
needs_human_session 1 active
True 4 revoked 11 12
('deny', 'GOV_NOT_ACTIVE')
IDEMPOTENT
```

The same flows as commands (both print a byte-stable summary and refuse an input file without the SYNTHETIC header):

```text
python -m genoarch_entry question examples/question_run.input.synthetic.json
python -m genoarch_entry question examples/question_run.input.synthetic.json --purpose
python -m genoarch_entry consent examples/consent_run.input.synthetic.json withdrawn
python -m genoarch_entry consent examples/consent_run.input.synthetic.json scope_sharing
python -m genoarch_entry consent examples/consent_run.input.synthetic.json withdrawn --actor script
```

Golden outputs are in `examples/golden/`; `python scripts/make_examples.py --check` regenerates every example and golden file and exits 1 on any difference. The inputs are
generated from the synthetic governance records of `genoarch_gov` and from copies of the specification's own examples (`tests/fixtures/`, unedited).

## Public API

| Name | What it is |
|---|---|
| `ARTEFACT_KINDS` | the 8 artefact kinds of the matrix |
| `ENVELOPE_STAGES` | the 14 dossier envelopes S01 to S14 |
| `EVENT_KINDS` | the 5 consent event kinds |
| `GATE_IDS` | SG-1 to SG-5 |
| `MATRIX` | event kind by artefact kind, the action for each cell |
| `Actor` | the caller of a consent event (type, aal, caps) |
| `AllowEntry` | one step of the allow-list |
| `AllowList` | the versioned allow-list with a digest |
| `AllowListError` | raised for a malformed allow-list |
| `Artefact` | one artefact of a case and its state |
| `AttestationMissing` | raised when a question run has no attestation |
| `AuditBatch` | rows committed together or not at all |
| `AuditLog` | the hash-chained audit log |
| `AuditRowRefused` | raised for an unregistered action or a non-token detail |
| `AuditUnavailable` | raised by a sink that cannot take rows |
| `ConsentCase` | one case's chain, artefacts, audit log and receipts |
| `ConsentEvent` | a parsed consent event |
| `ConsentRecordError` | raised for a malformed case chain |
| `ConsentResult` | the outcome of one event (ok, code, text, receipts, notice, alerts) |
| `EgressCapture` | the payloads that left, as canonical JSON |
| `EgressRefused` | raised when a payload is not identifiers only |
| `MemorySink` | in-memory audit sink |
| `QuestionCheck` | the verdict on one raw question |
| `QuestionRecord` | the `cgr/1.1` question record (integration shim) |
| `QuestionRun` | the check, record, dossier and egress of one run |
| `QuestionSpec` | an accepted question |
| `Receipt` | the per-artefact outcome of one event |
| `ReplayStepClient` | SYNTHETIC step client, no network |
| `StepClient` | the protocol a real step client must meet |
| `UnavailableSink` | an audit sink that always fails (for the fail-closed tests) |
| `__version__` | the package version |
| `allowlist_ci` | the allow-list checks the specification requires in CI |
| `asof_replay` | the as-of replay verdict for a record |
| `build_notice` | the fixed automated notice from closed values |
| `check_outbound` | problem tokens for one outbound payload |
| `check_question` | validate one raw question |
| `check_question_invariants` | INV-Q1 to INV-Q5 on a question record |
| `expiry_event` | the derived expiry event when the window has ended |
| `gates_pass` | whether every gate an entry needs reads PASS |
| `guarded_call` | check, capture, then call a step client |
| `human_gate` | the actor gate: human session, aal2, admin capability |
| `matrix_for` | the matrix row for one event kind |
| `matrix_gaps` | cells that have no action (must be empty) |
| `parse_event` | parse a raw consent event or return None |
| `question_record` | build the `cgr/1.1` record of an accepted question |
| `registry` | the audit registry: action to class and detail keys |
| `run_question` | run an accepted question into a dossier |
| `variant_like` | the screen for variant-like strings |
| `verify_rows` | verify an audit chain, returning problems |

## Composition

Imported by the library: `genoarch_schema` (`canonical_json`, `sha256_hex`, `GovernanceRecord`, the governance submodels, denial codes), `genoarch_gov` (`check`, `check_amendment`, `seal`, `GovernanceLog`), `genoarch_prov` (`ProvenanceLog`).

Imported by tests only: `genoarch_connectors` (cross-check of the variant-like screen; that package loads a live transport, so the library does not import it) and `genoarch_intake` (Step 19). The intake engine is the destination of the `enter_case` way out that every case-bound step of a question dossier names; `tests/test_intake_composition.py` runs the intake engine on its own SYNTHETIC example after a question run and shows that the question dossier is unchanged and has no case. The library does not import it because SX1 section 2 has no call into Step 19 and the engine loads a YAML reader that a question run does not need.

Not imported, and why: `genoarch_dag`, `genoarch_resources`, `genoarch_interop`, `genoarch_phenotyping`, `genoarch_privacy`, `genoarch_qa` (no F1b or F1c task needs them).

## Integration shims

| Shim | Why | Replace with |
|---|---|---|
| `QuestionRecord` (`cgr/1.1`) | `genoarch_schema.GovernanceRecord` is `cgr/1.0` and needs a `case_id` | a `cgr/1.1` model in `genoarch_schema` (SX1-02, OWNER SX1-D3) |
| audit registry and `AuditLog` | SF2 audit append has no package | the SF2 audit writer (SF2-7, SF2-8) |
| `ReplayStepClient` | no step client exists for S06, S09, S11, S14, 4c | the real clients of those steps |
| stand-in text lint (tests only) | the shared guard is SX1-17 (F2b), another agent's | the F2b guard |
| dossier envelopes | the S15 dossier layer is not built | S15 |

## Spec conflicts

1. SX1 section 2 writes `resolves_with: {kind: ...}`; `genoarch_schema.ResolveWith` has the field `action`. This package follows SX1 (`kind`).
2. The SX1 reference gate maps status `expired` to `GOV_EXPIRED`; the shipped `genoarch_gov.check` returns `GOV_NOT_ACTIVE` for status `expired` or `revoked` and `GOV_EXPIRED` only when the clock passes `legal_basis.valid_to`. This package follows the shipped gate (both are tested).
3. SX1 section 4 puts identifier syntax before size; `sx1_ref.py` checks size before per-id syntax. This package follows section 4.
4. The SF2 SQL detail-token pattern allows `@`, `+` and an empty value; SX1 F1C-5 says token only. This package is stricter (1 to 64 of letters, digits, `_`, `.`, `:`, `-`); its chain hash is canonical JSON, not the SQL chain bytes.
5. SX1 `cgr/1.1` against the shipped `GovernanceRecord` (const `cgr/1.0`, `case_id` required): see the shim above and `docs/impl/IMP31/PATCH_NOTES.md`.
6. Replay order: the reference replays first; this package runs the actor gate first so that a script learns nothing about event ids.

## Differences from the reference file

`tests/test_differential_reference.py` compares `check_question` with the specification's own `sx1_ref.py` on the valid question, the 15 invalid questions and 400 seeded mutations, for both audiences and both gate states. It needs `GENOARCH_SPEC_DIR` to name the folder that holds `SX1_examples/` and skips otherwise (the reference is not copied). Three differences are deliberate and are pinned by name in that file: this package checks identifier syntax before size (SX1 section 4), refuses an identifier with a trailing newline, and refuses a bare string in `stages` where the reference reads it as a list of one-character steps.

`tests/test_differential_consent.py` does the same for the consent engine: every event of the scenario file by every actor goes to both engines, and the verdict, the receipts, the artefact states, the record version and status, the use limits and the notice text are compared (no difference found; the reference's `GOV_EXPIRED` for an expired record is not part of that comparison, see spec conflict 2).

## UNVERIFIED

- Live HGNC, MONDO and ORPHA identifier syntax (the reference patterns are used; the registries were not read).
- `question_capable` defaults to true when absent; legal basis `public_data_no_review` and retention R1 30 days for the question record are the reference file's picks.
- An unknown or empty scope and an event id replayed with other content both give `CE_KIND`.
- Placeholder texts for `needs_mfa`, `not_permitted`, `GOV_NOT_ACTIVE`, `not_due`, `audit_unavailable`; all fixed texts are pending counsel (OD-013).
- 4c without a gene is skipped with reason `no_gene_in_question`.
- A payload may carry the closed `knowledge_asof` and `mechanism_set` besides the ids.

## Owner decisions

| Id | Question | Default in this package |
|---|---|---|
| SX1-D2 | Step 11 in question mode | (a) owners until SG-1 to SG-5 PASS: `allowlist_ci` needs all five gates and the `drug_development_research` flag; an outside user gets `QS_STAGE_OFF` otherwise |
| SX1-D3 | Question attestation | (a) one click per run in a human session: `run_question(..., attestation_made=False)` raises `AttestationMissing`; the click is the caller's |
| SX1-D4 | Who enters consent events | (a) case admin, aal2, human session: `human_gate`; only the expiry timer may be `system` |
| SX1-D5 | Expiry | (a) deny new runs and exports, keep content to retention end: the expired row of `MATRIX` stops watches and blocks prepared exports and purges nothing |

## What this does not do

- It has no user interface, no attestation service and no database table: the caller supplies the click, the session and the storage.
- It does not run any real step: S06, S09, S11, S14 and 4c run on the SYNTHETIC replay client only.
- It does not delete anything: a purge is queued with a due date; the sweep belongs to SF2.
- It does not send the notice or contact a recipient: it builds the fixed text and marks the sent export.
- It makes no legal determination; the texts are proposals (not legal advice) and the retention and purge windows are the specification's.
- It does not give a diagnosis, a recommendation, a dose or a compound design, and it accepts no variant in a question.
- It has no key management and reads no network, clock, environment variable or file outside the paths it is given.

## Run it

The worked example and the commands above need the `PYTHONPATH` line of the Worked example section. The test and example commands below run from the repository root.

```text
python -m pytest -q -p no:cacheprovider packages/genoarch_entry      # from the repository root
python packages/genoarch_entry/scripts/make_examples.py --check
```
