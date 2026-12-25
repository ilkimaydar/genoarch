SYNTHETIC, not a real person

# Release notes: R1-rc2 (SYNTHETIC EXAMPLE)

SYNTHETIC EXAMPLE. Every case, number and release id below is invented to show the layout; none comes from a real run. Real notes are generated from the pin diff, the code and model diff, the golden diff and the register of numbers already quoted.

Research use only. [Approved notice text from the A9 compliance note goes here; the lint compares it character by character with every other surface.]

Date: 2026-12-23. Status: candidate, not released (see "Not run").

## In plain words

This candidate moves the phenotype ontology from release A to release B (both synthetic). Two answers on our reference cases changed and both changes trace to the ontology update. One check could not be run on the new data, so no release has been declared and the previous release stays current.

## Numbers that moved

| Number quoted earlier | Before | After | As-of label | Cause | Should the old number still be quoted? |
|---|---|---|---|---|---|
| Top disease for reference case SYN-021 | D4 | D7 | latest release | data pin (ontology A to B) | No. The old answer used ontology A. Quote it only with that label. |
| Step 1 share of cases passing the specificity gate at budget 0.10 | 0.49 | 0.47 | latest release | data pin (ontology A to B) | Only with the label "ontology A". The new value is below the 0.479 target, so the margin-threshold gate is used instead. |
| Ranking of genes for reference case SYN-014 | G1, G2, G3 | G1, G3, G2 | latest release | data pin, no change in the set | Yes: the same three genes appear; only their order inside the top three changed (rule: rank set). |

Each row names its cause by the release-delta method (S08 section 4.4): the smallest set of changed resources that reproduces the change, plus a replay with old data and new code to separate code effects from data effects.

## Added

- Reference case SYN-ABS-01 for the "no measured actives" abstention.

## Changed

- Phenotype ontology release A to release B (version and date are shown on every output; the ontology content is not altered).
- Step 1 specificity gate: the margin-threshold gate replaces the budgeted gate because the budgeted gate missed its target on ontology B.

## Deprecated

- None.

## Removed

- None.

## Fixed

- None.

## Security

- None.

## Not run

- S05 A2 (error rate of the reconciliation gate): last measured on ontology A, so the measurement does not carry over. Reason code PIN_DRIFT. Resolved by re-measuring on the candidate pins.

## Pins

| Resource | Before | After |
|---|---|---|
| Phenotype ontology | release A (synthetic) | release B (synthetic) |
| Phenopacket Store | 0.1.27 | 0.1.27 |

## Evaluation labels

Step 1 accuracy numbers are quoted as "latest release, own-source overlap reported beside the number" until the source-deletion runs are reviewed (SL10 section 8.2, item 5). Reference cases are regression checks: they show that answers did not change without a cause, not that answers are correct.

## Earlier releases

- R1-rc1 (2026-12-20) [YANKED]. Reason: a reference case changed without an attribution. The `current` pointer was moved back; see the corrections log.
