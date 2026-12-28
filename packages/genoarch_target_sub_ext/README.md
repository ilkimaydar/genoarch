# genoarch_target_sub_ext

SYNTHETIC examples only. Research use only; not a treatment recommendation.

The leftovers of the Step 9 sub-steps (spec "SB9 - Target assessment sub-steps 9a-9d"): the tasks that `genoarch_target` (IMP39) did not build because the
spec flags them OWNER (a decision that only a person can make) or LICENCE (a terms reading that is still open). Each is built here on top of
`genoarch_target` by import (nothing is copied or edited) under the spec's default option, and every output block carries an `assumptions` list whose items read
`DEFAULT_ASSUMED` with the decision id. No person has answered any of those decisions; a default here is an assumption, not an approval. A value passed by a
caller reads `CALLER_CHOICE` instead. Every licence reading stays UNVERIFIED and is read from a fixture only. Rows that need a reviewer's signature stay
unsigned, and a `partner_share` view of them is refused. The output is research triage: it names no product, chooses nothing for a person and sets no quantity.

## Tasks of the pool (14)

| Task | Status | Module | What is here | Flag and decision (default) |
| --- | --- | --- | --- | --- |
| SB9-01 | PARTIAL | `contract` | extended copies of the S09 input and output schemas, closed action list, catalogue of the 24 texts | OWNER S09-contract (adopt); the S09 schema files themselves are not edited: proposed diff |
| SB9-02 | BUILT | `f2b_hook` | text register with digests, blocked keys, nucleotide-run and number-unit scans, mutation run, refusal event, five-in-seven-days review | OWNER OD-013 (no review recorded); the guard is a stand-in, F2b is not built |
| SB9-03 | BUILT | `licence_gate` | fail-closed gate over `resources[]`, stricter of two readings, persistence plan, gene-only egress guard | LICENCE and OWNER OD-018, OD-031, OD-002 (a) |
| SB9-07 | BUILT_IN_R12 | (IMP39) | sensitivity reader on 4c; used by `golden_hook`, not rebuilt | LICENCE L02A-11 |
| SB9-08 | BUILT_IN_R12 | (IMP39) | warning rules and label-source masking; not rebuilt | OWNER SB9-D1 (no) |
| SB9-09 | BUILT | `mave` | MaveDB count panel through a replay transport, reviewed-dataset registry, `used` rule | LICENCE L02A-60; OWNER SB9-D4 (count and score) |
| SB9-10 | PARTIAL | `golden_hook` | golden-set hook with measures H1 to H3; no reviewed 20-gene set exists, so agreement reads `not_scored` | OWNER OD-055 |
| SB9-11 | BUILT | `reach_seeds` | assumed seeds, seed check, reviewer pack, byte-stable Markdown pack | OWNER SB9-D2, OD-056 |
| SB9-12 | BUILT | `annotation` | coding length from a pinned annotation file, then the IMP39 reach engine and its two facts | LICENCE annotation columns (UNVERIFIED) |
| SB9-13 | PARTIAL | `signoff` | sign-off drill on a copy with `SYNTH-` references, second-person diff, share gate; the real sign-off is a person's | OWNER SB9-D2 (second person on) |
| SB9-14 | BUILT | `transcription` | own-words check by digests of 15-word runs, second-person diff, staleness, external view | OWNER SB9-D2, SB9-D5; LICENCE |
| SB9-16 | PARTIAL | `variant_mode` | variant-mode gate (off), release record, variant block, assessor session shim | OWNER OD-014 (a: class mode only) |
| SB9-17 | PARTIAL | `wording_pack` | pack of the 9c texts for the geneticist, routing check, machine pre-check; the read itself is a person's | OWNER OD-055 |
| SB9-18 | BUILT_IN_R12 | (IMP39) | gate on 4c; used by `golden_hook`, not rebuilt | OWNER SB3-D4, SB9-D3 (no override) |

## Decisions (all DEFAULT_ASSUMED, one object)

`settings.DecisionSettings` holds the 13 decisions; `DECISIONS` holds the meaning of each default. `assumptions(settings, *ids)` writes the labelled items. The
tests flip every value once and show that the output changes.

| Id | Field | Default | Other values | Effect of the default |
| --- | --- | --- | --- | --- |
| S09-contract | `s09_contract` | adopt | keep | schema copies carry the three input keys and two validity codes |
| OD-002 | `od_002` | a | persist | values derived from class D data are request-scoped |
| OD-013 | `od_013_review_recorded` | False | True | wording state `unreviewed` |
| OD-014 | `od_014` | a | b | class mode only; variant mode refused with one audit event |
| OD-018 | `od_018` | a | b | gnomAD values are class C |
| OD-031 | `od_031` | a | c | a source with unread terms is class D |
| OD-055 | `od_055_review_recorded` | False | True | wording pack `unreviewed` |
| OD-056 | `od_056_review_recorded` | False | True | tables stay draft; partner_share refused |
| SB9-D1 | `sb9_d1_table_consumes` | False | True | label only here (the consuming task is in IMP39) |
| SB9-D2 | `sb9_d2_second_person` | True | False | a second person diffs the table and the transcription |
| SB9-D3 | `sb9_d3_hold_override` | False | True | label only here |
| SB9-D4 | `sb9_d4_mave_depth` | count_and_score | count_only | per-dataset counts kept or dropped |
| SB9-D5 | `sb9_d5_external_view` | category_and_ids | own_words | external views hold ids, not text |

## Public API

| Name | Use |
| --- | --- |
| `DEFAULT_SETTINGS`, `DecisionSettings`, `assumptions` | the decisions and their labels |
| `text_catalogue`, `check_catalogue`, `extend_input_schema`, `extend_output_schema` | SB9-01 |
| `TextRegister`, `hook_report`, `apply_lint_refusal`, `STAND_IN` | SB9-02 |
| `gate_resources`, `load_readings`, `persistence_plan`, `EgressGuard` | SB9-03 |
| `MaveDbCount`, `mave_panel_ext`, `synthetic_transport` | SB9-09 |
| `load_golden_set`, `run_hook` | SB9-10 |
| `seed_table`, `build_reviewer_pack`, `render_pack_markdown` | SB9-11 |
| `parse_mane_tsv`, `lookup_cds`, `reach_with_annotation` | SB9-12 |
| `run_drill`, `effective_table`, `share_gate` | SB9-13 |
| `transcription_report`, `external_view` | SB9-14 |
| `variant_mode_gate`, `AssessorSession` | SB9-16 |
| `build_wording_pack`, `check_pack` | SB9-17 |

## Worked example

Input `examples/worked_example.synthetic.json` (first line of every example text file, and the field `synthetic_notice` of every JSON file, read
`SYNTHETIC, not a real person`). It runs every task once over invented genes, tissues, criteria and a model annotation file. Nothing reads a clock, the network or
the environment.

```
cd packages/genoarch_target_sub_ext
PYTHONPATH=../genoarch_target:../genoarch_schema:../genoarch_prov:../genoarch_resources:../genoarch_connectors:. \
  python -m genoarch_target_sub_ext examples/worked_example.synthetic.json --out report.json
```

The printed summary is `examples/golden_stdout.txt` and the full report is `examples/golden_output.json` (both byte-stable; a test compares them).

```
contract       24 texts catalogued, 0 problems, 9 closed actions
f2b hook       25 texts registered, planted 25 of 25 caught, seeded 11 of 11, wording unreviewed, lint refusal removed 1
licence gate   blocked (2 ok, 2 declared looser, 1 no reading); egress 2 of 7 allowed
mave           SYNTH:GENE_D datasets 2 used False; SYNTH:GENE_E datasets 1 used True
golden hook    6 rows, agreement not_scored, H1 share 1.0, holds 2 of 7
reach          lookup found 5400 nt, flags S09B-CDS_EXCEEDS_CAPACITY,S09B-RULE_UNREVIEWED,S09B-NO_RULE; drill reachable draft 0 copy 2 effective 0
share gate     internal allowed, partner_share refused, partner_share refused
transcription  8 criteria, own-words findings first none second SYN-SC1, diff 1, status prefill_only
variant mode   default gate -> class (1 event); drill release -> class; drill merge drill_only True; share refused
wording pack   15 items, routing 4 of 4, 0 problems, state unreviewed
```

How to read it, line by line:

1. contract: the extended schema copies and the 24 texts pass the catalogue check.
2. f2b hook: a forbidden phrase planted into each of the 25 registered texts is caught every time; one planted sentence in a criteria text is removed with `S09C-REFUSE-LINT`.
3. licence gate: the gate is `blocked` because two resources declare a looser class than the stricter reading allows and one has no reading; only two of seven would-be requests leave (gene and disease ids to an allowed host, 0.5 s apart).
4. mave: counts come from replay fixtures; `used` is true only for the one dataset with recorded score meaning and a CC0 reading.
5. golden hook: six synthetic rows, none read by a person, so agreement is `not_scored`; the H1 share is arithmetic over a model snapshot and says nothing about real genes.
6. reach: the looked-up coding length (5,400 nt) exceeds the entered capacity (4,700 nt), so the fit fact is false and no cell is reachable. The draft table caps every cell at `conditional`. In the drill, a copy signed with a `SYNTH-` reference makes two cells reachable, and the effective table drops back to draft (0).
7. share gate: `internal` is allowed and labelled draft; both `partner_share` views are refused, the second because a drill signature does not count.
8. transcription: only digests of 15-word runs are compared; one criterion of the second transcription shares a run with the model source; the diff holds one structural difference; the status stays `prefill_only`.
9. variant mode: the default refuses variant mode, runs class mode and writes one audit event with no free text; a drill release record does not open it; a drill assessor record leaves the block `drill_only`.
10. wording pack: 15 texts with an empty read record each; the person-question router catches 4 of 4 and intercepts none of the 2 disease questions.

## Integration shims

| Shim | Stands in for |
| --- | --- |
| `f2b_hook.StandInGuard` (interface `OutputGuard`) | F2b, the production output check (not built); inject it later without a change here |
| `annotation` file format (`COLUMNS`) | the pinned MANE Select annotation of SF5; the real column names are UNVERIFIED |
| `variant_mode.AssessorSession` | the SL08 session; an adapter is a proposed diff |
| `mave` replay transport and reserved host name | the MaveDB service; endpoint, limits and response shape are UNVERIFIED |
| `licence_gate` readings (fixtures) | the platform register and the terms pages; no terms page was read |
| `settings` | the owner's answers to the 13 decisions (none given) |

## What this does not do

- It does not sign, approve, review or accept terms for anyone. A signature, a review, a counsel reference or an assessor record is a field that a person fills in; the package cannot check who filled it, and a `SYNTH-` reference never counts.
- It does not run any service, download anything, open a connection or read a licence page; the tests refuse network access.
- It does not run the N=1 calculator, choose a variant, rank people or advise anyone.
- It does not store text of the published criteria: the own-words check keeps digests only, and the external view shows ids.
- It makes no accuracy claim: the numbers of the example are invented and say nothing about real genes.

## UNVERIFIED

Live Open Targets and MaveDB endpoints, limits and field names; the column names of the MANE annotation; the licence class of that annotation (SB9 section 3 and register row L02A-53 disagree; the stricter applies); every licence reading in the fixtures; the input names `oligo_mode`, `cds_length_nt` and `exon_context` (UNVERIFIED in SB9 section 2); whether the stand-in guard equals F2b; the role names `expert_reviewer`, `geneticist` and `second_person` (taken from the wording of SB9 section 10, not from a schema).

## Tests

`python -m pytest -q -p no:cacheprovider packages/genoarch_target_sub_ext` from the repository root. No network, no environment variable. `tests/test_scope_guard.py` scans every string that the code can emit, the reports under each decision value, the examples and this file for forbidden wording, and every package file for workspace paths and identifier-like strings.
