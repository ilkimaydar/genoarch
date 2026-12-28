# IMP63 patch notes: proposed edits to shared files, other packages and plan documents

Status of every edit below: proposed_only. This branch changes only `packages/genoarch_mito_validity_ext/` and `docs/impl/IMP63/`.
The plan-document edits of the earlier round are in `docs/impl/IMP38/PATCH_NOTES.md` section A; the rows here add concrete anchors.

## A. Proposed edits (backlog SB3-06, owner decision SB3-D1)

| Id | Task | Target | Anchor | Proposed change | Why |
|---|---|---|---|---|---|
| E01 | SB3-06 | packages/genoarch_reconcile/genoarch_reconcile/_base.py | line 10, VariantId pattern | Replace `^[\dXYM]+-\d+-[ACGT]+-[ACGT]+$` with `^(?:[\dXYM]+|MT)-\d+-[ACGT]+-[ACGT]+$`, so `MT-3500-A-G` is a valid S05 variant id and every id accepted today stays accepted. | The mitochondrial id of 4a is `MT-<pos>-<ref>-<alt>`; the current pattern accepts a bare `M` prefix and refuses `MT-` (review finding VER13-012, theme TH01). A probe test here shows both patterns. |
| E02 | SB3-05 | packages/genoarch_evidence/genoarch_evidence/engine.py | lines 44 and 45, RULESETS and RESERVED_RULESETS | After the owner supplies the combining table of the published standard and checks it, build it from the shape of `CombiningTable` in this package, move `acmg2015_combining` from the reserved names to the built ones and let `mtdna_mseqdr_2020` rows through with `points` null. | The reserved comment states that the combining table is not in the specification files. This package ships no table (an injected one, or an abstention `COMBINING_TABLE_NOT_SUPPLIED`). Review finding VER12-012, owner decision SB3-D2. |
| E03 | SB3-05 | packages/genoarch_evidence (screen_user_evidence) | automated-code refusal and the list of codes a person may enter | Name the mitochondrial codes a person may enter (PM2, BA1 and BS1 for chrM until a frequency source is licensed) and keep the automated codes refused; show them in the entry forms of `entry_forms`. | Under the recorded default no frequency source is used for chrM (SB3-D2), so the frequency criteria are person-entered. `admission_dry_run` shows which items the screen refuses today. |
| E04 | SB3-06 | packages/genoarch_variants/genoarch_variants/models.py | line 164, `mito: Permit = "n/a"` | No code change. State in the S02 section on permits that the caller reads `permits.mito` before `run_4a`; the extension never reads S02. | The permit field exists and its default is `n/a`; the routing is a caller rule (SB3 section 4a, Routing). |
| E05 | SB3-06 | S06 specification, section 4.5, and its package | the splicing step | Skip chrM variants in S06: mtDNA has no splicing, so no splice score is asked for. | The mitochondrial specification judges the splicing criterion not applicable (SB3 section 4a). |
| E06 | SB3-10 | packages/genoarch_target (models S4cPair, S4cOutput; s9d_gate) | the `asof` field of the 4c shim | Accept `current` beside `exact`, `approximate` and `refused`, or map it before the call; `to_9d_input` in this package maps `current` to `exact` today. | The 4c output labels an answer with no as-of date `current`; the shim does not know that word (spec conflict listed in the README). |
| E07 | SB3-10 | S09d specification and `s9d_gate.build_validity_gate` | the hold rule on CONFLICT and LIMITED_OR_BELOW | Keep one table for the three words PASS, PASS_WITH_NOTICE and HOLD, and have 9d read `gate_hint` of the pair, not of the gene (`crosscheck_9d` compares the two on every state). | Under the recorded default (SB3-D4) Step 4 only flags and 9d decides. A gene-level hint can differ from the pair-level gate when a gene has more than one pair. |
| E08 | SB3-14 | packages/genoarch_curation (shims D4Count) and S05 inputs | `D4Count.from_dict` and the S05 literature input | S05 takes the 4d reading list (`for_s05`), not counts; 4g takes group counts as `{group, count, status}` with status `unconfirmed` until a person confirms them (`for_4g`). | Owner decision SB3-D5; counts from text are never treated as confirmed. |
| E09 | SB3-04 | docs licence register and `genoarch_resources` pin records | gnomAD mtDNA, MITOMAP, rCRS annotation, GenCC, ClinGen dosage, Crossref | Record the class and status each table gets in `pins.LICENCE` (gnomAD class D until the open licence question L02A-01 is settled, MITOMAP class B, rCRS annotation D, GenCC with attribution, ClinGen pending, Crossref no row). | Theme TH09: the register wins on licence class. All of these stay UNVERIFIED here and are read from fixtures only. |
| E10 | SB3-11 | packages/genoarch_gov and the egress ledger | the E2 ledger row for a variant-bearing literature query | Write one ledger row per run for an E2 query (`LedgerRow` shows the fields: host, level, digest of the query, no body); gene-only queries are E1 and need no consent. | Owner decision SB3-D6. The extension builds the rows; the ledger itself is the gov package's. |
| E11 | SB3-12 | the adapter switch of the connectors package and the terms register | PubTator 3 and LitVar 2 adapters | Keep both off. Turn `text_mining_terms_read` on only when a person has read the terms and the real endpoints and the response shapes have been mapped onto `NormalisedMention`. | Owner decision SB3-D7; the endpoints and terms are UNVERIFIED in the specification. |

## B. Shared files

- Add `packages/genoarch_mito_validity_ext` to the CI package matrix, with the root `pyproject.toml` and `Makefile` entries the other packages have.
- The README of the repository can list the package once the integration branch is built. No root file is edited here.

## C. Open review findings this package depends on

The second-agent review VER12 covers IMP38 and is final. This base clone has none of its fixes; they are not applied here.

| Finding | Package | What it says | What this package does |
|---|---|---|---|
| VER12-012 | IMP38 and IMP25 | Evidence from 4a cannot enter S04 as built: points are null, `acmg2015_combining` is refused, automated codes are refused. Open for the owner. | Nothing is forced through. `classify_chrm` needs an injected table and abstains without one; `admission_dry_run` shows what the S04 screen refuses. |
| VER12-014 | IMP38 | A CONFLICT pair still carries the headline `Limited`; the specification is inconsistent. | `flag_display` drops the headline for CONFLICT and UNKNOWN. The base output is not changed. |
| VER12-015 | IMP38 | An empty table or gene list gives verdict complete. | `resolve_validity` abstains with GENES_MISSING or GENCC_TABLE_EMPTY before the resolver runs. |
| VER12-016 | IMP38 | A validation error on the library path repeats the values it was given. | Inputs of this package go through `validate_input`, which reports kinds and field paths only. The base models are not changed. |
| VER12-017 | IMP38 | The 0.95 and 0.00002 boundaries are checked only by a golden file. | Boundary tests of this package exercise 0.95, 0.10 and 0.00002 directly. |
| VER12-018 | IMP38 | An as-of date later than the newest archive pin is labelled exact. | `asof_harness` reports it as OPEN_FINDING. Not fixed here. |
| VER12-019 | IMP38 | A wording that names a recommended predictor. | No such wording is emitted by this package. The base package now says 'listed' where it names a predictor (commit e4df97c). |
| VER12-009 and VER12-013 | IMP23 and IMP40 | The coordinator note names VER12-009 for the ruleset refusal; in the final findings file that refusal is VER12-012, and VER12-009 is the IMP23 finding on fractional points and ruleset names. VER12-013 is the IMP40 finding on rows without as-of or asserted-by fields. | Context only; the ids are listed so the integration agent maps them correctly. |
| VER13-012 | S05 (reconcile) | The S05 variant id pattern refuses chrM ids. | Edit E01; a probe test shows the behaviour of both patterns. |
| VER16-01 | genoarch_target | Models of the 9d package repeat input values in a validation error; fixed only on a review branch. | `crosscheck_9d` passes pair data built here, never a person's input; no fix is applied. |
| VER16-28, VER11-009 and VER13-018 | several | Dependency omissions in package metadata and skips without a reason. | The dependency list in this package's metadata names every sibling that is imported, including the lazy ones; every skip in the tests carries a reason. |

## D. Decisions that stay with the owner

- SB3-D2: confirm that no chrM frequency source is used until the gnomAD licence question (O3) is settled; then choose gnomAD v3.1 with its deviation notice.
- SB3-D2 and VER12-012: supply the combining table of the published standard, checked against the published text, or decide that mtDNA evidence reaches S04 by another route.
- SB3-D3: confirm the open-only default and read the real submitter strings, so the markers setting holds real values.
- SB3-D4: confirm that Step 4 only flags and 9d decides.
- SB3-D6: confirm the E2 default (one ledger row per run) or switch to E1 only.
- SB3-D7: read the PubTator 3 and LitVar 2 terms before any adapter is switched on.

## E. Themes of the interface review that touch this package

- TH01 (variant ids): edit E01 is option (a), the wire form of the variant key.
- TH09 (the register wins on licence class): edit E09.
- TH18 (inputs and rulesets of S04): edits E02 and E03.
