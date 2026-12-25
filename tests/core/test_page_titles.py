"""UX04-09 (INT08): the Analyze view has its own title, the way the other views have.

Before, the first page of the site and the router both used the bare word 'Genoarch', so the browser tab, the history and a screen reader's page-title
announcement did not say which view was open (WCAG 2.4.2 as UX04 cites it; the criterion text was not read here: UNVERIFIED). These tests read the shipped
files only; the jsdom tests in tests/js/test_skip_link.py check what the router sets at run time.
"""
from __future__ import annotations

import re
from pathlib import Path

WEB = Path(__file__).resolve().parents[2] / "web"


def router_titles() -> dict[str, str]:
    app = (WEB / "js" / "app.js").read_text(encoding="utf-8")
    body = re.search(r"const TITLES = \{(.*?)\};", app, re.S).group(1)
    return dict(re.findall(r'(\w+):\s*"([^"]*)"', body))


def page_title(name: str) -> str:
    return re.search(r"<title>(.*?)</title>", (WEB / name).read_text(encoding="utf-8"), re.S).group(1).strip()


def test_the_first_page_and_the_router_give_the_analyze_view_the_same_own_title():
    assert page_title("index.html") == router_titles()["analyze"] == "Analyze | Genoarch"


def test_every_view_of_the_first_page_has_a_distinct_title_that_names_the_view_first():
    titles = router_titles()
    assert set(titles) == {"analyze", "method", "literature", "about", "legal"}
    assert len(set(titles.values())) == len(titles)
    for view, title in titles.items():
        assert title.endswith(" | Genoarch") and title.split(" | ")[0].lower() == view, (view, title)


def test_no_two_pages_of_the_site_share_a_title():
    seen: dict[str, str] = {}
    for page in sorted(WEB.glob("*.html")):
        title = page_title(page.name)
        assert title not in seen, f"{page.name} and {seen[title]} both read {title!r}"
        seen[title] = page.name


# ---------------------------------------------------------------------------------------------- UX04-10: the Cite heading with scripting off
def cite_section() -> str:
    html = (WEB / "index.html").read_text(encoding="utf-8")
    return re.search(r'<section class="cite-box" id="cite-this".*?</section>', html, re.S).group(0)


def test_the_cite_heading_has_a_sentence_under_it_for_a_visitor_without_scripts():
    section = cite_section()
    sentence = re.search(r"<noscript>\s*<p[^>]*>(.*?)</p>\s*</noscript>", section, re.S)
    assert sentence is not None, "UX04-10: the heading stands with nothing under it when scripting is off"
    assert section.index("</h2>") < section.index("<noscript>") < section.index('id="cite-list"')  # under the heading, before the list the script fills
    words = sentence.group(1).split()
    assert len(words) >= 10 and "CITATION.cff" in sentence.group(1)


def test_that_sentence_adds_no_address_no_number_and_no_claim_about_the_science():
    sentence = re.search(r"<noscript>\s*<p[^>]*>(.*?)</p>\s*</noscript>", cite_section(), re.S).group(1)
    assert not re.search(r"https?://|www\.|\d", sentence)  # the release guard keeps addresses to the files it lists; the sentence has no figure to keep in step
