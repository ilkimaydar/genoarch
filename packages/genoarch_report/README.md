# genoarch_report

The research findings report (stage S17) and the method and validation cards (SX1 task 17e) of the Undiagnosed Disease Platform, as a small offline Python package.

**Research use only. Not for clinical use.** The report states no diagnosis, no treatment, dose or recommendation, and no end-to-end error guarantee. Every
example in this folder is synthetic and says so. Where something could not be verified it is marked UNVERIFIED rather than guessed.

## What it does

* Takes one run's stage records (S01 to S08), the pin table, coverage rows, investigator sign-offs and nomenclature validator records, and **assembles one report**
  or **refuses** with a code (`S17-REFUSE-*`) and a reason. Nothing is half-built.
* Composes the status by a monotone rule (`monotone_downgrade_v1`): the S05 answer gate sets the ceiling, S06 or S07 evidence against the top hypothesis can lower it,
  nothing raises it, no number is added, no guarantee is claimed.
* Lists every abstention, denial, step not run and limit. Two independent passes (one that knows each stage's layout, one that knows none) must agree.
* **Traces every claim to evidence.** Each number is a `Measured` value (value, unit, evidence ids, label). A claim register (`trace.claims`) cites evidence ids; every
  evidence id resolves to a provenance record or the build fails. The register is recomputed on verification.
* Records an investigator's decision (17a) and never makes one: live, stale (the evidence changed after the review), superseded, withdrawn or needing a second reviewer.
* Renders the same report as canonical **JSON**, **Markdown** and a self-contained **HTML** page (every dynamic string escaped, no script, no remote resource, a
  hash-pinned content security policy). The research-use-only notice opens and closes each one.
* Builds the 17e **method cards** with the leakage-honest figure rules, in three surfaces that carry the same block and hash, and the coverage gate.
* Uses **versioned templates**; the report names the template set it was built with (`methods.template_set`) and a stored report is checked against that set.

## Quick start

No install is needed in this repository; the sibling packages are found by the test setup. From the repository root with the package folders on `PYTHONPATH`:

```python
import json
from pathlib import Path

import genoarch_report
from genoarch_report import build_report, render_markdown, verify_report

root = Path(genoarch_report.__file__).resolve().parent.parent / "examples"
raw = json.loads((root / "s17_input.synthetic.json").read_text(encoding="utf-8"))
report = build_report(raw)
summary = report.investigator_review_summary
print("status:", report.verdict.status, "(answer withheld)" if report.verdict.answer_withheld else "")
print("downgraded by:", report.verdict.downgraded_by.stage, report.verdict.downgraded_by.label)
print("ledger entries:", len(report.abstention_ledger), "of which from this report:", sum(1 for e in report.abstention_ledger if e.stage == "S17"))
print("reviews: live", summary.n_reviewed, "stale", summary.n_stale, "not reviewed", summary.n_not_reviewed)
print("claims:", len(report.trace.claims), "evidence records:", len(report.trace.evidence_index))
print("verifies against its input:", verify_report(report.model_dump(mode="json"), raw) == [])
print("rebuild is identical:", build_report(raw).header.content_sha256 == report.header.content_sha256)
print(render_markdown(report).splitlines()[0])
```

```text
status: candidate (answer withheld)
downgraded by: S07 contradicted
ledger entries: 17 of which from this report: 12
reviews: live 1 stale 1 not reviewed 1
claims: 23 evidence records: 14
verifies against its input: True
rebuild is identical: True
> **RESEARCH USE ONLY — NOT FOR CLINICAL USE**
```

The status is `candidate`, not `answered`: S05 answered, but S07 reports `contradicted` for the top hypothesis, and the rule only lowers.

## Command line

`python -m genoarch_report <command>` (exit 0 done, 1 a check found a difference or a stored report failed, 2 the input was refused or the usage was wrong).

| Command | What it does |
| --- | --- |
| `build` | assemble a report from an input file (or `-` for standard input) and print it as `json`, `md` or `html`; `--cards` adds the 17e cards |
| `check` | verify a stored report against the input it was built from (structure, traceability, ledger, wording, a fresh rebuild) |
| `cards` | build the 17e cards of a card-inputs file and print them with their three surfaces and the coverage gate |
| `schema` | write or `--check` the JSON Schema files |
| `examples` | write or `--check` the generated example files |

## Public API

| Name | Use |
| --- | --- |
| `build_report(raw, **options)` | input dictionary to a typed `Report`, or raises `ReportRefused` |
| `assemble_or_refuse(raw, ...)` | the same, returning `(report, [])` or `(None, refusals)`; options: `provenance_log`, `template_version`, `card_refs`, `card_gaps` |
| `verify_report(report, raw, provenance_log=None)` | refusals for a stored report; empty when it passes every check and equals a fresh assembly |
| `content_hash(report)` | the hash of the report content (assembly time and the hash field left out) |
| `render_json`, `render_markdown`, `render_html`, `render(report, fmt, cards, note)` | deterministic renderings; `note` is a synthetic label printed on each |
| `build_sections(report, cards)` | the eight sections both document renderers use |
| `build_card`, `build_cards`, `coverage_gate`, `cards_bundle` | 17e cards and the coverage gate |
| `surface_step_view`, `surface_report_appendix`, `surface_methods_text`, `extract_block`, `verify_surface` | the three card surfaces and the check that they agree |
| `card_refs`, `card_gaps`, `built_cards` | what to pass to the assembler and the renderers for the cards |
| `leakage_summary_from_qa(record, unit)` | read a card's leakage summary from a `genoarch_qa.LeakageRecord` |
| `replay(cases, solved=None)`, `replay_case(case_id, raw, solved_gene=None)` | assemble each case twice and count: built, refused, one hash (metric 6), status never above S05's ceiling (metric 7), verified; with a solved gene, the answered reports whose top gene is or is not that gene. Counts only: no interval, no threshold, no solved cases are shipped |
| `report_schema()`, `input_schema()` | the JSON Schema documents, generated from the typed models |
| `get_template_set(version)`, `template_digest(version)` | the released wording |
| `scan_text(text)` | the report's wording lint |
| `Report`, `S17Input`, `Refusal`, `ReportRefused`, `REFUSAL_CODES`, `SECTION_ORDER`, `RUO_NOTICE` | the contract and its constants |

## The report contract and its JSON Schema

The typed models live in **one module**, `genoarch_report/model.py`. The JSON Schema files are generated from it by `genoarch_report/schema.py` and kept in
`examples/`:

* `examples/report.schema.json` is the schema of the report (for the display page and any other reader);
* `examples/input.schema.json` is the schema of the assembler input.

A test regenerates both and compares them with the files, so the schema cannot drift from the models. Regenerate with `python -m genoarch_report schema --write`.
The schema records the pydantic version that wrote it (`x-generator`); the byte comparison runs only with that version and is skipped, with a reason, otherwise.

The report is the S17 section 2 contract (field names and vocabularies of the reference `s17_contract.py`) with these **additions, all of them UNVERIFIED picks of this
package** and not in the specification:

| Addition | Why |
| --- | --- |
| `trace.claims`, `trace.evidence_index` | the claim-to-evidence register that task 7 asks for; part of the content hash |
| `methods.template_set`, `methods.method_cards`, `methods.validators` (typed), `coverage.genes[].statement` | which wording built the report; which 17e cards it names; the nomenclature validators (named in S17 section 4.5); the negative sentence that goes with a gene's coverage state |
| top-level keys that start with an underscore | notes, such as `_label` on a synthetic example; ignored by `verify_report`, not part of the content hash |

The eight section titles are fixed (`SECTION_ORDER`); no heading called a result, an interpretation or a conclusion can exist.

## Refusal codes

`S17-REFUSE-` plus: `INPUT`, `ASOF`, `RUO`, `FORBIDDEN`, `LEDGER`, `PROVENANCE`, `LABEL`, `LICENCE`, `HYPOTHESES`, `SIGNOFF`, `STALE`, `NEGATIVE`, `HGVS`, `VERDICT`
(S17 section 5), and two of this package's own, `TEMPLATE` (the template set named is not the released one) and `HASH` (the content hash does not match, or a stored
report is not what its input produces). The names `TEMPLATE` and `HASH` are my picks. A refusal names the field and never repeats the value.

Three input rules were added in the R14 hardening wave (IMP93): a gate that says answered while its own confidence is below its own threshold is refused as
`INPUT` (S05 section 5); a key of the closed forbidden list anywhere inside an S04 to S08 payload is refused as `FORBIDDEN`, one refusal per stage and word, because
the payload views drop keys they do not use; and when the gate was withheld for `calibration_void` the top posterior is labelled `uncalibrated` even where the stage's
risk ledger still names a guarantee.

## Worked example

The files in `examples/` are all synthetic (invented genes `GENE_A` to `GENE_C`, placeholder coordinates, invented numbers and reviewers; the input says so in `_label`).

| File | What it is |
| --- | --- |
| `s17_input.synthetic.json` | the input: eight stage records, two pins, one coverage row, two sign-offs, four validator records (copy of the S17 specification's example) |
| `card_inputs.synthetic.json` | the 17e input: three invented stages (copy of the SX1 example) |
| `s17_report.synthetic.json`, `.md`, `.html` | the golden outputs, built with the cards from the two inputs above |
| `method_cards.synthetic.json` | the golden 17e bundle: two cards with their three surfaces, one stage without a card, the coverage gate (`HOLD`) |
| `report.schema.json`, `input.schema.json` | the JSON Schema files |

Walk-through:

1. `python -m genoarch_report build examples/s17_input.synthetic.json --format md --cards examples/card_inputs.synthetic.json` prints the Markdown golden.
2. In the output, **Run status** says `candidate` and why; **Abstentions and limits** lists 18 entries (5 from the stages, 13 this report adds: stale review, unvalidated
   nomenclature, no review, coverage unknown or with gaps for three genes, four modalities not assessed, the stage without a card, the withheld answer, S08 reading S05
   only). Without `--cards` the ledger has 17 entries, as in the quick start.
3. **Coverage and what was not tested** states what could not be seen. **Candidate variants** prints a nomenclature string only where a valid validator record exists for
   exactly that string. **Investigator review** shows a decision only for the one live review.
4. **Data and model versions** carries the two 17e cards; **Provenance** lists the 23 claims and the 14 evidence records with the content hash.
5. `python -m genoarch_report check examples/s17_report.synthetic.json --input examples/s17_input.synthetic.json` verifies the stored report, including a fresh rebuild.
6. Edit one number in the JSON and run `check` again: it refuses with `S17-REFUSE-HASH` (and the specific code if the change breaks a rule).

Regenerate the golden files with `python -m genoarch_report examples --write` (a test fails if they drift from the code).

## Composition

Imported, never copied: `genoarch_schema` (canonical JSON and hashing), `genoarch_prov` (hash-chain verification for the optional chain-backed evidence index),
`genoarch_interop` (canonical variant keys and the five abstention shapes), `genoarch_qa` (the leakage record behind a card's figures) and `genoarch_dossier.constants`
(the research-use-only notice and the fixed statements, byte-exact and shared with S15; this package is not in the stage list of the brief and is imported for that
single source).

Not imported, and why: `genoarch_dag` (this package builds no run graph), `genoarch_resources` (pins arrive in the input with their licence class letters),
`genoarch_connectors` (no network), `genoarch_phenotyping` (the report keeps no phenotype narrative), `genoarch_gov` and `genoarch_privacy` (the report holds no free-text
clinical narrative and no consent record; a privacy scan needs a reference corpus that does not exist yet), `genoarch_models` (no model call).

## Integration shims

Packages for stages S04 to S08 now exist under `packages/` (`genoarch_evidence`, `genoarch_reconcile`, `genoarch_mechanism`, `genoarch_omics` and `genoarch_routing`), but this package imports none of them, and their section 2 was not re-read for this package, so the payload views are local models named after the stage and marked
`integration shim`. They read only the fields S17 uses and ignore the rest, in the shapes of the S17 synthetic example (UNVERIFIED against the real stages):

| Shim | In | Reads |
| --- | --- | --- |
| `S04Payload`, `S04Variant` | `model.py` | variant id, gene, call tier and status, points, evidence codes, nomenclature |
| `S05Payload`, `S05Hypothesis`, `S05Gate` | `model.py` | ranked hypotheses, answer gate, next evidence, carry-forward list |
| `S06Payload`, `S06Verdict` | `model.py` | verdict per gene and nested abstentions |
| `S07Payload`, `S07Candidate` | `model.py` | candidate label per rank, lanes, abstentions |
| `S08Payload` | `model.py` | routing status, cascade status, abstention |
| wording lint (`lint.py`) | `lint.py` | the S17 reference lint (a negator within 60 characters before a phrase); SX1 F2b specifies a three-token window instead, and F2b is another package's task |
| `Envelope` | `model.py` | local envelope; not `genoarch_schema.StageResult` (the S17 envelope has `output_hash`, `prov_events` and a risk ledger) |

## What this does not do

* It does not diagnose and does not classify a variant clinically. It makes no recommendation of a test or a treatment and gives no dose. It designs no compound. A points tier is labelled as computed by the platform.
* It does not compose an error guarantee across stages, and it never raises a status.
* It does not create, infer or default an investigator decision; no sign-off means no review.
* It does not print a transcript, `c.` or `p.` string without a valid validator record for that exact string.
* It does not call a network, a language model, a clock or a random source; the assembly time is the input's.
* It does not build the release package (17d), the methods-text renderer (17c) or the reporting-standards checklists in full (see the task table in the package report).
* It does not ship real data; the examples are synthetic.

## Tests and lint

`python -m pytest -q -p no:cacheprovider packages/genoarch_report` from the repository root. The suite needs no network, browser, GPU or environment variable and runs in
well under a minute. `ruff check` (rules E, F, W, I; line length 160, target py310) passes at ruff 0.4.0 and at 0.17.8. Python 3.10 syntax only.
