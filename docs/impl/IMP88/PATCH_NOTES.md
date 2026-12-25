# IMP88 patch notes: changes this wave needs in files it must not touch

Created 2026-12-25. Nothing below is applied; an integration agent decides. Specs are named by file name only. Every figure below was read in this
wave's own runs (Python 3.12 unless said otherwise); no network was used.

## Shared files (root, CI)

1. Root `pyproject.toml`, `Makefile`, CI workflow, hashed locks: no change is proposed. `jsonschema>=4` was added to the `test` extra of
   `packages/genoarch_svcnv/pyproject.toml` only; `requirements-dev.txt` already lists `jsonschema>=4` and the dev lock pins 4.26.0. The new schema test skips
   itself when the library is absent.
2. Ruff settings are used as they stand (line length 160). The three packages are clean at ruff 0.17.8 and 0.4.0 for `check`.
3. No visible page sentence changed, so there is no `PAGE_TEXT_CHANGES.md`.

## Other packages and the shared schema (every row is blocked on an owner register row; not applied)

| Finding | Where | Proposed diff, in words | Blocked on |
|---|---|---|---|
| VER11-021 | the shared event-id and variant-key patterns (the S05 `VariantId` pattern in `genoarch_reconcile`; IFC01-SVID) | Add an `EventId` alternative `sv-<chrom>-<start>-<end>-<type>`, the shape that `genoarch_svcnv` already checks in `inputs.py` and in the new output schema | OWN05-084 (IFC04 adapter and spec-edit themes) |
| VER12-010 | S05 `NextEvidence.source` (a Literal of S01, S03, S04, S05) | Add S16; the pedigree shim keeps a plain string until then | OWN05-236 |
| VER12-011 | `genoarch_schema` `phenopacket.py` abstention detail (cut at 300 characters) | Raise the limit to 400, or shorten the TOO_FEW_INFORMATIVE_MEIOSES message (302 characters) by two or more; the message wording is the spec's, so a person decides | OWN05-236 |
| VER12-007 | `genoarch_pedigree` `run.py` | Withhold points for AR and X-linked runs (keep the Bayes factor) until the grid ranges are the owner's | OWN05-055 |
| VER12-009 | `genoarch_pedigree` `shims.py` and the S04 prefill | One adapter that passes strength only, after the owner decides whole against fractional points | OWN05-053 (D-S16-4) |

## Behaviour changes other readers should know (applied in this wave, inside the three packages)

| Change | Who is affected | Check |
|---|---|---|
| `load_dosage_snapshot(..., synthetic: bool)`, and `GeneTable`, `ReplayFrequencySource`, `RecurrentTable` (`__init__` and `from_text`) take a required keyword `resource_id` (VER11-012) | any caller of the svcnv table builders; the repository holds none outside `genoarch_svcnv`, and `genoarch_svcnv_ext` is unaffected | grep of the whole clone, plus the suites of `genoarch_handoff_chain` and `genoarch_mito_validity_ext` |
| a file set that yields no call returns verdict `abstained` with code `NO_CALLS` (reason `no_evidence_found`) in place of `partial` (VER11-013) | `genoarch_handoff_chain` composes the S20 code table by import, so its register gets the `NO_CALLS` row with no edit | `genoarch_handoff_chain` suite (172 passed) |
| `run` withholds the segregation score when S02's `permits.segregation` is present and is not true, including `"n/a"` (VER12-008); a missing key still passes | `genoarch_report_ext` already maps a non-true permit to false; S02 reports that carry `"n/a"` now block | `genoarch_report_ext` suite |
| `selftest --oracle` accepts only a file inside `examples/` unless `--trust-oracle` is given (VER11-028) | anyone who runs the CLI with an outside oracle | `tests/test_cli_oracle.py` |
| new modules and files: `genoarch_pedigree/multi_family.py`, `genoarch_svcnv/schemas/*.json`, new tests | none | none |

## Left open on purpose

- `genoarch_svcnv_ext.prefetch_frequencies` keeps its own default resource id `synthetic_gnomad_sv` (the finding VER11-012 does not name it). A caller that
  fetches a real table should pass its own id; a later change could make it a required keyword as well.
- `genoarch_svcnv_ext.withdrawal.retained_view` reads some keys of the case's own entries (`recorded_at`, `receipt`, `outcome_kind`, `event_date`) without a
  check (VER23-022 covers the case reference and the entry shape only).
- Compound-heterozygous pair scoring (the second half of S16-17) and the TypeScript port (S16-05) are not built; see the closures table.
