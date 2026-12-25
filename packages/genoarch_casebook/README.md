# genoarch_casebook

Version 0.1.0. Research use only; not a treatment recommendation. Built from the offline, deterministic part of specification SX3
(`SX3 - Case lookup, limits view and hypothesis ledger 5c 17f 8i`, sections 2 and 10). Every example here is invented: SYNTHETIC, not a real person.

| Row | What it is | Module |
| --- | --- | --- |
| 5c | A lookup of similar published cases in a pinned corpus, ranked by information-content similarity, with shared and differing features, the researcher's own publications masked, and static link-outs only | `lookup`, `similarity`, `ontology`, `corpus`, `evaluate` |
| 17f | A plain-language page of what an analysis did not cover, joined from fixed strings and one card per kind of limit; never generated text | `limits`, `lint` |
| 8i | A hypothesis ledger: append-only, hash-chained, corrections are new entries that reference the old one, registry suggestions are never scored, counts only | `entries`, `ledger`, `summary`, `candidates` |
| all | Eight closed abstentions with fixed texts, and an audit trail with a replay check | `abstain`, `audit` |

It composes `genoarch_schema` (canonical JSON and hashes, the abstention bridge, the identifier-shape check), `genoarch_prov` (the hash-chained audit log) and
`genoarch_dag` (the event sink contract) by import. Nothing is copied from them.

## Install and run

The package needs Python 3.10 or newer and `pydantic>=2.5`. The sibling packages are found through `conftest.py` in the tests; elsewhere put
`packages/genoarch_casebook`, `packages/genoarch_schema`, `packages/genoarch_prov` and `packages/genoarch_dag` on `PYTHONPATH`.

```
PYTHONPATH=packages/genoarch_casebook:packages/genoarch_schema:packages/genoarch_prov:packages/genoarch_dag python -m genoarch_casebook demo --out DIR
python -m pytest -q packages/genoarch_casebook
```

## Worked example

The input is three SYNTHETIC files in `examples/` (14 invented published cases from 7 invented publications and five invented queries; six invented limits cards and a
report; 20 invented hypotheses with invented outcomes, registry suggestions and one consent withdrawal). Each carries the header line "SYNTHETIC, not a real person".
This block runs them (a test runs it and compares the output with the block that follows):

```python
from genoarch_casebook.worked_example import run_demo

result = run_demo()  # reads examples/*.synthetic.json; writes no file unless out=<an empty folder> is given
print("\n".join(result["lines"]))
```

```text
5c Q-A: ANSWERED rows=3 masked_cases=2 reason=-
5c Q-B: ABSTAINED rows=0 masked_cases=0 reason=no_case_above_floor
5c Q-C: ANSWERED rows=2 masked_cases=0 reason=-
5c Q-D: ABSTAINED rows=0 masked_cases=0 reason=corpus_pin_missing
5c Q-E: ABSTAINED rows=0 masked_cases=0 reason=phenotype_nonspecific
17f view: ANSWERED words=510 grade=4.3 blocked=False reason=-
17f nocard: ABSTAINED words=544 grade=4.2 blocked=True reason=card_missing
17f refused: ABSTAINED no page reason=lint_refused
8i ledger: entries=44 chain_ok=True active=19 prospective=15 pre_asof=1 not_reported=3 tombstoned=1
8i refused: ABSTAINED reason=dossier_unverified
audit: events=54 refusals=2 issues=0
```

Walk-through, line by line (the golden files in `examples/golden/` hold the full outputs; each JSON file carries the SYNTHETIC label):

* **Q-A** answers with three cases. The researcher's own publication was named, so its two cases were masked and counted (`masked_cases=2`); they are not in the list.
* **Q-B** finds no case at or above the floor of its size stratum and abstains with `no_case_above_floor`; the text says this does not show that no similar patient exists.
* **Q-C** lists two cases, so the fixed short-list statement is printed. **Q-D** has no corpus pin (`corpus_pin_missing`). **Q-E** has fewer than four usable terms (`phenotype_nonspecific`).
* **17f view** is the page joined from fixed strings (510 words, reading grade 4.3). **nocard** has one kind of limit with no card: the fixed no-card line is used, the page is a
  draft and the release is blocked. **refused** has a poisoned heading: the wording check fails, no page is built, and the refusal event names the family only, never the text.
* **8i ledger** replays the example's events through the ledger rules: 44 entries, an unbroken chain, 19 active hypotheses (15 with an outcome dated after the hypothesis
  as-of date, 1 with only earlier events, 3 not reported, which is a count and never a failure), 1 withdrawn. **8i refused** is a hypothesis whose dossier hash is not a stored dossier.
* **audit** is the provenance log of the whole run (a hash chain from `genoarch_prov`): 54 events, replayed against the ledger entries with no difference.

To regenerate the golden files: `python -m genoarch_casebook demo --out <an empty folder>` and copy the files over `examples/golden/`. A test compares them byte for byte.

## Public API

| Name | What it does |
| --- | --- |
| `lookup(query, corpus, ontology, knowledge_asof=, ic_pin=, texts=, masking=)` | One 5c lookup; returns the S5cOutput as JSON values. `masking=False` exists for the baseline and for the known-bad test only |
| `S5cQuery`, `S5cOutput`, `LinkOut`, `LookupTexts`, `DEFAULT_TEXTS`, `make_pin` | The query and output models, the static link-outs, the fixed texts, the pin of an information-content table |
| `IcTable`, `OntologyTerm` | A term tree with information content (rules O-01 to O-06); `similarity`, `ancestors`, `digest` |
| `score`, `shared_and_differing`, `stratum_of`, `STRATA` | The symmetric best-match average, the shared and differing lists, the size stratum |
| `CorpusIndex`, `CaseRecord`, `CaseDisease`, `build_index`, `BuildReport` | The pinned corpus and its builder (drops age, sex, excluded terms and free text; counts what it dropped) |
| `evaluate_queries`, `split_publications`, `calibrate_floors`, `held_out_report`, `cluster_bootstrap_interval`, `nearest_rank_quantile`, `acceptance` | The evaluation skeleton for 5c on synthetic cases |
| `render_limits_view(LimitsInput)`, `printable_text`, `reading_gate`, `catalogue_lint`, `LimitsReport`, `Card`, `PlainCard`, `CardKey`, `LedgerGroup`, `CoverageCounts` | The 17f join, the text file, the reading-grade gate, the build-time card lint, the input models |
| `lint_families`, `flesch_kincaid_grade` | The stand-in wording lint and the reading grade |
| `Ledger`, `LedgerAnchor`, `ChainIssue`, `verify_chain`, `effective_entries`, `timeline_of` | The append-only ledger (memory or a JSON-lines file), the chain check, the effective view, the per-hypothesis timeline |
| `HypothesisEntry`, `OutcomeEntry`, `CandidateEntry`, `KeyParts`, `SourceRef`, `Receipt`, `parse_entry`, `compute_entry_hash` | The closed entry models and the hash recipe |
| `summarize`, `count_entries`, `csv_rows`, `csv_text`, `small_cell`, `S8iSummary` | The counts-only summary and CSV (cells of 1 to 4 print as `<5`) |
| `suggest_candidate`, `resolve_candidate`, `confirm_outcome`, `StatusSource`, `ReplayStatusSource`, `ObservedStatus`, `SourceUnavailable` | The registry-suggestion flow; suggestions are never scored |
| `make_abstention`, `SX3Abstention`, `TEMPLATES`, `message_rows`, `RESOLVES_WITH` | The eight abstentions with their fixed texts and the bridge to the platform `Abstention` |
| `AuditTrail`, `trail_issues`, `event_matches_output`, `AUDIT_ACTIONS` | One audit event per lookup, render, append and refusal, and the replay check |
| `Pin`, `object_hash`, `text_hash`, `output_hash_of`, `verify_output_hash`, `forbidden_key_paths`, `assert_no_forbidden_keys`, `is_iso_date` | Shared helpers |

## Design points that matter to a user

* **Nothing is deleted.** A correction is a new entry whose `supersedes` names the old one; the old entry stays in the chain and the effective view leaves it out. A consent
  withdrawal is a tombstone entry that supersedes the hypothesis and carries a purge receipt. Erasing the superseded entry itself is NOT built (owner decision D6).
* **A broken chain makes the ledger read-only.** Editing a past entry, removing or inserting one is seen by `verify()`. Cutting entries from the tail, or editing and re-hashing
  the last entry, cannot be seen from the chain alone: keep `ledger.anchor()` (count and head hash) where the writer cannot edit it and pass it to `verify`.
* **Prospective versus earlier.** An outcome counts only when its event date is after the hypothesis as-of date. An event dated after the day it is recorded is refused.
* **Suggestions are never scored.** A registry status found by a worker is a `candidate` entry with `auto_scored: false`. It reaches the counts only through an outcome that a person
  confirms, and the person supplies the event date.
* **The hypothesis identifier is serialised as `hypothesis_hash`.** The spec calls it `hypothesis_key`; the repository's secret scan flags a `*_key` field that holds a 64-character
  digest, so the field is renamed and the recipe and the value are the spec's (SHA-256 of stage, subject, predicate, object and source joined by a bar).
* **Hashes use the platform's canonical JSON** (`genoarch_schema.canonical_json`), not the Python `json.dumps` form that the SX3 example files use. The two differ where a float is
  integral or a character is not ASCII, so an `output_hash` here can differ from the stored example hash even when the content is equal. The tests compare content with the hash
  fields removed, and recompute the example scheme on this package's output to show the match.
* **Q-E differs from the stored example on purpose.** With fewer than four terms there is no size stratum, so `stratum` and `floor` are null here; the example prints the first stratum and its floor.

## Integration shims

A package now exists under `packages/` for some of the stages and layers below (`genoarch_report` for S17, `genoarch_training` for SL11, `genoarch_phenotyping` for S01 and `genoarch_dossier` for the dossier store), but this package imports none of them (it imports `genoarch_dag`, `genoarch_prov` and `genoarch_schema`), so each is still a small local model built from the spec's section 2 and the synthetic example. Replace them when the stage package is wired in.

| Shim | Stands in for | Where | Notes |
| --- | --- | --- | --- |
| `LimitsReport`, `LedgerGroup`, `CoverageCounts` | S17 report (counts and the abstention ledger by stage and code) | `limits.py` | Allow-listed ids and counts only; a closed model |
| `Card`, `PlainCard`, `CardKey`, `LimitsInput.cards` | SL11 card catalogue | `limits.py` | The five plain fields as in the example; the catalogue pin is a hash of the cards given |
| `LimitsStrings`, `LimitsTemplates`, `S17Fixed` | S17 and S15 fixed statements, SI1 message texts | `limits.py` | Fixed strings are inputs; their wording is not decided here |
| `lint_families`, `GUARDED_FAMILIES` | SX2 shared wording lint (F2b) | `lint.py` | Stand-in written from the rules the examples apply; F2b was not read |
| `S5cQuery.s01_1d_status`, `IcTable` | S01 Step 1d status and S01's information-content tables | `lookup.py`, `ontology.py` | A string `ANSWERED` or `ABSTAINED`; a small tree built from a mapping, not the HPO tables |
| `known_dossiers` of `Ledger` | S17 dossier store (the hash of a stored dossier) | `ledger.py` | A set of hashes passed in; `genoarch_dossier` was not in the compose list and is not imported |
| `StatusSource`, `ReplayStatusSource` | A registry connector (ClinicalTrials.gov, openFDA) | `candidates.py` | `genoarch_connectors` has no such adapter; the replay source serves SYNTHETIC fixtures |
| `hypothesis_hash`, `output_hash` | The spec field `hypothesis_key`; the hash stored in each example | `ledger.py`, `common.py` | A name mapping for readers: the spec's `hypothesis_key` is written `hypothesis_hash` (the secret scan flags `*_key` beside a hex value). `output_hash` is the hash of canonical JSON, so it differs from the hash stored in an example under its own `json.dumps` scheme; the tests compare content, then the stored hash under the example's scheme (VER15-30) |

## What this does not do

* It is not a diagnosis, a recommendation or a treatment suggestion, and no output holds a field that could carry one (`diagnosis`, `dose`, `route`, `eligibility`, `recommendation`, `name`, `contact` cannot exist).
* It does not read the Phenopacket Store or any real case corpus: `build_index` takes plain rows (SX3-03, download and case-data terms are SX3-09, an owner matter).
* It does not use S01's real HPO tables and does not fold terms "as S01 does". The scorer runs on a table built from a mapping.
* It does not call any registry: there is no ClinicalTrials.gov or openFDA parser, because the response shapes were not read. Only a replay source over SYNTHETIC fixtures exists.
* It does not erase a withdrawn hypothesis physically or apply a retention period (SX3-21, owner decision D6): a tombstone is a logical entry.
* It has no browser page, no print stylesheet and no accessibility test (SX3-07 and SX3-14): only the plain-text print file is produced.
* It does not write cards (SX3-11), does not run a second-author lint review (SX3-12) and does not measure anything on real data. The numbers printed by the evaluation skeleton on the
  synthetic corpus say nothing about real performance, and the package quotes no accuracy figure of the platform.
* The lint is a stand-in, not the shared guard, and it is not evidence that a text is safe. The reading grade uses a vowel-group syllable counter and commonly published coefficients that were not checked here.
* It is research use only and offers no clinical decision support.

## Not verified (UNVERIFIED)

The rule ids `L-xx`, `E-xx`, `LV-xx`, `CP-xx`, `LK-xx`, `CD-xx`, `AB-xx`, `O-xx`, `C-xx` are this package's own. The `case_ref` shape (`cr_` plus 2 to 32 lower-case letters or digits) and the `tier` shape (`T1` to `T9`) are picks.
The closed lists of outcome results, note codes and registry statuses come from the synthetic example only. The caps (5 listed features, 600 words, 12 kinds), the Flesch-Kincaid coefficients, the 60-character negation window and
the lint families are not checked against F2b or a production list. The recording-date rule (a date may not go back, L-05) and the rule that a confirmed outcome names its candidate's source (L-13) are this package's picks.
The audit event kinds used for lookup, render, append and refusal (`stage_succeeded`, `stage_abstained`, `report_emitted`, `stage_denied`) and the stage names are a mapping chosen here. The repeated-refusal review threshold
(V04 SG-3) was not read, so it is a parameter with no default. The `dropped_terms` output field name is a pick. The quantile rule (nearest rank) and the seeded half-split of the evaluation are picks.

## Spec conflicts

* `hypothesis_key` (spec section 2, `S8iEntry`) is serialised as `hypothesis_hash` here (the repository's scan for secret-shaped fields; implementation brief, item 4). Recipe and value unchanged.
* Spec section 2 lists the `AbstentionReason` values of the abstention envelope; the schema package has seven and the synthetic cards use eight A10 reasons (`licence_forbids` and `insufficient_credits` are on the cards).
  The two 17f page-level reasons have the A10 column `none` (spec section 5), which the schema package cannot carry: `SX3Abstention.to_platform()` returns `None` for them.
* The reference check of the examples records a missing `asof` as `dossier_unverified`; here a missing or malformed `asof` is a refused input (`C-01`), and `dossier_unverified` means only an unknown dossier hash.
* The `sha256:` prefix of hashes follows the spec example; `genoarch_schema` and `genoarch_prov` write bare hex. The audit events carry the bare form.
* Spec section 2 types `reported_disease.label` as `Quoted` (text, source, retrieved_at); the spec's own stored example (`5c_output.synthetic.json`) shows a plain string, and this package follows the example.
  The label is the corpus row's own text, carried as data: no header, note or abstention sentence repeats it (a test pins this). Wrapping it as `Quoted` would change the shape of the stored example and needs a
  source and a retrieval date that the corpus row does not hold; which shape wins is an integration or owner choice (VER15-15).

## Tests

`python -m pytest -q packages/genoarch_casebook` runs on Python 3.12 and 3.13 with no network, browser, GPU or environment variable; it took about 20 seconds on a quiet machine and 50 to 70 seconds on a heavily loaded one. Every public function has a unit test,
every rule has a negative test, the three rows have golden-file tests, and `tests/test_properties.py` holds the hypothesis tests (skipped when hypothesis is absent). Set `GENOARCH_SPEC_DIR` to the
specification's `SX3_examples` folder to compare the example copies with the originals.
