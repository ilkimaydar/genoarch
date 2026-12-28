# IMP52 patch notes (R13-03, package `genoarch_handoff_target`)

Research use only. Nothing in this file was applied: IMP52 edits no existing package. Each entry names the package, the place, what the adapter does
today instead, and the change a later agent may make. Rows are `IFC03-Lnnn` (line nnn of IFC03_contract_table.tsv); themes `THnn` and amendments
`AMnn` are those of IFC04_themes.tsv and IFC04_spec_amendments.md. Where a fact was not read in this session it says UNVERIFIED.

## 1. Open review findings this package depends on

The base branch does not hold the VER16 fixes (VER16_report.md, VER16_findings.tsv; patches sit beside them). The adapters were written and tested against
the real output shapes of the base branch, so each finding below stays open until the integration agent applies its fix. When a fix lands, the listed
adapter can lose its workaround. The tests named here assert the old behaviour on purpose and would need a one-line change if a patch changed that
behaviour; no patch of the R12 fix set or of the three VER16 proposed_p2 patches does (VER18-032), so which patch would make a named test fail is UNVERIFIED.

| Finding | What is open | Adapter that works around it | Test that pins the old behaviour |
|---|---|---|---|
| VER16-07 (IMP44) | `licence_forbids` is an abstention reason in genoarch_compounds/vocab.py; IFC04 AM19 makes it a denial code | `gate.split_reason` returns a `genoarch_schema.runs.Denial` for `licence_forbids` and `insufficient_credits`; `normalise_abstention` refuses them | `test_normalise.py::test_licence_and_credit_reasons_are_denials_not_abstentions` |
| VER16-08 (IMP44) | the S09 shim (genoarch_compounds/models.py `S09Output`, line 95) rejects the object S09 really writes | `gate.s11_target` projects the four shared keys into the shim | `test_gate.py::test_the_real_s09_object_is_not_accepted_by_the_s11_shim_as_it_is` |
| VER16-09 (IMP47) | `S09Block` (genoarch_feasibility/s09_shim.py, line 143) needs `run_id` and `sha256`; S09 defines no digest rule | `s09_s18.bind_s09` stamps a copy of the object (run id, optional `mechanism.moi`) and takes `digest_of_raw` | `test_s09_s18.py::test_an_unstamped_s09_object_is_not_accepted_by_s18_as_it_is` |
| VER16-20 (IMP39 and IMP43) | S10 emits no structure counts; S09 `StructureIn` (models.py line 98) reads two counts | `s09_s10.structure_counts` derives a lower bound from the tier | `test_s09_s10.py::test_counts_are_a_lower_bound_read_from_the_tier` |
| VER16-21 (IMP44, IMP45) | the compound reference of S11 (`parent_chembl`, one optional `name`) differs from the S14 `CompoundRef` (`chembl_id`, at least one name) | `s11_s14.compound_subject` (ChEMBL id stands in as the name when S11 has none) | `test_s11_s14.py` |
| VER16-22 (IMP46) | the landscape `S09Decision` reads flat names, S09 writes nested ones | `gate.s21_decision` flattens | `test_gate.py::test_the_flat_decision_for_s21_is_read_from_the_nested_s09_object` |
| VER16-05, -06, -10, -12, -13, VER14-F28 | validation errors and spec-fixed messages repeat input text (gene symbol, disease label, unknown key names) | no adapter copies an input value into a refusal; the tests check one case | `test_s05_s09.py::test_a_refusal_does_not_echo_the_input_value` |
| VER14-F17 (IMP41, IMP42) | S15 core cannot carry the S18, S21 and IMP42 blocks (checks.py line 23 `BLOCK_STAGES`) | `to_s15.S15SubBlock` (local shim) and `s15_sub_block_from_s18` | `test_to_s15.py::test_a_refused_s18_note_reads_as_abstained_at_the_s15_boundary` |
| VER14-F18 (IMP30) | S15 and S17 each hold their own pin and provenance shapes | `s15_s17` converters in both directions | `test_s15_s17.py` |
| VER14-F23 (IMP41, IMP30) | `case_id` is free text in S15 and S17 | not enforced here; the example uses a plain id | none |

## 2. genoarch_dag (the runner and the planner)

1. **Optional edges** (IFC03 rows 19, 21, 34, 50 and 124; IFC04 wave W7). The runner (genoarch_dag/runner.py, module note lines 6 to 8) turns every
   dependent of an ABSTAINED stage into ABSTAINED and of a SKIPPED stage into SKIPPED. S14 must still run when S09 abstains, S11 is skipped when S09 has
   no direction, and S15 must still run when S09, S11 or S14 abstained. The adapters therefore treat S09 to S14, S09 to S15 and S11 to S15 as inputs of
   the case, not as edges (`gate.UNDECLARED_EDGES`, `chain_inputs`). Change a later agent may make: an `optional` mark on an edge, read in the planner's
   ready test (planner.py, the Kahn pass at lines 115 to 133) and by the runner before it propagates an abstention. Alternative: leave the graph as it is
   and keep the orchestrator rule of this package.
2. **Cycle** (IFC03 rows 15 and 125; sketch A20). S10 must run before S09 (S09 reads structure counts) while the spec wording draws S09 to S10. The planner
   raises `CycleError` (planner.py line 133) if both edges are declared. This package takes the order S10 before S09 (`s09_s10.S10_BEFORE_S09`); only the
   edge S10 to S09 should be declared.
3. **Unbuilt stages.** S12 and S13 have no package. The runner has no notion of a stage that is declared but not built; this package makes the two
   envelopes at the S15 boundary only (`stubs.py`). A registry entry that returns a NOT_BUILT abstention would make the runner produce them itself.

## 3. genoarch_schema

1. **One result, payload or abstention** (genoarch_schema/stage.py, rule ST-03 at lines 30, 174 and 208). S09, S10 and S11 can answer for part of their
   panels and abstain on the rest (IFC03 row 98; TH14). Default here: keep the panels in `payload` with a `stage_flag` and report the
   abstention beside the result (`gate.to_stage_result`, setting `partial_panels=payload_flag`, DEFAULT_ASSUMED). Setting `sidecar` returns the
   abstention as the result and the panels beside it. A schema change (a payload allowed beside an abstention) would remove the need for either.
2. **Abstention limits** (IFC03 rows 100 and 101). `Abstention.detail` is at most 300 characters; the S09 messages are longer (the golden S09 abstention has over 300) and
   the action lists of S09 (`{action, separates, text}`), S10 (`next_evidence`) and S11 (strings) are not the `ResolveWith` token form. The adapter cuts
   with `...`, keeps the full text in `NormalisedAbstention.full_message`, and keeps an action only when it is already a token or a mapping is passed in
   (`dropped_actions` counts the rest). AM19 would put the same limits into the three stage specs.
3. **Denial codes** (IFC03 row 99). See VER16-07 above; `Denial` is in genoarch_schema/runs.py.
4. **PinRef.resource_id** is a lower-case slug; the pins of S15 and S17 carry a display name. `s15_s17.resource_slug` lower-cases and replaces other
   characters with an underscore (this package's own rule, UNVERIFIED against any spec).

## 4. genoarch_target (S09, IMP39), AM16

1. Stamp: `run_id` and the object digest are added by the orchestrator (`bind_s09`); S09 defines no digest rule (VER16-09). Proposal: one sentence in S09
   section 2 naming the canonical form (the `digest_of_raw` form of genoarch_feasibility) and who stamps it.
2. `mechanism.moi`: S09 does not echo the mode of inheritance that S18 reads; `bind_s09(moi=...)` adds it to the copy (AM16).
3. `panels.constraint.lof_oe_upper` carries no provenance field; S15 wants a `Measured` with a pin or ledger reference. The adapter points to
   `ledger:S09` when no pin is found (`to_s15._measured`).
4. Id prefixes: S09 accepts `SYNTH:` ids (models.py lines 24 and 25), S11 accepts MONDO, ORPHA and EFO only, so a synthetic S09 output cannot reach S11
   (`HO_DISEASE_OUT_OF_DOMAIN`). The worked example swaps the disease id for the one the S11 example uses.
5. Target id for S18: the A07 sketch joins gene and disease with a bar, which the S18 `Ident` pattern refuses. This package joins with `__`
   (DEFAULT_ASSUMED `target_id_separator`, IFC03 row 44). A spec line fixing the rule would close it.

## 5. genoarch_compounds (S11, IMP44) and genoarch_safety (S14, IMP45)

1. S11 `compound.name` may be null; S14 `CompoundRef.names` needs one name at least. `compound_subject` uses the ChEMBL parent id as the name. A change
   to S14 (name optional when `chembl_id` is present) would remove the stand-in.
2. S14 `Subject` for a compound allows no gene and no direction, so the link from a compound to its target is lost at S14 (it stays in S11 and S15).
3. S14 flag `pin` is free text ("Open Targets Platform 26.09 (SYNTHETIC pin)") and the resource row carries `name` and `version`; no rule joins them.
   `PinTable.id_for_label` matches the exact version, else name and version both inside the text, and refuses on zero or several matches (UNVERIFIED rule).
4. S14 `released` and `as_of_date` may be a month (`2026-09`). An S15 pin holds a date or none; a month reads as no date (`date_quality` unknown).
5. S11 evidence rows of licence class D are dropped; a compound whose evidence is all class D is refused (`HO_CLASS_D_ROW`, IFC03 row 69).

## 6. genoarch_translation (S15) and genoarch_report (S17): the change set of AM17

1. `StageEnvelope.stage` is S01 to S14. S18 and S21 are not stages of the envelope list; AM17 puts them in `sub_blocks`, whose type (`BlockOutput`)
   holds S15b to S15g only. Local shim: `S15SubBlock`. Proposed: widen `sub_blocks` (one S15 change set, not one per stage).
2. Safety rows: genoarch_translation has no model for S14 rows (its README says not modelled). Local shim `S15SafetyRow`, written from s15_contract.py in
   the spec examples. Proposed: add the model to genoarch_translation.
3. `Pin.digest` is required and no stage emits one. The adapter hashes the resource record as the stage reported it and sets `verified` and
   `licence_verified` to false, so S15 lists every pin as unverified. `StageEnvelope.output_hash` is left empty (no stage emits one; which hash S15
   expects is UNVERIFIED).
4. `RetrievalRow.limitations` must not be empty; S11 states no limits for a row without flags, so the adapter adds two fixed lines (one of them says
   that no further limit stated is not a finding that none exists).
5. S17 `Pin.attribution_req` and `published_at` are required; S15 has neither as text. The converter writes `UNVERIFIED` for the attribution unless a
   table is passed, and the retrieval date as the date when the pin has no release date (with date quality `unknown`).
6. `no_modality_fit` (IFC03 row 64): envelope status SUCCEEDED by default (DEFAULT_ASSUMED `no_modality_fit_status`), ABSTAINED on request.

## 7. genoarch_reconcile (S05) and the stubs

1. S05 `DiseaseId` is `^[A-Za-z]+:\d+$`, so a hypothesis cannot carry a `SYNTH:` disease id; the tests use `MONDO:0000000`.
2. Variant ids: S05 allows `M`, S09 uses `MT` in some places (TH01); not converted here (belongs to IMP50).
3. A withheld S05 gate (IFC03 row 7): passed on with a note by default (DEFAULT_ASSUMED `s05_withheld`), refused on request.
4. Stub status: the brief says the S12 and S13 stubs abstain; IFC03 row 94 and AM17 say SKIPPED with reason `not_built`. Default ABSTAINED with the
   code `NOT_BUILT` (DEFAULT_ASSUMED `stub_status`, TH30); the stub carries no A10 reason word because S15 envelopes hold a code, not a word. The
   action token `build_stage` is this package's own.

## 8. Contract rows that IFC03 marks as needing a spec edit or an owner decision

IFC03_adapters.md ends with 16 rows that no adapter can settle: 7, 20, 26, 41, 53, 54, 61, 63, 76, 84, 91, 92, 110, 111, 112 and 126. This package makes a
documented choice for four and nothing for the other twelve: row 7 (setting `s05_withheld`), rows 61 and 63 (the adapter reads the S09 echo and refuses
when it is absent, and points a constraint value to `ledger:S09` when it has no pin) and row 84 (the pin and envelope converters, with the gaps in
section 6). Rows 20, 26, 41, 53, 54, 76, 91, 92, 110 to 112 and 126 are untouched.

Also not built, each with its reason in IMP52_report.md: the S21 band to `Measured` of sketch A08, the opaque trial ids of sketch A10 (S15 has no slot; the
sketch says to use `trial_lookup.studies`), the residue list from `hgvsp` of sketch A04 (IFC03 row 18), the S06 reader of sketch A03, and the
register-wins rule of sketch A17 (needs the resource register, which this package does not read).
