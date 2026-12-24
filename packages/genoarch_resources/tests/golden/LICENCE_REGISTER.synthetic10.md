<!-- GENERATED FILE: do not edit by hand. Regenerate with `python -m genoarch_resources gen-docs`; `python -m genoarch_resources check` fails when this file is out of date. -->

# Licence register

This file lists every resource row of the register files named under Sources: licence class, cost, commercial-use status, status, the evidence URL and the date the terms were read. It is information for the project owner, not legal advice, and everything here is for research use only.

Platform class letters (A10 section 4.1, SF5 section 4.2): A public domain, B attribution, C share-alike, D restricted, U unresolved, which fails closed. Rows whose status is CANDIDATE are marked **UNVERIFIED**: their terms were not read from the provider's own page, so nothing may rely on them yet. Licence text longer than 160 characters is shortened here; the register file holds the full text.

## Sources

| File | Layout | Rows | SHA-256 |
|---|---|---|---|
| SYNTHETIC_register_10.tsv | register | 10 | `0f3c3c883893bb8b1d688db35dc3c1d2b3c5d8407ed7e5b4c03ec3f9b99ef3e0` |

## Summary

Rows in total: 10.

| Licence class | Platform class | SYNTHETIC_register_10.tsv | All |
|---|---|---|---|
| OPEN_CC0 | A | 3 | 3 |
| OPEN_CC_BY | B | 1 | 1 |
| OPEN_ATTRIBUTION_OTHER | B | 1 | 1 |
| OPEN_SHAREALIKE | C | 1 | 1 |
| NONCOMMERCIAL_ONLY | D | 1 | 1 |
| ACADEMIC_ONLY | D | 0 | 0 |
| RESTRICTED_DUA | D | 1 | 1 |
| PAID | D | 1 | 1 |
| UNKNOWN | U | 1 | 1 |
| Total |  | 10 | 10 |

| Status | Rows |
|---|---|
| VERIFIED_OPEN | 6 |
| CANDIDATE | 2 |
| RESTRICTED_OWNER_ACTION | 1 |
| REJECTED | 1 |

| Kind | Rows |
|---|---|
| data | 9 |
| model | 0 |
| service | 1 |

## Rows marked UNVERIFIED

Rows with status CANDIDATE: 2.

| Id | Resource | Licence class | Evidence URL |
|---|---|---|---|
| SYN-003 | SYNTHETIC variant frequencies v3 | OPEN_CC0 (A) | <https://example.org/synthetic/freq/licence> |
| SYN-008 | SYNTHETIC unread terms set | UNKNOWN (U) | not recorded |

## Owner actions

Rows that wait for a person. This package lists them; it never accepts terms, applies for access or contacts anyone.

Rows waiting for a person: 2. By action: DECIDE_OR_AGREE 1; READ_AND_RECORD_TERMS 1.

| Id | Resource | Action | Licence class | Read first |
|---|---|---|---|---|
| SYN-007 | SYNTHETIC controlled-access cohort | DECIDE_OR_AGREE | RESTRICTED_DUA | <https://example.org/synthetic/cohort/access> |
| SYN-008 | SYNTHETIC unread terms set | READ_AND_RECORD_TERMS | UNKNOWN | <https://example.org/synthetic/unread> |

## Register

| Id | Resource | Kind | Class | Cost | Commercial | Status | Verified on | Evidence URL | Licence as recorded |
|---|---|---|---|---|---|---|---|---|---|
| SYN-001 | SYNTHETIC variant frequencies v1 | data | OPEN_CC0 (A) | FREE | YES | VERIFIED_OPEN | 2026-12-23 | <https://example.org/synthetic/freq/licence> | CC0-1.0 |
| SYN-002 | SYNTHETIC variant frequencies v2 | data | OPEN_CC0 (A) | FREE | YES | VERIFIED_OPEN | 2026-12-23 | <https://example.org/synthetic/freq/licence> | CC0-1.0 |
| SYN-003 | SYNTHETIC variant frequencies v3 | data | OPEN_CC0 (A) | FREE | YES | **UNVERIFIED** (CANDIDATE) | 2026-12-23 | <https://example.org/synthetic/freq/licence> | CC0-1.0 |
| SYN-004 | SYNTHETIC phenotype ontology | data | OPEN_CC_BY (B) | FREE | YES | VERIFIED_OPEN | 2026-12-23 | <https://example.org/synthetic/onto/licence> | CC-BY-4.0 |
| SYN-005 | SYNTHETIC share-alike chemistry set | data | OPEN_SHAREALIKE (C) | FREE | YES | VERIFIED_OPEN | 2026-12-23 | <https://example.org/synthetic/chem/licence> | CC-BY-SA-3.0 |
| SYN-006 | SYNTHETIC non-commercial scores | data | NONCOMMERCIAL_ONLY (D) | FREE_ACADEMIC | NO | VERIFIED_OPEN | 2026-12-23 | <https://example.org/synthetic/scores/terms> | Provider terms: non-commercial |
| SYN-007 | SYNTHETIC controlled-access cohort | data | RESTRICTED_DUA (D) | FREE_REGISTRATION | NEEDS_LICENCE | RESTRICTED_OWNER_ACTION | 2026-12-23 | <https://example.org/synthetic/cohort/access> | Data use agreement |
| SYN-008 | SYNTHETIC unread terms set | data | UNKNOWN (U) | UNKNOWN | UNKNOWN | **UNVERIFIED** (CANDIDATE) | not recorded | not recorded | UNVERIFIED |
| SYN-009 | SYNTHETIC paid annotation service | service | PAID (D) | PAID | NEEDS_LICENCE | VERIFIED_OPEN | 2026-12-23 | <https://example.org/synthetic/paid/pricing> | Commercial subscription |
| SYN-010 | SYNTHETIC rejected set | data | OPEN_ATTRIBUTION_OTHER (B) | FREE | YES | REJECTED | 2026-12-23 | <https://example.org/synthetic/rej/licence> | Attribution |

## Conflict rules

Curated rules used by `Register.licence_conflicts`. Each restates a condition from the register row it names; checks derived from the fields of every row (licence class, commercial use, status, kind) apply in addition.

None.
