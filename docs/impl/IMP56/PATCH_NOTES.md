# IMP56 patch notes: proposed changes to files this output does not own

Output IMP56, SF3 leftovers (`packages/genoarch_privacy_ext`). Created 2026-12-25. Research use only. Nothing below is applied: each item is a proposal for the
integration step, written because IMP56 may touch only its own package, this folder and one vault note. Every statement about another package was read in its source
in this session; anything not read is marked UNVERIFIED.

## 1. No CI or Makefile change is needed

`Makefile` (target `test`) and `.github/workflows/ci.yml` loop over `packages/*/` and run one pytest session per folder, and `ruff check` covers `packages`. The new folder is
picked up by that loop. The package finds its sibling packages through its own `conftest.py` (no install step).

## 2. S08 (`genoarch_routing`): let the export gate use the F3 proposal

`genoarch_routing.exports.generalise_terms(terms, parents, depth)` climbs a caller-supplied parent map by `depth` steps. It does not read the reference corpus and does not call F3,
so the S08 diff does not show which ladder level clears the person's limit. Proposed wiring, as a sketch for the S08 owner (not a patch):

```text
before export, in the S08 gate:
    proposal = genoarch_privacy_ext.propose_generalisation(corpus, view, tau)      # tau from the governance record
    proposal.status   -> "no_change" | "proposed" | "none_clears"
    proposal.ops      -> drop_gene | replace_term | drop_term | counts_only   (the diff S08 shows the person)
    proposal.what_leaves() -> the view at the level that clears the limit
the S08 depth knob stays as a manual override; the proposal only fills the default.
```

Open points: the S08 `depth` knob and the ladder levels are different scales (UNVERIFIED which one the owner wants as the default); g2 uses an information-content cap of 4.0 bits
(`IC_CAP_BITS`, an UNVERIFIED pick).

## 3. `genoarch_privacy.detect.split_chunks`: no overlap between chunks

`split_chunks` cuts long text at a line break, else at the last space before the limit, else at the limit itself, and the chunks do not overlap. In text with no space and no line break
an address that straddles the limit can be cut (the harness measured 23 of 46 positions found whole). `assess` refuses such text first through its language and noise check, so no
leak follows today (`blocked_before_scanning` is true in the harness), but the chunker is open to it if that check is relaxed. Proposal: overlap consecutive chunks by at least the longest
span a pattern rule can match, and drop hits that fall wholly inside the overlap of the earlier chunk. The number is for the maintainers to set; `harness.chunk_boundary_check` is the test to run.

## 4. `genoarch_privacy` ID rule: a digit is required

The canary audit found that an identifier-like token in the record-number position is read as an identifier only when it contains a digit. A digit-free token (letters only) passed to the
report text unchanged in 4 of 1000 canaries before the generator was changed to put a digit in every token except a fifth that are letters only on purpose. Whether letters-only record
numbers exist in the deployments is UNVERIFIED. If they do, the rule needs a context-based branch (a label such as MRN before the token).

## 5. cgr 1.1 and the two governance projections (F1, `genoarch_gov`, `genoarch_schema`)

`cgr_proposal.cgr_delta()` is the proposed change as data: one optional enum field `reid_tau` (0.02, 0.05, 0.10; default 0.05), version 1.0 to 1.1, tightening at once and loosening only
with a live attestation. `cgr_proposal.projection_conflicts()` lists the fields by which `genoarch_privacy.models.GovProjection` and `genoarch_gov.PROJECTION_FIELDS` differ. At the time of
writing: common are `data_class`, `deployment_kind`, `egress_ceiling`, `generative_model_use`, `governance_hash`; only the privacy projection has `contains`, `deid_method`,
`governance_id`, `processors_allowed`, `record_version`, `reid_tau`; only the gov stage view has `contains_free_text`, `controlled_access`,
`licence_mode`, `operator_profile`, `retention_class`, `sharing_level`, `status`. Integration choice (not made here): one projection, with `reid_tau` and `contains` added to the gov
stage view, or an adapter in `GovRecordGate` (this package already reads the gov record through `genoarch_gov.check`, not through the privacy projection).

## 6. Proposed rows for shared documents (text only)

* `docs/ARCHITECTURE.md`, package table: `genoarch_privacy_ext` | SF3 leftovers: ladder, egress choke point, canary audit, recall harness, acceptance report | depends on `genoarch_privacy`, `genoarch_gov`, `genoarch_prov`, `genoarch_variants`.
* `README.md`, package list: one line with the same words.
* `tests/guards/secret_allowlist.txt`: no entry is needed; the package holds no key-like field name (a test checks this), and hash values are held under `*_hash` names.
