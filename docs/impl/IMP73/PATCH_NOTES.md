# IMP73 patch notes: proposed changes to shared files and dependencies on open defects (created 2026-12-25)

IMP73 added only `packages/genoarch_landscape_ext/` and this file (plus one vault note outside the repository). Nothing below is applied; each item is a proposal for
the integration agent or the owner. Branch `impl-imp73-2026-12-25`, cut from `integration-r12-2026-12-25`.

## 1. Wiring (root files, not edited)

* Makefile and CI: add `packages/genoarch_landscape_ext` to the per-package test list, after `packages/genoarch_landscape` (`pytest -q -p no:cacheprovider
  packages/genoarch_landscape_ext`; under 20 seconds, no network, no environment variable). `conftest.py` puts the sibling packages on the path.
* Root `pyproject.toml`: no change; ruff 0.4.0 and 0.17.8 pass with line length 160 and rules E, F, W, I.
* README.md: one line for the new package.

## 2. Runner (A10): the hard stop of spec 4.7 (decision D-S21-2, register OD-086, DEFAULT_ASSUMED `soft`)

Spec 4.7 says a hard stop needs a researcher acknowledgement and an A10 change. This package only decides; it does not run anything. Proposed runner change, used only
when the owner picks `hard`:

```
decisions = genoarch_landscape_ext.stopgate.gate_run(landscape.outputs, settings, acknowledgements)
blocked = genoarch_landscape_ext.stopgate.blocked_disease_ids(decisions)   # do not start Step 9 for these disease identifiers
# show decision.notice as the banner; store each Acknowledgement (rank, disease id, reason set, role word, UTC time) in the run record
```

The soft mode (default) needs no runner change: Step 9 runs and shows the notice beside its results.

## 3. Wording: the echo guard (VER16-05, VER16-06; the owner-register row OWN05-102 holds the question)

`audit.safe_label(label, disease_id)` returns the identifier when a free-text label trips `lint_strict`. The R12 engine still copies labels into its fixed
sentences (`genoarch_landscape.templates`, ambiguous-mapping text). Proposal: move `lint_strict` and `safe_label` into `genoarch_landscape.templates` so that the R12
package guards its own sentences, and let this package re-export them. Whether echoed text is to be marked, relaxed or refused is an owner decision (the review names
it); the cautious default is built and labelled DEFAULT_ASSUMED.

## 4. Registry: the `optional` flag

Unchanged proposal of `docs/impl/IMP46/PATCH_NOTES.md` item 1 (`StageSpec.optional`). This package does not need it.

## 5. One adapter for S09 to S21 (IFC03-A08, TH29, VER16-22)

`upstream.s09_flat_block` reads the nested S09 names (`mechanism.set`, `modalities.supported`) and writes the flat S21 names. If the specs are aligned on one spelling,
the adapter becomes a pass-through; if S09 exports the flat block itself, delete it. S05 side: `candidates_from_s05` needs a caller-supplied symbol-to-Ensembl table
(TH04, option a); no mapper exists on the branch.

## 6. Dependencies on defects and fixes of the reviewed R12 package (second-agent review VER16, read, nothing applied)

| Finding | State in the table | What this package does about it |
| --- | --- | --- |
| VER16-06 (P1, IMP46), VER16-05 (P1, IMP39) free text copied into a fixed sentence | open: proposed | `safe_label` is the guard, offered not wired; the example labels are clean. The engine echoes labels until section 3 is applied |
| VER16-11 (P2, IMP46) validation error repeats the failing value; `VER16_IMP46_proposed_p2.patch` not committed | open: patch proposed | the adapters in `upstream` and the ingest modules raise closed codes and repeat no value (tests); a caller who validates an R12 model directly still sees the value until the patch is applied |
| VER16-22 (P2, IMP46) flat against nested S09 names | open: spec conflict | `s09_flat_block` (section 5) |
| VER16-26 (P3, IMP46) the spec sentence trips the dossier guard | open: documented | no copy of that sentence here; the gate texts are this package's own wording and are scope-scanned |
| VER16-19 (P2, IMP45) lint recall | open: proposed | `lint_strict` adds phrase families; shown on constructed positives only, not measured against real text |
| VER16-28 (P3) `importorskip` without a reason | open | this package's two skips (`genoarch_target` golden output, R12 golden summary) carry reasons |

## 7. Questions for the spec owner

1. D-S21-1 (OD-044, OD-050): the adapters do not depend on the two-node placement, so no setting exists; confirm that a label in the README is enough.
2. D-S21-3 and D-S21-6 were built in R12 without a label; the README names them as DEFAULT_ASSUMED (OD-017 for the share-alike policy, OD-089 for the thresholds).
3. OD-089 pairs D-S21-6 and D-S21-7 in one row; this package labels only the cut-offs of D-S21-7 in its settings object.
4. The real layouts of the Orphadata files, the designation export and the seed tables are unread: each stand-in contract changes in one place when they are read.
