# genoarch_handoff_report

Hand-off adapters between pipeline stages of the Genoarch research platform: S05 to S08, S06 to S07, S07 and S08 to the report (S17), the records of SX1 and SX3, and the review (SL08) and training (SL11) hand-offs. It also holds the reasoning tables (status, abstention and routing words), the report envelope and one worked example. **Research use only**: nothing here is meant to guide care, and the package reports only what the stage packages gave it.

Every adapter is a pure function on the public models of the sibling packages (imported, never copied). It reads no clock, file or network. A value that cannot be converted raises `HandoffRefusal` with a fixed message that never repeats the input; an adapter never repairs a refusal by guessing (no variant key, disease id, hash or sign-off is invented).

## Quick start

```
cd packages/genoarch_handoff_report
python -m pytest -q -p no:cacheprovider
python -c "import conftest, sys; from genoarch_handoff_report.example import main; sys.exit(main(['examples/worked_example.input.synthetic.json']))"
```

`conftest.py` puts the sibling packages of this repository on the path, so nothing needs installing. The second command prints the golden text of the worked example.

## Choices left to the owner (DEFAULT_ASSUMED)

Choices that a specification leaves to the owner are built under the recommended default of IFC04, collected in one settings object (`Picks`, instance `DEFAULT_PICKS`) and labelled `DEFAULT_ASSUMED` with the theme id (`DECISIONS`, `labels_of`). A caller holding a different decision passes `DEFAULT_PICKS.replace(...)`; `tests/test_picks_owner_items.py` shows that each table changes an output. The owner confirms every row; none is a requirement of a specification.

| Theme | Default that is built | Where |
|---|---|---|
| TH01 | the canonical key is the one wire form; A10 text is display only | `ids`, `s05_s08` |
| TH04 | a hypothesis may have no disease id; the report prints "no disease linked"; never invented | `disease` (needs a report edit, PATCH_NOTES) |
| TH08 | licence letters A to D plus U (U fails closed like D) | `s06_s07.licence_letter` |
| TH10 | PinRef at package edges; release becomes exact on the report pin | `pins` |
| TH11 | one canonical hash; prefix handled at the edge; hash fields named `*_digest` or `*_hash` | `hashes`, `envelope` |
| TH12, TH13, TH14 | token plus 300-character detail; per-code reason table; denial carries no hash | `abstentions` |
| TH15, TH25 | word tables for status, skip and replay words | `status` |
| TH20, TH21 | mechanism unknown until S06 emits one; one next-evidence shape | `s06_s07`, `next_evidence` |
| TH23 | numbers wrapped as `Measured` at the boundary | `report` |
| TH24, TH02 | stored models stay; board and demo shapes are views | `sx_records`, `demo` |
| TH26 | decision and reason tables; fail-closed gate stand-in | `review_gate` |
| **TH22** | **OWNER_ITEM: which report model renders is not decided**; `report_model_choice` raises until a value is given | `pending` |

## What is built (task table of IFC02, sketches AD01 to AD31)

BUILT: AD01 to AD05, AD07 to AD13, AD15 (the conversion half is BUILT_IN_R12: `DemoCase.to_case_spec_v2`), AD16 to AD21, AD23 to AD31. PARTIAL: AD06 (the `genoarch_reconcile` model cannot hold the widened shape), AD14 (word table only; the model choice stays with the owner), AD22 (no wiring to `genoarch_gov.check`). Also built beyond the sketches: the S05 to S08 candidates (H02), the S05, S07 and S08 report envelopes, the disease link (IF02-031, TH04) and the sign-off from a review decision. Open rows that need an owner choice or a specification edit are listed in `pending.OPEN_ITEMS` (20 rows) and never passed.

## Public API

| Area | Names |
|---|---|
| Identity | `hgvsg_to_key`, `variant_text_to_key`, `variant_id_to_key`, `key_to_display_hgvsg`, `keys_for_display`, `id_problems` |
| Hashes and references | `canonical_hash`, `policy_hash`, `bare`, `prefixed`, `check_hex`, `rename_digest_fields`, `prov_seq`, `prov_seqs`, `AuditSink`, `audit_line` |
| Abstentions | `convert_abstention`, `convert_s06_abstention`, `resolve_with`, `fit_detail`, `template_overruns`, `fix_denied` |
| Status words | `composed_status`, `s06_stage_word`, `require_cascade_agreement`, `to_skip_code`, `replay_verdict`, `s17_to_dossier_status`, `list_gaps` |
| Stage edges | `s08_candidates_from_s05`, `to_routing_candidate`, `from_routing_candidate`, `candidates_for_s07`, `rank_link`, `mechanism_for_s07`, `asof_args`, `licence_letter` |
| Pins and next evidence | `to_pinref`, `s08_pin_to_pinref`, `s07_pin_ids`, `pinref_to_report_pin`, `unify_next_evidence` |
| Report | `make_envelope`, `s05_envelope`, `s06_envelope`, `s07_envelope`, `s08_envelope`, `build_report_input`, `disease_fields`, `measured` |
| Review and records | `signoff_from_decision`, `evidence_digest`, `wording_digest`, `can`, `sharing_level`, `split_run_request`, `stage_tokens`, `demo_case_view` |
| Owner items | `pending_register`, `decision`, `report_model_choice`, `Picks`, `DEFAULT_PICKS`, `DECISIONS` |

## Integration shims

Stages S01 to S04 have no stage package composed here; the worked example carries them as the report-shaped records that the report package ships for its own example (INTEGRATION SHIM). `S08Candidate` in `s05_s08` is a shim for the S08 candidate in key form (amendment AM02b); the package model `genoarch_routing.contract.Candidate` is still the text form and is produced by `to_routing_candidate`. The gate stand-in `review_gate.can` is a shim for a per-case flag check that `genoarch_gov` does not have.

## Worked example

`examples/worked_example.input.synthetic.json` holds one synthetic case (header `synthetic_notice`): an S05 output of three hypotheses, three S06 verdicts, the S07 output and candidates of the `genoarch_omics` worked example (only the case id is changed), an S08 output sealed by `genoarch_routing`, pin rows, a resource register, S01 to S04 records and one recorded review decision.

1. The S07 candidates carry text variants (`chr3:g.50000200G>A`); `rank_link` converts each to a key for the case build and joins it with the S05 hypotheses on gene and key: c1 to rank 1, c2 to 2, c3 to 3 (with the S07 input candidates omitted the join is on the gene alone and the variant is not compared). A candidate that does not join one to one is refused.
2. `s05_envelope`, `s06_envelope`, `s07_envelope` and `s08_envelope` write the report records: statuses from the shipped word tables, S07 pins as integer ids, the cascade status checked against the S05 gate, and the report's own hash on each record.
3. `signoff_from_decision` restates the recorded decision with the evidence hash and the wording hash apart; the second read gives a second record. It checks the session of the decision it is given; the second reader's session is not available to it (the SL08 second read holds a name, a time and a verdict and has no session field), so the check that the second reader worked in an interactive session is the one SL08 makes when it records the read, and this package relies on it.
4. `genoarch_report` assembles the report. Expected: status `candidate` (S05 answered, S07 contradicts the top hypothesis), no refusals, variant `9-30000400-A-G` in state `live`.

The golden text is `examples/worked_example.golden.txt` (byte-stable; the test compares it). Negative cases are in `tests/test_report_chain.py`: a candidate with no rank, a missing disease id, an observed pin, a contradictory gate, a cascade disagreement.

## What this package does not do

It makes no choice for the owner (the report model, the lab licence class, the token register), registers no token, changes no existing package and widens no model: each gap that needs a specification edit or a package change is a proposed diff in `docs/impl/IMP51/PATCH_NOTES.md`. It does not compute a stage result and states no result of its own.
