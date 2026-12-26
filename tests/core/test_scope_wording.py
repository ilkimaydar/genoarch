"""SCOPE02 wording tests (006, 007, 010, 011): the ranking table is named for what it does and the drug-discovery sentence says what is and is not planned.
SCOPE03 residue tests (004): the old noun for the table is gone from the four places that kept it, and the route name stays an identifier.

Each test fails on r6, where the table was named 'Phenotypes to examine next', the README said 'phenotypes worth examining next' and the scope sentence read
'extend through computational drug-discovery planning'. The files read are the shipped ones: the pages and data under web/, the README and the docs
(not the notes under docs/impl, which record what earlier agents saw).
"""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
README = ROOT / "README.md"
INDEX = ROOT / "web" / "index.html"
ROADMAP = ROOT / "web" / "data" / "roadmap.json"

TABLE_NAME = "Terms that would most change the ranking"
HYPOTHESIS = "research hypothesis, not an examination order"
WILL_EXTEND = "existing-compound and repurposing hypotheses from public data"
REFUSAL = "designs no compounds, discovers no drugs and gives no clinical advice"


def flat(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", text)).strip()


def shipped_files() -> list[Path]:
    out: list[Path] = [README]
    out += sorted((ROOT / "web").glob("*.html"))
    out += sorted((ROOT / "web" / "js").glob("*.js"))
    out += [ROOT / "web" / "data" / "roadmap.json", ROOT / "web" / "data" / "method_card.json"]
    out += sorted((ROOT / "docs").glob("*.md"))
    out += [ROOT / "api" / "genoarch_api" / "main.py", ROOT / "core" / "genoarch_core" / "method_card.py"]
    return [p for p in out if p.is_file()]


def hits(pattern: str) -> list[str]:
    rx = re.compile(pattern, re.I)
    return [f"{p.relative_to(ROOT)}: {m.group(0)}" for p in shipped_files() for m in rx.finditer(flat(p.read_text(encoding="utf-8")))]


def sentences(text: str) -> list[str]:
    return re.split(r"(?<=[.!?])\s+", flat(text))


# ---- SCOPE02-006: the table on the page and its wording elsewhere
def test_006_the_old_table_name_is_gone_from_every_shipped_file():
    assert hits(r"phenotypes? to examine next|what to examine|next phenotypes to examine") == []


def test_006_the_page_names_the_table_and_says_once_that_it_is_a_hypothesis():
    html = INDEX.read_text(encoding="utf-8")
    assert f'<h2 id="next-title">{TABLE_NAME}</h2>' in html
    assert f'aria-label="{TABLE_NAME} table"' in html
    assert f"(see {TABLE_NAME})" in html  # the refusal sentence points at the renamed table
    text = flat(html)
    assert text.count(HYPOTHESIS) == 1
    assert "This is a research hypothesis, not an examination order." in text


def test_006_the_method_card_and_the_api_do_not_tell_anyone_what_to_examine():
    card = json.loads((ROOT / "web" / "data" / "method_card.json").read_text(encoding="utf-8"))
    assert "the terms that would most change the ranking" in card["intended_use"]
    assert "examine" not in card["intended_use"]
    api = (ROOT / "api" / "genoarch_api" / "main.py").read_text(encoding="utf-8")
    assert "Terms that would most change the ranking" in api and HYPOTHESIS in api


# ---- SCOPE02-007: the README
def test_007_the_readme_words_are_gone_from_every_shipped_file():
    assert hits(r"examin(?:e|ing) next|worth examining") == []


def test_007_the_readme_names_the_table_and_says_once_that_it_is_a_hypothesis():
    raw = README.read_text(encoding="utf-8")
    text = flat(raw)
    assert text.count(HYPOTHESIS) == 1
    assert f"the terms that would most change the ranking (a {HYPOTHESIS})" in text
    assert f"| {TABLE_NAME} |" in raw


# ---- SCOPE02-010: the README scope sentence (and the roadmap data that carries the same sentence)
def _scope_sentence_ok(name: str, text: str) -> None:
    parts = sentences(text)
    at = [i for i, s in enumerate(parts) if WILL_EXTEND in s]
    assert len(at) == 1, f"{name}: the extension sentence appears {len(at)} times"
    assert REFUSAL in " ".join(parts[at[0] : at[0] + 2]), f"{name}: the refusal is not in the same sentence or the next"
    assert "drug-discovery planning" not in parts[at[0]], f"{name}: the old name for the extension is back"


def test_010_the_readme_extends_to_existing_compounds_and_refuses_design():
    _scope_sentence_ok("README.md", README.read_text(encoding="utf-8"))


def test_010_the_roadmap_data_says_the_same():
    _scope_sentence_ok("web/data/roadmap.json", json.loads(ROADMAP.read_text(encoding="utf-8"))["scope"])


def test_010_the_old_extension_wording_is_gone_from_the_readme_and_the_roadmap_data():
    rx = re.compile(r"extend (?:through|into) computational drug-discovery planning", re.I)
    assert not rx.search(flat(README.read_text(encoding="utf-8"))) and not rx.search(flat(ROADMAP.read_text(encoding="utf-8")))


# ---- SCOPE02-011: the About page
def test_011_the_about_page_extends_to_existing_compounds_and_refuses_design():
    _scope_sentence_ok("web/index.html", INDEX.read_text(encoding="utf-8"))


def test_011_the_old_extension_wording_is_gone_from_every_shipped_file():
    assert hits(r"extend (?:through|into) computational drug-discovery planning") == []


# ---- SCOPE03-004: the page description, the README summary, the API description and the method-view heading no longer say next-phenotype suggestions
# (the generated roadmap row of step 1 and a few other files still do: tracker row FIX11A-T01; only the four places of the finding are held here)
API_MAIN = ROOT / "api" / "genoarch_api" / "main.py"
APP_JS = ROOT / "web" / "js" / "app.js"
OLD_NOUN = re.compile(r"next(?:-best)?[- ]phenotype suggestions", re.I)
NEW_NOUN = "the terms that would most change the ranking (a research hypothesis)"


def test_004_the_old_noun_is_gone_from_the_four_places_and_the_new_words_stand():
    html = re.sub(r"\s+", " ", INDEX.read_text(encoding="utf-8"))
    meta = re.search(r'<meta name="description" content="([^"]*)"', html)
    assert meta and f"with a model confidence, an abstain signal, {NEW_NOUN} and gene hypotheses." in meta.group(1)
    summary = flat(README.read_text(encoding="utf-8").split("**Only part of the first step exists today.**", 1)[1].split("\n\n", 1)[0])
    assert f"with a model confidence, an abstain flag, {NEW_NOUN} and gene hypotheses." in summary
    api = re.sub(r'"\s+"', "", API_MAIN.read_text(encoding="utf-8"))  # joins the adjacent string literals of the description
    assert "with a model confidence, the terms that would most change the ranking (a research hypothesis) and gene-association hypotheses." in api
    js = APP_JS.read_text(encoding="utf-8")
    assert "<h3>Terms that would most change the ranking</h3>" in js
    for name, text in (("web/index.html", html), ("README.md summary", summary), ("api/genoarch_api/main.py", api), ("web/js/app.js", js)):
        assert not OLD_NOUN.search(text), name


def test_004_the_route_name_stays_an_identifier():
    assert '@app.post("/next-phenotypes"' in API_MAIN.read_text(encoding="utf-8")

