"""Deterministic rendering to JSON and Markdown (backlog S18-13, the renderer part)."""

from __future__ import annotations

import json
import re
from pathlib import Path

from genoarch_feasibility import lint, render_json, render_markdown, render_run_json
from genoarch_feasibility.__main__ import render_run_markdown
from genoarch_feasibility.vocab import TEXTS

from . import builders as B

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"


def test_json_is_sorted_two_space_ascii_with_a_final_newline_and_round_trips(example_run, notes):
    for note in example_run[0].notes:
        text = render_json(note)
        assert text.endswith("}\n") and text.isascii() and text.startswith('{\n  "')
        assert json.loads(text) == notes[note.target_id]
        assert text == json.dumps(json.loads(text), sort_keys=True, indent=2, ensure_ascii=True) + "\n"


def test_the_same_run_gives_the_same_bytes_twice():
    from .helpers import run_bundle_parts

    first = render_run_json(run_bundle_parts(B.make_example())[0], B.LABEL)
    second = render_run_json(run_bundle_parts(B.make_example())[0], B.LABEL)
    assert first == second


def test_the_saved_golden_files_equal_what_the_package_renders_now(example_run):
    result = example_run[0]
    assert (EXAMPLES / "s18_example.golden.json").read_text(encoding="utf-8") == render_run_json(result, B.LABEL)
    assert (EXAMPLES / "s18_example.golden.md").read_text(encoding="utf-8") == render_run_markdown(result, B.LABEL)


def test_every_markdown_rendering_ends_with_the_fixed_ending_passes_the_lint_and_is_ascii(example_run):
    for note in example_run[0].notes:
        text = render_markdown(note)
        assert text.rstrip("\n").endswith(TEXTS["ending"]) and text.isascii()
        assert [rule for line in text.splitlines() for rule in lint(line)] == [], note.target_id


def test_no_record_title_or_summary_reaches_a_rendering(example_run, bundle):
    titles = [record["title"] for fixture in bundle["precedent_fixtures"].values() for key in ("pubmed", "registry") for record in fixture[key]["records"]]
    titles += [record.get("summary", "") for fixture in bundle["precedent_fixtures"].values() for record in fixture["registry"]["records"]]
    rendered = render_run_json(example_run[0]) + render_run_markdown(example_run[0])
    assert titles and not [title for title in titles if title and title in rendered]


def test_markdown_shows_each_state_and_the_candidate_rows_counts(example_run):
    text = render_markdown(example_run[0].notes[0])
    assert "redirect_splicing" in text and "conditional" in text and "SYN-reg-0.1" in text
    for name in ("augment_or_replace", "potentiate_correct_readthrough", "allele_selective_reduction", "total_reduction", "substrate_or_pathway_offset"):
        assert name in text
    assert re.search(r"literature[^\n]*2", text)


def test_a_skipped_note_renders_its_fixed_text_and_no_rows(example_run):
    text = render_markdown(example_run[0].notes[2])
    assert TEXTS["skipped_upstream"] in text and "redirect_splicing" not in text
