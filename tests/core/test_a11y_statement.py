"""F30: the accessibility statement exists, says what was not tested, claims no conformance, and is linked from the footer of the page."""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DOC = (ROOT / "docs" / "ACCESSIBILITY.md").read_text()
FLAT = " ".join(DOC.split())  # line wraps must not hide a phrase
HTML = (ROOT / "web" / "index.html").read_text()


def test_the_statement_has_the_sections_the_finding_asks_for():
    for heading in ("## What was tested, and how", "## Not tested", "## Known gaps", "## Reporting a problem"):
        assert heading in DOC
    assert len(DOC.split()) < 1300  # short


def test_the_statement_says_what_was_not_tested_and_names_the_assistive_technology_not_used():
    not_tested = DOC.split("## Not tested", 1)[1].split("## Known gaps", 1)[0]
    for name in ("NVDA", "JAWS", "VoiceOver", "TalkBack", "Firefox", "Safari", "axe-core"):
        assert name in not_tested, name
    assert "No screen reader was used" in not_tested


def test_the_statement_claims_no_conformance():
    assert "does not claim conformance" in DOC
    claims = ("fully accessible", "is accessible to all", "is compliant", "are compliant", "conforms to", "meets WCAG", "AA compliant", "certified")
    for phrase in claims:
        assert phrase not in FLAT, phrase
    assert not re.search(r"\b(meets|satisfies|passes|complies with|conforms to) (WCAG|Level A|the spacing exception)", FLAT, re.I)


def test_the_footer_links_to_the_statement_in_the_same_form_as_the_data_card_link():
    footer = HTML.split('<footer class="footer">', 1)[1]
    assert re.search(r'<a href="https://github\.com/ilkimaydar/genoarch/blob/main/docs/ACCESSIBILITY\.md">Accessibility statement</a>', footer)
    assert re.search(r'<a href="https://github\.com/ilkimaydar/genoarch/blob/main/docs/DATA_CARD\.md">Data card</a>', footer)


def test_the_statement_names_no_person_and_no_address():
    assert not re.search(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", DOC)
    assert "genoarch.ai" not in DOC.lower()
