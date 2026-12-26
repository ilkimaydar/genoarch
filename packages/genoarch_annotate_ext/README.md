# genoarch_annotate_ext

Annotation leftovers of Step 3 (S03 and sub-steps 3b and 3c), built on `genoarch_annotate` by import. **Research use only.** Nothing here is a diagnosis or clinical advice. Every example,
fixture and golden file is **SYNTHETIC** (invented sequences, genes, panels and counts; no real person). Version 0.1.0. Round 13 task R13-12.

These are the tasks that the Round 12 build left out because an owner decision or a licence flag stood in the way. Each is built under the **recommended default** of the decision that
governs it, and each output says so in a `default_assumed` block (decision id, question, recommended default, the value used, source) with the label `DEFAULT_ASSUMED`. When a caller
passes a value that is not the default, the label reads `OWNER_VALUE_NOT_THE_DEFAULT` instead. Sources under a licence flag are read **from replay fixtures only** and stay UNVERIFIED:
there is no network, no download, no account, no key and no model run anywhere in this package.

## Run it

No installation step is needed beyond the sibling packages on the path. From `packages/genoarch_annotate_ext` (Python 3.10 or newer, no network, no environment variable):

```
export PYTHONPATH=.:../genoarch_annotate:../genoarch_connectors:../genoarch_gov:../genoarch_interop:../genoarch_prov:../genoarch_schema
python -m genoarch_annotate_ext lanes   examples/lanes_input.synthetic.json     # output equals examples/lanes.golden.json
python -m genoarch_annotate_ext tiering examples/tiering_input.synthetic.json   # output equals examples/tiering.golden.json
python -m genoarch_annotate_ext gnomad  examples/gnomad_input.synthetic.json    # output equals examples/gnomad.golden.json
python -m pytest -q -p no:cacheprovider tests
```

`conftest.py` puts the sibling packages on the path too, so `pytest` alone works from this folder. The test run refuses sockets with its own exception class (`GENOARCH_ALLOW_NETWORK=1`
lifts that for a person who wants it; nothing here needs it).

## Worked example (SYNTHETIC)

**1. Service and registry lanes (SB2-08, SB2-09).** `examples/lanes_input.synthetic.json` holds the SYNTHETIC reference of the SB2 examples and seven strings from its 42 cases. The
example switches the service lane **on** (the recommended default is off), so its SB2-D1 label says `OWNER_VALUE_NOT_THE_DEFAULT`; the registry stays at its default. The worker and the
registry are tables, not services. The command prints (excerpt of `lanes.golden.json`):

```
B01  VALID       []                                         lane L   offline, as in Round 12
B17  VALID       [HGVS_VIA_SERVICE]                         lane S   a string outside the pinned set; the answer 91-34-C-T was re-checked against the pinned genome
B18  UNRESOLVED  [HGVS_NOT_PINNED, HGVS_SERVICE_DISAGREES] lane L   the answer 91-34-G-T disagrees with the pinned genome, so it was dropped
B19  UNRESOLVED  [HGVS_NOT_PINNED, HGVS_SERVICE_NO_ANSWER] lane L   the worker was silent
lane_counts: service_sent 3, service_resolved 1;  registry_keys_asked ["91-100-T-C"]   (91-34-C-T has a patient form, so it is never looked up)
```

How to read it: only strings that the offline pass left `UNRESOLVED` with `HGVS_NOT_PINNED` are sent; each goes through the E2 door (strings only, listed destination, governance gate);
an answer is kept only when the returned allele key re-checks against the pinned genome. The re-check shows consistency with the genome. It does not show that the service understood the
string. The registry lane reads a CAid for purely public alleles and records the lookup date; it has no write path (`RegistryReader.register` raises).

**2. Tiering with a confirmation and a drift notice (SB2-14, SB2-15).** `tiering_input.synthetic.json` asks for suggestions, then tiers with the panels the researcher named, then
compares the earlier run's panel stamps with a later snapshot set whose PanelApp-like panel changed version. Nothing chosen gives `PANEL_NOT_CHOSEN` and the ranked suggestions, no tier. The
drift notice says one panel changed, the earlier tiers were left as they were, and a new run needs the researcher's confirmation. Tiers P1 to P3 are not ACMG classes; no probability is emitted.

**3. gnomAD client on a replay fixture (S3-04).** `gnomad_input.synthetic.json` carries an invented GraphQL schema and five variants. The client introspects once, queues the five queries
six seconds apart (10 a minute), answers a second look-up from its in-memory cache, and returns nothing for a date before the release. The golden file shows the 30 seconds of spacing.

## Public API

| Name | Task | Does |
|---|---|---|
| `GnomadClient`, `RateQueue`, `build_query`, `schema_missing`, `SchemaMismatch`, `DerivedTableRefused` | S3-04 | Source with the R12 `lookup(keys, build, as_of)` signature; 10 queries a minute; in-memory cache; introspection precondition; E2 gate flag; no live transport |
| `resolve_ancestry`, `declare_weights`, `declare_labels`, `infer`, `RepresentationMap`, `Projection`, `AncestryResult`, `AncestryError`, `representation_gate`, `required_groups` | S3-10 | Declared ancestry first, a curated map, optional local inference from a fixture projection, a gate that lowers rarity where the reference is not directly representative |
| `check_asset`, `load_reference`, `shift_changes_with_window`, `AssetRefused` | SB2-03 | Size and shift-window report for the pinned asset; terms gate (class U fails closed); loads SYNTHETIC assets into the R12 `Reference` |
| `Egress`, `EgressRefused`, `ReplayStore`, `gate_from_gov` | SB2-08 | The E2 door, the stored-answer replay, the governance gate wrapper |
| `run_3b_lanes`, `RegistryReader`, `RegistryWriteRefused`, `ServiceRefused` | SB2-08, SB2-09 | Sub-step 3b with the service lane and the registry read lane |
| `PanelAppAdapter`, `PanelHeld`, `fetch_panel`, `to_snapshot` | SB2-13 | PanelApp adapter, held until a person records the terms; SYNTHETIC replay only |
| `run_tiering`, `suggest_panels`, `confirm_panels`, `run_with_confirmation`, `version_drift`, `retier` | SB2-14, SB2-15 | R12 engine with the decision settings, confirm gate, version-drift notice |
| `si1_rows`, `sl11_cards`, `consumer_edits`, `bundle`, `to_tsv`, `ALL_CODES` | SB2-17 | Proposed register rows, cards and spec edits for the 29 codes, as data |
| `AncestryPolicy`, `GnomadTermsPolicy`, `ServicePolicy`, `RegistryPolicy`, `PanelSourcePolicy`, `PanelSelectionPolicy`, `TierRulePolicy`, `AssetTermsPolicy`, `ConsumerEditPolicy`, `DecisionError`, `LABEL`, `ALL_DECISIONS`, `stamps` | all | The settings objects: one named object per decision; each has `stamp()` |
| `Emitter` | all | Provenance events through an injected sink (`resource_called`, `cache_hit`, `report_emitted`); counts only, never case content |

## Decisions and their defaults

| Decision | Recommended default (used here) | Another value | Test that shows the change |
|---|---|---|---|
| OD-009 ancestry inference | A: declared weights only; B local inference allowed through `AncestryPolicy(mode="local_inference")`; C (infer and store) is refused | B turns a projection into `inferred` ancestry | `test_another_owner_value_turns_local_inference_on_and_changes_the_output` |
| OD-018 gnomAD terms | class C; live look-ups only; nothing derived is stored or redistributed | `persist_derived=True` lets the cache be exported; `redistribute_derived=True` is refused | `test_the_cache_export_is_refused_under_the_default_and_allowed_when_the_owner_value_differs` |
| SB2-D1 and SB2-D2 service lane | off; self-hosted worker first; the platform never accepts terms | `ServicePolicy(service="on")`; `external_rest` needs `web_terms_recorded=True`, a person's step | `test_the_service_decision_changes_the_output`, `test_the_public_rest_service_needs_the_terms_to_be_recorded_by_a_person` |
| SB2-D3 registry | local register plus a read-only CAid for public alleles; writing is refused. The read happens only when a caller supplies the E2 door | `RegistryPolicy(registry_read="off")` | `test_the_registry_decision_changes_the_output` |
| SB2-D5 PanelApp | held: no request is built until a person records the terms | `PanelSourcePolicy(terms_decision_recorded=True)` | `test_a_recorded_terms_decision_changes_the_output_and_the_request_goes_to_the_replay_transport` |
| SB2-D6 selection | tier mode; suggestions need the researcher's confirmation; restrict mode needs `confirmed=True` | `PanelSelectionPolicy(mode="restrict")`; `suggestions_need_confirmation=False` is refused (the automatic option is not built) | `test_restrict_mode_is_refused_until_a_person_confirms_it` |
| SB2-D7 floor | `high` | `moderate`, `low` | `test_the_floor_is_an_owner_value_and_another_value_changes_the_counts` |
| SB2-03 (LICENCE, no decision id in the spec) | class U: a real asset is refused until a person records a terms decision | `AssetTermsPolicy(terms_decision_recorded=True)` | `test_a_real_asset_is_refused_until_a_person_records_the_terms_decision` |
| SB2-17 (OWNER, no decision id in the spec) | proposed as data; never applied | `ConsumerEditPolicy(first_row_number=...)`; `applied_by_this_package=True` is refused (applying is never built here) | `test_proposed_ids_continue_the_register_and_the_start_is_an_owner_value` |

Where the spec names no decision id (SB2-03, SB2-17) the stamp says `NO_DECISION_ID_IN_SPEC`; no id was invented.

## Integration shims

Where a neighbouring stage has no package, a local stand-in is used and marked `integration shim`.

| Shim | Stands in for | Where |
|---|---|---|
| allow-list gate of the demo | the consent-ledger check of SF3 (the real wrapper is `egress.gate_from_gov`, tested against a `genoarch_gov` record) | `demo.py` |
| `StaticWorker`, `StaticRegistry`, `GraphqlReplayTransport` | a self-hosted validation worker, the registry client and the gnomAD transport (test doubles, SYNTHETIC tables) | `replay.py` |
| R12 shims reused | S02 variants, S01 gene table, 4c records, SL08 panel snapshot dictionary, replay fixture format, toy `Reference` asset | `genoarch_annotate` |
| projection fixture shape and flat PanelApp fixture shape | peddy output and the PanelApp response (both shapes are this package's own, UNVERIFIED) | `ancestry.py`, `panelapp.py` |

## What this does not do

No live call to gnomAD, PanelApp, the registry or a validation service. No real MANE or RefSeq asset is read. No ancestry is stored or exported, and no fine label is echoed. No tier is an
ACMG class and no probability is emitted. The consumer edits and register rows are proposals; none is applied. Absence of a finding is never worded as safety.

The E2 door passes whole variant strings of three forms (an rs id, a coordinate string, an HGVS string whose accession is followed at once by the colon) and nothing else. An HGVS
string with a gene symbol in brackets after the accession, such as `NM_000001.1(GENE):c.100A>G`, is refused with `E2_NON_VARIANT_CONTENT`, whatever the brackets hold (VER26-001); a
caller sends the accession form. Accepting a symbol from an injected table would be an owner-visible choice and is not built. The refusal is pinned by
`test_a_name_a_date_shape_or_a_record_number_in_the_gene_slot_is_refused`.

## Known limits and UNVERIFIED items

- The outer gnomAD query wrapper (field `variant`, arguments `variantId` and `dataset`), whether introspection is allowed, what a missing variant returns, the 25-variant cap, the rate-limit response and the licence (ODbL against MIT) are UNVERIFIED; the client refuses to query when a replayed schema lacks them.
- The PanelApp endpoint path, response shape, `confidence_level` value set and terms are UNVERIFIED. The legacy term map holds three terms; any other term is reported as unmapped.
- The coverage class names (`direct`, `proxy`, `none`) and the drift kind names are this package's own. A real RepresentationMap is a curation task; the file in the tests is SYNTHETIC.
- The wording of `HGVS_SERVICE_NO_ANSWER`, `HGVS_SERVICE_DISAGREES` and the drift notice is this package's own: SB2 gives no exact text for them.
- A registry answer is not stored for replay: a replay-only run reads no CAid.
- `genoarch_interop.is_canonical_key` used to accept a key followed by a line break (a `$` anchor with `match`); round 17 changed it to `fullmatch` (FIX09A, commit 995c0050cc71), and a second agent confirmed that (VER31A). This package already checked with `fullmatch` (see `docs/impl/IMP61/PATCH_NOTES.md`).
- The E2 door checks the shape of each string, not its meaning. The position part of an HGVS string is narrowed (VER28C-001, IMP83-N01): a date, a date without hyphens, a
  national-number shape, a phone shape, a zero-padded record number and a date with a change are refused. The rules sit behind the type letter: no number with a leading zero, one offset
  per position, and at most 7 digits in a c, n, r or p string and 9 in a g or m string (the caps are this package's picks, UNVERIFIED against the nomenclature). They are pinned by
  `test_a_date_shape_in_the_position_part_of_an_hgvs_string_is_refused`, `test_a_digit_shape_that_is_no_position_is_refused` and `test_the_digit_cap_follows_the_type_letter_at_both_edges`.
  What still passes is a number that is also a valid position, which shape cannot tell from a record number: up to 7 digits in a c, n, r or p string, up to 9 in a g or m string (an
  eight-digit date written without separators in a g or m string is one) and a year with one offset such as `c.1985-12`
  (`test_a_number_that_is_also_a_valid_position_still_passes_the_documented_limit`). IMP83-N01 stays open until a position grammar (a position and a change) exists.
- `AncestryResult` is held to the rules of a declaration (a lower-case group id, a weight from 0 to 1, a coverage class of `direct`, `proxy` or `none`), so no typed text reaches the gate reason (VER20-26). Two asks of that finding are not built: the weights of a declaration are not checked to sum to 1 (S03 gives no sum rule), and a result with no coverage entry for a required group still passes the gate unchanged, as the docstring of `representation_gate` says, because every run with declared weights has none. Lowering that case would change the outcome of every run with declared weights, so it needs a decision first (no register row names it).
- Importing `genoarch_connectors` loads `http.client`, `ssl` and `urllib.request` (its live transport module). This package adds no network module and never sends a request unless a caller injects a transport.

Detail, spec conflicts and proposed edits to shared files: `docs/impl/IMP61/PATCH_NOTES.md` and `docs/impl/IMP61/DETAILS.md`.
