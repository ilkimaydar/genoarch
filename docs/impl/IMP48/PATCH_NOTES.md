# IMP48 patch notes: changes to shared files (proposed, not applied)

IMP48 adds only `packages/genoarch_review/` and this note. No shared file was edited. Research use only.

## 1. CI and Makefile: nothing to change

`make test` and the CI step both loop over `packages/*/` (one pytest session per package) and the lint step runs `ruff check ... packages`, so the new
package is picked up as it stands. The package needs no network, no environment variable and no extra library beyond those already in
`requirements-dev.txt` (pydantic, pytest, hypothesis, jsonschema). Without hypothesis its conftest skips `tests/test_properties.py` by itself.

## 2. `README.md` and `docs/ARCHITECTURE.md` (one line each, if the owner wants the layer listed)

Add the package to the list of packages and to the layer table as L8, collaboration and review: "offline records for a dossier version, notes, decisions,
second read, a read-only share record, exports, and the record of an outward step; it sends nothing".

## 3. For the integration agent: replace the shims by the real stages when they land

| Shim in `genoarch_review` | Replace by | What to change |
|---|---|---|
| `models.S15Item`, `models.S15Dossier` | the S15 dossier model | keep `item_key` and `item_hash` as defined in `hashing.py` (SL08 2.2) |
| `models.Session` | the SL06 / F2 user session | the layer only reads `kind` (`interactive_human` is the one kind allowed to act) |
| `audit.AuditChain` | F2 `gov.audit_append` | action names are in `vocab.ACTIONS_AUDIT`; rows hold ids, hashes and codes only |
| `notes.L4HumanGap` | the L4 follow-up row | `asserted_by=human`, `calibrated=False`, no text |
| `ShareGrant` case-grant fields | the F2 case grant | flags `see` and `comment` only |

## 4. Owner decisions the package exposes as constants (none decided)

`vocab.OWNER_DECISIONS` lists D-SL08-1 to D-SL08-7 with the default built and the status `RECOMMENDED_DEFAULT_OWNER_HAS_NOT_DECIDED`.
