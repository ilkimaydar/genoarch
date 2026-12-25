"""The worked example: every file in `examples/` that is generated, built from the two synthetic input files by the public API only.

`generate(directory)` reads `s17_input.synthetic.json` and `card_inputs.synthetic.json` and returns the text of each output file; `write_examples`
writes them and
`check_examples` compares them with the files on disk (the golden test calls it). Nothing here reads a clock, the network or the environment.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Optional

from .assemble import build_report
from .cards import build_cards, built_cards, card_gaps, card_refs, cards_bundle, input_label, parse_card_inputs
from .render import render_html, render_json, render_markdown
from .schema import SCHEMAS, schema_text

INPUT_FILE = "s17_input.synthetic.json"
CARD_INPUT_FILE = "card_inputs.synthetic.json"
OUTPUT_FILES = (
    "s17_report.synthetic.json",
    "s17_report.synthetic.md",
    "s17_report.synthetic.html",
    "method_cards.synthetic.json",
)


def read_json(path: Path) -> Any:
    """A JSON file, read as UTF-8."""
    return json.loads(path.read_text(encoding="utf-8"))


def bundle_text(card_inputs: Any, note: Optional[str] = None) -> str:
    """The 17e bundle as canonical JSON; `note` becomes the top-level `_label`."""
    document = cards_bundle(card_inputs)
    if note:
        document["_label"] = note
    return json.dumps(document, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def generate(directory: Path) -> dict[str, str]:
    """The text of every generated example file, keyed by file name: the report in three renderings (with the 17e cards in its appendix), the 17e bundle and
    the two JSON Schema files."""
    raw = read_json(directory / INPUT_FILE)
    card_raw = read_json(directory / CARD_INPUT_FILE)
    card_inputs = parse_card_inputs(card_raw)
    results = build_cards(card_inputs)
    report = build_report(raw, card_refs=card_refs(results), card_gaps=card_gaps(results))
    cards = built_cards(results)
    note = raw.get("_label")  # the synthetic label of the input is printed on every rendering
    out = {
        "s17_report.synthetic.json": render_json(report, note),
        "s17_report.synthetic.md": render_markdown(report, cards, note),
        "s17_report.synthetic.html": render_html(report, cards, note),
        "method_cards.synthetic.json": bundle_text(card_inputs, input_label(card_raw)),
    }
    for name, build in SCHEMAS.items():
        out[name] = schema_text(build())
    return out


def write_examples(directory: Path) -> list[Path]:
    """Write every generated file into `directory` (LF line ends, UTF-8) and return the paths."""
    paths = []
    for name, text in generate(directory).items():
        path = directory / name
        path.write_text(text, encoding="utf-8", newline="\n")
        paths.append(path)
    return paths


def check_examples(directory: Path) -> list[str]:
    """Names of the generated files that are missing or differ from what the code produces now (empty when the folder is current)."""
    stale = []
    for name, text in generate(directory).items():
        path = directory / name
        if not path.is_file() or path.read_bytes() != text.encode("utf-8"):
            stale.append(name)
    return stale
