# IMP38 patch notes: proposed edits to shared files and other packages

Research use only. Nothing below is applied. IMP38 added one package (`packages/genoarch_mito_validity/`) and this note; every other file is untouched. Each item says what to change, why, and who owns it. Section numbers refer to the plan documents named; where a number could not be read it is marked UNVERIFIED.

## A. Edits to plan documents and fixtures (backlog SB3-06, owner decision SB3-D1)

| Target | Proposed change | Why |
|---|---|---|
| S04 section 4.1 and classify | Add the chrM branch: skip nuclear predictors, offer APOGEE for protein-coding and MitoTIP for tRNA, and read the evidence list of `run_4a` through the `to_S04.spec_id` / `ruleset` fields. Combine under `acmg2015_combining`; do not use `tavtigian2020_points` for chrM. IMP25 builds S04, so this is a hook request, not a patch here | SB3 conflicts 1 and 2 |
| S04 sections 4.4 and 4.5 | Keep PP4 person-entered for chrM (Supporting); for chrM `spec_id` substitutes early, ahead of S04's banner-then-substitution plan | SB3 conflict 2 |
| S04 section 2 evidence items | State that chrM evidence items arrive with `points: null` and that S04 computes points; 4a and 4d never show points | Spec conflict recorded in the package README |
| S04 section 4.3, S20 section 4.2, S09 section 3 | Read ClinGen dosage once through S20-07 and take it from `run_4c` (`DosageOut`: `hi`, `ts`, `date_last_evaluated`); drop the three separate reads (task S4-09) | SB3 conflict 3 |
| S05 section 4 and T2 | The GenCC feature reads `headline` through `s05_headlines(output)`; the pin is shared with 4c, not duplicated. S05 receives the 4d reading list, not counts | SB3 conflict 4, SB3-D5 |
| SF4 section 4.3 and S05 id pattern | Admit `MT-<pos>-<ref>-<alt>` (for example `MT-3500-A-G`) as a variant id, as S20 did for event ids. The id builder is `mt_id`; `genoarch_interop` already writes the same key for chrM | SB3 conflict 5, SB3-02 |
| S02 sections 4.3 and 4.5 | Note that chrM of 16,571 bp is detected but held out of liftover; `run_4a` refuses it with `MT_REFERENCE_UNSUPPORTED` | SB3 conflict 6 |
| S03 `models.mt`, S16 section 4.7 | Mitochondrial segregation is unsupported, so PP1 for mtDNA stays person-entered and row 4f cannot compute it | SB3 conflict 7 |
| S08 sections 4.5 and 6 | 4d candidates enter S08 only after a person accepts them in 4g (`handoffs.to_S08.accepted` is empty by construction); S08 excludes GenCC from replay before its first pin and 4c answers `refused` until a row-date filter is admitted | SB3 conflict 8 |
| S06 section 4.3 | No literature family there; 4d does not feed S05's posterior | SB3 conflict 9 |
| S06 section 4.5 | Skip chrM: mtDNA has no splicing (the BP7 rationale of the mtDNA specification) | SB3 section 4a, Hand-offs |
| S02 `permits.mito` | The caller checks `permits.mito` before `run_4a`; the package does not read S02 and has no permit field | SB3 section 4a, Routing |
| Rows 4e and 3c | 4c emits tiers and dosage only; mechanism stays in 4e and 9a; 3c should call `run_4c` for panels | SB3 conflict 10 |
| S17 section 4.3 and the register | 4a owns the mitochondrial modality record: `modality.status` is SUCCEEDED only when the QC import passed, NOT_RUN when there are no calls, ABSTAINED on refusal. Add Step 20 to row 4a's dependencies | SB3 conflict 12 |
| SB3 4c display | S04 shows `s04_flag` beside each variant and never changes points; `gate_hint` is a hint, 9d decides (SB3-D4) | SB3 section 4c |

## B. Edits to other packages (proposals for their owners)

| Package | Proposal |
|---|---|
| `genoarch_connectors` | Write adapters that implement the `LiteratureSource` protocol of this package (`search(SourceQuery) -> SourceResult`) over the Europe PMC, PubMed and Crossref clients, with the limiter and the 2, 4, 8, 16, 16 second back-off (`RetryingSource` shows the contract). Project rule: no email goes out; only `tool=udp-research` (SB3 conflict 11). No client is used by this package |
| `genoarch_gov` | Before `run_4d`, call `check(record, "egress", ...)` and pass the result as `cgr_ceiling` and `egress_consent` (`ledger_id`, `level`). This package checks the values it is given and does not call the gate itself |
| `genoarch_dag` | Register three stage groups for provenance: `mt_evidence` (mt_ingest, mt_qc, mt_evidence), `validity_resolve`, `lit_triage` (lit_retrieve, lit_triage); `record_stage` writes `stage_started` and `stage_succeeded` or `stage_abstained` through `genoarch_prov` |
| `genoarch_resources` | Pin records for the GenCC file, the ClinGen dosage snapshot, the gnomAD v3.1 chrM table and the MITOMAP table need the real pins and hashes; `PinInfo`, `FrequencyTable.table_digest` and `DosageSnapshot` are the receiving shapes. Licence decisions SB3-D2, D3 and D7 come first |
| `genoarch_phenotyping` | Supply `local_hpo` to `S4dInput`; it is used only after retrieval to compute overlap and never enters a request |
| CI and the licence register (SB3-16) | Add `packages/genoarch_mito_validity` to the package test matrix; the copied SB3 reference script runs inside the suite and must print `99 of 99 checks pass`. Licence-register updates need owner decisions D3 and D9 |

## C. Things this package needs from others before real data can flow

- A real chrM gene annotation (rCRS coordinates), the gnomAD v3.1 chrM frequency table and a haplogroup marker table, each pinned with a digest (SB3-04; licence D2 and O3).
- GenCC files in the new format with the real column names (only the first three are known) and at least two archived releases for the row-date reconstruction test (SF5 section 4.3).
- Europe PMC, PubMed and Crossref clients (SB3-11) and, after terms are read, PubTator 3 and LitVar 2 (SB3-12, D7).
- ClinVar MT records for the harnesses A2 and A5 to A7 (SB3-07, SB3-15); none is in this package.
