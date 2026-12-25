Research use only. Not a clinical report and not medical advice.

# genoarch_collab_training_ext (IMP81)

Leftovers of two layers of the Undiagnosed Disease Platform: collaboration and review (SL08) and documentation, training cases and accessibility (SL11). The two
layers were built in R12 as `genoarch_review` (IMP48) and `genoarch_training` (IMP49). This package holds the tasks that the R12 selection rule left out because
the specs flag an owner decision or a licence reading. They are built here to the spec's recommended default, and every output that depends on such a choice is
labelled `DEFAULT_ASSUMED` with the decision id. The owner has decided none of them. Every case and every example file is SYNTHETIC. Nothing here sends a message,
calls a service or reads a real person's data. The output is research triage material only.

It composes the sibling packages by import (`genoarch_review`, `genoarch_training`, `genoarch_routing`, `genoarch_resources`, `genoarch_schema`, `genoarch_prov`) and
copies none of their code.

## The pool and what became of it

Hours are the specs' estimates. `BUILT_IN_R12` means the task exists in the named package and is dropped here; this package then only adds the labelled default.

| Task | Status | What this package holds | Flag and decision |
|---|---|---|---|
| SL08/3 review states, four-eyes, bound hash | BUILT_IN_R12 (IMP48) | `review_policy_for`: single-reader sign-off only in a workspace of one member, labelled | OWNER D-SL08-4, `DEFAULT_ASSUMED` |
| SL08/7 named read-only grants, link grant | BUILT_IN_R12 (IMP48) | `share_registry_for` (link sharing off), `share_notice` | OWNER D-SL08-2, `DEFAULT_ASSUMED` |
| SL08/11 notebook and `.eln` exports | BUILT_IN_R12 (IMP48) | nothing: D-SL08-6 (crate version) has no recommended default in the spec, so none is assumed | OWNER D-SL08-6 |
| SL08/13 panels, import, `curated_input` | BUILT | `PanelStore`, `parse_panel_text`, `curated_input_stamp`, `panel_leaks`; imported panels stay private until a person records that the terms were read; read from a fixture only | LICENCE, D-SL08-7 `DEFAULT_ASSUMED` |
| SL08/15 export ledger, inbound import and triage | PARTIAL (ledger in IMP48) | `MatchBook`, `parse_reply`, `build_node_payload`; the platform is not a node | OWNER D50 `DEFAULT_ASSUMED`; the matching service text was not read |
| SL08/17 inbox, prepared mail drafts, no-egress guard | BUILT | `Inbox`, `prepare_mailto`, `DraftLog`, `build_digest` (off), `egress_findings` | OWNER D-SL08-3 `DEFAULT_ASSUMED` |
| SL08/19 notices and wording pack | BUILT as drafts | `WORDING`, `render_pack_markdown`; every item `DRAFT_PENDING_COUNSEL_REVIEW` | OWNER and counsel |
| SL11/B2 policy file, envelope, lint | BUILT_IN_R12 (IMP49) | `admit`: the gallery gate for composition and review | OWNER D-SL11-1 `DEFAULT_ASSUMED` |
| SL11/B3 generator, five reviewed cases | PARTIAL (IMP49 has the generator) | `gallery_gaps`, `ReviewRecord`: the roles and the signature come from a person; the full index is not read | OWNER D-SL11-1; LICENCE HPO, Orphadata terms UNVERIFIED |
| SL11/B4 overlap on a pinned store | PARTIAL (IMP49 has the plain metric) | `closure_overlap`, `threshold_study`, `load_store_fixture`, on a SYNTHETIC fixture; the real store is not read | OWNER D-SL11-7 `DEFAULT_ASSUMED`; LICENCE BSD-3, Zenodo UNVERIFIED |
| SL11/B5 kind B loader | PARTIAL | `load_kind_b_stand_in`, `run_external_validator`: a stand-in only, the real validator is not bundled | OWNER D-SL11-1 |
| SL11/B6 kind C spiked genotype | PARTIAL | `toy_background_vcf`, `spike`, `build_kind_c`, `lint_kind_c`, `external_spiker_plan` (NOT_RUN) | OWNER D-SL11-4 `DEFAULT_ASSUMED`; LICENCE Apache-2.0 UNVERIFIED |

## Decisions built under a default

The choice sits in `ExtSettings`; a test in this package shows that another value changes the output.

| Decision | Spec | Topic | Value in force | Setting |
|---|---|---|---|---|
| D-SL08-2 | SL08 | bearer-link sharing | off | `link_sharing` |
| D-SL08-3 | SL08 | self-addressed email digests | in_app_only | `digests_enabled` |
| D-SL08-4 | SL08 | sign-off wording, who locks, single-reader labs | owner_locks_single_reader_up_to_1_members_labelled | `single_reader_up_to_members` |
| D-SL08-7 | SL08 | imported panels stay private until their terms are read | private_until_terms_read | `imported_panels_private_until_terms_read` |
| D50 | SL08 | matchmaking node role (section 4.7) | prepare_files_only | `node_mode` |
| D-SL11-1 | SL11 | demo-case gallery composition and review | A_only | `gallery_composition` |
| D-SL11-4 | SL11 | background for kind C | toy_vcf | `kind_c_background` |
| D-SL11-6 | SL11 | accessibility claims | tested_against_named_tools_no_conformance_word | `(wording rule in text.py)` |
| D-SL11-7 | SL11 | store pin for demo and golden cases | 0.1.27 | `store_pin` |

## Public API

| Area | Names |
|---|---|
| Settings and labels | `ExtSettings`, `DefaultLabel`, `DECISIONS`, `DEFAULT_ASSUMED`, `UNVERIFIED` |
| Wording pack (task 19) | `WORDING`, `WordingItem`, `INBOX_LABELS`, `STATUS_DRAFT`, `render`, `render_pack_markdown`, `share_notice`, `accessibility_claim`, `forbidden_hits` |
| Panels (task 13) | `PanelStore`, `PanelVersion`, `PanelEntry`, `PanelSource`, `TermsReadRecord`, `CuratedInputStamp`, `PanelFileError`, `PANEL_KINDS`, `SOURCE_TYPES`, `LICENCE_STATUSES`, `USES`, `content_hash`, `curated_input_stamp`, `panel_leaks`, `parse_panel_text` |
| Matching (task 15) | `MatchBook`, `MatchRecord`, `TRIAGE_STATES`, `TRIAGE_MOVES`, `VALIDATED_API_VERSIONS`, `MATCH_CODES`, `build_node_payload`, `parse_reply` |
| Inbox and drafts (task 17) | `Inbox`, `InboxMessage`, `DraftLog`, `DraftLogEntry`, `DRAFT_KINDS`, `FORBIDDEN_CALLS`, `FORBIDDEN_IMPORTS`, `build_digest`, `egress_findings`, `prepare_mailto` |
| Review and share defaults (tasks 3, 7) | `review_policy_for`, `share_registry_for` |
| Overlap (B4) | `StoreFixture`, `ancestor_closure`, `closure_overlap`, `load_store_fixture`, `pin_label`, `pin_problems`, `threshold_study` |
| Kinds B and C (B5, B6) | `KindBCase`, `ReviewRecord`, `TOY_CONTIG`, `TOY_GENE`, `build_kind_c`, `external_spiker_plan`, `lint_kind_c`, `load_kind_b_stand_in`, `run_external_validator`, `spike`, `toy_background_vcf` |
| Gallery gate (B2, B3) | `Admission`, `COMPOSITION_KINDS`, `ROLES`, `TARGET_CASES`, `admit`, `gallery_gaps` |

## Worked example

Run from the repository root with this package and the sibling packages it imports on `PYTHONPATH` (nothing is installed; the tests do this through `conftest.py`,
and a test runs the line below in an environment that holds only that variable):

```text
PYTHONPATH=packages/genoarch_collab_training_ext:packages/genoarch_training:packages/genoarch_review:packages/genoarch_schema:packages/genoarch_prov:packages/genoarch_qa:packages/genoarch_gov:packages/genoarch_interop:packages/genoarch_resources:packages/genoarch_routing python -m genoarch_collab_training_ext.example packages/genoarch_collab_training_ext/examples/session.synthetic.json
```

The input is `examples/session.synthetic.json` (SYNTHETIC, with its notice field). It imports a panel file, stamps a run, imports a reply that a person pasted in, moves one
match through triage, prepares a node file, posts an inbox message, prepares a mail draft and builds a kind C case. The golden output is `examples/session.golden.txt`,
byte for byte what follows:

```text
SYNTHETIC, not a real person
Research use only. Not a clinical report and not medical advice.

labels:
  DEFAULT_ASSUMED D-SL08-7: imported panels stay private until their terms are read = private_until_terms_read
  DEFAULT_ASSUMED D-SL11-1: demo-case gallery composition and review = A_only
  DEFAULT_ASSUMED D-SL11-4: background for kind C = toy_vcf
  DEFAULT_ASSUMED D50: matchmaking node role (section 4.7) = prepare_files_only

panel panel_a v1: 2 symbols, hash ce947641af34, licence_status unverified
  release before terms: PANEL_PRIVATE_TERMS_NOT_READ
  release after terms recorded as read: OK
  run stamp: curated_input, calibrated label allowed: False

matches: OK, 2 new
  match_5c892757bdd7: triage follow_up, features 2, genomic 1, node score 0.62 (node-specific, not a probability)
  match_b531023c6cec: triage new, features 1, genomic 0, node score 0.31 (node-specific, not a probability)
  reply draft: A reply is a draft for you to copy. The platform does not answer a match.

node file: OK, test True, features 2, genes 1, digest cb772c4d6d03
  Nothing was sent. This action covers one case, one version and one destination; confirm it for NODE-SYN to prepare the file.

inbox: A matchmaking reply was imported. Sign in to open it: ref_case_1
  mail draft: link starts mailto:, log says draft_prepared

kind C SYNTH-0101: lint problems 0, vcf digest f74b3afa0f79
  gallery under A_only: refused
  external spiker: NOT_RUN

audit rows: 5, chain head e5377fd80792
```

Reading it: the panel stays private until the terms are recorded as read (that record is an assertion, the platform cannot check it; it writes one `panel.terms_read` audit row of ids and the licence class, and the exported file then says `licence_status terms_read (the owner's statement, not checked)` while the stored version keeps `unverified`); the run stamp is `curated_input`; the
node file is marked as a test and nothing was sent; the mail draft is logged as prepared and never as sent; the kind C case is refused by the default gallery because the
default is kind A only.

## Wording pack (SL08 task 19)

| id | text | spec | decision | status | unverified |
|---|---|---|---|---|---|
| share.created | This share is read-only and pinned to one version. It ends on its expiry date and you can revoke it at any time. The platform sends no invitation: tell your collaborator yourself. | SL08 4.1 | D-SL08-2 | DRAFT_PENDING_COUNSEL_REVIEW | - |
| share.link_extra | A link share is the same grant held by a link. It lasts at most {link_days} days, every view is logged and revoking it takes effect at once. | SL08 4.1 | D-SL08-2 | DRAFT_PENDING_COUNSEL_REVIEW | - |
| share.expiry | A share always has an expiry date, at most {share_days} days after it is granted. | SL08 4.1 | D-SL08-2 | DRAFT_PENDING_COUNSEL_REVIEW | the 90 day cap is the spec's own pick |
| share.excludes | Notes and panels never appear in a share. | SL08 4.1 and 12 | - | DRAFT_PENDING_COUNSEL_REVIEW | - |
| note.private | A private note is visible to you only. It stays out of every share and every export. | SL08 2.2 and 12 | - | DRAFT_PENDING_COUNSEL_REVIEW | - |
| note.case | A case note is visible to the members of this case who may read notes. It stays out of every share and every export. | SL08 2.2 and 12 | - | DRAFT_PENDING_COUNSEL_REVIEW | - |
| note.screened | Your note was checked for personal identifiers before it was saved. The check is a heuristic: it is not de-identification. | SL08 4.2 | - | DRAFT_PENDING_COUNSEL_REVIEW | - |
| note.not_evidence | A note or a decision is human judgement. It sits beside the computed evidence and never changes it. | SL08 1 and 4.2 | - | DRAFT_PENDING_COUNSEL_REVIEW | - |
| note.followup | A follow-up tag is passed on as a gap asserted by a person, with no confidence figure. | SL08 4.2 | - | DRAFT_PENDING_COUNSEL_REVIEW | - |
| signoff.meaning | Endorsed means a second person agreed with the decisions. It is investigator review for research use. It carries no probability and no error guarantee. | SL08 5 | D-SL08-4 | DRAFT_PENDING_COUNSEL_REVIEW | sign-off wording is for counsel (D44) |
| signoff.limit | An endorsement does not release a result for any use outside research. | SL08 12 | D-SL08-4 | DRAFT_PENDING_COUNSEL_REVIEW | sign-off wording is for counsel (D44) |
| node.notice | Matchmaking is run by other groups. A query at a node deposits the case there, the node keeps requests in a log with the name and contact of the submitter, and re-identification is not allowed. This platform is not a node. The file holds HPO terms and gene symbols only and is marked as a test. | SL08 3, 4.7 and 12 | D50 | DRAFT_PENDING_COUNSEL_REVIEW | the matchmaking service requirements and end user agreement were not read here; wording follows the spec's reading of them |
| node.not_sent | Nothing was sent. The file is a draft: you submit it yourself on the node's own website and then record that you did. | SL08 4.7 and 5 | D50 | DRAFT_PENDING_COUNSEL_REVIEW | - |
| node.reply_draft | A reply is a draft for you to copy. The platform does not answer a match. | SL08 4.7 | D50 | DRAFT_PENDING_COUNSEL_REVIEW | - |
| node.contact | The contact in the file is the submitter's. You type it for each export; the platform keeps no contact. | SL08 4.7 | D50 | DRAFT_PENDING_COUNSEL_REVIEW | - |
| invite.subject | A collaboration item is waiting | SL08 4.8 N5 | D-SL08-3 | DRAFT_PENDING_COUNSEL_REVIEW | - |
| invite.body | A collaboration item is waiting for you in the review app. Sign in to open it. | SL08 4.8 N3 and N5 | D-SL08-3 | DRAFT_PENDING_COUNSEL_REVIEW | - |
| inbox.body | {label}. Sign in to open it: {ref} | SL08 4.8 N2 and N3 | D-SL08-3 | DRAFT_PENDING_COUNSEL_REVIEW | - |
| digest.header | Automated message from the review app to the account holder only. It holds counts and no case content. | SL08 4.8 N7 | D-SL08-3 | DRAFT_PENDING_COUNSEL_REVIEW | - |
| draft.prepared | Draft prepared. Nothing was sent; your own mail program opens it and you decide. | SL08 4.8 N5 | D-SL08-3 | DRAFT_PENDING_COUNSEL_REVIEW | - |
| panel.private | This panel was imported from a file. It stays private to your workspace and cannot be exported until a person records that its terms were read. | SL08 4.5 | D-SL08-7 | DRAFT_PENDING_COUNSEL_REVIEW | no panel terms were read; every imported panel stays unverified |
| panel.curated_input | This run used a curated panel as a filter or a prior. Its output is labelled curated input and is never shown as calibrated. | SL08 4.2 | - | DRAFT_PENDING_COUNSEL_REVIEW | - |
| a11y.claim | Tested against WCAG 2.2 AA on {date} with {tools}. Scope: {scope}. Automated checks find only part of the issues. | SL11 4.4 and D-SL11-6 | D-SL11-6 | DRAFT_PENDING_COUNSEL_REVIEW | whether any legal rule applies is UNVERIFIED in the spec |
| kind.C.label | SYNTHETIC EXAMPLE (spiked toy genotype). Not a person, not a patient record, not a published case. A made-up variant sits in a made-up background file. It can show the workflow and nothing more. Research use only. | SL11 4.1 kind C | D-SL11-4 | DRAFT_PENDING_COUNSEL_REVIEW | - |
| kind.B.stand_in | SYNTHETIC STAND-IN for a published individual (test fixture). Not a person and not a published case. Research use only. | SL11 4.1 kind B | D-SL11-1 | DRAFT_PENDING_COUNSEL_REVIEW | - |
| kind.B.excluded | Kind B cases are not part of the gallery under the default: the gallery holds kind A only until a person signs each case. | SL11 D-SL11-1 | D-SL11-1 | DRAFT_PENDING_COUNSEL_REVIEW | - |

## Integration shims

None of its own. `Session` and `AuditChain` come from `genoarch_review`, where they are integration shims for the user-session check and the F2 audit chain.

## What this does not do

- The no-egress guard `egress_findings` is a lint over source text. It names imports of modules that can reach outside the process and calls such as `eval`, `exec`, `__import__`, `importlib.import_module`, `os.system`, `os.popen`, `os.exec*` and `os.spawn*`, after it resolves the file's own import aliases. It cannot see a name built at run time or an object handed in from elsewhere. The barrier that holds is the connect-refusing fixture of `conftest.py`.
- It sends nothing, polls nothing and answers no match. A mail draft is a link for the person's own mail program. A digest exists only when a setting turns it on.
- It is not a matchmaking node, holds no token and calls no node. It does not store the contact of another submitter.
- It reads no panel service, no store, no ontology file and no validator tool. Every source is a SYNTHETIC fixture. Licence readings stay UNVERIFIED.
- It loads no real published individual and builds no real genotype. Kind B is a stand-in with a reserved PMID; kind C is a made-up variant in a made-up file.
- It has no screen, no row-level security and no SQL. Human review of a case and the roles of the five gallery cases come from a person.
- It computes no scientific result and makes no accuracy claim. Accessibility claims name a date, tools and scope, are plain one-line text with letters A to Z only, and never use the word for legal conformance. The word scanner `forbidden_hits` sees through hidden and combining characters but not through a look-alike letter of another script or a hyphen inside a word.

## UNVERIFIED

Element shapes inside `features` and `genomicFeatures` of the matching message (the spec names only the outer fields); the accepted service version (`1.1` only; the later text was not read);
triage moves; the inner shape of `human_review`; the licence status values of a panel; VCF header lines (written from general knowledge of the format); the closed list of inbox event kinds;
the list of modules the no-egress guard names; the 200-result limit of a pasted reply; the wording pack (counsel).

## Tests

`python -m pytest -q -p no:cacheprovider packages/genoarch_collab_training_ext` from the repository root. No network, no environment variable and no download are needed.
