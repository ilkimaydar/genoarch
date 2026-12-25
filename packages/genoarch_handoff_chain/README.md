# genoarch_handoff_chain

Hand-off adapters between the stage packages of the chain intake, phenotype, variants, pedigree, annotation, structural variants, evidence and reconciliation
(S19, S01, S02, S16, S03, S20, S04, S05). Research use only; every example here is synthetic. Nothing in this package is a result about a person, a
diagnosis or advice: it moves what one stage emitted into the shape the next stage reads, and when it cannot do that without guessing it refuses with a
fixed code (`HandoffRefused`) or keeps the item in a `held` list with the reason.

The stage packages were built one by one from the stage specifications, and the contract table of the interface review (IFC01) found that their outputs
do not connect as written: different id forms, flag names, vocabularies and nesting. This package holds the pure functions that close those gaps, written
against the shipped packages. It imports them (nothing is copied from a package, nothing in a package is edited) and adds only the missing step.
A gap that needs a specification edit or a change inside a package is not patched in code: it is in `docs/impl/IMP50/PATCH_NOTES.md`.

## Worked example

`examples/chain_input.synthetic.json` is a synthetic case. Its text begins with the field `synthetic_notice`: "SYNTHETIC, not a real person". It holds an S02 sample map, pedigree and permits,
an S03 output, an S16 segregation block, two S20 abstentions and one S03 abstention. The example runs the case through the adapters, hands the S04 input to
the S04 engine to show that it reads the flags the adapter set, and builds the S05 input, which S05's own model validates.

```python
import json

from genoarch_handoff_chain.example import render, run_example

data = json.load(open("examples/chain_input.synthetic.json", encoding="utf-8"))
result = run_example(data)
assert render(result).encode("utf-8") == open("examples/chain_output.golden.json", "rb").read()
print(result["case_id"], result["s04"]["criteria"]["2-200000200-G-A"], result["s05"]["held_variants"])
```

The same from a shell, run in the package folder. The package imports its sibling packages, so `PYTHONPATH` must hold the repository's `core` folder and every
folder under `packages/` (POSIX shell); without it the command ends in `ModuleNotFoundError` for a sibling package, for example `genoarch_evidence`:

    PYTHONPATH="../../core:$(printf '%s:' ../*/)" python -m genoarch_handoff_chain examples/chain_input.synthetic.json

The output is byte-stable (sorted keys, no clock, no network); `examples/chain_output.golden.json` is the committed copy and a test compares them under another hash seed.

What the golden file shows: the case label became a platform case id; S02's sample pseudonyms became member ids and PED rows without reusing a string; the COMMON
variant stays in the list S04 reads and carries the BS1 flag (DEFAULT_ASSUMED, below); the mitochondrial permit is not granted so that family is dropped and
listed; the S04 and S03 outputs were joined into flat rows for S05, and the variant with no probability was held with its reason instead of being given one; an S03
abstention got an A10 reason from the S03 register and a token action (the sentence is kept beside it); the two S20 abstentions carry their event ids in the detail;
the S16 result became a PP1 draft that S04 accepts only after a person's reviewer reference, citation and date are added, with the fractional points left out.

## Public API

| Function or object | Hand-off | IFC01 rows |
|---|---|---|
| `case_id_for`, `case_id_table` | case label to `CaseId` | CASEID |
| `sample_members`, `SampleMembers` | S02 sample pseudonyms to member ids (`P`, `F`, `M`, `S1`) | MEMBERID, S03SAMPLEID |
| `variant_key_for`, `sv_event_id`, `parse_sv_event`, `classify_variant_id`, `split_variant_ids` | key text (MT included) and S20 event ids | VARKEY_MT, SVID, S03IDFORM |
| `s05_accepts`, `s05_id_gate` | asks the installed S05 id pattern; holds ids it refuses | VARKEY_MT, SVID (consumer side) |
| `qualify_hgvsc` | c. text with its MANE Select accession | HGVSFORM |
| `frequency_flags`, `s04_variants`, `build_s04_input`, `FrequencyFlagPolicy` | S03 to S04: pm2, ba1, bs1 flags, COMMON variants | S04FLAGS, S04COMMON |
| `reason_register`, `reason_table`, `normalise_abstention`, `action_token`, `ReasonPicks` | any stage abstention to the A10 shape, token actions | CODEUNMAPPED, RESOLVE_S03, RESOLVE_S16, RESOLVE_S20 |
| `call_from_genotype`, `ped_rows` | genotype to call word; member rows to PED rows | GTVOCAB, PEDCODES |
| `chain_build`, `moi_to_schema`, `moi_for_s05`, `as_of_date` | build, inheritance and date words | BUILDCHM13, S02BUILD, S03BUILD, MOIVOCAB, S05MOIUNK, ASOF |
| `s01_universe`, `ancestry_for_s03` | S19 universe and ancestry status | S01UNIV, S03ANC, X_S19S03 |
| `permit_gate`, `permit_allows`, `PermitPolicy` | S02 permits drop S03 model families | S03PERMITS, S16PERMITS |
| `flatten_variants`, `s05_models`, `gene_moi_for_s05`, `build_s05_input`, `phenotype_input` | S04 and S03 to S05 | S05PCAL, S05NEST, S05VUS, S05GENEMOI, S05STEP1PKG, S05CALRUN |
| `draft_from_segregation`, `drafts_from_mito`, `drafts_from_curation`, `complete_draft`, `SegregationPolicy` | S16, 4a and 4g evidence as drafts for S04 | S04POINTS, S04RULESET, S04PP4, S04STRENGTH, S04UEVID |

Every function that takes input also refuses what it cannot place; none echoes the refused value. `REFUSALS` lists the codes.

## Decisions taken under a recommended default (DEFAULT_ASSUMED)

Each sits in one frozen object in `settings.py`, and a test shows another value changes the output. All picks are UNVERIFIED until the owner confirms them.

| Decision | Object | Default | Another value |
|---|---|---|---|
| TH18, frequency flags | `FrequencyFlagPolicy` | a COMMON variant gets the BS1 flag, never BA1; no BA1 floor is invented | `common_candidate="ba1"`, `ba1_floor_lb95`, `include_common=False` |
| TH13, reasons of S03 codes | `ReasonPicks` | seven picks, one per S03 code | any other tuple |
| TH17, permits | `PermitPolicy` | a family is dropped when its permit is not true, and a permit that S02 does not list counts as not true (S02's own example gives "n/a" to the permits of a case without parents) | `drop_when="false_only"`, `when_missing="keep"` |
| TH17, which permit gates which family | `PermitPolicy.family_permit` | `de_novo` with `denovo`, `ar_hom` and `ar_comp_het` with `recessive`, `mt` with `mito`; `ad_inherited` and `xl` are never gated (a pick that no file read states: UNVERIFIED) | any other tuple of (family, permit) pairs, for example `()` gates nothing |
| D-S16-4, S16 evidence | `SegregationPolicy` | the Tavtigian label; autosomal-dominant results only; points never forwarded | `strength_source="jarvik"`, `allowed_modes` |

The label travels with the data it shaped: `PermitResult.default_assumed` and `S05Build.default_assumed` (TH17), `S04Variants.default_assumed` (TH18) and
`DraftBatch.default_assumed` of an S16 draft (D-S16-4) hold the text `DEFAULT_ASSUMED <decision id> (UNVERIFIED)` (function `assumed_label`, read from the pick
object; the abstention reasons of TH13 carry the same text in `reason_origin`). The worked example prints it as `default_assumed` in its `permits`, `s04` and
`s16_evidence` blocks. The label is beside the data and changes no value of it (finding VER18-010). Once the caller passes an object with any pick other than the
default of its class, the text reads `CALLER_SET <decision id> (UNVERIFIED)` instead (finding VER27-006), as in `genoarch_routing_ext`.

Other behaviour that is a refusal, not a pick: a bare `XL` is refused (never read as XLR), ancestry declared from a lab report is refused, a universe other than
OMIM only or all three sources is refused, a genome build of T2T-CHM13 ends the case with the S03 `BUILD_UNSUPPORTED` abstention, and a missing frequency is
never read as rare.

## Integration shims

None. Every stage of the chain has a package in this repository and the adapters import it. Stage S06 and later are outside this package.

## What this package does not do

It does not run a stage, read a file or a network, or read a clock. It does not change a package, a specification or a shared file. It builds no mitochondrial
entry path into S04 (an owner decision, see the patch notes), no run order between S03, S16 and S20, no gene-symbol table, and no phenotype ranking for S05 (the
shipped Step 1 package returns none, so S05 runs genotype-led unless the caller supplies the missing facts). Drafts for S04 are proposals: a person's reviewer
reference, public citation and date turn one into an item, and S04's own screen decides whether it is accepted.

## Tests

`python -m pytest -q -p no:cacheprovider packages/genoarch_handoff_chain` from the repository root. The suite needs no network, browser, GPU or environment variable;
the tests refuse outgoing connections. Fixtures in `tests/fixtures` carry the synthetic notice.
