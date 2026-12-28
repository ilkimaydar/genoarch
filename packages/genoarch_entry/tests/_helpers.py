"""Shared test helpers: fixture loaders and a stand-in text lint. Everything loaded here is SYNTHETIC."""

from __future__ import annotations

import copy
import json
import re
from pathlib import Path
from typing import Any, Dict, List

from genoarch_entry import AllowList, ConsentCase

PACKAGE_DIR = Path(__file__).resolve().parent.parent
FIXTURES = PACKAGE_DIR / "tests" / "fixtures"
EXAMPLES = PACKAGE_DIR / "examples"
NOW = "2026-12-23T12:00:00Z"
NOW_GATES = {"SG-1": "NOT_RUN", "SG-2": "NOT_RUN", "SG-3": "NOT_RUN", "SG-4": "NOT_RUN", "SG-5": "NOT_RUN"}
LATER_GATES = {k: "PASS" for k in NOW_GATES}


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def allowlist() -> AllowList:
    return AllowList.from_mapping(load_json(FIXTURES / "question_allowlist.synthetic.json"))


def cases() -> Dict[str, Any]:
    return load_json(FIXTURES / "question_cases.synthetic.json")


def valid_question() -> Dict[str, Any]:
    return copy.deepcopy(cases()["valid"])


def invalid_question(item: Dict[str, Any]) -> Dict[str, Any]:
    """The valid question with one case's patch applied (the generator keys `gen_genes` and `gen_diseases` build long lists), as the specification's
    checks do."""
    q = valid_question()
    q.update(copy.deepcopy(item.get("patch", {})))
    if "gen_genes" in item:
        q["genes"] = [{"hgnc_id": "HGNC:%d" % (900001 + i)} for i in range(item["gen_genes"])]
    if "gen_diseases" in item:
        q["diseases"] = [{"curie": "MONDO:%07d" % (9000001 + i)} for i in range(item["gen_diseases"])]
    return q


def scenario() -> Dict[str, Any]:
    return load_json(EXAMPLES / "consent_run.input.synthetic.json")


def fresh_case(**kwargs: Any) -> ConsentCase:
    sc = scenario()
    return ConsentCase(sc["chain"], sc["artefacts"], **kwargs)


def event(key: str) -> Dict[str, Any]:
    return copy.deepcopy(scenario()["events"][key])


def actor(key: str) -> Dict[str, Any]:
    return copy.deepcopy(scenario()["actors"][key])


# STAND-IN for the shared output guard (SX1 F2b, task SX1-17, built by another agent). It is not that guard: it only catches the plainest phrases, so that
# a fixed text written here cannot drift into dose, directive, recommendation or diagnosis wording unnoticed.
_STAND_IN = [
    re.compile(r"\b\d+(?:[.,]\d+)?\s*(?:mg|mcg|ug|g|iu|ml)\b", re.I),
    re.compile(r"\b(?:prescrib\w*|administer\w*|titrat\w*|dosage|dosing|diagnos\w*|recommend\w*|eligible)\b", re.I),
]


def stand_in_hits(text: str) -> List[str]:
    return [p.pattern for p in _STAND_IN if p.search(text)]
