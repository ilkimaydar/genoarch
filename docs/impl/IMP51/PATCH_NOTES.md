# IMP51 patch notes: proposed changes outside the new package

Research use only. Nothing in this file is applied. IMP51 adds `packages/genoarch_handoff_report/` and this folder only; every gap that needs a specification edit or a change in an existing package is written here as words for the integration agent, with its source row. Row ids are from the IFC02 contract table and the IFC04 themes; reviewer ids are from the final second-agent folders VER13 to VER17, read at the time of the build (all were final then, and none of their fixes is in this base clone).

## 1. Open reviewer findings this package depends on (not applied)

| Finding | Package | What IMP51 does today | What the integration agent decides or applies |
|---|---|---|---|
| VER13-012 | genoarch_reconcile | `variant_id_to_key` turns a bare `M-` key into `MT-`; S05 itself still accepts only the bare form | widen the S05 variant id pattern to the shipped key form (AM01); until then an MT key cannot enter S05 |
| VER13-013 | genoarch_omics | `candidates_for_s07` refuses an MT key with `HR-S07-VARIANT` | the same decision as VER13-012 for the S07 label pattern |
| VER13-014 | genoarch_mechanism | per-code reason table in `Picks.abstention_reasons` (same four pairs as `genoarch_mechanism.abstain.A10_REASON`); `LICENCE_GATE` becomes a denial | register the five codes with their reasons in the shared table; the message register must also fit 300 characters (section 3, item 5) |
| VER13-015 | genoarch_omics | S07 pins go through a caller lookup; S07 codes pass the per-code table; verdict words go through the interop table | `S07-ABSTAIN-*` codes into the shared table; a pin shape for `SYNTHETIC-byo-reference` (it has no release date, so it needs a register row and a date quality) |
| VER13-016 | genoarch_routing | `to_routing_candidate` writes A10 text and holds back keys with no text; `s08_envelope` rebuilds a DENIED record with no hash | S08 Candidate in key form (AM02b); S08 abstention shape; output hash only for SUCCEEDED and ABSTAINED (rule RN-04) |
| VER13-017 | genoarch_mechanism, genoarch_omics | `licence_letter` reads a letter, or a register class name through `LicenceClass.platform_class` | owner decision on the lab class letters (TH08) |
| VER13-022 | genoarch_mechanism, genoarch_omics | mechanism stays `unknown` (never `LoF_NMD`) unless a stage states one | S06 emits a mechanism per gene (AM11) |
| VER14 F07 | genoarch_report, web report page | the report is built and checked by the report package only | contract decision between the report page and the report model (top-level `trace`, null `statement`) before the page can show any real report |
| VER14 F08, F09 | genoarch_report | `s05_envelope` refuses an answered gate whose confidence is below its threshold (`HR-GATE-CONTRADICTS`) and a gate with no threshold (`HR-GATE-FORM`); the label for a void calibration is `uncalibrated` in `s05_posterior` | the report package should refuse the contradictory gate itself and label a void calibration the same way |
| VER14 F18, F22 | genoarch_report | pins are written in the report's shape from a `PinRef`; payloads are built from typed models only | one pin and provenance shape across the report, translation and dossier packages; refuse unknown keys in stage payloads |
| VER14 F26, VER17 V17-IMP36-002 | genoarch_report, web report page | `disease_fields` refuses a missing disease id (`HR-DISEASE-NONE`) unless the consumer accepts it | AM04: make the disease id optional in the report input view, the report model and the page, print "no disease linked" |
| VER15-04 | genoarch_runpolicy | `stage_tokens` takes a caller register and invents no token | one stage-id spelling for budget bindings, examples and the workflow engine |
| VER15-05 | genoarch_replay | `split_run_request` carries `ceiling_credits` into the shipped `RunRequest` and enforces nothing | enforce the ceiling in replay admission |
| VER15-16 | genoarch_review | `signoff_from_decision` takes the evidence hash and the wording hash as two arguments | AM14: carry both hashes in the review decision record |
| VER15-17 to VER15-20 | genoarch_entry, genoarch_runpolicy, genoarch_replay, genoarch_review | `AuditSink` accepts the union of the four registries plus the specification names; none is a provenance event kind (tested) | build the shared audit-action registry (SF2) |
| VER15-21 | genoarch_replay | `replay_verdict` maps `differs` to `mismatch` and `cannot_replay` to `replay_impossible` | choose one set of replay words |
| VER15-22 | genoarch_entry | `id_problems` checks `q_` ids with the entry package's own pattern | question record shape `cgr/1.1` and the question id in the shared schema (IF02-090, IF02-092) |
| VER15-23, VER15-30 | genoarch_casebook | hash prefix handled at the edge (`bare`, `prefixed`); `digest_renames` already holds `hypothesis_key` to `hypothesis_hash` | converter for the prefix rule and the A10 column value `none` |
| VER17 V17-IMP49-004, V17-IMP49-005 | genoarch_training | `demo_case_view` runs the three demo cases through the shared `CaseSpec` and splits the two hashes; `convert_abstention` uses schema reasons | authoritative abstention enum (the quality package lists eight reasons, the schema seven); a plain-language card for `evidence_conflict` |
| VER17 V17-IMP36-001 | web report page | not touched | same contract decision as VER14 F07 |

## 2. Proposed specification edits (words only)

1. S05, S07, S08, SB7 (AM01, AM02, AM02b, AM02c): the canonical key `chrom-pos-ref-alt` is the wire form for a variant; A10 genomic text is display only, because the shipped HGVS gate refuses text without an accession and an indel has no text form.
2. S17 (AM04): the disease id of a hypothesis is optional; a hypothesis with none prints a fixed phrase.
3. S07 (AM12): the candidate carries the S05 rank, so the adapter-side join in `rank_link` can be dropped.
4. SL08 (AM14): the decision record carries an evidence hash and a wording hash beside the bound hash.
5. S06 message register: the filled message for a missing tissue is 317 characters for one tissue and one cell type (the template alone is 302); the shared detail is limited to 300. The converter refuses it rather than cut it.
6. S06 and S07 stage specs: say which reason each code takes (VER13-014, VER13-015); register the resolving tokens (OD-044).
7. IF02-061 and the report package disagree about the hash form: the rule says envelope hashes are bare hexadecimal, while the report computes and checks `sha256:` plus hexadecimal over the record without its hash. IMP51 follows the report package (spec conflict, see the report).

## 3. Proposed package changes (words only)

1. genoarch_reconcile `NextEvidence`: widen `source` beyond S01, S03, S04, S05, 5a, 5b, 6a and allow `power_model` and `eig_bits`; until then `to_s05_model` refuses an S07 or SX3 item with `HR-NEXT-S05-MODEL` (TH21 is an owner item).
2. genoarch_routing `Candidate`: accept the key form; today it still requires A10 text with the `chr` prefix optional.
3. genoarch_omics `VariantLabel`: accept the MT key; optional `hypothesis_rank` on the input candidate and the output candidate.
4. genoarch_review: rename the hash-valued field `item_key` to `item_digest` (the secret scan flags `*_key` beside a hex value); allow the gene symbol shape of synthetic examples (`GENE_A` has an underscore, which the symbol pattern refuses, so the worked example writes `GENEC` in the review record).
5. genoarch_schema `PinRef.version_label` refuses parentheses, while the report pin label and its example allow them; harmonise the two patterns.
6. genoarch_gov: a per-case flag check for SL08 (`can(case_id, flag)`); until then `review_gate.can` fails closed with an empty registry (AD22).
7. genoarch_schema: question record and run record additions named in IF02-019, IF02-090, IF02-099, IF02-103; consent denial code (`GOV_ATTESTATION_REQUIRED` is an IFC02 pick for `consent_missing`).
8. genoarch_report: refuse the contradictory gate and the missing threshold itself (VER14 F09); accept an optional disease id (AM04).

## 4. Observations from building the chain

- `Gate.threshold` is optional in S05 but required by the report input view (`HR-GATE-FORM`).
- One S06 resolver sentence (the one that begins "RNA-seq from a") contains a word of the scope-guard lexicon; it is S06's own text, passed through unchanged. IMP51's scan therefore leaves the S06 pass-through out and scans every string the package writes.
- The S07 pin string has no date; the worked example adds a register row (class D, release date 2026-11-15, synthetic) so the report's date check can run.

## 5. Shared files (not edited)

Add `packages/genoarch_handoff_report` to the per-package test run of the build file and the CI workflow in the same way as the other packages (UNVERIFIED how those lists are written in this base). The package needs no new third-party dependency beyond `pydantic` and `pytest`.
