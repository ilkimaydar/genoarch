# IMP81 wording pack (SL08 backlog task 19)

Research use only. Every item is a draft pending counsel review: SL08 flags task 19 as OWNER and counsel. Generated from `render_pack_markdown()` in `genoarch_collab_training_ext.text`; a test compares this file with the generator. Text is written once and reused by the README and the code.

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
