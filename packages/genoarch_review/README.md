# genoarch_review

Layer L8, collaboration and review (spec: SL08 Collaboration and review). Offline and deterministic: it keeps records, it sends nothing.

Research use only. Not a clinical report and not medical advice. Nothing here gives a diagnosis, a treatment suggestion or a clinical classification.

What it builds, from the spec's backlog (the full status of every task is in the implementation report, not repeated here):

- a version of a dossier with item keys and hashes, and a diff between two runs of the same case (`VersionStore`, `diff_versions`, `apply_diff`);
- evidence notes with a coded motivation, screened before saving, append-only (`NoteBook`);
- decisions (retain, reject, unresolved) with a coded reason, kept as revisions, and a review state machine with a second reader and a bound hash (`VersionReview`);
- second-read files for a reviewer who works outside the platform (Mode L, `make_second_read_request`, `import_response`);
- a read-only share record with expiry and revocation (`ShareRegistry`);
- exports as Obsidian notes, BibTeX, RIS, a notebook and an `.eln` file, with the licence class applied on the way out;
- the record of an outward step as one human action on one case, with a single-use token and a state that moves only forward (`ExportLedger`).

## The one rule that matters

Human judgement sits beside computed evidence and never inside it. A note, a decision, a verdict or a sign-off has its own record type; none of them has a
field of an evidence item, and `tests/test_human_vs_computed.py` proves that a long review run leaves every computed field byte for byte the same.
Histories are append-only: a decision is revised by adding a revision, a note is resolved by adding a status event, an export row is superseded by a new row.

## Run it

```
python -m pytest -q -p no:cacheprovider packages/genoarch_review        # from the repository root
PYTHONPATH=packages/genoarch_review:packages/genoarch_schema:packages/genoarch_prov:packages/genoarch_gov:packages/genoarch_interop python -m genoarch_review.example packages/genoarch_review/examples/walkthrough.input.json
PYTHONPATH=packages/genoarch_review:packages/genoarch_schema:packages/genoarch_prov:packages/genoarch_gov:packages/genoarch_interop python -m genoarch_review.example --write-input walkthrough.input.json   # rebuild the input file in the current folder
```

The two example commands name the folders they need on `PYTHONPATH` (nothing is installed), and a test runs them in an environment that holds only that variable. No virtual environment, network, key or account is needed. The package imports `genoarch_schema`, `genoarch_prov`, `genoarch_gov`, `genoarch_interop`
and `genoarch_privacy` (its conftest puts the sibling folders on the path when it runs inside this repository).

## Worked example

`examples/walkthrough.input.json` is SYNTHETIC, not a real person: invented ids, invented items, a synthetic governance record copied unedited from
`genoarch_gov`. It walks two runs of one case through diff, notes, review, share and an outward step. The output below is `examples/walkthrough.golden.txt`
and a test compares it with a fresh run, line by line.

Walk-through of the output, in order:

1. Run 1 and run 2 are two dossier versions of the same case; the diff counts match the spec's example (1 added, 2 changed, 1 removed, 1 unchanged).
2. The note on run 1 is carried to run 2 and flagged "evidence changed since this note"; a follow-up tag goes to L4 as a human gap, never as a computed value.
3. The author is named as reviewer and the second read is refused with the spec's wording; the owner recalls, names another reviewer, and the endorsement binds to
   the decisions as they stand. Changing one decision would change the bound hash, so an endorsement of the old state is refused.
4. The collaborator's view carries a watermark and the licence rules; the class D item leaves as id and link only; the same view after expiry is refused.
5. The outward step needs a token issued in an interactive session: it is single use, a replay and an API-key session are refused, and "user says sent" is a
   statement by the user, not an act of the platform.
6. Exports are built and checked by this package's own checkers; the audit chain verifies.

```text
SYNTHETIC, not a real person
Research use only. Not a clinical report and not medical advice.
run 1: case_synth00001.v1 content cde85909 items 4
note note_1: tag needs_followup, to L4 as asserted_by=human calibrated=False
run 2: case_synth00001.v2 content d4af4943 items 4
diff 7f632ac1: added 1, changed 2, removed 1, unchanged 1
  added   S04 SYNTHG1 clinvar_record
  removed S08 SYNTHG1 novelty_check
  changed S05 SYNTHG1 gate
  changed S04 SYNTHG1 clinvar_assertion
  unchanged 1
apply diff to run 1 gives run 2: True
note note_1 on run 2: evidence_changed (evidence changed since this note)
submit naming the author as reviewer: OK, bound fb8f9912
second read by the author: REVIEWER_RECORDED_DECISIONS: Second read refused: you recorded decisions in this version. Ask the owner to assign another reviewer.
owner recalls: OK, state DRAFT, bound hash cleared True
submit naming the reviewer: OK, bound fb8f9912
flipping the reject to retain would bind 0c0cadab, so endorsement would be refused: True
endorse: OK (Endorsed: a second reader agreed with the decisions. Research use only.)
lock: OK, state LOCKED, single_reader False
computed evidence unchanged by the review: True
decisions as Phenopacket statuses: SYNTHG1=CANDIDATE, SYNTHG2=REJECTED
share: OK; Share created. Nothing was sent: tell the collaborator yourself.
collaborator view: OK, 4 items, watermark acct_collab_c d4af4943bce55ff4
class D item leaves as id and link only: ['item_key', 'licence_class', 'link', 'predicate', 'source', 'stage', 'subject']
view after expiry: EXPIRED
Nothing was sent. This action covers one case, one version and one destination; confirm it for SYNTHETIC-NODE to prepare the file. -> token OK
prepare: OK, state prepared_not_sent, audit_seq 12
replay of the same action: TOKEN_USED
attempt from an API-key session: SESSION_NOT_INTERACTIVE
user says sent: OK, state user_says_sent (an assertion; the platform sent nothing)
stale after a newer run: True
obsidian files ['Candidate SYNTHG1.md', 'Index.md'], link problems 0
bibtex entries 3, ris records 3, not written 0
notebook problems 0, evidence rows 4, eln files ['evidence.tsv', 'ro-crate-metadata.json']
audit rows 13, chain problems 0, actions ['decision.record', 'export.confirm_sent', 'export.permit', 'note.create', 'review.endorse', 'review.lock', 'review.recall', 'review.second_read', 'review.submit', 'share.grant', 'share.view']
gate check on the record itself (export, level 1): allow
```

## Public API

| Module | Names |
|---|---|
| `models` | `S15Item`, `S15Dossier`, `DossierVersion`, `ManifestEntry`, `build_version`, `Note`, `NoteTag`, `Subject`, `Decision`, `DecisionRevision`, `SecondRead`, `ReviewPolicy`, `ReviewEvent`, `Session`, `ShareGrant`, `ExportRecord` |
| `hashing` | `item_key`, `item_hash`, `decisions_sha256`, `bound_sha256`, `statement_sha256` |
| `versions` | `VersionStore`, `diff_versions`, `apply_diff`, `verify_diff`, `describe_diff`, `VersionDiff`, `carry_notes`, `CarriedNote`, `carry_decisions`, `CarriedDecision` |
| `review` | `VersionReview` (open, record_decision, submit, recall, open_second_read, request_changes, endorse, return_to_draft, lock, reopen, withdraw), `Outcome`, `subject_key` |
| `notes`, `screen` | `NoteBook`, `L4HumanGap`, `ScreenResult`, `screen_from_assess` |
| `shares` | `ShareRegistry`, `ShareView` |
| `outward` | `ExportLedger`, `ActionToken`, `release_message` |
| `exports` | `export_obsidian`, `check_obsidian_links`, `export_bibtex`, `export_ris`, `Reference`, `export_notebook`, `check_notebook`, `export_eln`, `build_review_crate`, `evidence_tsv`, `safe_name`, `zip_bytes` |
| `bundle` | `make_second_read_request`, `verify_request`, `make_second_read_response`, `verify_response`, `import_response` |
| `audit` | `AuditChain`, `verify_rows`, `AuditRejected` |
| `permissions`, `phenopacket_map`, `licensing` | `MATRIX`, `ACTIONS`, `allowed`, `cell`; `interpretation_status`, `genomic_interpretations`, `assert_no_causal_status`, `STATUS_MAP`; `export_view`, `attribution_lines`, `CLASS_C_LABEL` |
| `vocab` | `MESSAGES` (the spec's refusal texts), `OUTCOME_CODES`, `OWNER_DECISIONS`, `RUO_NOTICE` |

Every public call takes the time and the ids from the caller; nothing reads a clock or a random source.

## Integration shims

A shim is a small local model named after a stage this package needs and that is not in the repository yet. Each is marked `integration shim` here and in the code.

| Shim | Stands in for | Where |
|---|---|---|
| `S15Item`, `S15Dossier` | the S15 dossier item and dossier (stage, subject, predicate, object, source, value, licence class, attribution) | `models.py` |
| `Session` | the F2 and SL06 user session (kind `interactive_human`, `api_key` or `automation`) | `models.py` |
| `AuditChain` | the F2 audit append (`gov.audit_append`): a hash-chained row list of ids, hashes and codes only | `audit.py` |
| `L4HumanGap` | the L4 follow-up row (`asserted_by=human`, `calibrated=False`, no text) | `notes.py` |
| case-grant fields in `ShareGrant` | the F2 case grant (`see`, `comment`) | `models.py` |
| `screen_from_assess` adapter | the privacy screen of free text (SF3), through `genoarch_privacy.assess` | `screen.py` |

## Owner decisions

All seven are the owner's. Each is built to the spec's recommended default, exposed as a constant or a parameter, with status `RECOMMENDED_DEFAULT_OWNER_HAS_NOT_DECIDED`.

| Id | Topic | Default built |
|---|---|---|
| D-SL08-1 | hosted collaboration storage | Mode L files only; no database, no hosted mode |
| D-SL08-2 | bearer-link sharing | off; a link grant is refused unless `link_sharing=True` is passed |
| D-SL08-3 | self-addressed digests | in-app only; nothing is sent, no digest builder |
| D-SL08-4 | sign-off wording, who locks, single-reader labs | the owner locks; `single_reader_ok` is False and, when True, the label shows on the event |
| D-SL08-5 | actor id after account deletion | not built (UNVERIFIED) |
| D-SL08-6 | RO-Crate version of the `.eln` export | `ro_crate_version`, default 1.2 |
| D-SL08-7 | imported panels private until terms are read | panels not built |

## Not verified

- The reason-code pattern (`[a-z][a-z0-9_]{1,63}`) and the five seed codes (only `phenotype_mismatch` is in the spec) are this package's pick.
- Share expiry of at most 90 days, link expiry of at most 30 days and a 900 second token are the spec's picks, held as constants.
- RIS tags and line endings come from a secondary read; the original specification was not read. The `.eln` and nbformat structures come from the spec's notes, not from
  the formats' own text; nbformat is not installed here, so `check_notebook` is this package's own structural check. An owner-run import of the `.eln` file has not been done.
- The Phenopacket mapping uses field names found in `genoarch_interop`; the Phenopacket `Update` message was not read. Decisions map to `CANDIDATE`, `REJECTED` and
  `UNKNOWN_STATUS` only, never to a causal status.
- The audit action names (`share.grant`, `export.permit` and the others in `vocab.ACTIONS_AUDIT`) are this package's names, pending the F2 table.

## What this does not do

No network, mail, webhook or matchmaking call; no database, row-level security or migration; no hosted mode; no browser interface or static viewer; no replay of
knowledge as of a date (`record_as_of` filters stored versions, it does not rebuild them); no gene panels; no inbound match import or triage; no inbox or
digests; no calibration on real data. An outward step is a draft plus a recorded human confirmation, and the platform never sends it.
