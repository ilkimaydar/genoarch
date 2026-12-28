"""Rendering: JSON, Markdown and HTML are deterministic, have the eight section titles, the notice at top and bottom, escape every dynamic string,
and match the goldens."""

from __future__ import annotations

import base64
import hashlib
import html
import json
import re
from html.parser import HTMLParser

import pytest
from genoarch_report import (
    RUO_NOTICE,
    SECTION_ORDER,
    build_cards,
    build_report,
    built_cards,
    card_gaps,
    card_refs,
    extract_block,
    parse_card_inputs,
    render,
    render_html,
    render_json,
    render_markdown,
    surface_report_appendix,
    surface_step_view,
    verify_surface,
)
from genoarch_report.constants import FORBIDDEN_HEADINGS
from genoarch_report.examples import check_examples
from genoarch_report.render import CSS, build_sections, csp_for_style, md_escape
from genoarch_report.templates import TemplateError

from ._helpers import EXAMPLES, built, dump, envelope, load_card_inputs, load_input

HOSTILE = [
    "<script>alert(1)</script>",
    "[click](javascript:alert(1))",
    "| a | b |",
    "# not a heading",
    "**bold** _em_ `code`",
    "line one\n# line two",
    "![img](http://example.invalid/x.png)",
    '"><img src=x onerror=alert(1)>',
    "- item\n- item two",
    "&lt;already&gt; &amp;",
]
VOID = {"meta", "br", "hr", "img", "input", "link"}


class Balance(HTMLParser):
    """Checks that every non-void tag is closed in order."""

    def __init__(self):
        super().__init__()
        self.stack, self.errors, self.tags = [], [], []

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))
        if tag not in VOID:
            self.stack.append(tag)

    def handle_endtag(self, tag):
        if not self.stack or self.stack.pop() != tag:
            self.errors.append(tag)


def parse(page):
    parser = Balance()
    parser.feed(page)
    parser.close()
    return parser


def cards_and_report():
    results = build_cards(parse_card_inputs(load_card_inputs()))
    report = build_report(load_input(), card_refs=card_refs(results), card_gaps=card_gaps(results))
    return report, built_cards(results)


def hostile_input(text):
    raw = load_input()
    raw["signoffs"][0]["reviewer"]["display_name"] = text
    envelope(raw, "S06")["payload"]["verdicts"][1]["abstentions"][0]["message"] = text
    return raw


# ---------------------------------------------------------------------------------------------------------------------------------------- shape
def test_rendering_is_deterministic_in_every_format():
    report, cards = cards_and_report()
    for fmt in ("json", "md", "html"):
        assert render(report, fmt, cards) == render(report, fmt, cards)


def test_markdown_has_one_title_and_exactly_the_eight_section_headings_in_order():
    md = render_markdown(built())
    assert [m for m in re.findall(r"^# (.+)$", md, re.M)] == ["Research findings report"]
    assert re.findall(r"^## (.+)$", md, re.M) == list(SECTION_ORDER)
    assert not {h.lower() for h in re.findall(r"^#{1,6} (.+)$", md, re.M)} & {h.lower() for h in FORBIDDEN_HEADINGS}


def test_html_has_one_h1_and_the_eight_h2_titles_in_order_landmarks_and_captioned_tables():
    page = render_html(built())
    parsed = parse(page)
    assert parsed.errors == [] and parsed.stack == []
    assert re.findall(r"<h1>(.+?)</h1>", page) == ["Research findings report"]
    assert [html.unescape(t) for t in re.findall(r"<h2 id=\"sec\d\">(.+?)</h2>", page)] == list(SECTION_ORDER)
    names = [t for t, _ in parsed.tags]
    assert {"main", "header", "footer", "section", "caption", "thead", "th"} <= set(names)
    assert names.count("table") == names.count("caption") and names.count("table") >= 8
    assert all(attrs.get("scope") == "col" for tag, attrs in parsed.tags if tag == "th")
    assert 'lang="en"' in page and "<title>" in page


def test_the_notice_opens_and_closes_every_rendering():
    report = built()
    md = render_markdown(report)
    first, last = RUO_NOTICE.split("\n\n")[0], RUO_NOTICE.split("\n\n")[-1]
    assert md.startswith(f"> **{first}**") and md.rstrip().endswith(md_escape(last))
    page = render_html(report)
    assert page.index("RESEARCH USE ONLY") < page.index("<main") and page.rindex("RESEARCH USE ONLY") > page.index("</main>")
    assert page.count("RESEARCH USE ONLY") >= 2
    assert "@media print" in CSS and ".print-banner" in CSS and "Research use only. Not for clinical use." in page


def test_json_is_canonical_sorted_lf_with_one_final_newline_and_the_note_is_a_top_level_label():
    report = built()
    text = render_json(report)
    assert text.endswith("}\n") and not text.endswith("\n\n") and "\r" not in text
    assert json.loads(text) == dump(report)
    assert list(json.loads(text)) == sorted(json.loads(text))
    noted = json.loads(render_json(report, "a note"))
    assert noted["_label"] == "a note" and {k: v for k, v in noted.items() if k != "_label"} == dump(report)


def test_the_synthetic_label_travels_with_every_rendering():
    raw = load_input()
    report = build_report(raw)
    note = raw["_label"]
    assert note.startswith("SYNTHETIC EXAMPLE")
    assert json.loads(render(report, "json", note=note))["_label"] == note
    assert md_escape(note) in render(report, "md", note=note)
    assert html.escape(note, quote=True) in render(report, "html", note=note)


def test_the_phenopacket_fragment_is_in_the_json_and_not_printed_in_the_documents():
    report = built()
    assert "phenopacket_interpretations" in render_json(report)
    assert "phenopacket" not in render_markdown(report).lower() and "phenopacket" not in render_html(report).lower()


def test_an_unknown_format_and_an_unknown_template_version_are_errors():
    with pytest.raises(ValueError):
        render(built(), "pdf")
    stored = dump(built())
    stored["methods"]["template_set"]["version"] = "99"
    with pytest.raises(TemplateError):
        render_markdown(stored)


def test_a_stored_report_renders_with_the_wording_of_its_own_template_version_not_the_newest():
    stored = dump(built())
    assert stored["methods"]["template_set"]["version"] == "1"
    assert "Run status" in render_markdown(stored) and render_markdown(stored) == render_markdown(built())


# -------------------------------------------------------------------------------------------------------------------------------------- escaping
@pytest.mark.parametrize("text", HOSTILE)
def test_markdown_escapes_every_dynamic_string(text):
    report = build_report(hostile_input(text))
    md = render_markdown(report)
    assert md_escape(text) in md
    assert not re.search(r"(?<!\\)<", md) and not re.search(r"(?<!\\)\]\(", md) and not re.search(r"(?<!\\)!\[", md)  # no markup survives unescaped
    assert not re.search(r"^# (not a heading|line two)", md, re.M) and not re.search(r"^- item", md, re.M)
    assert "\n# " not in md.split("# Research findings report")[1].replace("\n## ", "\n")  # no heading was injected by a dynamic string


@pytest.mark.parametrize("text", HOSTILE)
def test_html_escapes_every_dynamic_string_and_stays_well_formed(text):
    report = build_report(hostile_input(text))
    page = render_html(report)
    parsed = parse(page)
    assert parsed.errors == [] and parsed.stack == []
    assert html.escape(text, quote=True) in page
    assert "<script" not in page and "<img" not in page
    assert {t for t, _ in parsed.tags}.isdisjoint({"script", "img", "iframe", "object", "embed", "link", "form", "base"})
    assert not any(name.startswith("on") for _, attrs in parsed.tags for name in attrs)  # no event-handler attribute was created by the text


def test_html_loads_nothing_from_anywhere():
    page = render_html(cards_and_report()[0], cards_and_report()[1])
    assert not re.search(r"https?://|//cdn|@import|url\(|<link|<script|<img|<iframe|<object|<embed|<form|<base|srcset|src=", page)
    assert not re.search(r"\son[a-z]+=", page)
    tags = {t for t, _ in parse(page).tags}
    assert tags.isdisjoint({"script", "link", "img", "iframe", "object", "embed", "form", "base"})


def test_the_content_security_policy_names_only_the_hash_of_the_one_inline_stylesheet():
    page = render_html(built())
    meta = html.unescape(re.search(r'<meta http-equiv="Content-Security-Policy" content="([^"]+)"', page).group(1))
    style = re.search(r"<style>(.*?)</style>", page, re.S).group(1)
    digest = base64.b64encode(hashlib.sha256(style.encode("utf-8")).digest()).decode("ascii")
    assert f"style-src 'sha256-{digest}'" in meta and meta == csp_for_style(CSS) and style == CSS
    assert "default-src 'none'" in meta and "unsafe-inline" not in meta and "script-src" not in meta
    assert page.count("<style>") == 1


def test_md_escape_neutralises_markup_and_list_markers():
    assert md_escape("<b>x</b>") == "\\<b\\>x\\</b\\>"
    assert md_escape("a | b") == "a \\| b"
    assert md_escape("- item") == "\\- item" and md_escape("1. item") == "1\\. item"
    assert md_escape("a\nb") == "a b"


# ------------------------------------------------------------------------------------------------------------------------------------- sections
def test_the_sections_come_from_one_structure_that_both_documents_use():
    report = built()
    sections = build_sections(report)
    assert [s.title for s in sections] == list(SECTION_ORDER)
    md, page = render_markdown(report), render_html(report)
    for section in sections:
        assert section.title in md and html.escape(section.title) in page


def test_the_report_shows_a_value_with_its_label_and_never_a_number_without_one():
    md = render_markdown(built())
    assert "0.86 (calibrated\\_marginal)" in md and "0.08 (reported\\_by\\_source)" in md


def test_a_review_decision_is_printed_only_for_a_live_review():
    md = render_markdown(built())
    assert "Synthetic Reviewer A" in md and md.count("uncertain\\_significance") >= 2
    section = md.split("## Investigator review")[1].split("## How to read this report")[0]
    review_table = section.split("*Review*")[1].split("*Sign-off records*")[0]
    assert "2-2000200-C-T" not in review_table  # the stale review shows no decision in the review table


# --------------------------------------------------------------------------------------------------------------------------------------- cards
def test_cards_appear_as_level_three_blocks_inside_data_and_model_versions_and_hash_match():
    report, cards = cards_and_report()
    md = render_markdown(report, cards)
    versions = md.split("## Data and model versions")[1].split("## Provenance")[0]
    assert versions.count("### Method and validation card") == 2
    for card in cards:
        assert extract_block(md.split(card.card_id)[1]) == card.text and f"sha256:{card.card_sha256}" in md
    page = render_html(report, cards)
    assert page.count("<h3>") == 2 and parse(page).errors == []
    assert any(e.code == "card_incomplete" for e in report.abstention_ledger)


def test_cards_that_the_report_does_not_name_are_not_rendered():
    report, cards = cards_and_report()
    with pytest.raises(ValueError):
        render_markdown(report, cards[:1])
    with pytest.raises(ValueError):
        render_html(built(), cards)
    with pytest.raises(ValueError):
        render(report, "json", cards[:1])


def test_a_card_whose_hash_does_not_match_its_content_is_not_rendered():
    report, cards = cards_and_report()
    forged = cards[0].model_copy(update={"text": cards[0].text + "\nextra line"})
    with pytest.raises(ValueError):
        render_markdown(report, [forged, cards[1]])


def test_the_three_card_surfaces_carry_the_same_block_and_hash():
    _, cards = cards_and_report()
    for card in cards:
        for surface in (surface_report_appendix(card), surface_step_view(card)):
            assert verify_surface(surface, card)


# ----------------------------------------------------------------------------------------------------------------------------------- goldens
def test_the_golden_example_files_are_byte_identical_to_what_the_code_produces():
    assert check_examples(EXAMPLES) == []


def test_the_goldens_are_utf8_with_lf_line_ends_and_one_final_newline():
    for name in ("s17_report.synthetic.json", "s17_report.synthetic.md", "s17_report.synthetic.html", "method_cards.synthetic.json"):
        data = (EXAMPLES / name).read_bytes()
        assert b"\r" not in data and data.endswith(b"\n") and not data.endswith(b"\n\n"), name
        data.decode("utf-8")
