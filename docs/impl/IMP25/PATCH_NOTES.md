# IMP25 patch notes: proposed changes to shared files

Status: draft, created 2026-12-25. IMP25 built `packages/genoarch_evidence/` (Step 4, variant assessment as a research triage; research use only). It edited no shared
file. The two changes below are proposed for the integration agent; both are table rows.

## 1. `README.md`, table of folders under `packages/`

Add after the `packages/genoarch_dossier/` row:

```text
| `packages/genoarch_evidence/` | Step 4 deterministic parts as a research triage: evidence items, calibrated computational-evidence combiners, a rule engine with abstention codes and reasons, person-entered evidence screen, one-sided Clopper-Pearson calibration machinery; no network, no predictor is run (IMP25) |
```

## 2. `docs/ARCHITECTURE.md`, table of `packages/` rows

Add after the `packages/genoarch_dossier/` row:

```text
| `packages/genoarch_evidence/` | Step 4 research triage (S04): evidence-item models, points arithmetic, calibrated PP3/BP4 bands, licence gate, rule engine with abstention, person-entered evidence screen, calibration machinery; imports `genoarch_schema`, `genoarch_interop`, `genoarch_prov`; standard library plus pydantic |
```

## 3. Nothing else

* `Makefile` and `.github/workflows/ci.yml` already loop over `packages/*/` (one pytest session each) and lint `packages`; no change is needed.
* The package keeps the verbatim copy of the specification's reference file as `tests/spec_examples/s04_reference.py.txt` so that `ruff check packages` does not read it
  as code (its import in the middle of the file would fail rule E402).
* Python versions: the suite passes on 3.12 and 3.13; Python 3.10 syntax was kept but not run.
