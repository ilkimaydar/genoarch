# IMP98 patch notes: proposed changes outside the files of this wave (written, not applied when written; items 3 and 4 were applied by INT11, commit 0093ca425504)

This wave (R14-17) changed only the scripts, styles and pages of the case board (IMP35), the pedigree and intake pages (IMP77) and the curation and limits pages (IMP78), their
tests, and this folder. It changed no shared file and no package. The base is the branch fix-r13-2026-12-25. Each item below names the finding it answers and what was checked.
A "scratch copy" is a copy of files made outside the repository and thrown away; nothing here was run in a real browser, because none exists on the machine that built this.

## 1. VER24-INT-001: syntax checks of the three page scripts, and the navigation links (owner rows OWN05-255 and OWN05-295; nothing applied)

State of this branch: the Makefile (lines 61 to 64) and infra/drafts/ci.yml (lines 61 to 64) check board.js, board_data.js, report_view.js and report_data.js, and none of them
checks pedigree.js, curation.js or limits.js. .github/workflows/ci.yml stops at line 46 (modelhub_data.js) and checks none of those seven. Two root tests fail for that reason:
tests/core/test_release_hygiene.py::test_make_lint_and_ci_syntax_check_every_script_of_the_website and
tests/guards/test_guard_workflows.py::test_ci_draft_installs_from_the_hashed_lock_and_runs_every_gate.

Proposal: apply the patch file INT10_ci_patch.diff of the INT10 wave (the plan folder, impl/INT10; it is the patch behind owner row OWN05-255, answer INT10-D1, and it supersedes
the INT09 patch). What it adds, so that the lines can be read here:

- .github/workflows/ci.yml, after line 46, ten spaces of indent, seven lines: node --check of web/js/board.js, board_data.js, report_view.js, report_data.js, pedigree.js, curation.js, limits.js.
- Makefile, lint target, after line 64, one tab of indent, three lines: node --check of web/js/pedigree.js, curation.js, limits.js.
- infra/drafts/ci.yml, after line 64, ten spaces of indent, the same three lines.

Checked in a scratch copy of this branch (the tree of the last commit): the patch applies cleanly (git apply --check), and tests/core/test_release_hygiene.py together with
tests/guards/test_guard_workflows.py went from 2 failed, 86 passed to 88 passed.

Not part of that patch and still an owner decision (OWN05-295): the navigation links in web/index.html, the two scripts/build_static.py lines per page, the browser-test PAGES entries
and the README sentence for the pedigree, curation and limits pages. The exact lines are in docs/impl/IMP77/PATCH_NOTES.md and docs/impl/IMP78/PATCH_NOTES.md. This wave added none of
them. As those notes say, the build_static lines have to come together with the navigation lines; the static tests of each page look for its link in the single file.

## 2. INT09-011: tests/browser/test_no_failed_requests.py does not list board.html or report.html

The list on line 27 is PAGES = ["index.html", "intake.html", "models.html", "roadmap.html", "structure.html"]. Proposed, as one list that stays under the line length of 160:

    PAGES = [
        "index.html", "intake.html", "models.html", "roadmap.html", "structure.html",
        "board.html", "report.html",
    ]

The test opens each page once and asserts no request outside the page's own origin, no failed response, no console error and no page error. The scripts of both pages make no request of
their own (searched for fetch, XMLHttpRequest, sendBeacon and WebSocket); each page loads only same-origin styles and scripts and a data: icon, so no failure is expected. This is
UNVERIFIED, because the test needs Chrome. If the owner also applies the OWN05-295 entries, "pedigree.html",
"curation.html" and "limits.html" go into the same list.

## 3. VER24-IMP77-005: a parent loop that runs through mothers only is accepted by genoarch_interop (root cause of the finding), plus the wording of E_PED_MULTIPLE_FAMILIES

Applied by INT11 in commit 0093ca425504 (its subject names items 3 and 4); the text and the diff below are kept as they were written.

Finding: to_casespec_members of genoarch_pedigree builds members for a cyclic pedigree that the page refuses. The finding proposed to make the writer refuse an error-level pedigree or to
document that the caller must validate. A read of the code shows a narrower cause, in genoarch_interop (outside the files of this wave). _has_loop in
packages/genoarch_interop/genoarch_interop/pedigree.py walks the parents with next(parents, None) over iter((father, mother)). An empty father slot is None, and the walk reads None
as "the parents are used up", so the mother of a person with no father is never visited. A loop that runs only through such mothers passes build_pedigree, read_ped and so
to_casespec_members. The page walks both slots independently and refuses the same family (E_CYCLE, then E_PEDIGREE with parent_loop), so the page is the stricter side, as the finding says.

Before and after, probed in a scratch copy of the packages (people c, a, b; c has mother a, a has mother b, b has mother a; every father slot empty): before, build_pedigree returned
three members; after, it refuses with E_PEDIGREE and parent_loop. The same loop through the father slot was refused before and after.

Proposed change (16 changed lines in four files; the wording change of item 4 is in the same diff). Checked in the scratch copy: the new row of tests/test_ped.py and the new test of
the pedigree package both fail without the fix ("assert (not True)" and "DID NOT RAISE PedigreeParseError") and pass with it; genoarch_interop 1058 passed, 11 skipped;
genoarch_pedigree 344 passed; genoarch_interop_ext 341 passed; ruff 0.17.8 and 0.4.0 clean on the four files. genoarch_handoff_chain (ids.py calls build_pedigree) was not run, because
its test setup needs every package and core on the path: the integration agent should run it. On this branch the page side is pinned by a test that passes today and fails when the
page's ancestor walk is changed to skip the mother of a person with no father (tests/js/pedigree_check.mjs, "a loop that runs only through mothers ...").

## 4. VER24-IMP77-004: the package message says "send one family per case"

Applied by INT11 in commit 0093ca425504 (its subject names items 3 and 4); the text and the diff below are kept as they were written.

The page now says "give one family per case" (a page that sends nothing should not suggest that anything is sent). The same sentence is the message of E_PED_MULTIPLE_FAMILIES in
packages/genoarch_interop/genoarch_interop/ped.py line 27, which genoarch_pedigree reuses. No test or golden in the repository holds the old sentence (searched). Whether the specification
of the PED reader quotes it was not checked (the specification is outside the repository): UNVERIFIED. It is the second file of the diff below; the page and the package say the same
thing only when it is applied, and it is applied at this tip: the message in ped.py line 27 reads "give one family per case".

```diff
--- a/packages/genoarch_interop/genoarch_interop/pedigree.py
+++ b/packages/genoarch_interop/genoarch_interop/pedigree.py
@@ -47,10 +47,16 @@
     id_map: dict[str, str]
 
 
+def _parents(person: Person):
+    """The listed parents of one person. An empty slot is left out: the walk below uses `None` to mean that the parents are used up, so an empty
+    father slot in front of a mother would end the walk before the mother."""
+    return iter([key for key in (person.father, person.mother) if key is not None])
+
+
 def _has_loop(by_key: dict[str, Person]) -> bool:
     state: dict[str, int] = {}
     for start in sorted(by_key):
-        stack = [(start, iter((by_key[start].father, by_key[start].mother)))]
+        stack = [(start, _parents(by_key[start]))]
         if state.get(start):
             continue
         state[start] = 1
@@ -67,7 +73,7 @@
                 return True
             if not state.get(nxt):
                 state[nxt] = 1
-                stack.append((nxt, iter((by_key[nxt].father, by_key[nxt].mother))))
+                stack.append((nxt, _parents(by_key[nxt])))
     return False
 
 
--- a/packages/genoarch_interop/genoarch_interop/ped.py
+++ b/packages/genoarch_interop/genoarch_interop/ped.py
@@ -24,7 +24,7 @@
     "E_PED_INPUT_TYPE": ("the input must be text or an iterable of text lines", ()),
     "E_PED_EMPTY": ("the file has no person rows", ()),
     "E_PED_COLUMNS": ("a person row has fewer than six columns", ()),
-    "E_PED_MULTIPLE_FAMILIES": ("the rows name more than one family; send one family per case", ("split_cohort_per_case",)),
+    "E_PED_MULTIPLE_FAMILIES": ("the rows name more than one family; give one family per case", ("split_cohort_per_case",)),
     "E_PED_PROBAND_AMBIGUOUS": ("no proband was named and more than one person is affected", ("name_the_proband",)),
     "E_PED_PROBAND_UNKNOWN": ("no proband was named and no person is marked affected", ("name_the_proband",)),
     "E_CAP_PEDIGREE": ("the pedigree has more than 12 people", ("choose_family_members",)),
--- a/packages/genoarch_interop/tests/test_ped.py
+++ b/packages/genoarch_interop/tests/test_ped.py
@@ -63,6 +63,7 @@
     (ped("F P 0 0 1 2", "F P 0 0 1 1"), "E_PEDIGREE", "duplicate_id"), (ped("F P X 0 1 2"), "E_PEDIGREE", "parent_missing"),
     (ped("F P P 0 1 2"), "E_PEDIGREE", "own_parent"), (ped("F P A A 1 2", "F A 0 0 1 1"), "E_PEDIGREE", "same_father_and_mother"),
     (ped("F P A 0 1 2", "F A P 0 1 1"), "E_PEDIGREE", "parent_loop"),
+    (ped("F P 0 A 1 2", "F A 0 B 2 1", "F B 0 A 2 1"), "E_PEDIGREE", "parent_loop"),
 ])
 def test_refusals(text, code, reason):
     r = read_ped(text)
--- a/packages/genoarch_pedigree/tests/test_parse_write.py
+++ b/packages/genoarch_pedigree/tests/test_parse_write.py
@@ -158,6 +158,13 @@
         to_casespec_members(big)
 
 
+def test_casespec_writer_refuses_a_parent_loop_that_runs_through_mothers_only() -> None:
+    looped = ped(person("c", mother="a", sex="F", status="A"), person("a", mother="b", sex="F"), person("b", mother="a", sex="F"), proband="c")
+    with pytest.raises(PedigreeParseError) as error:
+        to_casespec_members(looped)
+    assert error.value.code == "E_PEDIGREE"
+
+
 def test_ext_sets_liability_class_and_twin_and_warns_on_unknown_ids() -> None:
     pedigree = nuclear()
     changed, checks = apply_ext(pedigree, {"C1": {"age_band": "child"}, "C2": {"liability_class": "teen", "mz_twin_of": "C1"}, "ZZ": {"age_band": "x"}})
```

## 5. V17-IMP35-004 (not changed): card state borders repeat in pairs

The page follows its design tokens exactly (running and failed 2 px solid, done and superseded 1 px solid, abstained and stale 1 px dashed). The finding offers two ways out: a different
border style for failed, or a note of the pairing in SI1. Either is a decision about the design specification, outside the files of this wave. If the pairing is meant, the note for SI1
is one sentence: the card states running and failed share one border, done and superseded share one, abstained and stale share one, and every state is told apart by its word label.

## 6. Notes for the integration agent that are not findings of the pool

- web/js/curation.js line 111 skips every key that starts with an underscore, the same pattern as the one that VER24-IMP78-002 removed from web/js/limits.js. The finding named only the
  limits page and the curation example carries _synthetic and _note, so the line was left. A later wave can name the two keys as limits.js now does.
- The pedigree page prints "Read 1 people" for one person, an old wording that this wave did not touch (VER24-IMP78-003 asks the spec owner for singular and plural forms of other
  sentences before any page changes them).
- Shared-file lines of this wave: none. No script, page or link was added.
