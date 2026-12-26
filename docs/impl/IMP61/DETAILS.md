# IMP61 details (R13-12, annotation leftovers)

Research use only. Everything here describes SYNTHETIC fixtures and offline code. Specs are named by file name: `S03 - Annotation and inheritance filtering.md` (S03) and
`SB2 - Annotation sub-steps 3b and 3c.md` (SB2). Round 12 status is read from `IMP24_report.md`.

## 1. Pool tasks against Round 12 and this round

| Task | Round 12 (IMP24) | This round | What exists (module) | Left |
|---|---|---|---|---|
| S3-04 gnomAD client (10 a minute queue, cache, schema introspection) | PARTIAL_IN_R12 (replay and batching only) | PARTIAL | `gnomad.py`: R12-shaped source, even 6 s spacing, in-memory cache, introspection precondition, E2 gate flag, 429 and 5xx mapping | live transport and the licence reading (LICENCE flag, OD-018): not wired; the query wrapper is UNVERIFIED |
| S3-10 ancestry module v0 | PARTIAL_IN_R12 (declared weights only) | PARTIAL | `ancestry.py`: declared weights and labels, map, local-inference gate (80 percent of sites, 0.9 top probability), representation gate | no peddy run (fixture projection only); a real RepresentationMap is a curation task; option C not built |
| SB2-03 pinned MANE asset, size and shift-window test | PARTIAL_IN_R12 (toy asset) | PARTIAL | `asset.py`: size report, whole-span rule, margin, shift probe, terms gate | real MANE and RefSeq assets (LICENCE, class U fails closed); the R12 `Reference` reads complete SYNTHETIC contigs only |
| SB2-08 service lane | NOT_BUILT_IN_R12 | PARTIAL | `egress.py`, `lanes.py`: E2 door, answer re-check, replay store, codes | a real worker adapter (protocol and test double only); LICENCE and OWNER SB2-D1, D2 |
| SB2-09 registry read lane | NOT_BUILT_IN_R12 | BUILT | `lanes.py`: public alleles only, lookup date, read-only reader | a real registry client (injected door only) |
| SB2-13 PanelApp adapter, held | NOT_BUILT_IN_R12 | BUILT | `panelapp.py`: held under the default; SYNTHETIC replay when terms are recorded | live use: needs a person's terms decision (SB2-D5) |
| SB2-14 tiering engine | BUILT_IN_R12 (dropped) | BUILT_IN_R12 | only the labelled wrapper `tiering.run_tiering` (no engine change) | none |
| SB2-15 suggestions, confirm gate, drift notice | PARTIAL_IN_R12 (suggestions, confirm gate) | BUILT | `tiering.py`: `confirm_panels`, `version_drift`, `retier` added | none |
| SB2-17 consumer edits, SI1 rows and SL11 cards for 29 codes | NOT_BUILT_IN_R12 | BUILT (as data) | `consumer.py`: 29 rows, 29 cards, 12 edits, all proposed, none applied | a person approves and applies the edits |

## 2. Spec conflicts (file, section, both wordings)

1. SB2 section 5 (message of `HGVS_NOT_PINNED`: nothing was sent off the device) against SB2 sections 3, 4 and 7 (lane S sends the string): once a string was sent the first statement is false. Followed: for a string that was sent, the run-level row is replaced by a service row in this package's own wording (UNVERIFIED). A string that was not sent keeps the exact text.
2. SB2 section 5 (`HGVS_NO_COORDS_FOR_BUILD` is resolved by GRCh38 coordinates or the service, as read this session) against the reference mock in `SB2_examples` (sends `HGVS_NOT_PINNED` items only): the answer for a string without coordinates for the case build could not be re-checked against a pinned genome. Followed: the mock.
3. SB2 section 7 (a disagreeing service answer leaves the item `UNRESOLVED`) against `genoarch_annotate.codes.HGVS_STATUS_OF` (maps `HGVS_SERVICE_DISAGREES` to INVALID). Followed: section 7.
4. The SB2 example forces status `VALID` after a service answer; the offline analyser can give `VALID_NORMALIZED`. Followed: the analyser's status.
5. `S03_examples` trio output against S03 section 5: inherited from `IMP24_report.md`; not touched here.
6. A10 section 2.3 lists the reason `licence_forbids`; SF6 section 4.1 (2) moves it to the denial codes (said in `genoarch_dag/enums.py`), and `genoarch_schema.AbstentionReason` has seven values without it. Followed: the card for `PANEL_TERMS_REFUSED` proposes no reason and says why.
7. SYNTHETIC contigs 91 and 92 of the SB2 examples fail `genoarch_interop.is_canonical_key` by design (canonical contigs only). The 3b lanes use contig 91 keys through the offline analyser only; the gnomAD adapter accepts canonical keys only.
8. SB2 section 10 (backlog rows SB2-03 with flag LICENCE and SB2-17 with flag OWNER) names no decision id, and the "Owner decisions" list of SB2 (D1 onward) has no entry for either. The stamp says `NO_DECISION_ID_IN_SPEC`.

## 3. Decisions for the owner

OD-009 (A used), OD-018 (A with C used), SB2-D1 and D2 (off, self-hosted first), SB2-D3 (first option: read-only CAid for public alleles, writing refused), SB2-D5 (held), SB2-D6 (tier mode,
confirmation), SB2-D7 (floor `high`). Plus two without an id: the terms of MANE and RefSeq (SB2-03) and whether to apply the 12 consumer edits (SB2-17). Each default and the effect of
another value are in the README table and in `decisions.py`.

## 4. Risks and UNVERIFIED

- gnomAD: the outer GraphQL wrapper, introspection, missing-variant answer, the 25-variant cap, the rate-limit answer, the joint-block choice when only one block exists, and the licence (ODbL against MIT against CC0).
- PanelApp: path, response shape, `confidence_level` values, terms and their currency. A string that is not in the three-term legacy map is reported unmapped, never guessed.
- A string sent to a service is an E2 egress; the door refuses anything but variant strings and anything the governance gate denies. The re-check shows consistency with the pinned genome only.
- The default of SB2-D3 reads a CAid for public alleles when a caller supplies the door; nothing is sent when no door is supplied and none in a replay-only run.
- `genoarch_interop.is_canonical_key` accepted a trailing line break (a `$` anchor with `match`) when this note was written, and it was worked around here with `fullmatch`; round 17 changed the function itself to `fullmatch` (FIX09A, commit 995c0050cc71), and a second agent confirmed that (VER31A).
- Drift kind names, coverage class names, the service wording and the drift notice wording are this package's own.
- Python 3.10 itself was not available: syntax was parsed with `feature_version=(3, 10)`; tests ran on 3.12 and 3.13.
