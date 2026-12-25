# genoarch_translation

> **RESEARCH USE ONLY — NOT FOR CLINICAL USE.** This package predicts, calibrates and recommends nothing. Every example in it is SYNTHETIC.

Step 15 of the platform: the translation package. It holds

* the **dossier assembler** (S15): one dated research document with ranked hypotheses and their gate state, evidence tables with provenance, a complete
  abstention ledger, an UNVERIFIED register, limits, and questions for partners;
* the **six data blocks of sub-steps 15b to 15g** (SB12): outcome-measure precedent, registries and natural history, programme criteria, patent families,
  funding opportunities, and a functional-validation plan card. Each block is data an expert can check against a source and a date;
* the **information-level regulatory map** and the **registry landscape**, as dated data;
* **deterministic rendering** to JSON and Markdown, and **twelve checks** that stop the export when one fails.

Not here: sub-steps 15h to 15m (another implementation task), live clients for any registry or API, and production adapters for Steps 1 to 14.

## Run the worked example

```bash
# from the repository root (nothing is installed, so the package folders go on the path by hand)
PYTHONPATH=packages/genoarch_translation:packages/genoarch_schema:packages/genoarch_prov \
    python -m genoarch_translation packages/genoarch_translation/examples/dossier_input.synthetic.json \
    --json dossier.json --markdown dossier.md
python -m pytest -q packages/genoarch_translation
```

`genoarch_schema`, `genoarch_prov` and `genoarch_resources` (the last one only in one test) are sibling packages. The command above names the first two
on `PYTHONPATH` because nothing is installed; for pytest, `conftest.py` puts all three on the path. The suite refuses sockets, needs no network, no
browser, no GPU and no environment variable. A test runs the command above as written and compares both files with the goldens.

### Walk-through

1. **Input.** `examples/dossier_input.synthetic.json` opens with the line `SYNTHETIC, not a real person`. It holds the fourteen stage result records
   (`S01` to `S14`, invented genes `GENE_A` to `GENE_C`), the pins (version, dates, digest, licence class), the shim sections for the case summary, evidence,
   targets, retrieval and matchmaking, a ClinicalTrials.gov-shaped snapshot, the dated regulatory table (14 rows), and the six blocks already built.
   The blocks are built from the other files in `examples/` by `build_s15b` to `build_s15g`; a test rebuilds them and compares.
2. **Ledger.** Each stage keeps its abstentions somewhere else (a list, a gate, a verdict, a state flag). A stage-blind scan and an adapter table of
   documented locations both run, and their pointer sets must be equal, or assembly stops with the `LEDGER` refusal. The example yields 18 entries.
3. **Sections.** Coverage matrix, hypotheses with the gate state (all three are `withheld`), the cascade with each stage's own guarantee (no end-to-end
   guarantee is claimed), the snapshot with the age of every pin, the trial landscape, the regulatory map, and 13 questions from fixed templates.
4. **Checks.** RUO, INPUT, LEDGER, UNVERIFIED, PROVENANCE, LABEL, FORBIDDEN, LICENCE, DIRECTION, ASOF, CONSENT, HYPOTHESES, then the source-and-date check of
   the six blocks. One failure raises `DossierRefused` with the exact message of S15 section 5; nothing is exported.
5. **Output.** `examples/golden/dossier.golden.json` and `dossier.golden.md` are the exact bytes the command above writes. The content digest leaves out
   `assembled_at` and the lint block, so reassembling the same input gives the same digest.

To see a refusal, change `retrieval[0].direction_match` in a copy of the input to `"opposed"`. The command exits with 2 and prints
`S15-REFUSE-DIRECTION: Dossier not assembled: the row at /retrieval/0 depends on a direction of effect that the target assessment does not support ...`.

## Public API

| Name | What it does |
| --- | --- |
| `assemble(DossierInput)`, `assemble_from_dict(dict)` | Assemble a `Dossier` or raise `DossierRefused` (`code`, `pointer`, `rule`, `message`, `refusals`) |
| `render_json(dossier)`, `render_markdown(dossier)` | Deterministic text: sorted keys, banner on every section, ledger first, questions last |
| `build_s15b` ... `build_s15g` | The six blocks from a `BlockCase` and a snapshot or table the runner step fetched |
| `issue_plan(block)`, `handoff_block(...)`, `route_person_question(text)` | 15g release gate, the hand-off brief, the router for a question about a named person |
| `Egress(transport=None).send(payload, dest)` | The outbound guard: ten closed keys, value shapes, no variant or sequence, a digest for each query |
| `schemas.dossier_schema()`, `input_schema()`, `block_schema(stage)` | JSON Schemas generated from the models; a test validates the golden output and the example input against them |
| `lint_tree(doc, scope=None, blocks=False)` | The wording and field-name lint (stand-in, see below) |
| `build_abstention_ledger(envelopes)`, `check_ledger(envelopes, ledger)` | The two-pass ledger and its equality check |
| `run_checks`, `check_sources_and_dates` | The twelve checks and the source-and-date check on a dossier document |
| `audit.log_refusal`, `audit.log_block`, `audit.log_dossier` | Write events to a `genoarch_prov.ProvenanceLog` (refusals as `stage_denied`, code, rule and pointer only) |

Modules: `vocab` (closed vocabularies), `texts` (every fixed text, copied by script from the specification files), `models` (the block contracts),
`inputs` (input shims), `builders`, `landscape`, `ledger`, `questions` and `questions_data`, `dossier` (intake and output models), `checks`, `assemble`,
`render`, `audit`, `schemas`, `egress`, `lint`, `keys`.

## Integration shims

Where a feeding or consuming stage has no package, a small local model stands in. Each one is named for the stage it replaces and is to be replaced by that
stage's package.

| Shim | Stands for | File |
| --- | --- | --- |
| `StageEnvelope` (payload kept opaque) | The result record of Steps 1 to 14; production adapters are S15 task 2 | `dossier.py` |
| `CaseSummary`, `EvidenceRow`, `Target`, `RetrievalRow`, `MatchOption` | What Steps 1 to 4, 6, 9, 11 and the matchmaking step hand over | `dossier.py` |
| `ConsentAttestation` (level, live) | The Step 8 attestation | `dossier.py` |
| `S09Shim`, `S21Shim` | Step 9 target assessment and Step 21 indication landscape, as the blocks read them | `inputs.py` |
| `CtgovSnapshot`, `RegistrySources`, `PatentResponse`, `GrantsResponse`, `AllianceModels`, `AssayTable` | What the fetching steps return, already pinned (shapes are those of the synthetic example files; real field names are UNVERIFIED) | `inputs.py` |
| `Egress` with an injected callable | The `genoarch_gov` egress guard and the `genoarch_connectors` transport; this package imports neither | `egress.py` |
| `lint.py` | The shared wording lint of the safeguards step (V04 SG-1), which does not exist yet | `lint.py` |
| `audit.py` mapping of a refusal to `stage_denied` | The provenance vocabulary has no kind for a refused dossier; the integration step decides | `audit.py` |

Not modelled: the screening section (Steps 12 and 13) and the safety sections (Step 14). Their abstentions and flags still enter the ledger.

## Decisions that are my pick, and limits

* **Staleness.** A regulatory reading older than 90 days is `stale`; a funding forecast older than 365 days is `stale_forecast`. Both are my picks (SB12 marks them so).
* **`ledger:S15`** as a provenance value means "derived by the assembler itself" and is accepted only for `derived` counts.
* **Links** in 15b are `example.invalid` placeholders or absent; the real page addresses in the specification's reference code were not opened (UNVERIFIED).
* **Lint** is a stand-in with normalisation, a negator window of three tokens and reviewed-text exemptions. On the specification's seeded corpora it separates
  perfectly (in-sample, written by the rules' author). On the 20 held-out positives it misses 2 (`Leave overnight at room temperature.` and
  `Mix 3 parts buffer to 1 part sample.`); the rules were not tuned on them. A second-author corpus and counsel review (D-S15-4) are still open.
* **Hash fields named `item_key`, `group_key` and `registry_key`** follow the specification's names (SL08) although they hold digests. The repository secret
  emulator reports no finding; renaming them is an owner decision.
* **No clock.** `assembled_at` and the run date come from the input; nothing reads the machine's time, a random source or the network.
* **15e** stays ABSTAINED in release 1 (`S15E-SOURCE_NOT_ENABLED`): no patent source has had its terms read.
* **A refusal is never repaired.** The assembler does not drop a row to make a check pass.
