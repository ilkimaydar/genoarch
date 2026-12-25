# genoarch_entry_ext

Leftovers of two R12 specifications, built under the specification's recommended defaults: SX1 (question entry, consent events, run policy, output guard, method cards) and SX2 (cohort runs, run seal and replay, local profile, usage rollup). Research use only. Every example is SYNTHETIC and says so. The package opens no network, reads no clock and no environment variable; every time is passed in.

It composes by import, never by copy: `genoarch_entry`, `genoarch_runpolicy`, `genoarch_replay`, `genoarch_report`, `genoarch_qa`, `genoarch_dag`, `genoarch_prov`, `genoarch_schema` (and, through them, `genoarch_resources` and `genoarch_interop`). None of them is edited. A change one of them needs is a proposed diff in `docs/impl/IMP76/PATCH_NOTES.md`.

## DEFAULT_ASSUMED

The owner has not decided any decision below. Each module builds the specification's recommended option, puts the choice in one named constant or settings value, prints the label `DEFAULT_ASSUMED <id>(<option>)` beside its output, and has a test in which another value changes the output. Decisions whose text was not read are marked UNVERIFIED in `genoarch_entry_ext/decisions.py`.

| decision | default built | module | task |
|---|---|---|---|
| TH25 (IFC04) | audit rows stay outside the provenance chain; one merged registry | `registry` | SX1-01 |
| SX1-D3 | one attestation click per run, human session (option b, per account, is a mode) | `attest` | SX1-02 |
| SX1-09, counsel | the 7-day window "including backups"; no legal reading | `purge` | SX1-09 |
| OD-142 | presets only (0.05, 0.10, 0.20, stage default), bound at S01 and S05 | `budget_adapters` | SX1-13 |
| SX1-D6 | settings-tried counter read from the audit chain (option b, run records, is a mode) | `header_fields` | SX1-15 |
| SX1-D7 | 3 `scope_guard.deny` in 24 h or 5 `lint.refuse` in 7 d (`Thresholds`) | `sl06_hook` | SX1-18 |
| SX1-D8 | an agent draft stays a draft; a human reads it before outside use | `corpus` | SX1-21 |
| OD-063 | a headline prints only beside its strict sibling; option letters not read | `validation_feed` | SX1-23 |
| SX2-D1 | run seal and advisory lookup (option b) | `seal_stamp`, `advisory_route` | SX2-06, SX2-08 |
| SX2-D4 | own free account, five replays a day, donation waits for an SL06 transfer kind | `reviewer` | SX2-11 |
| SX2-D5, OD-018 | bundle site-built from publisher files; gnomAD class C until read | `bundle_builder` | SX2-14 |

## Tasks of the pool (spec task ids)

BUILT: SX1-01, SX1-09, SX1-13, SX1-15, SX1-18, SX1-23, SX2-08, SX2-11. PARTIAL: SX1-02 (attestation only; the `cgr/1.1` shim stays in `genoarch_entry`), SX1-21 (draft corpus written and scored; the second author the decision asks for is a human), SX2-06 (stamp by import; the hash-coverage edit is a proposed diff), SX2-14 (builder over fixtures; fetches nothing). BUILT_IN_R12, dropped: SX1-04, SX1-07, SX1-10, SX1-17. NOT BUILT: SX1-24 (failure classes and limits are authored content that needs a second person; none invented), SX2-02, SX2-03, SX2-09 (each needs an F6 runner, F6-07 estimates, F5 pins or SL06 columns that have no package), SX2-13 (a container; OD-053 text not read), SX2-20 (needs the SL06 usage columns and OD-108).

## Public API

| module | names |
|---|---|
| `registry` | `unified_registry` (41 actions), `mapping_table`, `check_mapping_table`, `CONFLICTS`, `UnifiedAuditLog` |
| `attest` | `attest`, `run_attested_question`, `AttestationLedger`, `attestation_rows` |
| `purge` | `PurgeBook.sweep`, `ArtefactStore` (injected), `SweepReport` |
| `budget_adapters` | `StageAliases`, `rekey_context`, `aliased_gate`, `stage_budget` |
| `header_fields` | `policy_fields`, `count_settings`, `methods_block`, `s15_header` |
| `sl06_hook` | `sl06_decision`, `review_gate`, `Thresholds` |
| `corpus` | `load_corpus`, `score_second_author` |
| `validation_feed` | `Annotation`, `figure_rows_from_gate`, `leakage_summaries`, `card_inputs_from_qa` |
| `seal_stamp` | `seal_stamped`, `check_stamp`, `record_hash_covers_stamp`, `RunStartOnce` |
| `advisory_route` | `seal_lookup_route`, `publish_advisory` |
| `reviewer` | `ReviewerPass`, `Grant` |
| `bundle_builder` | `build_site_bundle`, `PublisherFile`, `verify_built` |
| `decisions` | `DECISIONS`, `label`, `labels`, `decision_table` |

## Worked example

From the repository root (the paths put the sibling packages on the import path; the test suite does the same in `conftest.py`):

```
P=packages; export PYTHONPATH=$P/genoarch_entry_ext:$P/genoarch_schema:$P/genoarch_dag:$P/genoarch_prov:$P/genoarch_gov:$P/genoarch_resources:$P/genoarch_connectors:$P/genoarch_privacy:$P/genoarch_interop:$P/genoarch_qa:$P/genoarch_dossier:$P/genoarch_entry:$P/genoarch_runpolicy:$P/genoarch_replay:$P/genoarch_report
python -m genoarch_entry_ext $P/genoarch_entry_ext/examples/ext_example_input.synthetic.json
```

The input (`examples/ext_example_input.synthetic.json`, header `synthetic_notice`) names one policy pair, three guard denials, one reviewer account, three stand-in bundle files and one advisory. The output is `examples/golden/ext_example_output.json`, byte-stable, and shows: 41 merged audit actions and the one class conflict; step S11 paused after three denials while S09 is allowed; the settings counter at 2 with a retry adding no row, and a forged counter caught by the stamp while the shipped record hash does not move; five replays started and the sixth refused by the quota, a stranger refused for want of a grant, the donation refused; the bundle's sources under both distributions; the seal lookup before and after an advisory; and the second-author corpus scores.

The corpus line is the one to read twice. A 40 + 20 + 40 sentence draft written by this builder gave held-out paraphrase recall 0.30 (6 of 20), positive recall 0.725 (29 of 40) and false refusals 0.05 (2 of 40, both on deliberately hard near-miss sentences), against the specification's criterion of 0.90 and 0.05 (SX1 section 8, F2B-2). It is one agent's draft, not the human second author SX1-D8 asks for, and the guard is documented as a backstop. It shows that the first author's 0.90 does not carry over, not what the true rate is.

## Tests

`python -m pytest -q -p no:cacheprovider packages/genoarch_entry_ext` (no network and no environment variable; pytest prints the run time, which depends on the machine load). Golden file test, a source scan for network, process, clock and environment use, a scan of every non-docstring string for care and diagnosis wording, and a scan for workspace paths are in `tests/test_example_and_hygiene.py`.

## What this does not do

It starts no container, opens no account, sends no message and moves no credit. It does not fetch or read a provider's terms (every licence reading stays UNVERIFIED). It authors no failure classes or limits for the method cards. It does not edit another package. It reaches no HTTP layer: the seal route is a function. Nothing here diagnoses, recommends a treatment or designs a compound.

## Integration shims and UNVERIFIED

Shims: the question record `cgr/1.1` and the audit writers live in `genoarch_entry` and `genoarch_runpolicy` (the merged registry here is the one mapping table until an SF2 audit package exists); the gate-row shape of `genoarch_report.cards.FigureRow` (IMP30) is fed from `genoarch_qa.GateRow` plus the caller's annotations. UNVERIFIED: the one alias pair of `budget_adapters` that a source states (`phenotype_rank` is S01), classes of the seven SX2 audit actions, the detail keys per SX2 action, the meaning of a reviewer "grant", the capability name `operator`, the status codes of the seal route, OD-063 option letters, OD-108 and OD-053 texts, every licence class other than the one OD-018 states.
