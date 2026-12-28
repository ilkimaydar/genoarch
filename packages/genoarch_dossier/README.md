# genoarch_dossier

Research findings dossier generator for the Genoarch platform (the Step 17 renderer). **Research use only. Not for clinical use.**
It turns the results of pipeline steps S01 to S16 into one document in three forms: canonical JSON, Markdown, and a self-contained HTML page.
Everything in `examples/` and `tests/golden/` is **SYNTHETIC**: invented names, identifiers, numbers and dates. No real person or case is described anywhere in this package.

The package uses only the Python standard library (Python 3.10 or later). It makes no network call, reads no clock, uses no random source and no language model.
The same input always gives the same bytes.

```text
input.json --> validate (V01-V17) --> assemble --> PII guard, wording guard, numbers guard --> JSON | Markdown | HTML
                  (PII guard first)                                       (each output is scanned again)
```

## Quick start

From this folder (no installation needed; `python -m pip install .` also works):

```bash
python -m genoarch_dossier render examples/full_reported.input.json --format md --format html --out out
python -m genoarch_dossier check examples/abstained_ranking.input.json
```

The first command writes `out/dossier.md` and `out/dossier.html` and prints one `wrote ...` line per file.
`--format` can be repeated (`json`, `md`, `html`; the default is `html`). Nothing is written unless every guard passes for every format.

From Python, the worked example below runs as written (the test suite runs it and compares the printed lines with the block after it):

```python
import json
from pathlib import Path

from genoarch_dossier import build, render_markdown

data = json.loads(Path("examples/abstained_ranking.input.json").read_text(encoding="utf-8"))
dossier = build(data)
for section in dossier.sections:
    if section.status != "REPORTED":
        print(f"{section.title}: {section.status}")
print(dossier.hashes.input_sha256[:16])
print(render_markdown(dossier).splitlines()[0])
```

```text
Candidate genes and diseases: ABSTAINED
Investigator review: NOT_RUN
Mechanism and functional evidence: NOT_RUN
Targets, structure and existing compounds: NOT_RUN
Routing and translation: NOT_RUN
d3f35d0e410c9d81
> **RESEARCH USE ONLY — NOT FOR CLINICAL USE**
```

## What is in a dossier

Twelve sections, in this order. The first eight S17 titles keep S17's relative order; the four marked "extra" hold stage evidence that S17 leaves to its sources.

| Section | Steps shown | Required limits sentence from |
| --- | --- | --- |
| Run status | all steps, status only | S17 `research_report` |
| Abstentions and limits | every abstention, denial, step not run and stated limit | S17 `reading_abstain` |
| Coverage and what was not tested | S02 and the coverage rows | S17 `reading_negative` |
| Candidate genes and diseases (extra) | S01, S05 | own wording |
| Candidate variants | S03, S04, S16 | S17 `reading_positive` |
| Investigator review | recorded decisions | S17 `signoff_note` |
| Mechanism and functional evidence (extra) | S06, S07 | own wording |
| Targets, structure and existing compounds (extra) | S09 to S14, retrieval only | own wording |
| Routing and translation (extra) | S08, S15 | S17 `prepared_not_sent` |
| How to read this report | the S17 reading statements and the four state meanings | S17 `no_dx`, `no_e2e` |
| Data and model versions | model versions, guarantees, resource pins | own wording |
| Provenance | run id, case id, dates, input hash, content hash, generator | own wording |

Every section carries a `status`, its evidence rows (each with a source and an as-of date) and its limits text.
A step has one of four states, mapped from the A10 stage status:

| Dossier state | Upstream stage status |
| --- | --- |
| REPORTED | SUCCEEDED |
| ABSTAINED | ABSTAINED |
| DENIED | DENIED |
| NOT_RUN | PENDING, READY, RUNNING, SKIPPED, BLOCKED, FAILED, CANCELLING, CANCELLED |

A section shows the worst state of its steps (DENIED over ABSTAINED over NOT_RUN over REPORTED); each step's own state stays visible.
Frame sections without steps (Run status, Abstentions and limits, How to read this report, Data and model versions, Provenance) are REPORTED; Investigator review is REPORTED when a decision is recorded and NOT_RUN otherwise.
An abstention, denial or step not run is content: its reason is shown as the stage wrote it, with what would resolve it, and nothing is filled in for that step (no rows, no summary, no zero).
A step that finished may still carry nested abstentions (for example one gene without a verdict); those appear in the same ledger.

Hashes: `input_sha256` is the sha256 of the canonical form (sorted keys, no spaces) of the parsed input; `content_sha256` covers the dossier with that one field blanked.
Both are printed in the footer and in the Provenance section of every output.

## Input

Schema `genoarch.dossier.input/1`, one JSON file: `schema`, `synthetic` and (when true) `synthetic_label`, `built_from`, `run` (case id, run id, knowledge as-of date, assembly date), `pins`, one `steps` record for each of S01 to S16, optional `coverage` rows and `reviews`.
The assembly date is an input, never a clock reading. Dates are `YYYY-MM-DD`. Every number a stage quotes inside its text must also be a numeric field (for example in a gap's `statistic`), so the numbers guard can check it.

Validation refuses the input with an `INPUT` error that names a rule and a JSON pointer (never the value). Each rule has a negative test.

| Rule | Refuses |
| --- | --- |
| V01 | wrong schema id or a value of the wrong JSON type |
| V02 | an unknown field, or a repeated field name |
| V03 | a missing required field |
| V04 | a stage with no result record or more than one; a `blocked_by` that names an unknown stage or the step itself |
| V05 | a status that disagrees with its gaps (abstained without an abstention gap, denied without a denial gap, not run without a not-run gap, a denial on a reported step) |
| V06 | a date that is not a real `YYYY-MM-DD` date |
| V07 | a number that is not finite, or a boolean used as a number |
| V08 | dates out of order: a row or pin dated after the knowledge as-of date, as-of after assembly, a pin retrieved after assembly |
| V09 | duplicate pin ids, or a row or step that cites a pin that is not in the table |
| V10 | a calibrated label on a step whose guarantee is not stratum, marginal, class_conditional or gate |
| V11 | empty, over-long or control-character text, or an identifier with characters outside letters, digits and `_ . : + / -` |
| V12 | a row that cites a pin of licence class D or U (those may be listed in the pin table only) |
| V13 | evidence rows or a summary on a step that is not REPORTED |
| V14 | a synthetic input without a label |
| V15 | coverage rows when S02 is not REPORTED, or one gene in two rows |
| V16 | a variant reviewed twice, or a decision dated after assembly |
| V17 | a value outside its vocabulary (status, basis, licence class, gap kind, version kind, coverage state, review state, decision, reason code) |

## The three guards

All three run on every build. A failure stops the build and names the place; nothing is rendered.

**PII guard** (`PII`, exit 4). Refuses emails, phone numbers, dates of birth (with a context word such as "date of birth" or "born"), government identifiers (US social security style, UK national insurance style, passport, NHS and similar numbers with a context word, 10 or more digit runs) and record numbers, and field names such as `email`, `dob`, `ssn`, `mrn`, `patient_name`. It runs on the raw input (keys and strings), on the dossier, and on each rendered output. It names the place and the class and never repeats the value. ISO dates, hashes, ontology ids, variant keys and version labels are not flagged. It cannot find personal names, street addresses or clinical narrative.

**Wording guard** (`WORDING`, exit 5). Reads a rules table, `genoarch_dossier/data/wording_rules.json`: forbidden claim patterns by family, a negator list, the set-aside phrases, and one required limits sentence per section. Text is normalised first (decomposed, marks and invisible characters removed, case folded, look-alike letters, dashes and quotes folded), so a zero-width character or a look-alike letter does not hide a claim.
A rule marked negatable is set aside only when a negator (no, not, never, without, nothing, ...) stands within three tokens before the match with no clause break between them, or the match sits in a "does not show that ..." clause. Dosing, eligibility, compound design and negative-finding rules are never set aside. Trial-design words (dose escalation, dose-limiting, dose-response) and the gene-level phrase "dosage sensitivity" are set aside for the dosing rule.
Only a text equal to a fixed text of this package (the notice, the S17 statements, this package's own sentences) is exempt, by exact equality. A section that lacks its required limits sentence also fails, and so does a changed section registry or a section titled Results, Interpretation or Conclusion.

| Family | Rule ids |
| --- | --- |
| diagnosis_claim | dx_asserted, diagnosis_word, causal_claim, pathogenic_asserted |
| treatment_recommendation | treatment_directive, recommendation, prescribe_word, treatment_word |
| dosing | dosing |
| efficacy_claim | efficacy_claim |
| eligibility_claim | eligibility_claim |
| urgency | urgency |
| exclusion_claim | exclusion_claim |
| negative_claim | negative_claim, negative_label |
| clinical_voice | healthy_claim, clinical_voice, patient_voice |
| superlative | superlative_option |
| compound_design | compound_design |
| prognosis | prognosis_claim |

Each rule carries its own positive and negative examples in the data file; the tests run every one.

**Numbers guard** (`NUMBERS`, exit 6). Every number written in prose (numerals with sign, decimals, commas or a percent sign, number words from two upward, ISO dates) must be a numeric field of the input, compared by decimal value. A percentage is a number as written (80% needs an 80 in the input, not 0.8). Identifier-like tokens (GRCh38, HP:0001250, c.100G>A, 1-1000100-G-A, v2026-09-01, hashes) are not numbers. The package derives no number itself: no counts, sums or percentages appear in prose. Each text field of the dossier records is registered as prose (checked) or structural (ids, dates, codes), and a test refuses an unregistered field.

## Outputs

* **JSON** (canonical): sorted keys, two-space indent, UTF-8 characters kept, LF line ends, one final newline, no NaN. Byte-stable.
* **Markdown**: the notice as a block quote at the top and the end, one title, one `##` per section, tables with header rows, stage text escaped so it cannot make links, emphasis or HTML.
* **HTML**: one file with an inline stylesheet, no script, no remote resource, no image, no web font. Language attribute `en`, one h1, an h2 per section and an h3 per step with no skipped level, a skip link, landmarks, tables with captions and header cells (`scope`), states shown as a text label with a border style (never colour alone), a print stylesheet that repeats the research-use-only header and footer on each printed page, the notice at the top and in the footer, the AI-use disclosure line, the provenance fields (run id, input hash, content hash) in the footer, and a provenance table of resource versions with as-of dates.

Audience: researcher view only (SI1 D-SI1-7 at release R1). No clinician, family or registry view exists.

## Command line

`python -m genoarch_dossier render INPUT --out DIR [--format json|md|html]...` and `python -m genoarch_dossier check INPUT`. Files are named `dossier.json`, `dossier.md`, `dossier.html`.

| Exit code | Meaning |
| --- | --- |
| 0 | done |
| 1 | the output folder cannot be created or written |
| 2 | usage error |
| 3 | input unreadable, not valid JSON, or fails validation |
| 4 | PII guard refusal |
| 5 | wording guard failure |
| 6 | numbers guard failure |

Error messages begin `Dossier not rendered (CODE rule) at POINTER:` and never repeat a refused value.

## Public API

| Name | What it is |
| --- | --- |
| `build(raw)` | full pipeline on a parsed input: PII guard, validation, assembly, PII, wording and numbers guards; returns a `Dossier` |
| `load_json(text)` | parse JSON, refusing NaN, infinities and repeated field names |
| `parse_input(raw)` | validation only (V01 to V17); returns a `DossierInput` |
| `assemble_raw(raw)` | validation and assembly without the guards (for tests of the assembler) |
| `render(dossier, fmt)`, `render_json`, `render_markdown`, `render_html` | renderers; each output is scanned by the PII guard |
| `to_plain(obj)` | records to plain JSON values |
| `content_hash(dossier)`, `verify_content_hash(dossier)` | the hash of the dossier content, and its check |
| `Dossier`, `DossierInput` | the record types |
| `FORMATS` | `("json", "md", "html")` |
| `DossierError`, `InputError`, `PiiRefusal`, `WordingFailure`, `NumbersFailure` | the errors, each with `rule`, `pointer`, `exit_code` |
| `__version__` | the package version |

## Synthetic examples and golden files

`examples/full_reported.input.json` (every stage reported), `examples/abstained_ranking.input.json` (the gene ranking abstained and the steps that depend on it did not run) and `examples/denied_stage.input.json` (the routing stage denied for a missing consent, the translation package not run). They are written by `python -m genoarch_dossier.synthetic --out DIR` and are modelled on the stage examples S01 to S16 and S17 of the plan (listed in each file under `built_from`). Messages quoted from a stage example keep its wording; every number such a message quotes is a field of `statistic`.
`tests/golden/` holds the JSON, Markdown and HTML output of each example. The tests regenerate them in memory and compare byte for byte. Golden files are tier 0 in the review rules: a change needs the owner's approval. To rewrite them after an approved change run `python tests/golden_tools.py`.

## Tests

`python -m pytest -q` from this folder (pytest; hypothesis for the property tests, skipped when it is not installed). Run the repository's own suite from the repository root with its own `python -m pytest -q`; the two suites use separate sessions because both have a `tests` package.
Every test runs with outgoing connections refused (a `conftest.py` fixture); setting `GENOARCH_ALLOW_NETWORK=1` lifts that, and no test needs it.

## What a dossier is not

* Not a diagnosis, and not a statement that any person has or lacks a condition.
* Not a clinical, laboratory or genetic-testing report, and not a clinical sign-out.
* Not advice about care, treatment, dose, eligibility or timing, and never urgent.
* Not a prediction of response, safety or outcome for any person.
* Not a design, synthesis route or wet-lab protocol for any compound; compounds are existing ones, listed from public sources for retrieval and planning.
* Not a negative result: a gene or variant missing from it was not found, not covered or not assessed, and the coverage table says which.
* Not an end-to-end error guarantee: stage guarantees are listed as reported and are not composed.
* Not de-identified: a list of genes or variants can point to a person or relatives, so it is shared only with people entitled to see the case.
* Not an investigator decision: only a named person records one, and the platform never records it.
* Not a manuscript, an AI-use declaration for a manuscript, or a submission to any registry.

## What this package does not do

* It does not run any pipeline step; it renders stage results it is given.
* It does not compose a verdict across stages (the S17 monotone-downgrade verdict is not built), recompute points, rank or count anything.
* It does not check sign-off records for liveness or wording hashes, validate HGVS names, or build an RO-Crate or any other export package.
* It does not produce PDF, DOCX or per-audience views, and it does not render images or charts.
* It does not detect personal names, addresses or free-text clinical narrative.
* It does not read the plan folder, any network resource, any clock or any random source.

## UNVERIFIED and owner decisions

UNVERIFIED:

* Print layout: checked once by hand, outside the test suite, in one engine (Chrome for Testing 159, headless print to PDF on US Letter) for the three golden pages: the research-use-only header and footer appeared on every printed page (19, 17 and 19 pages) and did not overlap the text. Narrow table cells can still break inside a word when printed. Other browsers and paper sizes were not tried, and the suite tests only that the print rules are present.
* Accessibility: the contrast ratio of each declared text and background pair is computed in a test; no WCAG 2.2 AA audit, axe-core run or screen-reader test has been done.
* PII patterns and wording rules are tested in the suite only on synthetic strings. The wording rules were also compared once, outside the suite, with the 51 labelled strings of the S15 wording corpus (32 that should be flagged, 19 that should not): the first pass missed 11 of the 32 and flagged 2 of the 19, and after rules were added and tightened there was no disagreement, so that agreement is a fit to the corpus, not an independent estimate. Recall on real prose is not measured.
* Behaviour with IMP01's canonical schema: the local types below are mapped by reading IMP01's report and code, not by running its validators.

Owner decisions (marked `D-IMP07-n` in the report):

* D-IMP07-1: the four extra sections beyond the eight S17 titles, and the own-wording required limits sentences for the sections S17 does not cover.
* D-IMP07-2: the AI-use disclosure wording (it states that this assembler uses no language model; counsel review is open as D-S17-4), and the sharing-limits sentence adapted from SF3.
* D-IMP07-3: a section shows the worst state of its steps, and frame sections are always REPORTED.
* D-IMP07-4: golden files are tier 0.
* D-IMP07-5: stage owners must supply a numeric field (`statistic`) for every number their text quotes.
* D-IMP07-6: FAILED, BLOCKED and SKIPPED steps are NOT_RUN with an explicit note; only ABSTAINED and DENIED keep their own state.

## Local types and IMP01

This package defines its own minimal records (nothing is imported from IMP01's `genoarch_schema`). The integration agent maps them as follows:

| Local type | IMP01 type (by name, not imported) |
| --- | --- |
| `Step` | `StageResult` with `StageRun` |
| `Gap` | `Abstention`, and `StageRun.denial` |
| `Resolution` | `ResolveWith` |
| `Pin` | `PinRef` |
| `Run` | `CaseSpec` and `RunRecord` (case id, knowledge as-of date) |
| status strings | `StageStatus` |
| `canonical_json`, `sha256_hex` | IMP01's canonical JSON and hash helpers, written independently here and not equal to them (see below) |

The two canonical forms were compared once, outside the suite, on strings, keys, integers and floats: they agree except for floats. Here a float is written as Python writes it (`1.0`, `-0.0`, `1e-05`, `1e-07`); IMP01 writes `1`, `0`, `0.00001` and `1e-7`. An `input_sha256` computed here is therefore not the IMP01 hash of the same input when the input holds such a float (all three example inputs do, through `1e-05`). Which rule the platform keeps is an integration decision: to adopt IMP01's, replace the two functions in `canonical.py`, rewrite the golden files with `python tests/golden_tools.py` (an approved change, as golden files are tier 0) and update the hash prefix in the Quick start output.
