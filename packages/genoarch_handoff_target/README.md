# genoarch_handoff_target

Research use only. This package converts what one platform stage hands to the next, for the hand-offs that the interface review (IFC03) found
without an adapter: S05 to S09, S09 to S10, S09 to S11, S11 to S14, S09 to S14, S09 to S18, S14 to S15, S09 and S11 to S15, S15 to S17, S18 and S21 into
S15, and the two stages that have no package (S12 and S13). It re-runs no stage, calls no service and opens no connection. Every function takes the
public models or the output dictionaries of the stage packages and returns the shape the next stage reads, or refuses with a typed reason.

What it does not do: it does not make any stage's result more certain, it never fills a missing value (an identifier, a date, a consequence, a
licence class), and it never turns an abstention into a negative finding. Absence of a result is carried as absence. Nothing here is a statement about
a person or a care decision.

## Run the tests

From the repository root, with the shared interpreters of the workspace (Python 3.10 syntax; tested on 3.12 and 3.13):

    python -m pytest -q -p no:cacheprovider packages/genoarch_handoff_target

The tests read stage outputs from `tests/fixtures/` (copies of the golden files of the sibling packages under a `synthetic_notice` wrapper;
`tests/fixtures/build_fixtures.py` rebuilds them). No test uses the network; `conftest.py` makes every connection raise.

## Public functions

| Hand-off (sketch) | Module | Functions |
|---|---|---|
| Gene identity (A01) | `ids` | `GeneTables`, `GeneIdentity`, `resolve_gene` |
| S05 to S09 (A02, A03) | `s05_s09` | `hypothesis_to_target`, `collapse_moi`, `listed_modes`, `TargetHandoff` |
| S10 around S09 (A04, A20, A22) | `s09_s10` | `s10_input`, `structure_counts`, `with_structure_counts`, `tag_payload`, `taint_for_s11`, `S10_BEFORE_S09` |
| S09 to S11, S14, S21; chain (A05, A08, A12 to A14, A19) | `gate` | `s11_gate`, `s11_target`, `s11_input`, `s14_subject`, `s21_decision`, `chain_inputs`, `UNDECLARED_EDGES`, `normalise_abstention`, `split_reason`, `to_stage_result`, `is_stopped` |
| S11 to S14 (A06) | `s11_s14` | `compound_subject`, `compound_subjects` |
| S09 to S18 (A07) | `s09_s18` | `bind_s09`, `s18_target`, `s18_request`, `target_id_for`, `S18Binding` |
| To S15 (A09 to A11, A16, A17, A21) | `to_s15` | `PinTable`, `s15_target`, `s15_retrieval_rows`, `s15_safety_rows`, `s15_sub_block_from_s18`, `envelope_from_s09`, `envelope_from_s11`, `envelope_from_s14`, `skipped_envelope`, `stage_envelope` |
| NOT_BUILT stubs (A18) | `stubs` | `not_built_envelope`, `complete_envelopes` |
| S15 and S17 (A16) | `s15_s17` | `pin_to_s17`, `pin_to_s15`, `pin_to_pinref`, `prov_to_int`, `prov_to_text`, `envelope_to_s17`, `envelope_to_s15` |
| Choices and refusals | top level, `errors`, `settings` | `Settings`, `DEFAULT_ASSUMED_LABELS`, `HandoffRefused`, `Refusal`, `REFUSAL_CODES` |

A refusal (`HandoffRefused`, with a `Refusal` in `.refusal`) holds a code (`HO_...`), a detail of at most 300 characters that never repeats an input
value, the IFC03 rows it answers and the evidence that would resolve it. `Refusal.to_abstention()` gives a `genoarch_schema.Abstention`.

## Choices the owner has not made (DEFAULT_ASSUMED)

Each is one field of `Settings`; an output built under one carries a `DEFAULT_ASSUMED:<name>=<value> (<decision>)` label. A test per field shows that
another value changes the output.

| Field | Default | Other value | Source |
|---|---|---|---|
| `moi_when_several` | `unknown` | `refuse` | TH06, IFC03 row 3 |
| `stub_status` | `ABSTAINED` | `SKIPPED` | TH30 and the work brief; IFC03 row 94 and AM17 say SKIPPED |
| `no_modality_fit_status` | `SUCCEEDED` | `ABSTAINED` | IFC03 row 64 |
| `s05_withheld` | `pass_with_note` | `refuse` | IFC03 row 7 |
| `partial_panels` | `payload_flag` | `sidecar` | TH14 option (a); the A14 sketch is the other value |
| `target_id_separator` | `__` | any of `_ . : -` | IFC03 row 44 (the sketch's bar is refused by S18) |

## Integration shims

Two local models stand in for shapes that no package holds: `to_s15.S15SafetyRow` (S14 rows for S15, written from the S15 contract file of the spec
examples) and `to_s15.S15SubBlock` (S18 as a block of the S15 dossier). Both are marked in their docstrings and listed in PATCH_NOTES.md. Three
workarounds for open review findings (VER16-08, VER16-09, VER16-20) are named there too; they come out when the integration agent applies the fixes.

## Worked example

`examples/chain_input.synthetic.json` holds two real S09 outputs (copied from the S09 golden file; the disease id of the first is swapped for one that
S11 accepts) under a `synthetic_notice`. The command, run in the package folder (the package imports its sibling packages, so `PYTHONPATH` must hold the
repository's `core` folder and every folder under `packages/`; POSIX shell; without it the command ends in `ModuleNotFoundError` for a sibling package):

    PYTHONPATH="../../core:$(printf '%s:' ../*/)" python -m genoarch_handoff_target examples/chain_input.synthetic.json

prints `examples/chain_report.golden.json`, byte for byte, on every run (a test holds this). For each target it shows what the gate does:

1. The proceeding output (direction `increase`) passes the S11 gate, gives an S14 subject with direction `increase`, and is stamped for S18: the
   stamped copy and its digest (`run_digest`) differ from the digest of the object as S09 wrote it (`source_digest`), because the run id is added.
2. The abstaining output (direction `undetermined`) skips S11 with `HO_UPSTREAM_ABSTAINED` and still goes to S14 and S18 (S14 and S18 read the same
   S09 object; this is the "no optional edges" rule, `UNDECLARED_EDGES`).
3. S12 and S13 appear as stubs named `NOT_BUILT`. A stub holds no list, no score and no label of a screen; it says the stage was not built.

The command refuses an input without the notice: it is a demonstration on synthetic data. A real case goes through the Python functions.

## Not built, and what is UNVERIFIED

Not built: the S21 band to `Measured` (A08), the opaque trial ids for S15 (A10), the residue list from a protein change (A04, IFC03 row 18), the S06
reader (A03), the register-wins licence rule (A17), the S21 block of S15 (A21). Sixteen contract rows need a spec edit or an owner decision (see
PATCH_NOTES.md, section 8). UNVERIFIED: the resource that supplies the gene tables; the rule that links an S14 pin text to a resource row; the mapping of
S17 `approximate` to S15 `unknown`; the pin slug rule; the action token `build_stage`; the source of the S14 `modality_rows` (taken from the S09
`supported` list). Author-run tests only; no second agent has checked this package.
