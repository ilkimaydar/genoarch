# IMP32 patch notes: changes to shared files and sibling packages (proposed, not applied)

IMP32 adds only `packages/genoarch_runpolicy/` and this note. No shared file and no sibling package was edited. What was run, from the repository root: the
package tests on Python 3.12 and 3.13, `ruff check packages/genoarch_runpolicy` with ruff 0.17.8 (both interpreters' copies) and ruff 0.4.0, and the repository's own
suite. The diffs below were not compiled or run (UNVERIFIED); type names are illustrative.

## 1. `packages/genoarch_schema/genoarch_schema/runs.py`: two optional fields on `RunRecord` (SX1 section 2)

SX1 section 2 says a run record gains `policy` and `settings_tried{version, case}`. `RunRecord` is a closed model without them, so the package returns them as a
separate block (`genoarch_runpolicy.header.record_addendum`) and does not touch the model. Proposed change:

```diff
+class SettingsTried(StrictModel):
+    """SX1 section 2: how many distinct run policies were tried on this case version and on this case (read from `run.start` audit rows)."""
+
+    version: int = Field(ge=0)
+    case: int = Field(ge=0)
+
+
 class RunRecord(StrictModel):
     run_id: RunId
     status: RunStatus
     request: RunRequest
+    policy: Optional[dict[str, Any]] = None  # RunPolicy.normalised(): the hashed body; its hash is already `request.profile_hash`
+    settings_tried: Optional[SettingsTried] = None
     stage_runs: list[StageRun] = Field(default_factory=list, max_length=300)
```

Before applying: check whether the sealed record's canonical form drops `None` fields (if it keeps them, every existing seal changes); stamp `settings_tried` when the
run completes, not when the record is read (SX2 conflicts table), so a sealed record cannot drift.

## 2. SF2 audit registry (`gov.audit_action` in `sf2_governance.draft.sql`, and the audit module when it exists)

`packages/genoarch_runpolicy/genoarch_runpolicy/audit.py` is an integration shim that holds these rows; the real registry needs them:

| action | class | detail keys | source |
|---|---|---|---|
| `lint.refuse` | guard | stage, rule, target, library | SX1 section 4 (F2b) |
| `scope_guard.deny` | guard | stage, rule, target, library | SX1 section 4 (written by SG-2's admission guard, counted here) |
| `scope_guard.reinstate` | guard (SX1 conflicts table names one new class, `guard`, after the five new names; read here as covering the three guard events, UNVERIFIED) | none | SX1 section 4 (F2b) |
| `consent.event`, `consent.propagate` | consent | kind, version / kind, artefact, result | SX1 section 4 (F1b and F1c, not this package) |
| `run.start` | content_access | tier, **policy**, **spec** (two keys added) | SX1 conflicts table (F6a) |
| `local.export` | export (this package's pick, UNVERIFIED) | files, level | SX2 section 4 (F6d) |

The local run keeps its own hash-chained log (`local.start`, `egress.attempt`, `local.export`), which is not the platform's `gov.audit` table.

## 3. `docs/ARCHITECTURE.md` (optional, one line in the package table)

`| packages/genoarch_runpolicy/ | Run policy (F6a: hash, error-budget floor, dispatch checks, run header, settings counter), shared output-class guard with refusal accounting (F2b), local and institution-run profile with derived-only export (F6d); reads genoarch_schema, genoarch_resources, genoarch_interop and genoarch_prov, and genoarch_dag in an opt-in adapter (IMP32) |`

## 4. Nothing needed in `Makefile`, `.github/workflows/ci.yml` or `requirements-dev.txt`

The Makefile and the CI workflow already run `ruff check ... packages` and one pytest session for each folder under `packages/`; `requirements-dev.txt` already lists
`hypothesis`. The package's suite takes a few seconds and needs no network, GPU, browser or environment variable.

## 5. Notes for the integration agent

* `genoarch_schema.RunRequest` names stages with the pattern `^[a-z][a-z0-9_]{1,47}$`, while SX1 writes stage ids as `S01`. `stamp_request` takes the lower-case names; `dispatch`,
  `header_lines` and the gate use whatever ids the caller's binding table uses. Pick one spelling when the runner is wired.
* `genoarch_runpolicy.gate.policy_gate` turns the policy into a `genoarch_dag` governance gate. Its `GOV_*` codes (`GOV_POLICY_ASOF_MISMATCH`, `GOV_ASOF_NO_SNAPSHOT`,
  `GOV_POLICY_ALPHA_FLOOR`, ...) are this package's pick; F1 owns the namespace.
* The import re-check needs two functions from other steps: the F3 assessment and the F6c seal verifier. Until they are passed in, no export is accepted.
