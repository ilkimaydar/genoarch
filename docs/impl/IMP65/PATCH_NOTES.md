# IMP65 patch notes: proposed changes to shared files and dependencies on review fixes

Research use only. Created 2026-12-25. Nothing below is applied on branch `impl-imp65-2026-12-25`: the branch touches only
`packages/genoarch_mechanism_ext/**` and `docs/impl/IMP65/**`. Each item is a proposal for the integration agent or the owner.

## 1. Dependencies on the VER13 review fixes (not applied here)

The review `VER13` (27 findings, none P0) is final. Its fix patches were made against the builders' branches and are not on this base. The integration agent applies them;
this branch has no textual overlap with them (it edits no file of `genoarch_mechanism` or `genoarch_omics`).

| Finding | What it is | Effect on this package | What to do |
|---|---|---|---|
| VER13-002, -004, -006 | input values echoed by command lines and by library validation errors | the CLI of this package prints places and error types only and returns 2; every model of this package hides input in errors; lanes and the candidate digest are built through `parse_model`, so a refusal is `BundleInvalid` with places only. `example.py` still calls `Candidate.model_validate` and `Reference.model_validate` on the example's own SYNTHETIC input | apply `VER13_IMP37_fixes.patch` (and the IMP28 one) before this branch, so the omics and mechanism models hide input too |
| VER13-012, -013, -016 | `MT-3243-A-G` is refused by IMP27's and IMP37's patterns and accepted by the shipped `VariantKey` | `prepare` accepts the form as a `VariantKey`, then the omics `VariantLabel` refuses it by place (`$.candidates...`); the test accepts either outcome | owner decision on AM01 (S05 pattern against the shipped key form); then change the omics `VariantLabel` |
| VER13-014 | no A10 reason for the five S06 codes in `CODE_REASONS` | `s06_abstain.S06_CODE_REASONS` is this package's local table (IFC04 TH13 option a) and a test shows `genoarch_interop`'s adapter agrees when it is given the same table | register the four codes in `CODE_REASONS` (or `INFERRED_CODE_REASONS`) once the owner confirms the picks; `LICENCE_GATE` stays a denial (TH14, AM06) |
| VER13-015 | `S07-ABSTAIN-*` codes are not in `CODE_REASONS`; pins are strings, not `PinRef`; S06 has no mechanism per gene | not touched here except the mechanism hand-off below | adapters IFC02-AD01, AD07, AD10 and spec edit AM11 |
| VER13-017 | licence letters A to D against the shipped class names | this package keeps the letters, with `U` failing closed (TH08 option a) | an adapter table; owner decision on the lab class |
| VER13-022 | no S06 to S07 mechanism hand-off, so S07 gives LR 1 to `unknown` | `handoff.s07_candidates` is an integration shim: the mechanism comes from the caller's map, `unknown` is listed by candidate id, nothing is guessed | spec edit AM11 and adapter IFC02-AD01; then drop the shim |

Order for the integration agent: VER13 patches for IMP28 and IMP37 first, then this branch. A second-agent review of this branch has not been done.

## 2. Proposed changes to shared or sibling files (not applied)

1. `genoarch_connectors` live allow-list: the CellGuide host (`cellguide.cellxgene.cziscience.com`) is not on it. A live run needs a reviewed change there; the response shape, the
   cell-type id form in the path and the terms are UNVERIFIED. Until then the adapter works on SYNTHETIC replay fixtures only.
2. `genoarch_omics.models.Reference`: make `build`, `annotation`, `strand`, `paired` and `library` optional for lanes that are not RNA (protein, metabolite). S07 section 2
   gives them to every `Reference`; this package fills `not_applicable`, `False` and `polyA` (`non_rna_reference`). Spec edit first.
3. `genoarch_mechanism`: `persist_class_d_derived` defaults to true, while register decision OD-002 (default A) says a value derived from class D content is never kept. This package
   follows the register. Decide which default is right, then align IMP28.
4. `genoarch_mechanism.registry`: IMP28 blocks Pangolin and SpliceVault for every profile; the OD-031 default allows them request-scoped on the non-commercial vehicle only
   (`s06_registry.gate_module`). Align the two when OD-031 and OD-001 are answered.
5. `genoarch_interop.abstention.CODE_REASONS` (or `INFERRED_CODE_REASONS`): add the S06 codes as in section 1.
6. Root `pyproject.toml`, `Makefile`, `.github/` workflows and `README.md`: add `genoarch_mechanism_ext` to the package list and the test matrix. Not edited here.

## 3. How to run

```sh
python3 -m pytest -q -p no:cacheprovider packages/genoarch_mechanism_ext
GENOARCH_SPEC_DIR=<folder with the stage specifications> python3 -m pytest -q -p no:cacheprovider packages/genoarch_mechanism_ext/tests/test_spec_gated.py
```

The first run skips the 30 spec-gated checks; the second runs them.

## 4. What is still open

* Every decision in the register that this package assumes (OD-001, -002, -003, -004, -005, -006, -011, -017, -028, -031, -054, -055) is open; the labels say `DEFAULT_ASSUMED`.
* No human has read the terms of any source named UNVERIFIED in the README; no clinical geneticist has reviewed the wording; no counsel has reviewed the data flows.
