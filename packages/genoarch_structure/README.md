# genoarch_structure

Step 10 of the platform (structure and binding site), offline logic on supplied evidence. Version 0.1.0. **Research use only; not clinical advice.**
A structural result here is a hypothesis about geometry. It is never evidence of binding, mechanism or diagnosis, and no step of this package designs,
synthesises or prescribes anything.

Spec: `S10 - Structure and binding site` (draft-spec-v0.1; the example folder `S10_examples` was copied into `tests/fixtures`, never edited).

## What it does

* Retrieval first: among the candidate structures it is given it picks an experimental entry (tier E1, then E2), then an AlphaFold DB model (M), then a
  user-supplied structure (U); a predicted model (P) is never made here. Every candidate not used leaves one line in `rejected` with its reason.
* Checks numbering: the query residue must equal the reference sequence and the residue the entry or model holds at the mapped position, else it stops.
* Structural confidence C1 for models: calibrated probability that the local backbone is right, with a split-conformal lower bound; the gate compares the
  bound with `1 - alpha`. Experimental entries report `experimental_observed` and no number.
* Site table: observed-ligand sites, UniProt-curated sites and detector pockets (consensus when two detectors share residues), ranked, with a calibrated
  site probability C2 for detector pockets. Native detector scores are never mixed into one number.
* Stops name their reason and the evidence that would resolve it; a stop never becomes a positive result and never reads as "no site".
* Licence class, taint (`no_docking_screening`, `no_healthcare_decisions`), class D never persisted, the consumer denial `licence_forbids`.
* Provenance record, pins (`genoarch_schema.PinRef`), events (`genoarch_prov.ProvenanceLog`), stage results (`genoarch_schema`).

## What it does not do

No structure prediction, no service call, no real coordinates (coordinate files must start with a `# SYNTHETIC` line or they are refused), no GPU work,
no network (tests refuse connections). No detector is run: pocket records are supplied. No calibration on real data was done, so every calibrator in
`examples/calibrators` is hand-built and SYNTHETIC, and a real run needs a real artefact (backlog tasks 6, 9, 14).

## Worked example

`examples/case01_answered_experimental.synthetic.json` holds an invented protein (P0SYN1, gene SYNG1) with an experimental entry that observes residue
212, one ligand contact set and two detector pockets. Every file in `examples/` begins with a SYNTHETIC header.

```python
from genoarch_structure import load_case, run_case
from genoarch_structure.harness import EXAMPLES_DIR

out = run_case(load_case(EXAMPLES_DIR / "case01_answered_experimental.synthetic.json")).output
print(out.gate.answered, out.structure.entry_id, out.structure.tier, out.structure.confidence.estimand)
for site in out.sites:
    print(site.rank, site.basis, site.residues, site.contains_query, site.p_site, site.p_site_lower, site.ligands_seen)
print(out.provenance.licence_class, out.provenance.use_restrictions)
```

```text
True 0SYN:A E1 experimental_observed
1 observed_ligand [208, 210, 212, 245, 247, 301] [212] None None ['LIG-SYN']
2 detector_consensus [96, 99, 100, 133, 135] [] 0.41 0.3 []
A []
```

Site 1 is a ligand seen in the entry (no probability: it is an observation). Site 2 is a pocket two detectors agree on; its 0.41 and 0.3 come from the
SYNTHETIC site calibrator, and the detectors' own scores sit in `site.detectors`. The same run from the command line prints the golden file
(`examples/golden/case01_answered_experimental.golden.json`, output plus trace) byte for byte:

```text
python -m genoarch_structure run packages/genoarch_structure/examples/case01_answered_experimental.synthetic.json
python -m genoarch_structure selfcheck          # one PASS / FAIL / NOTRUN line per check, SUMMARY line, exit 1 on any FAIL
```

The seven cases: answered from an experimental entry; stopped on a low-confidence model (`low_structural_confidence`, p 0.12, bound 0.04, needs 0.90);
reference mismatch; no structure; structure found but no site above the threshold (`stopped_at: site`); a tainted upload (class D); the as-of filter.
`examples/build_examples.py` regenerates every example (a test compares the bytes); `examples/selfcheck.out.txt` is the kept self-check output.

## Public API

| Name | What it is |
| --- | --- |
| `S10Input`, `S10Output`, `Target`, `ResidueQuery`, `StructureRecord`, `Site`, `Gate`, `Provenance`, ... (`contract`) | The spec's models, field for field (task 1); `schemas()` gives the two JSON Schemas |
| `S10Evidence` and its parts (`evidence`) | Supplied evidence: reference sequence, candidates, mapping rows, contacts, curated features, pockets |
| `run_s10(inp, ev, registry=None, cfg=DEFAULT_CONFIG) -> S10Result` | The pipeline; `S10Result.output` is the spec output, `.trace` holds window sizes, per-residue numbers, ranking and notes |
| `select_structure(inp, ev, cfg) -> Selection` | Tier rules, ranking, rejections, as-of filter (tasks 3, 4, 13) |
| `compute_c1`, `Calibrator`, `CalibratorRegistry`, `fit_c1`, `fit_isotonic`, `conformal_lower`, `interpolate` | Calibration apply and fit recipe (tasks 6, 9) |
| `lddt_ca`, `window_positions`, `window_mean_plddt`, `build_pair`, `split_loose_strict` | Geometry and the pair builder (task 5) |
| `make_gate`, `structure_stop_message`, `site_stop_message`, `next_evidence` (`gate`) | Stop reasons, exact message templates, next-evidence kinds (task 10) |
| `taints_for`, `combine`, `may_persist`, `consumer_denial` (`licence`) | Licence class, taint, never-persist rule, the downstream denial (task 12) |
| `build_provenance`, `build_pins`, `record_events` | Provenance record, `PinRef` list, `ProvenanceLog` events |
| `to_stage_results(result, inp, pins)` | `structure_resolve` and `site_detect` as `StageResult` or `Denial` |
| `load_case`, `run_case`, `golden_text`, `selfcheck`, `format_rows`, `exit_code` (`harness`) | Case loader (refuses non-SYNTHETIC files), golden text, self-check (task 14, offline part) |
| `python -m genoarch_structure run / selfcheck / schemas` | Command line |

## Backlog status (spec section 10, tasks 1 to 16)

| Task | Status | Note |
| --- | --- | --- |
| 1 contract | PARTIAL | Models and both JSON Schemas built and tested against the spec's own fixtures and schemas; they live here, the move into `genoarch_schema` is a proposed diff (`docs/impl/IMP43/PATCH_NOTES.md`) |
| 2 retrieval client, cache, as-of filters | PARTIAL | As-of filters built; no client (no service call in scope) and no version-keyed cache |
| 3 residue checker | BUILT | Unobserved residues, reference residue, isoform offset, engineered changes, on a supplied mapping table |
| 4 tier rules, `ResidueContext` | BUILT | |
| 5 lDDT-Cα, pair builder | PARTIAL | lDDT-Cα, window, pair builder, loose/strict split on SYNTHETIC coordinates; no real AlphaFold DB against PDB pairs |
| 6 C1 calibrator, registry | PARTIAL | Apply, fit recipe, registry; never fitted on real data |
| 7 detector container | NOT BUILT | A container or Job is outside an offline package; pocket records are supplied |
| 8 observed-ligand sites, feature priors | PARTIAL | Built with a caller-supplied additive-ligand exclusion list (no default; the owner reviews it); UniProt priors only as curated features |
| 9 ranking, C2, LIGYSIS check | PARTIAL | Ranking and C2 application built; C2 fitting on real data and the LIGYSIS check are not (data licence UNVERIFIED) |
| 10 gate, messages, next evidence, order | BUILT | Exact templates; C2 only after C1 passes |
| 11 ESMFold fallback | NOT BUILT | Needs a GPU service and a pinned Space |
| 12 licence taint, class D, DENIED | BUILT | `consumer_denial` returns the `licence_forbids` denial; owner decision D8 still open |
| 13 as-of mode | PARTIAL | Date filter, flags, cutoff table built; no AlphaFold DB version resolver (per-version dates UNVERIFIED) |
| 14 harness, CI test | PARTIAL | Self-check on SYNTHETIC cases with a ligand-identity canary; the C1 and C2 targets and the 200-variant test are NOT RUN (need real data) |
| 15 HOTPocket, AF2BIND | NOT BUILT | Optional; licences UNVERIFIED |
| 16 co-fold cross-check | NOT BUILT | Optional; GPU; OpenFold3 weights text unread |

## Integration shims

| Shim | Stands in for | Where |
| --- | --- | --- |
| integration shim: retrieval layer | The retrieval client of task 2 (SIFTS, RCSB, AlphaFold DB, UniProt), which has no package: neutral models of what it would hand over | `evidence.py` |
| integration shim: S11 and S12 consumers | The downstream steps: `consumer_denial(use_restrictions, step)` uses step names chosen here (`docking`, `screening`, `s11_retrieval`, `s12_screening`, `healthcare_decision`) | `licence.py`, `config.py` |
| integration shim: stage names | `structure_resolve` and `site_detect` as the spec names the A10 stages; `resolves_with` actions reuse the next-evidence kinds as tokens (the closed action list was not read) | `stagebridge.py` |

Imported: `genoarch_schema` (stage results, abstentions, denials, pins), `genoarch_prov` (provenance log), `genoarch_resources` (licence letters). Not
imported, no use found in this scope: `genoarch_dag` (a stage registration is a proposed diff), `genoarch_connectors`, `genoarch_interop`,
`genoarch_phenotyping`, `genoarch_gov`, `genoarch_privacy`, `genoarch_qa`.

## Spec conflicts (the S10 spec is followed; the tie-break gap is listed under package picks)

| Where | Wording A | Wording B | Followed |
| --- | --- | --- | --- |
| `S10_examples/example_abstained.synthetic.json`, `confidence.flags` | `["low_plddt_band", "disordered_region"]` | Spec section 4 step 3 and section 7: `no_ligands_modelled` on every M and P tier | The text (flag added) |
| Spec section 2 (S10) against SF6 section 4.1, as built in `genoarch_schema` | S10: stops reuse `Abstention.reason`, including `licence_forbids` and `insufficient_credits` | SF6: both are denial codes, and `AbstentionReason` has neither | `to_stage_results` returns a `Denial` |
| Spec section 5 against the contract's `DetailCode` | `input_out_of_domain` is a gate reason | No `detail_code` exists for it | Reason only, `detail_code` null |
| Spec section 7 "Detector crash" | Site gate unresolved, never "no site" | No `detail_code` for it | `no_site_above_threshold` plus the provenance flag `detectors_not_run` |
| Spec section 2 `ConfidenceFlag` against section 4 step 2 | Resolution above 2.5 A makes an entry E2 | No flag names low resolution | The reason stays in `rejected` and the trace |

## UNVERIFIED and package picks

Not in the spec, chosen here, to be confirmed by the owner: tie-break inside a tier (supplied `source_rank`, then entry id; models: higher version, then
id); user structures rank last; whether "within 5 positions" is inclusive (inclusive here); multi-residue C1 is the weakest residue (min p and min
p_lower, no multiplicity correction); a disordered window (window-mean pLDDT under 50) always stops: the stop code is `low_structural_confidence`
with the flag `disordered_region` when a calibrated number exists (as in the spec's own abstained example), and `disordered_region` only when none does;
PAE is not used; the conformal bound is the textbook one-sided split-conformal bound with
k = ceil((n+1)(1-alpha)), vacuous (0) when k exceeds n; p and p_lower are rounded to six decimals; band edges and size bins are data in the calibrator
artefact; the licence class of an output is the most restrictive class of the sources used (SF5 section 4.2 not read); the lDDT-Cα parameters (15 A
radius, thresholds 0.5, 1, 2, 4 A, missing residues count as not kept) are from memory; "local lDDT" is read as per-residue lDDT; the real shapes of the
SIFTS, RCSB, AlphaFold DB, P2Rank and fpocket outputs were not read; predictor cutoffs for Boltz-2, Chai-1 and ESMFold are not on record and OpenFold3
has no day; the resource ids in pins are slugs of this package. The spec gives exact message text only for the structure stop (`low_structural_confidence`,
`disordered_region`) and the site stop (`no_site_above_threshold`); the wording of the other stops (`no_structure`, `coverage_gap_unpredictable`,
`variant_residue_mismatch`, `input_out_of_domain`, `use_restricted_input`) is this package's, and so is the stand-in wording lint (`lint.py`), which is
not the production scope guard. One sentence of the structure stop is also package wording: when the conservative bound already meets the error budget
and only the pLDDT floor stops the run (for example alpha 0.99), the clause "and your error budget needs at least 0.01" is replaced by "which meets your
error budget (at least 0.01), but the window-mean pLDDT is under the floor of 50 that this step applies at any error budget" (VER16-24; the floor value is
the configured one). The stop code and every other word of the message stay as the spec has them.
The word calibrated in the two spec stop messages is printed only when a calibration id is named (the argument `calibration_id` of `structure_stop_message`,
`site_stop_message` and `make_gate`), otherwise the message says uncalibrated (SCOPE03-003; the owner rows FIX11A-O03 and FIX11A-O04 decide the words, and this README decides none).

## Decisions for the owner

D8 (accept user-supplied AlphaFold Server or AF3 outputs at all?) and D9 (admit non-human targets and user sequences?): until decided, user uploads are
class D and tainted, and anything non-human or with its own sequence stops as `input_out_of_domain`. Also: the additive-ligand exclusion list (task 8);
the C1 and C2 calibration data and the tolerance targets; the tie-break and multi-residue rules above.

## Tests and lint

From the clone root, with a Python that has pydantic (and optionally hypothesis, jsonschema):
`python -m pytest -q -p no:cacheprovider packages/genoarch_structure`. The sibling packages are put on the path by `conftest.py`. The command line needs the four package directories on `PYTHONPATH` unless the packages are installed (from the repository root:
`PYTHONPATH=packages/genoarch_structure:packages/genoarch_schema:packages/genoarch_prov:packages/genoarch_resources python -m genoarch_structure selfcheck`,
which was run and prints `SUMMARY pass=53 fail=0`). Python 3.10-compatible
syntax; ruff line length 160, rules E, F, W, I. No test needs the network.
