import re

import pytest
from genoarch_dossier import build, render_html
from genoarch_dossier import constants as C
from genoarch_dossier.render_html import TOKENS

from ._helpers import raw, step_of
from ._html import Page

NAMES = ["full_reported", "abstained_ranking", "denied_stage"]
FORBIDDEN_TAGS = {
    "script",
    "iframe",
    "object",
    "embed",
    "link",
    "img",
    "form",
    "video",
    "audio",
    "source",
    "base",
    "svg",
    "canvas",
    "input",
    "button",
    "picture",
    "track",
}


@pytest.fixture(scope="module", params=NAMES)
def page(request):
    dossier = build(raw(request.param))
    html = render_html(dossier)
    return dossier, html, Page(html)


def test_the_document_declares_its_language_charset_and_title(page):
    dossier, _, doc = page
    assert doc.html_attrs.get("lang") == "en"
    assert any(tag == "meta" and attrs.get("charset") == "utf-8" for tag, attrs in doc.tags)
    assert dossier.run.case_id in doc.title and doc.title.startswith("Research findings dossier")


def test_there_is_one_h1_the_h2_are_the_sections_in_order_and_no_level_is_skipped(page):
    dossier, _, doc = page
    levels = [level for level, _, _ in doc.headings]
    assert levels.count(1) == 1 and levels[0] == 1
    assert [text for level, text, _ in doc.headings if level == 2] == [s.title for s in dossier.sections]
    assert all(later <= earlier + 1 for earlier, later in zip(levels, levels[1:]))
    assert all(level in (1, 2, 3) for level in levels)


def test_every_table_has_a_caption_column_headers_and_row_headers(page):
    _, _, doc = page
    assert len(doc.tables) >= 8
    for table in doc.tables:
        assert table["caption"].strip() and table["has_thead"]
        header, *body = table["rows"]
        assert header and all(cell["tag"] == "th" and cell["scope"] == "col" for cell in header)
        for row in body:
            assert row[0]["tag"] == "th" and row[0]["scope"] == "row" and all(cell["tag"] == "td" for cell in row[1:])
            assert len(row) == len(header)


def test_there_is_no_script_no_remote_resource_and_no_event_handler(page):
    _, html, doc = page
    assert not FORBIDDEN_TAGS & set(doc.tag_names())
    for _, attrs in doc.tags:
        assert not any(name.startswith("on") or name in ("src", "srcset", "poster", "action", "data", "style") for name in attrs)
    assert all(link.startswith("#") for link in doc.links)
    css = "".join(doc.styles)
    assert "@import" not in css and "url(" not in css and "http" not in css and "//" not in css
    assert not re.search(r"(?:src|href|action)=[\"'](?!#)", html)


def test_ids_are_unique_and_every_link_target_exists(page):
    _, _, doc = page
    assert len(doc.ids) == len(set(doc.ids))
    assert all(link[1:] in doc.ids for link in doc.links)


def test_the_landmarks_the_skip_link_and_the_print_rules_are_present(page):
    _, _, doc = page
    names = doc.tag_names()
    assert names.count("main") == 1 and names.count("header") == 1 and names.count("footer") == 1 and names.count("nav") == 1
    first_link = next(attrs for tag, attrs in doc.tags if tag == "a")
    assert first_link["href"] == "#main" and "main" in doc.ids
    css = "".join(doc.styles)
    for needle in ("@media print", "@page", ".print-head", ".print-foot", "position:fixed", "break-inside:avoid", ":focus-visible"):
        assert needle in css


def test_the_notice_is_at_the_top_and_in_the_footer_and_is_the_full_notice(page):
    _, html, _ = page
    blocks = re.findall(r'<div class="ruo" role="note" aria-label="Research use only notice">(.*?)</div>', html, re.S)
    assert len(blocks) == 2 and blocks[0] == blocks[1]
    text = re.sub(r"</p><p>", "\n\n", re.sub(r"<strong>|</strong>|^<p>|</p>$", "", blocks[0]))
    assert text.replace("&#x27;", "'") == C.RUO_NOTICE
    assert html.index('class="ruo"') < html.index("<main") < html.index("<footer>") < html.rindex('class="ruo"')


def test_the_footer_holds_the_ai_use_line_the_sharing_limit_and_the_provenance_fields(page):
    dossier, html, _ = page
    footer = html[html.index("<footer>") :]
    assert dossier.ai_use in footer and dossier.sharing_note.replace("'", "&#x27;") in footer
    for value in (
        dossier.run.run_id,
        dossier.run.case_id,
        dossier.hashes.input_sha256,
        dossier.hashes.content_sha256,
        dossier.run.knowledge_asof,
        dossier.run.assembled_at,
    ):
        assert f"<dd>{value}</dd>" in footer
    assert "no language model" in footer


def test_every_state_is_a_text_label_with_its_own_border_style(page):
    dossier, html, _ = page
    css = html[html.index("<style>") : html.index("</style>")]
    for state, style in (("ABSTAINED", "dashed"), ("NOT_RUN", "dotted"), ("DENIED", "double")):
        assert f".state-{state}" in css and style in css
    for section in dossier.sections:
        assert f'<span class="state state-{section.status}">{section.status}</span>' in html


def test_the_provenance_table_and_the_version_table_carry_run_id_hash_and_pins(page):
    dossier, html, doc = page
    captions = [t["caption"] for t in doc.tables]
    assert "Identity of the run and of this document" in captions and "Resource versions read for this run" in captions
    pins = next(t for t in doc.tables if t["caption"] == "Resource versions read for this run")
    assert [row[0]["text"] for row in pins["rows"][1:]] == [p.resource for p in dossier.pins]
    assert [row[3]["text"] for row in pins["rows"][1:]] == [p.published_at for p in dossier.pins]
    assert dossier.hashes.input_sha256 in html and dossier.run.run_id in html


def test_the_page_is_labelled_synthetic_when_the_input_is(page):
    dossier, html, _ = page
    assert dossier.synthetic and 'class="synthetic"' in html and dossier.synthetic_label in html


def test_stage_text_is_escaped_so_it_cannot_inject_markup():
    data = raw()
    step_of(data, "S01")["summary"] = "Plain <script>x</script> and <img src=y> text."
    html = render_html(build(data))
    doc = Page(html)
    assert "script" not in doc.tag_names() and "img" not in doc.tag_names()
    assert "&lt;script&gt;x&lt;/script&gt;" in html


def luminance(color):
    channels = [int(color[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    linear = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def contrast(a, b):
    la, lb = sorted((luminance(TOKENS[a]), luminance(TOKENS[b])), reverse=True)
    return (la + 0.05) / (lb + 0.05)


@pytest.mark.parametrize(
    ("ink", "ground"),
    [
        ("ink", "bg"),
        ("ink2", "bg"),
        ("ink3", "bg"),
        ("accent", "bg"),
        ("ink", "surface"),
        ("ink2", "surface"),
        ("ink", "accent-tint"),
        ("ink", "warn-tint"),
        ("warn", "bg"),
        ("accent", "accent-tint"),
        ("warn", "warn-tint"),
    ],
)
def test_declared_text_and_background_pairs_reach_the_wcag_aa_text_contrast(ink, ground):
    assert contrast(ink, ground) >= 4.5


def test_the_tokens_in_the_stylesheet_are_the_tokens_the_tests_check(page):
    _, html, _ = page
    for name, value in TOKENS.items():
        assert f"--{name}:{value}" in html
