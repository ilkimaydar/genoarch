# IMP54 patch notes: changes to shared files (proposed, not applied)

IMP54 adds only `packages/genoarch_intake_ext/` and this folder. No shared file was edited. Each item below is for the integration agent, and several wait
for an owner decision. Nothing here was run in CI.

## 1. Nothing is needed for lint or for the package's tests

`.github/workflows/ci.yml` and the `Makefile` already run `ruff check ... packages` and one pytest session for each folder under `packages/`, and
`requirements-dev.txt` already lists `hypothesis` (the property tests skip without it). The new package is therefore picked up with no edit. Checked by
reading those three files on the branch; the workflow itself was not run.

## 2. S05: accept source `S19` (task 9, OWNER: edits S05, theme TH21)

The L4 adapter (`genoarch_intake_ext.l4`) offers S05 items with `kind` `intake_item` (already in S05's extended kind list) and `source` `S19` (not in
S05's source list). Until S05 accepts the source, `to_s05_model` returns the abstention `ADAPT_S05_SOURCE_NOT_ACCEPTED` instead of raising.

```diff
--- a/packages/genoarch_reconcile/genoarch_reconcile/models_s05.py
+++ b/packages/genoarch_reconcile/genoarch_reconcile/models_s05.py
@@ class NextEvidence(Strict):
-    source: Literal["S01", "S03", "S04", "S05", "5a", "5b", "6a"]
+    source: Literal["S01", "S03", "S04", "S05", "S19", "5a", "5b", "6a"]
```

The S05 specification (section 2, `NextEvidence`) needs the same one-word change, which is the S05 owner's edit. After the diff is applied, the test that
expects the abstention skips itself and the test that expects acceptance runs (`tests/test_l4.py` decides from the model, so no test edit is needed). If the
S05 owner prefers another spelling for the source, change `S19NextEvidence.source` in `l4.py` and its test; the choice is one constant.

## 3. Draft of the validator job (task 8, LICENCE D-S19-5; not ready to apply)

The spec lists phenopacket-tools as GPL-3.0, to be run in CI only. `genoarch_intake_ext.ci_job` plans the files and takes one verdict per file from an
injected runner; it never imports the tool. A workflow would have to supply the runner. The sketch marks what is not known; every `<...>` below must be
filled by a person who has read the tool's own documentation, and none of it is verified.

```yaml
# new file .github/workflows/phenopacket-validate.yml (sketch)
name: Phenopacket validation
on:
  pull_request:
    paths:
      - "packages/genoarch_intake_ext/**"
permissions:
  contents: read
jobs:
  validate:
    runs-on: ubuntu-latest
    timeout-minutes: 15
    steps:
      - uses: actions/checkout@<same pinned commit as ci.yml>
        with:
          persist-credentials: false
      - uses: actions/setup-java@<pinned commit to be chosen>
        with:
          distribution: <owner choice>
          java-version: <minimum version from the tool's documentation>
      - name: Get the validator at a pinned release (GPL-3.0: used here only, never copied into the repository)
        run: <command to be written after reading the tool's documentation>
      - name: Validate the files that the exporter wrote
        run: <command and exit-code convention to be written; the runner passed to run_job must return 0 for a pass (assumption)>
```

Two gaps stand in the way. The exporter that writes the files (task 7) is not part of this wave, so there is nothing to validate yet. And the licence
reading is the spec's table row, not a read of the licence text. The job should stay a draft until the owner settles D-S19-5.

## 4. What an integration agent wires, in one place

| Consumer | Call | Notes |
|---|---|---|
| S01 | `to_s01(case, result)` then `s01.findings(feed)` | builds `genoarch_phenotyping.Finding` rows; the universe word depends on `AdapterPolicy.other_universe_lists` |
| S02 and 2b | `to_s02(case, result)` then `s02.declared_for_s02(feed)` | `SB1ThinTest` is a shim until 2b has a class; coverage words are passed through unmapped |
| S03 | `to_s03(result, policy)` then `s03.ancestry_for_s03(feed)` | a laboratory-derived ancestry statement abstains under the default; no weights are invented |
| S04 | `to_s04(result)` | `S04PriorReport` is a shim: S04 has no slot for prior reports |
| S08 | `to_s08(result)` then `trigger_events(baseline, case_id=..., observed_on=...)` | the date is the caller's; events go through `genoarch_routing.triggers.make_event` |
| S05 (L4) | `to_next_evidence(result.requests, policy)` | see item 2 |
| hand-off | `AnnotateTranscriptMapper(reference, run_utc)` passed to the `genoarch_intake` hand-off | only a SYNTHETIC reference was available; a real F5 snapshot is not read |

## 5. Not proposed

`docs/ARCHITECTURE.md`, the root `README.md` and `pyproject.toml` were not read for this note, so no line is proposed for them (UNVERIFIED whether the
package list there needs a row).
