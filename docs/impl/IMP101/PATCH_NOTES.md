# IMP101 proposed changes (to shared files, READMEs, sources and specifications; nothing here is applied)

Research use only. IMP101 added test files only. It proposes no diff to a shared file or another package. Sections 1 and 2 are optional notes. Section 3 gives proposed text for U143,
the one EDIT_ELSEWHERE row with no register row and no INT12A decision. Section 4 says what became of the other four rows.

## 1. Optional: the unused constant in genoarch_schema.governance

`EXAMPLE_MARKER` (governance.py, line 23) is read by no code; the record model repeats the same string as a `Literal` (line 409). Either remove the constant, or keep it and add a small
test that it equals the literal the model accepts. Both are source or test choices outside this wave (row PIN15-schema-004, NOT_DONE, no observable effect).

## 2. Optional: one sentence for the README of genoarch_schema (INT12B owns the READMEs this round)

The Conventions bullet on identifier screens says that a field name that looks like an identifier is refused (CS-12) and does not say which names. The code holds a table of 17 stems
(name, email, phone, mobile, address, street, postcode, zipcode, dob, birth, ssn, mrn, nhs, passport, nationalid, patientid, contact), matched inside the lower-cased field name after
separators are removed. The new file `tests/test_pins_r15_case.py` pins the table. A README sentence naming the table would keep the rule text and the code together; no README was edited.

## 3. U143: `ResolveWith` takes `action`, SX1 writes `kind` (proposed text; no register row found)

What the files say (all read in this session). IMP31's own PATCH_NOTES.md section 3 raises the point: SX1 section 2 writes `resolves_with: [{kind: "enter_case"}]`, the model's docstring
says SX1 uses `{action, quantity?}`, and IMP31 follows the SX1 text (`kind`) in its dossier envelopes. In this clone the class `ResolveWith` (stage.py, line 90) has the fields
`action`, `quantity` and `provider`. Probes with the model: `{"kind": "enter_case"}` is refused (errors `missing` and `extra_forbidden`); `{"action": "enter_case"}` is accepted; both keys
together are refused as `extra_forbidden`. `enter_case` is in `KNOWN_RESOLVE_ACTIONS` with the source tag SX1. The reference files of SX1 write the entry with `kind` (`sx1_ref.py` line 236,
`sx1_checks.py` lines 148, 484 and 485, in the SX1 examples folder). A script search of the owner register for resolves_with, ResolveWith and enter_case finds only OWN05-092 (SX3-D3, D4 and
D6; it is about four new members of the list, not the key name), and INT12A's applied and skipped tables do not name U143.

Two ways to close it, both outside this wave. (a) Schema side: accept `kind` as an input alias of `action` and keep `action` in the output; that is a model change and a rebuilt
`schemas/` folder. (b) Specification side: change SX1 section 2 and its reference files to `action`. Either way one test pins the choice: `ResolveWith.model_validate({"kind": "enter_case"})`
is accepted under (a) and refused under (b). Nothing was changed or decided here; no decision is recorded.

## 4. The other four EDIT_ELSEWHERE rows (INT12A had finished when they were read)

| Unit | What it proposes | Why IMP101 does not take it |
| --- | --- | --- |
| U148 | two optional fields on `RunRecord` (`policy` and `settings_tried`) | OWNER_ROW OWN05-195 (SX2-D1, "Which SX2 slices are in R1?", open, batch 1; its blocks column reads "SF6 settings_tried amendment not built"). INT12A's skipped table lists the unit as OWNER_ROW with the same id. The unit's own note says to check first whether the sealed record's canonical form drops `None` fields, because if it keeps them every existing seal changes. |
| U194 | move the S10 contract into `genoarch_schema` and make `genoarch_structure/contract.py` a re-export | INT12A's skipped table lists it as LARGER_THAN_A_FIX (a move of a public contract across packages, a backlog task of 4 hours; the note gives a recipe, no diff). It is a source change, and this wave adds tests only. No register row found. |
| U200 | add `licence_forbids` to `AbstentionReason`, or decide that the stage maps it to another reason | OWNER_ROW OWN05-131 (VER16-07 / VER16-D1, open, batch 1: a Denial with code `licence_forbids`, or a new `AbstentionReason` value), found by a script search of the register; INT12A's tables do not name U200. The schema leaves the value out on purpose (the enum docstring cites SF6 4.1) and `test_stage.py::test_reasons_that_sf6_moved_to_denial_code_are_not_abstention_reasons` pins that. IMP44's note says its own test is meant to be inverted once the enum has the value. |
| U279 | cgr 1.1 with one optional enum field `reid_tau` (0.02, 0.05, 0.10; default 0.05), and one governance projection | OWNER_ROW OWN05-028 (D-SF3-2, open, batch 1: where the re-identification threshold lives and what its default is), found by a script search; INT12A's tables do not name U279. OWN05-256 also names a cgr/1.1 patch of `genoarch_schema` (for the question record); whether the two are one version change is UNVERIFIED here. |
