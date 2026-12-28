"""Golden cases: inputs, the function that runs them, and the file format. SYNTHETIC inputs only.

`python tools/make_golden.py` writes `tests/golden/*.json` from these cases with the code of this package; the files are checked in. A port to
another language (docs/js_port_notes.md) must reproduce the `output` of every file from its `input`, against the same index (web/data/index.json.gz)
and, for 1d, the same synthetic calibration file `tests/golden/synthetic_calibration.json`.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Optional

from genoarch_phenotyping import Finding, Gate, GateCalibration, NextPhenotype, RankedDisease, Ranking, findings_from_s1a, ic_mass_ic6
from genoarch_schema import canonical_json, sha256_hex
from phen_synthetic import variant_b_ranking, worked_example_calibration, worked_example_ranking

GOLDEN_DIR = Path(__file__).resolve().parent / "golden"
LABEL = (
    "SYNTHETIC. Produced by genoarch_phenotyping against web/data/index.json.gz (ontology 2026-09-01). The 1d numbers come from the synthetic "
    "calibration and ranking of tests/phen_synthetic.py, not from a calibration run. A port must reproduce `output` from `input`."
)
RANKINGS = {"worked_example": worked_example_ranking, "variant_b": variant_b_ranking}
WORKED_TEXT = (
    "Male infant with generalized hypotonia and global developmental delay from birth, a seizure at 4 months, and microcephaly. "
    "No hearing impairment."
)

CASES: dict[str, dict[str, Any]] = {
    "g01_worked_example": {
        "text": WORKED_TEXT, "typed": [{"id": "HP:0003623"}], "accepted": ["HP:0000365"], "alpha": 0.1, "k_max": 10,
        "ranking": "worked_example", "calibrated": True,
    },
    "g02_variant_b_abstain": {
        "text": None, "typed": [{"id": "HP:0001263"}], "accepted": [], "alpha": 0.1, "k_max": 10, "ranking": "variant_b", "calibrated": True,
    },
    "g03_contradiction": {
        "text": "No seizures were observed.", "typed": [{"id": "HP:0001250"}, {"id": "HP:0000252"}], "accepted": ["HP:0001250"], "alpha": 0.1, "k_max": 10,
        "ranking": "worked_example", "calibrated": True,
    },
    "g04_too_little_text": {
        "text": "The patient was seen in clinic for follow-up.", "typed": [], "accepted": [], "alpha": 0.1, "k_max": 10,
        "ranking": "worked_example", "calibrated": True,
    },
    "g05_held_for_review": {
        "text": "Mother has migraine. Possible strabismus. Seizures since infancy, monitor for hypoglycaemia. No cataract. Global developmental delay.",
        "typed": [], "accepted": [], "alpha": 0.1, "k_max": 10, "ranking": "worked_example", "calibrated": True,
    },
    "g06_typed_ids": {
        "text": None,
        "typed": [
            {"id": "HP:0002373"}, {"id": "hp:1250"}, {"id": "HP:0001263"}, {"id": "HP:0000252", "excluded": True},
            {"id": "HP:0000118", "excluded": True},
            {"id": "HP:0000006"}, {"id": "HP:0003577"}, {"id": "HP:0001522"}, {"id": "HP:0040281"}, {"id": "HP:0000057"}, {"id": "HP:9999999"},
            {"id": "not an id"}, {"id": "HP:0001252"}, {"id": "HP:0001276"}, {"id": "HP:0003674", "excluded": True},
        ],
        "accepted": [], "alpha": 0.1, "k_max": 10, "ranking": "variant_b", "calibrated": True,
    },
    "g07_not_calibrated": {
        "text": WORKED_TEXT, "typed": [{"id": "HP:0003623"}], "accepted": ["HP:0000365"], "alpha": 0.1, "k_max": 10,
        "ranking": "worked_example", "calibrated": False,
    },
}


def ranking_to_json(ranking: Ranking) -> dict[str, Any]:
    """A ranking as the JSON stored in a golden file's `input`, so the file holds all a port needs besides the index and the calibration."""
    return {
        "n_universe": ranking.n_universe, "open_world_abstain": ranking.open_world_abstain,
        "diseases": [{"id": d.id, "posterior": d.posterior, "genes": list(d.genes)} for d in ranking.diseases],
        "next_phenotypes": [{"id": n.id, "label": n.label, "gain": n.gain} for n in ranking.next_phenotypes],
    }


def ranking_from_json(doc: dict[str, Any]) -> Ranking:
    """The inverse of `ranking_to_json`."""
    return Ranking(
        tuple(RankedDisease(d["id"], d["posterior"], tuple(d["genes"])) for d in doc["diseases"]), doc["n_universe"],
        tuple(NextPhenotype(n["id"], n["label"], n["gain"]) for n in doc["next_phenotypes"]), doc["open_world_abstain"],
    )


def stored_input(name: str) -> dict[str, Any]:
    """The `input` of a golden file: the case with its ranking written out (its name is kept as `ranking.name`)."""
    case = CASES[name]
    return {**{k: v for k, v in case.items() if k != "ranking"}, "ranking": {"name": case["ranking"], **ranking_to_json(RANKINGS[case["ranking"]]())}}


def _run(case: dict[str, Any], ranking: Ranking, proposer: Any, normaliser: Any, engine: Any, calibration: Optional[GateCalibration]) -> dict[str, Any]:
    typed = case["typed"]
    s1a = proposer.propose(case["text"], n_user_terms=len(typed)) if case["text"] else None
    findings = (findings_from_s1a(s1a) if s1a else []) + [Finding(t["id"], excluded=t.get("excluded", False)) for t in typed]
    s1b = normaliser.normalise(findings, accepted=case["accepted"])
    gate = Gate(calibration if case["calibrated"] else None, k_max=case["k_max"])
    s1d = gate.decide(s1b, s1a=s1a, ranking=ranking, alpha=case["alpha"], ic_mass=ic_mass_ic6(engine.kb, s1b.present))
    out: dict[str, Any] = {"s1b": s1b.to_dict(), "s1d": s1d.to_dict()}
    if s1a is not None:
        out = {"s1a": s1a.to_dict(), **out}
    return out


def run_case(case: dict[str, Any], proposer: Any, normaliser: Any, engine: Any, calibration: Optional[GateCalibration]) -> dict[str, Any]:
    """The `output` of a case (its ranking given by name): s1a (when there is text), s1b and s1d as contract dicts."""
    return _run(case, RANKINGS[case["ranking"]](), proposer, normaliser, engine, calibration)


def run_stored(stored: dict[str, Any], proposer: Any, normaliser: Any, engine: Any, calibration: Optional[GateCalibration]) -> dict[str, Any]:
    """The `output` for the `input` of a golden file, read from the file only (the ranking is the one written out in it)."""
    return _run(stored, ranking_from_json(stored["ranking"]), proposer, normaliser, engine, calibration)


def golden_text(name: str, output: dict[str, Any], lexicon_sha256: str) -> str:
    """The text of a golden file: sorted keys, one-space indent, the output's canonical SHA-256, trailing newline.

    `lexicon_sha256` is `Lexicon.fingerprint()` of the dictionary the output was made with, so a port can check that it reads the same index."""
    doc = {
        "_label": LABEL, "case": name, "lexicon_sha256": lexicon_sha256,
        "calibration_file": "synthetic_calibration.json" if CASES[name]["calibrated"] else None,
        "input": stored_input(name), "output": output, "output_sha256": sha256_hex(output),
    }
    return json.dumps(doc, indent=1, sort_keys=True, ensure_ascii=True) + "\n"


def calibration_text() -> str:
    """The text of `synthetic_calibration.json`."""
    doc = {
        "_label": "SYNTHETIC calibration for the golden tests. Invented scores with a quantile of 0.93 at n 412 and 0.999 at n 120. Not a calibration run.",
        **worked_example_calibration().to_dict(),
    }
    return json.dumps(doc, indent=1, sort_keys=True) + "\n"


def output_digest(output: dict[str, Any]) -> str:
    """The canonical JSON hash IMP01 defines, for comparison with `output_sha256`."""
    return sha256_hex(output)


__all__ = [
    "CASES", "GOLDEN_DIR", "calibration_text", "canonical_json", "golden_text", "output_digest", "ranking_from_json", "ranking_to_json", "run_case",
    "run_stored", "stored_input",
]
