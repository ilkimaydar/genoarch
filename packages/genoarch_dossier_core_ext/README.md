# genoarch_dossier_core_ext

Research use only. Leftover tasks of Step 15 (translation package) that the first build wave left out because the specification flags them OWNER or
LICENCE: S15 tasks 2, 4, 8, 10, 12, 13 and 14 (specification: `S15 - Translation package.md`). The package prepares material for people who work on a case
and stops at the decision point: it submits, registers and contacts no one, calls no service, and gives no statement about care, drug amounts or who
qualifies for a study.

Every output built under a default that the plan files state carries the label `DEFAULT_ASSUMED` with the decision id; the choices sit in one frozen
object (`assumptions.Assumptions`), and a test per choice shows that another value changes the output. A source whose terms were not read
(ClinicalTrials.gov, the orphan registers, Orphadata) is read from a labelled fixture only and stays `UNVERIFIED`. Every example file starts with
`SYNTHETIC, not a real person`.

## Tasks

| Task | What | Flag | Status | Module |
| --- | --- | --- | --- | --- |
| 2 | Adapters for the 14 stage records, the skip rule of Step 12, the compound block of Step 14 | OWNER (stage-spec conflicts) | PARTIAL: 9 stages against real golden outputs, S01, S05 and S08 against small synthetic records, S12 and S13 as stubs; settling the rule with the S11 owners is an owner action | `adapters` |
| 4 | UNVERIFIED flag grammar, machine-readable register, adoption table | OWNER D-S15-1 | PARTIAL: grammar, scanner, register and table built; the amendment of A10 and the edits of the stage specs are an owner action | `flags` |
| 8 | ClinicalTrials.gov client: query, paging, snapshot, first-posted filter | LICENCE | PARTIAL: replay-only against synthetic pages; the official documentation and terms are unread | `ctgov` |
| 10 | Orphan lookups with jurisdiction and date stamps | LICENCE | PARTIAL: fixture reader; neither register is queried | `orphan` |
| 12 | Expert-centre options from Orphadata, matchmaking panel from S08 artefacts | LICENCE | PARTIAL: synthetic file shape; real product field names unread; the panel is built | `options` |
| 13 | Question generator: review state and label for the 14 templates | OWNER D-S15-3 | PARTIAL: no template is signed; a signed row can come only from a person | `review` |
| 14 | Redaction profiles, class C and D handling, S08 attestation reuse | OWNER A10-D1, A10-D4 | BUILT under the defaults | `redaction` |

## Worked example

Input: `examples/core_ext_case.synthetic.json` (SYNTHETIC: invented stage records, pages, register rows, attestation and review row). From the repository root:

```
PYTHONPATH=packages/genoarch_dossier_core_ext:packages/genoarch_translation:packages/genoarch_schema:packages/genoarch_prov:packages/genoarch_resources:packages/genoarch_connectors:packages/genoarch_routing:packages/genoarch_gov:packages/genoarch_interop \
  python3 -m genoarch_dossier_core_ext run packages/genoarch_dossier_core_ext/examples/core_ext_case.synthetic.json
```

The output equals `examples/golden/core_ext_case.summary.golden.json` byte for byte (sorted keys, two-space indent, final newline). Part A runs the adapters
over nine golden outputs of the stage packages and three invented records, then shows the move log, the ledger check, the pin conversion and the
UNVERIFIED register. Part B replays three ClinicalTrials.gov-shaped pages (paced, one record dropped because it was first posted after the as-of date,
contacts, sites and eligibility text left out), reads two orphan fixtures (class D: identifier, link and digest only), reads one expert-centre file,
builds the matchmaking panel (nothing is sent), assembles three dossiers (internal, partner share without an attestation, partner share with a live
level 2 attestation) and labels the 12 questions as unreviewed or reviewed but unsigned. `python3 -m genoarch_dossier_core_ext assumptions` prints the
table below.

## Public API

| Module | Names | Purpose |
| --- | --- | --- |
| `assumptions` | `Assumptions`, `DEFAULTS`, `CHOICES`, `table`, `LABEL` | The owner choices, their decision ids, the label block |
| `adapters` | `adapt_stage`, `adapt_run`, `settle_plan`, `build_pin_table`, `to_dossier_pins`, `uncovered_pointers`, `s09_target_row`, `s11_compound_subject`, `s14_flag_row` | Stage record to envelope; plan; pins |
| `flags` | `format_flag`, `parse_flag`, `collect`, `build_register`, `adoption_table`, `spec_adoption` | `UNVERIFIED:<scope>:<reason>` |
| `ctgov` | `fetch_snapshot`, `apply_first_posted_filter`, `PageReplay`, `RefusingTransport`, `CtgovStudiesAdapter` | Registry snapshot behind an injected transport |
| `orphan` | `read_orphan_fixture`, `combine`, `OrphanLookup`, `OrphanRow` | Orphan section from a fixture |
| `options` | `read_expert_centres`, `centres_for`, `matchmaking_panel` | Expert centres; options panel |
| `review` | `load_reviews`, `template_inventory`, `check_templates`, `generate_questions`, `label_questions` | Review state of the 14 templates |
| `redaction` | `redact_input`, `share_attestation_from_s08`, `has_variant_text`, `RedactionResult` | Profiles; class C and D rows |
| `example` | `run_example`, `to_text` | The worked example |

## Choices labelled DEFAULT_ASSUMED

| Key | Decision id | Default | Other values |
| --- | --- | --- | --- |
| `s12_skip_rule` | S15-T2 (no id in the specification; interface themes TH15, TH28, TH30) | `never_skip_s15` | `spec_s12_skips_s13_to_s15` |
| `stub_status` | S15-T2 | `SKIPPED` | `ABSTAINED` |
| `no_modality_fit_status` | S15-T2 | `SUCCEEDED` | `ABSTAINED` |
| `flag_grammar` | D-S15-1 | `scope_reason` | `prose_only` |
| `question_review` | D-S15-3 | `label_unreviewed` | `refuse_partner_share_unreviewed` |
| `class_c` | A10-D1 | `taint_and_statement` | `gate_out` |
| `class_d` | A10-D4 | `id_link_digest_only` | `drop_rows` |
| `ctgov_licence_class` | S15-T8 (LICENCE; register row L02A-45) | `B` | `A`, `C`, `D` |
| `ctgov_min_interval_s` | S15-T8 | `0.5` | `0.0`, `1.0`, `2.0` |
| `ctgov_max_requests` | S15-T8 | `4` | `1`, `2`, `3` |
| `ctgov_page_size` | S15-T8 | `50` | `10`, `25`, `100` |
| `orphan_licence_class` | S15-T10 (LICENCE; no register row found) | `D` | `A`, `B`, `C` |
| `orphadata_licence_class` | S15-T12 (LICENCE; register rows L02A-05 and L02A-06) | `B` | `A`, `C`, `D` |

Change one with `dataclasses.replace(DEFAULTS, class_d="drop_rows")` and pass it as `assumptions=`; the output then carries `OWNER_VALUE` instead of the label.

## Integration shims

* `S12` and `S13` have no package on the branch: `adapters.stub_envelope` stands for them (status by the choice `stub_status`). Integration shim.
* `S01`, `S05` and `S08` enter the example as small synthetic records in the overlay file. Integration shim, example only.
* The package imports `genoarch_translation` (dossier core, lint, keys, egress guard), `genoarch_connectors` (adapter base, transport types) and
  `genoarch_routing` (attestation liveness); it copies none of their code.

## What this does not do

* No network call, no clock read, no download, no account, no model run. The default transport refuses; a live read needs a person who has read the
  terms, the environment switch `GENOARCH_ALLOW_NETWORK=1` and an injected transport.
* No output states a care decision, a drug amount, a ranking of options, who qualifies for a study, or that a missing row means nothing exists.
* No question template is signed; no regulatory row is signed; nothing is submitted to a registry, a matchmaking node or a regulator.
* No real field name of ClinicalTrials.gov, the orphan registers or Orphadata is claimed: fixture shapes are synthetic and `UNVERIFIED`.

## Tests

From the repository root, one process at a time: `python3 -m pytest -q -p no:cacheprovider packages/genoarch_dossier_core_ext`. The scope guard
(`tests/test_scope_guard.py`) scans every string constant of the library, the golden output and every line of this file for forbidden wording; `tests/test_no_network.py`
proves the no-network rule in a fresh interpreter.
