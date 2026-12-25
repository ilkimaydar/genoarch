# IMP101 proposed changes (to shared files, READMEs and sources; nothing here is applied)

Research use only. IMP101 added test files only. It proposes no diff to a shared file or another package. Two optional notes for the owner or an integration agent follow.

## 1. Optional: the unused constant in genoarch_schema.governance

`EXAMPLE_MARKER` (governance.py, line 23) is read by no code; the record model repeats the same string as a `Literal` (line 409). Either remove the constant, or keep it and add a small
test that it equals the literal the model accepts. Both are source or test choices outside this wave (row PIN15-schema-004, NOT_DONE, no observable effect).

## 2. Optional: one sentence for the README of genoarch_schema (INT12B owns the READMEs this round)

The Conventions bullet on identifier screens says that a field name that looks like an identifier is refused (CS-12) and does not say which names. The code holds a table of 17 stems
(name, email, phone, mobile, address, street, postcode, zipcode, dob, birth, ssn, mrn, nhs, passport, nationalid, patientid, contact), matched inside the lower-cased field name after
separators are removed. The new file `tests/test_pins_r15_case.py` pins the table. A README sentence naming the table would keep the rule text and the code together; no README was edited.
