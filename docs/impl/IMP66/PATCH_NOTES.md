# IMP66 proposed changes to shared files (not applied; this branch edits only the new package and this folder)

Created 2026-12-25.

## 1. CI

None needed: the workflow runs one pytest session for each directory under `packages/`, so the new package is picked up. The suite takes a few seconds and needs no network.

## 2. `genoarch_routing.deposit`: take the required scope as an argument (SB7-D2)

Today the builder and `package_state` check the scope name `repository_deposit` only. This package checks the scope the setting names first and hands the builder a copy
renamed to `repository_deposit`. A cleaner change:

```diff
--- a/packages/genoarch_routing/genoarch_routing/deposit.py
+++ b/packages/genoarch_routing/genoarch_routing/deposit.py
@@ def build_deposit_package(
     gov_decision: Optional[Mapping[str, Any]] = None,
     cascade_status: str = "ANSWERED",
+    required_scope: str = "repository_deposit",
 ) -> Dict[str, Any]:
@@
-    if not attestation_is_live(inp.get("consent"), scope="repository_deposit", on=on):
+    if not attestation_is_live(inp.get("consent"), scope=required_scope, on=on):
@@ def package_state(
+    required_scope: str = "repository_deposit",
@@
-    if not attestation_is_live(attestation, scope="repository_deposit", on=on):
+    if not attestation_is_live(attestation, scope=required_scope, on=on):
```

## 3. `genoarch_routing`: digit-free generated ids

Make `event_id`, `package_id` and any other id built from a hash slice avoid nine digits in a row, for example with the `opaque_id` helper of `genoarch_routing_ext.common_ext`
(digits 0 to 9 written as g to p). Check first whether those ids reach a model that runs `identifier_shape`.

## 4. VER13 fixes

`VER13_IMP29_fixes.patch` (the `hide_input_in_errors` fix, VER13-006, and the others) is not in the base of this branch. This package does not depend on it.

## 5. Architecture note

One line for `docs/ARCHITECTURE.md` under Step 8, if the owner wants it: "`genoarch_routing_ext`: owner-decision tasks of S08 and SB7 under DEFAULT_ASSUMED settings."
