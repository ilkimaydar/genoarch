"""F06 (UX01): one merged empty-state message, a three-step Getting started panel with a worked example whose output is computed here from the repository
fixtures (not typed), a Cite this box whose facts come from the index metadata and NOTICE, and CITATION.cff with the same facts. The DOM tests use jsdom,
not a real browser. No tag and no archive DOI exist: the file and the page say so."""
from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
from genoarch_core.engine import Engine
from genoarch_core.index_io import read_index

ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / "web"
REAL_INDEX = WEB / "data" / "index.json.gz"
REAL_CAL = json.loads((WEB / "data" / "calibration.json").read_text())
MARFAN = ["HP:0001166", "HP:0001083", "HP:0002616", "HP:0001519", "HP:0000545"]  # the example set of the page (made up for the page, not a patient)
MERGED = "Add at least one present phenotype to see a ranking: type a term above, paste identifiers, or choose an example set."


def pct(p: float) -> str:
    return "<0.1%" if p < 0.001 else f"{p * 100:.1f}%" if p < 0.1 else f"{round(p * 100)}%"


def expected_example(index_path) -> str:
    """The sentence the page should show, computed from the index file with the Python engine and the committed calibration (open-world test off)."""
    eng = Engine(read_index(index_path), REAL_CAL)
    r = eng.analyze(MARFAN, [], null_samples=0, top_k=5)
    g, d = r["genes"][0], r["diseases"][0]
    n = len(r["query"]["present"])
    share = pct(r["uncertainty"]["no_known_gene_mass"])
    return (f"Choose the example set “Marfan-like” ({n} HPO terms chosen for this page, not a patient). "
            f"On this index the top gene is {g['symbol']} at {pct(g['posterior'])}, "
            f"the top disease is {d['name']} ({d['id']}) at {pct(d['posterior'])}, and {share} of the disease probability "
            "sits on diseases with no linked gene.")


def notice_citation() -> str:
    text = re.sub(r"\s+", " ", (ROOT / "NOTICE").read_text())
    return re.search(r"(Gargano MA, Matentzoglu N.*?record read 2026-11-29\))\.", text).group(1) + "."


# ------------------------------------------------------------------ one empty-state message
def test_the_empty_state_is_one_message_in_one_place(dom):
    out = dom("getting_started_flow")
    assert out["page_errors"] == [] and out["term_empty_exists"] is False
    for state in (out["boot"], out["after_clear"]):
        assert state["status"] == MERGED and state["status_hidden"] is False and state["results_hidden"] is True
        assert state["empty_messages"] == ["status"]  # one visible element carries the sentence
    assert "term-empty" not in (WEB / "index.html").read_text() and "term-empty" not in (WEB / "js" / "app.js").read_text()
    assert (WEB / "js" / "app.js").read_text().count(MERGED) == 1


# ------------------------------------------------------------------ Getting started
def test_the_panel_has_three_steps_and_shows_only_while_no_result_is_shown(dom):
    out = dom("getting_started_flow")
    assert len(out["boot"]["steps"]) == 3
    assert [s.split(".")[0] for s in out["boot"]["steps"]] == ["Add phenotypes", "Read the ranking", "Check and cite"]
    assert out["boot"]["panel_hidden"] is False
    assert out["after_example"]["panel_hidden"] is True and out["after_example"]["results_hidden"] is False
    assert out["after_clear"]["panel_hidden"] is False


def test_the_worked_example_output_equals_what_the_engine_computes_from_the_mini_fixture(dom, mini_index):
    out = dom("getting_started_flow")
    expected = expected_example(mini_index)
    assert out["boot"]["example"].startswith(expected), (out["boot"]["example"], expected)
    assert out["boot"]["example_button"] == [{"key": "marfan", "tag": "BUTTON", "type": "button", "text": "Choose “Marfan-like”"}]


def test_the_worked_example_output_equals_what_the_engine_computes_from_the_committed_index(dom):
    if not REAL_INDEX.exists():
        pytest.skip("real index not built (run make index)")
    out = dom("getting_started_flow", indexPath=str(REAL_INDEX))
    expected = expected_example(REAL_INDEX)
    assert out["boot"]["example"].startswith(expected), (out["boot"]["example"], expected)
    assert "FBN1" in expected  # the committed index gives FBN1 as the top gene of the Marfan-like set


# ------------------------------------------------------------------ Cite this
def test_the_cite_box_reads_the_version_the_releases_and_the_hpo_paper_from_the_right_places(dom, mini_kb):
    out = dom("getting_started_flow")
    cite = out["cite"]
    assert cite["heading"] == "Cite this" and cite["section_id"] == "cite-this" and cite["inside_analyze"] is True
    version = re.search(r'^version = "([^"]+)"', (ROOT / "pyproject.toml").read_text(), re.M).group(1)
    meta = mini_kb.meta
    software, data, paper = cite["items"]
    assert software.startswith(f"Software: Genoarch {version}, research use only, source code and issue tracker at "
                               "https://github.com/ilkimaydar/genoarch (MIT licence).")
    assert "No archived release with a DOI exists yet" in software and "ARCHIVE_DOI" not in software
    assert data == (f"Data: the index in this page is derived from the Human Phenotype Ontology, ontology release {meta['ontology_version']}, "
                    f"annotation release {meta['annotation_header']['version']} (read from the index).")
    assert paper == "Human Phenotype Ontology paper: " + notice_citation()  # the citation exactly as NOTICE words it


def test_the_cite_box_names_the_releases_of_the_committed_index(dom):
    if not REAL_INDEX.exists():
        pytest.skip("real index not built (run make index)")
    meta = read_index(REAL_INDEX).meta
    out = dom("getting_started_flow", indexPath=str(REAL_INDEX))
    line = out["cite"]["items"][1]
    assert f"ontology release {meta['ontology_version']}, annotation release {meta['annotation_header']['version']} (read from the index)." in line


def test_citation_cff_carries_the_same_facts_and_the_owner_placeholders():
    cff = (ROOT / "CITATION.cff").read_text()
    version = re.search(r'^version = "([^"]+)"', (ROOT / "pyproject.toml").read_text(), re.M).group(1)
    assert re.search(r"^cff-version: 1\.2\.0$", cff, re.M) and re.search(r"^type: software$", cff, re.M)
    assert re.search(rf'^version: "?{re.escape(version)}"?$', cff, re.M) and "license: MIT" in cff
    assert 'repository-code: "https://github.com/ilkimaydar/genoarch"' in cff
    assert "# ARCHIVE_DOI_TO_BE_ADDED" in cff and "# RELEASE_TAG_TO_BE_ADDED" in cff
    assert not re.search(r"^(doi|date-released|commit):", cff, re.M)  # nothing is invented for the software itself: it has no DOI, date or tag yet
    assert 'doi: "10.1093/nar/gkad1005"' in cff and 'title: "The Human Phenotype Ontology in 2024: phenotypes around the world"' in cff
    assert "ontology release 2026-09-01 and annotation release 2026-09-02" in cff
    notice = re.sub(r"\s+", " ", (ROOT / "NOTICE").read_text())
    assert "doi:10.1093/nar/gkad1005 (PubMed 37953324, record read 2026-11-29)" in notice and "PubMed 37953324" in cff
    assert not re.search(r"[\w.+-]+@[\w-]+\.[\w.]+", cff)  # no e-mail address or other personal identifier
