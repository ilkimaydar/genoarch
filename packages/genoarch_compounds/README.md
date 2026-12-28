# genoarch_compounds

Step 11 compound and repurposing retrieval (S11) and the 11e treatment-response report reading list (SB10), for the Undiagnosed Disease Platform. Status: draft,
version 0.1.0 (task IMP44). Research use only. Not a clinical tool. Python 3.10 or newer; the only third-party dependency is `pydantic` (2.5 or newer). Every example
here and in the tests is SYNTHETIC: invented compounds, invented documents, invented case, no real patient or person data, no network.

The package retrieves and displays existing published records. It designs no compound and generates no structure; it gives no dose and no recommendation; it ranks
no treatment. A tier is a category of evidence, never a score of benefit, and the 11e list is ordered by study design and size, never by outcome. Everything is
offline and deterministic: a live service (ChEMBL, BindingDB, PubChem, Drugs@FDA, Europe PMC, PubMed) is reached only through rows that a caller passes in; no client
is built here (see "Backlog status").

## What it does

* `run_s11` (S11 M0 to M5, offline): resolves a gene to single-protein targets, keeps measured actives under the M1 filters (`=` relation, pChEMBL at or above
  theta 6.0, validity flags, potential duplicates, variant-specific assays, as-of year), treats the document as the independence unit (key: DOI, else PMID, else
  ChEMBL document, else AID; identifiers that connect rows merge them across sources), summarises per compound (median of assay medians per document, MAD with at
  least two documents), joins mechanism and Drugs@FDA facts, checks direction against Step 9, assigns evidence tiers T1 to T5, and abstains with a reason when
  nothing can be listed. Display-only repurposing rows (pathway paths, imported knowledge-graph predictions, signature reversal) are tier T5, off by default, unranked
  and never alone make a list.
* `build_reading_list` (11e): turns literature records that a caller passes in into a reading list of published treatment reports for one gene and disease: design,
  reported size, interventions read from the same run's S11 names and a class lexicon, the authors' outcome category (never an effect size), attribution and harm,
  each with a character offset and the status `unconfirmed`; dose-bearing sentences are dropped before anything is read; preprint and journal versions are grouped
  and counted once; compounds that S11 withholds are counted and never named.
* `split_rows`: a deterministic split of measured-activity rows by document, by assay or by both, so that no document and no assay has rows on both sides
  (S11 section 1: "so S12 can split by document or assay"). `no_leak` proves the rule on a result.

## Run it

From the repository root, with Python 3.10 or newer:

```
python -m pytest packages/genoarch_compounds -q -p no:cacheprovider
```

The command line reads one of the example files (a file without a `_label` that starts with `SYNTHETIC` is refused):

```
python -m genoarch_compounds s11 packages/genoarch_compounds/examples/s11_case.synthetic.json
python -m genoarch_compounds reports packages/genoarch_compounds/examples/reports_11e.synthetic.json
python -m genoarch_compounds split packages/genoarch_compounds/examples/s11_case.synthetic.json
```

Add `--json` to `s11` or `reports` for the full output. Run these with `PYTHONPATH` set to this package and the sibling packages it composes (the test
`conftest.py` does that for the tests). Byte-stable outputs are `examples/*.golden.json` and `examples/*.golden.txt`; set `GENOARCH_UPDATE_GOLDEN=1` to rewrite them
after a reviewed change.

## Worked example 1: S11 on one invented gene

Input: `examples/s11_case.synthetic.json`, converted from the spec's `S11_examples/s11_fixture.synthetic.json` (the original is unchanged). One gene (`GENE_X`), a
Step 9 hand-off that asks for a decrease (inhibitor row supported), as-of date 2022-01-01, 14 rows of measured activity, 5 mechanism rows, 1 Drugs@FDA record. The
share-alike panel and the PubChem parameter are on; the two display-only lanes are off.

```text
Research use only; not a treatment recommendation. These are existing published records, not suggestions. They are grouped by evidence category, never by expected benefit, and say nothing about any person.
S11 result for GENE_X (case SYN-001, as of 2022-01-01): decision ranked
lanes: open=RAN share_alike=RAN graph=OFF_PARAM signature=OFF_PARAM
  SYN-A    T1 documents=3 median_pchembl=7.8 direction=compatible max_phase=4 us=NDA000001
  SYN-B    T1 documents=2 median_pchembl=7.0 direction=compatible max_phase=2
  SYN-I    T3 documents=2 median_pchembl=6.9 direction=unknown max_phase=None
  below floor (unranked): SYN-D documents=1 p_noise=0.537
  excluded: SYN-C:direction_opposed, SYN-E:validity_flag, SYN-F:after_asof, SYN-G:not_a_measurement, SYN-H:variant_specific
  context (unranked): SYN-J:T4
  negative: no_measured_actives=PRESENT
  stats: {"duplicate_rows_collapsed": 1, "rows_in": 14, "rows_kept": 10}
```

How to read it. `SYN-A` is T1: measured in three independent documents with a compatible action. `SYN-B` is T1 with two documents. `SYN-I` is T3: measured, but its
mechanism does not state a direction. `SYN-D` has one document and a noise-floor baseline `p_noise` of 0.537, under the stand-in floor of 0.60, so it is shown below
the floor and unranked. `SYN-C` acts in the opposite direction, so it is excluded with that reason; `SYN-E` carries a validity flag, `SYN-F` is dated in the as-of year
(the filter is by year and drops the boundary year), `SYN-G` has a `>` relation, `SYN-H` is variant-specific. `SYN-J` is annotation-only context (T4), unranked. The
`stats` line shows 14 rows in, 10 kept and 1 row collapsed because BindingDB repeated a ChEMBL row of the same document. `p_repro` is always null in this build: the
calibration it needs (ChEMBL release archives) is not built, so the order inside a tier falls back to `p_noise`, which is a noise-floor baseline and not a probability
of benefit.

With `share_alike_panel` off, every field that comes from ChEMBL-derived rows is absent, the lane reads `OFF_LICENCE`, and an empty result is
`NOT_ASSESSED_LICENCE`, never absence of evidence (see `tests/test_s11_scenarios.py`).

## Worked example 2: the 11e reading list

Input: `examples/reports_11e.synthetic.json`, converted from the spec's `SB10_examples/sb10_11e_reports.synthetic.json`: nine invented literature records, one invented
audit with 200 labelled records, the same run's S11 names (`synthamide`, `fictazol`) and one withheld name.

```text
Research use only; not a treatment recommendation. These are published reports, not suggestions. They are ordered by study design and size, never by outcome, and every extracted field is unconfirmed.
11e reading list: verdict listed, as of 2024-06-30
  SYN-PMID-0006  randomized_trial  n10_49     authors report: no_improvement_reported interventions: synthamide
  SYN-PMID-0003  cohort_or_series  n10_49     authors report: no_improvement_reported interventions: synthamide
  SYN-PMID-0002  cohort_or_series  n2_9       authors report: mixed                  interventions: fictazol
  SYN-PMID-0001  case_report       n1         authors report: improvement_reported   interventions: synthamide
  SYN-PMID-0005  case_report       n1         authors report: improvement_reported   interventions: fictazol
  excluded: SYN-PMID-0004:after_cutoff, SYN-PMID-0008:review
  withheld: 1 (HAZARD_WITHHELD)
  trial pointers (opaque): SYN-NCT-0001
```

The order is design, then size band, then year (newest first), then id; it does not read the outcome (a test reverses every outcome and the order is unchanged).
`SYN-PMID-0004` is after the as-of cutoff; `SYN-PMID-0008` is a review; the preprint `SYN-PPR-0003` is grouped with its journal version `SYN-PMID-0003` and counted
once. One report mentions a compound that S11 withholds: it is counted (`withheld: 1`) and not named. One abstract of the example carries a dose sentence; it is dropped
before extraction and appears nowhere in the output. The trial pointer is an opaque string for Step 15; no registry is called.

## Worked example 3: the split

```text
by document: train=7 test=7 no_leak=True
by assay: train=8 test=6 no_leak=True
by document_or_assay: train=10 test=4 no_leak=True
```

Rows that share a document or an assay are one group and go to one side, chosen by a hash of `seed|group` (no random generator; the same rows and seed give the
same split in any row order). The test fraction is approximate and a tiny input can leave a side empty; `no_leak` is the proof, not the proportion.

## Public API

| Name | What it is |
|---|---|
| `run_s11` | S11 for every target of an `S11Input`; returns one `S11Output` per target. |
| `run_target` | S11 for one target. |
| `S11Input`, `S11Target`, `S11Params`, `S09Output` | Input models (S11 section 2); `S09Output` is an integration shim. |
| `LaneInputs`, `ActivityRow`, `MechanismRow`, `DrugsFdaRecord`, `ChemblTargetRecord`, `DocumentRef` | Input rows read from each lane; each row carries documents, year, source pin and licence class. |
| `PathPath`, `ImportedPrediction`, `SignatureHit`, `SignatureIn` | Display-only repurposing inputs (tier T5, off by default). |
| `S11Output`, `ResourcePin` | The output contract with its invariants S11-01 to S11-08. |
| `StageError`, `StageFailed`, `StageDenied` | A stage that did not run to a result (a lane error is never read as absence). |
| `resolve_targets` | M0: single-protein targets; family and complex targets are excluded and logged. |
| `filter_rows`, `summarise`, `noise_floor` | M1 filters, per-compound summary, noise-floor baseline `p_noise`. |
| `document_key`, `resolve_document_keys`, `collapse_copies` | The document as the independence unit; cross-source de-duplication. |
| `action_direction`, `direction_match` | The direction table (M3, reviewer sign-off pending) and the match against Step 9. |
| `tier_for`, `finite_sample_term` | Tier of a measured compound; the B/(n+1) admissibility term. |
| `s11_abstention` | An abstention with an A10 reason, a detail code, a fixed message and fixed `resolves_with` strings. |
| `split_rows`, `no_leak`, `SplitResult` | The document and assay split helper and its proof. |
| `lint`, `forbidden_keys`, `assert_clean` | Stand-in research-use-only scan of every emitted string and key. |
| `__version__` | The package version. |

Where each row keeps its documents, years, source version and licence class. `ActivityRow`: `document` (DOI, PMID, ChEMBL document, AID), `year`, `pin`, `licence_class`.
`MechanismRow`: `mechanism_refs` (PubMed, PMC or label references), `pin`, `licence_class` (class C by default: ChEMBL mechanism rows are CC BY-SA). `DrugsFdaRecord`:
`first_approval`, `pin`, `licence_class` (class A). Display-only rows (`PathPath`, `ImportedPrediction`, `SignatureHit`): `pin`, `licence_class` (a lane default), and for a prediction
the knowledge-graph cutoff (its year is copied to the output evidence). A `pin` names an entry of the output `resources` list, which holds the source version, the retrieval date
and the licence class of each source.

The 11e API is in `genoarch_compounds.treatment_reports`: `build_reading_list`, `ReportsInput`, `Out11e`, `extract_record`, `field_gate`, `wilson_lower`,
`audit_from_counts`, `build_queries`, `admit_names`, `admit_payload`, `purpose_gate`. Workflow events: `genoarch_compounds.provenance` (`s11_events`,
`reading_list_events`, `failure_event`, `output_digest`).

## Composition with the sibling packages

Imported, never copied: `genoarch_schema` (canonical JSON and SHA-256 for output digests), `genoarch_prov` (the hash-chained log that `provenance.py` writes
events to; the log object is passed in), `genoarch_connectors` (its query screen is applied to every 11e query through the adapters' `build_request`; nothing is sent),
`genoarch_gov` (the `drug_development_research` purpose gate, called lazily from `treatment_reports.admission`). Not imported, and why: `genoarch_dag` (the runner is
not part of this stage), `genoarch_resources` (the resource pins of this stage are plain records here; mapping them to its licence classes is left to the
integration step), `genoarch_interop`, `genoarch_phenotyping`, `genoarch_privacy`, `genoarch_qa` (no interface of them is needed by an offline retrieval stage).

### Integration shims

| Shim | Stands in for | Where |
|---|---|---|
| `S09Output` (with `S09Modalities`, `S09Handoff`) | Step 9 output (`genoarch_target` is the Step 9 package; this package does not import it) | `models.py` |
| `ChemblTargetRecord`, `MechanismRow`, `DrugsFdaRecord`, `ActivityRow` | The ChEMBL, BindingDB, PubChem and Drugs@FDA clients (B3, B4, B7: not built) | `models.py` |
| `PathPath`, `ImportedPrediction`, `SignatureHit`, `SignatureIn` | The Reactome, TxGNN-import and S07 signature adapters (B14) | `models.py` |
| `LiteratureRecord`, `ResourceRef`, `CrossrefUpdate` | The shared literature client and Crossref reader (SB3) | `treatment_reports/models.py` |
| `S11Names` | The same-run S11 result that 11e reads names from | `treatment_reports/models.py` |

## What this does not do

No live service, docking engine, prediction or language model is called or built. It builds no sub-step that needs one (12a, 12b, 14a, the 11e language-model lane).
It writes no dose, schedule, route or structure, ranks no treatment, and makes no statement about any person.

## Spec conflicts and deviations

1. `genoarch_schema.AbstentionReason` has seven values and no `licence_forbids`, which S11 section 5 and SB10 section 5 use for `NOT_ASSESSED_LICENCE`; this package
   keeps the spec value in its own model (`vocab.A10_REASONS`) and a test records the gap. The schema package needs the extra value.
2. S11 section 2 `resources` entries (name, version, released, endpoint, retrieved_utc, licence_class) differ from SB10 `Common.resources` (name, version, retrieved,
   licence_class); both shapes are kept, one per stage.
3. S11 section 5 says an IC50 is inflated 1.25-fold in the noise baseline; the worked example of S11 section 2 does not inflate it (0.537 for `SYN-D` needs
   sigma 0.54). The worked example is followed; the section 5 reading is a parameter of `noise_floor`.
4. The reference script keeps ChEMBL mechanism annotations visible with the share-alike lane off; S11 acceptance test 6 says every class C field is removed. The
   acceptance test is followed (mechanism rows are class C).
5. The reference script silently drops an annotation-only compound whose action is opposed; here it is listed under `excluded` as `direction_opposed`.
6. The spec fixture does not set `pubchem`, whose default is off, but holds a PubChem row that its own table keeps; the converted example sets `pubchem: true`.
7. The 11e reference builds four E1 queries even for an ambiguous symbol; this build builds none because nothing is searched.
8. The withheld-name check of 11e runs on the whole abstract, not on the text left after the dose sentences are dropped, so a name inside a dose sentence is still caught.

## UNVERIFIED

Code name `NO_SINGLE_PROTEIN_TARGET` and its message; the wording of every message marked PROPOSED in `templates.py`; the stage names used in events (`compound_retrieval`,
`treatment_reports`); the flag name `weak_mechanism_reference`; the share-alike watermark wording; the mapping of S11's "inhibitor, potentiation or offset" rows onto
S09 row ids (`vocab.COMPOUND_MODALITY_ROWS`); the field name `organism` and the ChEMBL target-type strings; the Europe PMC and PubMed field syntax of the 11e queries
(`PUB_TYPE`, `ABSTRACT`, `[pt]`); the accession grammar check. The stand-in floor 0.60 and sigma 0.54 are the spec's own stand-ins and not calibrated values. All phrase
lists of the extractor are stand-ins; no accuracy has been measured, and none is claimed.

## Backlog status

S11 backlog (BUILT = built and tested here; PARTIAL = the offline part; NOT BUILT = needs a live service, an archive, a neighbour edit or an owner decision).

| Id | Status | Note |
|---|---|---|
| B1 | PARTIAL | Models, invariants S11-01 to S11-08 and example ported; A10 registration and the `ctgov` drop need the registry and owner sign-off |
| B2 | BUILT | `resolve_targets` (offline) |
| B3 | PARTIAL | Row models and the M1 filters; the ChEMBL clients and the field contract test need a live service |
| B4 | PARTIAL | Qualifier handling in the row model and filter; the client needs a live service |
| B5 | BUILT | Document key, union-find merge, collapse of copies |
| B6 | NOT BUILT | Parent ids are taken as given; no salt normaliser and no UniChem read (the UniChem terms re-read is open) |
| B7 | PARTIAL | Mechanism and Drugs@FDA join from supplied rows; no client, and an Open Targets stage is only a stored cross-check |
| B8 | BUILT | Direction table and tests; the pharmacologist review is the owner's |
| B9 | PARTIAL | Tiering, order, assembly, abstention codes and messages, events built; L3 edges NOT BUILT |
| B10 | PARTIAL | Noise-floor baseline only; `p_repro` calibration needs release archives |
| B11 | PARTIAL | Ledger and the B/(n+1) term only; no list floor fitting |
| B12 | PARTIAL | Approximate as-of (year filter); the local ChEMBL mirror is NOT BUILT |
| B13 | PARTIAL | Licence lanes, taint, watermark, typed negatives built; not composed with the `genoarch_resources` register |
| B14 | PARTIAL | Display-only models and lane logic; no live import or adapter |
| B15 | PARTIAL | Fixtures and invariants; the nightly contract tests need a live service |

SB10 backlog (11e only; 12a, 12b and 14a are other steps).

| Id | Status | Note |
|---|---|---|
| SB10-01 | PARTIAL | Typed models, closed enums, forbidden-key list, template registry with digests for 11e; A10 entries NOT BUILT |
| SB10-02 | PARTIAL | Same-run names, CHEMBL pattern, SYN refusal, no structure fields, purpose gate; deny-list and hazard rule from S11 only as inputs |
| SB10-03 | PARTIAL | Refusal events and registry rendering; quotas and the 200-compound cap NOT BUILT |
| SB10-04 | PARTIAL | Stand-in lint and forbidden-key tests on every output of 11e and S11; the SG-1 module and the gate rows for the four steps are not here |
| SB10-05 | BUILT | Query builder (offline), E1 terms only, connectors screen; the live client is not built |
| SB10-06 | BUILT | Deterministic extractor with offsets and dose-span drop |
| SB10-07 | BUILT | Groups, order, withheld count, statement, abstentions, S15 hand-off |
| SB10-08 | PARTIAL | The Wilson gate and field withholding; the 200-record gold set is the owner's (D2) |
| SB10-09 | NOT BUILT | Optional language-model lane, default off, owner decision D3 |
| SB10-10 to SB10-13 | NOT BUILT | 12b sub-steps (other step; need live readers) |
| SB10-14 to SB10-19 | NOT BUILT | 14a and 12a sub-steps (label service, prediction lane) |
| SB10-20 | NOT BUILT | Neighbour edits and consumers belong to other packages |

## Decisions for the owner

D1: share-alike panel on or off by default (S11 section 3). A pharmacologist review of the direction table (B8). D2: the 200-record gold set for 11e. D3: the 11e
language-model lane (default off). Wording review of every PROPOSED message (counsel and a patient-advocate reader). Whether the `licence_forbids` value is added to
`genoarch_schema.AbstentionReason`.

## Tests

`python -m pytest packages/genoarch_compounds -q -p no:cacheprovider` runs the suite offline in a few seconds. It includes scenario tests of the S11 worked example,
parity of the 11e builder with the six reference outputs of the spec example (`tests/fixtures/sb10_11e_reference_outputs.synthetic.json`, a copy), model rule tests, the
scope scan of every emitted string and key with negative controls, a fresh-interpreter test of loaded modules, golden files, hypothesis property tests and a hygiene scan
of every file for addresses and credential-like strings.
