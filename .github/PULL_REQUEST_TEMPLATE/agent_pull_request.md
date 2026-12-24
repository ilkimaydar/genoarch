> Genoarch is for research use only: not a medical device, not for diagnosis, treatment or any clinical decision. Do not put patient data or identifiers in this pull request.

<!--
Use this form for a pull request opened by an agent or a script. Open it with ?template=agent_pull_request.md added to the
compare URL; the default template (.github/pull_request_template.md) stays the form for people. Branch name: agent/ENG-nnn-slug.
Delete a section only if it truly does not apply, and say so in one line.
-->

## Task

- Task id (ENG-nnn, or the name of the brief):
- Specification section the change implements (file and heading):
- One concern per pull request. What changed and why:

## Files touched

<!-- Every path group, one line each. A path that is not listed here must not be in the diff. -->

## Tests run

<!-- The commands and the counts exactly as printed, for example `python -m pytest -q`: N passed. Say what was NOT run and why. -->

- [ ] `ruff check core api scripts tests` is clean
- [ ] `python -m pytest -q` is green (counts above)
- [ ] `python scripts/build_static.py && git diff --exit-code -- web/data` shows no change

## Review tier (ENG01 section 5)

- [ ] Tier 0, owner only: `.github/workflows/**`, `db/migrations/**`, `web/**`, `web/data/**`, `CODEOWNERS`, licence register or seed, research-use-only text, calibration or evaluation numbers, golden snapshots. The owner approves; never auto-merged
- [ ] Tier 1, owner brief: a new stage or flag, a schema or API contract change, auth code, a new runtime dependency
- [ ] Tier 2, agent-reviewed: code with tests, documents, generated documents
- [ ] Tier 3, auto-merge candidate: test additions, typo fixes, dev-tool patch updates (needs green CI, a second review and a recorded standing approval)

## Second review

- Reviewing agent session or person:
- Findings, and how each was handled:

## Open questions

<!-- Anything the owner has to decide. Write UNVERIFIED next to any statement that was not checked. -->

## Checks

- [ ] Every number or statement about the method is traceable to a committed file (name it)
- [ ] No change to `web/data/index.json.gz`, calibration numbers or evaluation summaries, unless this pull request is about them and says so
- [ ] No token, key, password, e-mail address, institutional proxy address or patient data in the diff or in this text
- [ ] The research-use-only statement and the licence texts are unchanged, or the change is explained
- [ ] This pull request does not change settings, rulesets, secrets, terms or billing, and does not approve its own work
