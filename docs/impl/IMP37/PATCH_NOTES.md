# IMP37 patch notes: changes to shared files (proposed, not applied)

IMP37 adds only `packages/genoarch_omics/` and this note, on top of `fix06-shield-2026-12-25`. No shared file was edited. An integration agent applies the
changes below if the owner wants the package in the repository's checks. Commands run from the repository root: `python -m pytest -q packages/genoarch_omics` on
Python 3.12 and 3.13 (about 25 seconds each, no network), and `ruff check packages/genoarch_omics` at 0.4.0 and 0.17.8 (the counts are in the report).

## 1. `.github/workflows/ci.yml`

```diff
-          ruff check core api scripts tests packages/genoarch_schema packages/genoarch_interop
+          ruff check core api scripts tests packages/genoarch_schema packages/genoarch_interop packages/genoarch_omics
@@
+      - name: Tests (packages/genoarch_omics)
+        run: python -m pytest -q packages/genoarch_omics
```

The package needs numpy, pydantic, hypothesis and jsonschema (hypothesis and jsonschema tests skip when absent). It needs its siblings `genoarch_schema`,
`genoarch_interop`, `genoarch_resources`, `genoarch_prov` and `genoarch_qa` next to it; its `conftest.py` puts them on the path.

## 2. `Makefile`

```diff
+	$(PY) -m pytest -q packages/genoarch_omics
-	ruff check core api scripts tests packages/genoarch_schema packages/genoarch_interop
+	ruff check core api scripts tests packages/genoarch_schema packages/genoarch_interop packages/genoarch_omics
```

## 3. `requirements-dev.txt`

Add `numpy>=1.24` if it is not already listed (the package's own dependency; the root file may list it for another package).

## 4. `docs/ARCHITECTURE.md` (optional one line in the package list)

`packages/genoarch_omics: Step 7 multi-omics corroboration (S07 with 7d episignatures and 7e long-read evidence): likelihood ratios, the calibrated-power rule,
abstention with reasons; depends on pydantic, numpy and four sibling packages; README in the folder.`

## 5. Findings for other owners (no edit made here)

- S07 section 4 and SB6 conflict row 3 say the no-hit likelihood ratio uses the upper noise-hit bound; the S07 example file and script use the lower bound
  (0.3027 against 0.3114). The package follows the text and reproduces the example's numbers in a test. The spec owner should pick one wording.
- S07 section 2 has no field for the sample's own build, annotation, strand, pairing and library, although section 4 gates on them; `SampleDescriptor` is a shim.
- S05 does not carry `mechanism`, `s04_bin` or `expected_fc`; `candidates_from_s05` defaults the mechanism to `unknown`, which can never contradict.
