# IMP15 patch notes: changes to shared files and hand-offs (proposed, not applied)

IMP15 adds only `packages/genoarch_privacy/` and this note. No shared file was edited. The commands below were run from the repository root and
passed: `ruff check core api scripts tests packages/genoarch_schema packages/genoarch_privacy` and `python -m pytest -q packages/genoarch_privacy`
(counts are in the report). The package suite also ran under Python 3.11 and 3.12 (CI uses 3.12); Python 3.10, the package floor, was not run
(UNVERIFIED; the syntax was checked with `ast.parse(..., feature_version=(3, 10))`). No workflow was run.

## 1. `requirements-dev.txt`

The same two libraries as IMP01 proposed; nothing more is needed if that change is applied.

```diff
 -r requirements.txt
 pytest>=8
 httpx>=0.27
 ruff>=0.4
+hypothesis>=6
+jsonschema>=4
```

The floors are the major versions of what ran (hypothesis 6.177.3, jsonschema 4.26.0, pydantic 2.14.4); older versions were not tried (UNVERIFIED).
Without hypothesis the package skips `tests/test_properties.py` by itself (`conftest.py`); without jsonschema the schema tests fail at import.

## 2. `.github/workflows/ci.yml`

```diff
       - name: Lint
         run: |
-          ruff check core api scripts tests packages/genoarch_schema
+          ruff check core api scripts tests packages/genoarch_schema packages/genoarch_privacy
           node --check web/js/engine.js
@@
       - name: Tests (packages/genoarch_schema)
         run: python -m pytest -q packages/genoarch_schema
+      - name: Tests (packages/genoarch_privacy)
+        run: python -m pytest -q packages/genoarch_privacy
```

The hunks are shown on top of the IMP01 change. One pytest call per package, for the reason in the IMP01 note: two packages that each have a `tests`
package cannot share a session. The package `conftest.py` puts this package and the sibling `genoarch_schema` on `sys.path`, so no install step is
needed. The package reads the repository's own `web/data/index.json.gz` (read only) for the eponym and gene guard. Tests that need that file skip
themselves when it is absent: a copy of the two packages without `web/` and without git ran here with no failure (the counts are in the report), and
without the index the guard is empty, so capitalised unknown words are flagged for review instead.

## 3. `Makefile`

```diff
 test:             ## pytest: core, API, JS parity on the mini fixture
 	$(PY) -m pytest -q
 	$(PY) -m pytest -q packages/genoarch_schema
+	$(PY) -m pytest -q packages/genoarch_privacy
@@
 lint:             ## ruff and node --check, as in CI
-	ruff check core api scripts tests packages/genoarch_schema
+	ruff check core api scripts tests packages/genoarch_schema packages/genoarch_privacy
```

## 4. `docs/ARCHITECTURE.md` (optional one line in the package list)

Add: `packages/genoarch_privacy: privacy checks before any payload leaves the browser (identifier detection and replacement, structured-field policy,
re-identification score against a reference set, abstention); a Python reference for the browser Worker; depends on pydantic and genoarch_schema; README
and port notes in the folder.`

## Things that need no change

* The root `pyproject.toml` and `.gitignore`: the package has its own `pyproject.toml` (no ruff section, so ruff uses the root settings), and hypothesis
  writes its own ignore file inside `.hypothesis/`.
* `core/`, `api/`, `web/`: untouched. The label table is read from `web/data/index.json.gz` and nothing from it is copied into the package.

## Hand-offs for the integration agent and the owners

1. **The F1 projections and `GovProjection` do not match.** SF3 section 2 types `gov` as the F1 projection plus `reid_tau`, and the four SF3
   example requests carry a `gov` block of 11 keys, which `GovProjection` copies: `governance_id`, `record_version`, `governance_hash`, `data_class`,
   `deid_method`, `deployment_kind`, `egress_ceiling`, `processors_allowed`, `generative_model_use`, `contains` (the seven F1 flags) and `reid_tau`.
   The other F1 projections differ. The SF1 reference `projection()` (`SF1_examples/gate_reference.py` in the plan folder) returns `governance_id`,
   `data_class`, `egress_ceiling`, `generative_model_use`, `controlled_access`, `status`, `governance_hash`, `retention_class`, `licence_mode`,
   `sharing_level` and `operator_profile`. The `StageView` of the IMP14 branch (`packages/genoarch_gov/genoarch_gov/projection.py`, read only; not
   part of this base) has 12 fields: `governance_hash`, `status`, `data_class`, `deployment_kind`, `egress_ceiling`, `generative_model_use`,
   `retention_class`, `licence_mode`, `sharing_level`, `operator_profile`, `controlled_access` and `contains_free_text`. All models here are closed, so
   neither can be passed as it is, and neither carries `reid_tau`. `assess` reads only `reid_tau`, `data_class`, `egress_ceiling`,
   `contains.free_text`, `contains.genotype_data`, `governance_hash` and `record_version` (and checks `processors_allowed` for repeats); the other
   fields are carried because the examples carry them. The `GovernanceRecord` of `genoarch_schema` has no projection method and no `reid_tau`.
   Either the gate library's projection grows `record_version`, `contains.genotype_data` and `reid_tau` and `GovProjection` is cut to the keys it
   reads, or the caller builds the projection from the record. This ten-line adapter was tried on the six SYNTHETIC records of the IMP01 fixtures
   (all six converted); it is not in the package because the package would then depend on the governance model:

   ```python
   from genoarch_privacy.models import GovProjection

   def gov_projection(rec, reid_tau=0.05):
       return GovProjection(
           governance_id=rec.governance_id, record_version=rec.record_version, governance_hash=rec.audit.entry_hash,
           data_class=rec.data_class, deid_method=rec.deid_method, deployment_kind=rec.deployment_kind,
           egress_ceiling=rec.egress_ceiling, processors_allowed=list(rec.processors_allowed),
           generative_model_use=rec.generative_model_use, contains=rec.contains.model_dump(), reid_tau=reid_tau)
   ```

2. **`reid_tau` has no home yet (D-SF3-2 option a).** F1's schema is closed at `cgr/1.0`; storing tau needs `cgr` 1.1 with an enum of 0.02, 0.05 and
   0.10, tightening at once and loosening only with a live attestation (D-SF3-2, SF3 section 10). Until then the request carries `gov.reid_tau`, and the
   default 0.05 applies when it is absent. The package does not decide who may loosen it.
3. **Keyed hashes (F3-11, D-SF3-6 option c, per account).** `derive_account_key(deployment_key, account_id)` and `scoped_hmac(obj, key, purpose)` give
   `hmac-sha256:<hex>` tokens; `spec_hash_token` and `params_hash_token` are the two named uses. Equal profiles in two accounts get different tokens, so
   there is no cross-account dedup. For A10, F2 and F6 (F3-11 asks for these notes): SF3 section 12 says an unkeyed `spec_hash` of a rare profile can be
   guessed and that `case_record.label` should stay on the device, so a stored `spec_hash` or `params_hash` should be the keyed token. Where the
   deployment key lives, and which code may hold an account key, is not decided here: the package never creates, stores, logs or prints a key, and
   `log_view` holds only the keyed token of a report. A10's tables and F2's and F6's code were not read, so what they store today is UNVERIFIED.
4. **`field_actions` paths.** A path starts with the key of `fields` (for example `/phenopacket/subject/id`) so that it says which document it belongs
   to. A key that is not on the allow-list appears as `<unlisted_field_n>` (numbered in sorted key order), never as written, because a key can hold an
   identifier. A review panel that wants to show the user which field was left out has to map that number back itself.
5. **Some tests depend on the content of the repository index.** A report made with the repository table stamps the index file hash, the ontology
   version and the annotation release (`resources.label_table`). The tests that use that table (the `real_ctx` fixture) assert things about specific
   labels, and `tests/golden/recall_report.json` holds the recall figures over it. The report goldens of examples A to D use the small SYNTHETIC table
   and do not depend on the index. After the index is rebuilt, read any failure before rewriting a golden with
   `GENOARCH_UPDATE_GOLDEN=1 python -m pytest -q packages/genoarch_privacy`. The recall figures are on synthetic notes only (README, "The recall harness").
6. **Environment variables the package reads:** `GENOARCH_PHENOPACKET_STORE_DIR` (optional; a local Phenopacket Store extraction, read only, used by
   one test and by `build_corpus_from_store`), `GENOARCH_UPDATE_GOLDEN`, `GENOARCH_HYPOTHESIS_EXAMPLES` (default 120) and `GENOARCH_ALLOW_NETWORK`
   (tests refuse network access unless it is 1; no test needs it).
7. **Not wired.** `assess` is a pure function; nothing in the package sends, stores or logs a request. Whoever builds `egress.send` (F3-10) has to call
   `assess` before `gov.check` for every outward flow, and has to treat the report's verdict, not the redacted text alone, as the answer. The browser
   Worker, the review panel (F3-05), the corpus snapshot (F3-07), the ladder simulator (F3-09) and the ladder levels g2 and g4 are not built.
