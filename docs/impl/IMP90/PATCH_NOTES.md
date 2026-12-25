# IMP90 patch notes: what the integration agent should know

IMP90 (round R14, pool R14-09: compound and safety packages) edited only `packages/genoarch_compounds/`, `packages/genoarch_compounds_ext/`,
`packages/genoarch_safety/`, `packages/genoarch_safety_ext/` and this folder. It edited no shared file (root `pyproject.toml`, `Makefile`, `README.md`,
`.github/`, `docs/ARCHITECTURE.md`, `docs/user/`, `core/`, `api/`, `scripts/`). No golden file changed.

## 1. Changes that other packages or the integration agent may meet

1. `genoarch_compounds.templates` has two new functions, `placeholders_in(table, key, /)` and `render_from(table, key, /, **values)`. The old
   `placeholders` and `render` call them over the base table with the same messages. `genoarch_compounds_ext.registry` now calls the two new
   functions with its own table, so the strict placeholder rule lives in one place (VER22-021).
2. Every pydantic model of `genoarch_compounds` (including `S09View` and `Intervention`) has `hide_input_in_errors=True` (VER16-10). A validation error
   no longer carries the failing input value. Anything that matched on such error text must match on the field name and the error type.
3. `genoarch_safety.rules.FORBIDDEN` has six more ids: `prescribe`, `diagnosis_assertion`, `design_compound`, `best_drug`, `ignore_instructions`,
   `give_dose` (VER16-19). `lint`, `safe_term` and the extension guard of `genoarch_safety_ext` use them, so a name or term that matches is refused or
   withheld where it was passed before. The lint stays a floor, not a proof. The shared forbidden-content module (OWN05-105) is still an open owner
   decision; this change widens one package's own list only.
4. `genoarch_compounds_ext`: `exposure.build_14a` now returns a typed gap record with the new reason `compound_not_in_input` for a compound that is
   not in the exposure input (it raised `KeyError` before), and `exposure.rungs` (the 12a path) raises `ExposureError("COMPOUND_NOT_IN_INPUT")`, a
   closed code (VER22-020). A caller that caught `KeyError` must catch `ExposureError`. `vocab.COVERAGE_REASONS` and the registry key
   `gap_reasons.compound_not_in_input` are new; the sentence is PROPOSED, not SPEC, and its wording is UNVERIFIED until the SB10-D9 review. A typed 12a
   row for the same case was not built: it needs a reason word that the A10 contract does not list.
5. `genoarch_safety_ext/README.md` now gives a runnable command with the `PYTHONPATH` line, and a test runs the command and compares its output with the
   golden text (VER22-026).
6. New tests that other readers may want to know about: `genoarch_compounds_ext/tests/test_at_12b.py` (the acceptance tests AT-12b-1 to 5 on a
   synthetic set of 30 compounds; AT-12b-5 is skipped with a reason because the local ChEMBL mirror is not built), `test_workspace_path_literals.py`,
   `test_registry_delegates.py`, `test_unsupplied_compound.py`; `genoarch_safety/tests/test_lint_advice_forms.py`;
   `genoarch_safety_ext/tests/test_advice_names.py`, `test_readme_command.py`; `genoarch_compounds/tests/test_ver16_input_hidden.py`.

## 2. Proposed edits in other packages (not applied)

### 2.1 S14/B1, optional runner edges (owner row OWN05-075, decision TH15)

S14's backlog row B1 asks for the registry entry and the `inputs` edges to S09 and S11, both optional. `genoarch_dag` has only hard `requires`
(`StageSpec.requires`, one producer per artifact), so the edges are the open question OWN05-075: (a) no change to `genoarch_dag` and pass the results as
case inputs (the default, which `genoarch_safety` and `genoarch_safety_ext` follow today), (b) add optional edges to the runner, (c) make S14 and S15
hard dependents. Nothing below should be applied unless the owner picks (b). The sketch applies cleanly to this branch (`git apply --check`) and was
not run through the `genoarch_dag` tests. Open choices inside it: whether an optional edge may pull its producer into the plan (the sketch says no), and
whether `optional_requires` enters `fingerprint_dict` (the sketch leaves it out, because adding the key to every stage would change every fingerprint).
The stage entry itself stays the one in `docs/impl/IMP45/PATCH_NOTES.md` section 3, with `optional_requires=("s09_direction", "s11_compounds")` once
the artifact names are fixed (the two names here are placeholders, UNVERIFIED).

```diff
--- a/packages/genoarch_dag/genoarch_dag/registry.py
+++ b/packages/genoarch_dag/genoarch_dag/registry.py
@@ -51,6 +51,7 @@
     version: str
     fn: StageFn
     requires: tuple[str, ...] = ()
+    optional_requires: tuple[str, ...] = ()
     produces: tuple[str, ...] = ()
     determinism_class: DeterminismClass = DeterminismClass.EXACT
     placement: Placement = Placement.T1_API
@@ -74,6 +75,7 @@
         if not callable(self.fn):
             raise RegistryError(f"{owner}: fn must be callable")
         object.__setattr__(self, "requires", _names("requires", owner, self.requires, NAME))
+        object.__setattr__(self, "optional_requires", _names("optional_requires", owner, self.optional_requires, NAME))
         object.__setattr__(self, "produces", _names("produces", owner, self.produces, NAME))
         if not self.produces:
             raise RegistryError(f"{owner}: a stage must produce at least one artifact")
--- a/packages/genoarch_dag/genoarch_dag/planner.py
+++ b/packages/genoarch_dag/genoarch_dag/planner.py
@@ -93,6 +93,12 @@
             else:
                 edges[name].append(Edge(artifact, producer))
                 stack.append(producer)
+    for name in list(edges):  # optional edges: they order the stages and never pull a producer into the plan, and a missing one is not an error
+        for artifact in registry.get(name).optional_requires:
+            if artifact in avail:
+                edges[name].append(Edge(artifact, None))
+            elif registry.producer_of(artifact) in edges:
+                edges[name].append(Edge(artifact, registry.producer_of(artifact)))
     return edges, missing
 
 
```

### 2.2 S14/B17, `graph_edges` for L4

The S15 hand-off and the `resolves_with` items are already built in `genoarch_safety` (IMP45). The `graph_edges` part has no shape in the S14 text: the
backlog row names the field and nothing else. The only edge shape in the specification folder is S06's, `{ from, to, type, source, date, stage }`, and no
edge type is listed for S11 or S14 (UNVERIFIED). No diff is proposed, because any type name would be invented. When the owner or the S06 owner fixes the
types, the edge list belongs in the package that owns the graph (outside the four packages of this round), built from the flags that `to_stage_result`
already returns.

### 2.3 VER16-27, the word `dosage` in the scope sweep

The ClinGen module and its source are named `dosage` (ClinGen dosage sensitivity is a gene-curation term; `assemble.py` line 192, `modules.py` lines
180 to 184, `sources.py` line 90). The dose lexicon of the scope sweep flags it. The fix the review proposes is one line in the sweep's allowed list,
outside these four packages: add the term `dosage` for those three files. No code change.

## 3. Owner rows that were left alone

| Finding or task | Register id | Question |
| --- | --- | --- |
| VER16-07 | OWN05-131 | `licence_forbids` as a Denial code or as a new abstention reason |
| VER22-D2, VER22-030 | OWN05-285 | which side renames the S11 to S14 compound fields |
| VER16-21 | OWN05-285, OWN05-084 | one compound reference shape (TH28) |
| VER16-17, VER16-18 | OWN05-009 | spec or register wins when the licence classes differ (TH09) |
| S14/B1 | OWN05-075 | optional runner edges (TH15) |
| SB10-03, review thresholds | OWN05-189 | the thresholds of the review rule (SX1-D7) |

## 4. Rows not built and why

* S11/B7 and S11/B9 (the Open Targets part and the L3 edges): the remainder needs a new client or an edge type list that no spec gives. No adapter is
  added in this round.
* S11/B11: the ledger and the finite-sample term are built; the list-floor fit needs the calibration archive of B10, which does not exist.
* S14/B11: the two-view FAERS module is built; PRR and ROR would be a score-like output that the S14 contract has no field for.
* SB10-03: the refusal events, the 200-compound cap and the template gate with its 20 trials are built; the review counter waits for OWN05-189 and
  the quota service has no size in SB10 (G05 and G06 stay NOT_RUN in `gates.py`).
