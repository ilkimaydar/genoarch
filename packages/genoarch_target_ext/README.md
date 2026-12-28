# genoarch_target_ext

Research use only. This package produces research triage output for hypotheses about targets and structures: no diagnosis, no treatment advice, no dose, no cure claim and no ready-for-care result. Every example is SYNTHETIC. Nothing here sends a request; retrieval reads from a transport the caller supplies, and the tests supply replay fixtures only.

It finishes the tasks that round 12 left open in Step 9 (target assessment, S09) and Step 10 (structure and binding site, S10), and it composes `genoarch_target` and `genoarch_structure` by import, never by copy.

## Status of the pool tasks

| id | task | status | what is and is not here |
| --- | --- | --- | --- |
| S09/B2 | rule table and engine | BUILT_IN_R12 (dropped); add-on BUILT | table and engine are in `genoarch_target`; here: review life cycle, digest binding, an independent oracle. No code signs a review: signing is a person's step. DEFAULT_ASSUMED: OD-056. |
| S09/B7 | licence wiring | BUILT | class tags with the register, class C panel gate, Pharos off by default, taint scan; the Pharos query text and response path are UNVERIFIED and read from a SYNTHETIC fixture. DEFAULT_ASSUMED: A10-D1, S09-B7-PHAROS, IFC04-TH09. |
| S09/B8 | label sets and family-disjoint folds | PARTIAL | folds, time split, AT2 gate, majority baseline, novel-gene mask on SYNTHETIC records; real label files not read (terms unread). LICENCE-flagged sources stay UNVERIFIED and are read from fixtures only. |
| S09/B11 | as-of mode | PARTIAL | release selection, `knowledge_asof`, pinned loader, JSON lines and CSV readers; no Parquet decoder (no library in the shared environments), so a Parquet pin raises a typed error and the claim reads NOT_ASSESSED_ERROR. LICENCE-flagged sources stay UNVERIFIED and are read from fixtures only. |
| S09/B13 | UI JSON | BUILT | a display document with fixed section order; no front end. DEFAULT_ASSUMED: A9-WORDING, VER16-D2. |
| S10/2 | retrieval client | PARTIAL | three adapters, UniProt by import, version-keyed cache, as-of filters, degrade rules; NOT BUILT: residue mapping from the structure file, coordinate download, the RCSB Search fallback (flag only). DEFAULT_ASSUMED: S10-D3, IFC04-TH09. |
| S10/8 | ligand sites and exclusion list | BUILT | reviewed-list model and UniProt feature priors; no list ships as reviewed (owner review). DEFAULT_ASSUMED: S10-T8-LIST. |
| S10/12 | licence taint, class D path, upload switch | BUILT_IN_R12 (dropped); add-on BUILT | the taint code is in `genoarch_structure`; here: the D8 admission switch. DEFAULT_ASSUMED: S10-D8 and OD-022. |

## Public API

| name | module | use |
| --- | --- | --- |
| `Settings`, `DEFAULT_SETTINGS`, `DECISIONS` | `defaults` | the nine DEFAULT_ASSUMED choices and their labels |
| `scan_text`, `scan_tree`, `scan_lines`, `scan_package` | `scopeguard` | wording scan used by the tests and the builders |
| `shipped_table`, `RuleTableData`, `ReviewRecord`, `verify_review`, `review_report`, `differential_check` | `table_review` | B2 |
| `tag_sources`, `conflicts`, `apply_panel_gate`, `taint_scan`, `pharos_context_label` | `licence_wiring` | B7 |
| `parse_records`, `family_disjoint_folds`, `family_time_split`, `at2_eligible_classes`, `novel_gene_mask` | `labels` | B8 |
| `knowledge_asof`, `claim_changes`, `load_pinned`, `read_table` | `asof_mode` | B11 |
| `build_ui`, `assert_ui_clean`, `UiInputRefused` | `ui_json` | B13 |
| `RetrievalClient`, `VersionedCache`, `filter_pdb`, `structure_counts`, `with_model_coordinates` | `retrieval` | S10/2 |
| `ExclusionList`, `apply_exclusion`, `resolve_exclusion`, `curated_from_uniprot`, `site_preview` | `ligand_sites` | S10/8 |
| `admit_user_structure`, `Admission` | `admission` | S10/12 add-on |

## Decisions built under a default (DEFAULT_ASSUMED)

Every owner choice is a field of `Settings`. A value at its default is labelled `DEFAULT_ASSUMED` with the decision id; any other accepted value is labelled `CALLER_SET`. Run `python -m genoarch_target_ext decisions` for the table with sources.

| setting | decision id | default | other values |
| --- | --- | --- | --- |
| `table_state` | OD-056 | `draft_unsigned` | `signed_by_expert_reviewer` |
| `share_alike_panel` | A10-D1 | `off_opt_in_gate` | `on_accept_share_alike` |
| `pharos` | S09-B7-PHAROS | `off` | `on_context_label_only` |
| `licence_authority` | IFC04-TH09 and VER16-D4 | `register_wins` | `spec_wins`, `fail_closed` |
| `wording_review` | A9-WORDING | `unreviewed_draft` | `reviewed` |
| `third_party_echo` | VER16-D2 | `replace_by_identifier` | `quote_and_label`, `refuse_input` |
| `afdb_terms` | S10-D3 | `link_out_only` | `cc_by_confirmed` |
| `user_prediction_upload` | S10-D8 and OD-022 | `refuse` | `accept_class_d_tainted` |
| `ligand_exclusion` | S10-T8-LIST (no numbered id) | `withhold_until_reviewed` | `provisional_flagged` |

## Spec conflicts (file, section, both wordings)

| where | wording one | wording two | what this package does |
| --- | --- | --- | --- |
| S09 section 3 and the register seed (`L02A_data_resources.tsv`) | spec: gnomAD constraint A, ClinGen dosage A, HPA-derived C, UniProt B | register: C, D (candidate row), B, D (candidate row) | the register wins (`licence_authority`); a row whose terms are unread fails closed to D |
| S10 section 3 and `decisions_needed_read.tsv` D8 | uploads are accepted as class D with taints | "refuse in the first release" | refuse by default; the class D path is the other setting |
| `decisions_needed_read.tsv` D8 and `DEC01_decision_map.tsv` OD-022 | option (b) refuse | "A) for R2; revisit B) after OD-001" (letters undefined there) | the refusal is built; the letter mapping is UNVERIFIED |
| S09 section 3, S14 and S21 (VER16-23) | `/graphql` | `/api/v4/graphql` | no live path is used here; left to the integration step |
| DEC01 alias `S09-D1` and SB9-D1 | the share-alike panel gate | a different decision with the same short id | the panel gate is keyed `A10-D1` |
| task map and the pool level | S10 scope risk LOW | pool scope risk HIGH | the pool level is followed (wording scan, two reads of the audit skill) |
| R13 brief items 6 and 7 | every JSON example carries a top-level `synthetic_notice` | the three spec examples are copied unchanged into `tests/fixtures/` "with their SYNTHETIC header" | the copies keep their own headers (`_label`, or `synthetic` with `note`) so a test can prove them byte-equal to the originals; this package's own example carries `synthetic_notice` |

## Composition and integration shims

| stage | package used | shim here |
| --- | --- | --- |
| S09 | `genoarch_target` by import | none |
| S10 | `genoarch_structure` by import | `structure_counts` supplies the counts that S09 reads and the S10 output lacks (VER16-20); the pin string shape is UNVERIFIED |
| connectors | `genoarch_connectors` by import | three adapters (SIFTS best structures, RCSB entry, AlphaFold DB prediction) and the Pharos adapter: integration shim, read from SYNTHETIC fixtures |
| register | `genoarch_resources` by import | none |

## Not verified (UNVERIFIED)

- Every response key of the three S10 adapters and of the Pharos adapter, and the Pharos query text: this package's reading, tested against SYNTHETIC fixtures only.
- The Open Targets bulk path scheme (`https`), the ClinGen archive file path, and the Parquet magic bytes (from memory).
- Licence readings LIC-G2P, LIC-CLINGEN, LIC-DEPMAP, LIC-OT-RETENTION, LIC-GTEX, LIC-PROBES, LIC-PHAROS and LIC-BADONYI-MARSH stay open; sources behind them are read from fixtures only.
- The shape of ligand codes and of UniProt feature type names.

## What this package does not do

No network request, no live query, no signing of any review, no model training, no coordinate download, no compound design and no screening. The output is research triage only; a person decides what to do with it.

## Worked example

Input: `examples/worked_example.synthetic.json` (top-level `synthetic_notice`). Golden output: `examples/golden_output.json`, byte-stable.

Run both commands from this package folder (`packages/genoarch_target_ext`). The first imports the six sibling packages that it composes, so their folders go on `PYTHONPATH` unless the packages are installed; the second puts them on the path itself. A test (`tests/test_readme_commands.py`) runs both lines as written and compares the first one's output with the golden file.

```
PYTHONPATH=../genoarch_schema:../genoarch_prov:../genoarch_resources:../genoarch_connectors:../genoarch_target:../genoarch_structure:. \
  python -m genoarch_target_ext run examples/worked_example.synthetic.json
python examples/build_examples.py --check
```

Walk-through of the output sections:

1. `b2_table_review`: the shipped rule table is a draft; the oracle and the engine agree on every case.
2. `b7_licence_wiring`: fourteen source tags and the conflicts between the spec and the register.
3. `b8_labels`: family-disjoint folds, the time split, the AT2 gate (no class has fifty held-out genes, so none is eligible), the baseline.
4. `b11_asof`: release selection for 2024-06-30; two sources keep no usable history, so the record is `not_reproducible`.
5. `b13_ui_json`: four display documents; negative evidence comes first; the class C panel is removed while it is off.
6. `s10_retrieval`: replay of six SYNTHETIC exchanges; an entry released after the date is kept out; observed-ligand sites wait for a reviewed list; coordinates are a link only.
7. `s10_admission`: the upload is refused by default; the other setting admits it as class D with its taint and lists the downstream refusals.
8. `assumptions` and `scope_scan`: the DEFAULT_ASSUMED rows used, and an empty wording scan.

The embedded `s09_bundle` is a copy of the SYNTHETIC bundle shipped with `genoarch_target`; it carries that package's own field name for the ClinGen gene copy-number score.

## Tests

`python -m pytest -q -p no:cacheprovider packages/genoarch_target_ext` from the repository root. The conftest refuses every outgoing connection. A test that needs the plan folder reads `GENOARCH_SPEC_DIR` (the folder that holds `stages/`) and skips when it is unset: with it set, the three spec example copies are compared byte for byte with their originals. A folder that lacks some of the originals also gives a skip, which names the folder the test expects and how many originals are not there (the test used to pass without comparing them). Task statuses with test names, the decision table and the notes for the integration step are in `docs/impl/IMP67/`.
