# IMP96 proposed diffs (to other packages and shared files; nothing here is applied)

Research use only. Every diff below touches a package or file that IMP96 may not edit. An integration agent applies it, or the owner decides. Each diff was produced against the
base branch of this wave and applies with `git apply`.

## 1. VER19-008, the part in packages/genoarch_interop_ext (IMP57)

The source of `genoarch_interop_ext` imports `genoarch_schema`, `genoarch_interop`, `genoarch_prov`, `genoarch_resources` and `genoarch_routing`, and `pyproject.toml` declares
`pydantic` only. IMP96 declared the siblings for `genoarch_phenotyping_ext` and `genoarch_privacy_ext` and added `requires-python` to `genoarch_governance_ext`; this is the same change
for the fourth package of the finding, which lies outside the paths of this wave.

```diff
--- a/packages/genoarch_interop_ext/pyproject.toml
+++ b/packages/genoarch_interop_ext/pyproject.toml
@@ -7,8 +7,15 @@
 version = "0.1.0"
 description = "Genoarch interoperability leftovers (SF4 R2 slice): CaseSpec upgrade, crosswalk, RO-Crate, MME and tabular serialisers, notebook export, webhooks, OpenAPI document and diff gate (research use only)"
 requires-python = ">=3.10"
-# sibling packages in this repository (genoarch-schema, genoarch-interop, genoarch-prov, genoarch-resources, genoarch-routing) are found through conftest.py in the tests
-dependencies = ["pydantic>=2.5"]
+# sibling packages of this repository (packages/), found through conftest.py in the tests; the source imports each of them (VER19-008)
+dependencies = [
+    "pydantic>=2.5",
+    "genoarch-schema>=0.1.0",
+    "genoarch-interop>=0.1.0",
+    "genoarch-prov>=0.1.0",
+    "genoarch-resources>=0.1.0",
+    "genoarch-routing>=0.1.0",
+]
 
 [project.optional-dependencies]
 # tests and tooling only
```

A matching test is the file `tests/test_pyproject_deps.py` of `genoarch_privacy_ext` with `OWN = "genoarch_interop_ext"` and the expected set
`{"genoarch_interop", "genoarch_prov", "genoarch_resources", "genoarch_routing", "genoarch_schema"}`; it fails on the present pyproject and passes after the diff.
