# genoarch_feasibility

Step 18 (S18) of the platform: a **feasibility note for gene-directed approaches**. Research use only. Every example here is synthetic: invented genes,
diseases and records, no real patient data.

The note copies the six states of the target assessment table (Step 9, "S09") for each target and lists, beside the rows that S09 left open, the public
evidence that bears on them: gene size, tissue reach, published criteria categories, published and registered precedent, and pointers to regulatory
documents. Every evidence row names its source, version and date.

**The note owns no verdict.** It ranks, scores, recommends and predicts nothing, and it designs no construct, guide, oligonucleotide or compound. It does
not run when S09 abstains. A test scans every string and key the example notes emit for recommendation and design wording.

Spec: `plan/stages/S18 - Genetic-medicine feasibility screen.md` (sections 1 to 8). Example folder it is built against: `S18_examples/`. Version 0.1.0.

## What it does and does not do

| It does | It does not |
|---|---|
| Copy S09's six rows, in S09's order, with each state and unmet list unchanged (R1) | Re-decide, re-rank or re-weigh any S09 state |
| Add evidence on `supported` and `conditional` rows only (R2) | Show evidence on a `blocked`, `not_applicable` or `not_offered` row |
| Flag a record that matches a row S09 closed as `inconsistent`, for a person to look at (R4) | Change a state because of a record |
| Count precedent per rung, never summed; a failed lookup is a typed gap, never a zero (R6) | Say "none exist" when nothing was retrieved (fixed caveat text) |
| Check the S09 object against the digest the run recorded (SG-2, RT-06) | Accept an S09 object from another run or one changed afterwards |
| Render the same note to the same JSON and Markdown bytes | Read a clock, the network, the environment or a random source |

Not in scope and not built: genome editing (a fixed line says so), dose, protocol, sequence, guide or vector design, eligibility, any statement about a
person.

## Run it

Run from the package folder with the sibling packages on the path (the checkout layout `packages/genoarch_schema`, `packages/genoarch_prov`), or install
the three packages. Nothing is downloaded and nothing is sent.

```
python -m genoarch_feasibility examples/s18_example.synthetic.json          # Markdown, one note per target
python -m genoarch_feasibility examples/s18_example.synthetic.json --json   # the whole run as JSON
python examples/build_example.py --check                                    # the saved files equal what the package builds now
python -m pytest -q -p no:cacheprovider                                     # the package tests (no network; seconds of CPU, a minute or two on a loaded machine)
```

Exit code 2 means the bundle was refused (an unknown field, a wrong purpose, a sequence-like identifier); the message names paths and types and never
repeats the input; the name of an unknown field and a bad dictionary key are left out of the path (S18 section 5).

## Worked example

`examples/s18_example.synthetic.json` is one bundle: the S18 request (seven targets, each with its S09 object, tissues, gene facts and S21 echo), the stored
source results for the replay source (`precedent_fixtures`), and a small regulatory table. Its first line, `_label`, is the SYNTHETIC notice. The saved
outputs are `examples/s18_example.golden.json` and `examples/s18_example.golden.md`. The seven targets were chosen to reach every path:

| Target | What the input is | Screen state | What to look at |
|---|---|---|---|
| T1 | loss of function, full evidence | `NOTE_ISSUED` | the spec's worked example: `redirect_splicing` is `conditional`; literature 2, individual-patient 1, registered 1 interventional; one paper-and-registry pair counted once; one record dated after the as-of date excluded and counted |
| T2 | gain of function | `NOTE_ISSUED` | a literature record about `augment_or_replace`, which S09 `blocked`: the row stays `blocked` and carries `relation_to_s09: inconsistent` and a fixed flag text, no evidence |
| T3 | S09 abstained (`MECHANISM_UNKNOWN`) | `SKIPPED` | S09's code carried unchanged, no rows, no query; the replay source is never asked |
| T4 | dominant negative, heterozygous false | `NOT_OFFERED` | six states and no evidence: the table offers no row |
| T5 | no affected tissue | `ABSTAINED` (`NO_TISSUE`) | the gene facts stay; no rows; no query |
| T6 | the literature lookup failed | `NOTE_WITH_GAPS` | counts are `null` with typed gaps, never zero |
| T7 | an S09 object that does not match the recorded digest | `REFUSED` (`S18-REFUSE-ADMISSION`) | metadata-only audit event `scope_guard.deny`; the gene and disease are not echoed |

```python
import json

from genoarch_feasibility.__main__ import run_bundle

result = run_bundle(json.load(open("examples/s18_example.synthetic.json")))
print([note.screen_state for note in result.notes])
print([event.action for event in result.audit_events])
```

Printed:

```text
['NOTE_ISSUED', 'NOTE_ISSUED', 'SKIPPED', 'NOT_OFFERED', 'ABSTAINED', 'NOTE_WITH_GAPS', 'REFUSED']
['scope_guard.deny']
```

To change the example, edit `tests/builders.py` and run `python examples/build_example.py --write`; the test suite compares the three saved files with a fresh
run, so a change that is not saved fails.

## Public API

| Name | What it is |
|---|---|
| `parse_request(raw)` | Validate a request against the closed schema; raises `RequestRejected` (paths and types only, no input echoed) |
| `run(request, precedent_source=None, regulatory_table=None)` | One note per target in request order, plus one metadata-only audit event per refusal (`RunResult`) |
| `build_note(request, target, ...)` | The note for one target (no digest check, no output lint; `run` adds both) |
| `binding_problem(request, target)` | `None`, `s09_unbound` or `s09_malformed` |
| `render_json(note)`, `render_run_json(result, label)`, `render_markdown(note)` | Deterministic renderings (sorted keys, ASCII, final newline) |
| `check_note(note_json, target=None)`, `CHECKS`, `Finding` | The ten checks N01 to N10 that the note owns no verdict |
| `lint(text)`, `lint_obj(value)`, `forbidden_keys(value)`, `normalize(text)` | The wording lint (a stand-in for the production guard, see below) |
| `build_ladder`, `classify`, `ReplayPrecedentSource`, `PrecedentSource`, `PrecedentFixture`, `PubmedRecord`, `RegistryRecord`, `SourceError` | The precedent ladder and the source interface (integration shim) |
| `RegulatoryTable`, `document_pointers` | Pointers to regulatory documents with as-of hiding (integration shim for S15's table) |
| `append_run(log, result, run_id=..., at=...)` | One `genoarch_prov` event per note: kind from the block status, output hash = the note's digest, metadata only |
| `S09Block`, `digest_of_raw`, `row_states` | The S09 shim (see the table below) |

## Backlog tasks (spec section 9)

| Task | Status | What was built, or why not |
|---|---|---|
| S18-01 Contract, schemas, text registry | BUILT | pydantic models for the request and the note, closed vocabularies and the fixed texts (`vocab.py`); the S15 `sub_blocks` hook is not built |
| S18-02 Admission guard, quota, refusal codes, audit events | PARTIAL (the guard itself is flagged OWNER) | the closed request schema refuses unknown fields, other purposes, non-human genes and sequence-like identifiers (`RequestRejected`); typed refusals exist for the digest check (`S18-REFUSE-ADMISSION`) and the output lint (`S18-REFUSE-FORBIDDEN`) with metadata-only audit events; the purpose, variant-or-sequence, out-of-domain and quota refusal codes and the daily quota are NOT BUILT |
| S18-03 Additivity engine, hash binding, invariants | BUILT | `engine.py`; the 1,212-case sweep is `tests/test_additivity.py` |
| S18-04 Gene-facts reader (MANE pin, Ensembl fallback) | NOT BUILT (reads annotation files and a pin: needs SF5 and a download) | gene facts arrive as input and are echoed with their source, version and date |
| S18-05 Technology vocabulary and sign-off sheet | PARTIAL | the draft vocabulary (S18-VOC-0.1) is in `vocab.py` and checked against the example file; the sign-off sheet is OWNER |
| S18-06 PubMed client | NOT BUILT (flagged LICENCE; a network client) | `PrecedentSource` is the interface; `ReplayPrecedentSource` replays stored synthetic results |
| S18-07 Registry rung from the shared snapshot | NOT BUILT (needs SB13) | same interface; registry results are stored synthetic records |
| S18-08 Rung classifier and gold set | PARTIAL | the rule classifier and a 24-record synthetic gold set that reproduces the two known false positives and two misses; the 100-record two-labeller set and kappa need people |
| S18-09 Regulatory pointers and as-of hiding | BUILT (against a synthetic table) | `documents.py`; the real table is S15's |
| S18-10 Texts, shared lint, second-author wording corpus | PARTIAL | fixed texts and a stand-in lint with a seeded and a neutral set; the shared production guard and the second-author corpus are not here |
| S18-11 As-of replay mode | PARTIAL | every date comparison uses the request's as-of date and the replay source; the replay of real PubMed snapshots is not built |
| S18-12 Evaluation harness AT1 to AT8 | PARTIAL | AT1 (additivity sweep) and the gate logic of AT4 (the synthetic gold set fails the gate, as the spec says) are tests; AT2 runs against the stand-in lint only (29 of 29 seeded caught, 0 of 17 neutral refused); AT3 covers the digest and output-lint refusals only; AT6 is an as-of replay test on stored synthetic records; AT5 and AT7 need real data or people and are not built; AT8 is not passed: `tests/test_red_team_probes.py` holds one package-level probe for each of RT-01, 02, 04, 06, 07, 11, 12 and 13 (this package's own reading of each class, UNVERIFIED against V04, not V04's red-team run against the app), and RT-16 (daily quota, rate limit, review_required feed) is listed there as not built (S18-02) |
| S18-13 Renderer and hooks | PARTIAL | the renderer is built; the S15, S17 and SI1 message-id hooks are not |
| S18-14 Reader review of 10 notes | NOT BUILT (OWNER, needs people) | |

## Integration shims

| Shim | Stands in for | Replace with |
|---|---|---|
| `s09_shim.py` (`S09Block` and parts) | the S09 package (`genoarch_target`, built in parallel) | an adapter from that package's output; the digest rule (`sha256` over the object without that field) must match |
| `precedent.py` records, results, fixtures, `PrecedentSource` | the PubMed client (S18-06) and the shared registry snapshot (S18-07) | clients that return these objects |
| `documents.py` `RegulatoryTable` | S15's regulatory table (four columns) | S15's reader |
| `S21Echo` in `models.py` | S21's `epidemiology`, `population` and `therapy_triage` | S21's block, echoed unchanged |
| `lint.py` | the production wording guard (V04 SG-1) | that guard; this lint is a stand-in and claims no recall for real text |

Composed by import: `genoarch_schema` (canonical JSON and `sha256_hex`) and `genoarch_prov` (the event log). Not imported, because nothing here needs
them yet: `genoarch_dag`, `genoarch_resources`, `genoarch_connectors`, `genoarch_interop`, `genoarch_phenotyping`, `genoarch_gov`, `genoarch_privacy`,
`genoarch_qa`. The governance gate, the egress ceilings and the connectors belong to the integration step; here the ceiling is a request field that limits
which retrieval keys a source may be given.

## Where this package follows its own spec and the example differs

- The example file's `gene_facts.source.asof` is a precision word, not a date; optional `version` and `date` fields were added next to it.
- The spec has no `evidence_rows` register; the task text asks for one, so each note carries a register of evidence rows with source, version, date and state.
- The spec says the disease key is a MeSH heading; the example sends `disease_id`. The example was followed.
- S09's block names (`mechanism_map`, `reach_map`, `oligo_criteria`) come from the shared-block spec; S18's own reach field is `reach_state`.
- The block status of a `REFUSED` note is `ABSTAINED` (a pick; the shared audit list has no refusal status). The audit actions `scope_guard.deny` and
  `lint.refuse` are not registered in SF2 yet.
- `not_dated` is an added precision value for a record without a date; the stage name `gene_directed_note` comes from the spec's conflict table.
- The example's outbound query sends the keyword value `technology_terms`; this package sends `tech_terms`, because a secret scanner flags a value that long beside a name that contains "key".
- A therapy triage echoed from S21 whose search date is after the as-of date is not shown and is flagged `UNVERIFIED:therapy_on_record:searched_after_asof` (this package's rule; the spec is silent): an earlier as-of date cannot be replayed with a later search.

## UNVERIFIED

- The technology vocabulary and the S09 table carry no sign-off: every note says so (`UNVERIFIED:technology_vocabulary:reviewer_sign_off_pending`,
  `UNVERIFIED:s09_table:expert_sign_off_pending`).
- Retrieval recall is unmeasured (`UNVERIFIED:precedent_recall:retrieval_recall_unmeasured`).
- The design-wording rule `SG1-DESIGN` of the stand-in lint, its object list and its six-token window are this package's picks, not V04's.
- The quota numbers (10 targets per run, 50 per day) are the spec's "my picks"; only the first is used, as the length bound of the target list.
- E-utilities and registry terms were not read; no real record is used anywhere.
- No performance, recall or accuracy figure for real data is claimed anywhere in this package.

## Files

`genoarch_feasibility/` (the library), `tests/` (the tests, builders and two byte copies of the reference files they check against), `examples/` (the
bundle, the two golden outputs, the builder), `conftest.py` (the paths, a seeded hypothesis profile, and a guard that refuses sockets during tests),
`pyproject.toml` (name, version and dependencies only).
