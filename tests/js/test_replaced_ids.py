"""F09: an obsolete or alternate HPO identifier is no longer replaced silently.

The index maps an alternative or obsolete id to the term that replaces it. The page used to store only the current id, so nothing said that
HP:0000018 had become HP:0002839, the engine's own sentence could not fire (the page sent canonical ids), and the export did not record what was
entered. Now the term row names both ids, the analysis is asked with the id that was entered (the engine's sentence reaches the result), the summary
under Results lists the replaced identifiers, and the export records input_id and resolved_id for every term.

Inputs are SYNTHETIC: the mini fixture maps HP:0009999 (alternative id) to HP:0001083 and HP:0000999 (obsolete id) to HP:0001250.
"""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ARACHNODACTYLY, ECTOPIA, SEIZURE = "HP:0001166", "HP:0001083", "HP:0001250"
ECTOPIA_OLD, SEIZURE_OLD = "HP:0009999", "HP:0000999"
ROW_ECTOPIA = "HP:0009999 is an obsolete or alternate identifier, replaced by HP:0001083."
ROW_SEIZURE = "HP:0000999 is an obsolete or alternate identifier, replaced by HP:0001250."


def row(step, term_id):
    return next(t for t in step["terms"] if t["id"] == term_id)


def test_the_term_row_the_summary_and_the_export_name_both_identifiers(dom):
    steps = [{"name": "paste", "text": f"{ECTOPIA_OLD} {SEIZURE_OLD} {ARACHNODACTYLY}", "clear": True, "analysis": True}]
    out = dom("paste_flow", steps=steps, export=True)
    assert out["page_errors"] == []
    (step,) = out["steps"]
    # the term row: the current id as its link and name, the entered id in the note
    assert ROW_ECTOPIA in row(step, ECTOPIA)["text"] and ROW_SEIZURE in row(step, SEIZURE)["text"]
    assert "replaced by" not in row(step, ARACHNODACTYLY)["text"]
    assert row(step, ECTOPIA)["name"] == "Ectopia lentis" and row(step, ECTOPIA)["status"] == "present"
    # the paste line names them too
    assert "Ectopia lentis (HP:0001083, replaces HP:0009999)" in step["status_line"]
    # the engine's own sentence reaches the result, because the analysis was asked with the entered ids
    assert "HP:0009999 was mapped to its current id HP:0001083." in step["status"] and "HP:0000999 was mapped to its current id HP:0001250." in step["status"]
    # the summary lists the replaced identifiers
    summary = step["summary"]["Phenotypes"]
    assert summary.startswith("3 present, 0 absent.")
    assert "Replaced identifiers: HP:0009999 by HP:0001083 (Ectopia lentis); HP:0000999 by HP:0001250 (Seizure)." in summary
    # the export records what was entered and what it became
    export = out["export"]
    keep = ("role", "input_id", "resolved_id", "name", "replaced")  # F14 adds n_diseases, share_of_diseases and uninformative to each row
    assert [{k: t[k] for k in keep} for t in export["input"]["terms"]] == [
        {"role": "present", "input_id": ECTOPIA_OLD, "resolved_id": ECTOPIA, "name": "Ectopia lentis", "replaced": True},
        {"role": "present", "input_id": SEIZURE_OLD, "resolved_id": SEIZURE, "name": "Seizure", "replaced": True},
        {"role": "present", "input_id": ARACHNODACTYLY, "resolved_id": ARACHNODACTYLY, "name": "Arachnodactyly", "replaced": False},
    ]
    assert export["query"]["warnings"][:2] == ["HP:0009999 was mapped to its current id HP:0001083.", "HP:0000999 was mapped to its current id HP:0001250."]
    assert sorted(x["id"] for x in export["query"]["present"]) == sorted([ARACHNODACTYLY, ECTOPIA, SEIZURE])  # the query block holds current ids


def test_asking_with_the_entered_identifier_does_not_change_the_ranking(dom):
    alt = dom("paste_flow", export=True, steps=[{"name": "alt", "text": f"{ECTOPIA_OLD} {ARACHNODACTYLY}", "clear": True, "analysis": True}])["export"]
    canonical = dom("paste_flow", export=True, steps=[{"name": "canonical", "text": f"{ECTOPIA} {ARACHNODACTYLY}", "clear": True, "analysis": True}])["export"]
    assert alt["diseases"] == canonical["diseases"] and alt["genes"] == canonical["genes"]
    assert alt["uncertainty"] == canonical["uncertainty"] and alt["next_phenotypes"] == canonical["next_phenotypes"] and alt["status"] == canonical["status"]
    assert alt["query"]["warnings"] != canonical["query"]["warnings"]  # only the warnings differ
    assert [t["replaced"] for t in canonical["input"]["terms"]] == [False, False]


def test_a_term_chosen_from_the_suggestions_after_typing_an_old_identifier_keeps_it(dom):
    steps = [{"name": "type", "type": "HP:0009999", "clear": True}, {"name": "enter", "key": "Enter"}]
    out = dom("typed_flow", steps=steps)
    typed, entered = out["steps"]
    assert typed["status_line"] == ("HP:0009999 is an obsolete or alternate identifier. It is replaced by Ectopia lentis (HP:0001083), shown below; "
                                    "press Enter to add it.")
    assert "replaces HP:0009999" in typed["options"][0] and typed["active_id"] == "opt-0"
    (term,) = entered["terms"]
    assert term["id"] == ECTOPIA and ROW_ECTOPIA in term["text"]
    assert entered["status_line"] == "Added Ectopia lentis (HP:0001083) as present. HP:0009999 is an obsolete or alternate identifier, replaced by HP:0001083."


def test_terms_added_by_their_current_identifier_are_not_marked_replaced(dom):
    out = dom("paste_flow", export=True, steps=[{"name": "paste", "text": f"{ECTOPIA} {SEIZURE}", "clear": True, "analysis": True}])
    (step,) = out["steps"]
    assert "replaced" not in " ".join(t["text"] for t in step["terms"])
    assert step["summary"]["Phenotypes"] == "2 present, 0 absent."
    assert [t["replaced"] for t in out["export"]["input"]["terms"]] == [False, False]


def test_the_ranking_engine_gives_the_same_ranking_for_the_old_and_the_current_identifier(pure):
    patients = [{"name": "old", "present": [ECTOPIA_OLD, ARACHNODACTYLY], "absent": [SEIZURE_OLD], "options": {}},
                {"name": "current", "present": [ECTOPIA, ARACHNODACTYLY], "absent": [SEIZURE], "options": {}}]
    out = pure("ranking_snapshot", patients=patients)
    for key in ("diseases", "genes", "open_world", "status", "keys"):
        assert out["old"][key] == out["current"][key], key


def test_the_summary_grid_has_a_cell_for_every_row_the_page_writes(dom):
    """Found in a real browser (jsdom has no layout): the Phenotypes row made seven summary rows in a grid built for six, and the seventh row went into a
    third column that the two flexible columns left almost no width, so every value in the summary printed one letter per line."""
    out = dom("paste_flow", steps=[{"name": "paste", "text": f"{ARACHNODACTYLY} {ECTOPIA}", "clear": True, "analysis": True}])
    rows = len(out["steps"][0]["summary"])
    assert rows >= 7 and "Phenotypes" in out["steps"][0]["summary"]
    css = (ROOT / "web" / "css" / "app.css").read_text()
    rule = re.search(r"\n\.summary \{([^}]*)\}", css).group(1)
    columns = int(re.search(r"grid-template-columns:\s*repeat\((\d+),", rule).group(1))
    track_rows = int(re.search(r"grid-template-rows:\s*repeat\((\d+),", rule).group(1))
    assert "grid-auto-flow: column" in rule
    assert columns * track_rows >= rows, f"{rows} summary rows do not fit {columns} columns of {track_rows} rows"
    # the border rules name the rows of the first column and the last row of each column: they must follow the number of rows per column
    assert f".summary > div:nth-child(-n+{track_rows}) {{ border-right: 1px solid" in css
    assert f".summary > div:nth-child({track_rows}), .summary > div:last-child" in css
    assert f".summary > div:nth-child(-n+{track_rows}) {{ border-right: 0; }}" in css  # the single-column rules of narrow screens
