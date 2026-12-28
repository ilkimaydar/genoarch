# IMP57 patch notes: proposals for files this work package did not touch

Research use only. Not medical advice. Output is triage for research and says nothing about a person.

IMP57 adds one package, `packages/genoarch_interop_ext/`, and this folder. It edits no existing file. The changes below are proposals for the integration agent
or the owner; none of them is applied, and each is a draft to read.

## 1. CI and Makefile: nothing needed for the tests

`.github/workflows/ci.yml` (step "Tests (one pytest session for each package under packages/)") and the `test` target of the `Makefile` loop over `packages/*/`,
and `ruff check ... packages` already covers the new folder. The package puts its sibling packages on `sys.path` in its own `conftest.py`, so no install step is
needed. Each package runs in its own pytest session because the test folders share the name `tests` (the same holds for the other packages).

## 2. CI: an OpenAPI currency check and the breaking-change gate (optional, proposed)

Two steps after the "Licence register document is current" step. The first fails when the committed document differs from what the builder writes; the second
fails on a breaking change against the base branch's copy and needs the date because the package never reads a clock.

```diff
       - name: Licence register document is current (ENG-005)
         run: PYTHONPATH=packages/genoarch_resources python -m genoarch_resources check
+      - name: OpenAPI document is current and has no breaking change (IMP57)
+        env:
+          PYTHONPATH: packages/genoarch_interop_ext:packages/genoarch_schema:packages/genoarch_interop:packages/genoarch_prov:packages/genoarch_resources:packages/genoarch_routing:packages/genoarch_gov
+        run: |
+          python -m genoarch_interop_ext.cli build-openapi --out build-openapi.json
+          diff -u packages/genoarch_interop_ext/openapi/openapi.v1.json build-openapi.json
+          git show origin/main:packages/genoarch_interop_ext/openapi/openapi.v1.json > openapi.base.json
+          python -m genoarch_interop_ext.cli diff-openapi openapi.base.json packages/genoarch_interop_ext/openapi/openapi.v1.json --today "$(date -u +%F)"
```

The second command exits 1 on a breaking finding. A deprecation needs the flag, a changelog line naming the operation and an `x-udp-deprecated-since` date;
removal is allowed only after the notice period of decision D-SF4-6 (12 months by default). The base copy will not exist until this package is on `main`.

## 3. `api/`: wire the routes (not done)

`genoarch_interop_ext.build_document()` lists seven operations (`listProfiles`, `importProfile`, `getExport`, `createAttestation`, `listWebhookEndpoints`,
`createWebhookEndpoint`, `deleteWebhookEndpoint`). No route is registered in `api/`. When one is, it should use `problem`, `refusal_problem`,
`abstention_result`, `IdempotencyStore` and `authorize` from this package, so the server and the document stay in step. The attestation route
`POST /v1/attestations` is a pick of this package (the spec names none) and is marked UNVERIFIED in the document.

## 4. `docs/ARCHITECTURE.md`: one row for the package table (proposed)

```diff
+| `packages/genoarch_interop_ext/` | SF4 leftovers: v1 to v2 CaseSpec upgrade, pinned crosswalk, OpenAPI 3.1 document with problem, idempotency and credential rules and a breaking-change gate, webhook signing, RO-Crate export target, MME and tabular serialisers, notebook export; drafts only, nothing is sent (IMP57) |
```

## 5. Documentation that points at this package (proposed)

* `packages/genoarch_schema/README.md` says there is no `from_v1`; it can name `genoarch_interop_ext.upgrade_v1` as the place where the upgrade rule lives.
* `CHANGELOG.md`: one line under the unreleased heading: "genoarch_interop_ext 0.1.0: SF4 interoperability leftovers (draft, research use only)".

## 6. Things to know when merging

* No integration shim exists: every upstream package was present on the base branch.
* The package reads the crosswalk only from a document the caller supplies; the shipped example is synthetic (999xxxx accessions). Real sources need their
  licences read first (SF4 task 1 is outside this work package).
* `openapi/openapi.v1.json` is generated; regenerate it with the `build-openapi` command whenever `api_contract.py` changes. A test fails otherwise.
* Owner decisions D-SF4-1, 2, 3, 4 and 6 are built under the spec's recommended values and labelled DEFAULT_ASSUMED in every output that depends on them.
