# IMP61 patch notes (written as proposals, none applied when written; item 1 of section 2 was applied in round 17 and the first two bullets of section 3 are done at this tip, see there)

This package edits no shared file and no other package. Each proposal is for the integration agent. Research use only.

## 1. Dependencies on the VER11 review of IMP24 (final report, 8 findings)

The base branch already holds the one IMP24 patch of VER11 (finding VER11-004, the genotype-gate boundary tests, as commit 0d3f6f7; the test is in `packages/genoarch_annotate/tests/test_inheritance.py`).
The other seven findings are open. None of the nine pool tasks depends on a fix that is missing, and none changes a classification in `DETAILS.md`.

| VER11 | Sev | Subject | Effect here and handling |
|---|---|---|---|
| 004 | P1 | gate boundary tests (S3-09, not in this pool) | in the base; no effect |
| 009 | P2 | `pyproject.toml` omitted sibling imports | done here: this package lists its six siblings and the README gives the `PYTHONPATH` line |
| 010 | P2 | free-text build echoed in `BUILD_UNSUPPORTED` | R12 open. The gnomAD client does not echo a typed build (tested) |
| 011 | P2 | an empty variant list reads as `complete` | R12 open; `run_3b_lanes` returns what R12 `run_3b` returns for an empty list (not changed, not tested here) |
| 014 | P2 | socket-guard tests asserted a bare `OSError` | done here: the guard raises its own class and the tests assert that class |
| 015, 016, 023 | P2 | build spelling, genotype shape, permits slot | interface work for INT09; this package consumes allele keys, not genotypes |
| 017 | P2 | three abstention shapes | lane and panel rows use the R12 shape through `genoarch_annotate.codes.abstention`; `lanes.SERVICE_RESOLVES` is a literal table to edit by hand if the shape changes |
| 019, 020 | P2 | no BA1 and BS1 flags; no S20 relabel input | not touched |
| 022 | P2 | licence class `lab` accepted and exempt from `open_only` | R12 open (owner decision). PanelApp snapshots here are class U; `run_tiering(open_only=True)` inherits the R12 rule |
| 027 | P3 | unknown panel id echoed by `PanelInputError` | `confirm_panels` raises with the code only (tested); `run_3c(use=[unknown id])` still echoes until R12 is fixed |
| 030 | P2 | three `risk_ledger` shapes | outputs reuse the R12 ledger untouched |

## 2. Proposed edits to other packages (not applied when written; item 1 was applied in round 17, the other items were not re-checked at this tip: UNVERIFIED)

1. `genoarch_interop/variant_key.py`: `is_canonical_key` used `KEY_PATTERN.match`, and the pattern ends in `$`, so a key followed by a line break passed. Applied in round 17 as `KEY_PATTERN.fullmatch(text)` (FIX09A, commit 995c0050cc71); a second agent (VER31A) confirmed it: the four new tests fail two and pass two on the parent and pass four at the commit. This package already guards with `fullmatch` in `gnomad.py`.
2. `genoarch_annotate/hgvs3b.py`, class `Reference`: accept an asset whose contigs carry `window_start` and a sequence shorter than `length`, once `asset.check_asset` passes, and refuse a real asset until `AssetTermsPolicy.terms_decision_recorded` is true. Today it needs complete SYNTHETIC contigs.
3. `genoarch_annotate/pipeline.py`: after the frequency rule, call `genoarch_annotate_ext.ancestry.representation_gate(state, ancestry_result)` for each variant, so that `RARE_RESOLVED` becomes `UNRESOLVED_ANCESTRY` where a required group is not directly covered. A reverse import (annotate importing ext) would be circular: pass the gate in through `Sources` or an optional hook.
4. `genoarch_annotate/panels3c.py`: name only the code in the `PanelInputError` for an unknown panel (VER11-027).
5. `genoarch_annotate/hgvs3b.py`, `run_3b(lanes=...)` still raises `LaneNotBuilt`; the entry point for the lanes is `genoarch_annotate_ext.lanes.run_3b_lanes`.
6. `genoarch_schema.AbstentionReason`: confirm with the SF6 owner whether `licence_forbids` stays a denial code (see `DETAILS.md`, conflict 6).

## 3. Proposed edits to shared files

- Root `README.md`, packages table: add `genoarch_annotate_ext` (annotation leftovers of Step 3, built under recommended defaults, SYNTHETIC replay only). Done at this tip: the row stands in `README.md` (INT12B U327-README, commit 18709cf2bf7b).
- `docs/ARCHITECTURE.md`, Step 3: one sentence that the leftovers live in `genoarch_annotate_ext` and compose `genoarch_annotate` by import. Done at this tip: the row stands in `docs/ARCHITECTURE.md` (INT12B U327-ARCH, commit 606256b96468).
- Message register (SI1) and card catalogue (SL11): `genoarch_annotate_ext.consumer.bundle()` holds the 29 proposed rows (`SI1-M175` to `SI1-M203`, continuing a register of 174 rows; the start is `ConsumerEditPolicy.first_row_number`) and 29 cards. `consumer.to_tsv(consumer.si1_rows(), consumer.SI1_COLUMNS)` prints the rows in the register's column order.
- Spec edits SB2-C1 to SB2-C12: `consumer.consumer_edits()` lists them with status `proposed, not applied`; a person approves each.
- Root checks need no change: no root file lists packages one by one (checked by search).

## 4. Wiring for INT09

- gnomAD: `Sources(vep=..., gnomad=GnomadClient(transport, clock=..., monotonic=..., sleeper=..., egress_gate_passed=<result of the consent check>), ...)`. The default transport refuses, so nothing is live until a person supplies one after the OD-018 decision.
- Service and registry lanes: build `Egress(gate_from_gov(record, now), {"self_hosted_worker": worker, "registry": registry_client})`, then call `run_3b_lanes(..., service=ServicePolicy(service="on"), egress=egress, workers={...})`. The destination names must be in the record's processor list.
- Tiering: `run_with_confirmation(...)` for the confirmation path; `retier(...)` after a panel refresh.
- Ancestry: `resolve_ancestry(...).to_s03()` gives the `ancestry` input of S03.
