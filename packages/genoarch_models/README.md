# genoarch-models

The model and service adapter layer of Genoarch (research use only). It is a pure, offline library: capability descriptors for the models and hosted
services the platform may use, an operator and licence gate, key-handling interfaces, and adapter contracts. **It never makes a live call.**

Version 0.1.0 (draft). Python 3.10 or newer. Dependencies: `pydantic` and the sibling package `genoarch-schema` (canonical JSON and hashing). Tests also
use `pytest` and `hypothesis`.

## What is in it

| Piece | Module | What it does |
|---|---|---|
| Capability registry | `genoarch_models.registry`, `data/models.json` | 34 entries, one per model or service, each with access route, authentication kind, quota text as the source states it, licence name and class, may-a-hosted-platform-call-it (yes, no, conditional, UNVERIFIED) with a reason, output restrictions, gating, platform steps, evidence (file and row) and the date read |
| Gate | `genoarch_models.gate` | `can_call(model_id, operator_profile, end_user_context)` returns allow, conditional, needs_human or deny with a reason code and typed `resolves_with` actions. The verdict is the most restrictive outcome of all rules, so tightening the operator profile can never turn a deny into an allow |
| Key handling | `genoarch_models.credentials` | `CredentialSource` protocol with a session-only user key, a platform-held key and none. A key is never stored in an envelope, logged, printed, pickled, copied or serialised |
| Transport | `genoarch_models.transport` | `GuardedTransport` (default) refuses unless `GENOARCH_ALLOW_NETWORK=1` and even then has nothing to forward to; `ReplayTransport` serves SYNTHETIC fixtures from memory |
| Envelopes | `genoarch_models.envelope` | Typed request and response envelopes carrying the model revision (never `main`), licence class, retrieval date and a provenance stamp; three abstentions: `ABSTAINED_MODEL_UNAVAILABLE`, `BLOCKED_BY_LICENCE`, `NEEDS_USER_KEY` |
| Adapters | `genoarch_models.adapters` | Abstract `ModelAdapter` (`describe`, `validate_input`, `prepare_request`, `parse_response`) and thin offline adapters for CellGemma, AlphaGenome 2, MedGemma 2, AlphaMissense lookups and the AlphaFold Server hand-off |
| Estimator | `genoarch_models.estimator`, `data/compute_costs.json` | Compute class and cost bands per run from the HF01 routing table and the A6 price table; every number carries its source row; an unknown price stays unknown |
| Matrix | `genoarch_models.matrix`, `data/matrix_corrections.json` | `python -m genoarch_models matrix` writes the model matrix (Markdown and JSON), byte-stable, with the corrections to the owner's original matrix shown beside each changed cell |

## Run it

From the repository root, without installing anything:

```
PYTHONPATH=packages/genoarch_models:packages/genoarch_schema python -m genoarch_models validate
PYTHONPATH=packages/genoarch_models:packages/genoarch_schema python -m genoarch_models matrix --out docs/impl/MODEL01
```

Or install both packages (`pip install -e packages/genoarch_schema -e packages/genoarch_models`) and drop the `PYTHONPATH`.

Command line: `matrix [--out DIR] [--check]`, `list`, `validate`, `gate MODEL_ID [options]`, `estimate job|step|zerogpu`, `demo`, `--version`.

### A runnable example

```python
# README example
from genoarch_models import SYNTHETIC_REVISION, EndUserContext, OperatorKind, OperatorProfile, OrgType, ReplayTransport, can_call, get_adapter, load_fixture

operator = OperatorProfile(kind=OperatorKind.NON_COMMERCIAL_ORG)
context = EndUserContext(patient_derived_input=False, eea_ch_uk=False)

# 1. Ask the gate.
decision = can_call("cellgemma_e4b", operator, context)
print(decision.verdict.value, decision.reason_code.value)

# 2. Run an adapter over a SYNTHETIC replay: no network, no model, no key.
inputs = load_fixture("example_inputs.synthetic.json")["inputs"]
response = get_adapter("cellgemma").call(
    inputs["cellgemma"], operator=operator, context=context, retrieval_date="2026-12-23",
    transport=ReplayTransport.from_fixture("cellgemma.synthetic.json"), model_revision=SYNTHETIC_REVISION, synthetic=True,
)
print(response.status.value, response.result["up"])

# 3. A platform call to AlphaFold Server is refused: the way out is a hand-off, never a run.
blocked = can_call("alphafold_server", operator, EndUserContext(org_type_attested=OrgType.ACADEMIC))
print(blocked.verdict.value, [item.action.value for item in blocked.resolves_with])
```

It prints `allow ok`, `OK ['GENEA1', 'GENEC3']` and `deny ['use_hand_off']`. The tests run this block as it stands.

## The gate in short

The rules follow SL06 section 4.9 and the registry rows cited in each entry. Examples of what it enforces:

* AlphaFold Server has no API: a platform call is denied and the only action is `use_hand_off`; a result is never cached and never feeds docking or screening.
* The AlphaGenome 2 free API is for non-commercial organisations only, needs the end user's own session key and its output may not train a model.
* MedGemma 2 passes the HAI-DEF terms on to the end user, needs the owner's gate acceptance and the OD-039 decision, and bars medical-device framing.
* Antigravity may not be used as an inference proxy and accounts are not pooled.
* Terms that could not be read give `needs_human`, never `allow`.
* Every model carries the research-use-only scope guard: clinical framing is denied.

`conditional` means the end user can fix it (own key, attestation, passed-on terms); `needs_human` means a person must act; `deny` is barred.

## What this does not do

* It makes no live model call, and contains no network code, endpoint or URL.
* It creates no account and no key, signs in nowhere, and reads no key from the environment or from a file.
* It accepts no terms, consent screen or gate for anyone; owner-recorded facts (`gates_accepted`, `terms_reviewed`, `decisions`) are set by a person.
* It runs no inference, hosts no weights and bundles no real model output; every fixture is SYNTHETIC and named so.
* It produces no clinical output and no drug-design output; candidates it parses are flagged as needing validation and review.
* It does not decide anything the registry could not source: where a plan file did not give a fact, the entry says UNVERIFIED.
* It does not buy, price or schedule compute; the estimator reads a table and does arithmetic.
* The CellGemma input takes identifiers only (SCOPE02-002; S12 admits curated database identifiers, S13 refuses dose, patient or response wording): a ChEMBL
  identifier for a drug, a gene symbol for a gene knockdown or a cytokine. It has no structure string (SMILES), no concentration or other dose and no
  clinical-treatment kind, and an unknown key is refused. An identifier is checked for its shape only; nothing is looked up and no model is run.

## UNVERIFIED in this version

The wire formats of CellGemma, AlphaGenome 2, MedGemma 2 and AlphaFold Server (every request and response key is this package's own name, listed in
`unverified_keys` of each envelope); the CellGemma preamble; the AlphaGenome assembly names, coordinate base and condition format; the MedGemma prompt
format; the AlphaMissense column names and score range; the AlphaFold ion spelling and modification codes; the AlphaFold 30-job and 5,000-token limits
(secondary source); some Jobs flavor ids and prices; the per-model revision pins (the Hub commit hash is read at download time).

## Tests

```
cd packages/genoarch_models && python -m pytest
```

Each package of the repository needs its own `pytest` call (two packages with a `tests` package cannot share one session). The golden files in
`tests/golden/` are rewritten with `MODEL01_UPDATE_GOLDEN=1 python -m pytest`; review the diff before committing it. The test run refuses outgoing
connections unless `GENOARCH_ALLOW_NETWORK=1` is set, and no test needs it.
