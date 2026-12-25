"""The README stays true: its example runs and prints what it says, its command table matches the parser, and its numbers match the example."""

from __future__ import annotations

import contextlib
import io
import json
import re

from genoarch_report import SECTION_ORDER, build_report
from genoarch_report.cli import parser

from ._helpers import EXAMPLES, PACKAGE_DIR, load_input

README = PACKAGE_DIR / "README.md"
TEXT = README.read_text(encoding="utf-8")
BLOCK = re.compile(r"```(\w+)\n(.*?)```", re.S)


def blocks():
    return [(m.group(1), m.group(2)) for m in BLOCK.finditer(TEXT)]


def test_the_example_prints_what_the_readme_says():
    found = blocks()
    pairs = [(found[i][1], found[i + 1][1]) for i in range(len(found) - 1) if found[i][0] == "python" and found[i + 1][0] == "text"]
    assert len(pairs) == 1
    code, expected = pairs[0]
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        exec(compile(code, "README.md", "exec"), {"__name__": "__readme__"})
    assert out.getvalue() == expected


def test_the_command_table_lists_exactly_the_subcommands_of_the_parser():
    rows = re.findall(r"^\| `([a-z0-9-]+)` \|", TEXT.split("## Command line")[1].split("## Public API")[0], re.M)
    choices = next(a for a in parser()._actions if a.dest == "command").choices
    assert sorted(rows) == sorted(choices)


def test_the_public_api_table_names_only_things_that_exist():
    import genoarch_report

    section = TEXT.split("## Public API")[1].split("## The report contract")[0]
    names = set(re.findall(r"`([A-Za-z_][A-Za-z_0-9]*)(?:\(|`|,)", section))
    names -= {"fmt", "cards", "note", "raw", "version", "report", "options", "unit", "text", "provenance_log", "template_version"}
    missing = sorted(n for n in names if not hasattr(genoarch_report, n))
    assert missing == []


def test_the_schema_files_the_readme_names_exist():
    for name in ("report.schema.json", "input.schema.json"):
        assert name in TEXT and (EXAMPLES / name).is_file()
    assert "genoarch_report/model.py" in TEXT


def test_the_numbers_in_the_walk_through_match_the_golden_files():
    golden = json.loads((EXAMPLES / "s17_report.synthetic.json").read_text(encoding="utf-8"))
    ledger = golden["abstention_ledger"]
    assert (
        f"lists {len(ledger)} entries ({sum(1 for e in ledger if e['stage'] != 'S17')} from the stages, "
        f"{sum(1 for e in ledger if e['stage'] == 'S17')} this report adds" in TEXT
    )
    assert f"{len(golden['trace']['claims'])} claims and the {len(golden['trace']['evidence_index'])} evidence records" in TEXT
    plain = build_report(load_input())
    assert f"Without `--cards` the ledger has {len(plain.abstention_ledger)} entries" in TEXT


def test_the_readme_lists_the_eight_section_titles_it_refers_to_and_the_refusal_codes():
    from genoarch_report import REFUSAL_CODES

    for code in REFUSAL_CODES:
        assert f"`{code}`" in TEXT, code
    for title in (
        "Run status",
        "Abstentions and limits",
        "Coverage and what was not tested",
        "Candidate variants",
        "Investigator review",
        "Data and model versions",
        "Provenance",
    ):
        assert title in TEXT and title in SECTION_ORDER


def test_the_integration_shims_are_marked_in_the_readme_and_in_the_model_module():
    assert "## Integration shims" in TEXT and "integration shim" in TEXT
    model = (PACKAGE_DIR / "genoarch_report" / "model.py").read_text(encoding="utf-8")
    for shim in ("S04Payload", "S05Payload", "S06Payload", "S07Payload", "S08Payload"):
        assert f"class {shim}(Shim)" in model and shim in TEXT
