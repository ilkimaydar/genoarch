import json
import re

import pytest
from genoarch_dossier import FORMATS, build, render, render_html, render_json, render_markdown, to_plain
from genoarch_dossier import constants as C
from genoarch_dossier.canonical import sha256_hex
from genoarch_dossier.render_md import md_cell, md_text

from ._helpers import raw, step_of

NAMES = ["full_reported", "abstained_ranking", "denied_stage"]


@pytest.fixture(scope="module", params=NAMES)
def built(request):
    data = raw(request.param)
    return data, build(data)


def test_json_is_the_canonical_form_of_the_dossier(built):
    _, dossier = built
    text = render_json(dossier)
    assert json.loads(text) == to_plain(dossier)
    assert text == json.dumps(json.loads(text), sort_keys=True, indent=2, ensure_ascii=False) + "\n"
    assert text.endswith("}\n") and "\r" not in text and "NaN" not in text and "Infinity" not in text


def test_json_keys_are_sorted_at_every_level(built):
    def check(pairs):
        keys = [key for key, _ in pairs]
        assert keys == sorted(keys)
        return dict(pairs)

    json.loads(render_json(built[1]), object_pairs_hook=check)


def test_json_holds_the_notice_the_language_the_hashes_and_the_states(built):
    data, dossier = built
    out = json.loads(render_json(dossier))
    assert out["ruo_notice"] == C.RUO_NOTICE and out["language"] == "en" and out["schema"] == "genoarch.dossier/1"
    assert out["hashes"]["input_sha256"] == sha256_hex(data)
    blanked = {**out, "hashes": {**out["hashes"], "content_sha256": ""}}
    assert out["hashes"]["content_sha256"] == sha256_hex(blanked)
    assert [s["id"] for s in out["sections"]] == list(C.SECTION_IDS)
    assert {s["status"] for s in out["sections"]} <= set(C.STATUSES)
    assert all(s["limits"] for s in out["sections"])


def test_every_evidence_row_has_a_source_and_an_as_of_date_not_after_the_knowledge_date(built):
    _, dossier = built
    rows = [row for section in dossier.sections for step in section.steps for row in step.rows] + [row for section in dossier.sections for row in section.rows]
    assert rows and all(row.source and re.fullmatch(r"\d{4}-\d{2}-\d{2}", row.as_of) and row.as_of <= dossier.run.knowledge_asof for row in rows)


def test_rendering_is_deterministic_and_has_no_timestamp(built):
    _, dossier = built
    for fmt in FORMATS:
        text = render(dossier, fmt)
        assert (
            text == render(dossier, fmt)
            and not re.search(r"\b\d{2}:\d{2}:\d{2}\b", text)
            and "\r" not in text
            and text.endswith("\n")
            and not text.endswith("\n\n")
        )


def test_render_refuses_an_unknown_format(built):
    with pytest.raises(ValueError):
        render(built[1], "pdf")


def quoted_notice(lines):
    out = []
    for line in lines:
        if not line.startswith(">"):
            break
        out.append(line[2:] if line.startswith("> ") else "")
    out[0] = out[0].strip("*")
    return "\n".join(out)


def test_markdown_opens_and_closes_with_the_whole_notice(built):
    lines = render_markdown(built[1]).split("\n")
    assert lines[0] == "> **RESEARCH USE ONLY \u2014 NOT FOR CLINICAL USE**"
    assert quoted_notice(lines) == C.RUO_NOTICE
    last_rule = len(lines) - 1 - lines[::-1].index("---")
    assert quoted_notice(lines[last_rule + 2 :]) == C.RUO_NOTICE


def test_markdown_has_one_title_the_sections_in_order_and_their_states(built):
    _, dossier = built
    lines = render_markdown(dossier).split("\n")
    assert [line for line in lines if line.startswith("# ")] == ["# Research findings dossier"]
    assert [line[3:] for line in lines if line.startswith("## ")] == [s.title for s in dossier.sections]
    states = [line.split(": ")[1] for line in lines if line.startswith("Section status: ")]
    assert states == [s.status for s in dossier.sections]
    for section in dossier.sections:
        assert f"- {section.title}: {section.status}" in lines


def test_markdown_tables_have_the_same_number_of_cells_in_every_row(built):
    lines = render_markdown(built[1]).split("\n")
    cells = lambda line: len(re.findall(r"(?<!\\)\|", line)) - 1  # noqa: E731
    block = []
    for line in lines + [""]:
        if line.startswith("|"):
            block.append(cells(line))
        else:
            if block:
                assert len(set(block)) == 1, block
            block = []


def test_every_reason_and_every_resolution_is_in_the_markdown_and_the_html(built):
    _, dossier = built
    markdown, html = render_markdown(dossier), render_html(dossier)
    ledger = next(s for s in dossier.sections if s.id == "abstentions_limits")
    assert ledger.gaps
    for gap in ledger.gaps:
        assert md_text(gap.detail) in markdown
        for resolution in gap.resolves_with:
            assert md_text(resolution.action) in markdown
        assert gap.code in html and gap.detail.replace("'", "&#x27;") in html


def test_numbers_are_written_as_stored_and_never_in_exponent_form(built):
    _, dossier = built
    markdown, html = render_markdown(dossier), render_html(dossier)
    assert "e-05" not in markdown and "e-05" not in html
    if dossier.run.run_id != "SYNTH-RUN-0002":
        assert "| 0.00001 |" in markdown and "<td>0.00001</td>" in html


def test_markdown_and_html_escape_stage_text():
    data = raw()
    step_of(data, "S01")["summary"] = "Label <script>x</script> with [click](http://example.invalid) and *stars* and a | pipe."
    step_of(data, "S01")["rows"][0]["label"] = "Row | with `ticks` and <b>tags</b>"
    dossier = build(data)
    markdown, html = render_markdown(dossier), render_html(dossier)
    assert "<script>" not in markdown and "<b>" not in markdown and not re.search(r"(?<!\\)\]\(", markdown) and "\\*stars\\*" in markdown
    assert "<script>" not in html and "&lt;script&gt;" in html and "&lt;b&gt;" in html
    assert md_cell("a|b") == "a\\|b" and md_text("a\nb  c") == "a b c"


def test_the_markdown_has_no_trailing_spaces_tabs_or_carriage_returns(built):
    text = render_markdown(built[1])
    assert "\t" not in text and "\r" not in text and not any(line.endswith(" ") for line in text.split("\n"))
