"""SCOPE02 wording tests (006, 007, 010, 011): the ranking table is named for what it does and the drug-discovery sentence says what is and is not planned.
SCOPE03 residue tests (004): the old noun for the table is gone from the four places that kept it, and the route name stays an identifier.
VER33D-003: the same noun is also gone from the roadmap data row of step 1 and the README row built from it, the text of the public Hugging Face README,
two docs and the engine file, wrapped phrases included (CHANGELOG.md is history and keeps the old words).

Each test fails on r6, where the table was named 'Phenotypes to examine next', the README said 'phenotypes worth examining next' and the scope sentence read
'extend through computational drug-discovery planning'. The files read are the shipped ones: the pages and data under web/, the README and the docs
(not the notes under docs/impl, which record what earlier agents saw).
"""
from __future__ import annotations

import ast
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
# (VER33D-003 holds the other places further down: the roadmap row of step 1 and the README row built from it, the Hugging Face README text,
# two docs and the engine file)
API_MAIN = ROOT / "api" / "genoarch_api" / "main.py"
APP_JS = ROOT / "web" / "js" / "app.js"
# a hyphen or any white space (a line break included) between the words, so that a phrase that wraps over two lines is found too
OLD_NOUN = re.compile(r"next(?:[-\s]+best)?[-\s]+phenotype\s+suggestions", re.I)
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


# ---- VER33D-003: the noun is gone from the other places too (roadmap data row and the README row built from it, the Hugging Face README text,
# two docs, the engine file)
ENGINE = ROOT / "core" / "genoarch_core" / "engine.py"
BUILD_STATIC = ROOT / "scripts" / "build_static.py"
MODEL_CARD = ROOT / "docs" / "MODEL_CARD.md"
EVALUATION = ROOT / "docs" / "EVALUATION.md"
STEP1_ROW = "| 1 | Deep phenotyping and candidate prioritization |"
EVALUATION_ANCHOR = "The simulation reported in the Model card ran with the case's own paper in the index"  # the list item that names the ranking table
STAND = NEW_NOUN.removeprefix("the ")  # a label may start the phrase with a capital and no article


def squash(text: str) -> str:
    return re.sub(r"\s+", " ", text)


def module_string(path: Path, name: str) -> str:
    """The value of a module-level string constant (the parser joins adjacent literals)."""
    for node in ast.parse(path.read_text(encoding="utf-8")).body:
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == name for t in node.targets):
            return ast.literal_eval(node.value)
    raise AssertionError(f"{name} is not a module-level constant of {path.name}")


def places() -> list[tuple[str, str, str]]:
    """(place, the whole text that must not hold the old noun, the part that must hold the new words); every text is read with its line breaks squashed."""
    readme = squash(README.read_text(encoding="utf-8"))
    roadmap = ROADMAP.read_text(encoding="utf-8")
    step1 = next(r for r in json.loads(roadmap)["rows"] if r["id"] == "1")["note"]
    card = MODEL_CARD.read_text(encoding="utf-8")
    summary = card.split("## Summary", 1)[1].split("## Intended use", 1)[0]
    engine = ENGINE.read_text(encoding="utf-8")
    space_card = module_string(BUILD_STATIC, "HF_README")
    evaluation = squash(EVALUATION.read_text(encoding="utf-8"))
    at = evaluation.index(EVALUATION_ANCHOR)
    return [
        ("web/data/roadmap.json (note of step 1)", squash(roadmap), squash(step1)),
        ("README.md (row of step 1)", readme, squash(next(ln for ln in README.read_text(encoding="utf-8").splitlines() if ln.startswith(STEP1_ROW)))),
        ("scripts/build_static.py (HF_README)", squash(space_card), squash(space_card)),
        ("docs/MODEL_CARD.md (summary)", squash(card), squash(summary)),
        ("docs/EVALUATION.md (label of the list item)", evaluation, evaluation[max(0, at - 120):at]),
        ("core/genoarch_core/engine.py (module docstring)", squash(engine), squash(ast.get_docstring(ast.parse(engine)) or "")),
    ]


def test_033d003_the_old_noun_is_gone_from_the_roadmap_row_the_readme_the_space_card_two_docs_and_the_engine_file():
    for place, whole, _ in places():
        assert not OLD_NOUN.search(whole), place


def test_033d003_the_new_words_stand_in_each_of_those_places():
    for place, _, part in places():
        assert STAND in part.lower(), place


def test_033d003_the_old_noun_is_found_when_it_wraps_over_two_lines():
    wrapped_forms = (
        "next-phenotype suggestions",
        "next-phenotype\nsuggestions",
        "next-best-phenotype\n    suggestions",
        "Next-phenotype\n  suggestions",
        "next\nphenotype suggestions",
    )
    for wrapped in wrapped_forms:
        assert OLD_NOUN.search(wrapped), repr(wrapped)
    assert not OLD_NOUN.search(NEW_NOUN) and not OLD_NOUN.search("next-best phenotypes by expected information gain")
