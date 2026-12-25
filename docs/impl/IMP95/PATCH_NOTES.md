# IMP95 patch notes (wave R14-14: casebook, review, training and collaboration packages)

Research use only. Everything named here is SYNTHETIC or a text rule; nothing computes a scientific result.

## Files outside the four packages

None. Every change lies in `packages/genoarch_casebook`, `packages/genoarch_review`, `packages/genoarch_training`, `packages/genoarch_collab_training_ext` or
this folder. No golden file was regenerated.

## What the integration agent must know

1. **Casebook dependencies grew.** `packages/genoarch_casebook/pyproject.toml` now lists `genoarch-schema`, `genoarch-prov` and `genoarch-dag` beside pydantic
   (VER15-12; the library already imported all three). `genoarch_svcnv_ext` declares a dependency on the casebook, so an install of that package now pulls the three.
   No root requirements file or lock names the casebook (searched: none).
2. **One behaviour change that a test pinned (VER24-IMP81-009).** An owner in an API-key session who records that panel terms were read now gets
   `SESSION_NOT_INTERACTIVE` (before: `ROLE_NOT_ALLOWED`), the code the match import already used. Two existing tests were updated to the new code; their other rows are unchanged.
3. **New public name `FORBIDDEN_CALLS`** in `genoarch_collab_training_ext` (the calls the no-egress guard names). `egress_findings` now resolves import aliases, reads
   attribute chains, and returns a finding instead of raising for source that does not parse or input that is not text.
4. **Training: two lists are this package's own pick (UNVERIFIED).** `NEXT_ACTION_BLOCKED` (what a stage-supplied next action may not hold) was written without the
   SCOPE02 list, which is a spec section and not an importable list; the DC-07 date, address and number patterns follow the finding's own examples. A shared lint would replace both.
5. **Spec folder tests.** Two casebook tests that read files of the specification folder now skip, with one sentence that names the folder they expect, when the folder
   named by `GENOARCH_SPEC_DIR` lacks the file (INT09-010). Two folder layouts exist: the stages folder and the SX3 examples folder; the variable has to name the one the test reads.
6. **Spec conflict kept as found (VER15-15).** SX3 section 2 types `reported_disease.label` as `Quoted`; the spec's own stored example holds a plain string. The package follows
   the example and says so in its README; a test pins that a label is data only. Wrapping the label would change a hashed output and is left to the owner.
7. **Limits that remain** (see the closure table): the 0.2 Jaccard bound of the overlap check is hit by none of the three regenerated demo cases; DC-07 cannot see a name or
   advice; no spec states a minimum `n` for a reliability bin; `Inbox.mark_read` sets `read_at` without the time check; `forbidden_hits` does not see a look-alike letter of
   another script or a hyphen inside a word (the accessibility claim inputs refuse non-ASCII letters for that reason).

## Proposed diffs for packages this wave may not edit (EDIT_ELSEWHERE rows)

Nothing below was applied or run. Names were read from the code; behaviour is UNVERIFIED.

### SL08/5 Record-as-of and knowledge-as-of views (8 h)

What exists: `VersionStore.record_as_of(case_id, at)` (versions assembled up to a time), `VersionStore.versions_known_by(case_id, knowledge_date)` (a filter over stored
versions, documented as not the replay), and the version origin `asof_replay` (needs a `knowledge_asof`). What is missing is the replay itself: a stored version re-run
with pins up to its date and compared with the stored hash (SL08 section 8, AT-5, the cohort of A10 task 36). `genoarch_dag.replay.replay` already re-runs a stored run
record at the record's own date and reports one verdict per stage; the gap is the strict reading of that report for a review version, and the 20-case cohort, which is data
that is not in the repository (UNVERIFIED that it exists). The strict reading belongs in `genoarch_replay` (replay and diff, F6c), not in the review package, which does not import the DAG package:

```diff
--- /dev/null
+++ b/packages/genoarch_replay/genoarch_replay/asof.py
@@
+"""Strict reading of a replay report for a stored review version (SL08 4.3, AT-5). Sketch: not run."""
+from __future__ import annotations
+
+from genoarch_dag.enums import Verdict
+from genoarch_dag.replay import ReplayReport
+
+_HELD = (Verdict.IDENTICAL, Verdict.STORED_OUTPUT_REREAD, Verdict.NOT_REPLAYED)
+
+
+def replays_to_the_stored_hash(report: ReplayReport, *, stored_asof: str) -> tuple[bool, str]:
+    """True only when the replay was made at the stored date and every stage is identical, re-read or not replayed. A tolerance verdict is not a hash match."""
+    if report.knowledge_asof != stored_asof:
+        return False, "the replay date differs from the stored date"
+    bad = [s.stage for s in report.stages if s.verdict not in _HELD]
+    return (not bad), ("every stage held" if not bad else f"{len(bad)} stage(s) did not replay to the stored hash")
```

A test would build a synthetic run record, replay it, and assert `True` for the untouched record and `False` once one stage output is altered. It needs the helpers of
`genoarch_dag`'s own replay tests (not read here). The 20-case cohort stays open until the A10 cohort exists.

### SL08/18 Acceptance suite AT-1 to AT-9 (18 h)

Status by row, from the docstrings and names of the review tests (read, not re-run for this note):

| AT | built in `genoarch_review/tests` | open |
|---|---|---|
| AT-1 permission cells under row-level security | `test_permissions_audit.py`: the cell-by-cell transcription of the matrix (the part that needs no database) | two synthetic workspaces under row-level security: needs a database, which the package does not have |
| AT-2, AT-3 transitions and post-submit mutations | `test_review_states.py` | none known |
| AT-4 diff properties | `test_versions_diff.py` | none known |
| AT-5 replay of 20 solved cases | not built | needs the SL08/5 replay above and the A10 cohort |
| AT-6 export checks | `test_exports.py`, `test_bundle.py`, `test_phenopacket_map.py` (own checkers) | two independent BibTeX and RIS parsers, nbformat validation, phenopacket-tools and an owner-run lab-notebook import: external tools, names UNVERIFIED in the spec |
| AT-7 no outbound attempt | `test_outward.py`, `test_no_network.py` (the part that needs no server) | the database-only reachability check |
| AT-8 canary strings | `test_canary.py`, `test_shares.py` | none known |
| AT-9 revocation and expiry | `test_shares.py` | server-side enforcement and token storage need the hosted mode |

No code diff is proposed for this row: every open cell needs a database, a cohort or an external tool, and a diff written now would invent its interface. If the QA
package keeps a criterion registry for SL08, the table above gives the nine rows and their test files.
