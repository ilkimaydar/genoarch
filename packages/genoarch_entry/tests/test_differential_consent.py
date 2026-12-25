"""Differential test of the consent engine against the specification's own reference file `sx1_ref.py` (`ConsentState`, SYNTHETIC, standard library only).

The reference is not copied. When `GENOARCH_SPEC_DIR` names the folder that holds `SX1_examples/`, every event of the scenario file is applied by
every actor to both engines and the verdict, the receipts, the artefact states, the record version and status, the use limits and the notice text are
compared; otherwise every test here skips. This package seals the new record version through `genoarch_gov` and writes its own audit chain, so hashes
and audit rows are not compared.
"""

from __future__ import annotations

import copy
import importlib.util
import os
from pathlib import Path

import pytest

from ._helpers import FIXTURES, NOW, actor, event, fresh_case, load_json, scenario

ORIGINAL = load_json(FIXTURES / "consent_scenario.synthetic.json")
EVENT_KEYS = list(ORIGINAL["events"])
ACTOR_KEYS = list(ORIGINAL["actors"])


@pytest.fixture(scope="module")
def ref():
    spec_dir = os.environ.get("GENOARCH_SPEC_DIR")
    path = Path(spec_dir) / "SX1_examples" / "sx1_ref.py" if spec_dir else None
    if path is None or not path.exists():
        pytest.skip("GENOARCH_SPEC_DIR is not set: the SX1 reference file is not available to compare")
    spec = importlib.util.spec_from_file_location("sx1_ref_for_the_consent_differential_test", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _norm(art):
    flags = art.get("flags") if isinstance(art, dict) else getattr(art, "flags", None)
    get = art.get if isinstance(art, dict) else (lambda k, d=None: getattr(art, k, d))
    return (get("id"), get("state"), tuple(flags or ()), get("purge_due"), bool(get("consent_void")), bool(get("recipient_notice_due")))


@pytest.mark.parametrize("who", ACTOR_KEYS)
@pytest.mark.parametrize("key", EVENT_KEYS)
def test_every_event_by_every_actor_gets_the_same_verdict_receipts_and_state_as_the_reference(ref, key, who):
    state = ref.ConsentState(copy.deepcopy(ORIGINAL))
    ok_ref, code_ref, receipts_ref = state.apply(copy.deepcopy(ORIGINAL["events"][key]), copy.deepcopy(ORIGINAL["actors"][who]), now=NOW)
    case = fresh_case()
    mine = case.apply(event(key), actor(who), now=NOW)
    assert mine.ok == ok_ref, (key, who, mine.code, code_ref)
    if not ok_ref:
        assert mine.code == code_ref, (key, who)
        return
    assert [(r.artefact_kind, r.action, r.outcome) for r in mine.receipts] == [(r["artefact_kind"], r["action"], r["outcome"]) for r in receipts_ref]
    assert [_norm(a) for a in case.artefacts] == [_norm(a) for a in state.artefacts]
    assert (case.head.record_version, case.head.status) == (state.cgr["record_version"], state.cgr["status"])
    uses = case.head.platform_uses.model_dump()
    assert all(uses[k] == v for k, v in state.cgr["platform_uses"].items() if k in uses), (key, who)
    assert mine.notice == state.notices[-1]


def test_a_replayed_event_gets_the_same_idempotent_answer_as_the_reference(ref):
    state = ref.ConsentState(copy.deepcopy(ORIGINAL))
    first = state.apply(copy.deepcopy(ORIGINAL["events"]["withdrawn"]), copy.deepcopy(ORIGINAL["actors"]["human_admin"]), now=NOW)
    again = state.apply(copy.deepcopy(ORIGINAL["events"]["withdrawn"]), copy.deepcopy(ORIGINAL["actors"]["human_admin"]), now=NOW)
    case = fresh_case()
    case.apply(event("withdrawn"), actor("human_admin"), now=NOW)
    mine = case.apply(event("withdrawn"), actor("human_admin"), now=NOW)
    assert first[0] and again[:2] == (True, "IDEMPOTENT") and mine.ok and mine.code == "IDEMPOTENT"


def test_the_scenario_file_that_the_examples_were_built_from_is_the_one_the_reference_reads(ref):
    assert scenario()["events"] == ORIGINAL["events"] and scenario()["actors"] == ORIGINAL["actors"] and scenario()["artefacts"] == ORIGINAL["artefacts"]
