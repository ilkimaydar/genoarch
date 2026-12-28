# IMP67 task status (pool R13-18: target and structure leftovers, S09 and S10)

Research use only. Every example is SYNTHETIC. Package: `packages/genoarch_target_ext/`. Statuses are read from the code and the tests of this branch, not from memory.
Hours are the specs' estimates (S09 section 10, S10 section 10). The R12 column is the status the R12 reports give (IMP39 for S09, IMP43 for S10).

| task | spec hours | R12 status | R12 class (this brief) | IMP67 status | built here | not built, and what a later wave must supply | flag, decision id |
| --- | --- | --- | --- | --- | --- | --- | --- |
| S09/B2 rule table, engine, invariant tests | 8 | BUILT (IMP39), expert review open | BUILT_IN_R12 (dropped) | add-on BUILT | `table_review.py`: the shipped table as data with a digest, an independent oracle, a review record that must match the digest, a report | no code signs a review: signing is a person's act (owner O1, an expert reviewer) | OWNER; OD-056, DEFAULT_ASSUMED `draft_unsigned` |
| S09/B7 licence wiring | 8 | PARTIAL (tags, class C panel, taint test; Pharos not built) | PARTIAL_IN_R12 | BUILT | `licence_wiring.py`: fourteen source tags read against the register, the class C panel gate, the Pharos adapter (off by default), a taint scan of the verdict path | the Pharos query text and response path (UNVERIFIED, read from a SYNTHETIC fixture); the licence readings LIC-PHAROS, LIC-PROBES, LIC-GTEX, LIC-G2P stay open | LICENCE and OWNER; A10-D1, S09-B7-PHAROS, IFC04-TH09, DEFAULT_ASSUMED |
| S09/B8 label sets, family-disjoint and time-split folds | 16 | NOT BUILT (no label source read) | NOT_BUILT_IN_R12 | PARTIAL | `labels.py`: record parser for a SYNTHETIC label file, family-disjoint folds, a time split, the AT2 eligibility gate (at least 50 held-out genes per class), the majority baseline, the novel-gene mask | the real label files (G2P snapshots, ClinGen archive, Badonyi and Marsh sets): terms unread, so no real file is read; no calibration | LICENCE; LIC-G2P, LIC-CLINGEN, LIC-BADONYI-MARSH, UNVERIFIED |
| S09/B11 as-of mode | 16 | NOT BUILT (refusal logic only) | NOT_BUILT_IN_R12 | PARTIAL | `asof_mode.py`: release selection at or before the date, `knowledge_asof` (exact, lower bound, not_reproducible), claim changes between two dates, a pinned loader (size and digest checked), JSON lines and CSV readers, checked bulk and archive path builders | a Parquet decoder (no library in the shared environments: a Parquet pin raises a typed error and the claim reads NOT_ASSESSED_ERROR); the Open Targets retention check; DepMap terms | LICENCE; LIC-OT-RETENTION, LIC-DEPMAP |
| S09/B13 abstention text, negative-evidence-first UI JSON | 8 | PARTIAL (texts and banner built, UI JSON not) | PARTIAL_IN_R12 | BUILT | `ui_json.py`: one display document per output with a fixed section order, negative evidence first, the exact abstention message, the notice, the removal of the class C panel while it is off, a replacement of unsafe third-party text by the identifier | no screen (a page brief owns it); the A9 wording review is the owner's | OWNER; A9-WORDING, VER16-D2, DEFAULT_ASSUMED |
| S10/2 retrieval client | 14 | PARTIAL (as-of filters only) | PARTIAL_IN_R12 | PARTIAL | `retrieval.py`: three adapters (SIFTS best structures, RCSB entry, AlphaFold DB prediction) on `genoarch_connectors`, the UniProt reference by import, a version-keyed cache (7 days for PDBe, to the next Wednesday for RCSB, class D never stored), as-of filters, degrade rules, `structure_counts` | residue mapping from the structure file, coordinate download, the RCSB Search fallback (named in the output, not built); every response key is this package's reading of SYNTHETIC fixtures | LICENCE; S10-D3, DEFAULT_ASSUMED `link_out_only` |
| S10/8 observed-ligand sites, exclusion list, UniProt priors | 12 | PARTIAL (caller-supplied list) | PARTIAL_IN_R12 | BUILT | `ligand_sites.py`: the exclusion list as reviewed data with a digest, withholding of observed-ligand sites until the list is reviewed, a provisional flagged setting, UniProt binding and active-site features as priors | no list ships as reviewed: the owner reviews it | OWNER; S10-T8-LIST (no numbered id), DEFAULT_ASSUMED `withhold_until_reviewed` |
| S10/12 licence taint, class D upload path, DENIED tests | 8 | BUILT (D8 open) | BUILT_IN_R12 (dropped) | add-on BUILT | `admission.py`: the D8 switch, refusal by default as a `Denial` with code `licence_forbids`; the other setting admits the upload as class D with its taints and lists the downstream refusals | the taint code itself stays in `genoarch_structure` | OWNER; S10-D8 and OD-022, DEFAULT_ASSUMED `refuse` |

Pool total: S09 56 h, S10 34 h. Nothing in the pool was ungated (the task map lists 0 h ungated); the OWNER-flagged tasks carry 58 h and the LICENCE-flagged 40 h.

## Tests by task (as collected: 122; 121 pass and 1 skips when `GENOARCH_SPEC_DIR` is unset, on 3.12 and on 3.13)

| file | covers |
| --- | --- |
| `test_core_modules.py` | decision table and labels, wording scanner, B2 review and oracle, B7 tags, register authority, class C gate, Pharos off and on, taint scan |
| `test_labels_asof.py` | B8 folds, time split, AT2 gate, baseline, mask; B11 release selection, `knowledge_asof`, claim changes, pinned loader, readers, the Parquet gap |
| `test_ui_json.py` | B13 section order, seven claims, digest, hostile text, the three echo policies, the panel switch, the A9-WORDING setting |
| `test_s10_modules.py` | S10/2 replay run, as-of filters, degrade rules, cache keys and lifetimes, counts; S10/8 exclusion list; S10/12 upload switch |
| `test_example_and_hygiene.py` | golden bytes, command line, notice checks, spec example copies, wording scan of every string the code can emit and of every README line, no workspace path or address, hash-field names, no network client, pyproject form |
| `test_properties.py` | scanner and fold properties (hypothesis, skipped when it is absent) |

## DEFAULT_ASSUMED decisions (each is a field of `Settings`; a default carries the label, any other accepted value is `CALLER_SET`)

| setting | decision id | default | other values | tasks |
| --- | --- | --- | --- | --- |
| `table_state` | OD-056 | `draft_unsigned` | `signed_by_expert_reviewer` | S09/B2 |
| `share_alike_panel` | A10-D1 | `off_opt_in_gate` | `on_accept_share_alike` | S09/B7 |
| `pharos` | S09-B7-PHAROS | `off` | `on_context_label_only` | S09/B7 |
| `licence_authority` | IFC04-TH09 and VER16-D4 | `register_wins` | `spec_wins`, `fail_closed` | S09/B7, S10/2 |
| `wording_review` | A9-WORDING | `unreviewed_draft` | `reviewed` | S09/B13 |
| `third_party_echo` | VER16-D2 | `replace_by_identifier` | `quote_and_label`, `refuse_input` | S09/B13 |
| `afdb_terms` | S10-D3 | `link_out_only` | `cc_by_confirmed` | S10/2 |
| `user_prediction_upload` | S10-D8 and OD-022 | `refuse` | `accept_class_d_tainted` | S10/12 |
| `ligand_exclusion` | S10-T8-LIST | `withhold_until_reviewed` | `provisional_flagged` | S10/8 |

Two ids have no number in the decision files (A9-WORDING and S10-T8-LIST): they are this package's names for the spec's own flags, and the letter mapping of OD-022 is UNVERIFIED.

## Scope-guard sweep (skill udp-scope-guard-audit, read twice; scope risk of the pool: HIGH)

Two layers. In the tests: the package scanner (`scopeguard.py`: Unicode folding, zero-width stripping, negator binding, advice and request forms) walks every
string constant of the package source, every key and value of the golden output and the example input, and every README line; the tests also prove the
scanner flags constructed positives and lets negated refusals through. By hand, with a separate pattern list (diagnosis, treatment, therapy, dose and dosing,
patient-ready, clinical, safe, cure, prescribe, recommend): the hits in the package are refusals ("no diagnosis, no treatment advice, no dose" in the README and
in the example's `purpose` field), the synthetic notice of the spec's own S09 example ("not a treatment recommendation"), a host name, the data-term
`safety_liabilities` copied from the spec's input shape, and "Safety data were not found" (an absence note: absence of evidence is never reported as safety).
Dose-like words in the code are the gene copy-number dataset name `dosage` (masked by name only) and nothing else. Nothing in the package designs a compound,
names a therapy, gives a dose, a route, a protocol or a clinical classification; every outward step is a draft or a refusal. No finding.

## UNVERIFIED in this package

- Every response key of the three S10 adapters and of the Pharos adapter, the Pharos query text, and the pin string shape of `structure_counts`.
- The Open Targets bulk path scheme, the ClinGen archive file path and the Parquet magic bytes (written from memory of the format, not read from a file).
- The licence readings LIC-G2P, LIC-CLINGEN, LIC-DEPMAP, LIC-OT-RETENTION, LIC-GTEX, LIC-PROBES, LIC-PHAROS and LIC-BADONYI-MARSH.
- The shape of ligand codes and of UniProt feature type names; the letter mapping of OD-022.
