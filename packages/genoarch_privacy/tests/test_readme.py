"""The README: its example runs and prints what the README says, its API table lists the public names, and it keeps the list of what is not done."""
import ast
import contextlib
import io
import re
from pathlib import Path

import genoarch_privacy as package

README = (Path(__file__).resolve().parent.parent / "README.md").read_text(encoding="utf-8")
BLOCKS = re.findall(r"```(\w+)\n(.*?)```", README, flags=re.DOTALL)


def blocks(kind):
    return [body for language, body in BLOCKS if language == kind]


def test_there_is_one_python_example_and_one_output_block():
    assert len(blocks("python")) == 1 and len(blocks("text")) == 1


def test_every_python_block_parses_with_the_oldest_supported_syntax():
    for body in blocks("python"):
        ast.parse(body, feature_version=(3, 10))


def test_the_example_runs_and_prints_exactly_the_output_block():
    printed = io.StringIO()
    with contextlib.redirect_stdout(printed):
        exec(compile(blocks("python")[0], "README example", "exec"), {"__name__": "readme_example"})  # noqa: S102
    assert printed.getvalue() == blocks("text")[0]


def test_the_example_builds_its_address_with_chr_64_and_holds_no_address():
    body = blocks("python")[0]
    assert "chr(64)" in body and "@" not in README


def test_the_api_table_names_every_public_function_class_and_constant_once():
    table = README.split("## Public API", 1)[1].split("## How a report reads", 1)[0]
    named = set(re.findall(r"`([A-Za-z_][A-Za-z0-9_]*)(?:\(|`)", table))
    assert set(package.__all__) - {"__version__"} <= named, sorted(set(package.__all__) - {"__version__"} - named)
    assert "assess" in named


def test_the_readme_lists_the_six_abstention_codes_and_the_two_labels():
    for code in ("PRIV_BLOCKED", "PRIV_IDENTIFIERS_REMAIN", "PRIV_CLASS_CONTRADICTION", "PRIV_PUBLIC_MATCH", "PRIV_PROFILE_UNCOVERED", "PRIV_RISK_ABOVE_TAU"):
        assert code in README
    assert "`identifiable`" in README and "`reduced`" in README


def test_the_readme_says_what_it_does_not_do_and_where_the_port_notes_are():
    lowered = README.lower()
    for phrase in ("not an expert determination", "not hipaa or gdpr compliance", "no list of real people", "the browser worker has not been built"):
        assert phrase in lowered
    assert "docs/js_port_notes.md" in README and "docs/impl/IMP15/PATCH_NOTES.md" in README


def test_the_recall_paragraph_keeps_its_disclaimer_next_to_the_figures():
    paragraph = README.split("## The recall harness", 1)[1].split("## What this does not do", 1)[0]
    assert "say nothing about real clinical text" in paragraph and "targets for a study on real text that has not been done" in paragraph
