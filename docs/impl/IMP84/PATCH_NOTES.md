# IMP84 patch notes: proposed diffs only

Status: draft, created 2026-12-25. Research use only. Nothing in this file is applied. Each diff was written from files read in this session, and where a
proposal was run on a scratch copy outside the repository, the note says so. The two EDIT_ELSEWHERE rows of the wave pool (S4-01 and SB4-01) and the
other-package halves of two findings (VER21-021 and VER21-024) are here, as the brief asks; no file of another package was edited.

## 1. S4-01 "Pydantic models, JSON Schemas, synthetic fixtures" (8 h): the JSON Schema files

The pool marks this row "the change lies in another package" and does not name the package; UNVERIFIED where the integration agent wants the files to land.
The models are in `genoarch_evidence`, so the proposal below is written against that folder.

State: `genoarch_evidence` holds the models (`genoarch_evidence.models.S04Input`, `EvidenceItem`) and the synthetic fixtures (`examples/`), and no schema file.
There is no output model (the output is a plain dictionary), so only the input and the item can be exported. Probes on a scratch copy (3.12, no network):
`S04Input.model_json_schema()` serialises byte-identically twice with `sort_keys=True` (12186 characters), and all nine shipped synthetic inputs
(`examples/example_input.synthetic.json` and the eight `examples/cases/*.synthetic.json`, their `_`-keys removed) validate against it with `jsonschema` 4.26.0,
which is installed in the shared 3.12 environment.

Proposed new files in `packages/genoarch_evidence/`:

```python
# examples/make_schemas.py (standard library and the package only; run from the package folder, like make_cases.py)
import json
from pathlib import Path
from typing import Any

from genoarch_evidence.models import EvidenceItem, S04Input

SCHEMAS: dict[str, Any] = {"s04_input.schema.json": S04Input, "evidence_item.schema.json": EvidenceItem}


def render(model: Any) -> str:
    return json.dumps(model.model_json_schema(), indent=2, sort_keys=True, ensure_ascii=False) + "\n"


if __name__ == "__main__":
    folder = Path(__file__).resolve().parent.parent / "schemas"
    folder.mkdir(exist_ok=True)
    for name, model in SCHEMAS.items():
        (folder / name).write_text(render(model), encoding="utf-8")
```

```python
# tests/test_schemas.py
from __future__ import annotations

import json

import pytest
from genoarch_evidence.models import EvidenceItem, S04Input

from ._helpers import EXAMPLES, PACKAGE_DIR, load_example

SCHEMAS = {"s04_input.schema.json": S04Input, "evidence_item.schema.json": EvidenceItem}


def _render(model) -> str:
    return json.dumps(model.model_json_schema(), indent=2, sort_keys=True, ensure_ascii=False) + "\n"


@pytest.mark.parametrize("name", sorted(SCHEMAS))
def test_the_schema_file_equals_the_model(name):
    assert (PACKAGE_DIR / "schemas" / name).read_text(encoding="utf-8") == _render(SCHEMAS[name])


@pytest.mark.parametrize("case", sorted(p.name for p in (EXAMPLES / "cases").glob("*.synthetic.json")))
def test_every_shipped_case_validates_against_the_input_schema(case):
    jsonschema = pytest.importorskip("jsonschema")
    schema = json.loads((PACKAGE_DIR / "schemas" / "s04_input.schema.json").read_text(encoding="utf-8"))
    jsonschema.validate(load_example(f"cases/{case}"), schema)
```

Open points: the duplicated recipe in the script and the test is deliberate (the test then does not import the script); a schema of the output needs an output
model first, which is a design step and is not proposed here; the schema file of the item is not tested against a fixture.

## 2. SB4-01 "Shared types, closed enums, validators; edits to S04 gene_context and user_evidence" (12 h): the S04 side

State: SB4 asks S04 to accept, in `gene_context`, the fields that sub-step 4e supplies, and, in `user_evidence`, `points`, `origin` and `item_id`. The code of
`genoarch_evidence` already accepts `pp3_cap`, `pvs1_allowed`, `points`, `origin` and `item_id` (`models.py` class `GeneContext`; `entered.py` optional keys).
Probes on the shipped models (3.12): a gene entry that carries `mechanism_set` is refused (extra field is forbidden), and a gene entry whose `moi` is a list is
refused. The 4e output of `genoarch_curation` (`mechanism.py`) has `moi` as a list and `primary_moi` as one word. A search over the python files of all
packages found `primary_moi` only in that module and its test, so no package maps the 4e output onto the S04 `gene_context` entry.

Proposed diff of `packages/genoarch_evidence/genoarch_evidence/models.py` (not applied; no test or golden file of that package reads `mechanism_set`):

```diff
 class GeneContext(Base):
-    """`gene_context[gene]` (S04 section 2: moi, mechanism). `pvs1_allowed` and `pp3_cap` are the two fields S04's sub-step 4e adds (SB4 section 2); they
-    are accepted here as the extension point and the producer is not built."""
+    """`gene_context[gene]` (S04 section 2: moi, mechanism). `mechanism_set`, `pvs1_allowed` and `pp3_cap` are the fields S04's sub-step 4e adds (SB4
+    section 2); `mechanism_set` is informational here (the engine reads `mechanism`, `pvs1_allowed` and `pp3_cap`)."""

     moi: Optional[str] = None
     mechanism: Literal["LoF", "GoF", "DN", "unknown"] = "unknown"
+    mechanism_set: Optional[tuple[Literal["LoF", "GoF", "DN"], ...]] = None
     pvs1_allowed: Optional[bool] = None
```

(The removed docstring lines are the docstring as it stands in `models.py`, read in this session. The word list of the new field is the 4e list `MECHANISMS` of
`genoarch_curation/vocab.py`: LoF, GoF, DN. The 4e result puts `unknown` only in the single `mechanism` word, which the existing field already allows.)

Proposed test (new, `tests/test_ver12_review.py` or a new file): a gene entry built from a 4e result as `{"moi": result["primary_moi"], "mechanism":
result["mechanism"], "mechanism_set": result["mechanism_set"], "pvs1_allowed": result["pvs1_allowed"], "pp3_cap": result["pp3_cap"]}` is accepted (these keys are
the ones `mechanism.py` returns at its lines 140 to 145), and an unknown word in `mechanism_set` is refused. The `moi` word is not changed: S04 keeps one word,
and the adapter that passes `primary_moi` belongs to the integration step and is not proposed here. Not run: the test and the diff were not applied to a copy.

Proposed edit of the S04 specification (plan folder, not a package file): in section 2 the `gene_context` entry gains `mechanism_set?`, `pp3_cap?`, `pvs1_allowed?`,
and the `user_evidence` line gains `points?, origin, item_id`. Spec edits are for the plan agents and the owner.

## 3. VER21-021, second half: the snippet of the README of `genoarch_mito_validity_ext` (IMP63)

State: the snippet under "Run" imports the package with no path setup, so run from a bare environment it fails on the first sibling import. Probe on a scratch run
from the repository root (3.12, `env -i`, only the PYTHONPATH below): the snippet runs and prints a `HOLD` line, the list of mitochondrial name forms and `none`.
The path is the package and eleven siblings: schema, prov, interop, resources, connectors, mito_validity, svcnv, evidence, target, curation and reconcile.

Proposed diff of `packages/genoarch_mito_validity_ext/README.md` (insert between the "Run" paragraph and the code fence):

```diff
 `python3 packages/genoarch_mito_validity_ext/examples/build_example.py` (a test checks that the committed files equal its output).

+The snippet below needs the sibling packages on the path (the tests need none of this: their `conftest.py` sets it). From the repository root, save it as
+`snippet.py` and run it with:
+
+    PYTHONPATH=packages/genoarch_mito_validity_ext:packages/genoarch_schema:packages/genoarch_prov:packages/genoarch_interop:packages/genoarch_resources:packages/genoarch_connectors:packages/genoarch_mito_validity:packages/genoarch_svcnv:packages/genoarch_evidence:packages/genoarch_target:packages/genoarch_curation:packages/genoarch_reconcile \
+        python3 snippet.py
+
 ```python
 import genoarch_mito_validity_ext as ext
```

A test in the style of `test_ver21_021_the_readme_command_runs_as_written_from_the_repository_root_and_prints_the_golden_text` of
`genoarch_evidence_ext/tests/test_imp84_steward.py` (read the PYTHONPATH line from the README, run the snippet in a child process with that path only, check the
three printed lines) would keep it true.

## 4. VER21-024, second half: the network-refusal self-test of `genoarch_reconcile_ext` (IMP64)

State: `tests/test_walkthrough_cli.py::test_the_conftest_refuses_connections` uses `pytest.raises(OSError)`, which a real failed connection also raises, and it
fails when `GENOARCH_ALLOW_NETWORK=1` is set. The conftest of that package raises a plain `OSError` with a fixed sentence (`conftest.py` line 47). The same
strengthening as in `genoarch_evidence_ext` (the commit of VER21-024; mutant check there: with the refusal class and message changed, the old test stayed green
and the new one failed):

The test as it stands (lines 207 to 211 of that file):

```python
def test_the_conftest_refuses_connections():
    import socket

    with pytest.raises(OSError):
        socket.create_connection(("192.0.2.1", 9), timeout=0.1)
```

The test as proposed to replace it (the whole block above is replaced by this one):

```python
@pytest.mark.skipif(os.environ.get("GENOARCH_ALLOW_NETWORK") == "1", reason="GENOARCH_ALLOW_NETWORK=1 lifts the refusal of the conftest on purpose")
def test_the_conftest_refuses_connections():
    import socket

    with pytest.raises(OSError) as caught:
        socket.create_connection(("192.0.2.1", 9), timeout=0.1)
    assert type(caught.value) is OSError
    assert str(caught.value) == "the genoarch_reconcile_ext tests refuse network access (GENOARCH_ALLOW_NETWORK=1 lifts this)"
```

`import os` is needed at the top of that test file (it imports json, re, shutil, subprocess, sys and pytest). The proposal was not run against that package.

## 5. Findings of the pool that are not code changes of this wave

* VER21-014 (`forms.submit` always sets origin `person`): not changed. The behaviour is pinned on purpose by `test_an_extra_field_is_dropped_and_the_origin_is_always_person`
  (`genoarch_evidence_ext/tests/test_modules.py`), and the reviewer's fix needs something that the web form layer sets and `submit` checks (a token or a signed
  reference). No specification read in this session names such a token, so its form (who issues it, what it binds) is a design decision for the integration
  agent and the owner.
* VER21-025 (`g2p.read_g2p_snapshot` treats any file whose head equals the synthetic line as a fixture; `g2p.py` lines 86 and 87): owner row OWN05-158 (decision SB4-D4, Batch 1: the 4e
  G2P reader and its pinned panel files once a person has read the terms). The reviewer's fix (a fixture pin recorded in the settings) changes what the reader
  accepts without that reading, so it waits for the answer.
* VER12-013 (4g rows lack `as_of` and `asserted_by_ref`; citation token rule against the public forms): the adapter option of the finding exists in
  `genoarch_evidence_ext` (`review.s04_items`, tested by `test_hand_off_items_pass_the_entered_item_screen`). Interface theme TH18 (IFC01-S04UEVID, the `user_evidence`
  shape of S04) names option (a), an adapter, as its recommended default, and it is not in the list of themes that OWN05-084 asks the owner to accept at their IFC04 defaults. What stays open is the spec edit of the
  `user_evidence` shape (section 2 above), which is not a code change.

## 6. Words that this branch coined without a spec value (UNVERIFIED)

This section is not a diff. The word below was picked for VER21-012 (the gnomAD context for a run whose release list holds no dated release). No stage
specification names it (a note of register row OWN05-345, column v4_note, lists it: IMP84; FIX08C-OWN01, -OWN02), and the branch report's UNVERIFIED list left it out, so it is marked UNVERIFIED here (VER28D-006). OWN05-345 is the owner row that holds it with the other words and limits that the R14 stewards picked: it holds the open owner question and the default taken
(all stand as picked, labelled UNVERIFIED), and the row is still open.

| Word | Where | Use | Status |
| --- | --- | --- | --- |
| `NO_RELEASE_LISTED` | `genoarch_evidence_ext/wording.py` line 88; `genoarch_evidence_ext/context.py` lines 105 and 106 | the abstention code of that case and the sentence that says that no dated release is listed and no context was returned | UNVERIFIED: picked by the steward |
| `supply_release_list` | `genoarch_evidence_ext/context.py` line 107 | the action token in `resolves_with` of that abstention | UNVERIFIED: picked by the steward |
