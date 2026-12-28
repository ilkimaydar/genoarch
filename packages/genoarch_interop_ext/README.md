# genoarch_interop_ext

Research use only. Not medical advice. Output is triage for research and says nothing about a person.

Work package IMP57: the leftovers of the SF4 standards and interoperability spec that `genoarch_interop` (IMP16) does not cover. Everything here is a draft
for a person to read. Nothing is sent anywhere: the package has no network code, reads no clock and draws no random numbers (times and secrets are passed in).
It composes `genoarch_schema`, `genoarch_interop`, `genoarch_prov`, `genoarch_resources` and `genoarch_routing` by import only; no code is copied from them.

## Worked example

Run `python examples/worked_example.py` from this folder. It reads four synthetic JSON inputs (each carries a `synthetic_notice` field with the text
`SYNTHETIC, not a real person`), runs one step per task and prints one line per step; the output starts with that line. The output is deterministic and is kept in
`examples/worked_example.golden.txt`; `tests/test_worked_example.py` compares the two.

```text
SYNTHETIC, not a real person
1 import: present=2 excluded=1 variants=['7-100000100-C-T'] members=3
2 v1 upgrade (D-SF4-1 DEFAULT_ASSUMED): keys=['7-100000100-C-T', 'MT-100-A-G'] hash=sha256:ca69b9b4dc05
3 hgvs hand-off: status=keyed key=7-117559590-A-G to=None
3 hgvs hand-off: status=needs_transcript_snapshot key=None to=F5 transcript snapshot
4 crosswalk: pin=2f1f2d706cdc gene_key=HGNC:9990001 ensembl=ENSG00000999001 mondo=['MONDO:9990002', 'MONDO:9990003']
5 mme (prepared, not sent): start=100000099 end=100000100 unresolved=0 hash=e8fb33d29165
6 tables: files=['dictionary.json', 'phenotypes.tsv'] loss=['assembly', 'pedigree', 'variants']
7 ro-crate: version=1.3 fallback=False entities=26 hash=d6af06eb7418
8 notebook: problems=[] genotypes=False lock=['genoarch-interop-ext==0.1.0', 'pydantic==2.14.4']
9 openapi: problems=[] routes=7 gate_same=True gate_removed_property=False rule=S06_PROPERTY_REMOVED
10 sdk: profiles=[] request=GET /v1/profiles idempotency=proceed/changed(422)
11 webhook: delivered=1 verified=True body_matches=True keys=['run_id']
```

How to read it:

1. A family import in Phenopacket form (`examples/family_trio.input.synthetic.json`, a copy of the SF4 example) becomes a v2 CaseSpec: two present terms, one excluded term, one variant key, three members.
2. A v1 CaseSpec (`examples/v1_casespec.input.synthetic.json`) is upgraded under D-SF4-1 option A; the hash does not depend on list order.
3. Two HGVS strings go through the hand-off record: a genomic one becomes a key, a transcript-level one is handed to the F5 transcript snapshot (not built here).
4. A fake crosswalk (`examples/crosswalk.synthetic.json`, accessions in the 999xxxx range on purpose) is pinned by checksum and maps one gene and one disease.
5. An MME request body is prepared with a live attestation. It is prepared and not sent: `prepared_not_sent` is true.
6. Tab-separated tables: the default holds phenotypes and a dictionary only; the loss manifest names what was left out.
7. An RO-Crate export of a synthetic run record (`examples/run_record.synthetic.json`, a copy of the `genoarch_prov` example with its stage keys replaced by placeholders).
8. A notebook with no outputs, no genotypes and a lock file.
9. The OpenAPI 3.1 document checks clean and the breaking-change gate passes an identical copy and fails a removed property.
10. The client builds a request from the document with an injected transport; the idempotency store replays or refuses a changed payload.
11. A webhook event with ids only is signed, delivered through an injected `post` and verified.

## Public API

Import from `genoarch_interop_ext`. Every refusal is a code with a fixed message; no message repeats the input.

| Name | Kind | Purpose |
| --- | --- | --- |
| `__version__` | str | package version |
| `Settings`, `DEFAULT_SETTINGS`, `DECISIONS`, `OptionNotBuilt` | settings | the owner decisions and their values; a value that is not built raises `E_OPTION_NOT_BUILT` |
| `DEFAULT_ASSUMED`, `CALLER_SET` | str | the two labels every output uses for the basis of a decision value |
| `upgrade_v1`, `UpgradeResult`, `UPGRADE_CODES` | task 2 | v1 to v2 CaseSpec upgrade; refusals are abstentions with `E_V1_*` codes |
| `handoff_hgvs`, `HgvsHandoff` | task 4 | HGVS hand-off record over the interop gate: keyed, converted, needs_transcript_snapshot or refused |
| `Crosswalk`, `CrosswalkError` | task 5 | gene and disease crosswalk read from a document, pinned by checksum, licences listed as UNVERIFIED |
| `build_document`, `dump_document`, `operations`, `check_document`, `API_VERSION`, `PROFILES` | task 9 | the OpenAPI 3.1 document and its structure check |
| `diff_documents`, `DiffReport`, `Finding` | task 9 | the breaking-change gate (rules R, RS, O, P, B, S, C, M, F, D) |
| `problem`, `refusal_problem`, `abstention_result` | task 9 | problem documents (RFC 9457 shape); an abstention is a 200 result, a refusal is a 422 problem |
| `IdempotencyStore`, `authorize`, `requires_session` | task 9 | idempotency keys (24 h window, injected `now`) and the credential rule (session-only routes; an operation with no `security` list is denied, `security: []` is the public marker) |
| `Client`, `RefusingTransport`, `NetworkRefused`, `ApiError`, `SdkError`, `check_server_version`, `poll_until`, `validate_import_locally` | task 10 | a document-driven client with an injected transport; the default transport always refuses |
| `sign`, `verify`, `build_event`, `EndpointRegistry`, `Dispatcher`, `WebhookRefused` | task 11 | signing and verification, ids-only events, an endpoint registry, a delivery log with retries |
| `export_ro_crate`, `RoCrateExport`, `RoCrateError`, `check_profile_versions` | task 12 | RO-Crate export target on `genoarch_prov` with a local validator stand-in and version fallback |
| `prepare_mme_export`, `MmeExport`, `MmeRefused` | task 14 | MME request body, prepared and not sent; needs an attestation and a contact |
| `render_tables`, `TabularExport`, `TabularRefused` | task 14 | tab-separated phenotype table and dictionary; variants and genotypes need a level-2 attestation |
| `build_notebook`, `check_notebook`, `dump_notebook`, `render_lock`, `NotebookExport`, `NotebookError` | task 15 | nbformat 4.5 notebook with a lock file and no genotypes by default |

Command line: `python -m genoarch_interop_ext.cli` with `build-openapi`, `check-openapi`, `diff-openapi OLD NEW --today YYYY-MM-DD`, `import-check PROFILE FILE`
and `notebook RUN_ID --out FILE --lock-out FILE`. The diff command needs `--today` because nothing here reads a clock. Exit status: 0 pass, 1 a check or gate
failed, 2 bad input. The committed document is `openapi/openapi.v1.json`; a test compares it with the builder.

Every export returns the five parts of SF4: `artefact`, `sidecar`, `loss_manifest`, `ruo_notice` and `content_sha256`. The loss manifest names fields, never values.

## Tasks

The pool is SF4 tasks 2, 3, 4, 5, 6, 7, 9, 10, 11, 12, 13, 14, 15, 16, 17. Status words: BUILT, PARTIAL, NOT BUILT, BUILT_IN_R12 (already in `genoarch_interop` or
`genoarch_prov`; dropped here and pinned by `tests/test_gapcheck_r12.py`). Owner and licence gates are from the task map.

| Task | Gate | Status | What is here, and what is left |
| --- | --- | --- | --- |
| 2 | OWNER D-SF4-1 | BUILT (DEFAULT_ASSUMED) | the v2 shape already lives in `genoarch_schema`; the missing upgrade rule is `upgrade_v1`. Options B and C are not built |
| 3 | none | BUILT_IN_R12 | variant keys, contigs and shared vectors are in `genoarch_interop` |
| 4 | OWNER+LICENCE D-SF4-2 | PARTIAL (DEFAULT_ASSUMED) | gate exists in interop; this package adds the hand-off record. The c. to g. conversion is NOT BUILT: it needs the F5 transcript snapshot |
| 5 | OWNER+LICENCE D-SF4-2 | BUILT (DEFAULT_ASSUMED, licences UNVERIFIED) | `Crosswalk` reads a fixture only; no source was read or downloaded |
| 6 | none | BUILT_IN_R12 | Phenopacket importer in `genoarch_interop` |
| 7 | OWNER D-SF4-3 | BUILT_IN_R12 | level-1 exporter, sidecar, loss manifest and notice in `genoarch_interop` |
| 9 | OWNER D-SF4-6 | BUILT (DEFAULT_ASSUMED) | document, problem and idempotency rules, diff gate. Wiring into `api/` and CI is a proposal in `docs/impl/IMP57/PATCH_NOTES.md` |
| 10 | none | PARTIAL | document-driven client and command line. Generation with openapi-python-client and data-frame helpers are NOT BUILT |
| 11 | none | BUILT | signing, retries, delivery log and registry as a library; no receiver routes are wired; signing details are UNVERIFIED |
| 12 | OWNER D-SF4-4 | BUILT (DEFAULT_ASSUMED) | export target and checker on `genoarch_prov` (which already builds the run crate). The official validator was never run |
| 13 | none | BUILT_IN_R12 | VCF, gVCF and PED intake in `genoarch_interop`. The browser parity port is NOT BUILT |
| 14 | LICENCE | BUILT (DEFAULT_ASSUMED) | MME serialiser and tables. The MME terms were not read; the licence stays UNVERIFIED |
| 15 | none | BUILT | notebook export; nbformat is not installed here, so validation against it is UNVERIFIED |
| 16 | LICENCE | NOT BUILT | the VA-Spec field names are in no file that was read and its licence is unread; VRS ids need a SeqRepo download of about 8 GB |
| 17 | none | BUILT_IN_R12 | abstention and status converter for five shapes in `genoarch_interop` |

## Owner decisions built under defaults (DEFAULT_ASSUMED)

Each decision is one field of `Settings`. Every output that depends on a decision lists `{decision, value, basis}`. A test per decision shows that another value
changes the output or is refused.

| Decision | Default (spec's recommended value) | Other values |
| --- | --- | --- |
| D-SF4-1 CaseSpec shape | A, widen in place | B and C are listed by the spec and refused with `E_OPTION_NOT_BUILT` |
| D-SF4-2 identifiers | HGNC gene key; disease CURIE as given with a MONDO cross-reference; offline checks only | `ensembl_gene_key` and `mondo_disease_key` are built; `public_rest_hgvs` is refused |
| D-SF4-3 status words | a, nothing beyond UNSOLVED leaves | b and c are refused |
| D-SF4-4 RO-Crate version | 1.3, falling back to 1.2 when the checker rejects it | 1.2 and 1.1 are built |
| D-SF4-6 notice period | 12 months | 6 and 24 are built |

## Spec conflicts

* SF4 section 4.2 limits MME disorder ids to MIM ids; section 4.1 and crosswalk row X24 allow MIM or Orphanet. This package follows 4.1 and X24 (`MME_DISORDER_PREFIXES`).
* SF4 section 3 names Matchmaker Exchange API v1.1; S08 section 3 states a media type with v1.0, which `genoarch_routing` uses. The S08 media type is kept.
* SF4 section 3 calls OpenAPI 3.2.1 the current version; section 4.4 says to stay on 3.1. The document is 3.1.0.

## Integration shims

None. Every upstream package this work needs exists on the base branch, so no local stage-input model was written.

## What this package does not do

* No live network client, no server routes and no generated SDK; the document, rules and gate are the contract.
* No conformance-suite downloads (task 8 is outside this pool), no Beacon, FHIR or VA-Spec output, no VRS ids.
* No c. to g. HGVS conversion and no browser port.
* No reading of any source licence or standard text from the web; the crosswalk and the MME field names come from the spec files and a fixture.
* Level 2 and MME material is only prepared, and only with a live attestation of the right scope.
* The RO-Crate export refuses a run record whose `engine.name`, `engine.version` or `hash_scheme` is not a plain token (`E_RC_RECORD_FIELD`, no value echoed), but it does not check the free-text `label` of the record, which the crate builder puts into the crate description: what a label may say, or whether the crate should carry it, is a design choice left open (VER19-016).

## UNVERIFIED

* Standard Webhooks details: the signed content, base64 form, `v1,` prefix, `whsec_` prefix, the 300 s replay window, the 5-attempt cap, event names and allowed data keys.
* The API key header name, the attestation route `POST /v1/attestations` (the spec names none) and the idempotency key shape and 24 h window against the IETF draft.
* RO-Crate 1.2 and 1.1 context URLs (they follow the 1.3 pattern), and the official RO-Crate validator, which never ran.
* MME field names beyond crosswalk rows X03, X05, X08, X09, X17, X23 and X24; identifier patterns in the crosswalk; tabular column names against S01-04.
* nbformat validation, Python 3.10 itself (the syntax is 3.10-compatible; only 3.12 and 3.13 were run) and the output of openapi-python-client.
* Licences of HGNC, Ensembl, NCBI Gene, UniProt, OMIM, VCF, MME, Beacon and VA-Spec. MONDO is listed as CC BY 4.0 in SF4 section 3 and was not re-read.

## Tests and checks

From the repository root: `python -m pytest -q -p no:cacheprovider packages/genoarch_interop_ext`. The suite needs pydantic and, for the property tests, hypothesis
(skipped when missing). Tests refuse network access. Goldens live in `tests/golden/`; set `GENOARCH_UPDATE_GOLDEN=1` to rewrite them after a reviewed change.
The scope scan (`tests/test_scope_scan.py`) reads every string constant in the source, every README line and every shipped output for forbidden wording.
