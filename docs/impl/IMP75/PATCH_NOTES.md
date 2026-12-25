# IMP75 patch notes: changes this package needs in files it must not touch

Created 2026-12-25. Nothing below is applied; an integration agent decides. Specs are named by file name only.

## Shared files (root, CI)

1. CI per-package step: add `packages/genoarch_svcnv_ext` to the list of packages the job runs, if the job lists them (how the list is kept was not read: UNVERIFIED). The suite takes about 16 s on Python 3.12 and 23 s on 3.13 under `nice -n 10`.
2. Root `pyproject.toml` ruff settings are used as they stand (line length 160; the package is clean at ruff 0.17.8 and 0.4.0).

## Other packages (proposed diffs in words; each is a defect or gap this package works around)

| Package | Proposal | Why (this package's workaround) |
|---|---|---|
| genoarch_svcnv `GeneTable` | Refuse an empty table in `analyse` or in `GeneTable.__init__` (VER11-006) | `gene_models.read_gene_models` raises `GeneTableError` for an empty or no-select table |
| genoarch_svcnv `load_dosage_snapshot` | Remove the default `synthetic=True` (VER11-012) | `snapshots.dosage_changes` takes `synthetic` with no default |
| genoarch_svcnv `licence_gate` | VER11-005 is already fixed on the base branch (a decision opens a resource only when it equals the name in its policy row); `licence.require_licence` depends on that behaviour and a test pins it | n/a |
| genoarch_svcnv `harness` | A5 (repeat thresholds against the catalogue) is `NOT_RUN` there; `genoarch_svcnv_ext.repeats` can supply it. Do not import this package from `genoarch_svcnv` (it depends on it): run A5 from the integration layer or move `repeats.py` into `genoarch_svcnv` | S20 section 8 A5 |
| genoarch_svcnv, genoarch_connectors | Give `tool_route` verdicts (`licence.TOOLS` table) a home next to `licence_gate`; add a connector policy field for identifier-only lookups | SF3 section 4.6 has no egress level for an NCT id or an application number (SX3 conflicts table); `registry_worker` declares E0 as an assumption |
| genoarch_casebook `Ledger` | Add a purge step that applies `withdrawal.retained_view` to stored entries and keeps the receipts so `verify_chain` still passes (the ledger keeps superseded entries today) | SX3-21 and SX3-D6; physical erasure is the owner's and counsel's step |
| genoarch_casebook `corpus` | Accept `read_store_cases` output (or move the reader in) once the Store layout and its case-data terms have been read (SX3-D3, SX3-09) | the reader here reads a stand-in shape |
| genoarch_casebook `candidates` | Use `registry_worker.ConnectorStatusSource` as the live status source after its shapes are checked against recorded real responses | response shapes were not read (spec section 3) |
| S03 package (`genoarch_annotate`) | Exclude SV and CNV records as `routed_to_S20`; relabel an `ar_hom` SNV inside an S20 loss as `ar_comp_het` with the flag `hemizygous_in_deletion` and accept event ids in `models.*.variants` | `contract_edits.exclusion_reason`, `relabel_hemizygous` (D-S20-6) |
| S04 package (`genoarch_variants`) | Reword the no-computational-evidence line for SV and CNV; accept `suggested_evidence` only through `user_evidence` after a person accepts it and gives a citation | `contract_edits.gate_suggested_evidence`, `S04_LINE` |
| S05 package (`genoarch_reconcile`) | Admit `sv-<chrom>-<start>-<end>-<type>` in the `VariantId` pattern; read S20 `resolves_with` as `rna_or_sv_analysis` | `contract_edits.EVENT_ID_PATTERN`, `read_resolves_with`; VER11-021 lists the same mismatch |
| S06 package (`genoarch_mechanism`) | `variants[]` gains `class` (SNV_INDEL, SV, CNV, REPEAT) and `genes[]`; event verdict is the best gene LLR minus ln(k) | `contract_edits.s06_variant_entry`, `event_verdict` |

## Register and schema proposals (text for the owner's registers, not code)

- SI1 register: the eight message rows, as `shared.si1_message_rows()` prints them (reason, row, A10 class, detail, next action, `resolves_with`).
- A10 `resolves_with` closed list: add `pin_corpus`, `card_added`, `dossier_hash`, `person_confirm` (SX3-D4 default: add now; the owner may defer to OD-044). `shared.resolves_with_members` shows both outcomes.
- A10 reason class `none` (two 17f page-level refusals) has no value in the schema package (VER15-23); `a10_entries()` writes `platform_value: null` for them.
- Spec conflicts that touch other files: SX3 `hypothesis_key` is serialised `hypothesis_hash` in `genoarch_casebook` (VER15-30; the secret scan flags `*_key` beside a hex value); this package follows `genoarch_casebook`.

## Open defects this package depends on

| Finding | Effect here |
|---|---|
| VER11-006 (empty gene table gives VUS with no abstention) | worked around in `read_gene_models`; `overlap_report` over a hand-built empty `GeneTable` would still return an empty list |
| VER11-012 (`synthetic=True` default) | worked around by a required argument |
| VER15-23 (`sha256:` prefix against bare hex) | `corpus_store` pins use the casebook prefix form; `snapshots` use bare hex (the schema form); both are tested separately |
| VER15-15 (`reported_disease.label` is a plain string, spec says Quoted) | `corpus_store` keeps the casebook's plain label |
| VER15-17 to -20 (audit action names are not in `genoarch_prov` EVENT_KINDS) | this package writes no audit events |
