# IMP81 patch notes

Research use only. Nothing below is applied: the package `packages/genoarch_collab_training_ext/` edits no shared file and no other package. Each item is a proposed
change for an integration step or for the owner.

## Proposed diffs

1. Per-package CI step: if the workflow lists packages by name, add `genoarch_collab_training_ext`. Which file holds the list was not read (UNVERIFIED); the package suite needs no
   network, no environment variable and about 20 seconds on this machine.
2. `genoarch_review/vocab.py`, `ACTIONS_AUDIT`: SL08 4.8 rule N5 says the log records "draft prepared". The vocabulary has no action for it. This package keeps a local `DraftLog`
   (state `draft_prepared`, no address). If the audit chain should hold it, add one action (for example `invite.draft_prepared`) and let `prepare_mailto` write it.
3. `genoarch_training/policy.py`, rule DC-12, and the envelope schema: the lint accepts kind A only. The gallery gate in this package admits kind B (a stand-in) and kind C under
   D-SL11-1 options (b) and (c) through its own checks (`KindBCase`, `lint_kind_c`). If the owner picks (b) or (c), the training package needs one lint for all kinds.
4. `genoarch_review/permissions.py`: `allowed` raises a `KeyError` that repeats an unknown role (finding VER15-29). This package wraps it (`role_allowed` in `_base.py`); the fix belongs in
   the review package.

## Dependencies on defects and fixes in the second-agent reviews (read, not applied)

| Finding | Package | What this package depends on |
|---|---|---|
| VER15-03 (limit tests, fix on a review branch) | genoarch_review | `share_notice` reads `SHARE_MAX_DAYS` and `LINK_GRANT_MAX_DAYS` from the vocabulary; a changed constant changes the notice text |
| VER15-20 (audit vocabulary is not in `genoarch_prov` event kinds) | genoarch_review | the rows `panel.publish`, `match.import`, `match.triage` belong to the review chain only |
| VER15-29 (`KeyError` repeats the value) | genoarch_review | wrapped here, see item 4 |
| VER15-37 (a malformed expiry raises `ValueError` in `ShareRegistry.grant`) | genoarch_review | callers of `share_registry_for` inherit it |
| V17-IMP49-002 (DC-07 sees ISO dates and plain addresses only) | genoarch_training | `admit` for kind A and the base check of `build_kind_c` use `lint_envelope`, so they inherit the limit |
| V17-IMP49-005 (`A10CaseSpecV1` shim; `SYNTH-nnnn` fails the shared case id pattern) | genoarch_training | kind C ids use the same `SYNTH-nnnn` form, so shared models cannot validate them yet |

## Spec conflicts and gaps (followed the specs; none decided by the owner)

| File and section | Wording one | Wording two | Followed |
|---|---|---|---|
| SL08 2.2 against the `PanelVersion` type | every table carries `case_id` | `PanelVersion` has no case field | the workspace id stands in as the scope id of the audit row |
| SL11 4.1 kind B against the R13 brief, item 7 | a real individual, never called synthetic | every JSON example carries `synthetic_notice` | this package loads a SYNTHETIC STAND-IN only (reserved PMID) and never a real record |
| SL08 4.8 N3 against this package | a body holds the event kind and a sign-in link | the package has no address of the app | the body holds the sentence and a reference id |
| SL11 section 2 `_label` against the R13 brief, item 7 | `_label` starts with SYNTHETIC | `synthetic_notice` carries the exact line | kind C envelopes carry both |
| SL08 D-SL08-6 | two options for the crate version | no recommended default | no default assumed; IMP48 takes the version as a parameter |
