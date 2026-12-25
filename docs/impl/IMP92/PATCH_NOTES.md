# IMP92 patch notes: proposals for files outside the four translation and dossier packages

Research use only. Wave R14-11, branch `impl-imp92-2026-12-25`. No shared file was edited (root `pyproject.toml`, `Makefile`, `README.md`, `.github`,
`docs/ARCHITECTURE.md`, `docs/user`, `core/`, `api/`, `scripts/`, root `tests/`, `web/`). No page text changed, so there is no `PAGE_TEXT_CHANGES.md`.
Every item below is a proposal for the integration agent or the owner; nothing here was applied. Status words: UNVERIFIED means not run or not read.

## 1. Other packages that hold copies of what changed here

1. **`item_key` copies (VER14-F21).** `genoarch_translation/keys.py` and `genoarch_translation_ext/shared.py` now escape every part (backslash, then pipe)
   only when some part holds a pipe; a part list without a pipe keeps the plain join, so every existing key is byte for byte the same. Copies of the
   recipe in `genoarch_review/hashing.py` (`join_hash`) and `genoarch_replay/diff.py` take a backslash as it is and refuse a pipe outright, so they agree
   with the translation keys for every part list without a pipe and refuse the rest: no silent disagreement. If the owner wants all copies to produce a
   key for a pipe-bearing list, apply the same four lines (`_escape_part` and the `any("|" in part ...)` branch) there in one change.
2. **`case_id` shape (VER14-F23).** `genoarch_translation.models.CaseId` (pattern `^[A-Za-z0-9][A-Za-z0-9:._/-]{0,63}$`, then a refusal of a value that
   holds a date such as `1970-01-01`, `19700101` is not recognised) is used by `DossierInput` and `BlockCase`. The same type is proposed for the case id of
   `genoarch_report` (IMP30, the model the reviewer named) and any other model that takes a free case id. The date refusal is an `AfterValidator`
   because the regular-expression engine of pydantic v2 has no look-ahead.
3. **Level 2 attestation id (VER14-F29).** `genoarch_translation_ext.export` now checks the shape of the attestation id (the `ID_TOKEN` shape of
   `shared.py`). It does not check that the id names a live attestation: at integration validate it against the S15 attestation record (the model is
   `genoarch_translation.checks.live_level2`). UNVERIFIED until then.

## 2. Owner-linked rows left untouched (nothing applied)

| Row | Register id | What the owner decides | Sketch of the change once decided |
| --- | --- | --- | --- |
| VER14-F12 | OWN05-105 (D-S15-4 / OD-136) | one shared forbidden-content module, or per-package lints | copy the five patterns of `genoarch_dossier_blocks_ext.lint_gate.EXT_RULES` (`ext_imperative_treat`, `ext_imperative_refer`, `ext_imperative_administer`, `ext_imperative_give_to`, `ext_order_test`) into `FORBIDDEN_RULES` of `genoarch_translation/lint.py`, with the five strings in the seeded corpus; then change the pinned figure in `genoarch_dossier_blocks_ext/tests/test_ext_lint_gate.py` (the stand-in alone misses 8 of 31 blind positives) and every report that quotes recall |
| VER14-F14 | OWN05-105 | the same decision | copy the IMP41 patterns and exemptions into the lint shim of `genoarch_translation_ext/shared.py` and add the S15 corpus to its tests, or inject the shared module |
| VER14-F15 | OWN05-112 (SB13-D1 to D3) | the small-cell floor | none until answered |
| VER14-F16 | OWN05-113 | renames of ask and endpoint fields | none until answered |
| VER23-002 | OWN05-294 | variant-level redaction shapes | none; never touched |

The five families of F12 are already enforced one layer up for the blocks: `LintGate` (IMP72) runs them after the stand-in.

## 3. VER14-F17 (not done: larger than a steward fix)

The core cannot carry the six `genoarch_translation_ext` blocks: `BLOCK_STAGES` in `genoarch_translation/checks.py`, the `BlockOutput` union in
`models.py` and the slots of `Dossier` list S15b to S15g only, so each IMP42 block placed in `sub_blocks` is refused as input. Proposed (S15 core change,
integration agent): widen those three, add the six slots to `Dossier`, then replace the IMP42 `shims.py` by an import. Changes the Dossier schema and
every golden file of the dossier; needs the spec conflict table of SB13 section 2 settled first.

## 4. Things the integration agent should know

1. **Spec draft schemas against the generated ones (S15 task 1, one-off comparison, not committed because the drafts live outside the repository).**
   Input schema: the draft has no `case_summary`, `evidence`, `matchmaking`, `regulatory_table`, `retrieval`, `s11_seed_ids`, `sub_blocks`, `targets`
   (the package reads all eight), and 12 required keys against 13. Dossier schema: the draft requires `safety`, `safety_notices` and `screening`, which
   the package does not model (its docstring says so); the package adds `endpoints`, `funding`, `patents`, `programmes`, `registries`,
   `validation_plan`; 21 required keys in the draft, 18 generated. Both wordings stand; reconciling them is a contract change, not done here.
2. **Block skip reason for "no identifiers" (VER23-017).** The run says `SKIPPED` with reason `no_identifiers`; the block uses `no_case`, the nearest entry
   of the closed list in SB12 section 2, which has no "no identifiers" entry. UNVERIFIED mapping; adding a reason to the list is a spec change.
3. **Slot text withheld (VER23-003-R12, VER26-012).** `genoarch_translation.texts.SLOT_WITHHELD` (`[text withheld]`) replaces any slot value that the
   stand-in lint flags, inside `abstention_message`. Cards built from text that the card does not own now carry finding C25 in `card_findings`. The rule
   for how clean third-party text is marked (OWN05-102, VER16-D2) is not answered by this.
4. **Not in the pool, not fixed.** A non-numeric S05 `confidence` or `threshold` raises a pydantic `ValidationError` from `_measured` instead of a
   refusal (found while testing VER14-F10, whose check ignores such values and leaves that path as it was).
5. **Spreadsheet behaviour (VER14-F30)** for a leading tab or carriage return was not checked in a spreadsheet program: UNVERIFIED. The guard now strips
   leading white space, control characters and zero-width characters before the formula test.
