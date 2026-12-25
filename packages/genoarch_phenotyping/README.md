# genoarch-phenotyping

Step 1 of the Genoarch pipeline, deterministic parts only (IMP05, release R1.0, specification S01):

* **1a** a lexical text-to-HPO proposer: longest match over the labels and synonyms of the shipped HPO index, light stemming, rule-based
  negation, uncertainty, hypothetical and family cues, spans, a confidence value;
* **1b** normalisation: alternative and obsolete ids to current ids (`replaced_by` chains of at most five hops), inheritance, onset and modifier
  terms passed through, contradictions found, then the repository's own `prepare()` so the ranker sees what it would have seen anyway;
* **1d** the specificity gate: proceed or abstain with the score, the threshold, a reason code, a plain-language message and the conformal-set
  fields of S01 sections 2 and 5.

Research use only. This is not clinical software and nothing here is a diagnosis.

## What this does not do

* **It is lexical and rule-based.** No learned model, no retrieval, no language model. A phrase that is not in the dictionary (a paraphrase such
  as "floppy", a spelling the rules do not know, a word form the light stemmer does not reach) is missed.
* **No clinical accuracy claim.** Every metric in this package is measured on a small synthetic corpus written by the implementing agent
  (`tests/data/corpus.synthetic.txt`). It says nothing about real clinical text, and the rules were adjusted once after a first look at that corpus
  (see `docs/lexical_rules.md`). The confidence value is a bounded sum of fixed weights, not a probability and not calibrated.
* **No ranking.** Step 1c is the repository's engine (`core/genoarch_core/engine.py`); this package reads its output.
* **The gate cannot certify anything yet.** The conformal quantiles and the operating point (alpha, k_max, tau) come from a calibration run that does
  not exist (ENG-166). Without a calibration file `Gate` abstains with `GATE_NOT_CALIBRATED` and says so. The tests use a synthetic calibration
  that is labelled as such.
* **Language and scope.** English text only; onset and inheritance are not read from text (they can be typed as HPO ids); the text is held in memory
  for the call and is never stored, logged or sent anywhere.
* **A proceed verdict never says the true disease is in the index.** Diseases that are not in the index cannot be excluded.

Evidence status, as the repository reports it: Step 1 ranking accuracy is given as a pair, never as the first number alone. Headline (the case's
own paper is in the index): disease top-1 0.613, gene top-1 0.658. Strict (the case's own paper withheld, E0b, provisional AI-agent run): disease
top-1 0.232 (95% interval 0.175 to 0.284), gene top-1 0.305. This package changes neither number.

## Built on IMP01

The typed outputs are built on `genoarch_schema` (IMP01, `packages/genoarch_schema`): `StrictModel` and `HpoId` (from `genoarch_schema._types`,
which IMP01 does not list in its `__all__`; exporting them is a suggestion for IMP01), `Abstention`, `AbstentionReason` and `ResolveWith` (the
bridge in `bridge.py`), `PhenotypeTerm` (typed terms in `normalise.findings_from_phenotype_terms`), and `canonical_json` and `sha256_hex` (output
digests). The branch of this package is stacked on `impl-imp01-2026-12-23`.

## Run it

Needs Python 3.10 or newer, `pydantic>=2.5` and `numpy>=1.24`. The repository's `core/` and `packages/genoarch_schema` are not on an index, so
from a checkout put the three folders on the path:

    PYTHONPATH=core:packages/genoarch_schema:packages/genoarch_phenotyping python your_script.py

The index is the repository's `web/data/index.json.gz` (ontology release 2026-09-01; it carries labels and synonyms). The example below is run by
a test (`tests/test_phen_hygiene.py`), so it stays true.

<!-- example -->
```python
from pathlib import Path

from genoarch_core.engine import Engine
from genoarch_core.index_io import read_index

from genoarch_phenotyping import Finding, Gate, LexicalProposer, Normaliser, findings_from_s1a, ranking_from_analysis

engine = Engine(read_index(Path("web/data/index.json.gz")), {})
proposer, normaliser = LexicalProposer.from_kb(engine.kb), Normaliser(engine)

text = "Male infant with generalized hypotonia and global developmental delay from birth, a seizure at 4 months, and microcephaly. No hearing impairment."
s1a = proposer.propose(text)  # 1a: terms with spans, assertion, confidence
for term in s1a.terms:
    print(term.id, term.label, term.assertion, term.conf, term.spans, term.needs_review, term.review_reasons)

findings = findings_from_s1a(s1a) + [Finding("HP:0003623")]  # a typed onset term joins the terms from the text
s1b = normaliser.normalise(findings, accepted=["HP:0000365"])  # 1b: the reviewer accepts the negated term
print(s1b.present, s1b.absent, s1b.passthrough.onset, [(f.id, f.code) for f in s1b.flags])

analysis = engine.analyze(s1b.present, s1b.absent, top_k=engine.kb.n_diseases, n_next=3, parts=("rank", "next"))
s1d = Gate().decide(s1b, s1a=s1a, ranking=ranking_from_analysis(analysis), alpha=0.1)  # 1d: no calibration is shipped, so it abstains and says why
print(s1d.verdict, s1d.reason_code, [n.id for n in s1d.next_evidence])
print(s1d.message)
```
<!-- output -->
```text
HP:0001290 Generalized hypotonia present 0.91 [(17, 38)] False []
HP:0001263 Global developmental delay present 0.94 [(43, 69)] False []
HP:0001250 Seizure present 0.84 [(84, 91)] False []
HP:0000252 Microcephaly present 0.85 [(109, 121)] False []
HP:0000365 Hearing impairment excluded 0.87 [(126, 144)] True ['negation']
['HP:0000252', 'HP:0001250', 'HP:0001263', 'HP:0001290'] ['HP:0000365'] ['HP:0003623'] [('HP:0000252', 'over_general'), ('HP:0001250', 'over_general'), ('HP:0001263', 'over_general')]
abstain GATE_NOT_CALIBRATED ['HP:0001270', 'HP:0001249', 'HP:0002194']
No calibration is available for this gate, so a proceed verdict cannot be certified. The ranking below is not filtered by this gate.
```
<!-- end example -->

The negated term is held for review (`needs_review`) and stays out of the ranking until its id is passed in `accepted`. Each block has a JSON form
(`to_dict()`, keys exactly as in S01 section 2). A calibrated gate is built from a calibration file:

    calibration = GateCalibration.from_dict(json.load(open(path)))   # format "genoarch-gate-calibration"
    s1d = Gate(calibration, k_max=10).decide(s1b, s1a=s1a, ranking=ranking, alpha=0.1, ic_mass=ic_mass_ic6(engine.kb, s1b.present))

A demonstration command line is `python -m genoarch_phenotyping "text" [--rank]` (same path set).

## Modules

| Module | Role |
| --- | --- |
| `text.py` | tokens with code-point offsets, British-to-US spelling rules, a light plural stemmer, sentence splitter |
| `lexicon.py` | the dictionary: stem tuples to terms, labels before synonyms, abbreviation keys |
| `rules.py`, `assertion.py`, `data/assertion_rules.json` | trigger lists, scope windows, terminators, pseudo-triggers; negation, uncertainty, hypothetical, family |
| `confidence.py` | integer-thousandths confidence and the review decision |
| `proposer.py` | 1a: `LexicalProposer` (`propose`, `mentions`, `revision`) |
| `aspects.py`, `chains.py`, `hpo_tables.py`, `data/aspects.json`, `data/replaced_by.json` | metadata branches and `replaced_by` chains from HPO release 2026-12-09 |
| `normalise.py` | 1b: `Normaliser`, `Finding`, calls the core `prepare()` |
| `conformal.py`, `selective.py` | split-conformal quantiles in Mondrian strata, Clopper-Pearson bounds, the S01 section 8 table, fixed-sequence selection |
| `verdict.py` | 1d: `Gate` (rule A, conformal set size; rule B, calibrated score), `Ranking` |
| `models.py`, `schema_export.py`, `schemas/*.json` | the s1a, s1b, s1d typed outputs and their exported JSON Schemas |
| `bridge.py` | abstentions as IMP01 `Abstention` objects, output digests |
| `evaluation.py`, `tools/corpus.py` | the synthetic corpus: compile and score |

The dictionary of the shipped index has 19,178 terms, 44,980 phrases (labels and synonyms), 42,318 distinct keys, 103 abbreviation keys and 18 keys
shared by more than one term.

## Differences from S01 section 2 (each listed in the report)

`s1a.terms[].review_reasons` is an added field. `s1b.flags[].code` has six codes beyond the five S01 names. `s1d.score` and `.threshold` may be null, and
`.conformal_set` and `.selection_record` may be absent. `s1d.reason_code` takes the closed set in `constants.REASON_CODES`, which adds `SET_EMPTY`,
`GATE_NOT_CALIBRATED`, `UPSTREAM_ABSTAINED` and the two rule-B codes. Clinical-course terms are reported under `modifier` because the contract has three
passthrough keys. Constants the specification leaves open are named in `constants.py` with an owner step and listed in `constants.OPEN_CONSTANTS`.

## Tests and regenerating files

From the repository root, with the dev requirements plus `hypothesis` and `jsonschema`:

    python -m pytest -q packages/genoarch_phenotyping         # this package (give it its own pytest call)
    python -m pytest -q                                       # the repository's own tests
    ruff check core api scripts tests packages/genoarch_schema packages/genoarch_phenotyping

Tests refuse network access unless `GENOARCH_ALLOW_NETWORK=1` (none needs it). Tests that need the real index skip when it is not built.

    PYTHONPATH=core:packages/genoarch_schema:packages/genoarch_phenotyping python packages/genoarch_phenotyping/tools/make_golden.py   # golden files
    PYTHONPATH=... python -m genoarch_phenotyping.schema_export [--check]                                                               # JSON Schemas
    PYTHONPATH=... python packages/genoarch_phenotyping/tools/corpus.py evaluate                                                       # synthetic metrics
    PYTHONPATH=... python packages/genoarch_phenotyping/tools/build_hpo_tables.py PATH/TO/hp.json                                       # data tables

A change in a golden file is a change in behaviour: review the diff. `docs/js_port_notes.md` lists what a browser port must reproduce;
`docs/lexical_rules.md` documents the rules, the confidence arithmetic and the synthetic corpus numbers.
