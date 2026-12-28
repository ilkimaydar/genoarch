"""F17 and F18: the public licence and citation text.

F17: the public licence text says the index is derived from a named HPO release, never that HPO files are "used unchanged".

The sentence "derived from HPO release <version>; see Data card" takes its version from the index metadata. It is in the method card (built by
scripts/build_static.py from core/genoarch_core/method_card.py), on the Legal page and in the export (the export is tested in tests/js/test_data_notice.py).
"""
from __future__ import annotations

import json
import re
from html.parser import HTMLParser
from pathlib import Path

from genoarch_core.method_card import method_card

ROOT = Path(__file__).resolve().parents[2]
PUBLIC_TEXT = [ROOT / "web" / "data" / "method_card.json", ROOT / "core" / "genoarch_core" / "method_card.py", ROOT / "web" / "index.html",
               ROOT / "web" / "js" / "app.js", ROOT / "docs" / "MODEL_CARD.md"]


def test_the_license_field_names_the_release_from_the_index_metadata(mini_engine, real_engine):
    for engine in (mini_engine, real_engine):
        version = engine.kb.meta["ontology_version"]
        card = method_card(engine)
        assert f"derived from HPO release {version}; see Data card" in card["license"]
        assert card["license"].startswith("Code: MIT (see LICENSE); the MIT licence covers the source code only.")


def test_the_committed_method_card_carries_the_sentence_with_the_real_index_version(real_engine):
    committed = json.loads((ROOT / "web" / "data" / "method_card.json").read_text())
    version = real_engine.kb.meta["ontology_version"]
    assert f"derived from HPO release {version}; see Data card" in committed["license"]
    assert committed["data"]["hpo_ontology_version"] == version


class Text(HTMLParser):
    """Text of the element with a given id (void-free markup only)."""

    def __init__(self, element_id: str) -> None:
        super().__init__(convert_charrefs=True)
        self.element_id, self.depth, self.parts = element_id, 0, []

    def handle_starttag(self, tag, attrs):
        if self.depth:
            self.depth += 1
        elif dict(attrs).get("id") == self.element_id:
            self.depth = 1

    def handle_endtag(self, tag):
        if self.depth:
            self.depth -= 1

    def handle_data(self, data):
        if self.depth:
            self.parts.append(data)


def element_text(html: str, element_id: str) -> str:
    parser = Text(element_id)
    parser.feed(html)
    return re.sub(r"\s+", " ", "".join(parser.parts)).strip()


def test_the_legal_page_carries_the_same_sentence_with_the_real_index_version(real_engine):
    legal = element_text((ROOT / "web" / "index.html").read_text(), "legal-derived")
    assert f"derived from HPO release {real_engine.kb.meta['ontology_version']}; see Data card" in legal


def test_no_public_text_claims_that_hpo_files_are_used_unchanged():
    for path in PUBLIC_TEXT:
        assert not re.search(r"used unchanged", path.read_text(), re.I), path.name


# ---------------------------------------------------------------- F18: the HPO statement and citation, as NOTICE gives them
def notice_texts() -> tuple[str, str]:
    """The HPO statement and the citation from NOTICE, whitespace normalised (NOTICE wraps its lines)."""
    flat = re.sub(r"\s+", " ", (ROOT / "NOTICE").read_text())
    statement = re.search(r"This product uses the Human Phenotype Ontology \(.*?\)\. Find out more at \S+", flat)
    citation = re.search(r"Gargano MA, .*?\(PubMed \d+, record read [\d-]+\)\.", flat)
    assert statement and citation
    return statement.group(0), citation.group(0)


def test_the_legal_page_prints_the_notice_statement_and_citation_verbatim():
    statement, citation = notice_texts()
    html = (ROOT / "web" / "index.html").read_text()
    assert element_text(html, "legal-hpo-statement") == statement
    assert element_text(html, "legal-hpo-citation") == citation


def test_the_statement_names_the_releases_of_the_index_that_ships(real_engine):
    statement, _ = notice_texts()
    meta = real_engine.kb.meta
    assert f"ontology release {meta['ontology_version']}, annotation release {meta['annotation_header']['version']})" in statement


def test_the_page_prints_the_notice_citation_and_no_other_hpo_citation():
    # UX01 lists three HPO papers; which one is current is the owner's check (the page follows NOTICE). None of the other two is printed.
    html = (ROOT / "web" / "index.html").read_text() + (ROOT / "web" / "js" / "app.js").read_text()
    assert "gkad1005" in html and "37953324" in html
    assert "gkw1039" not in html and "gkt1026" not in html
