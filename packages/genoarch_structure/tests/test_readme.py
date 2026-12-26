"""The README stays true: its worked example prints what it says, and its tables cover every backlog task, every shim and every conflict."""

import contextlib
import io
import re
from pathlib import Path

README = Path(__file__).resolve().parent.parent / "README.md"


def fenced_blocks(section: str) -> list[tuple[str, str]]:
    text = README.read_text(encoding="utf-8")
    start = text.index(f"## {section}")
    end = text.find("\n## ", start + 1)
    body = text[start : end if end != -1 else len(text)]
    return re.findall(r"```(\w+)\n(.*?)```", body, flags=re.DOTALL)


def test_the_worked_example_runs_and_prints_exactly_what_the_readme_shows():
    blocks = fenced_blocks("Worked example")
    code = next(body for lang, body in blocks if lang == "python")
    shown = next(body for lang, body in blocks if lang == "text")
    buffer = io.StringIO()
    with contextlib.redirect_stdout(buffer):
        exec(compile(code, "README worked example", "exec"), {"__name__": "__readme__"})  # noqa: S102 - the README's own example, SYNTHETIC data
    assert buffer.getvalue() == shown


def test_the_readme_lists_every_backlog_task_once_with_a_status():
    text = README.read_text(encoding="utf-8")
    section = text[text.index("## Backlog status") : text.index("## Integration shims")]
    rows = re.findall(r"^\| (\d+) [^|]+\| (BUILT|PARTIAL|NOT BUILT) \|", section, flags=re.MULTILINE)
    assert [int(n) for n, _ in rows] == list(range(1, 17))


def test_the_readme_has_the_required_sections_and_the_research_use_notice():
    text = README.read_text(encoding="utf-8")
    for heading in (
        "## What it does not do",
        "## Worked example",
        "## Public API",
        "## Integration shims",
        "## Spec conflicts",
        "## UNVERIFIED",
        "## Decisions for the owner",
    ):
        assert heading in text
    assert "Research use only; not clinical advice." in text
    assert text.count("integration shim:") >= 3


MODULES = (
    "contract",
    "evidence",
    "gate",
    "licence",
    "harness",
    "calibration",
    "geometry",
    "provenance",
    "stagebridge",
    "pipeline",
    "select",
    "confidence",
    "cli",
)


def test_every_name_in_the_first_column_of_the_public_api_table_exists():
    import importlib

    text = README.read_text(encoding="utf-8")
    section = text[text.index("## Public API") : text.index("## Backlog status")]
    first_cells = [ln.split("|")[1] for ln in section.splitlines() if ln.startswith("| ") and not ln.startswith("| ---") and not ln.startswith("| Name")]
    names = {n for cell in first_cells for n in re.findall(r"`([A-Za-z_][A-Za-z_0-9]*)(?:\(|`)", cell)}
    assert {"run_s10", "S10Input", "lddt_ca", "to_stage_results"} <= names
    missing = []
    for name in sorted(names):
        if name in MODULES:
            importlib.import_module(f"genoarch_structure.{name}")
        elif not any(hasattr(importlib.import_module(f"genoarch_structure.{m}"), name) for m in MODULES):
            missing.append(name)
    assert missing == []


def test_the_readme_says_that_calibrated_is_printed_only_when_a_calibration_id_is_named():
    """VER33D-006: the sentence follows the code (gate.calibration_word); it states the rule and decides no word (owner rows FIX11A-O03 and FIX11A-O04)."""
    from genoarch_structure.gate import calibration_word, site_stop_message

    text = " ".join(README.read_text(encoding="utf-8").split())
    assert "The word calibrated in the two spec stop messages is printed only when a calibration id is named" in text
    assert "otherwise the message says uncalibrated (SCOPE03-003; the owner rows FIX11A-O03 and FIX11A-O04 decide the words," in text
    assert "and this README decides none)" in text
    assert [calibration_word(x) for x in ("SYN-CAL-X", None, "", "  ")] == ["calibrated", "uncalibrated", "uncalibrated", "uncalibrated"]
    assert "the calibrated threshold" in site_stop_message(0.1, "e", "SYN-CAL-X") and "the uncalibrated threshold" in site_stop_message(0.1, "e")
