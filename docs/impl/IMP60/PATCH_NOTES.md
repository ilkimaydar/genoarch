# IMP60 patch notes (proposals only)

IMP60 adds `packages/genoarch_variants_ext/` and edits nothing else. Everything below is a proposed change to a file that IMP60 may not touch. None of it is
applied, and each hunk was written against the text of the base branch `integration-r12-2026-12-25`. Status of every proposal: edited, unverified (author
reading only; no second-agent check).

## 1. Dependencies on the VER11 review of IMP22 (read, not applied)

The coordinator's note says the base clone holds none of the VER11 fixes. The clone's history shows otherwise for the first one: commit `3bf376a` (subject names
VER11-001) is an ancestor of this branch, and `build_check.decide_build` already requires a declaration or an unusable panel before a header may stand in
(`genoarch_variants/build_check.py`, the comment above the `if claimed and (declared_build or test is None)` line). The commits for VER11-004, -005 and -007 are
also in the history. VER11-002 is not fixed. IMP60 applied none of these patches and removed nothing; the integration agent should compare commit `3bf376a` with
`VER11_IMP22_fixes.patch` before applying the patch a second time.

| Finding | What it means for this package | What IMP60 does |
|---|---|---|
| VER11-001 (build from header alone) | Any test that calls `run_s02` must declare the build, or the run abstains with BUILD_UNDETERMINED. S02 section 4.3 reads "Determined iff exactly one build is supported and the header does not contradict it. A declared build is a hypothesis": the header may contradict, nothing there lets it declare, so the fix matches the wording (my reading; the spec owner confirms). | The one test that calls `run_s02` uses IMP22's own synthetic file, which has enough panel hits to determine the build (it passes with the fix); the T-04 self-check treats a file with fewer hits than `n_min` as an abstention, never a build. |
| VER11-002 (sample names such as `S` or `pass` raise EgressViolation) | `run_s02` raises instead of abstaining. Which strings the egress check covers is a design decision, so no fix is proposed here. | `companion.run_job` catches `EgressViolation` and returns the fixed refusal EGRESS_REFUSED with no partial output (test `test_an_egress_violation_inside_the_pipeline_becomes_a_refusal_not_a_crash`). Nothing is changed in `genoarch_variants`. |
| VER11-008 (pydantic errors echo typed values) | Not used here: this package raises `IngestError(code, text)` with fixed text and turns schema errors into codes (`row0:METHOD`). | Test `test_error_text_never_repeats_a_line_of_the_input` plants a canary in six inputs. |
| VER11-014 (socket-refusal tests accept any OSError) | The refusal tests of this package would pass on a timeout. | The guard raises its own `NetworkRefused`; tests assert that type. |
| VER11-015 (`Declared` takes `CHM13`, not `T2T_CHM13`) | IFC04 TH05 names `T2T_CHM13`. | `s02_build_label()` maps `T2T_CHM13`, `T2T-CHM13` and `CHM13` to the spelling `Declared` accepts; panel files use that spelling. |
| VER11-016 (genotypes are integer tuples) | The sealed bundle keeps them as JSON lists of integers and `null`, as `SampleCall.gt` holds them; no `0/1` text. | `sealed.export_records`. |
| VER11-017, -018, -030 (three abstention shapes, resource rows without PinRef, three risk-ledger shapes) | Adapter work for INT09. | Abstentions come from `make_abstention`, so they change with IMP22; `exon_pin_resource_row` returns the IMP22 resource-row shape. |
| VER11-031 (an empty gene list gives `abstained` with no reason) | Same defect class in `lens.gene_level_lenses`. | Fixed in this package: an empty list raises NO_CANDIDATE_GENES (an input error). `genoarch_variants.coverage_for_run` is left as VER11 found it. |

Classification of the pool tasks against the intended behaviour (VER11 applied): none of the ten tasks needs a VER11 fix to work. SB1-01 and SB1-11 stay
PARTIAL or BUILT as stated in `NOTES.md`; T-04 relies on VER11-001 only for its abstention wording.

## 2. Proposed diffs

### 2.1 `genoarch_variants/models.py` (SB1-01: `S02Report.upstream`, `VariantSet.callable`)

```diff
-    pipeline: Optional[dict[str, Any]] = None  # SB1 2a fingerprint summary (closed vocabulary, no text from the file)
+    pipeline: Optional[dict[str, Any]] = None  # kept for readers of R12 reports
+    upstream: Optional[dict[str, Any]] = None  # SB1-01: the spec's name, same content as `pipeline`
```

```diff
     sample_map: dict[str, str] = field(default_factory=dict)  # pseudonym -> original name; never exported
+    callable: Optional[Any] = None  # SB1-01: the callable mask of the same file (memory only; `genoarch_variants_ext.amend.CallableHandle` is the wrapper)
```

`pipeline.py` would fill both from `build_fingerprint(...)` and `mask_from_vcf(...)`. Until then `amend.amend_report` and `amend.attach_callable` give the same
result from outside.

### 2.2 `genoarch_reconcile/models_s05.py` (SB1-15, conflict SB1-C10)

```diff
-    source: Literal["S01", "S03", "S04", "S05", "5a", "5b", "6a"]
+    source: Literal["S01", "S03", "S04", "S05", "SB1", "5a", "5b", "6a"]
```

and, in `NextKind` (line 20), the two kinds `coverage_gap_fill` and `prior_test_coverage_request` (SB5-10 adds the same two). `next_evidence_from_lenses`
returns dictionaries `{gene, kind, test_id}` meanwhile. Cost classes C3 and C0 and a null gain are the spec's own picks (SB1 section 5).

### 2.3 `genoarch_report` (S17, conflicts SB1-C2 and SB1-C11)

No code change: `CoverageSource(source="SB1", rows=...)` already accepts the rows from `s17_coverage_source`. Proposed wording for S17 section 4.3: "A source
may report `assessed_adequately`, `assessed_with_gaps` or `not_assessed` per gene; SB1 sends state and payload; S17 keeps `coverage_unknown` as its default
and its own `NEG_TEXT`."

### 2.4 `genoarch_intake` and S19 (conflicts SB1-C3 and SB1-C6)

No code change: `feeds_s02_from_ledger` reproduces the lists that `genoarch_schema.intake` builds (same sequencing-method rule). For the S19 text: "unknown
coverage becomes SB1's COVERAGE_UNKNOWN (naming the test), not an S02 abstention"; S19 request codes `ASK_COVERAGE:Txx` suppress SB1's own request.

### 2.5 IFC01 contract table (two rows that need a mapping table neither spec writes)

* `X_SB1` (`denovo_permit` ok, limited, not_assessed against `permits.denovo` true, false, "n/a"): proposed table in `amend.DENOVO_MAPPING`; a fingerprint can lower a
  true permit to "limited", never raise one, and an unassessed read support adds an `unassessable` QC row and caps the tier at B only when the permit is true.
* `S02COV` (`Coverage` word to source kind): proposed table in `ledger.KIND_FOR_COVERAGE`. Both tables are UNVERIFIED.

## 3. Shared files for the integration agent

* Root `pyproject.toml`: the package has its own `pyproject.toml` (name, version, dependencies). Add `packages/genoarch_variants_ext` to the root test paths and the
  import-order setting if the root lists packages by name.
* `.gitleaksignore`: nothing needed (hash fields are named `sha256`, `mac` or `*_sha256`; test keys are built from `bytes(range(...))`).
* `docs/ARCHITECTURE.md`: one line under Step 2: "genoarch_variants_ext holds the ingestion leftovers (SB1-01, 06, 09, 10, 11, 15; S02 T-04, 07, 13, 15)".
