# genoarch_gov

The case-governance gate library of Step 0: SF1 section 10 tasks 3 (library), 7 (DUO gate table), 8 (operator profile and signing) and 15 (acceptance harness), the pure
part of task 2 (the hash-chain log) and the CI-grep half of task 4 (the egress-call guard). Status: draft, built by IMP14.

Every example in this package is **SYNTHETIC**: no real person, case, protocol, approval or data. This is software that checks a record against rules; it is
**not legal advice** and it does not make a legal determination.

This package depends on `genoarch_schema` (IMP01, branch `impl-imp01-2026-12-23`): it imports the record model (`GovernanceRecord`), the invariants
INV-01 to INV-17, the 39 denial codes (`GovCode`) and the canonical JSON and HMAC helpers from there and does not copy them.

## What it does

One call, `gov.check(record, action, ctx, profile)`, answers whether a stage may act on a case, before it acts:

| verdict | meaning |
| --- | --- |
| `allow` | go ahead |
| `allow_with_conditions` | go ahead and carry the listed conditions (a purge date, an attribution string, a share-alike taint, a DUO obligation) |
| `needs_human` | a person must read something first (an unknown use-limit term, a missing disease match); nothing runs |
| `deny` | not allowed; the decision carries an IMP01 denial code, a plain-language message and a `resolves_with` hint |

The record says what the researcher permits; the deployment profile says what the deployment offers; the gate enforces the intersection. Deny beats
needs_human beats allow. It fails closed on every path: a missing record, a record that fails its schema or invariants, a hash mismatch, a status that is not
active, a time outside the ethics window, an inactive controlled-access approval, an unknown action, a malformed context or profile, a clock without a time
zone, or any exception inside the gate is a denial, never an allow.

The six actions of SF1 section 2 plus the class-change rule the reference gate also routes:

| action | context fields it reads | what it checks |
| --- | --- | --- |
| `egress` | `level`, `processor` | level against the ceiling; controlled access stays at E0; E3 and server-side classes against the profile; processor allow-list from E2; DUO use limits |
| `persistence` | `where`, `ttl_days`, `tier_cap_days` | `local` is not server persistence; R0 stores nothing; days against the record, the tier cap and the retention model; DUO use limits |
| `model_call` | `kind` | model kind against the record; hosted kinds count as E3; controlled access allows a local model whose approval permits AI use; DUO use limits |
| `purpose` | `purpose` | one of five named platform uses enabled on the record; method development on a non-public case needs the operator protocol reference; DUO use limits |
| `licence_use` | `licence_class`, `noncommercial_only`, `human_accepted_terms` | classes A to D; a commercial or charging operator against a non-commercial resource; class D needs a person to accept the terms |
| `export` | `sharing_level` | never for controlled access; level against the record; a live human attestation for the level; consent element; DUO use limits |
| `class_change` | `to_class`, `fresh_attestation` | raising the class is allowed; lowering needs a fresh attestation |

## Worked example

This block is run by the test suite (from this directory).

```python
import json
from datetime import datetime, timezone
from pathlib import Path

import genoarch_gov as gov

record = json.loads(Path("examples/sf1_cgr/cgr_c1_deidentified.synthetic.json").read_text(encoding="utf-8"))  # SYNTHETIC case
now = datetime(2026, 12, 23, 12, 0, 0, tzinfo=timezone.utc)  # a fixed clock keeps the answer repeatable

# 1. Sending data to a listed processor at E2: allowed, with the use-limit obligation carried as a condition.
d = gov.check(record, "egress", {"level": "E2", "processor": "gnomad"}, now=now)
print(d.verdict.value, d.conditions)

# 2. E3 is above this case's ceiling: denied, with a code, a plain message and what would resolve it.
d = gov.check(record, "egress", {"level": "E3"}, now=now)
print(d.verdict.value, d.code.value)
print(d.message)
print(d.resolves_with)

# 3. A server copy for 10 days: allowed, with the purge date and an audit condition.
d = gov.check(record, "persistence", {"where": "server", "ttl_days": 10}, now=now)
print(d.verdict.value, d.conditions)

# 4. A tampered record is not a record.
tampered = dict(record, egress_ceiling="E3")
print(gov.check(tampered, "egress", {"level": "E3"}, now=now).code.value)

# 5. What a stage may see: enums and the record hash only.
view = gov.project(record)
print(view.egress_ceiling, view.data_class, view.governance_hash[:12])

# 6. Decisions are plain data: the same input always gives the same bytes.
print(d.to_json() == gov.check(record, "persistence", {"where": "server", "ttl_days": 10}, now=now).to_json())
```

Expected output:

```text
allow_with_conditions ('obligation:publication_required',)
deny GOV_EGRESS_CEILING
This would send data beyond what you allowed. Nothing was sent. E3 is above the ceiling E2.
use the browser path where one exists, or ask the case owner to raise the ceiling (E3 is for open-consent or institution-hosted data)
allow_with_conditions ('purge_after_days=30', 'audit_rows_hold_no_case_content', 'obligation:publication_required')
GOV_HASH_MISMATCH
E2 C1 ce49b8f331b5
True
```

## Public API

| name | what it is |
| --- | --- |
| `check(record, action, ctx=None, profile=None, *, now=None)` | the gate; returns a `Decision`, never raises |
| `Decision`, `Verdict`, `Action`, `Context`, `DeploymentProfile` | the typed vocabulary; `PUBLIC_PROFILE` (E3 off, C0 and C1 server-side) and `INSTITUTION_PROFILE` |
| `project(record)` -> `StageView` | the stage-facing projection: twelve fields, enums, two booleans and the record hash (`PROJECTION_FIELDS`) |
| `check_amendment(old, new, *, now=None)`, `widened(old, new)` | the amendment rule: narrowing at once, a widening needs a fresh `amendment_widen` attestation |
| `load_record`, `load_or_raise`, `record_data`, `RecordRejected` | the fail-closed loader the gate uses |
| `resolve`, `display_label`, `attribution_notice`, `GATE_TABLE`, `terms_limiting`, `PINNED_RELEASE` | the pinned DUO table and the term-to-action gate table |
| `OperatorProfile`, `sign_operator_profile`, `verify_operator_profile`, `load_verified_operator`, `operator_matches_record` | the signed operator profile; the key is injected by the caller |
| `GovernanceLog`, `verify_chain`, `anchor_of`, `Anchor`, `seal`, `dumps_jsonl`, `loads_jsonl`, `read_log`, `write_log`, `append_record` | the append-only log as a pure library; no database |
| `D_SF1_1` to `D_SF1_8`, `ALL_DECISIONS`, `decision_table()` | the owner decisions as named constants |
| `python -m genoarch_gov.acceptance` | the port of the SF1 `gate_checks.py` harness |
| `scripts/check_gov_calls.py` | the egress-call guard |

## Owner decisions

The owner has **not decided** any of D-SF1-1 to D-SF1-8. Each is a named constant in `genoarch_gov/decisions.py` that holds the spec's recommended default; the
status string on each is `RECOMMENDED_DEFAULT_OWNER_HAS_NOT_DECIDED`. A changed decision is a visible change to that file or to the `DeploymentProfile` the
caller passes.

| id | topic | default | read by |
| --- | --- | --- | --- |
| D-SF1-1 | operator status | `non_commercial_org`, no charging | `default_operator_profile`; the gate takes the stricter of the record's operator block and a verified deployment profile |
| D-SF1-2 | retention | option `a` (R0 to R3 with tier caps); option `b` (30 days for all) is implemented; `c` is refused | `DeploymentProfile.retention_model`, `persistence` |
| D-SF1-3 | operator use of submissions | `never_until_protocol_approved` (refines `never`) | `DeploymentProfile.operator_submission_use`, `purpose` |
| D-SF1-4 | classes processed server-side | C0 and C1 | `DeploymentProfile.server_side_classes`, `egress`, `model_call`, `persistence` |
| D-SF1-5 | who attests | researcher in an interactive session | not read here (the attestation service is not built) |
| D-SF1-6 | controlled access | refuse hosted use; local only, local generative model only | the controlled-access rules and INV-10 |
| D-SF1-7 | jurisdictions at launch | US only | not read here (the launch check is another task) |
| D-SF1-8 | IRB pack release | CC BY 4.0 after review | not read here (the IRB pack is another task) |

## DUO use limits

`genoarch_gov/duo_pinned.json` is the pinned table: release 2021-02-23, 23 terms (6 permissions, 17 modifiers). Only the ids and abbreviations that the SF1
plan files name are in it. **UNVERIFIED:** the full DUO labels (the table says `UNVERIFIED` for each), every id against the live ontology (they were read in
plan files, not checked against OLS4), and the eight-digit id of NPOA (`DUO:00000044`, flagged in SF1 "confirm before use"). The file is pinned by SHA-256, so
editing it is a deliberate change that also changes `PINNED_TABLE_SHA256`. `GATE_TABLE` says, for each term, which of the actions it can change; NRES and GRU
change nothing, HMB, NPOA and NMDS change `purpose` only, and the others (a restriction such as a time limit or a named-users list) apply to every action that
reads use limits. `licence_use` and `class_change` never read DUO. An id or release the table does not know sends the case to a person (`GOV_DUO_UNMAPPED`)
and cannot hide a denial that a known term produces. The access register's own `duo` list is recorded, not evaluated.

Attribution: SF1 states that the DUO repository is licensed CC BY 4.0 and that the platform must attribute it. `attribution_notice()` returns a proposed notice;
its wording is **UNVERIFIED** (the licence text was not read). DUO is a vocabulary, not a compliance tool, and the readings in the gate table are SF1's own
design choices for counsel to review.

## Operator profile and signing

`OperatorProfile` holds the deployment-level operator status. `sign_operator_profile(profile, key)` hashes it and signs it with HMAC-SHA-256 under a key the
caller injects (at least 16 bytes); `verify_operator_profile` answers true only when the stored hash and the signature both match, and malformed input is
false. The tests use a named placeholder key (`TEST_KEY_PLACEHOLDER` in `tests/_helpers.py`) that protects nothing. This package holds no key, reads no
environment and never signs on its own: the person or service that owns the key signs.

## Governance log

`GovernanceLog` is an append-only list of record versions, one chain per governance id, linked by `audit.prev_hash` and `audit.entry_hash`. It is a library,
not a database table: `append` checks the link and the amendment rule, `verify_chain` checks a stored chain, and `dumps_jsonl`, `read_log`, `write_log` and
`append_record` move it to and from JSON lines (duplicate keys, NaN, blank lines and a missing last newline are refused). Detected: any changed field, a
reordering, a gap, a swapped version. **A hash chain is not a MAC:** a forger who can write the whole file can recompute every later hash, and **removing
versions from the end is invisible** unless the verifier holds an `Anchor` (length and head hash) taken earlier and kept elsewhere.

## The egress-call guard

```text
python scripts/check_gov_calls.py [--json] [--exclude GLOB] [--gate-call NAME] [--gated-decorator NAME] [--also-flag NAME] PATH [PATH ...]
```

It parses Python files with `ast` and reports an outbound network call (httpx, requests, urllib, urllib3, aiohttp, http.client, socket, ftplib, smtplib, and
subprocess or `os.system` with a URL or a network command in the literal arguments) in a function that has not called `gov.check` earlier in its text, with the
result used. Exit status 0 clean, 1 findings, 2 usage error. Codes: GG001 outbound call without a gate call; GG002 outbound call at module or class level;
GG003 allow comment without a reason; GG004 file that cannot be parsed.

The only way to silence a finding is a comment that says why: `# gov-guard: allow <reason>`, on a line the call spans, on the comment-only line above the call, or on
the `def` line (or the line above the decorators) to cover the whole function. Every use is listed in the output.

**It is a lint, not a security boundary.** Blind spots, each proved by a test:

- a call through an instance or a variable (`client.get(u)`, `f = httpx.get; f(u)`);
- a library that is not on the list, and anything not Python (notebooks, JavaScript, shell scripts);
- a computed name (`getattr`, `eval`, a module name built at run time) and a subprocess command built elsewhere;
- text order, not control flow: a gate call in one branch counts for a call after it, and the decision it returned is not checked to have been obeyed;
- the gate call must be in the same function: a helper that sends on behalf of a gated caller needs an allow comment or a `--gated-decorator`;
- a name written as the gate (`gov.check`) is taken at its word, so a local object with that name spoofs it; monkeypatching at run time is not seen;
- paths excluded with `--exclude` and directories the walk skips (`venv`, `.git`, `__pycache__`, build folders).

## Deviations from the SF1 reference gate (each stricter, each tested)

- Action names are `persistence` and `model_call`; the reference names `persist` and `model_invoke` are refused as unknown.
- A purpose must be one of five named platform uses; the reference accepted any `platform_uses` key. Export at sharing level 0 is refused.
- A record that breaks an invariant is refused at load (`GOV_NO_RECORD`, with the INV ids in `details`); the reference never validated. SF1 has no denial code
  for "invalid record": **integration decision**. For the same reason `GOV_CONSENT` is reachable only through the export rule itself (acceptance row F05); through
  `check()` that record is refused earlier.
- An unknown DUO term or release goes to a person but cannot hide a denial; the reference returned at the first unknown term.
- A malformed context, clock or profile is a denial (`GOV_UNKNOWN_ACTION`, `GOV_DEPLOYMENT_OFF` for a profile); the reference raised.
- The amendment rule also requires that the new version follows the old one in the chain, refuses amending a revoked or closed record, ignores an attestation dated
  after `now`, and counts clearing `controlled_access` and opting in to share-alike evidence as widenings. Any change to the use limits counts as a widening,
  because the rule cannot rank DUO terms.
- D-SF1-4 is enforced: server-side classes limit egress from E2, hosted models and server persistence.

## What this does not do

- It is not an attestation service: it never attests, accepts terms or consents for a person. `fresh_attestation` and `human_accepted_terms` in a request are
  statements by the caller that a person did that in an interactive session; the gate cannot verify them, so only the future attestation service may set them.
  The same holds for `user_id`, `project_id`, `institution_id`, `processing_region` and `disease_ids`.
- It has no user interface, no database table and no storage; files are written only by `write_log` and `append_record`, and only where the caller says.
- It makes no legal determination. A DUO reading, a consent element or an ethics reference is checked as data. **This is not legal advice.**
- It does not evaluate the access register's own DUO list, nor the dates of the retention purge; it holds no timers and deletes nothing.
- It does not detect as widening: a longer ethics window, consent elements changed to yes, licence mode, operator status, `contains` flags, deployment kind, or a
  record reinstated from suspended.
- It signs nothing without an injected key, has no key management, and does not protect against a caller that holds the key.
- It does not call any service; the tests refuse network connections.

## Run it

```text
python -m pytest -q                      # in this directory; the schema package is found through conftest.py
python -m genoarch_gov.acceptance         # the 126 original gate_checks rows plus six package rows
python scripts/check_gov_calls.py genoarch_gov
GENOARCH_SPEC_DIR=<folder with the SF1 examples> python -m pytest -q   # also compares with the reference gate and the plan files
```

Python 3.10 or later. The library needs pydantic and `genoarch_schema`; the tests also need pytest, hypothesis and jsonschema (without jsonschema the schema
row A01 is skipped and said so).
