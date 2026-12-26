# IMP85 patch notes: proposed changes outside the paths of this wave (proposed, not applied)

Wave R14-04 (mitochondrial validity, omics). Nothing below is applied. Where I did not open the target file I say so (UNVERIFIED). Commit
hashes are in the closure table of the wave, not here. Research use only; the wording of every proposal avoids the forbidden words.

## A. Rows whose change lies in another package (EDIT_ELSEWHERE rows of the pool)

### S07/9 Signature table and power models (12 h)

- Here: the signature table and the power models are in `genoarch_omics`. The package cannot use what S04 and S06 should hand over: S05 hypotheses carry no
  `mechanism`, `s04_bin` or `expected_fc`, so `candidates_from_s05` (shims.py) fills `unknown`, which gives a ratio of 1 and can never contradict.
- The hand-off package already maps what S06 or S04 state (`mechanism_for_s07`, marked DEFAULT_ASSUMED TH20) and returns `unknown` when nothing is stated.
- Proposed change, in the S06 package (file not opened here, UNVERIFIED): the candidate gene record gains an optional `mechanism` of the six S07 words
  (`LoF_NMD`, `LoF_other`, `splice`, `dosage`, `GoF_DN`, `unknown`) and forwards `s04_bin` and `expected_fc` from S04's output (UNVERIFIED which S04 fields).
  The wording is amendment AM11 of IFC04 (theme TH20, class SPEC_EDIT).
- Waits for: register row OWN05-225 (who adds the three fields, batch 1). No diff should be applied before the owner answers.

### SB3-02 chrM intake, SF4 and S05 id edits (18 h)

- Here: `genoarch_mito_validity` has the intake (reference check, ids, field mapping); this wave changed none of it.
- Outside: the S20 hand-off receiver (dependency S20-05 in the task map) and the id edits in S05 and SF4.
- No diff is proposed. The id spelling (`MT-` against `M-`) is register row OWN05-269 (batch 1, owner), and the S20 side was not read. Proposed order: owner
  answers OWN05-269, then S05 and SF4 change the id text once, then the receiver is written against the S20 record shape (UNVERIFIED, not read).

### SB6-01 S07 amendment text (6 h)

Proposed text for the S07 specification, taken from the SB6 conflict rows 1 to 3 and checked against what `genoarch_omics` does today:

1. Section 2, lane enum: add `methylation` to the lanes of the output (`LaneVerdict.lane`); the input lane enum stays as it is (this is what the package
   does; its README table lists the choice). Candidate: add an optional `disease_id` (SB6 row 1; the package has no such field, UNVERIFIED whether it is needed).
2. Section 2, `NextEvidence.kind`: add the evidence classes of SB6 section 5 (the seven of 7d, the five of 7e, `sample_identity_check` among them), each with
   its SB5 cost class; the package keeps them in `ENUM_7D`, `ENUM_7E` and `COST_CLASS` (messages.py) and S07's own kinds are unchanged.
3. Section 4, Evidence: print the no-hit ratio with `f_hi`, as the method already takes the end toward 1; the example file and script use `f_lo`
   (0.3027 against 0.3114). Register row OWN05-224 asks the owner which fraction fixes the direction; the text change waits for it.

### SB6-11 As-of replay and SB7 trigger wiring (6 h)

- Here: as-of mode of 7d and 7e is built and tested (the assay-date edge of 7d is pinned in this wave).
- Outside: the SB7 trigger vocabulary (`KINDS` in the routing package, file triggers.py) has `assay_result_added` (class 3, restart at S03) and `release_pin`
  (class 2). SB6 conflict row 10 asks to name methylation profiles, long-read sets and registry releases.
- Proposed change: no new kind. A methylation profile or a long-read set arrives as `assay_result_added` with a source key that names the assay
  (`methylation_array`, `long_read_wgs`, the method words of SB6 conflict row 9); a registry release arrives as `release_pin`. Add the two words to whatever
  checks `source` in `make_event` (UNVERIFIED: only the first 70 lines of triggers.py were read, and whether the content of `source` is checked there is not known).

### SB6-17 Hand-offs (S20, 4a, 7d, S07 allelic) and messages (10 h)

- Here: the 7e records carry the routes of SB6 section 4 (small variants to S02 as a second set, structural calls to S20, chrM deletions to row 4a,
  methylation summaries to 7d); tests: the chrM hand-off test and the long-read-only test of the long-read test file.
- Outside, proposed: S20 ingestion takes a `platform` field (S20-04, SB6 conflict row 6); S02 takes a second set with a platform stratum and a phase field
  (conflict row 7; amendment text is row SB6-14, owner decision SB6-D7); row 4a takes a chrM deletion record. Shapes UNVERIFIED (the three targets were not read).

## B. Stale text after this wave, in files outside my paths

`genoarch_mito_validity_ext` renders its finding rows (file edits.py) and compares them with the table in `docs/impl/IMP63/PATCH_NOTES.md`; the two must change
together, so I changed neither. After this wave the base package itself abstains on an empty gene list or an empty table (VER12-015), hides input values
in its validation errors (VER12-016) and says "listed" where it names a predictor (VER12-019, commit e4df97c). Proposed replacements, in both places:

| Finding | Replace the last column with |
|---|---|
| VER12-015 | `resolve_validity` abstains with GENES_MISSING or GENCC_TABLE_EMPTY before the resolver runs; the base `run_4c` now abstains with the same two codes. |
| VER12-016 | Inputs of this package go through `validate_input`, which reports kinds and field paths only. The base models now hide input values in their errors too (one configuration line). |
| VER12-017 | Boundary tests of this package exercise 0.95, 0.10 and 0.00002 directly; the base package now pins the five thresholds of 4a by value as well. |
| VER12-019 | No such wording is emitted by this package. The base package now says 'listed' where it names a predictor (commit e4df97c). |

The fourth row was missing from the first version of this list (finding VER28A-006: the old text says the base string is unchanged, and e4df97c changed both of its
messages from "recommended" to "listed"). It is applied after the wave, in both places, in `edits.py` and in `docs/impl/IMP63/PATCH_NOTES.md`; rows VER12-015 to
VER12-017 above are still proposals.

## C. Proposals for rows left open by this wave (no edit made)

- VER13-015 (omics, hand-off words): the reviewer and IFC04 propose adapters IFC02-AD01, AD07 and AD10 and the S07 amendment AM11. New adapters are outside the
  wave, so nothing was built here. The abstention codes of S07 are missing from the converter table in the interop package (S07-ABSTAIN-POWER maps to nothing).
- VER13-008 (omics, tissue text echoed in the power message): the lint half is done. The echo itself needs a choice between two designs the reviewer names
  (quote and label the tissue, or restrict it to a token); S07 types `tissue` as a free string and the exact message frame of the spec carries it.
- VER12-018 (4c, as-of date after the newest archive labelled exact): two ways out (label it current, or refuse a date after the current pin); the spec's own
  reference function behaves as built, and register row OWN05-293 asks which as-of word the shared vocabulary holds. Left to the owner.
