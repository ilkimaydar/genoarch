# genoarch_translation_ext

Research use only. This package builds documents and routes for a person to read. It recommends no treatment, gives no dose and does not say who is eligible.

It extends the Step 15 translation package (S15) with the SB13 sub-steps 15h to 15m, and with 15n because it is small and works offline:

| Step | Block key | What it makes |
|---|---|---|
| 15h | `s15h` | Individualised-therapy pathway map: six US pathways in a fixed order, the documents each one needs, and which asks a source cites. |
| 15i | `s15i` | Plausible-mechanism gap map: five evidence elements, each cited, open or not assessable, with the action that would resolve it. |
| 15j | `s15j` | Trial-record normalisation: public registry records matched to the case by gene token, with flags and a match confidence. |
| 15k | `s15k` | Prior-trial outcome and stop-reason mining: terminated, withdrawn or suspended records, with a stop class from a lexicon. |
| 15l | `s15l` | Dossier claim-traceability audit: every claim has a reference that exists, is dated before the as-of date and carries the stated number. |
| 15m | export | Tabular export: six TSV tables with a data dictionary, a JSON file, an annotated sites-only VCF and an optional Parquet file. |
| 15n | `s15n` | Aggregate registry-extract intake: counts only; a file with row-level data or a small cell is refused whole. |

Everything is offline, deterministic and synthetic. No function reads a clock, an environment variable, a file you did not name, or the network.

## Run it

No install and no network. From the repository root, with Python 3.10 or later and pydantic 2:

```
python -m pytest -q -p no:cacheprovider packages/genoarch_translation_ext
```

The tests put the sibling packages on the path (`conftest.py`). To run the worked example by hand, give the same paths yourself:

```
export PYTHONPATH=packages/genoarch_translation_ext:packages/genoarch_interop:packages/genoarch_prov:packages/genoarch_schema
python -m genoarch_translation_ext.worked_example               # prints the table below
python -m genoarch_translation_ext.worked_example --out example_out  # also writes the blocks and the level-1 TSV export
```

## Worked example

Input: `examples/worked_example_input.synthetic.json` (first line says "SYNTHETIC, not a real person") with the files beside it: a draft document register, a dated regulatory table, synthetic registry records that carry planted values that must never reach an output, a claims file, a good and a bad extract, an extract schema and a user VCF with planted identifiers.

Printed result (byte-stable; the golden file is `tests/golden/worked_example.stdout.txt`):

```
genoarch_translation_ext worked example (SYNTHETIC, not a real person; research use only)
case SYNTH-S15-001  as-of 2026-12-23  profile internal

block  status     abstentions unverified  rows  lint  digest
s15h   SUCCEEDED            4          6     6     0  06ae59560486
s15i   SUCCEEDED            0          3     5     0  5cbc6b1d0c7c
s15j   SUCCEEDED            0          3     8     0  c59b9638a899
s15k   SUCCEEDED            0          2     5     0  c40aa3fbb494
s15l   SUCCEEDED            0          1    13     0  8faaa64bfdb2
s15n   SUCCEEDED            0          3     6     0  9ea59c7deb26

level-1 TSV export: 6 files, content digest 3dcda5522c31
  cohort_rows.tsv        bbd91ddeb104
  element_rows.tsv       0f74b7747b9e
  evidence_rows.tsv      1fad582acbb8
  pathway_rows.tsv       6779dda6f30f
  quoted_rows.tsv        e2fbf5ef1ae7
  trial_rows.tsv         c797d43559ae

stop classes: 12=business, 13=enrollment, 14=efficacy+safety, 15=unknown, 19=business+enrollment
claim audit: 6 of 13 claims failed; export gate banner
```

How to read it:

* `s15h`: six pathways, six unsigned documents (the register is a draft), and four `NO_DOCUMENT_CONTENT` abstentions because no reviewer has entered what those documents ask. A partner-share dossier would be refused (`S15-REFUSE-UNSIGNED`).
* `s15i`: five elements. Two are cited from upstream results; three stay open until a person enters a source with a pin.
* `s15j`: eight registry records matched to the gene token; one flagged generic, one flagged n-of-1. Investigators, contacts, sites, arms, eligibility and outcome text never enter the block (the planted values prove it).
* `s15k`: five stopped records with a stop class each. A record with no stated reason is `unknown`, classified by `none`.
* `s15l`: thirteen claims, six fail (one per reason code; NUMBER_MISMATCH twice). The gate is `banner` for an internal dossier and `blocked` for partner-share.
* `s15n`: six aggregate counts, each labelled `reported_by_source`. `examples/extract_bad.synthetic.csv` is refused whole (row-level data and a small cell).

## Public API

| Name | Use |
|---|---|
| `build_all(case, up, ...)` | Build every block in order (15i, 15h, 15j, 15k, 15l, 15n). |
| `build_15h`, `build_15i`, `build_15j`, `build_15k`, `build_15l` | One block each; every result is validated by its contract model and returned as a plain dict. |
| `intake_extract(text, schema, ...)` | 15n: a pure function of the file text and the agreed schema. |
| `export(case, blocks, request, ...)` | 15m: returns the files and the `s15m` block. `read_tsv` reads one back. |
| `gate_unsigned`, `gate_audit` | Partner-share gates; raise `Refused` with a one-event audit record (code, rule, pointer; never the text). |
| `TrialFetchCache` | One fetch per NCT id, back-off 2, 4, 8, 16 seconds over five tries. The fetcher and the sleeper are passed in; nothing here connects anywhere. |
| `classify_reason`, `Lexicons`, `DEFAULT_LEXICONS` | The stop-reason lexicon; a reviewer may pass a different one. |
| `make_claim_record`, `AuditEnv`, `Citation`, `epmc_to_citation`, `format_number` | Claim emitter and the audit's reference environment. |
| `lint_block`, `prose_findings`, `mentions_variant`, `outbound_guard`, `build_outbound` | The output lint and the outbound allow-list (local stand-ins, see shims). |
| `append_block_event`, `append_refusal` | Write block and refusal events to a `genoarch_prov` hash-chained log. |
| `dossier_slots` | Map `sub_blocks` to the five new optional dossier keys. |
| `S15hOutput` to `S15nOutput`, `ExportRequest`, `ClaimRecord`, `BLOCKS` | The contract models (strict, no extra fields: a dose, route, sequence or contact field cannot exist). |
| `evaluation` module | Precision, recall, agreement and planted-defect catch rate for the acceptance harnesses. |

## Composition

Imported, never copied: `genoarch_schema` (canonical JSON and hashing), `genoarch_prov` (hash-chained events) and `genoarch_interop` (variant gate and keys). The other platform packages are not imported: the runner step belongs to the S15 core, the live registry adapter is S15 task 8 (its field names are UNVERIFIED), and nothing here needs a resource table, governance gate, privacy filter, phenotype step or QA package.

## Integration shims

These stand in for parts that have no package yet. Each is marked in code and is replaced by an import later.

| Shim | Where | Stands in for |
|---|---|---|
| `CaseView`, `DiseaseView`, `GeneView`, `CandidateView` | `shims.py` | S15 core case input and as-of date |
| `S04Summary`, `S06Summary`, `S09Summary`, `S21Summary`, `PlanKeys`, `Upstream` | `shims.py` | Outputs of S04, S06, S09, S21 and the SB12 plan keys |
| `RegTable`, `RegRow`, `RegReview` | `shims.py` | S15 dated regulatory table and its snapshot |
| `DocRegister`, `DocEntry`, `AskEntry` | `shims.py` | Reviewer-owned document register (SB13-03) |
| `TrialSnapshot`, `SnapshotRecord` | `shims.py` | Registry snapshot from the S15 task 8 connector (allow-listed fields only) |
| `S15DossierSlots`, `dossier_slots` | `shims.py` | The five new optional `Dossier` keys |
| Output lint, outbound guard, `Refused` | `shared.py` | SB12 shared forbidden-content module and outbound allow-list |
| Fixed texts, abstention and refusal messages | `messages.py` | SB12 and S15 fixed-text registry (exact wording copied) |
| Closed vocabularies | `vocab.py` | SB12 vocabularies, widened by SB13 |

## What this does not do

* It does not recommend, rank or choose a treatment, trial or pathway, and it states no dose, route, sequence, eligibility or contact.
* It does not read the registry pages or the regulatory documents; a reviewer enters what a document asks, in their own words.
* The semantic check of a claim against its source is `not_performed`; the audit is structural.
* The 15j match and the 15k lexicon are rules, not measured. Gold sets and reader agreement are owner work; the harness runs on synthetic labels only.
* The minimum cell count of 5 in 15n is a pick; no published rule was read.

## UNVERIFIED

* ClinicalTrials.gov field names for the first-posted date (the wrapper returns none).
* Europe PMC retraction fields.
* The Parquet round trip (pyarrow was not installed where this was built).
* The reading level of the fixed texts with a lay reviewer (flag `UNVERIFIED:fixed_text:lay_review_pending`).
* Counsel's view on the small-cell threshold.

## Tests

`tests/` holds parity tests (blocks and exports equal the specification's own example output), contract and lint tests, one file per step, hypothesis property tests, a no-network test (a fresh interpreter compares its loaded modules before and after importing the library), a hygiene scan and a README test. The suite needs no network and no environment variable.
