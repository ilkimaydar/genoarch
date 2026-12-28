# Proposed spec and tracker edits for S19 task 11 (not applied; OWNER D-S19-7)

No spec file and no tracker was written by this wave. The wording below is for the person who applies the change. The neighbouring specs (2c, 16, F1, F3 and
F4) were not read for this note, so those lines are templates with a gap marked `[to fill]`; nothing in them is a claim about what those specs say.

## Spec edits

1. `S19 - Case intake and completeness triage.md`, section 2 (Output): note that the shipped model is named `TriageResult` in `genoarch_schema`, or rename the
   shipped class to `S19Output`. One of the two; the owner of D-S19-1 chooses.
2. `S19 - Case intake and completeness triage.md`, section 5: the proposed S05 values are `kind` `intake_item` and `source` `S19`. State that `intake_item` is
   already in S05's extended kind list and that only the source list needs the edit (see `PATCH_NOTES.md` item 2).
3. `SB1 - Variant ingestion sub-steps 2a to 2c.md`, section 2b: add one line saying that the thin-test ledger is held by S19 from the day S19 ships (the
   spec says S19 supersedes the `ThinTest` model at R2; its task SB1-10 owns the migration). Keep the model, change the owner of the data.
4. Cross-reference lines, one each, for `2c`, `16`, `F1`, `F3` and `F4`: "S19 section [to fill] defines [to fill]; this spec reads it as [to fill]."
5. `S19` section 4.1, rule R04 (fewer than 3 terms) and `S01` section 5 (abstain below 2 terms): say in one sentence that the two thresholds are different on
   purpose, or align them. The adapter carries R04 as a flag beside the terms and lets S01 decide.
6. `S19` section 3: record that the `UDPINT` table pairs `CMA` with the errored array-analysis query while the spec also lists an array CGH class as found.

## Proposed tracker rows

They are in `IMP54_tracker_rows.tsv` in the report folder, one per pool task, with the verification wording the brief fixes. Status words there are
proposals only.
