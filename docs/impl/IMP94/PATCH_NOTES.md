# IMP94 patch notes

Scope: R14-13 (entry, entry extension, run policy and replay packages), branch `impl-imp94-2026-12-25` on `fix-r13-2026-12-25`. Research use only. Everything in
sections 1 and 2 is a proposal for a file outside the four packages. None of it was applied and none of it was run (UNVERIFIED).

## 1. SX2-04 (EDIT_ELSEWHERE): the progress route and the SB13 feed

State in this clone, read from the files:

* Built, in `genoarch_replay.cohort_view`: `cohort_of`, `progress`, `ledger_view`, `check_cohort_invariants`, `lint_columns`, `cohort_rows_csv` and the
  shim `SB13CohortRow`. These are pure functions of a `CohortQueue` (tests: `tests/test_queue_cohort.py`).
* Not built: an HTTP route. The README of the replay package says so ("No HTTP route, database, row-level security policy ..."). `api/genoarch_api/main.py`
  is the stateless ranking service (routes `/health`, `/hpo/search`, `/rank`, `/next-phenotypes`, `/hypotheses`, `/analyze`, `/method`); it holds no account
  and no cohort store, and nothing in this repository does.
* Checked by reading, not by running: the six names and their order in `COHORT_COLUMNS` (`case_ref`, `gene`, `s09_decision`, `carrier_band`,
  `n_elements_cited`, `n_elements_open`) equal the `cohort_rows` table of step S15h in `genoarch_translation_ext/export.py`. The comment in `cohort_view.py`
  that the names are unverified against SB13's dictionary can therefore be softened by whoever owns that file next (not edited here: the comment is
  inside my package but the claim needs the SB13 owner to confirm; UNVERIFIED).

Proposed change 1, `api/genoarch_api/main.py` (needs a deployment-owned store, so the route takes an injected provider and invents none):

Imports to add beside the existing ones, and a module-level name (the provider is injected, so no store is invented):

```python
from fastapi import Path as PathParam   # the module already imports pathlib.Path under the name Path
from genoarch_replay import progress

# A deployment sets this to a function that returns the CohortQueue of one cohort for the calling account, or None. No store exists in this repository.
COHORT_QUEUE_PROVIDER = None
```

The route, to place after the `/health` route:

```python
@app.get("/cohort/{cohort_id}/progress", tags=["cohort"])
def cohort_progress(cohort_id: str = PathParam(..., pattern=r"^coh_[0-9a-f]{8}$")) -> dict:
    queue = COHORT_QUEUE_PROVIDER(cohort_id) if COHORT_QUEUE_PROVIDER is not None else None
    if queue is None:
        raise HTTPException(status_code=404, detail="no such cohort")  # fixed text: it never repeats the caller's value
    return progress(queue)
```

What it needs before it is applied (decisions, not code): the account check and the store (SL06 task 10, SF2 row-level security), whether the route may be
served to a browser at all (the existing CORS middleware allows any origin for GET), and an `api` to `genoarch_replay` import edge in the root dependency files.
Tests to add with it (root `tests/api`, shared): 404 with no provider, 422 for a malformed id (the pattern rejects it before the provider is
called), 200 with a provider that returns a queue from `genoarch_replay.worked_example`, and a check that the response keys are exactly `cohort_id`,
`status`, `counts`, `done`, `total`, `settled`, `held`.

Proposed change 2, a root integration test (shared `tests/`), to keep the shim and the SB13 dictionary in step:

```python
def test_the_replay_cohort_columns_are_the_sb13_cohort_rows_columns():
    from genoarch_replay.cohort_view import COHORT_COLUMNS
    from genoarch_translation_ext.export import TABLES

    assert tuple(col["name"] for col in TABLES["cohort_rows"][1]) == COHORT_COLUMNS
```

## 2. Interface changes inside the four packages that another package could feel

All four package suites and the suites of the four packages that name them (`genoarch_handoff_report`, `genoarch_refdata_runtime_ext`,
`genoarch_release_gate`, `genoarch_report_ext`) pass on Python 3.12 with these changes; the report has the counts. The list is for the integration agent.

| Finding | Change | Who could notice |
| --- | --- | --- |
| VER15-14 | `genoarch_runpolicy.check_output` fails closed with rule `NOTHING_CHECKED` for a top-level value with nothing to read (None, number, boolean, blank string, empty list, tuple or mapping). `guarded_release` then writes one `lint.refuse` row, so five empty releases in seven days set `review_required`. `ChainResult` gains `checked` (not part of equality) and `nothing_checked`; an empty chain still verifies. | Callers that release an empty result through the guard. |
| INT09-008 | `recheck_import` reads the seal hook strictly: only `True` is a pass. The export carries a hash summary of the run record (`run_id`, `status`, `record_hash`, stage hashes), which `genoarch_replay.verify_record` calls inconsistent, so an adapter between the two still has to be designed (owner decision CF-15 left it to the orchestrator). | Whoever wires F3 and F6c into the import. |
| VER15-26, -27, -28, VER23-023 | Error texts are fixed and never repeat the caller's value: `build_notice`, the allow-list errors, `render` in `texts` and `messages`, `floor_text`, `make_event`, `score_second_author`, `review_state_for`. Exception types stay the same for text arguments; a non-text argument (for example a list) now raises the same fixed error instead of a `TypeError`. | Code or tests that match on the old message text. |
| VER15-07 | Nine models of the entry package set `hide_input_in_errors`, so a rejected value is no longer printed in a validation error. | Tests that read the input from an error string. |
| VER15-10, -11 | `pyproject.toml` of `genoarch_runpolicy` and `genoarch_replay` now name every sibling they import. Third-party lock files were not touched. | The root build, if it installs packages from their metadata (UNVERIFIED). |
| VER15-13, -25 | `genoarch_runpolicy.worked_example.build_report` needs the label `SYNTHETIC, not a real person` in its input, and its run header goes through `release_header`. The golden file is unchanged. | Callers that pass their own input to the worked example. |
| VER15-35 | `LabelList` always runs the shape check of a name; the privacy check adds to it. | Callers that relied on the privacy check replacing it. |
| VER15-08 | `genoarch_entry/README.md` shows the `PYTHONPATH` line that its example and commands need. | Page text: none changed. |

No visible sentence or status word of a page changed, so there is no `PAGE_TEXT_CHANGES.md`.

## 3. Words that this branch coined without a spec value (UNVERIFIED)

This section is not a diff. The three words below were picked for VER15-14 (a guard or a chain check that is given nothing to read). No stage specification
names them (a note of register row OWN05-345, column v4_note, lists them: IMP94; FIX08C-OWN03 to -OWN05), and the branch report's UNVERIFIED list left them out, so they are marked UNVERIFIED here (VER28D-006). OWN05-345 is the owner row that holds them with the
other words and limits that the R14 stewards picked: it holds the open owner question and the default taken (all stand as picked, labelled UNVERIFIED),
and the row is still open. The change of behaviour that comes with them (an empty
release writes one `lint.refuse` row; five in seven days set `review_required`) is disclosed in section 2 and is not part of this list.

| Word | Where | Use | Status |
| --- | --- | --- | --- |
| `NOTHING_CHECKED` | `genoarch_runpolicy/guard.py` lines 30 and 246 to 249 | the rule id of a guard result for a top-level output that holds nothing to read | UNVERIFIED: picked by the steward |
| `NOT_A_LIST` | `genoarch_runpolicy/chain.py` lines 44, 45, 68 and 71 | the code of a chain check whose input is not a list or a tuple | UNVERIFIED: picked by the steward |
| `BAD_ROW` | `genoarch_runpolicy/chain.py` lines 44, 45, 68 and 75 | the code of a chain check for a row that is not a mapping | UNVERIFIED: picked by the steward |
