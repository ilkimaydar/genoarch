# genoarch_evidence_ext

Leftovers of stage S04 (variant assessment) and sub-steps 4b, 4e, 4f and 4g (SB4) that the first build did not cover. Research use only: the package is
research triage of evidence items and gives no advice about any person. Python 3.10 or newer. It reads no network, key or model: the one connector runs on
a replay transport that holds a recorded, invented response.

Every choice that the owner has not made is built under the specification's recommended default. Each output that depends on such a choice carries
`decisions: [{decision_id, label: DEFAULT_ASSUMED, value, owner_status}]`, and the choice sits in one object, `ExtSettings` (`genoarch_evidence_ext/settings.py`).
A source whose licence has not been read by a person stays UNVERIFIED and is read from a fixture only.

## Worked example

Run from the repository root with this package and the sibling packages it imports on `PYTHONPATH` (the tests need none of this: their `conftest.py` sets
the path; a test runs this very command and compares its output with the golden text below):

    PYTHONPATH=packages/genoarch_evidence_ext:packages/genoarch_curation:packages/genoarch_evidence:packages/genoarch_review:packages/genoarch_resources:packages/genoarch_connectors:packages/genoarch_interop:packages/genoarch_prov:packages/genoarch_schema:packages/genoarch_gov \
        python -m genoarch_evidence_ext.worked_example packages/genoarch_evidence_ext/examples/example_input.synthetic.json

The input, `examples/example_input.synthetic.json`, is built by `examples/make_example.py`; it carries `synthetic_notice` and every value in it is invented.
The text below is `examples/example_output.golden.txt`; a test compares the command's output with it byte for byte.

```text
SYNTHETIC, not a real person (case SYN-0620)
Research use only. This is research triage of evidence items. It is not a result for any person's care and gives no advice about any person.

S4-04 licence gate (predictors, by licence mode)
  open_only   used: alphamissense; denied: alphagenome, revel, spliceai
  academic_nc used: alphamissense, revel, spliceai; denied: alphagenome
  byo         used: alphagenome, alphamissense, revel, spliceai; denied: none
  academic_nc dated 2026-12-11: used alphamissense; reasons NO_VERSION_BY_ASOF
  decision S04:O1 DEFAULT_ASSUMED = no_credits_on_academic_nc

S4-09 gene context (adds no points)
  HGNC:1001: release v4.1.1 reading below_cutoff; haploinsufficiency archive 2026-06-01 score 3; adds_points false
  HGNC:1002: release v4.1.1 reading at_or_above_cutoff; haploinsufficiency archive 2026-06-01 score 0; adds_points false
  gnomad licence class C (share_alike); decision S04:O3 DEFAULT_ASSUMED

S4-11 gene-specific specification banner (replayed list, no threshold changes)
  found true: A gene-specific specification (SYN-SPEC-0001, version 1.0.0) is listed for GENE_A; this release shows a banner only and changes no threshold.
  as of 2026-01-01: SPEC_NOT_YET_PUBLISHED

S4-12 evidence forms (wording DRAFT_PENDING_REVIEW)
  accepted 2, refused 0
  conflict OPPOSED_STRONG: Strong evidence in opposite directions was entered (BS2, PS3); a reviewer decides which one stands.
  decision S04:WORDING_REVIEW DEFAULT_ASSUMED = pending_owner_review

SB4-03 splice scores through the replay transport
  retrieval OK origin replay:SYNTHETIC pin size 293
  1-200000100-C-T route splice_scoring evidence PP3 +1
  open_only: SOURCE_NOT_ADMITTED
  decision SB4:D2 DEFAULT_ASSUMED = both_enums

SB4-07 G2P snapshot reader (fixture only, licence UNVERIFIED; snapshot 2026-06-01 exact)
  HGNC:1001: moi AD, mechanism set DN,LoF
  HGNC:1002: moi AR, mechanism set LoF
  as of 2025-01-01: snapshot refused
  decision SB4:D4 DEFAULT_ASSUMED = pinned_g2p_panel_files

SB4-11 point tables from two transcriptions: confirmed (TRANSCRIBED_TWICE:SYN-CITE-1)
  draft PS2 points 2 status draft level source person
  decision SB4:D5 DEFAULT_ASSUMED = person_states_level

SB4-15 curation workspace (policy single, audit rows 1)
  hand-off to S04: 1 item, refused 0; evidence screen accepted 1
  reviewed_by edges 1, each with an audit row hash: True
  decisions SB4:D6 DEFAULT_ASSUMED, SB4:D7 DEFAULT_ASSUMED

SB4-18 sidecar (shape only)
  statements 1, vrs_id None, score files 0
  seqr export: refused (EXPORT_FORMAT_NOT_READ); decision SB4:D8 DEFAULT_ASSUMED
```

Walk-through, one block per task:

1. Licence gate (S4-04). The same four predictors give different answers in the three run modes; a dated run needs a predictor version with a known date.
2. Gene context (S4-09). The gnomAD release follows the as-of date; the value is shown with a reading only where the specification states a cut-off; no points are added.
3. Specification banner (S4-11). The newest listed gene-specific specification published by the as-of date is named in a banner; no threshold changes.
4. Evidence forms (S4-12). Two strong entries in opposite directions are accepted and shown as a conflict; a reviewer decides which one stands.
5. Splice scores (SB4-03). One request goes to the replay transport; the answer becomes a supporting row and carries a pin (sha256 and size).
6. G2P reader (SB4-07). A pinned fixture is read as of the as-of date; before the first archive the snapshot is refused.
7. Point tables (SB4-11). Two different people copy a table; only a copy with zero differences is used for a draft.
8. Review workspace (SB4-15). One accepted item writes one audit row; the hand-off to S04 passes the entered-item screen.
9. Sidecar (SB4-18). A shape-only statement with `vrs_id: null`; the seqr export is refused.

## Task status

Statuses compare with the first build (R12). Nothing here is BUILT in full: every real source behind these tasks is unread or unlicensed (UNVERIFIED).

| Task | R12 status | This build | What is missing |
|---|---|---|---|
| S4-04 licence gate | PARTIAL | PARTIAL | `@resource` wiring and register cross-check built; credits and storage rules follow O1 (DEFAULT_ASSUMED) |
| S4-09 gene context | PARTIAL | PARTIAL | context by as-of date; no real gnomAD or ClinGen data; O3 (DEFAULT_ASSUMED) |
| S4-11 specification banner | NOT BUILT | PARTIAL | detector over a replayed list; the registry's access path and terms are UNVERIFIED |
| S4-12 evidence forms | PARTIAL | PARTIAL | form definitions and conflict rules; wording is a draft until the owner reviews it |
| SB4-03 score retrieval | PARTIAL | PARTIAL | replay-only adapter with pin; no live request (egress gate, terms, host list) |
| SB4-07 G2P reader | PARTIAL | PARTIAL | fixture reader; real file layout and terms unread; D4 (DEFAULT_ASSUMED) |
| SB4-11 point tables | PARTIAL | PARTIAL | two-person transcription and diff; no real numbers; D5 (DEFAULT_ASSUMED) |
| SB4-15 review workspace | PARTIAL | PARTIAL | audit sink on the SL08 chain; D6 and D7 (DEFAULT_ASSUMED); option (b) of D7 not built |
| SB4-18 sidecar | NOT BUILT | PARTIAL | shape only; formats unread; D8 (DEFAULT_ASSUMED) |

## Decisions built under a default (all DEFAULT_ASSUMED; the owner has decided none)

| Decision id | Default | Other value | What changes |
|---|---|---|---|
| S04:O1 | `no_credits_on_academic_nc` | `no_persisted_class_d_points` | which restricted predictor uses are refused |
| S04:O3 | `C` | `A` | gnomAD licence class and its share-alike marker in the context block |
| S04:WORDING_REVIEW | `pending_owner_review` | `reviewed_by_owner` | the wording status printed on every form (this id is this build's own) |
| SB4:D2 | `both_enums` | `merged_enum` | whether the operator profile also gates a score source |
| SB4:D4 | `pinned_g2p_panel_files` | `open_targets_rows` | which source rows the 4e reader accepts |
| SB4:D5 | `person_states_level` | `band_s05_score` | who picks the phenotype-match level of a PS2 or PM6 draft |
| SB4:D6 | `single_default_two_person_selectable` | `two_person_always` | the reviewer policy of a new workspace |
| SB4:D7 | `lower_only` | `raise_within_ruleset_max` | a reviewer may lower points only; the other option is not built (`SETTING_NOT_BUILT`) |
| SB4:D8 | `va_spec_sidecar_only` | `sidecar_and_export_stubs` | whether seqr and Scout stubs are returned |

A value other than the default is the caller's own statement and is labelled `CALLER_SET`; this package cannot check who made it.

## Public API

| Name | Module | Purpose |
|---|---|---|
| `ExtSettings`, `DEFAULT_SETTINGS`, `DECISIONS` | settings | the nine decisions and their stamps |
| `gate_use`, `gate_run`, `RunContext`, `declared_use`, `seed_register` | licence_gate | predictor use by mode, checked against the table and the register |
| `choose_release`, `gene_context` | context | constraint reading and haploinsufficiency archive by as-of date |
| `CspecSpecifications`, `detect_specification`, `params_with_spec` | cspec | banner for a gene-specific specification |
| `form_for`, `all_forms`, `submit`, `submit_many`, `find_conflicts`, `abstention_record` | forms | evidence forms, conflicts and abstention records |
| `VepSpliceScores`, `retrieve_splice_scores`, `lane_refusal` | scores | replayed splice scores into the 4b criteria layer |
| `read_g2p_snapshot`, `read_open_targets_rows`, `combine_from_reads` | g2p | dated source rows into the 4e combiner |
| `Transcription`, `confirm_tables`, `diff_transcriptions`, `draft_case_evidence`, `band_level` | svi | two-person tables and the level under D5 |
| `ExtWorkspace`, `AuditChainSink`, `resolve_policy`, `review_output`, `s04_items` | review | workspace on the audit chain, policy, hand-off to S04 |
| `build_sidecar`, `export_stub`, `export_all` | sidecar | shape-only sidecar and export stubs |
| `render`, `abstention`, `find_forbidden`, `ensure_tree_clean`, `emittable_strings` | wording | every sentence this package can show, and the lint on it |

## Integration shims and dependencies

| Shim or dependency | Stands in for | Note |
|---|---|---|
| replay transport with a recorded response | a live request | no network is opened; a live adapter needs the terms read and a host-list entry (see `docs/impl/IMP62/PATCH_NOTES.md`) |
| `genoarch_review.AuditChain` | `gov.audit_append` | itself a shim of the review package |
| `SL08_ACTION_OF` | an audit action list for evidence decisions | the mapping is this build's pick (UNVERIFIED) |
| `review.s04_items` | an adapter between the 4g rows and the entered-item screen | review finding VER12-013: adds the date and the reviewer reference, passes strength and not points, needs a public citation |
| `seed_register` | the production resource register | reads the two shipped seed files |
| `CSPEC_POLICY` | the registry's connector policy | the access path is a placeholder (UNVERIFIED) |

Dependencies on fixes that are not in this branch (listed in PATCH_NOTES.md): VER12-001 to VER12-003 (engine input handling), VER12-008, VER12-009,
VER12-012 and VER12-013 (adapters between packages). The tests do not depend on them.

## Spec conflicts met

* S04 predictor table against the resource register: ESM1b is class A in the table and B in the register; Pangolin is A in the table and C in the register. Both are shown in `notes` and the stricter class is applied (the SB4 specification lists the Pangolin difference as its conflict 2).
* SB4 section on 4b lanes: the licence mode (S04) and the operator profile (S06) are two enums; decision D2 asks whether to merge them. Both are built, the default keeps two.
* SB4 section on 4g audit: the sibling package names the actions `evidence.decide` and `evidence.withdraw`; the review layer's list has `decision.record`, `review.endorse` and `review.withdraw` and no `evidence.*` action. The crosswalk is a pick.

## UNVERIFIED

The CSpec registry's address, access path, field names and terms; the real G2P and Open Targets column names and terms; the VA-Spec, VRS, seqr and Scout formats and
licences; the ClinGen point tables behind PS2, PM6 and PM3; the SL08 action names for evidence decisions; the gnomAD release dates marked so in the code.

## What this does not do

* It gives no advice about any person and is not a result for any person's care.
* It opens no network connection, uses no key or account and runs no model.
* It does not read a real data file, a real registry or a real snapshot; every example is invented.
* It does not change a threshold when a gene-specific specification is found; it shows a banner.
* It does not compute a VRS identifier and does not claim conformance to any export format.
* It does not decide an owner decision: each default is a stand-in and is printed as such.
* It does not edit shared files; proposed changes to them are in `docs/impl/IMP62/PATCH_NOTES.md`.

## Tests and checks

    python -m pytest -q -p no:cacheprovider packages/genoarch_evidence_ext
    ruff check --line-length 160 --select E,F,W,I packages/genoarch_evidence_ext

The suite covers every task, one test per decision showing that another value changes the output, a scope-guard scan of every string the code can emit
and of every line of this file, an identifier and path scan, a no-network check, property tests with a fixed seed, and the golden file.
