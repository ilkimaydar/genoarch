# genoarch_svcnv_ext

Leftovers of two specifications, built offline and deterministically under the specs' recommended defaults: **S20** (structural variants, copy number, repeats) and **SX3** (case lookup, limits view, hypothesis ledger).
Research use only: output is research triage from supplied tables and fixtures, never a diagnosis, clinical advice or a treatment recommendation. Every table, fixture and example here is **synthetic**.

These tasks were left out of the first build (`genoarch_svcnv`, `genoarch_casebook`) by the task selection rule because the specs flag them OWNER or LICENCE. They are built here under each spec's default, and every
output says so: the rows under `default_assumed` carry the label `DEFAULT_ASSUMED` and the decision id. No owner has answered any decision. Each decision sits in one frozen object, `DecisionSettings`; a test per decision
shows that another value changes the output (the label then reads `NON_DEFAULT_ASSUMED`, still not an owner record). LICENCE-flagged sources stay UNVERIFIED and are read from fixtures only.

## Tasks

| Task | Status | Module | Decision (default, label DEFAULT_ASSUMED) |
|---|---|---|---|
| S20-03 contract edits S03 to S06 | PARTIAL: pure functions on stand-in shapes; the real packages are not edited | `contract_edits` | D-S20-6 `approved_one_amendment` |
| S20-06 gene models, NMD rule, gene counts | PARTIAL: fixture only; the NMD reading is the last-exon rule alone (the spec states no other) | `gene_models` | OD-031 `class_d_until_read` |
| S20-07 snapshots and as-of index | PARTIAL: manifests and digests; fetching is injected, nothing is downloaded | `snapshots` | D-S20-1 `digest_only`, O3 `none` |
| S20-10 gnomAD-SV client, frequency states | PARTIAL: replay client only; the query text is a stand-in | `gnomad_sv` | O3 `none` |
| S20-13 repeat module | PARTIAL: simplified caller shape; no ExpansionHunter or STRling file reader | `repeats` | D-S20-4 `import_only` |
| S20-14 licence gate, AnnotSV E3 path | BUILT as verdicts and a plan; nothing is run | `licence` | D-S20-2, D-S20-3, D-S20-5 `import_only` or `excluded` |
| SX3-01 closed list, message rows, A10 entries | PARTIAL: proposals for the SI1 register; no register edit | `shared` | SX3-D4 `add_now` |
| SX3-03 corpus index builder with pin | PARTIAL: fixture reader; the real Store layout was not read | `corpus_store` | SX3-D3 `browser_local` |
| SX3-19 registry candidate worker | PARTIAL: replay adapters over stand-in response shapes | `registry_worker` | none (LICENCE reading open) |
| SX3-21 withdrawal tombstone, retention class | PARTIAL: tombstones and a retained view; no physical erasure | `withdrawal` | SX3-D6 `tombstone_keep_month_and_outcome_class` |

## Run the worked example

The package imports its siblings, which are found through `conftest.py` in the tests. Outside pytest, name them on `PYTHONPATH` (from the repository root):

```
P=packages; PYTHONPATH=$P/genoarch_svcnv_ext:$P/genoarch_schema:$P/genoarch_prov:$P/genoarch_dag:$P/genoarch_interop:$P/genoarch_connectors:$P/genoarch_svcnv:$P/genoarch_casebook \
  python -m genoarch_svcnv_ext
```

It reads `examples/mane_like_genes.synthetic.tsv`, `repeat_catalogue.synthetic.json`, `repeat_calls.synthetic.json` and `store_cases.synthetic.json` (each starts with `SYNTHETIC, not a real person` or carries
`synthetic_notice`) and prints the JSON kept byte for byte in `examples/golden/worked_example.json`: the genes under an invented 180 kb loss (all four removed whole, the Section 3 count 4, points 0), the repeat locus
whose allele of 44 repeats is above the invented threshold of 40 (`needs_confirmation: true`; two loci that do not match the phenotype are counted, not named; one call has no catalogue row; one malformed call is dropped),
and the corpus pin (two of three cases kept; the excluded feature, age, sex and free text are dropped and counted). Tests: `python -m pytest -q -p no:cacheprovider packages/genoarch_svcnv_ext`.

## Public API (importable names; see `__all__`)

| Area | Names |
|---|---|
| Decisions | `DecisionSettings`, `DEFAULT_SETTINGS`, `DECISION_SPECS`, `stamp_output` |
| Genes | `read_gene_models`, `overlap_report`, `nmd_effect`, `protein_coding_count`, `section3_points` |
| Snapshots | `take_snapshot`, `SnapshotIndex`, `thin_gnomad_sv_sites` |
| gnomAD-SV | `GnomadSvRegion`, `replay_fixture`, `prefetch_frequencies` |
| Licence | `require_licence`, `tool_route`, `annotsv_e3_plan`, `LicenceDenied` |
| Repeats | `load_loci`, `parse_repeat_calls`, `repeat_status`, `assess_repeats`, `str_distribution` |
| Contract edits | `exclusion_reason`, `relabel_hemizygous`, `gate_suggested_evidence`, `admits_variant_id`, `read_resolves_with`, `s06_variant_entry`, `event_verdict` |
| SX3 | `resolves_with_members`, `si1_message_rows`, `a10_entries`, `build_corpus`, `write_derived_index`, `suggest_from_registry`, `ConnectorStatusSource`, `withdrawal_plan`, `apply_withdrawal`, `retained_view` |

## What this does not do

- It runs no tool, opens no connection, downloads nothing, accepts no terms, signs nothing and records no decision. A route verdict is an answer, never an action (`executes` is always false).
- It does not read real ClinGen, gnomAD, MANE, STRchive, openFDA, ClinicalTrials.gov or Phenopacket Store data: the real layouts and the licence terms were not read in this build (UNVERIFIED).
- It does not call a variant class from a repeat length: a size inside a bound is a status word with `needs_confirmation`, and absence from a table is never reported as rarity or as safety.
- The S02 to S06 and A10 packages are not edited; the changes they need are proposed diffs in `docs/impl/IMP75/PATCH_NOTES.md`.
- Physical erasure after a consent withdrawal is not done; `retained_view` says what a purge job would keep.
- `read_store_cases` refuses a store with a missing key or a wrong type with a `StoreError` that names the rule (never the data), and `build_corpus` refuses a build in which no case keeps a usable term (VER23-026).
- `withdrawal_plan`, `retained_view` and `apply_withdrawal` refuse an empty case reference, and the first two refuse entries that are not ledger entries, with a `WithdrawalError` whose `code` is one of `WITHDRAWAL_CODES` (VER23-022); the message never repeats a value.
- Outside this package's pool and not touched: S20-11 (UI), S20-15 and S20-16 (model run on the owner's compute), and the SX3 tasks other than 01, 03, 19 and 21 beyond what `genoarch_casebook` holds.

## UNVERIFIED and PICK values

The caller-file shape and the `disease_hpo` field of the repeat module, its gap rule and call cap; the gnomAD query text and the openFDA and ClinicalTrials.gov response shapes and identifier patterns; the retention periods
other than the 30 days quoted for C2; the 50-nucleotide NMD boundary rule (not applied: only the last-exon reading of the S20 reference script); the event-id type spelling (three capitals) and the S05 id pattern stand-in.
Each is marked in the module docstring that uses it. The three refusal codes of the withdrawal plan, `CASE_REF_INVALID`, `ENTRIES_INVALID` and `ENTRY_INVALID` (VER23-022), are this
package's own picks, UNVERIFIED: no specification names them; a note of register row OWN05-345 (column v4_note) lists them.

## Integration shims

`S05` id pattern (`contract_edits.SNV_ID_PATTERN`), the S03 model entries and hand-off items, the S04 suggestion item, the S06 `variants[]` entry and the repeat caller file are stand-ins named after their stage; the real
packages were not read for their field shapes. `genoarch_casebook` and `genoarch_svcnv` are imported, never copied; `genoarch_connectors` carries the replay transport.
