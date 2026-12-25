# IMP95 sentence changes that a person can read (refusals and notices)

Research use only. None of the 26 wording-pack items changed; `docs/impl/IMP81/WORDING_PACK.md` is untouched. The sentences below are refusal lines and one rule text, each a
fixed string that never repeats what the caller typed.

| Package | Where | Before | After | Finding |
|---|---|---|---|---|
| collab | `Inbox.post`, code `BAD_MESSAGE` | A reference or an id is not in the allowed form. | A reference, an id or a time is not in the allowed form. | VER24-IMP81-007 |
| collab | `record_terms_read`, code `ROLE_NOT_ALLOWED` | Only the owner, in an interactive session, can record that the terms were read. | Only the owner can record that the terms were read. | VER24-IMP81-009 |
| collab | `record_terms_read`, new code `SESSION_NOT_INTERACTIVE` | (the line above, under `ROLE_NOT_ALLOWED`) | Recording that the terms were read is a human action; an API key or automation cannot do it. | VER24-IMP81-009 |
| collab | `build_node_payload`, code `BAD_PAYLOAD` for the contact | The contact is the submitter's own: give a name and a link, typed for this export. | The contact is the submitter's own: give a one-line name and a link that starts with https:// or mailto:, typed for this export. | VER24-IMP81-011 |
| collab | `accessibility_claim`, a refused tool name or scope (new) | (accepted) | the {what} of an accessibility claim uses plain letters A to Z; other scripts and hidden or combining characters are refused | VER24-IMP81-008 |
| collab | `admit`, a non-mapping input (new) | (raised an exception) | GA-03: the input is not a record of named fields | VER24-IMP81-006 |
| review | `ShareRegistry.grant`, a malformed expiry | (raised an exception) | A share needs an expiry written as a UTC time (YYYY-MM-DDTHH:MM:SSZ), after today and within {limit_days} days. (code `EXPIRY_OUT_OF_RANGE`, text already in use for an out-of-range expiry) | VER15-37 |
| review | example runner, input without the synthetic header (new) | (raised an exception) | refused: the input file must be a JSON object whose header is: the synthetic header line | VER15-31 |
| training | rule DC-07 text | no date-like or email-like value in case_spec or known_answer | no date-like, email-like, phone-like or long-number value in case_spec or known_answer (a name or an advice sentence has no pattern: the human review step covers those) | V17-IMP49-002 |
| training | reliability bin refusal (new) | (accepted any bin) | a reliability bin must be a range inside 0..1 with n of at least 1 and an accuracy in 0..1 | V17-IMP49-003 |
| training | `check` with a manifest that fails (new) | (compared the files without checking the manifest) | check: the folder fails its manifest (N finding(s)); nothing was compared, then one line per finding | V17-IMP49-006 |
| training | card, what-would-change-it part | a stage-supplied next action copied word for word | a next action with a dose unit, treatment or dose wording, markup or a control character is left out and the card shows its absent-action text | V17-IMP49-007 |
