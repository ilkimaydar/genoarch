# genoarch_evidence

Step 4 of the platform (S04, variant assessment) as a **research triage** library: evidence-item models, the computational-evidence combiners and their
threshold bands (BG25 Table 1, encoded from the specification's reference file and not re-read in the paper; the package ships calibration code and no calibration set, so it issues no firm tier), a rule engine that combines items into a research triage tier or an abstention with a reason, and the person-entered items that the code
refuses to assert by itself. Status: draft, version 0.1.0, built by IMP25 (created 2026-12-25).

**Research use only.** This is a research triage of computed and person-entered evidence for a variant. It is not a clinical classification, is not validated for
use in care, and must not be used to make decisions about any person. Every sentence the package can emit is checked against a word list at build time and again
in the test run (`tests/test_wording.py`).

Every example in this package is **SYNTHETIC**: invented variants, genes, scores and reviewers; no real person, case or measurement.

Specification: `S04 - Variant pathogenicity assessment` (sections 2 to 8 and the backlog of section 10). Sub-steps 4a, 4c and 4d (SB3) and 4b, 4e, 4f and 4g (SB4)
belong to other builds; this package only leaves places for them (see "Extension points").

## What it does

| piece | module | what it holds |
| --- | --- | --- |
| evidence items | `models` | one item = criterion code, direction, strength, points, source, as-of date, who asserted it (software rule or a named person reference) |
| points and tiers | `points` | the points scale 1/2/4/8, the published tier bands, the Bayesian posterior and the five-setting prior sensitivity |
| threshold bands | `tables`, `combiners` | PP3/BP4 bands per predictor (BG25 Table 1, encoded from the specification's reference file and not re-read in the paper; not calibrated by this package), the concordance rule, the splice thresholds, the caps |
| licence gate | `licences` | predictor register with licence classes, run modes, version dates and the as-of rule; fails closed |
| automated criteria | `criteria` | PM2, BA1, BS1, PM4, BP3, PP3, BP4 and PVS1 (conditions only) |
| person-entered items | `entered`, `codes` | PS2, PM6, PM3, PP1, BS4, PS3, BS3, PS4, BS2 (and PM1, see notes); each one needs a citation; nothing is inferred |
| calibration | `calibration` | one-sided Clopper-Pearson bounds, fixed-sequence thresholds, isotonic map, Mondrian classes, the firm-tier gate |
| VUS list | `vus` | which extra evidence would move a variant into the LP or LB range (deterministic v0) |
| engine | `engine` | `assess()`: pure and deterministic; the output of S04 section 2 |
| wording | `wording` | every sentence the package emits, the notice, the forbidden-word lint |
| envelope | `envelope` | `StageResult`, shared `Abstention` and `Denial` objects, provenance events |

A firm tier (P, LP, LB, B) is issued only when a criterion was evaluated, no Strong-or-stronger evidence points the other way, and a calibration table has shown
that automated calls in that variant class meet the precision target. Without a table the engine issues the middle tier (VUS) or abstains, and says why.

## Run it

No install is needed from a clone: `conftest.py` puts the sibling packages on the path for the tests. For the command line, set the path by hand (from the
repository root):

```bash
P=packages
PYTHONPATH=$P/genoarch_schema:$P/genoarch_interop:$P/genoarch_prov:$P/genoarch_evidence \
  python -m genoarch_evidence $P/genoarch_evidence/examples/example_input.synthetic.json
```

It prints the indented output JSON; `--out FILE` writes canonical JSON instead. An input that names a reserved or unknown ruleset is refused with exit code 2.

## Worked example

This block is run by the test suite (`tests/test_readme.py`) from this folder. The input is the S04 example adapted to this package (scores sit on the variant).

```python
import json
from pathlib import Path

from genoarch_evidence import assess
from genoarch_evidence.__main__ import load_input

data = load_input(Path("examples/example_input.synthetic.json"))  # SYNTHETIC case
out = assess(data)
record = out["variants"][0]
print(out["verdict"], record["points"]["total"], record["call"]["tier"])
print([(item["code"], item["points"]) for item in record["evidence"]])
print(record["probability"]["p_bayes"], record["points_to"])
print(out["abstentions"])

item = {
    "variant": "12-100000100-G-A",
    "code": "PS3",
    "strength": "strong",
    "citation": "doi:10.1000/synthetic.0001",
    "as_of": "2026-01-15",
    "origin": "person",
    "asserted_by_ref": "rev_a",
}
out = assess({**data, "user_evidence": [item]})
record = out["variants"][0]
print(out["verdict"], record["points"]["total"], record["call"])
print([a["code"] for a in out["abstentions"]])
```

```text
complete 3 VUS
[('PM2', 1), ('PP3', 2)]
0.4999 {'LP': 3, 'LB': -4}
[]
abstained 7 {'points_tier': 'LP', 'tier': None, 'status': 'withheld'}
['CALIBRATION_GATE']
```

Walk-through. The variant is a rare missense change (PM2, +1). AlphaMissense 0.93 falls in the +2 band of the BG25 table and ESM1b -13.0 in the +2 band,
so the concordance rule keeps +2 (PP3). Total 3 points: the VUS band (0 to 5). The posterior is 0.4999 at prior 0.10 and c 350 (a model value, not a measured
frequency; the five prior settings all stay in VUS). The output lists what would reach LP (3 more points) or LB (4 fewer) and which person-entered evidence could do it.
In the second half a person adds PS3 (Strong, 4 points) with a citation: the total is 7 points, in the LP band, but no calibration table exists, so the tier is
withheld with the code `CALIBRATION_GATE` and the evidence stays listed. The golden outputs (`examples/example_output.golden.json` and `examples/cases/*.golden.json`)
are compared byte for byte; regenerate the inputs with `python3 -I examples/make_cases.py` and the goldens with `GENOARCH_UPDATE_GOLDEN=1` (review the diff first).

## Public API

| name | what it is |
| --- | --- |
| `assess(data, *, calibration=None)` | the engine; `data` is an `S04Input` or a dict; returns the output dict of S04 section 2; raises `InputRefused` for a reserved ruleset |
| `S04Input`, `EvidenceItem`, `Direction`, `Strength` | the input model and the evidence-item model |
| `screen_user_evidence(raw_items, *, variant_ids, run_as_of)` | the person-entry screen; returns accepted items and refusals (`Refusal`, `ScreenResult`) |
| `posterior`, `tier_from_points`, `tier_from_posterior` | the points arithmetic |
| `cp_lower`, `cp_upper`, `n_zero_error`, `max_errors` | one-sided Clopper-Pearson bounds and the error-free counts |
| `ReferenceCase`, `mondrian_class`, `fit_table`, `CalibrationTable` | build and use a calibration table from reference cases (all synthetic in the tests) |
| `to_stage_result`, `to_abstention_objects`, `provenance_events` | composition with `genoarch_schema`, `genoarch_interop` and `genoarch_prov` |
| `RUO_NOTICE`, `find_forbidden`, `ensure_clean`, `emittable_strings`, `WordingError` | the notice and the wording lint |
| `parse_ruleset` | splits `name@version`; `tavtigian2020_points@1` is the only one built |

## Rules in brief

**Points and tiers (S04 4.5).** Supporting, Moderate, Strong and Very Strong are 1, 2, 4 and 8 points. Totals: P at 10 or more, LP 6 to 9, VUS 0 to 5, LB -1 to -6,
B at -7 or fewer. The posterior is `odds/(1+odds)` with `odds = prior/(1-prior) * c^(points/8)`, defaults 0.10 and 350. At 6 points the exact posterior is 0.8999,
just under the 0.90 line, so posterior bands and points bands differ only there; the points band is the one used for the tier.

**Routing (4.1).** Missense goes to PP3/BP4; synonymous, intronic and splice-region changes to the splice thresholds (SpliceAI 0.2 or more: +1, 0.1 or less: -1);
loss of function to the PVS1 conditions; in-frame indels to PM4/BP3 only; UTR, structural and deep intronic changes receive no computational evidence.

**Computational evidence (4.2, 4.3).** The primary predictor gives PP3/BP4 points from its band. A second predictor can only weaken the result: the smaller
magnitude when both agree, 0 when they disagree (the specification's own pick, test A6). A GoF or DN mechanism caps PP3 at Supporting, and PP3 plus PM1 is capped at 4 points. A score that is not a plain number, or lies outside 0 to 1 for a probability-scaled predictor (range UNVERIFIED), makes the input invalid.

**Automated criteria.** PM2 (+1, only when S03 says `RARE_RESOLVED` and `pm2_eligible`; missing or unresolved frequency is never read as rare), BA1 (-8, mapped to the
Very Strong row: UNVERIFIED), BS1 (-4), PM4 (+2 when the upstream flag says the change is outside a repeat) and BP3 (-1 inside one), PVS1 (+8 only when mechanism is LoF,
VEP says high-confidence loss of function and NMD is predicted; the strength tree is not built). PS1 and PM5 wait for a ClinVar codon index and are not produced.

**Person-entered items (4.4).** Accepted with a citation (`doi:`, `pmid:` or `pmcid:` only), an as-of date not after the run's as-of date, a direction that matches the
code and strength/points that match the strength table, one item per test group and variant. Refused with a code and a fixed sentence (the typed text is never echoed):
automated codes, codes withheld by design (PP2, BP1, PP4, PP5, BP6), unknown codes, a wrong origin, a repeated group, and so on. Origins: `person`, or `curated_draft` with an `item_id`.

**Abstention (section 5).** Every abstention has a code, a fixed sentence and a `resolves_with` list.

| code | when | source of the sentence |
| --- | --- | --- |
| `NO_EVIDENCE` | no criterion could be evaluated | spec section 5 |
| `NO_PREDICTOR_IN_DOMAIN` | no calibrated predictor covers the consequence (in-frame, UTR, structural, deep intronic) | spec section 5 |
| `PREDICTOR_DISCORDANT` | the second predictor does not agree with the primary: opposite direction, or no evidence of its own (0 points; the second case is this build's reading, UNVERIFIED) | spec section 5 |
| `CRITERIA_CONFLICT` | 4 or more points on each side | spec section 5 |
| `CALIBRATION_GATE` | a firm tier is reached but no table validates it | spec section 5 |
| `LICENCE_DENIED` | a non-commercial predictor in `open_only` mode | spec section 5 |
| `ASOF_BEFORE_TABLE`, `ASOF_NO_VERSION`, `PREDICTOR_NOT_SUPPLIED` | as-of date before the earliest table; no dated predictor version by then; no score supplied | this package (UNVERIFIED wording) |

**Calibration and the gate (section 5).** Targets: P 0.99, LP or P 0.90, LB or B 0.90, B 0.99. A threshold is certified by a one-sided Clopper-Pearson bound over a
fixed sequence of point thresholds (Learn-then-Test style; empty steps are skipped), per Mondrian class (variant type, mechanism, predictor profile). Error-free
counts needed at 95%: 29 for 0.90 and 299 for 0.99, so a class with fewer reference calls than that can never be certified. The probability map is isotonic and is not extrapolated.
The package ships code only: no reference set of real variants is bundled, so the shipped engine runs with `calibration=None` and no firm tier is issued.

**Licences (3.1).** Predictors carry a class (A to D), allowed modes (`open_only`, `academic_nc`, `byo`) and dated versions. Unknown predictors, unknown modes and
versions that cannot be dated are refused. The version rule: the newest version published by the as-of date.

**As-of date (section 6).** A date or a month; a month counts as its last day. The only table with bands is BG25 (available from 2025-06-30); PE22 is registered
without bands because its values are not in the specification.

## Composition and integration shims

Imported, never copied: `genoarch_schema` (`Abstention`, `StageResult`, `make_stage_result`, `canonical_json`, `sha256_hex`, `DeterminismClass`),
`genoarch_interop` (`is_canonical_key`, `convert_to_abstention`), `genoarch_prov` (`ProvenanceLog`; the tests verify the chain). `genoarch_resources` is read only
by a test that compares the licence letters. Not imported: `genoarch_connectors` (no score fetching here), `genoarch_gov`, `genoarch_privacy`
and `genoarch_dag` (wiring is the integration agent's), `genoarch_phenotyping` (PP4 belongs to Step 5), `genoarch_qa`.

| integration shim | stands in for | what it is |
| --- | --- | --- |
| `S03Variant`, `S03Vep`, `S03Freq`, `S03Clinvar` (module `models`) | the S03 output model (`genoarch_annotate` is the Step 3 package; this package does not import it) | only the fields S04 reads; `lof`, `nmd`, `in_repeat_region` are UNVERIFIED names |
| `GeneContext`, `Params`, `S04Input` | the S04 input contract of section 2 | the fields this build uses; `mechanism_set`, `pvs1_allowed` and `pp3_cap` are the extension fields for sub-step 4e |
| plain output dict | the downstream S05 and later readers | no shared model exists yet; `to_stage_result` wraps it |

## Extension points

* 4a/4c/4d (SB3) and 4b/4e/4f/4g (SB4) are not built. `GeneContext.pvs1_allowed` and `GeneContext.pp3_cap` are read as inputs (from 4e), and `GeneContext.mechanism_set` is accepted and not read (see Spec conflicts and notes); items with `origin: curated_draft`
  are the place for reviewed drafts; `S04Input.models` is carried and unused; `params.spec_id` only produces a banner (the CSpec client, S4-11, is not built).
* Score sources: scores are injected on the variant (`scores`). A VEP, AlphaMissense or ESM1b connector belongs in `genoarch_connectors` and should fill that field.
* Variant-level references: `PS1` and `PM5` need a ClinVar codon index (S4-10); `vus.py` leaves `gain_per_cost` and `p_reach_lp` as null until sourced likelihoods exist (S4-14 v1).

## Spec conflicts and notes

| where | specification wording | this build |
| --- | --- | --- |
| section 2 contract vs 4.3 | mechanism enum has no value for "conflicting"; 4.3 talks about conflicting mechanism | not built; only the enum values are used |
| SB4, Conflicts with neighbouring specifications, row 3 (line 175 of that specification) | S04 section 4.3 reads `mechanism_set`, `pp3_cap` and `pvs1_allowed` | `GeneContext` accepts `mechanism_set` (the words LoF, GoF and DN) and the engine does not read it: it reads `mechanism`, `pvs1_allowed` and `pp3_cap`, so a set beside the word `unknown` is accepted and ignored; reading it waits for the producer row OWN05-287 (UNVERIFIED which stage fills it) |
| 4.4 lists vs 4.2 | PM1 is not in the person-entered lists; 4.2 caps "PP3 plus PM1" | PM1 is accepted as a person-entered item (UNVERIFIED, owner to confirm) |
| 4.5 | no points are given for BA1 | -8, the Very Strong row (UNVERIFIED) |
| 4.5 | no named strength for 3 points | labelled moderate; the points carry the number |
| `S04_examples/example_output.json` | `licence.denied` lists REVEL although no REVEL score was named | only predictors that were requested or supplied and refused are listed |
| `S04_examples/example_output.json` | `vus_resolution` shows likelihood-based numbers | v0 is deterministic and carries nulls where v1 needs sourced likelihoods |
| `S04_examples/example_output.json` | `not_evaluated` omits PM3 and BS2 | all six person-entered groups are listed |
| `S04_examples/example_input.json` | `params.fixture_scores` | not supported; scores live on the variant |
| `tests/spec_examples/s04_reference.py.txt` | file `s04_reference.py` | byte-identical copy stored with a `.txt` ending, because its late import would fail the repository lint |

## UNVERIFIED

BG25 numbers were taken from the specification's reference file and not re-read in the paper; PE22 band values are not encoded; Sequence Ontology term lists beyond
`missense_variant`; the VEP field names `lof`, `nmd`, `in_repeat_region`; the meaning of the `byo` mode; AlphaMissense v3 publication date; the closed list of
`resolves_with` actions; the wording of the three package-added abstention sentences; a second predictor with a score in no band counts as not agreeing; the 0 to 1 ranges of probability-scaled predictors; the use of `lo95`/`hi95` as one-sided bounds; Python 3.10 itself was not run.

## What this does not do

It does not fetch anything (no network, no service call); it does not run a predictor; it does not read a genome file; it does not look at phenotype; it does not
issue a firm tier without a validated table; it does not assert any criterion that needs a person's judgement; it is not a clinical classification and is not
validated for use in care. Not built from the backlog: S4-05, S4-06, S4-07 (clients and workers), S4-11 (CSpec client), the AT18 strength tree, PS1 and PM5, the v1 value-of-information engine.

The text of `vep.hgvsc`, `vep.hgvsp` and `vep.mane_select` is data: it is copied unchanged into `variants[].hgvs` and nowhere else, and this package does not check its
shape (review VER12-022). A consumer shows it in a data field, never as prose or as a message.

## Owner decisions

O1 (S04 3.1): whether charging credits or persisting class D-derived points makes a run commercial; the gate follows the default (no credits on `academic_nc`).
O2: whether to buy any licence (a human act). O3: the gnomAD licence conflict (S4-09 context). Also: confirm the PM1 handling and the BA1 mapping above.

## Tests

From the repository root, once per interpreter:

```bash
nice -n 10 python -m pytest -q -p no:cacheprovider packages/genoarch_evidence
```

The suite needs no network, browser, GPU or environment variable, refuses sockets while it runs, and finishes in well under a minute.
