"""SF4 task 15: the notebook export, its lock file and the checker."""

import copy
import json

import pytest
from genoarch_interop_ext import NotebookError, build_notebook, check_notebook, dump_notebook, render_lock
from genoarch_interop_ext.notebook import NO_PUBLIC_HOST

from .helpers import check_golden, golden_json

PINS = {"httpx": "0.29.0", "pydantic": "2.14.4"}


def test_the_default_notebook_has_no_genotypes_no_outputs_and_a_valid_shape():
    out = build_notebook("run_abc123", PINS)
    nb = out.artefact
    assert nb["nbformat"] == 4 and nb["nbformat_minor"] == 5 and check_notebook(nb) == []
    text = "".join("".join(c["source"]) for c in nb["cells"])
    assert "level=2" not in text and NO_PUBLIC_HOST in text and "run_abc123" in text
    assert all(c.get("outputs", []) == [] and c.get("execution_count") is None for c in nb["cells"] if c["cell_type"] == "code")
    assert {"field": "genotypes", "reason": "default_no_genotypes"} in out.loss_manifest and nb["metadata"]["udp"]["includes_genotypes"] is False


def test_genotypes_are_added_only_by_choice_and_the_checker_knows():
    out = build_notebook("run_abc123", PINS, include_genotypes=True)
    assert out.sidecar["includes_genotypes"] is True and out.artefact["metadata"]["udp"]["includes_genotypes"] is True
    assert check_notebook(out.artefact, allow_genotypes=True) == [] and "a level-2 call without the genotype choice" in check_notebook(out.artefact)
    assert not any(m["field"] == "genotypes" for m in out.loss_manifest)
    assert "ATTESTATION_ID = ''" in "".join("".join(c["source"]) for c in out.artefact["cells"])


def test_the_notebook_is_byte_stable_and_cell_ids_are_unique_and_derived():
    first, second = build_notebook("run_abc123", PINS), build_notebook("run_abc123", dict(reversed(list(PINS.items()))))
    assert (
        dump_notebook(first.artefact) == dump_notebook(second.artefact)
        and first.content_sha256 == second.content_sha256
        and first.lock_text == second.lock_text
    )
    ids = [c["id"] for c in first.artefact["cells"]]
    assert len(set(ids)) == len(ids) and ids != [c["id"] for c in build_notebook("run_other", PINS).artefact["cells"]]


def test_the_lock_is_sorted_pinned_and_checked():
    assert render_lock(PINS) == "httpx==0.29.0\npydantic==2.14.4\n"
    assert build_notebook("run_1", {}).lock_text == "genoarch-interop-ext==0.1.0\n"
    for bad in ({"a b": "1"}, {"x": ">=1"}, {"x": ""}, {"": "1"}, {"x": "1;rm"}):
        with pytest.raises(NotebookError) as info:
            render_lock(bad)
        assert info.value.code == "E_LOCK_PIN"
    assert build_notebook("run_1", {"genoarch-interop-ext": "9.9.9"}).lock_text == "genoarch-interop-ext==9.9.9\n"


@pytest.mark.parametrize("run_id", ["", "a b", "x" * 65, "../x", None])
def test_a_run_id_must_be_plain(run_id):
    with pytest.raises(NotebookError) as info:
        build_notebook(run_id, PINS)
    assert info.value.code == "E_RUN_ID"


def test_the_checker_finds_each_kind_of_damage():
    good = build_notebook("run_abc123", PINS).artefact

    def damaged(change):
        nb = copy.deepcopy(good)
        change(nb)
        return check_notebook(nb)

    assert "format numbers are not 4.5" in damaged(lambda n: n.update(nbformat_minor=2))
    assert "cell ids are missing, repeated or invalid" in damaged(lambda n: n["cells"][1].update(id=n["cells"][0]["id"]))
    assert "cell ids are missing, repeated or invalid" in damaged(lambda n: n["cells"][1].update(id="bad id"))
    assert "a code cell holds outputs or an execution count" in damaged(lambda n: n["cells"][1].update(outputs=[{"output_type": "stream"}]))
    assert "a code cell holds outputs or an execution count" in damaged(lambda n: n["cells"][1].update(execution_count=3))
    assert "the research-use notice is missing" in damaged(lambda n: n["cells"][0].update(source=["# x"]))
    assert "a long hex string in a cell" in damaged(lambda n: n["cells"][2]["source"].append("h = '" + "ab" * 24 + "'"))
    assert check_notebook("x") == ["not a mapping"] and "no cells" in check_notebook({"nbformat": 4, "nbformat_minor": 5, "cells": []})


def test_the_notebook_matches_golden():
    out = build_notebook("run_abc123", PINS)
    check_golden("notebook_export.json", golden_json({"synthetic_notice": "SYNTHETIC, not a real person", **out.to_dict(), "lock": out.lock_text}))
    assert json.loads(dump_notebook(out.artefact)) == out.artefact
