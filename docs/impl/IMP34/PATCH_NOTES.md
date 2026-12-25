# IMP34 patch notes: proposed changes outside `packages/genoarch_casebook/` (not applied)

IMP34 adds only `packages/genoarch_casebook/` and this note, on top of `fix06-shield-2026-12-25`. No shared file was edited. Date: 2026-12-25.

## 1. Shared files: nothing needs to change

* `Makefile` (`lint` runs `ruff check core api scripts tests packages`; `test` loops over `packages/*/`) and `.github/workflows/ci.yml` (the same lint line and loop) already pick the new package up.
* `requirements-dev.txt`: the tests use pytest, hypothesis and pydantic only (hypothesis is optional; the property tests skip without it). No new line.
* `docs/ARCHITECTURE.md` (optional): one line in the package list, "`genoarch_casebook`: SX3 rows 5c (case lookup), 17f (limits view), 8i (hypothesis ledger); offline, deterministic, synthetic examples".

## 2. Proposals for other packages (owners decide; each is a question, not a request to edit)

| # | Package | Proposal | Why |
| --- | --- | --- | --- |
| 1 | `genoarch_connectors` | Adapters for ClinicalTrials.gov and openFDA that return an `ObservedStatus`-shaped record (status word from the closed list, observation date) for one NCT id or application number | `genoarch_casebook.candidates` takes any `StatusSource`; today only the SYNTHETIC replay source exists, and the response shapes were not read (spec section 3 marks the parameters and limits UNVERIFIED) |
| 2 | `genoarch_schema` | Decide whether `AbstentionReason` gains the two reasons the SX3 cards use (`licence_forbids`, `insufficient_credits`) and an A10 value `none` for page-level refusals (`card_missing`, `lint_refused`) | `SX3Abstention.to_platform()` returns `None` for the two page-level reasons because the schema has no A10 reason that fits; cards carry eight A10 reasons and the schema has seven |
| 3 | `genoarch_prov` | Allow an anchor (event count and head hash) for the ledger file to be written as a provenance event, so the tail cut of a ledger is visible to a later `trail_issues` call | The chain alone cannot show a cut tail or an edited-and-re-hashed last entry; `Ledger.anchor()` returns the pair today and the caller must keep it |
| 4 | SX3 specification text | Rename `hypothesis_key` to `hypothesis_hash` in section 2 (`S8iEntry`, `S8iOutcome`, the timeline) and in the stored examples | The repository's secret scan flags a `*_key` field that holds a 64-character digest; the package already serialises `hypothesis_hash` (recipe and value unchanged) |
| 5 | `genoarch_dossier` / S17 | When the S17 renderer ships, replace `LimitsReport`, `Card` and the string models with its types | They are integration shims written from the synthetic example (see the README table) |

## 3. Test commands run (from the repository root)

```
nice -n 10 <python3.12> -m pytest -q -p no:cacheprovider packages/genoarch_casebook
nice -n 10 <python3.13> -m pytest -q -p no:cacheprovider packages/genoarch_casebook
ruff check packages/genoarch_casebook      (0.17.8 in both environments, and 0.4.0)
```

The counts are in the builder's report `IMP34_report.md` (planning folder, outside this repository).
