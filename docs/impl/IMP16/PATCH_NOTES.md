# IMP16 patch notes: changes to shared files (proposed, not applied)

IMP16 adds only `packages/genoarch_interop/` and this note, on top of IMP01's branch (`impl-imp01-2026-12-23`). The shared files below were not edited. An
integration agent applies the changes if the owner wants the package in the repository's checks. What was run, from the repository root: the lint command and the
test commands these changes would add (`ruff check packages/genoarch_interop`, `python -m pytest -q`, and `python -m pytest -q` from inside each package); the counts
are in the report.

## 1. `requirements-dev.txt`

No new line is needed beyond IMP01's (`hypothesis>=6`, `jsonschema>=4`): the interop tests use pytest, hypothesis and pydantic only. The optional strict-parse test
uses the `phenopackets` package and skips when it is absent; add `phenopackets` to the dev list only if CI should run it (not installable in this task, UNVERIFIED).

## 2. `.github/workflows/ci.yml`

```diff
-          ruff check core api scripts tests packages/genoarch_schema
+          ruff check core api scripts tests packages/genoarch_schema packages/genoarch_interop
@@
       - name: Tests (packages/genoarch_schema)
         run: python -m pytest -q packages/genoarch_schema
+      - name: Tests (packages/genoarch_interop)
+        run: python -m pytest -q packages/genoarch_interop
```

Each package needs its own pytest call (two `tests` packages cannot be collected in one session; see IMP01's note). The interop `conftest.py` puts `genoarch_schema`
on the path, so the call works from the repository root or from the package folder. A later CI step may set `GENOARCH_PHENOPACKET_STORE_DIR` to a read-only copy
of the Phenopacket Store to run the optional conformance subset (it skips with a visible reason when unset).

## 3. `Makefile`

```diff
 	$(PY) -m pytest -q packages/genoarch_schema
+	$(PY) -m pytest -q packages/genoarch_interop
@@
-	ruff check core api scripts tests packages/genoarch_schema
+	ruff check core api scripts tests packages/genoarch_schema packages/genoarch_interop
```

## 4. `docs/ARCHITECTURE.md` (optional one line in the package list)

Add: `packages/genoarch_interop: interchange layer (variant keys, HGVS gate, abstention converter, Phenopacket import and level-1 export, VCF, gVCF and PED intake);
depends on genoarch_schema and pydantic only; README in the folder.`

## 5. Findings for the owner of IMP01 (no edit made here)

- `ImportReport.dropped` in `genoarch_schema.phenopacket` echoes any short identifier-shaped key, so a subject id used as a map key (`files[].individualToFileIdentifiers.<id>`)
  appears in the report. `genoarch_interop` rewrites such paths to `<key>` on its own copy of the report; a fix at the source would be to treat the children of the two
  map fields as `<invalid_key>` or to use a field-name allow-list.
- `identifier_shape` rejects an id with a long run of digits, so a hexadecimal export id can fail as `packet_id`. `genoarch_interop.export_id` writes the digest with the
  letters a to p for that reason.
