# IMP101: pins for genoarch_schema (R15-01, tranche A)

Research use only. Tests and notes only: no source file, README, schema file, fixture or golden file of any package changed, and no value, threshold or refusal word changed.
Every example in the new tests is synthetic ("SYNTHETIC, not a real person"). Every statement here is edited, unverified (author-run tests only; no second-agent check).

## Result

Five script leads of the pool were screened by flipping the constant, running the old package suite (Python 3.12, `-x -q`, the two new files ignored) and, where the suite
stayed green, writing a test that fails under the flip. The base suite is 1,178 passed and 4 skipped; with the new files it is 1,208 passed and 4 skipped. (One old hypothesis property test can fail on a random draw; see the first observation below.)

| Row | Constant (file, line) | What it decides | Flip | Old suite under the flip | New tests | Closure |
| --- | --- | --- | --- | --- | --- | --- |
| PIN15-schema-001 | `MAX_PRESENT_TERMS = 60` (case.py, 27) | the cap on present terms (CS-09 and the list bound 60 + 120) | 61 | red at once: `test_case.py::test_term_count_caps_are_enforced_as_cs_09` | none needed | NOT_DONE, exercised without being named |
| PIN15-schema-002 | `MAX_EXCLUDED_TERMS = 120` (case.py, 28) | the cap on excluded terms | 121 | red: `test_examples.py::test_an_invalid_example_breaks_exactly_the_rule_it_names[cs09]` | 1 boundary test, see below | NOT_DONE, exercised without being named; one extra pin beside it |
| PIN15-schema-003 | the identifier stem table (case.py, 55) | which field names `CaseSpec` refuses as CS-12 | eight of the 17 stems dropped | green: 1,178 passed, 4 skipped | 18 (table pin and one case per stem) | PINNED |
| PIN15-schema-004 | `EXAMPLE_MARKER` (governance.py, 23) | nothing: no code reads the name | one character changed | green | none possible | NOT_DONE, no observable effect |
| PIN15-schema-005 | `ETHICS_BASES` (governance.py, 212) | which legal bases count as an ethics basis in INV-02 to INV-05 | first and last of the four members dropped | green: 1,178 passed, 4 skipped | 11 | PINNED |

New files: `packages/genoarch_schema/tests/test_pins_r15_case.py` (19 tests) and `test_pins_r15_governance.py` (11 tests). `PROOF_LOG.txt` beside this file holds every flip as a
diff line with the last lines of each run (all steps ran once on the committed tree). Each test docstring says what the value means and either that no source lists it (the stems and the bases) or where
a source says it (the boundary test cites the README rules table and its owner-decision line), so a change is an owner or spec decision, not a bug.

## Why a row is not pinned

- **001.** The old suite sends 61 and 60 present terms in `test_case.py` and 61 present terms through the Phenopacket import, so any change of the value fails at once.
- **002.** The value flip is caught only through the text of the rule (the invalid example stores the CS-09 wording, which holds both numbers) and the committed schema file. No old test
  sends 120 or 121 excluded terms (a scan of the package tests found no such count). A second flip at the use site (the comparison `>` becoming `>=` in the CS-09 check) left the old
  suite green, so one boundary test was added, `test_120_excluded_terms_are_accepted_and_121_are_refused_as_cs_09`. It fails under that flip and under the value flip. The README calls
  any raise of this cap the owner's decision; the test pins only the current value.
- **004. Possibly dead constant.** The name is defined once. The model repeats the string as a `Literal` (governance.py, 409) instead of reading it; `genoarch_entry` keeps its own constant
  of the same value (synth.py, 17); a scan of `packages/` and of the other top-level folders found no read of the schema constant. A drift test (constant equals the literal the model
  accepts) is possible without a source change; it was not written because nothing reads the constant. Use it or remove it: an owner or integration choice.

## What the old suite already caught (by run or by script probe)

- Stems: the nine stems `name`, `email`, `phone`, `mobile`, `address`, `dob`, `birth`, `ssn`, `mrn` are named by keys of `test_identifier_like_field_names_are_rejected_as_cs_12`. Dropping
  all nine turns the suite red at its `[name]` case (flip F3c). A script probe that dropped one stem at a time showed that each of the nine makes at least one key of that test pass the
  screen. The stem `nhs` is not among them: the key `nhs_number` is also refused by the labelled-number pattern, which is why no old test needed the stem. The other eight stems
  (`street`, `postcode`, `zipcode`, `nhs`, `passport`, `nationalid`, `patientid`, `contact`) are pinned by the new file.
- Bases: `irb_exempt_determination` and `irb_approved` are used by the SF1 fixtures. Dropping both turns the suite red at `test_sf1_valid_records_validate_and_reproduce_their_stored_entry_hash[c1_deidentified]`
  (flip F5c). `non_human_subjects_determination` and `other_ethics_approval` are used by no fixture and are pinned by the new file.

## Observations, no action

- **New finding, NEW15-IMP101-01 (no action here).** `GovernanceRecord` accepts the boolean `false` for `platform_uses.sharing_level` (`Literal[0, 1, 2]`, governance.py, 312) and the committed
  schema refuses it. The old property test `test_schema_properties.py::test_whatever_a_model_accepts_after_one_value_is_replaced_the_schema_accepts_too` finds this only when its random draws
  hit that value: it failed on Python 3.13 in the last proof run after passing in two earlier runs of the same source. Details and a proposed fix: `PATCH_NOTES.md` section 5.

- A term list longer than 180 entries is refused as `too_long` (shape level), not as CS-09. This matches the `maxItems` of 180 in the exported schema. No old test pins the 181 case. Not a defect.
- No register row of the owner register names the term caps, the stem table or the ethics bases. The three rows of the pool are listed below.

## Rows not touched

- OWNER_ROW from the pool: VER12-011 (register row OWN05-236), U142 (OWN05-185), U241 (OWN05-078); all three open in batch 1.
- EDIT_ELSEWHERE, read after INT12A finished (its applied table names none of these five): U148 is OWNER_ROW OWN05-195 (INT12A's skipped table says so too); U200 is OWNER_ROW OWN05-131
  and U279 is OWNER_ROW OWN05-028 (both found by a script search of the owner register; INT12A's tables do not name them); U194 is NOT_DONE (INT12A: larger than a fix, a move of a public
  contract across packages); U143 is NOT_DONE with proposed text in `PATCH_NOTES.md` section 3 (no register row; a choice between the SX1 text and the schema).
- VER26-002 and VER26-011 concern other packages; none lies in this one.

## Repeat the proof

Edit one line as the diff lines of `PROOF_LOG.txt` show, run `pytest -q -x -p no:cacheprovider packages/genoarch_schema` with the two new files ignored (`--ignore`), restore the file with
`git checkout`, then run the two new files. No importer suite is needed: only test files were added.
