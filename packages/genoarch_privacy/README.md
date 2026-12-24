# genoarch_privacy

Privacy checks that run before any payload leaves the browser: identifier detection and replacement, a structured-field policy, a re-identification score
against an injected reference set, and a verdict that is pass, generalise or abstain. This is the reference implementation of SF3 (De-identification and
privacy risk) in Python, for research use only. It covers the SF3 tasks F3-01, F3-02, F3-03, F3-06, the scorer part of F3-08, F3-11 and F3-13.

The browser Worker that ENG01 plans has not been built. `docs/js_port_notes.md` says what a port must reproduce, and `tests/golden/js_vectors.json` holds
the vectors it must match.

Nothing here says that a record is de-identified. A report labels a payload `identifiable` or `reduced`, and `reduced` expires with the reference set
that was named when the score was computed.

## Example

The example runs as it stands (a test executes it). It uses the small synthetic label table and the synthetic reference set that ship with the package,
so it needs no repository data and no network. The address in the note is built with `chr(64)` so that this file holds no email address.

```python
from genoarch_privacy import assess, load_fixture_corpus, make_context, synthetic_label_table

AT = chr(64)
note = (
    "Pat Testcase (MRN SYN-0000), seen 2026-03-14 at Example Children's Hospital, Exampleville; mother 555-0100, "
    f"pat.testcase{AT}example.org. Age 7 y. Global developmental delay, seizures and microcephaly since infancy; "
    "features overlap Cornelia de Lange syndrome."
)
terms = ["HP:0001263", "HP:0001250", "HP:0000252"]
request = {
    "case_id": "case_synth00201",
    "texts": [{"id": "note_1", "lang": "en", "text": note}],
    "fields": {"phenopacket": {
        "id": "PP-SYNTH-0001",
        "subject": {"id": "SYN-SUBJ-0001", "timeAtLastEncounter": {"age": {"iso8601duration": "P7Y"}}},
        "phenotypicFeatures": [{"type": {"id": term}} for term in terms],
    }},
    "dest": {"step": "E3", "service": "platform_worker", "payload": "hpo"},
    "gov": {
        "governance_id": "gov_synth00201", "record_version": 1, "data_class": "C2", "deid_method": "limited_data_set",
        "governance_hash": "6099c482dca0341ea442cd68ce0a256734a5781ade727fe8c587bbdf3ec7b207",
        "deployment_kind": "institution_hosted", "egress_ceiling": "E3", "processors_allowed": [], "generative_model_use": "none",
        "contains": {
            "genotype_data": False, "phenotype_terms": True, "free_text": True, "dates": True, "images": False, "family_members": True,
            "includes_minors": True,
        },
        "reid_tau": 0.05,
    },
    "as_of": "2026-12-23",
}
context = make_context(table=synthetic_label_table())
report = assess(request, corpus=load_fixture_corpus(), context=context)

print(report.verdict, report.label)
print(report.redacted[0].text)
print(report.risk.k_hat, report.risk.score, report.risk.corpus_id)
```

Output:

```text
pass reduced
[NAME_1] ([ID_1]), seen [DATE_1: day 0] at [ORG_1], [PLACE_1]; mother [CONTACT_1], [CONTACT_2]. Age 5-9 y. Global developmental delay, seizures and microcephaly since infancy; features overlap Cornelia de Lange syndrome.
412 0.0024 SYNTH-CORPUS-0001
```

`reduced` here means: identifiers were replaced, and 412 records of the named synthetic reference set share the released phenotype terms, so the
score 1/412 is under the limit of 0.05. It says nothing about any real person.

## Public API

`assess` is the single entry point. Everything else builds its inputs or reads its outputs.

| Name | What it is |
| --- | --- |
| `assess(request, *, corpus=None, context=None)` | Checks one request (a `PrivacyRequest` or a mapping) and returns a `PrivacyReport`. A pure function of its arguments. |
| `PrivacyRequest`, `PrivacyReport` | The two models of SF3 section 2, with the constraints PR-01 to PR-06 and RP-01 to RP-10 as validators. |
| `AssessContext`, `make_context`, `default_context`, `with_options` | The detectors, their data and the owner's options. `default_context()` reads the repository index once. |
| `LabelTable`, `build_label_table`, `load_index_label_table`, `default_label_table`, `synthetic_label_table`, `EMPTY_TABLE` | The eponym heads, gene symbols and vocabulary the guard reads, with their source stamp. |
| `CorpusIndex`, `CorpusRecord`, `IndexOntology`, `SliceOntology`, `make_corpus`, `load_corpus`, `dump_corpus`, `load_fixture_corpus`, `build_corpus_from_store` | The reference set the score is computed against, and builders for it. |
| `plan_fields`, `apply_fields` | The structured-field policy: rows that say what happens to each field, and the cleaned copy. |
| `derive_account_key`, `scoped_hmac`, `new_case_id`, `log_view` | Keyed hashes with a per-account scope, random case ids, and what a log line may hold about a report. |
| `generate_notes`, `recall_report` | The seeded synthetic notes and the recall harness. |
| `TAU_CHOICES`, `TAU_DEFAULT`, `DATE_POLICY`, `HASH_SCOPE`, `MAX_LADDER_LEVEL` | The owner's options as named constants, with the defaults this implementation picked. |

`python -m genoarch_privacy.export [--check] [directory]` writes (or checks) the two JSON Schemas in `schemas/`.

## How a report reads

- `spans` hold offsets (Unicode code points), a class, a detector (`rule` or `dict`) and an action; they never hold the text. `redacted` holds the
  text with placeholders such as `[NAME_1]`; the same name gets the same number in every text of a request.
- Dates become `[DATE_1: day 0]` (days from day 0, which is the first full date unless the owner sets one), a year only for an export, or
  `[DATE_1: no year]`. Ages become five-year bands (`5-9 y`, and `90+ y`). Relatives named by role stay, as do eponyms and gene symbols found in the label table.
- `verdict` is `pass`, `generalise` (the payload may leave after the listed field actions, or at a higher ladder level) or `abstain`. An abstention
  carries a code, a message that ends with "Nothing was sent off your device." and `resolves_with`, what would let the request through:
  `PRIV_BLOCKED`, `PRIV_IDENTIFIERS_REMAIN`, `PRIV_CLASS_CONTRADICTION`, `PRIV_PUBLIC_MATCH`, `PRIV_PROFILE_UNCOVERED`, `PRIV_RISK_ABOVE_TAU`. At the
  step E0 (nothing leaves the device) a valid request never abstains; a request that is not valid is blocked at any step.
- `risk.k_hat` is the number of records of the injected reference set that are consistent with what would leave: every released term is a record's term or
  an ancestor of one, every released gene is one of the record's genes, and the sex matches when one is released (a record with no recorded sex does not
  match a stated sex). `risk.score` is 1/k_hat rounded to four places, and 1.0 when `k_hat` is null or 0. Null means that nothing was scored (a
  payload with no phenotype terms); it does not mean a low risk.
- `effective_class` is never below the recorded class; a contradiction (identifiers found where the record says there are none) raises it to C3.

## Options the specification leaves to its owner

| Decision | Default here | How to change it |
| --- | --- | --- |
| D-SF3-2, the limit on the score | option (a): 0.05, chosen per request among 0.02, 0.05 and 0.10 (`gov.reid_tau`) | `TAU_CHOICES`, `gov.reid_tau` |
| D-SF3-4, dates | option (b): day offsets from day 0; a year only for an export | `make_context(date_policy="year_only")`, `day0=` |
| D-SF3-6, the scope of keyed hashes | option (c): per account | `derive_account_key`, `scoped_hmac(scope=...)` |
| Highest ladder level | g3 (organ-system ancestors); g0, g1 and g3 are evaluated | `make_context(max_ladder_level=...)` |

These are defaults picked so the code can run; none of them is a decision of the project owner.

## Data and where it comes from

- `genoarch_privacy/data/synthetic_*.json`: invented names, places and organisations, each file marked `SYNTHETIC_NOT_REAL_DATA`. There is no list of real
  people or real places in this package, and none should be added.
- `family_words`, `titles`, `common_words`, `eponym_suffixes`, `abbreviations`: short word lists written by hand, marked `WORDLIST_HAND_WRITTEN`.
- The label table is built in memory from the repository index (`web/data/index.json.gz`, HPO-derived), read only. Nothing from it is copied into the
  package, because the disease names in that index arrive through annotation files whose own terms the repository's NOTICE says were not checked (SF3
  calls this "licence: disease names"). The table carries the index file hash, the ontology version and the annotation release, and a report stamps them.
  A copy of the package installed away from the repository has no index: `EMPTY_TABLE` then guards no eponym or gene, and capitalised unknown words are
  flagged for review, which makes the checks stricter, not weaker.
- `genoarch_privacy/data/synthetic_corpus.json`: a SYNTHETIC reference set of invented records (483 in the fixture, with counts chosen so that the SF3
  examples reproduce). Term ids are real HPO ids.
- `build_corpus_from_store(directory, ontology, ...)` reads a local extraction of the Phenopacket Store, read only, samples files, and keeps only present
  HPO term ids, the sex letter and gene symbols: no identifier, no diagnosis string, no path. A test uses it when the environment variable
  `GENOARCH_PHENOPACKET_STORE_DIR` names such a directory; without it that test is skipped.

## The recall harness

`generate_notes()` writes seeded synthetic notes (1000 standard and 100 hard, seed 20261223) with the true span of every identifier, and
`recall_report()` scores the detectors on them. The committed golden file `tests/golden/recall_report.json` holds the figures from the repository label
table. In short: in the standard notes every pattern kind and every dictionary kind is removed (at least 299 examples of each, so an all-success result
shows an exact one-sided 95% lower bound of at least 0.990); held-out names, places and organisations, which no dictionary lists, are all removed or
flagged but are not always given the right class (held-out places become `UNRESOLVED` and abstain at an outward step); the hard notes (spelled-out
numbers, zero-width characters, spaced digits, lower-case family names) are found 0 times in 100, by design; none of the 1000 eponym, gene or
measurement distractors is altered.

These figures say how well the code finds identifiers that its own generator wrote, in sentences the generator built, with vocabulary the detectors
know. They say nothing about real clinical text, real names, other languages, scanned documents or deliberate obfuscation. The specification's floors
(0.99 for pattern classes and 0.95 for names) are targets for a study on real text that has not been done; no test treats them as met.

## What this does not do

- It is not an expert determination, and it does not replace one.
- It is not HIPAA or GDPR compliance, and no label or message of this package says it is. `reduced` means that the score against one named reference set
  cleared one limit, nothing more.
- There is no list of real people, patients, clinicians, places or organisations in the package; the names it knows are invented. A real name that no
  rule, title, label or context points to is found only as an unknown capitalised word, which abstains at an outward step.
- The browser Worker has not been built, and neither has a statistical NER model: detectors are rules, dictionaries and the label table. The F3 tasks
  F3-04, F3-05, F3-07 (a published corpus snapshot), F3-09 (the ladder simulator), F3-10 (the egress call) and the ladder levels g2 and g4 are not
  built either. Neither is the VCF header list of F3-06: SF3 says VCF headers follow the allow-list of S02, and S02 names the free-text header keys it
  keeps out of storage (`##commandline`, `##source`, `##SAMPLE`, `##PEDIGREE`, `##reference`) but gives no list, so no header policy was invented here.
- It does not find identifiers that are spelled out, split by zero-width characters or digits separated by spaces, text in other languages (such text is
  not scanned and is left out of the output), text in images, or identifiers in lower case that no context marks.
- A bare seven-digit number written with spaces or dots is not read as a phone number; a number of six to eight digits is flagged for review instead.
- Gene symbols, sex codes and taxon ids in structured fields are checked by their shape, not looked up; a single word placed in a gene field passes.
- Age, onset and modifiers are not part of the score; the corpus index holds none.
- `reduced` is never given to an export that carries free text, since the free text of an export is not scored.
- A score computed on a small or unrepresentative reference set misleads. The shipped fixture is a test aid, not a population.
- No performance claim is made: nothing here measures speed beyond what the test suite happens to take.

## Where this differs from the specification text

- The `detector` of a name, organisation or place span is `dict` or `rule` (no model is used), not `ner`.
- Paths in `field_actions` start with the key of `fields` (`/phenopacket/subject/id`) so that a path says which part it belongs to. Keys that are not on
  the allow-list appear as `<unlisted_field_n>`, never as written, because a key can hold an identifier.
- Example A has `abstain: null` where the specification omits the key. `resources` is not in the specification's examples; its content is this
  implementation's.
- The F1 governance projection that the specification names has no `reid_tau` field; the request carries it (D-SF3-2 option a), and the F1 side has to add
  it or accept the default. See `docs/impl/IMP15/PATCH_NOTES.md` at the repository root.

## Tests

From this directory: `python -m pytest tests -q` (the package `conftest.py` puts this package and its sibling `genoarch_schema` on the path, so nothing needs
installing; every test refuses network access) and `ruff check genoarch_privacy tests`. Read the counts from the summary line; they are not repeated here.
Set `GENOARCH_UPDATE_GOLDEN=1` to rewrite the golden files after a change you have reviewed, and `GENOARCH_HYPOTHESIS_EXAMPLES=2000` for a deeper
property search. The package needs pydantic 2 and the sibling package `genoarch_schema`; it was tested with pydantic 2.14.4 only.
