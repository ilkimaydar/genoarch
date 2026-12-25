# IMP82 patch notes

Proposals for files that this change does not own, and observations on code outside the three packages it touches. Nothing here is applied and no decision of
the owner is answered. Where a fact was not read in the session it says UNVERIFIED.

## 1. VER18-032: restate two sentences of the IMP52 documents (edit elsewhere, not applied)

The IMP52 notes (section 1) and the IMP52 report (Risks) say that the tests which pin the old shapes fail on purpose, or need a one-line change, when the VER16
fixes land. The VER18 review applied all seven R12 fix patches and the three VER16 proposed_p2 patches in a scratch worktree (21 files changed): the suite
stayed at 95 passed and the five named tests still passed. No existing patch changes the behaviour those tests pin, so the sentence cannot be checked with the
patches at hand. The finding offers two fixes: name the patch, or restate the sentence as a proposal. No patch can be named from here, so the restatement is
proposed:

```diff
--- a/docs/impl/IMP52/PATCH_NOTES.md
+++ b/docs/impl/IMP52/PATCH_NOTES.md
-adapter can lose its workaround; the tests named here then need a one-line change (they assert the old behaviour on purpose).
+adapter can lose its workaround. The tests named here assert the old behaviour on purpose and would need a one-line change if a patch changed that
+behaviour; no patch of the R12 fix set or of the three VER16 proposed_p2 patches does (VER18-032), so which patch would make a named test fail is UNVERIFIED.
```

```diff
--- a/plan/impl/IMP52/IMP52_report.md
+++ b/plan/impl/IMP52/IMP52_report.md
-Tests that pin the old shapes fail on purpose when the VER16 fixes land.
+Tests that pin the old shapes assert them on purpose and would need a change if a patch changed those shapes; no existing patch does (VER18-032).
```

## 2. Observations on code that this change did not change

- Report package, `ids.py`: the A10 substitution pattern (`_A10_SUBSTITUTION`) is matched with `.match` and ends in a dollar sign, so text with a final line feed
  passes `hgvsg_to_key`. The key is built from the captured groups and is canonical, so the effect is that a non-exact text is accepted. The same form caused the
  question id and variant key defect fixed in this change; this one was left because it changes which text an adapter accepts as an A10 substitution.
- Report package, `hgvsg_to_key(text, None)` returns a key although its docstring says a missing build is refused: the build goes to the interop normaliser,
  which accepts None. Which side should change (the docstring or the adapter) is UNVERIFIED; the interop package is outside this change.
- Entry package, `ids.py`: the `variant_like` clause of `is_question_id` cannot fire for a string of the question-id shape (the shape check comes first and no
  string of that shape is variant-like). It is inert. UNVERIFIED whether it guards a later widening of the shape.
- VER18-014 (chain, `build_s05_input` with `permits` omitted: no gate, no note): left for the owner. The finding proposes a note or a refusal; the rule for a
  missing permit is owner row OWN05-068 (TH17), and with the table omitted every family has a missing permit, which the default of that row would drop.

## 3. What the integration agent must know

- No golden file changed. The two new README-command tests (chain and target) also read the committed goldens: they run the README command as written and
  compare its output with the golden byte for byte; they need bash and are skipped without it.
- Tests pinned in this change that read other packages: the report test of the question-id guard reads `genoarch_entry.ids.is_question_id`; the report test of
  the second reader reads the SL08 `SecondRead` model fields (a tripwire that fails when a session field is added there, which is the time to replace the README
  sentence by a check); the report test of the sign-off fixtures reads the `genoarch_review` models.
- New refusal code: `HR-NOTA-MASS` (report package, `codes.py`, row IF02-006, VER18-020). No list of report codes outside `codes.py` was found; the IMP51
  patch notes name single codes only.
- Behaviour changes with a refusal where there was silence: a mode-of-inheritance word outside AD, AR, XLD, XLR, MT now refuses with `HO_BAD_SHAPE`
  (VER18-025); a `nota_mass` outside 0 to 1 refuses with `HR-NOTA-MASS`; a question id or variant key followed by a line feed refuses in the report id guard.
  The chain package already leaves out words that are not one of the five before S05, so the chain-to-target path does not change.
- Owner rows left untouched: VER18-002 (OWN05-290) and VER18-003 (OWN05-291); VER18-026 and the label half of VER18-017 follow VER18-003; VER18-031 is
  OWN05-074; VER18-014 is read as OWN05-068.
