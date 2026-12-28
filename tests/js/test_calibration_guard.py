"""F33: a missing or invalid calibration file stops the page; no confidence is shown without it.

Decision (IMP08, owner may overrule): the page treats a missing or invalid data/calibration.json as a visible blocking error. It does not fall
back to an "uncalibrated score" label, because without the file the page would also use another temperature, another default disease source
and another blend weight, so the ranking itself is not the documented method.
"""
from __future__ import annotations

import copy
import json
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
CAL_PATH = ROOT / "web" / "data" / "calibration.json"
STRICT_PATH = ROOT / "web" / "data" / "calibration_strict.json"
MODES = ["asymmetric", "blended", "symmetric"]
UNIVERSES = ["omim", "all"]


def validate(node, docs: list) -> list[dict]:
    """Run GenoarchEngine.validateCalibration under node on each doc and return the {ok, problems} results."""
    script = ("const E = require(process.argv[1]); const docs = JSON.parse(process.argv[2]);"
              "process.stdout.write(JSON.stringify(docs.map((d) => E.validateCalibration(d))));")
    proc = subprocess.run([node, "-e", script, str(ROOT / "web" / "js" / "engine.js"), json.dumps(docs)], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr
    return json.loads(proc.stdout)


def shipped() -> dict:
    return json.loads(CAL_PATH.read_text())


# ---------------------------------------------------------------- the validator (node only, no DOM)
def test_the_committed_calibration_files_are_valid(node):
    docs = [shipped()] + ([json.loads(STRICT_PATH.read_text())] if STRICT_PATH.exists() else [])
    for res in validate(node, docs):
        assert res == {"ok": True, "problems": []}


def broken(mutate) -> dict:
    doc = copy.deepcopy(shipped())
    mutate(doc)
    return doc


def drop_combo(d):
    del d["params"]["symmetric"]["omim"]


CASES = [
    ("not an object", None, "does not hold a JSON object"),
    ("a list", [], "does not hold a JSON object"),
    ("empty object", {}, '"format" is not'),
    ("wrong format", broken(lambda d: d.update(format="something-else")), '"format" is not'),
    ("wrong version", broken(lambda d: d.update(version=2)), '"version" is not 1'),
    ("default mode unknown", broken(lambda d: d.update(default_mode="fancy")), '"default_mode"'),
    ("default universe unknown", broken(lambda d: d.update(default_universe="everything")), '"default_universe"'),
    ("params missing", broken(lambda d: d.pop("params")), '"params" is missing'),
    ("one mode and universe pair missing", broken(drop_combo), "params.symmetric.omim is missing"),
    ("T zero", broken(lambda d: d["params"]["blended"]["all"].update(T=0)), "params.blended.all.T is not a positive number"),
    ("T negative", broken(lambda d: d["params"]["blended"]["all"].update(T=-0.17)), "params.blended.all.T"),
    ("T a string", broken(lambda d: d["params"]["blended"]["all"].update(T="0.17")), "params.blended.all.T"),
    ("T missing", broken(lambda d: d["params"]["blended"]["all"].pop("T")), "params.blended.all.T"),
    ("beta negative", broken(lambda d: d["params"]["asymmetric"]["all"].update(beta=-1)), "params.asymmetric.all.beta"),
    ("w above one", broken(lambda d: d["params"]["blended"]["omim"].update(w=1.5)), "params.blended.omim.w"),
    ("w missing in blended mode", broken(lambda d: d["params"]["blended"]["omim"].pop("w")), "params.blended.omim.w"),
    ("beta missing", broken(lambda d: d["params"]["symmetric"]["all"].pop("beta")), "params.symmetric.all.beta"),
    ("alpha out of range", broken(lambda d: d["constants"].update(alpha=2)), "constants.alpha"),
    ("null samples too large", broken(lambda d: d["constants"].update(null_samples=5000)), "constants.null_samples"),
    ("constants not an object", broken(lambda d: d.update(constants=[1, 2])), '"constants" is not an object'),
]


@pytest.mark.parametrize("label,doc,expected", CASES, ids=[c[0] for c in CASES])
def test_the_validator_rejects_and_names_the_problem(node, label, doc, expected):
    (res,) = validate(node, [doc])
    assert res["ok"] is False
    assert any(expected in p for p in res["problems"]), res["problems"]


# ---------------------------------------------------------------- the page (jsdom)
def test_valid_calibration_gives_a_ranking_and_the_point_of_use_sentence(dom):
    out = dom("calibration_boot")
    assert out["status_error"] is False and out["results_hidden"] is False
    assert out["gene_rows"] > 0 and "probability derived from disease posteriors" in out["summary"]  # F04: the gene value is labelled as derived
    assert out["settings_row"].endswith("fitted values")
    # one plain sentence beside the confidence: fitted on the full index, too high without the case's own paper, and the strict pair (UX03-01, UX03-05)
    note = out["confidence_note"]
    assert "fitted on the full index" in note and "runs too high" in note and "calibrated" not in note
    assert "0.232" in note and "0.305" in note and "(disease)" in note and "(gene)" in note and "0.318" in note
    assert "0.613" not in note and "0.658" not in note
    assert out["confidence_note_links"] == ["#method"]
    assert out["page_errors"] == []


@pytest.mark.parametrize("kind,expected", [
    ("missing", "could not be loaded (HTTP 404)"),
    ("network", "could not be loaded"),
    ("not_json", "is not valid JSON"),
])
def test_a_missing_or_unreadable_calibration_file_blocks_the_page(dom, kind, expected):
    out = dom("calibration_boot", calibration=kind)
    assert out["status_error"] is True and out["status_hidden"] is False
    assert "calibration file" in out["status"] and expected in out["status"]
    assert "does not show confidence values without it" in out["status"]
    assert out["data_line"] == out["status"]
    # nothing that looks like a result, and the example button cannot start one
    assert out["results_hidden"] is True and out["summary"] == "" and out["gene_rows"] == 0
    assert out["results_hidden_after_example"] is True and out["terms_after_example"] == 0
    assert out["confidence_note"] in (None, "") or out["results_hidden"]
    assert not out["footer"].startswith("Genoarch engine 0.1.0, HPO")


def test_a_structurally_invalid_calibration_file_blocks_the_page(dom):
    bad = shipped()
    bad["params"]["blended"]["all"]["T"] = 0
    out = dom("calibration_boot", calibration="ok_body", calibrationBody=bad)
    assert out["status_error"] is True
    assert "calibration file is not valid" in out["status"] and "params.blended.all.T" in out["status"]
    assert out["results_hidden"] is True and out["summary"] == "" and out["gene_rows"] == 0


def test_valid_json_of_the_wrong_kind_blocks_the_page(dom):
    out = dom("calibration_boot", calibration="ok_body", calibrationBody={"hello": "world"})
    assert out["status_error"] is True and "calibration file is not valid" in out["status"]
    assert out["results_hidden"] is True


def test_the_optional_strict_file_boots_the_page_and_labels_itself(dom):
    if not STRICT_PATH.exists():
        pytest.skip("calibration_strict.json not present")
    out = dom("calibration_boot", calibration="ok_body", calibrationBody=json.loads(STRICT_PATH.read_text()))
    assert out["status_error"] is False and out["results_hidden"] is False
    assert "T 0.248" in out["settings_row"]  # 0.247792 (blended, all-source default of the strict refit)
    assert "case’s own paper removed" in out["data_line"]


# ---------------------------------------------------------------- the optional strict file (data only; the default file is untouched)
# The six temperatures are the minimum-NLL refit of experiment E0b on the calibration slice with each case's own paper removed from the index
# (E0b_report.md, "Temperature refit"; blended with all sources is the report's 0.2478). They are written here so that the file cannot drift.
E0B_STRICT_T = {"asymmetric/omim": 0.266203, "asymmetric/all": 0.260038, "blended/omim": 0.241592, "blended/all": 0.247792,
                "symmetric/omim": 0.259485, "symmetric/all": 0.269174}


def strict() -> dict:
    return json.loads(STRICT_PATH.read_text())


def test_the_strict_file_changes_only_the_six_temperatures():
    base, strict_doc = shipped(), strict()
    assert strict_doc["variant"] == "strict-leave-publication-out"
    assert strict_doc["derived_from"] == "web/data/calibration.json"
    for mode in MODES:
        for universe in UNIVERSES:
            old, new = base["params"][mode][universe], strict_doc["params"][mode][universe]
            assert new["T"] == E0B_STRICT_T[f"{mode}/{universe}"] and new["T"] > old["T"], (mode, universe)
            assert {k: v for k, v in new.items() if k != "T"} == {k: v for k, v in old.items() if k != "T"}, (mode, universe)
    # everything else is the shipped file, plus the four marker fields
    markers = {"variant", "variant_note", "derived_from", "derived_date", "replaced_T"}
    assert set(strict_doc) - set(base) == markers and set(base) <= set(strict_doc)
    for key in set(base) - {"params"}:
        assert strict_doc[key] == base[key], key
    # the audit trail inside the file agrees with the parameters it replaced
    for combo, rec in strict_doc["replaced_T"].items():
        mode, universe = combo.split("/")
        assert rec["calibration.json"] == base["params"][mode][universe]["T"] and rec["strict"] == strict_doc["params"][mode][universe]["T"]
    assert strict_doc["default_mode"] == "blended" and strict_doc["default_universe"] == "all"


def test_the_python_core_reads_the_strict_file_like_the_default(mini_index):
    from genoarch_core.engine import Engine
    from genoarch_core.index_io import read_index
    from genoarch_core.method_card import method_card
    kb = read_index(mini_index)
    cards = {name: method_card(Engine(kb, doc)) for name, doc in (("default", shipped()), ("strict", strict()))}
    assert cards["strict"]["parameters"]["fitted"]["blended"]["all"]["T"] == 0.247792
    assert cards["default"]["parameters"]["fitted"]["blended"]["all"]["T"] == 0.173602
    assert cards["strict"]["evaluation"] == cards["default"]["evaluation"]  # the Method page keeps its full-index figures
