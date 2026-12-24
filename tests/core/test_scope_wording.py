"""SCOPE02 wording tests (006, 007, 010, 011): the ranking table is named for what it does and the drug-discovery sentence says what is and is not planned.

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
