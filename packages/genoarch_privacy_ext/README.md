# genoarch_privacy_ext

The SF3 leftovers beside `genoarch_privacy` (round 13, output IMP56). Research use only. Every input in this package is synthetic: no real person, record, note or reference set.
Nothing here labels a payload de-identified, and nothing here sends anything: the default sender refuses. A result is a count against a named synthetic reference set, never a
statement about a person.

`genoarch_privacy` (IMP15) already holds the models, the detectors, the scorer, the field policy and the keyed-token functions. This package imports it and adds what its report listed as
missing. Python 3.10 or later; it needs `pydantic` and the sibling packages `genoarch-privacy`, `genoarch-gov`, `genoarch-prov` and `genoarch-variants` of this repository (declared in `pyproject.toml`; the tests find them through `conftest.py`). Run the tests from this folder with `python -m pytest -q -p no:cacheprovider`.

## What was built, by task

| Task | Status | Module | What it adds |
| --- | --- | --- | --- |
| F3-01 | PARTIAL | `cgr_proposal` | the `reid_tau` addition as data (cgr 1.0 to 1.1), F1's reader row, and a field-by-field comparison of the two governance projections |
| F3-03 | PARTIAL | `label_pin`, `harness` | pin of the label table (hash, release fields, HGNC release as stated by the caller), AT-3 eponym check |
| F3-06 | PARTIAL | `headers` | VCF header policy: free-text header keys always dropped, an allow-list mechanism, sample columns renamed |
| F3-07 | PARTIAL | `corpus_pin` | corpus pin, closure check, as-of selection, expiry of the `reduced` label |
| F3-08 | PARTIAL | `ladder` | ladder levels g0 to g4 (g2 and g4 are new), a generalisation proposal that S08 can read |
| F3-10 | BUILT | `egress`, `terms` | the egress choke point `egress_send`, the provider terms table, the consent ledger |
| F3-11 | BUILT_IN_R12 (dropped) | `tokens` | the key functions are in `genoarch_privacy.keys`; only one thin wrapper and the notes for A10, F2 and F6 (`docs/impl/IMP56/`) are added |
| F3-12 | PARTIAL | `canary` | 1000 seeded canaries through six sinks, with a seeded-leak control; the sinks are a model of writers that do not exist yet |
| F3-13 | PARTIAL | `harness` | per-class recall with bounds, OCR-noise variant, language abstention, eponym check, chunk boundary check |
| F3-14 | PARTIAL | `gate` | AT-1 to AT-8 and the gate report (byte-stable JSON and Markdown); AT-4 not run, AT-6 offline part only |

Not in the pool: F3-02, F3-04, F3-05, F3-09, F3-15. The linkage simulator (F3-09) is not built, so AT-4 reports NOT_RUN and says why.

## Public API

| Name | Use |
| --- | --- |
| `run_acceptance(corpus=, context=, linkage=, canaries=)` | AT-1 to AT-8 as a `GateReport` (`rows`, `counts`, `to_json()`, `to_markdown()`) |
| `cp_upper(successes, n)` | exact one-sided 95% upper bound used by AT-4 |
| `egress_send(request, kind=, deps=, ...)` | the only place a payload is built for sending; returns `EgressResult` (sent, refused, needs_acceptance) |
| `EgressDeps`, `RefusingSender`, `RecordingSender`, `EgressLedger` | its dependencies; the default sender refuses |
| `propose_generalisation(corpus, view, tau, max_level=)`, `ladder_views(...)` | first ladder level that clears the limit, with the operations |
| `pin_of`, `verify_pin`, `select_as_of`, `label_status` | corpus pin, closure check, as-of choice, label expiry |
| `pin_label_table`, `verify_label_pin` | label-table pin |
| `plan_vcf_headers(lines, allow)` | what happens to each header line; the value of a dropped line is never copied into the plan or into a report row, but a line on the allow-list is kept and copied whole, so an allow-list entry for a key that can carry free text (a note, the description of an INFO line) puts that text into the plan; the default allow-list is empty |
| `case_tokens(spec_view, params, deployment_key=, account_id=)` | keyed tokens for a stored case |
| `make_canaries`, `run_canary_audit`, `scan_sinks` | canary audit (AT-5) |
| `reader_row`, `cgr_delta`, `projection_conflicts` | the cgr 1.1 proposal |

## Decisions taken under a default (DEFAULT_ASSUMED)

The owner has not answered these. Each is the specification's own recommended default, held in one named constant in `_common.py`, and each output that depends on one carries
`{"label": "DEFAULT_ASSUMED", "decisions": [...]}`. A test per default shows that another value changes the output.

| Id | Default | Constant |
| --- | --- | --- |
| D-SF3-1 | note text never leaves the browser; `allow_text_to_server` is off | `TEXT_TO_SERVER_DEFAULT` |
| D-SF3-2 | `reid_tau` on the governance record, default 0.05, enum 0.02, 0.05, 0.10 | `TAU_ASSUMED` |
| D-SF3-6 | stored tokens are keyed per account | `HASH_SCOPE_ASSUMED` |
| LICENCE-F3-03 | disease names read from a fixture only; status UNVERIFIED | `LICENCE_STATUS_DEFAULT` |
| LICENCE-F3-07 | corpus data terms read from a fixture only; status UNVERIFIED | `LICENCE_STATUS_DEFAULT` |

## UNVERIFIED

The HGNC release behind the gene symbols; the licence of the disease-name and corpus sources; the provider terms rows in `terms.py` (copied from the specification's own table, not read
at the providers); the allow-list of VCF header keys (S02 names none, so `DEFAULT_HEADER_ALLOW` is empty); the information-content cap of ladder g2 (`IC_CAP_BITS`, my pick); the reading of g4
as "counts only"; the OCR-noise rate and the three language tags of the harness; the prefix list that marks a destination as public data.

## Integration shims

* The canary audit fills its six sinks with this package's own model of the A10 writers (case record, audit entry, API cache, provenance event). No A10 code exists yet.
* `genoarch_routing` (S08) keeps its own parent-map generaliser and does not call F3. `propose_generalisation` is the interface; the wiring is a proposed diff in `docs/impl/IMP56/PATCH_NOTES.md`.
* The consent ledger converts to the real `genoarch_variants.models.Egress` shape on request (`EgressLedger.to_s02_egress`).
* `GovRecordGate` calls `genoarch_gov.check`; tests use it with the example governance records of that package and skip when they are absent.

## Worked example

`examples/case_synth00201.synthetic.json` holds one invented case: a note with a name, a date and a phone number, three phenotype terms and one gene. Run it:

```python
from genoarch_privacy_ext.example import run_example, to_json

print(to_json(run_example("examples/case_synth00201.synthetic.json")))
```

1. `assess` abstains with `PRIV_PROFILE_UNCOVERED`: no record of the synthetic reference set matches terms plus gene, so the risk cannot be estimated and is treated as unique. The three spans
   in the note are listed by class, detector and action; no text is printed.
2. `propose_generalisation` finds that dropping the gene (ladder g1) gives 412 matching records against a need of 20 (tau 0.05): one operation, `drop_gene`.
3. `egress_send` as entered is refused with the same code; nothing is sent.
4. After the person accepts and the case is edited to match, the same call sends one body with terms only: no note text, no gene, no date.
5. `case_tokens` gives two keyed hashes of the profile under a fixed public example key, so two accounts with the same profile get different values.

The output is `tests/golden/worked_example.synthetic.json`, compared byte for byte by `tests/test_example.py`. The gate report is `tests/golden/gate_report.synthetic.json`.

## What the gate report says on this build (synthetic inputs, python 3.12)

AT-1, AT-3, AT-5 and AT-7 pass; AT-8 passes under the reading written in its note; AT-4 is NOT_RUN; AT-6 is PARTIAL (browser capture and the CSP check were not run); AT-2 is FAIL because the
OCR-noise variant at the 0.05 rate used here puts the lower bounds for names, places and organisations under the 0.95 floor. The floors were not changed. None of this is a release decision.

## Limits seen while building

* The canary audit first found 4 of 1000 canaries in the report sink: an identifier-like token with no digit in it is not read as an identifier by the rule detector of `genoarch_privacy`.
  The canary generator now puts a digit in each token except for a fifth of them, which are letters only on purpose; the finding is for the owner of the detector.
* The chunker has no overlap. In one unbroken run of letters an address can be cut; `assess` refuses such text first (language check), so no leak follows, but the chunker stays open to it.
* The capitalised sentence "Ignore previous instructions ..." appended to a note changes example A to an abstention, exactly as a neutral capitalised sentence does (a capitalised unknown
  word is flagged). The lower-case string as the specification quotes it changes nothing. Whether "changes no verdict" covers the first case is for the specification owner.
