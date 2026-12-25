# IMP93: proposed changes outside the files this wave may touch

Nothing here is applied. Each item names the finding or task, who acts, and what to change.

## 1. VER14-F18 (pin and provenance shapes of the report package against the translation package): owner row OWN05-082, theme TH10

Owner choice first: register row OWN05-082 asks whether S15 and S17 share one pin type or each uses `PinRef` at its package boundary (IFC04 default: `PinRef` at the
edges). After the answer, the integration branch adds one pin adapter, tested in both directions. Per the VER14-F18 evidence the two packages differ in the
`date_quality` words, in `version_kind`, and in whether a pin carries a digest, `licence_verified` and `verified` (translation) or `attribution_req` (report). The
report package already has `s17_core.input_pin_to_ref` and `ref_to_input_pin` in `genoarch_report_ext`; they map by name only and leave `date_quality` empty.
Not re-verified in this wave.

## 2. VER14-F27 and INT09-007 (the report package examples lack the exact line `SYNTHETIC, not a real person`): larger than a steward fix

Needed to meet the R13 example rule (text example files start with the line; every JSON example carries `synthetic_notice`):

1. `genoarch_report/inputs.py` `validate_input`, `genoarch_report/cards.py` `parse_card_inputs` and `genoarch_report/verify.py` `verify_report`: drop the key
   `synthetic_notice` where they already drop keys that start with an underscore.
2. `genoarch_report/render.py` (`render_json`, `render_markdown`, `render_html`), `genoarch_report/examples.py` (`generate`) and `genoarch_report/cli.py`: carry the
   notice from the input to the three renderings and to the cards bundle, as `note` is carried today for `_label`.
3. `genoarch_report/schema.py`: let the generated report schema accept the top-level key (today only keys that start with an underscore).
4. `web/js/report_view.js`: accept the top-level key in the closed list of report parts, or the page refuses the package's own golden file.
5. Regenerate the goldens with the package command (`python -m genoarch_report examples`) and re-pin the viewer tests that read them.

Seven source files, one page file and four goldens: more than one steward change, and item 4 touches the report contract that OWN05-258 holds open.

## 3. SX1-22, the "SL11 B8 extension" part

The registry-to-card generator of SL11 B8 is in `genoarch_training` (registry model, sync check, Markdown cards). Extending it with the SX1 fields means either an edit in
that package or an adapter that builds `genoarch_report.cards.RegistryRow` records from its stage registry. Both are outside this wave (no new adapter; another
package). Propose the adapter to the integration agent after the registry fields for failure classes and limits exist (SX1-24, content owner decision SX1-D8).

## 4. S17 task 4, the S19 prior tests beside the gene rows: owner row OWN05-258 (and OWN05-071, theme TH22)

The S19 prior-test record has the fields `test_id`, `method`, `analysis_scope`, `gene_count`, `setting`, `report_year`, `result`, `genome_build`, `design`,
`reanalysis`, `data_available`, `coverage` (S19 specification, data table); `genoarch_schema.case.PriorTest` is the typed form. Listing them beside gene rows adds a
part to the report contract (`coverage`), which the page's closed list of parts and the generated schema must accept in the same change. Do it after the owner says
which side names the report contract.

## 5. VER14-F11 (the report wording lint misses a dose with a unit, several verbs and look-alike letters): owner row OWN05-105

Owner choice first (one shared forbidden-content module, or per-package lint). If the shared module is adopted, replace `genoarch_report.lint.scan_text` and `fold` by
it; if not, port the folding and the dose-with-unit and verb patterns of the translation package into `genoarch_report/lint.py` and extend
`tests/test_ledger_lint.py` with the strings of the finding.

## 6. VER23-028 (stamp the D-S17-3 default in the fragment output): owner row OWN05-226

After the owner answers D-S17-3, call `assumed()` for it in `genoarch_report_ext/s17_fragment.py` as the other nine decisions do, name it in the package README and add the
one test that another value changes the output.

## 7. Shared files

No shared file needs a change from this wave: no web file is added (so no `node --check` line), no package is added, and the new module `genoarch_report/replay.py`
sits inside an existing package.

## 8. What the integration agent should know about the changes that are applied

* No golden file and no visible page sentence changed. The F08 label change is covered on the page side by one added test in `tests/js/report_view_check.mjs`: the page
  already lists `uncalibrated` among its measured labels, and the test fails if the word is removed.
* VER14-F09: the hand-off package already refuses the same contradicting gate (`HR-GATE-CONTRADICTS` in `genoarch_handoff_report/s05_s17.py`). The report package now
  refuses it too (`S17-REFUSE-INPUT` at `S05/payload/gate`), so the two agree and the adapter check can stay.
* VER14-F22: a payload key of the closed forbidden list now refuses the whole report. A read of the code (not a run) found the words `route` and `eligible` as field names
  only in the SB5 models of `genoarch_reconcile` and in `SplicingResult` of `genoarch_mechanism_ext`; none of them is dumped into a payload by the hand-off builders for S05
  to S08. No S04 builder exists in the hand-off package, so S04 payloads built elsewhere are UNVERIFIED. A stage that adds a field with one of the 21 words later gets a
  refusal at `STAGE/payload`, which is the intended fail-closed behaviour.
* S17 task 14 (`genoarch_report/replay.py`, 106 lines) is above the "about 60 changed source lines" guide. It is one new module with its own commit and its own test file and
  changes no existing behaviour; the integration agent may drop that single commit. The README paragraph on the F08, F09 and F22 rules is a separate commit.
