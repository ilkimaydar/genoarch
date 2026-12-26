# genoarch_safety

Step 14 of the Genoarch pipeline: the **safety and liability screen** (research use only). IMP45, version 0.1.0.

For a target (from Step 9) and any compounds (from Step 11) this package assembles **flags** from published-source records: which liability, from which
source, at which evidence level, for which direction of modulation, as of which date. It returns **flags, not a verdict**, and a typed **could-not-check
list**, because the absence of a record is never reported as safety. It is not a toxicology prediction, it is not medical advice, it gives no dose, and it
designs no compound. A flag is a reason to look closer; it is not a prediction of harm to anyone.

The specification is `plan/stages/S14 - Safety and liability screen.md` with its `S14_examples/` folder (sections are cited as "S14 n" below; a rule
without a section number is marked UNVERIFIED). Every example and fixture here is **SYNTHETIC, not a real person**: invented genes (`GENE_C`, `GENE_D`), an
invented compound (`SYNTHAMIDE`), invented numbers. No live response from any source was read, and nothing in the package or its tests uses the network.

## What is built

| Module | What it holds |
|---|---|
| `models.py` | Pydantic v2 input and output models (S14 2). They reject what the contract forbids: a status other than `COMPLETED`, an `abstentions` key, a score, probability, rate or rank field, a changed notice, a flag whose level does not match its kind, a class C flag, a class D flag that persists, an assessed row without a pin and a row count, a gap without a reason and the fixed message. |
| `rules.py` | The kind and direction table (S14 4), evidence levels EV1 to EV5 as a function of flag kind (provenance, never harm), direction split, ordering by (level, id), the fixed notice, headline and gap messages (S14 5), the never-imply lint, and the as-of date helpers. |
| `sources.py` | One generic `SafetySourceAdapter` over the `genoarch_connectors` Adapter base, a replay-only `ReplayReader` (typed gaps for every connector error), `DailyQuota` for the openFDA daily cap, and `licence_crosscheck` against a `genoarch_resources` register. |
| `modules.py` | One module per source: constraint, ClinGen dosage, knockout phenotypes, vital-organ expression, Open Targets safety rows, essentiality, PheWAS, label, Drugs@FDA submissions, trials, and the two FAERS views. |
| `assemble.py` | `screen(inp, reader)`: the as-of gate, the licence gate, the module plan per subject, the direction split, coverage rows, the context panel, resources, the S15 handoff, and `to_stage_result` (the shared `StageResult` envelope; S14 never abstains). |
| `render.py` | Step 15 rendering: coverage first, then flags; every string is linted again before it leaves. |
| `fixtures.py` | The SYNTHETIC fixture bodies and their generator. Fixtures are generated, never edited by hand. |

## Run the worked example

From the repository root (the sibling packages are in-repository packages and are put on the path by hand; no install, no network):

```
PP=packages/genoarch_safety:packages/genoarch_schema:packages/genoarch_connectors:packages/genoarch_resources:packages/genoarch_prov
PYTHONPATH=$PP python -m genoarch_safety packages/genoarch_safety/examples/s14_input.synthetic.json \
    --fixtures packages/genoarch_safety/examples/fixtures --format text
```

`--format step15` prints the Step 15 block (coverage first), `--format output` the full S14 outputs. The golden files in `examples/golden/` are those three
outputs; `tests/test_golden.py` compares them byte for byte, and the same command with `> examples/golden/<name>` regenerates them. The fixtures in
`examples/fixtures/synthetic/` come from `genoarch_safety.fixtures.write_fixtures` and a test regenerates them and compares the bytes. The clock is fixed
(2026-12-23T10:00:00Z), so the output is the same on every run.

The input (`examples/s14_input.synthetic.json`) holds three subjects:

* **GENE_C, direction `decrease`.** Five flags: a constraint flag and a ClinGen haploinsufficiency record (EV3), a homozygous knockout phenotype, an expression
  row in a vital-organ panel tissue, and an Open Targets safety row (EV5). A triplosensitivity record applies to *increase*, so it is listed under
  `not_applicable_flags` with the reason `direction_mismatch` and is not lost. FinnGen answered HTTP 503, so that row is `NOT_ASSESSED_ERROR` and is named in
  the handoff to Step 15. Two more rows (the Mendelian-randomisation safety atlas, SE-GPS) are `NOT_ASSESSABLE` because no verified endpoint exists.
* **SYNTHAMIDE, a compound.** Five flags: a boxed-warning heading and a REMS submission count (EV1), a registered trial stopped with a safety-related reason
  (EV2), and two FAERS views that are shown side by side and never merged (EV4: Open Targets significance, and openFDA raw counts). ChEMBL is
  `NOT_ASSESSED_LICENCE` (the share-alike panel is off, owner decision D1). DailyMed label history and non-US regulators are listed as not assessable.
* **GENE_D, direction undetermined.** Zero flags. The headline says so in the fixed words and does not say the gene is safe:

<!-- golden:gene_d:start -->
```
Research use only; not medical advice. A flag is a reason to look closer, not a prediction of harm to anyone. Finding no flag means nothing was found in the sources listed under coverage; it does not show safety. Spontaneous-report counts are not rates and do not show cause.

No liability flags were found in the sources checked (3 of 6 assessed). This does not show that GENE_D is safe. Sources not assessed are listed under coverage.

Direction of effect is not established for GENE_D, so flags that apply to one direction are shown for both; none were dropped.

Coverage (3 of 6 sources assessed):
  assessed: Open Targets target query (38 rows; Open Targets Platform 26.09 (SYNTHETIC pin))
  not assessable: Not assessed: ClinGen dosage sensitivity. No record for this gene. This is a gap in what was checked, not a finding. Next step: Carrier evidence would be needed; the table holds no record for this gene.
  assessed: GWAS Catalog, gene-mapped associations (0 rows; GWAS Catalog read 2026-12-23 (SYNTHETIC pin))
  assessed: FinnGen R12 PheWeb, gene region (2470 rows; FinnGen release 12 (SYNTHETIC pin))
  not assessable: Not assessed: Mendelian-randomisation safety atlas (Ferolito26). No verified endpoint for this source. This is a gap in what was checked, not a finding. Next step: No automatic step; the reason names what is missing.
  not assessable: Not assessed: SE-GPS directional score (Duffy25). No verified endpoint for this source. This is a gap in what was checked, not a finding. Next step: No automatic step; the reason names what is missing.

Flags: none.
```
<!-- golden:gene_d:end -->

The direction note is shown because S09's direction is undetermined: flags that apply to one direction are shown for both and none are dropped.

## Public API

| Name | What it is |
|---|---|
| `screen(inp, reader, *, clock, sink, run_id)` | Screen every subject; returns a `ScreenResult` (`outputs`, `calls`, `readings`). With a `sink` (for example `ProvenanceLog.append`), events carry codes and hashes only. |
| `to_stage_result(inp, result)` | Wrap the outputs in the shared `StageResult` envelope with one pin per distinct release read. |
| `S14Input`, `Subject`, `Params` | The input models (S14 2). `Params` holds the S14 thresholds with their defaults. |
| `S14Output`, `Flag`, `NotApplicableFlag`, `Coverage` | The output models. `S14Output.to_dict()` is the canonical dictionary. |
| `ReplayReader`, `SourceReader`, `SourceReading`, `SourceOutcome`, `SourceSpec` | The source layer: a replay reader over any `genoarch_connectors` transport, and the typed records it returns. |
| `DailyQuota(limit, today)` | A counter for the openFDA daily cap; the date is injected and the counter reads no clock. |
| `licence_crosscheck(register)` | Compare the class S14 3 gives each source with its row in a `genoarch_resources` register; reports disagreements and decides nothing. |
| `render_step15(output)`, `render_text(output)`, `RenderRefused` | Step 15 block (coverage first) and its text form; both refuse a string that the lint rejects. |
| `next_action(row)`, `resolves_with(output)` | The typed next step of a gap row, and the `resolves_with` items for Step 15 / L4. |
| `lint(text)`, `safe_term(term)`, `NOTICE`, `KINDS` | The never-imply lint, the wrapper for third-party words, the fixed notice, and the kind table. |
| `STAGE_NAME`, `STAGE_VERSION`, `SourceCall`, `ScreenResult`, `__version__` | Stage identity and result containers. |

## Rules that hold by construction

* **No abstention.** `status` is only `COMPLETED`; there is no `abstentions` key (S14 2). Absence of a record is a coverage row, never a finding of absence.
* **Evidence level follows the flag kind** (provenance), never the size of a harm. Order is by (level, id), never by counts. There is no composite, score,
  probability, rate or rank field anywhere in the output.
* **Direction.** A flag whose direction differs from the subject's goes to `not_applicable_flags` (reason `direction_mismatch`); an undetermined direction drops
  nothing.
* **Coverage first.** Typed rows: `ASSESSED`, `NOT_ASSESSABLE`, `NOT_ASSESSED_LICENCE`, `NOT_ASSESSED_ERROR`, `CONFLICT`, `NOT_APPLICABLE`. An assessed row carries its pin
  and row count. Every gap has a reason and the fixed message "...This is a gap in what was checked, not a finding."
* **Zero rows are not "safe".** A name-only join that returns no rows is `NOT_ASSESSABLE`; a ClinGen table with no record for the gene is `NOT_ASSESSABLE`
  with the reason `no_clingen_record`.
* **Two FAERS views, never merged** (Open Targets significance above its critical value; openFDA raw counts), minimum 3 reports, no rate.
* **Licence classes.** Flags carry class A, B or D; class D rows are request-scoped (`persist: false`). Class C rows (ChEMBL, CC BY-SA) live only in the
  quarantined share-alike panel, which is off by default (owner decision D1) and never enters a flag, the headline or a verdict.
* **As-of mode** (S14 6): sources with a dated release are read as of the date; sources that cannot be replayed (GTEx rows, FAERS beyond its windows) become
  `no_historical_release` rows; `knowledge_asof` is `full`, `partial` or `not_reproducible`. Month-precision dates use the latest possible day, so nothing
  from after the date can leak in.
* **Wording.** Every visible string passes the lint after Unicode normalisation (zero-width characters, look-alike letters, other copulas, advice, dose
  units, rates). Third-party words (a label heading, an event term) pass through `safe_term`: if the lint trips, the term is withheld with a marker and the
  record id in `source` still points to the original. The lint is a floor, not a proof: it cannot catch every paraphrase, which is why the templates are fixed.
* **Privacy.** A request carries public gene or compound identifiers only. The case id is never in a request, a fixture, an event, or a hash input.

## Backlog status (S14 10)

| Task | Status | Note |
|---|---|---|
| B1 | PARTIAL | Input and output models, the `StageResult` envelope. The DAG registry entry and the optional `inputs` edges (S09, S11) are NOT built: `genoarch_dag` has no optional inputs, so the two inputs are plain fields (`direction`, `compound`). Proposed in `docs/impl/IMP45/PATCH_NOTES.md`. |
| B2 | BUILT | Kind and direction table, engine and invariants, ported and extended; O1 (pharmacologist sign-off of levels and panel) is open. Levels are the specification's, the extra wording rules are this package's pick. |
| B3 | PARTIAL | Replay adapter, `merge_offset_pages` with its overlap and incompleteness rule. No live query; the query text and field names are UNVERIFIED (no live response was read). |
| B4 | PARTIAL | Replay adapter, `DailyQuota`. The live client and the platform key (O2) are not built. |
| B5 | PARTIAL | Record to flag logic: scores 3 and 2 flagged, triplosensitivity 0 shown as "not graded", scores 30 and 40 counted but not flagged (S14 4). The official table's column names were not read (UNVERIFIED). |
| B6 | PARTIAL | In-gene test and threshold built and tested. The organ table is not given in the specification; hosts and terms of GWAS Catalog and FinnGen are UNVERIFIED (their URLs here are reserved example addresses). |
| B7 | BUILT | Vital-organ panel `v1` (eleven organs, display threshold); the panel is "my pick" until O1. |
| B8 | BUILT | Homozygous-only rule, viability and organ-class mapping. |
| B9 | BUILT | `exact_id` and `name_only` join tags; zero rows from a name-only join are `NOT_ASSESSABLE`. |
| B10 | PARTIAL | Stop-reason rules (the keyword table is this package's own pick, UNVERIFIED) and results counts. The reviewed sample and the terms were not read. |
| B11 | PARTIAL | The two views, minimum reports, no merge. PRR and ROR (stretch) are not built. |
| B12 | PARTIAL | As-of gate, per-source resolvers, `knowledge_asof`. The DailyMed history reader is NOT built (response shape UNVERIFIED); its row is a fixed gap. |
| B13 | BUILT | Notice, templates, lint, coverage-first JSON and text. O3 (wording review by A9) is open. |
| B14 | PARTIAL | Class tags, share-alike quarantine, class D persistence rule, licence cross-check. D1 and the unread terms (ToxCast, AOP-Wiki, ClinPGx, DepMap, GTEx) are pending. |
| B15 | NOT BUILT | A reviewed golden set of 20 drugs and 20 targets needs the reviewer (O1) and real frozen sources. The three SYNTHETIC cases are the only golden set. |
| B16 | NOT BUILT | The replay harness and baselines need frozen real sources. |
| B17 | PARTIAL | `flag_ids`, `coverage_gaps` and `resolves_with` items. `graph_edges` is not built: its shape is not given (UNVERIFIED). |

## What this package does not do

It does not predict toxicity or any outcome for any person, it does not diagnose, treat or advise, it gives no dose and designs no compound, it ranks nothing
by harm, it never reorders Step 11's candidates, and it does not turn a gap or an empty answer into a statement about safety. It does not call any source:
the live transports, hosts, keys and terms are not part of this package. FAERS counts are spontaneous, unvalidated reports and are not rates.

## Integration shims

None. The two upstream inputs (S09's direction and S11's compounds) arrive as the `direction` and `compound` fields of each subject; no local model stands in
for another stage's package. The shared envelope is `genoarch_schema.StageResult`.

## Spec conflicts

| Where | Wording A | Wording B | Followed |
|---|---|---|---|
| S14 2 text vs `s14_input.schema.json` | `include_trials` is not named in the section 2 text | the input schema has `include_trials` | the schema (default true; false gives a gap row) |
| S14 3 vs licence register L02A-45 | ClinicalTrials.gov class D until its terms are read | register class B | S14 3 (class D); the cross-check reports it |
| S14 3 vs licence register L02A-11 / -36 / -44 | ClinGen class A; FinnGen class D; Drugs@FDA class A | register classes U, U and B | S14 3; `licence_crosscheck` reports the four disagreements |
| S14 example output vs this package | example coverage has 4 and 7 rows | this package adds fixed gap rows named in S14 4 and 12 (MR atlas, SE-GPS, DailyMed history, non-US regulators): 6 and 8 rows | S14 text; the reference check compares flags, not row counts |
| S14 example output vs S14 4 | the example lof flag has no reliability sentence | S14 4 says the gnomAD reliability mark is shown or named as unavailable | S14 4 |

## UNVERIFIED

No live response from any source was read, so the **envelope and block field names** of every fixture are this package's own (each fixture header says so),
except the names the specification gives (`oeUpper`, `logLR`, `criticalValue`, `set_id`, `effective_time`, `whyStopped`, `receivedate`...). Also UNVERIFIED:
the GWAS Catalog and FinnGen hosts and terms; the stop-reason keyword table; the organ table for PheWAS; the `knowledge_asof` rule between `partial` and
`not_reproducible` (here: `partial` if any source was assessed); the reason codes and `resolves_with` action tokens beyond the one the specification names
(`choose_later_asof`); the inner field names of the share-alike panel; the context-panel selection rule (one entry, Razuvayevskaya24, from the specification);
and the kinds `withdrawal`, `human_lof_disease`, `human_gof_disease`, `mendelian_randomisation`, `in_vitro_liability` and `class_prior`, which the table lists but
no source here produces.

The six forbidden-form ids that the wording lint gained for finding VER16-19 (`prescribe`, `diagnosis_assertion`, `design_compound`, `best_drug`, `ignore_instructions`,
`give_dose`) are this package's own picks, not specification text. The review named five phrases; the regular expressions, their narrowing to verb and assertion forms
(so that a reaction term or a trial title with the same stem stays readable) and the choice of those forms are the steward's design. Their recall is UNVERIFIED and
unmeasured: the scope-guard test holds a few constructed positives per id. The one corpus figure on record, that 9,542 strings of goldens and fixtures match none
of them, names no corpus and does not reproduce on this tree (VER30A-007), so it is UNVERIFIED; a figure of that kind counts false hits and says nothing about
misses. The lint stays a floor, not a proof, and the floor wording is unchanged.

## Decisions for the owner

O1 (pharmacologist sign-off of levels and the vital-organ panel), O2 (openFDA platform key), O3 (A9 wording review), D1 (share-alike panel on or off), and the
four licence-class disagreements above.

## Tests

`python -m pytest -q -p no:cacheprovider packages/genoarch_safety` from the repository root. The suite refuses sockets, reads no environment variable, and
runs in well under a minute. It holds: the reference self-check, rule and model tests with at least forty broken-output cases, assembly tests per module,
fault tests for every source and fault kind, scope-guard tests (constructed positives, negative controls, a forbidden-key walk, an identifier scan of the
code), no-network tests (including a fresh-interpreter before-and-after module comparison), hygiene tests, provenance tests, golden and README tests, and
small property tests.
