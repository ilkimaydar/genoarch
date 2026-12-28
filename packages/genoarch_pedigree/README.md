# genoarch_pedigree

Step 16 (S16) of the Genoarch platform: pedigree construction and segregation, as a pure-Python library and a small command line.

**Research use only.** Everything this package writes is a research triage item for a human reviewer. It is not a clinical result and it is not advice for any person or family.
Every family in this folder is synthetic: made up, with made-up genotypes and made-up kinship values. Nothing here reads a file you did not name, a clock, or the network.

## What it does

| Task | What you get |
|---|---|
| Read a family | PLINK PED text, a GA4GH Phenopacket v2 Family block, or CaseSpec v2 `pedigree` members all become one internal `Pedigree`. |
| Check the structure | `validate` returns findings with codes, a severity (`error`, `warn`, `info`), the ids involved and a repair hint: duplicate ids, self-parents, missing parents, parent sex, cycles, loops, consanguinity, twins, size cap. |
| Check genotypes | Mendelian errors, sex and ploidy (X-linked) consistency, twin concordance, de novo candidates, proband origin label, trio phase. |
| Check relatedness | Supplied pairwise kinship values (from S02) against the kinship the pedigree implies. Nothing is estimated here. |
| Score segregation | Exact full-likelihood Bayes factor (variable elimination; loops, X-linked, monozygotic twins, phantom founders), conditioned on the proband's genotype; points `8 ln(BF) / ln 350`, truncated toward zero to 0.1, capped; strength label; a 36-setting sensitivity grid. |
| Say what would help | Best attainable evidence (exact enumeration, else seeded Monte Carlo) and next-best relatives to test, ranked by expected gain in log10 BF. |
| Abstain | Six abstention codes with the spec's fixed messages; nothing is scored when the input does not support it. |
| Draw | Nodes and edges as JSON for a case board (no graphics are produced). |

The output labels `PP1` or `BS4` are research triage labels for a human to confirm (`human_confirmation_required` is always `true`; `pp4_coupled` is always `true`). They are not a classification.

## What it does not do

* It does not classify anything, name anything, or give advice. A person decides what to do with a triage item.
* It does not estimate kinship or call genotypes. It uses the numbers it is given.
* It has no pedigree editor and no TypeScript port (S16-05 browser half, S16-08, S16-10), no compound-heterozygous pair scoring (S16-17, second half; the multi-family combination is in `multi_family.py`, and it assumes independent families), no GA4GH Pedigree mapping (S16-16), and no benchmark of published families (S16-12). See the tracker rows that come with the report.
* It models neither mitochondrial inheritance nor pseudo-autosomal X sites. Both abstain or are out of scope.
* Nothing is calibrated empirically in v0: `risk_ledger.guarantee` is `"none"` and the only bound quoted is the analytic Markov bound (`P_null(BF >= c) <= 1/c`).

## Worked example

Files (all synthetic, each starting with the header `SYNTHETIC, not a real person`):

* `examples/syn_f1.ped`: the family as PED text.
* `examples/worked_request.json`: the request (family, proband `S6`, candidate `1-100000-A-T` with inheritance `AD`, seven genotype calls, six kinship rows, model, as-of date).
* `examples/worked_output.json`: the golden output (`--json`).
* `examples/worked_summary.txt`: the golden printed summary.
* `examples/worked_drawing.json`: the golden drawing data (`--draw`).

Run it from the repository root (the three sibling packages the library composes with are put on the path):

```
PYTHONPATH=packages/genoarch_pedigree:packages/genoarch_schema:packages/genoarch_interop:packages/genoarch_prov \
  python -m genoarch_pedigree packages/genoarch_pedigree/examples/worked_request.json
```

It prints:

```
verdict: complete  family: SYN-F1  synthetic: True
people: 9, typed: 7
origin: inherited_maternal
bayes factor 25.83, worst case over 36 settings 11.16, points 3.2 (PP1, Moderate), ruleset clingen-2024
research triage item: a human must confirm it before it is used
Research use only. This is a research triage item for a human reviewer: not a clinical result, and not advice for any person or family.
output digest: fe245a4dd7528947
```

How to read it. Nine people, seven typed. The proband `S6` carries the candidate allele and her father `S5` is typed a non-carrier, so the origin label is `inherited_maternal`. Five informative meioses all agree with the phenotype (the full list is in `family_summary`). The nominal Bayes factor is 25.83; the points use the worst case over the 36-setting grid (11.16), which is `3.2` points, a Moderate strength label (2 to under 4 points) and criterion `PP1`. With the people typed so far, 25.83 is already the largest factor any pattern of those calls could give, and the family is large enough for the factor to reach a point, so no abstention applies. `next_best_tests` says that typing the unaffected sister `S9` is the most useful next step (expected gain 0.17 in log10 BF). With `--json` you get every field, with `--draw` the drawing data. The six kinship rows are consistent with the pedigree, so `pedigree.identity_checked` is `true`; without rows it is `false` and the output says so instead of guessing.

The spec's own example (`tests/fixtures/example_input.json`, byte copies of the files next to the spec) gives the same Bayes factor (25.8286634820937) and points (3.2).

## Public API

| Name | What it is |
|---|---|
| `run(request, *, default_as_of=None, max_persons=12, s02=None, seed=16, max_exact_patterns=1024)` | The driver: one request in, one output mapping out (`udp.s16.out/1`). Raises `S16InputError` only for a request that is not a request. |
| `parse_ped(text)`, `parse_family(block)`, `members_to_pedigree(members)`, `read_family({format, body})` | Readers; each returns `ParsedFamily(pedigree, folded, dropped_paths)` and raises `PedigreeParseError(code, detail)`. |
| `apply_ext(pedigree, ext)` | Apply `{id: {age_band, mz_twin_of, liability_class}}`. |
| `to_ped(pedigree)`, `to_family(pedigree)`, `to_casespec_members(pedigree)` | Writers. The CaseSpec writer pseudonymises ids to `P`, `F`, `M`, `S1`... through `genoarch_interop` and lists the fields CaseSpec cannot hold. |
| `validate(pedigree, *, mode, max_persons, declared_consanguinity, require_proband)` | Structural findings (`Check` rows). `CHECK_TABLE` maps each code to severity, message and hint. |
| `Pedigree`, `Person`, `Check`, `ParsedFamily` | Frozen records. A person has no slot for a name, a date or free text. |
| `PedigreeParseError`, `S16InputError`, `EngineLimitError` | Errors. None of them echoes a value from the input. |
| `NOTICE` | The research-use-only notice that every output carries. |

Deeper modules (import them by name): `engine.LikelihoodEngine` and `Model`, `segregation` (`bayes_factor`, `sensitivity`, `attainable_evidence`, `rank_tests`), `rules` (points, caps, ruleset registry, strengths), `genotype`, `kinship`, `summary.family_summary`, `calibration` (exact null distribution), `multi_family.combine_families` (S16-17, first half: the product of the Bayes factors of two or more scored families, with the points on the S04 scale and the ruleset's cap; independence is assumed, not checked, and no multi-family tier is given; IMP88, edited and unverified), `abstain`, `drawing.pedigree_drawing`, `integration` (CaseSpec in, `StageResult` and provenance events out) and `shims`. Note that `genoarch_pedigree.validate` and `genoarch_pedigree.run` name the functions; import their modules with `from genoarch_pedigree.validate import ...`.

## Composition with the platform

| Package | Used for |
|---|---|
| `genoarch_schema` | `CaseSpec`, `Member`, `Abstention`, `StageResult`, `make_stage_result`, `PinRef`, `DeterminismClass`, `sha256_hex`, identifier screening. |
| `genoarch_interop` | PED refusal codes, `build_pedigree` (cap of 12, pseudonyms), `convert_to_abstention`, the variant key shape. |
| `genoarch_prov` | Provenance events (`stage_started`, `stage_succeeded`, `stage_abstained`) written to a log the caller owns. |

Not imported, and why: `genoarch_resources` (S16 reads no resource at run time; its four dated pins are static), `genoarch_privacy` (S16 has no free-text slot to scan; ids are screened with the schema's identifier shapes), `genoarch_gov`, `genoarch_dag`, `genoarch_connectors`, `genoarch_phenotyping`, `genoarch_qa` (nothing in S16 calls them).

### Integration shims

Packages for Steps 2 to 5 now exist under `packages/` (`genoarch_variants`, `genoarch_annotate`, `genoarch_evidence` and `genoarch_reconcile`), but this package imports none of them, so `shims.py` still holds small local models named after the stage. Each is an **integration shim**: replace it when the real package is wired in, and keep the function names.

| Shim | Stage | What it holds |
|---|---|---|
| `S02Report` | S02 | `permits` (segregation true, false or "n/a") and `relatedness` rows `{a, b, kinship, mendel_error_rate, state}`. A segregation permit that is present and is not `true` (false or "n/a") withholds the run with `PEDIGREE_INCONSISTENT`, as the Step 4 bridge does (VER12-008); a permits block without the key does not block. This rule is provisional until the owner answers OWN05-068 (what happens to a family whose S02 permit is missing or not true): it is none of the three options of that row as they stand, and `genoarch_annotate` leaves its side of the row as an owner row without a change (VER11-023, VER28C-010). |
| `S03Handoff` / `s03_handoff` | S03 | The pedigree block, the origin label and whether de novo and segregation calls are withheld. |
| `S04Prefill` / `s04_prefill` | S04 | A `PP1` or `BS4` item to pre-fill under mandatory human confirmation. The `status` value `prefilled_unconfirmed` is UNVERIFIED. |
| `S05NextEvidence` / `s05_next_evidence` | S05 | `NextEvidence` rows from `next_best_tests`. |

## Check codes

Codes that appear in the spec's examples are used as written. Codes the spec does not name are this package's own picks and are **UNVERIFIED** names: `E_ID_SHAPE`, `E_MZ_TWIN`, `E_EXT_VALUE`, `E_SEX_REQUIRED_XL`, `W_EXT_UNKNOWN_ID`, `I_CONSANGUINITY_DECLARED_MISMATCH`, `E_PLOIDY_MISMATCH`, `E_MZ_TWIN_DISCORDANT`, `W_GENOTYPE_CODE_UNKNOWN`, `W_GENOTYPE_UNKNOWN_PERSON`, `E_RELATEDNESS_MISMATCH`, `W_RELATEDNESS_UNKNOWN_SAMPLE`, `I_IDENTITY_NOT_CHECKED` (shown as the flag `pedigree.identity_checked`), `W_ENGINE_LIMIT`. The sixth abstention code `PROBAND_GENOTYPE_UNUSABLE` is also a package pick.

The multi-family combiner `multi_family.combine_families` (IMP88) refuses with six codes of the same kind: `E_COMBINE_FIGURE`, `E_COMBINE_BASIS`, `E_COMBINE_COUNT`, `E_COMBINE_NOT_SCORED`,
`E_COMBINE_FAMILY` and `E_COMBINE_RULESET`. They are this package's own picks and UNVERIFIED names: no specification names them; a note of register row OWN05-345 (column v4_note) lists all six, `E_COMBINE_FIGURE` in full and the other five by their suffix (VER28C-006).

## Spec conflicts and differences

* S05's `NextEvidence.source` is a Literal of `S01`, `S03`, `S04`, `S05`, so the value `S16` that the spec expects does not fit; the shim keeps `S16` and the conflict is for the owner.
* The platform `Abstention.detail` holds at most 300 characters; the spec's message for `TOO_FEW_INFORMATIVE_MEIOSES` is longer. `to_stage_result` cuts it and reports `DETAIL_TRUNCATED`; the full text stays in the output.
* The platform `ResolveWith` has no `id`, `needs` or text value, and its `quantity` is numeric; S16's `resolves_with` items carry ids. The conversion keeps the action and drops the rest (reported in the notes).
* CaseSpec inheritance vocabulary is `AD`, `AR`, `XLD`, `XLR`, `MT`, `unknown`; S16 knows `AD`, `AR`, `XL`. The mapping is in `integration.CASESPEC_MODES`; anything else abstains.
* CaseSpec member ids are `P`, `F`, `M`, `S1`...; the spec's examples use other ids (proband `S6`). Both work: the readers keep the ids they are given.
* The spec's section 2 lists `candidate.variant_id` but its edge-case inputs omit it. It is optional here.
* The spec's reference fixes the proband as heterozygous in the attainable-evidence enumeration and returns no grid for AR and X-linked models. This package uses the proband's actual call and computes a grid for AR and X-linked models by analogy (UNVERIFIED).
* The spec's reference defaults `synthetic` to true; here it defaults to false and must be stated.
* `genoarch_interop.RUO_NOTICE` is Phenopacket-specific and uses vocabulary this package avoids, so the package has its own `NOTICE`.

## UNVERIFIED and package picks

Kinship class boundaries `2^-(d + 1.5)` (0.354, 0.177, 0.088, 0.044); the AR and X-linked default penetrance rows and their sensitivity grids; the Monte Carlo settings (400 samples, seed 16), the exact-enumeration limit (1024 patterns) and the elimination width limit (9 variables); the stage name `pedigree_segregation`; the shape of the drawing data and of `family_summary` (S16 and SI1 define neither); the online date of Jarvik 2016 used for the `jarvik-2016` ruleset start; the multi-family Jarvik tiers (not implemented); in `multi_family.py` the basis `BASIS = "grid_worst_case"` (the end of the sensitivity grid that lies against the evidence, the rule `run` applies to one family) and `MIN_FAMILIES = 2`, both picks, with `basis="nominal"` as the other value. The four dated resource pins are the spec's.

## Tests

No installation is needed. From the repository root, with Python 3.10 or newer:

```
python -m pytest -q -p no:cacheprovider packages/genoarch_pedigree
```

The suite needs `pytest`, `pydantic` and (for the property tests) `hypothesis`; without `hypothesis` the property tests are skipped at collection. The tests refuse all outgoing connections. The spec's example folder is copied byte for byte into `tests/fixtures/` and is never edited.

Set `GENOARCH_UPDATE_GOLDEN=1` to rewrite the golden files in `examples/` after an intended change, then read the diff.
