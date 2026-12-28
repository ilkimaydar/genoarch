"""Golden files: the checked-in outputs must be what the code produces now, byte for byte, and must be the same on a second run."""
import json
import os
from pathlib import Path

import pytest
from genoarch_phenotyping import GateCalibration
from phen_golden import CASES, GOLDEN_DIR, calibration_text, golden_text, output_digest, run_case, run_stored

SPEC_DIR = os.environ.get("GENOARCH_SPEC_DIR")


@pytest.fixture(scope="module")
def calibration():
    return GateCalibration.from_dict(json.loads((GOLDEN_DIR / "synthetic_calibration.json").read_text(encoding="utf-8")))


def produce(name, real_engine, real_proposer, real_normaliser, calibration):
    return run_case(CASES[name], real_proposer, real_normaliser, real_engine, calibration)


def test_there_is_one_golden_file_per_case_and_the_calibration_file():
    assert sorted(p.name for p in GOLDEN_DIR.glob("*.json")) == sorted([f"{n}.json" for n in CASES] + ["synthetic_calibration.json"])


@pytest.mark.parametrize("name", sorted(CASES))
def test_a_golden_file_is_reproduced_byte_for_byte(name, real_engine, real_proposer, real_normaliser, calibration):
    text = golden_text(name, produce(name, real_engine, real_proposer, real_normaliser, calibration), real_proposer.lexicon.fingerprint())
    assert text == (GOLDEN_DIR / f"{name}.json").read_text(encoding="utf-8")


@pytest.mark.parametrize("name", sorted(CASES))
def test_a_golden_file_alone_reproduces_its_output(name, real_engine, real_proposer, real_normaliser, calibration):
    """What a port does: read `input` (ranking included) from the file, use the index and the calibration file, and compare with `output`."""
    doc = json.loads((GOLDEN_DIR / f"{name}.json").read_text(encoding="utf-8"))
    used = calibration if doc["calibration_file"] == "synthetic_calibration.json" else None
    assert doc["calibration_file"] in (None, "synthetic_calibration.json")
    assert json.loads(json.dumps(run_stored(doc["input"], real_proposer, real_normaliser, real_engine, used))) == doc["output"]


def test_every_golden_file_names_the_dictionary_it_was_made_with(real_proposer):
    prints = {json.loads(p.read_text(encoding="utf-8")).get("lexicon_sha256") for p in GOLDEN_DIR.glob("g*.json")}
    assert prints == {real_proposer.lexicon.fingerprint()}


@pytest.mark.parametrize("name", sorted(CASES))
def test_the_same_input_twice_gives_byte_identical_json(name, real_engine, real_proposer, real_normaliser, calibration):
    one = json.dumps(produce(name, real_engine, real_proposer, real_normaliser, calibration), sort_keys=True)
    two = json.dumps(produce(name, real_engine, real_proposer, real_normaliser, calibration), sort_keys=True)
    assert one == two


@pytest.mark.parametrize("name", sorted(CASES))
def test_the_stored_hash_is_the_canonical_hash_of_the_output(name):
    doc = json.loads((GOLDEN_DIR / f"{name}.json").read_text(encoding="utf-8"))
    assert doc["output_sha256"] == output_digest(doc["output"]) and doc["case"] == name and doc["_label"].startswith("SYNTHETIC")


def test_the_calibration_file_is_what_the_fixture_writes_and_is_labelled_synthetic():
    text = (GOLDEN_DIR / "synthetic_calibration.json").read_text(encoding="utf-8")
    assert text == calibration_text() and json.loads(text)["_label"].startswith("SYNTHETIC") and json.loads(text)["run_id"].startswith("SYNTHETIC")


def test_the_worked_example_golden_matches_the_spec_where_the_spec_gives_numbers():
    out = json.loads((GOLDEN_DIR / "g01_worked_example.json").read_text(encoding="utf-8"))["output"]
    assert [[t["id"], t["assertion"], t["spans"]] for t in out["s1a"]["terms"]] == [
        ["HP:0001290", "present", [[17, 38]]], ["HP:0001263", "present", [[43, 69]]], ["HP:0001250", "present", [[84, 91]]],
        ["HP:0000252", "present", [[109, 121]]], ["HP:0000365", "excluded", [[126, 144]]]]
    assert out["s1b"]["passthrough"]["onset"] == ["HP:0003623"] and out["s1b"]["absent"] == ["HP:0000365"]
    assert out["s1d"]["conformal_set"]["stratum"] == "text|n4-6|mid" and out["s1d"]["selection_record"]["n_cal"] == 412
    assert out["s1d"]["selection_record"]["q_hat"] == 0.93 and out["s1d"]["reason_code"] == "SET_WITHIN_KMAX"


def test_variant_b_golden_has_the_exact_spec_message():
    out = json.loads((GOLDEN_DIR / "g02_variant_b_abstain.json").read_text(encoding="utf-8"))["output"]["s1d"]
    assert out["message"] == ("These phenotypes do not separate the candidate diseases at your error budget (37 diseases remain plausible). "
                              "Examining Seizure, Microcephaly or Hypotonia would narrow them most.")
    assert out["reason_code"] == "SET_TOO_LARGE" and out["conformal_set"] == {"alpha": 0.1, "size": 37, "stratum": "terms|n1-3|low"}


def test_the_worked_example_negation_needs_the_reviewer_to_enter_the_profile(real_engine, real_proposer, real_normaliser):
    held = run_case({**CASES["g01_worked_example"], "accepted": []}, real_proposer, real_normaliser, real_engine, None)
    assert held["s1b"]["absent"] == [] and {"code": "low_confidence", "id": "HP:0000365"} in held["s1b"]["flags"]


def spec_example():
    return json.loads((Path(SPEC_DIR) / "S01_examples" / "S01_worked_example.synthetic.json").read_text(encoding="utf-8"))


@pytest.mark.skipif(not SPEC_DIR, reason="set GENOARCH_SPEC_DIR to the plan/stages folder to compare with the S01 worked example")
def test_the_s01_worked_example_is_reproduced_where_it_is_not_illustrative(real_engine, real_proposer, real_normaliser, calibration):
    """The example's confidences, score, threshold, flags and provenance are illustrative (its own label says so), so they are not compared."""
    example = spec_example()["case_proceed"]
    case = {
        "text": example["input"]["clinical_text"], "typed": [{"id": t["id"]} for t in example["input"]["hpo_terms"]], "accepted": ["HP:0000365"],
        "alpha": example["input"]["alpha"], "k_max": example["input"]["config"]["k_max"], "ranking": "worked_example", "calibrated": True,
    }
    out = run_case(case, real_proposer, real_normaliser, real_engine, calibration)
    keys = ("id", "label", "assertion", "spans", "extractors", "needs_review")
    assert [{k: t[k] for k in keys} for t in out["s1a"]["terms"]] == [{k: t[k] for k in keys} for t in example["output"]["s1a"]["terms"]]
    s1b, want = out["s1b"], example["output"]["s1b"]
    assert sorted(s1b["present"]) == sorted(want["present"]) and s1b["absent"] == want["absent"] and s1b["passthrough"] == want["passthrough"]
    assert s1b["folded"] == want["folded"] and s1b["unresolved"] == want["unresolved"]
    assert [f for f in s1b["flags"] if f["code"] != "over_general"] == want["flags"]
    s1d, want_d = out["s1d"], example["output"]["s1d"]
    for key in ("verdict", "reason_code", "message", "conformal_set", "selection_record"):
        assert s1d[key] == want_d[key], key
    assert s1d["next_evidence"][: len(want_d["next_evidence"])] == want_d["next_evidence"]


@pytest.mark.skipif(not SPEC_DIR, reason="set GENOARCH_SPEC_DIR to the plan/stages folder to compare with the S01 variant B")
def test_the_s01_variant_b_abstain_is_reproduced(real_engine, real_proposer, real_normaliser, calibration):
    example = spec_example()["variant_b_abstain"]
    case = {
        "text": None, "typed": [{"id": t["id"]} for t in example["input"]["hpo_terms"]], "accepted": [], "alpha": example["input"]["alpha"], "k_max": 10,
        "ranking": "variant_b", "calibrated": True,
    }
    s1d, want = run_case(case, real_proposer, real_normaliser, real_engine, calibration)["s1d"], example["output_s1d"]
    for key in ("verdict", "reason_code", "message", "conformal_set", "next_evidence"):
        assert s1d[key] == want[key], key
