"""F37: the result object has a format, a schema_version, a top-level status and a slot for upstream provenance, and the Data card documents them.

UX01 F37: the result had no schema_version, the answered or abstained flag sat inside the open-world test, and nothing could carry upstream provenance, which
Step 2 and the abstention layer of the roadmap need as a stable contract. The page now puts format and schema_version around the engine result (the engine
itself, whose keys the Python engine mirrors, is unchanged). status is the field IMP08 added for F01 and is reused. The Data card's tables are checked here
against the real export, so the documentation cannot drift from the code.

Inputs are SYNTHETIC (the mini fixture). DOM tests need jsdom (see tests/js/conftest.py).
"""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CARD = (ROOT / "docs" / "DATA_CARD.md").read_text()


def documented_keys(heading: str) -> list[str]:
    """Every backticked name in the first cell of the table rows under `heading`, in order, up to the next heading."""
    body = CARD.split(heading + "\n", 1)[1]
    body = re.split(r"\n#{2,3} ", body, maxsplit=1)[0]
    keys: list[str] = []
    for line in body.splitlines():
        if line.startswith("| `"):
            keys += re.findall(r"`([a-z_]+)`", line.split("|")[1])
    return keys


def export(dom) -> dict:
    out = dom("provenance_flow")
    assert out["page_errors"] == []
    return out["browser"]["export"]


def test_the_export_carries_format_and_a_string_schema_version(dom):
    doc = export(dom)
    assert doc["format"] == "genoarch-result" and doc["schema_version"] == "1.0" and isinstance(doc["schema_version"], str)
    assert "`genoarch-result`" in CARD and "`schema_version` `1.0`" in CARD


def test_the_top_level_keys_are_the_documented_ones_in_the_documented_order(dom):
    assert list(export(dom)) == documented_keys("### Result file")


def test_the_provenance_keys_are_the_documented_ones(dom):
    assert list(export(dom)["provenance"]) == documented_keys("### Provenance block")


def test_status_is_a_top_level_field_and_agrees_with_the_open_world_test(dom):
    doc = export(dom)
    assert list(doc).index("status") < 5  # near the top, where a reader or a program looks first
    assert doc["status"] == ("abstained" if doc["uncertainty"]["open_world"]["abstain"] else "answered")


def test_the_slot_for_upstream_provenance_exists_and_is_empty_for_step_1(dom):
    assert export(dom)["provenance"]["upstream"] == []


def test_the_research_use_only_sentence_is_the_one_of_the_method_card_and_near_the_top(dom):
    doc = export(dom)
    card = json.loads((ROOT / "web" / "data" / "method_card.json").read_text())
    assert doc["research_use_only"] == card["research_use_only"] and list(doc).index("research_use_only") < 5


def test_the_page_keys_are_not_in_the_engine_result_of_the_python_engine(mini_engine):
    res = mini_engine.analyze(["HP:0001166", "HP:0001083"], [])
    assert not {"format", "schema_version", "provenance", "data_notice", "input"} & set(res)
