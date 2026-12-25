"""Accessibility facts of the page that need no browser and no jsdom (IMP13): sections and their names (F27), the script order, and the network rule for
web/js/a11y.js. They run in CI. What the page does when it runs is tested in tests/js/test_a11y_*.py (jsdom, skipped without it).
"""
from __future__ import annotations

import re
from html.parser import HTMLParser
from pathlib import Path

from test_web_static import script_problems

ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / "web"
GENERIC = {"div", "span", "p", "b", "i", "em", "strong", "small", "li", "dd", "dt", "label", "td", "tr"}  # no role of their own that accepts a name


class Elements(HTMLParser):
    """Every start tag of a page with its attributes and, for headings, its text."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.items: list[dict] = []
        self._open: dict | None = None

    def handle_starttag(self, tag, attrs):
        item = {"tag": tag, "attrs": {k: (v or "") for k, v in attrs}, "text": ""}
        self.items.append(item)
        if re.fullmatch(r"h[1-6]", tag):
            self._open = item

    def handle_endtag(self, tag):
        if self._open is not None and self._open["tag"] == tag:
            self._open = None

    def handle_data(self, data):
        if self._open is not None:
            self._open["text"] += data


def elements(path: Path = WEB / "index.html") -> list[dict]:
    p = Elements()
    p.feed(path.read_text())
    p.close()
    return p.items


def by_id(items: list[dict]) -> dict[str, dict]:
    return {i["attrs"]["id"]: i for i in items if "id" in i["attrs"]}


# ---------------------------------------------------------------- F27
def test_no_generic_element_carries_an_accessible_name_without_a_role():
    """ARIA 1.2 does not allow aria-label or aria-labelledby on an element with no role (a div, span, p ...). The results block was a div with aria-label."""
    bad = [i["tag"] + "#" + i["attrs"].get("id", "") for i in elements()
           if i["tag"] in GENERIC and ("aria-label" in i["attrs"] or "aria-labelledby" in i["attrs"]) and "role" not in i["attrs"]]
    assert bad == []


def test_the_phenotype_panel_is_a_section_named_by_its_heading_and_not_an_aside():
    items = elements()
    ids = by_id(items)
    assert [i for i in items if i["tag"] == "aside"] == []  # the main input form is not complementary content
    panel = next(i for i in items if "panel" in i["attrs"].get("class", "").split() and i["tag"] == "section")
    assert panel["attrs"]["aria-labelledby"] == "terms-title" and "aria-label" not in panel["attrs"]
    assert ids["terms-title"]["tag"] == "h2" and ids["terms-title"]["text"].strip() == "Phenotypes"


def test_the_results_block_is_a_section_named_by_the_results_heading():
    items = elements()
    ids = by_id(items)
    block = ids["results-region"]
    assert block["tag"] == "section" and block["attrs"]["aria-labelledby"] == "results-title" and "aria-label" not in block["attrs"]
    assert block["attrs"].get("tabindex") == "-1"  # the target of Skip to results while no ranking is shown
    assert ids["results-title"]["tag"] == "h2" and ids["results-title"]["text"].strip() == "Results"


def test_every_aria_labelledby_names_an_element_that_exists():
    items = elements()
    ids = by_id(items)
    for i in items:
        for ref in i["attrs"].get("aria-labelledby", "").split():
            assert ref in ids, f"{i['tag']} refers to #{ref}, which is not on the page"
        for ref in i["attrs"].get("aria-describedby", "").split():
            assert ref in ids, f"{i['tag']} is described by #{ref}, which is not on the page"


def test_every_section_of_the_page_has_a_name():
    unnamed = [i["attrs"].get("id", i["attrs"].get("class", "?")) for i in elements()
               if i["tag"] == "section" and not (i["attrs"].get("aria-labelledby") or i["attrs"].get("aria-label"))]
    assert unnamed == []


# ---------------------------------------------------------------- scripts
def test_a11y_js_is_loaded_before_app_js_and_makes_no_network_request():
    html = (WEB / "index.html").read_text()
    scripts = re.findall(r'<script src="(js/[a-z0-9]+\.js)"></script>', html)
    assert scripts == ["js/engine.js", "js/literature.js", "js/firstuse.js", "js/a11y.js", "js/progress.js", "js/app.js"]  # order: IMP12, 13, 19
    assert script_problems((WEB / "js" / "a11y.js").read_text()) == []
