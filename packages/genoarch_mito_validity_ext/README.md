# genoarch_mito_validity_ext

SYNTHETIC, not a real person: every table, gene, record and number in the example of this package is invented.

Research use only. This package gives research triage for a person to read. It computes no points, uses no language model and makes no decision about any person;
every outward step is a draft. It extends `genoarch_mito_validity` (sub-steps 4a, 4c and 4d of the pathogenicity step, built in the earlier round) for the backlog
tasks SB3-04, 05, 06, 08, 10, 11, 12 and 14 of `SB3 - Pathogenicity sub-steps 4a 4c 4d`. Nothing here opens a connection, reads a clock or the environment on import,
or runs a model. The tests run offline; the socket of every test is closed.

## Tasks

| Task | Status | Where | Note |
|---|---|---|---|
| SB3-04 pinned tables | PARTIAL | `pins` | Readers for fixtures of the four tables, pins with digests, licence classes, as-of states. No real table was read. OWNER and LICENCE flagged. |
| SB3-05 S04 hook | PARTIAL | `hook` | Hook request, entry forms, combining under an injected table, admission dry run. Default: no chrM frequency source (SB3-D2). |
| SB3-06 edits to other files | PARTIAL (proposals only, nothing edited) | `edits`, `docs/impl/IMP63/PATCH_NOTES.md` | Edits stay proposals (SB3-D1); the table with anchors is rendered to PATCH_NOTES.md. |
| SB3-08 GenCC pin, open-only | PARTIAL | `gencc` | Open-only filter, pair store, dosage through the S20 snapshot, guards. LICENCE flagged. |
| SB3-10 consumers | PARTIAL | `consumers` | Flag display, gate hint, S05 and S08 views, cross-check with the shipped 9d gate. |
| SB3-11 clients | PARTIAL | `clients` | Limiter, back-off, cache, Europe PMC, PubMed ids and Crossref clients over injected transports. |
| SB3-12 text mining | PARTIAL | `textmining` | Name forms (also `mt_target`, which gives the 4d engine an HGVS name for a chrM id), normalised mentions and adapters that stay off until terms are read (SB3-D7). LICENCE flagged. |
| SB3-14 literature views | BUILT_IN_R12, plus views | `views4d` | The 4d engine is in the base package; only the reader views and the no-model rule are added here. |

## Run

From the repository root: `python3 -m pytest -q -p no:cacheprovider packages/genoarch_mito_validity_ext`. To rebuild the example:
`python3 packages/genoarch_mito_validity_ext/examples/build_example.py` (a test checks that the committed files equal its output).

The snippet below needs the sibling packages on the path (the tests need none of this: their `conftest.py` sets it). From the repository root, save it as
`snippet.py` and run it with:

    PYTHONPATH=packages/genoarch_mito_validity_ext:packages/genoarch_schema:packages/genoarch_prov:packages/genoarch_interop:packages/genoarch_resources:packages/genoarch_connectors:packages/genoarch_mito_validity:packages/genoarch_svcnv:packages/genoarch_evidence:packages/genoarch_target:packages/genoarch_curation:packages/genoarch_reconcile \
        python3 snippet.py

```python
import genoarch_mito_validity_ext as ext

print(ext.hint_for_state("CONFLICT"))
print(ext.mt_forms("MT-3243-A-G"))
print(ext.DEFAULT_SETTINGS.freq_source)
```

## Worked example (walk-through)

Inputs are in `examples/`: three fixture tables whose first line is `SYNTHETIC, not a real person` and `synthetic_case.json` with the top-level key `synthetic_notice`.
The output is `synthetic_case.golden.json`, byte-stable.

1. Pins (SB3-04). The three tables read to gnomad_v3.1_mtdna (3 rows, class D), rcrs_annotation (3 rows, class D), mitomap (2 rows, class B). The frequency table is read but, under the default, not used.
   The synthetic annotation is not the rCRS one, and `check_rcrs_annotation` says so (4 problems named).
2. 4a hook (SB3-05). Verdict `partial` over 6 variants and deletions. With the default, PM2, BA1 and BS1 are entered by a person.
   Switching the one setting `freq_source` to `gnomad_v3.1` gives another output digest. Without a combining table every variant gets `COMBINING_TABLE_NOT_SUPPLIED`;
   with the toy SYNTHETIC table a variant with one counted strong item gets the toy tier `toy_upper`. The toy table is not the published standard.
3. 4c resolver (SB3-08, SB3-10). Verdict `complete`. The open-only step dropped the submitter `SYN_PANELAPP_LIKE` (7 rows in, 6 kept).
   States: GENE_A CONFLICT, GENE_B OK, GENE_C UNKNOWN, GENE_D UNGRADED, GENE_E UNKNOWN, GENE_X1 LIMITED_OR_BELOW. GENE_E is UNKNOWN because its only row came from a restricted submitter; with `open_only` off it would be OK.
   An empty table gives the abstention `GENCC_TABLE_EMPTY`.
4. Checks. 11 lines; the last two read: `OPEN_FINDING VER12-018_exact_after_newest_archive  8 dates later than the newest archive pin are labelled exact; the base package is not changed here` and `11 checks, 0 failed, 1 open findings`. The open finding is VER12-018, reported and not fixed.
5. 4d clients and views (SB3-11, SB3-14). Statuses {"PMID:9000001": "retracted", "PMID:9000002": "corrected", "PMID:9000003": "clear", "PMID:9000004": "unchecked"}; 4 requests were sent, 1 ledger row (E1), pauses [1.0, 1.0] seconds,
   A8 findings []. S05 gets the reading list (4 items) and no counts; S08 gets 0 accepted items.

## Public API

<!-- api:start -->
| Name | Kind | Module | What it is |
|---|---|---|---|
| `AdmissionRow` | class | hook | Whether the shipped S04 package would take one person-entered item as written, and the refusal code when it would not. |
| `AssumptionRow` | class | assumed | One decision that shaped an output |
| `BACKOFF_SECONDS` | constant | settings | Waits after a rate limit: 2, 4, 8, 16 and 16 seconds. |
| `CROSSREF_POLICY` | constant | settings | Adapter policy of the Crossref adapter (terms UNVERIFIED). |
| `CandidateRow` | class | views4d | A candidate label for one record |
| `CheckRow` | class | checks | One line of a check run |
| `ClassifyResult` | class | hook | The combination for one variant |
| `Clause` | class | hook | One condition of a combining row |
| `CombiningRow` | class | hook | One way to reach a tier |
| `CombiningTable` | class | hook | A combining table supplied by the caller. |
| `CountEntry` | class | views4d | One count read from a text. |
| `CountedItem` | class | hook | One criterion that counts in a combination |
| `CrossCheck` | class | consumers | The hint of this package next to the gate of the shipped 9d for one gene-disease pair. |
| `CrossrefNotice` | class | clients | One `updated-by` entry |
| `CrossrefStatusClient` | class | clients | Looks up the notices of a DOI through a transport, with a cache of the answers that were read and back-off on a rate limit. |
| `CrossrefStatusResult` | class | clients | The notices of one work. |
| `CrossrefWorks` | class | clients | `GET /works/{DOI}` |
| `DECISIONS` | constant | settings | The nine owner decisions of SB3 with their recommended defaults and settings fields. |
| `DEFAULT_INTERVALS` | constant | settings | Minimum seconds between two requests per host. |
| `DEFAULT_SETTINGS` | constant | assumed | The recommended defaults in one frozen settings object. |
| `DEPENDENCIES` | constant | settings | Open review findings this package depends on. |
| `EDITS` | constant | settings | The proposed edits to other files, all proposed_only. |
| `EntryForm` | class | hook | The form for one person-entered criterion. |
| `EuropePmcSource` | class | clients | A `LiteratureSource` over Europe PMC. |
| `Ext4aResult` | class | hook | The 4a output under recorded defaults, with the hook request, the entry forms, the assumption rows and a digest of the whole body. |
| `ExtValidityResult` | class | gencc | The 4c output under recorded defaults. |
| `FORBIDDEN_PATTERNS` | constant | settings | The word patterns the scope guard keeps out of every output. |
| `FindingDependency` | class | edits | An open review finding this package depends on, what this package does about it and what stays open. |
| `FlagDisplay` | class | consumers | What S04 shows beside a variant of this gene |
| `FormField` | class | hook | One field of a person-entry form |
| `G4View` | class | views4d | The 4d view for 4g |
| `GateHint` | class | consumers | A hint for 9d. |
| `GroupCount` | class | views4d | A count of one group of reports about the same cases (D4Count shape of the curation step). |
| `HINT_TO_GATE` | constant | settings | Map from a gate hint to the 9d gate word. |
| `InputRefused` | class | _base | An input that does not fit a model. |
| `LABEL` | constant | settings | The label DEFAULT_ASSUMED. |
| `LICENCE` | constant | settings | Licence class and status per pinned table, from the register wording. |
| `LedgerRow` | class | clients | One request that was sent |
| `MatchReport` | class | textmining | Which forms were found as whole names in one text, and the route |
| `MentionsResult` | class | textmining | The mentions read from one response. |
| `MitomapBeside` | class | pins | A mitochondrial gene with its MITOMAP status and its GenCC state side by side. |
| `NOTICE` | constant | settings | The research-use notice every output carries. |
| `NOT_DEFAULT` | constant | settings | The label of a value that is not the recommended default. |
| `NO_HEADLINE_STATES` | constant | settings | States for which no single tier is shown. |
| `NormalisedMention` | class | textmining | One mention of a gene, a variant or a disease in one record, as a text-mining service would give it once mapped onto this shape (U |
| `NoveltyRow` | class | consumers | What S08's novelty test reads |
| `OWNER_ITEMS` | constant | settings | Decisions that stay with the owner. |
| `OpenOnlyReport` | class | gencc | What the open-only step did |
| `PUBTATOR_POLICY` | constant | settings | Adapter policy of the PubTator 3 adapter (terms UNVERIFIED). |
| `PacedTransport` | class | clients | Wraps a transport |
| `PairStore` | class | gencc | The rows of one pinned table grouped by (gene, disease, mode of inheritance). |
| `PairSummary` | class | gencc | One gene-disease-inheritance pair with every assertion counted, the raw terms, the state and the lowest graded tier (the headline) |
| `PinnedTable` | class | pins | Identity of one pinned table |
| `PmidHits` | class | clients | What a PubMed search returned |
| `ProposedEdit` | class | edits | One proposed edit |
| `PubMedPmidSource` | class | clients | PubMed esearch for ids, `tool=udp-research` and no contact address (set by the connectors). |
| `PubTatorSearch` | class | textmining | A gene search request for PubTator 3. |
| `ReadingEntry` | class | views4d | One line of the reading list as S05 sees it. |
| `RequestLimiter` | class | clients | Keeps at least `min_interval_s` between two calls of `wait`. |
| `RequestLog` | class | clients | The ledger rows of a run and counters for what the clients dropped or could not read. |
| `S04ChrmRequest` | class | hook | The hook payload |
| `S05Link` | class | consumers | One row for S05's gene-to-disease table |
| `S05View` | class | views4d | The 4d view for S05 |
| `S08View` | class | views4d | The 4d view for S08 |
| `STATE_TO_HINT` | constant | settings | Map from a pair state to a gate hint. |
| `SYNTHETIC_HEADER` | constant | settings | The first line of every fixture and example input. |
| `Settings` | class | assumed | The recommended defaults, one field per decision. |
| `TableError` | class | pins | A pinned table that cannot be read. |
| `UNVERIFIED` | constant | settings | The word used wherever a fact was not read in this work. |
| `VariantRequest` | class | hook | What classify needs for one chrM variant. |
| `a8_findings` | function | clients | Acceptance test A8 over the requests that actually left |
| `admission_dry_run` | function | hook | Run `genoarch_evidence.screen_user_evidence` over items shaped like its input (variant, code, strength, citation, as_of, origin, a |
| `all_forms` | function | textmining | Every form to look for |
| `apply_mentions` | function | textmining | Records with `match_basis` raised where a normalised variant mention names one of `variant_ids` |
| `as_of_note` | function | views4d | One line saying which date the literature view was built for |
| `asof_harness` | function | checks | A4 over a list of dates. |
| `assumption_rows` | function | assumed | One row per requested decision, in id order. |
| `check_date` | function | _base | None passes |
| `check_gencc_rows` | function | checks | A3 on a table |
| `check_levels` | function | checks | The gene-wide conflict levels for each gene in `expected`, from the base package's own function. |
| `check_rcrs_annotation` | function | pins | Problems with a gene annotation that is meant to be the rCRS one |
| `classify_chrm` | function | hook | Combine the counted criteria of one variant under `table` |
| `crosscheck_9d` | function | consumers | Run `genoarch_target`'s validity gate on the 4c output and compare it with the hint for the same pair (a pair with no row is UNKNO |
| `direction_of` | function | hook | `pathogenic` for codes that start with P (PVS1, PS, PM, PP), `benign` for BA, BS and BP. |
| `dosage_asof` | function | gencc | The snapshot for an as-of date |
| `dosage_from_s20` | function | gencc | The one dosage snapshot of a run, read through the S20 resolver's snapshot (SB3-08, S20-07) |
| `entry_forms` | function | hook | One form per distinct code, sorted. |
| `europe_pmc_query` | function | clients | The query text |
| `filter_open_only` | function | gencc | Rows with the restricted submitters left out when `settings.open_only` is true (SB3-D3), and the report. |
| `flag_display` | function | consumers | The flag as S04 shows it. |
| `for_4g` | function | views4d | Candidate labels and group counts for the curation step. |
| `for_s05` | function | views4d | The reading list for S05. |
| `for_s08` | function | views4d | Accepted items only |
| `gate_hint` | function | consumers | The hint for the gene's worst pair under `settings.gate_mapping` |
| `hint_for_state` | function | consumers | (hint, reason) for one state. |
| `make_literature_source` | function | clients | The source `run_4d` takes |
| `match_text` | function | textmining | The forms that occur in `text` as whole names (`find_forms` of the base package). |
| `missing_from` | function | clients | PubMed ids that the dated records do not hold |
| `mitomap_beside` | function | pins | One entry per gene name, in the order given. |
| `mt_forms` | function | textmining | Forms of a chrM id `MT-<pos>-<ref>-<alt>` |
| `mt_target` | function | textmining | A 4d target for a chrM id, with the variant written as HGVS `m.<pos><ref>><alt>`. |
| `no_model_attestation` | function | views4d | What 4d does and does not use (SB3-D8) |
| `parse_litvar_fixture` | function | textmining | Mentions from a LitVar 2 fixture in the normalised shape. |
| `pin_asof` | function | pins | `current` without an as-of date |
| `read_frequency_tsv` | function | pins | Allele counts per `MT-<pos>-<ref>-<alt>` (columns `variant_id`, `ac`) as the `FrequencyTable` that `run_4a` reads, plus the pin. |
| `read_gene_annotation_tsv` | function | pins | The rCRS gene annotation (columns `name`, `start`, `end`, `kind`) as `GeneSpan` entries, plus the pin. |
| `read_haplogroup_markers_tsv` | function | pins | Marker variants per haplogroup (columns `haplogroup`, `variant_id`), the shape of `S4aInput.haplogroup_markers`, plus the pin (a M |
| `read_mitomap_status_tsv` | function | pins | MITOMAP status per mitochondrial gene (columns `gene`, `status` |
| `render_checks` | function | checks | The check lines as text, one per check, with a final count line. |
| `render_patch_notes` | function | edits | The text of `docs/impl/IMP63/PATCH_NOTES.md`. |
| `resolve_validity` | function | gencc | Run the 4c resolver on one pinned table after the open-only step (SB3-D3), with two guards the resolver lacks (review finding VER1 |
| `routing_table` | function | hook | The criterion routes of the transcribed ruleset (not applicable, automated, person-entered) as plain rows, for a person to diff ag |
| `run_4a_default` | function | hook | Run 4a under `settings` (SB3-D2 |
| `run_checks` | function | checks | A3, the levels, A4 and one run of the resolver (which must not abstain on a non-empty table and gene list). |
| `s05_links` | function | consumers | The reader switch for S05 |
| `s08_novelty_rows` | function | consumers | One row per gene, in output order. |
| `spread_dates` | function | checks | `n` dates from `first` to `last`, evenly spaced and always including both ends. |
| `stamp` | function | _base | SHA-256 of a body, the digest every output carries (the one hashing rule of `genoarch_mito_validity`). |
| `synthetic_replay` | function | clients | A replay transport from (adapter name, request, status, JSON body) entries, every fixture marked SYNTHETIC. |
| `to_9d_input` | function | consumers | The 4c output in the words the 9d shim accepts. |
| `to_d4_dicts` | function | views4d | The group counts as the plain dicts the curation shim reads (`{group, count, status}`). |
| `to_literature_record` | function | clients | A 4d record from a Europe PMC record, or None when it cannot be one |
| `to_resource_pin` | function | pins | The `genoarch_resources.Pin` of the table |
| `validate_input` | function | _base | `model.model_validate(data)` |
| `with_backoff` | function | clients | Run `call` |
| `wording_hits` | function | _base | Paths of strings (dictionary keys included) that hold a forbidden word. |
<!-- api:end -->

## DEFAULT_ASSUMED decisions

Every recommended default of SB3 is one field of `Settings`; an output that depends on one carries an assumption row labelled DEFAULT_ASSUMED, or NOT_DEFAULT when
the value differs. A test per decision shows that another value changes the output.

| Decision | Topic | Recommended default | Settings field |
|---|---|---|---|
| SB3-D1 | scope of 4a and edits to other specifications | edits to other specifications stay proposals (PATCH_NOTES); 4a is retitled in the proposal only | `edits_applied` |
| SB3-D2 | mtDNA frequency source | gnomAD v3.1 with FREQ_SOURCE_DEVIATION only after O3 is settled; until then PM2, BA1 and BS1 are person-entered | `freq_source` |
| SB3-D3 | ClinGen and PanelApp terms | open_only runs drop PanelApp-submitted GenCC rows until counsel rules on L02A-13 | `open_only` |
| SB3-D4 | gate semantics | Step 4 flags only; 9d holds on CONFLICT and LIMITED_OR_BELOW and gives a notice on UNKNOWN | `gate_mapping` |
| SB3-D5 | placement of 4d | a Step 4 sub-step with an interface that Steps 5 and 8 call; S05 gets the reading list, not counts | `s05_receives` |
| SB3-D6 | literature egress | E1 for genes; E2 per run with a ledger row; no phenotype or free text ever | `variant_egress` |
| SB3-D7 | text-mining services | PubTator 3 and LitVar 2 only after a person reads terms and endpoints; other portals are link-outs | `text_mining_terms_read` |
| SB3-D8 | language models | none in matching, counting or labels in v1 | `language_model` |
| SB3-D9 | library gap | the library owner adds the ten missing records; until then they are cited by DOI only | `library_gap` |

## Codes added here

COMBINING_TABLE_NOT_SUPPLIED (no table was injected, so criteria are counted and not combined), GENES_MISSING and GENCC_TABLE_EMPTY (raised here before the resolver runs, so the open-only step is covered too; the base resolver
abstains with the same two codes for an empty gene list or table since the VER12-015 fix of IMP85), DOSAGE_ASOF_REFUSED (no dosage snapshot on or before the date). The base package's codes are unchanged.

## Integration shims

- The combining step is a shim: `CombiningTable` and `classify_chrm` take a table the caller supplies. The published 2015 combining rules were not found in any plan file read for this work, so none ships (the shipped S04 package says the same for its reserved name).
- `to_9d_input` is a shim: it maps the as-of word `current` to `exact` for the 9d package.
- `NormalisedMention` is this package's own shape for text-mining output; the mapping from a real response is UNVERIFIED.
- The Crossref adapter is this package's own, because the connectors package has none.

## Note on chrM ids in 4d

The base package has no name forms for an id of the form `MT-<pos>-<ref>-<alt>`: a 4d target built from the id alone matches no text. `mt_target(gene, variant_id)` writes the variant as HGVS (`m.<pos><ref>><alt>`), which the base engine does match, and `all_forms` adds the other written forms for the query.

## Spec conflicts

| File and section | Wording A | Wording B |
|---|---|---|
| SB3 section 2 (S4cOutput) and `genoarch_target` models | the 4c pair as-of word is `exact`, `approximate` or `refused` | the base 4c output also uses `current` when no date is asked |
| SB3 section 4a and `genoarch_evidence` engine | combine under `acmg2015_combining` | the shipped S04 accepts only `tavtigian2020_points@1` and reserves the other name |
| SB3 section 4c Flag and the base 4c output | a CONFLICT pair shows no single tier | the base output still carries the headline `Limited` for it (VER12-014) |

## UNVERIFIED

Column names of the real tables (set through `column_map`), the real GenCC submitter strings, the PubTator 3 and LitVar 2 endpoints, terms and response shapes, the date field of a
Crossref notice, the full list of notice types, the NCBI policy for the rCRS annotation, the Europe PMC query syntax beyond a quoted gene, the real `ac` values of gnomAD v3.1,
and every threshold marked as the specification's own pick.

## What this does not do

It reads no real table, calls no service and runs no model. It does not combine criteria without a table a person supplied. It does not turn a missing row into a statement
about a gene: absence from a table is not evidence either way. Counts read from text stay unconfirmed until a person confirms them. Candidate labels are leads to read, not codes
that were applied. Edits to other files are proposals in `docs/impl/IMP63/PATCH_NOTES.md`.

## Dependencies on open review findings

See `docs/impl/IMP63/PATCH_NOTES.md`, section C. In short: VER12-012, 014, 015, 016, 017, 018 and 019 (the base package), VER13-012 (S05 variant ids) and VER16-01 (9d models).
Four are mitigated or tested here without touching the base package (014 by `flag_display`, 015 by the guards, 016 by `validate_input`, 017 by boundary tests); 018 is reported as an open finding by the A4 harness; 012 stays open for the owner.
