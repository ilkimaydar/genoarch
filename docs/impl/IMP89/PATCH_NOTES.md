# IMP89 patch notes: findings fixed here, two proposals for other places, and wording the specs leave open

Research use only; nothing here is a clinical statement. Every test and lint result named below was produced by the author of this branch and no
second agent has checked it: all of it is "edited, unverified".

Branch `impl-imp89-2026-12-25` (round R14, pool R14-08) changes only `packages/genoarch_target/`, `packages/genoarch_target_ext/`,
`packages/genoarch_target_sub_ext/`, `packages/genoarch_structure/` and this folder. No golden file changed in any commit. Sections 3 and 4 are
proposals for files that belong to another package: nothing in them is applied.

## 1. What the branch changed

| Finding | Package | Change | Pinned by (test file) |
|---|---|---|---|
| VER16-14 | genoarch_target | `quantile_index` takes the rank in exact arithmetic (`Fraction(str(alpha))`). With floats the rank was one too high for some whole-percent alphas (alpha 0.18, n 149: 124 instead of 123); the old code differed from the exact rank in 231 of the 39,600 pairs (alpha k/100 for k 1 to 99, n 1 to 400). Alphas 0.05, 0.10 and 0.20 showed no difference for n 1 to 400 | `tests/test_conformal.py` |
| VER16-15 | genoarch_target | the comparison of the abstention template with section 5 of the spec file is its own test; it skips with a reason (variable unset, or file missing) instead of passing without comparing. New helper `spec_file_or_skip` | `tests/test_scope_guard.py`, `tests/_helpers.py` |
| VER16-23 | genoarch_target | pin only: the default endpoint is the S09 value, a path the caller sets is the path the output records, and the path is the only field that changes. README conflict table gets a row. The source is unchanged | `tests/test_open_targets_path.py` |
| VER16-24 | genoarch_structure | when the window-mean pLDDT is under the floor but the conservative bound already meets the error budget, the stop message names the floor instead of asking for a budget the bound already meets (section 2 below) | `tests/test_pipeline.py` |
| VER16-25 | genoarch_structure | `harness.py` imports `socket` inside the self-check that traps it, so importing the library loads no network module | `tests/test_no_network.py` |
| VER16-28 | genoarch_target | every `importorskip` of the tests gives a reason; a scan test keeps it so | `tests/test_skip_reasons.py` |
| VER22-014 | genoarch_target_ext | README worked example states the path setup and both commands are run as written by a test | `tests/test_readme_commands.py` |
| VER22-029 | genoarch_target_sub_ext | `parse_mane_tsv` refuses a file that holds only the notice line with the documented `ValueError` (it raised `IndexError`); the test no longer accepts both | `tests/test_annotation.py` |
| VER26-002 | genoarch_target_ext | the spec example comparison skips, with the folder it expects named, when the folder lacks originals (it passed without comparing); the other spec-gated tests of the four packages were run against an empty folder and none failed | `tests/test_example_and_hygiene.py` |

Not redone because the base already holds them: VER22-012, VER22-013 and VER22-017 (fixed by FIX06).

## 2. Wording the specs leave open (package picks, none of them an owner decision)

| Topic | What the specs say | What the package does | What stays open |
|---|---|---|---|
| Open Targets path (VER16-23) | S09 section 3 gives the `/graphql` form and says the path is configurable; S14 gives the `/api/v4/graphql` form (the finding adds S21) | default stays the S09 value; the output records whatever the caller set (pinned) | the correct path is UNVERIFIED (no request was made, none was allowed); the specs need aligning |
| S10 stop sentence when only the pLDDT floor causes the stop (VER16-24) | S10 section 5 gives one sentence for the two codes `low_structural_confidence` and `disordered_region`; the message register row `SI1-M041` holds it, and it names the error budget as the reason | when the bound meets the budget but the floor stops the run, the clause reads "which meets your error budget (at least X), but the window-mean pLDDT is under the floor of F that this step applies at any error budget" (F is the configured floor); in every other case the spec sentence is unchanged, byte for byte | the new clause is package wording, UNVERIFIED, and a second sentence for those codes: the register row `SI1-M041` and the open wording reviews OWN05-047 and OWN05-048 would have to take it up. No page text or web fixture carries it (the fixtures hold only the unchanged budget case), so no page text change is listed |
| Artifact name for the S09 direction (section 3) | S09 section 2 writes `target_assessment.direction` | `target_assessment_direction`, because a dot does not match the artifact-name pattern of `genoarch_dag` | a pick: UNVERIFIED |
| Tissue id form (section 4) | S06 allows `UBERON:` plus seven digits or `SYNTH:` plus a label; S09 allows only the first | the proposed adapter refuses an id of the other form and never maps it | the mapping rule is nobody's decision yet |

## 3. S09 task B1 (edit elsewhere, 8.0 h in the pool): proposal, not applied

The S09 backlog line for B1 has three parts: the Pydantic models (already in `genoarch_target`), `evidence_conflict` in the A10 reason list, and the
`inputs` edges (S10 reads the gene only; S11 and S12 read the direction). The second part is already in `genoarch_schema` (`AbstentionReason.EVIDENCE_CONFLICT`,
commented as added by B1). The third has no home on this tip: no module declares the S09, S10 or S11 stage on `genoarch_dag` (the only registry module of
that kind in the repository belongs to the S21 package).

Where the declaration can go. Not in `genoarch_target`: the library pins a closed dependency list (`test_the_library_depends_on_pydantic_and_the_named_sibling_packages_only`
and two fresh-interpreter tests in `tests/test_no_network.py`), and an import of `genoarch_dag` there made 3 tests fail in a scratch copy. The hand-off package
`genoarch_handoff_target` already has `genoarch_dag` on its test path, already documents the two edges that stay undeclared (`S10_BEFORE_S09`, `UNDECLARED_EDGES`),
and needs one dependency line. The proposal puts the node there.

What the declaration does and does not do:

* S09 requires `gene_identity` (supplied by the case) and produces `target_assessment` and `target_assessment_direction`. A stage that requires the direction
  (S11) is marked ABSTAINED with `upstream_abstained` when S09 abstains; a stage that requires only the gene (S10) runs either way.
* The structure counts stay a case input (`S10_BEFORE_S09`): declared as an edge in both directions, S09 and S10 make a cycle. The third test of the proposal
  shows that the planner raises `CycleError` for the two specs written as they read.
* S12 cannot be declared: the twelve A10 stage names (`A10_STAGE_NAMES`) hold none for S12. Whether it should get one is UNVERIFIED and not decided here.
* Credits are not set: A10 prices the stage per gene and a stage spec holds one number per run, so the price is an open decision.
* The stage function is a parameter; nothing here writes a runner for S09.

Checked in a scratch copy outside the repository (not on the branch): the hand-off package suite 115 passed on Python 3.12 and 3.13 (109 on the branch tip),
`ruff` 0.17.8 and 0.4.0 clean on the files. The diff applies to the branch tip with `git apply --check` (run from the repository root, with the section 4 diff
as well).

```diff
diff --git a/packages/genoarch_handoff_target/pyproject.toml b/packages/genoarch_handoff_target/pyproject.toml
--- a/packages/genoarch_handoff_target/pyproject.toml
+++ b/packages/genoarch_handoff_target/pyproject.toml
@@ -20,6 +20,7 @@
     "genoarch-translation>=0.1.0",
     "genoarch-report>=0.1.0",
     "genoarch-reconcile>=0.1.0",
+    "genoarch-dag>=0.1.0",
     "pydantic>=2.5",
 ]
 
diff --git a/packages/genoarch_handoff_target/genoarch_handoff_target/s09_stage.py b/packages/genoarch_handoff_target/genoarch_handoff_target/s09_stage.py
new file mode 100644
--- /dev/null
+++ b/packages/genoarch_handoff_target/genoarch_handoff_target/s09_stage.py
@@ -0,0 +1,43 @@
+"""The S09 node on `genoarch_dag` (S09 task B1: the `inputs` edges; S10 takes the gene only, S11 and S12 take the direction).
+
+Edges come from artifact names, as everywhere in `genoarch_dag`. The case supplies `gene_identity`. S09 produces its own artifact and
+`target_assessment_direction` (S09 section 2 writes `target_assessment.direction`; a dot does not match the artifact-name pattern of
+`genoarch_dag`, so this name is a pick: UNVERIFIED). A stage that requires the direction is marked ABSTAINED (`upstream_abstained`, nothing runs)
+when S09 abstains (runner rule SF6 4.1, pinned in `genoarch_dag`); a stage that requires only the gene runs either way, which is how S10 is
+declared. The structure counts that S09 reads are NOT an edge: they travel as a case input after S10 has run (`S10_BEFORE_S09` in `s09_s10.py`,
+theme TH16 option a), because the runner has no optional edge (TH15) and a declared S10 to S09 edge would make S09 depend on S10's verdict.
+"""
+
+from __future__ import annotations
+
+from typing import Any, Callable
+
+from genoarch_dag import DeterminismClass, Placement, StageRegistry, StageSpec
+
+from .vocab import STAGE_TO_A10
+
+NODE = STAGE_TO_A10["S09"][0]  # "target_assessment", the A10 stage name of S09
+GENE = "gene_identity"  # supplied by the case (the identity block of the S05 to S09 hand-off); not produced by any stage
+DIRECTION = "target_assessment_direction"  # produced by S09; required by S11 and S12
+
+
+def build_registry(s09_fn: Callable[[Any], Any], version: str) -> StageRegistry:
+    """A fresh registry (the default one is left alone) with the S09 node: t1_api placement, exact determinism. Credits are not set: A10 prices
+    the stage per gene and a stage spec holds one number per run, so the price stays an open decision."""
+    registry = StageRegistry()
+    registry.register(
+        StageSpec(
+            name=NODE,
+            version=version,
+            fn=s09_fn,
+            requires=(GENE,),
+            produces=(NODE, DIRECTION),
+            determinism_class=DeterminismClass.EXACT,
+            placement=Placement.T1_API,
+            idempotent=True,
+        )
+    )
+    return registry
+
+
+__all__ = ["DIRECTION", "GENE", "NODE", "build_registry"]
diff --git a/packages/genoarch_handoff_target/tests/test_s09_stage.py b/packages/genoarch_handoff_target/tests/test_s09_stage.py
new file mode 100644
--- /dev/null
+++ b/packages/genoarch_handoff_target/tests/test_s09_stage.py
@@ -0,0 +1,34 @@
+"""The S09 node: its edges, and the order with S10 and S11 declared the way the spec reads (S09 section 2, theme TH16)."""
+
+import pytest
+from genoarch_dag import CycleError, DeterminismClass, Placement, StageRegistry, StageSpec, plan
+from genoarch_handoff_target.s09_stage import DIRECTION, GENE, NODE, build_registry
+
+
+def _spec(name, requires, produces):
+    return StageSpec(name=name, version="0.1.0", fn=lambda ctx: None, requires=requires, produces=produces,
+                     determinism_class=DeterminismClass.EXACT, placement=Placement.T1_API, idempotent=True)
+
+
+def test_the_node_requires_the_gene_and_produces_itself_and_the_direction():
+    registry = build_registry(lambda ctx: None, "0.1.0")
+    spec = registry.get(NODE)
+    assert (spec.requires, spec.produces) == ((GENE,), (NODE, DIRECTION))
+    assert registry.producer_of(DIRECTION) == NODE
+
+
+def test_s10_reads_the_gene_only_and_s11_reads_the_direction():
+    registry = build_registry(lambda ctx: None, "0.1.0")
+    registry.register(_spec("structure_resolve", (GENE,), ("structure_resolve",)))
+    registry.register(_spec("repurposing_hypotheses", (DIRECTION,), ("repurposing_hypotheses",)))
+    result = plan(registry, [NODE, "structure_resolve", "repurposing_hypotheses"], available=[GENE])
+    assert result.order.index(NODE) < result.order.index("repurposing_hypotheses") and result.skipped == ()
+    assert result.producers_of("structure_resolve") == () and result.producers_of("repurposing_hypotheses") == (NODE,)
+
+
+def test_declaring_both_directions_between_s09_and_s10_is_the_cycle_of_theme_th16():
+    registry = StageRegistry()
+    registry.register(_spec(NODE, ("structure_counts",), (NODE, "target_assessment_gene")))
+    registry.register(_spec("structure_resolve", ("target_assessment_gene",), ("structure_resolve", "structure_counts")))
+    with pytest.raises(CycleError):
+        plan(registry, [NODE, "structure_resolve"])
```

## 4. S09 task B6 (edit elsewhere, 10.0 h in the pool): proposal, not applied

The B6 line has four parts. State of each on this tip:

* S10 adapter: built (hand-off package, `s09_s10.py`; the structure counts are a lower bound; see VER16-20 in section 5).
* Open Targets fallback: built (`negative.py` reads the structure cross-references of Open Targets and counts them as present).
* S06 adapter: not built. IFC03 sketch A03 gives the idea. The proposal below takes the affected-tissue list only (lines 9 and 10 of the IFC03 contract table; the sketch
  lists lines 8 and 10, and line 9 is the tissue list). S06 has no per-tissue covered flag or median value, so no `upstream.s06_expression` is made and S09
  reads every tissue claim as not assessable (the safe direction). An id of the S06 `SYNTH:` form is refused by position and never echoed.
* UBERON expansion with a pinned OLS: not built and not proposed as code. There is no OLS row or adapter in `genoarch_connectors` (the host table has only the
  EBI host shared with other resources), and the API shape and the direction of the expansion are UNVERIFIED: the spec says only "tissue covered through UBERON
  ancestors" and "UBERON expansion (OLS pinned)". This part needs the licence and pin decision for OLS first.

Checked in the same scratch copy as section 3: 3 new tests pass, `ruff` clean, the refusal code `HO_BAD_SHAPE` is in the closed list of the package.

```diff
diff --git a/packages/genoarch_handoff_target/genoarch_handoff_target/s06_s09.py b/packages/genoarch_handoff_target/genoarch_handoff_target/s06_s09.py
new file mode 100644
--- /dev/null
+++ b/packages/genoarch_handoff_target/genoarch_handoff_target/s06_s09.py
@@ -0,0 +1,28 @@
+"""S06 to S09 (IFC03 rows 9 and 10, sketch A03): the affected-tissue list for the S09 target block.
+
+S06 allows `SYNTH:` tissue ids (genoarch_mechanism, models.UberonId) and S09 allows only `UBERON:` plus seven digits (genoarch_target, models.UBERON_PATTERN).
+An id of the other form is refused by position and never echoed: a guessed mapping would turn a tissue that the data do not cover into one that they do.
+S06 gives no per-tissue coverage or median value, so no `upstream.s06_expression` is made and S09 reads every tissue claim as not assessable (IFC03 A03).
+"""
+
+from __future__ import annotations
+
+import re
+from collections.abc import Iterable
+
+from genoarch_target.models import UBERON_PATTERN
+
+from .errors import refuse
+
+ROWS = ("IFC03-L009", "IFC03-L010")
+
+
+def s06_affected_tissues(tissues: Iterable[str]) -> list[str]:
+    """The ids S09 reads as `affected_tissues`, in the order S06 gave them and without repeats."""
+    out: list[str] = []
+    for position, item in enumerate(tissues, start=1):
+        if not isinstance(item, str) or not re.fullmatch(UBERON_PATTERN, item):
+            raise refuse("HO_BAD_SHAPE", f"affected tissue {position} is not an UBERON id of the form S09 reads", rows=ROWS)
+        if item not in out:
+            out.append(item)
+    return out
diff --git a/packages/genoarch_handoff_target/tests/test_s06_s09.py b/packages/genoarch_handoff_target/tests/test_s06_s09.py
new file mode 100644
--- /dev/null
+++ b/packages/genoarch_handoff_target/tests/test_s06_s09.py
@@ -0,0 +1,23 @@
+"""S06 to S09: the affected-tissue list (IFC03 rows 9 and 10)."""
+
+import pytest
+from genoarch_handoff_target import HandoffRefused
+from genoarch_handoff_target.s06_s09 import s06_affected_tissues
+from genoarch_target.models import Target
+
+
+def test_ids_pass_in_order_without_repeats():
+    assert s06_affected_tissues(["UBERON:9999992", "UBERON:9999991", "UBERON:9999992"]) == ["UBERON:9999992", "UBERON:9999991"]
+
+
+def test_a_synthetic_id_of_s06_is_refused_by_position_and_never_echoed():
+    with pytest.raises(HandoffRefused) as caught:
+        s06_affected_tissues(["UBERON:9999991", "SYNTH:TISSUE_A"])
+    refusal = caught.value.refusal
+    assert refusal.code == "HO_BAD_SHAPE" and "tissue 2" in refusal.detail and "TISSUE_A" not in refusal.detail and refusal.rows == ("IFC03-L009", "IFC03-L010")
+
+
+def test_the_list_builds_an_s09_target():
+    tissues = s06_affected_tissues(["UBERON:9999991"])
+    target = Target(gene={"ensembl": "SYNTH:GENE_C", "symbol": "GENE_C"}, disease={"id": "SYNTH:DIS_3"}, affected_tissues=tissues)
+    assert target.affected_tissues == ["UBERON:9999991"] and target.upstream is None
```

## 5. Rows the branch leaves open, and what the integration step needs

* VER16-16 (NOT_DONE). S09 section 5 gives one exact message with the evidence clause "is absent | conflicts (classes)"; section 7 says an Open Targets error ends
  in FAILED with a refund; the S09 output has no failed status (decisions: abstain, no_modality_fit, proceed_with_flags, proceed) and the live client (task B3)
  is not built. What a failed lookup says needs a third clause in the spec or a status in the output. No row of the OWN06 register names it (OWN05-047 and
  OWN05-048 are the nearest, on wording review). Proposed new owner row for the register keeper: question "what does S09 say when the Open Targets lookup itself
  fails", options (a) a third clause in the exact message, (b) a failed status in the output and the schemas, (c) nothing until B3 exists; no default is taken here.
* VER16-20 (already built). The adapter exists (`structure_counts`, `with_structure_counts` in the hand-off package; the S09 side `retrieval.structure_counts` in
  `genoarch_target_ext`), with 11 passing tests in `test_s09_s10.py`. One residual: the adapter leaves `StructureIn.pin` unset, so the claim
  `no_experimental_structure` reads NOT_ASSESSABLE (the safe direction). Where the pin sits is an edit to the S10 contract (theme TH27), not to these packages.
* Owner rows, not touched: VER16-05 (OWN05-102), VER22-028 and VER22-D1 (OWN05-276).
* Message register: see the second row of section 2 (`SI1-M041`).
* Not checked here: pytest 8.0 and 8.1 with the `reason` argument of `importorskip` (the lock pins 9.2.0; the requirement is `pytest>=8`): UNVERIFIED.
