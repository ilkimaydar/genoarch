"""UX03-06: the 'Preview built' status, and the intake page's own sentence that no analysis step reads its saved file.

The roadmap said that only Step 1 has code to run, while the integrated site links a structure viewer and ships an intake page. The new
status says what those are: built and tested on a local branch, not deployed. Added by INT06 (CLOSE03: no test guarded the wording).
"""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "web" / "data" / "roadmap.json"
README = ROOT / "README.md"
INTAKE = ROOT / "web" / "intake.html"

# Items that carry the status. Change this set only together with a built preview of that item (same tripwire as BUILT_IDS in test_roadmap.py).
PREVIEW_IDS = {"F1", "10", "19"}  # case intake (the intake page), structure and binding site (the viewer), intake triage (the page's triage)
INTAKE_SENTENCE = "No analysis step reads the saved file yet: the Step 1 page and the API do not accept it."


def doc() -> dict:
    return json.loads(DATA.read_text(encoding="utf-8"))


def test_the_preview_built_status_is_defined_with_its_meaning() -> None:
    statuses = {s["id"]: s["meaning"] for s in doc()["statuses"]}
    assert list(statuses) == ["Built", "Preview built", "Specified", "Planned"]
    meaning = statuses["Preview built"]
    assert "local branch" in meaning and "not deployed" in meaning and "not part of a release" in meaning


def test_exactly_the_structure_and_intake_rows_carry_it_and_say_what_exists() -> None:
    rows = {r["id"]: r for r in doc()["rows"]}
    assert {i for i, r in rows.items() if r["status"] == "Preview built"} == PREVIEW_IDS
    for item_id in PREVIEW_IDS:
        r = rows[item_id]
        assert r["status_detail"].strip(), item_id  # the row says what part is built
        assert "local branch" in r["note"] and "not deployed" in r["note"], item_id
        assert r["spec"] and r["spec_file"] and isinstance(r["tasks"], int), item_id  # the specification still exists
        assert "Built" not in json.dumps(r), item_id  # only Step 1 is Built
    assert "no analysis step reads its saved file" in rows["F1"]["note"]


def test_the_caveat_no_longer_says_that_nothing_but_step_1_has_code() -> None:
    caveat = doc()["caveat"]
    assert "preview" in caveat and "not deployed" in caveat and "local branch" in caveat
    assert "Only part of Step 1 exists today" in caveat  # the released site still holds only that part


def test_the_readme_table_shows_the_status_and_the_counts() -> None:
    text = README.read_text(encoding="utf-8")
    assert "39 items: 1 built, 3 preview built, 28 specified, 7 planned." in text
    for item_id in PREVIEW_IDS:
        row = next(line for line in text.splitlines() if re.match(rf"\| {re.escape(item_id)} \|", line))
        assert "| Preview built (" in row, row
    assert "* **Preview built**: " in text  # the legend under the tables


def test_the_intake_lede_keeps_its_sentence() -> None:
    html = re.sub(r"\s+", " ", INTAKE.read_text(encoding="utf-8"))
    lede = re.search(r'<p class="lede">(.*?)</p>', html).group(1)
    assert lede.endswith(INTAKE_SENTENCE), lede
    assert "Everything stays in this browser tab" in lede  # the sentence before it stays too


def test_the_intake_check_fails_when_the_sentence_is_dropped() -> None:
    html = INTAKE.read_text(encoding="utf-8")
    trimmed = html.replace(" " + INTAKE_SENTENCE, "")
    assert trimmed != html
    assert not re.search(r'<p class="lede">(.*?)</p>', trimmed).group(1).endswith(INTAKE_SENTENCE)
