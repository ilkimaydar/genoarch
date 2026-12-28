"""Scope guard, no network, example files and the golden output (R12 brief, scope guard and worked-example rule; R13 brief, items 6, 7 and 11)."""

import ast
import json
import re
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest
from genoarch_report_ext import decisions, errors, s17_methods, s17_status, walkthrough
from genoarch_report_ext.s16_links import GAIN_UNIT

PACKAGE_DIR = Path(__file__).resolve().parent.parent
LIBRARY = PACKAGE_DIR / "genoarch_report_ext"
EXAMPLES = PACKAGE_DIR / "examples"
NOTICE = "SYNTHETIC, not a real person"
# Words that no string of this package may carry (R13 brief, item 11). "therapeutic" is left out: it is a schema key of the Phenopacket fragment, not wording.
FORBIDDEN = re.compile(r"diagnos|treatment|\bdos(?:e|ing)\b|patient-ready|clinical|\bsafe\b|pathogenic call|recommend", re.I)
FORBIDDEN_NEGATED = re.compile(r"\b(?:no|not|never|nor)\b[^.]{0,60}$", re.I)


def own_strings() -> list[str]:
    """The sentences of this package that a caller can read: refusals, withheld reasons, decision texts and the fixed lines of the S17 modules."""
    texts = list(errors.REFUSALS.values()) + list(errors.WITHHELD.values())
    texts += [d.question + " " + d.default for d in decisions.DECISIONS] + list(decisions.THEMES.values())
    texts += [s17_methods.CHECKLIST_STATEMENT, s17_methods.ITEM_TEXT, s17_methods.NO_PINS, s17_status.GAP_TEXT, GAIN_UNIT]
    return texts


def test_no_sentence_of_the_package_carries_clinical_wording_unless_it_negates_it():
    hits = []
    for text in own_strings():
        for match in FORBIDDEN.finditer(text):
            if not FORBIDDEN_NEGATED.search(text[: match.start()]):
                hits.append(text)
    assert hits == []


def test_every_refusal_has_a_sentence_and_every_sentence_is_used_by_the_code():
    source = "\n".join(path.read_text(encoding="utf-8") for path in LIBRARY.glob("*.py") if path.name != "errors.py")
    unused = [code for code in errors.REFUSALS if f'"{code}"' not in source]
    assert unused == [], "a refusal code without a user in the code is dead text"
    unused_withheld = [code for code in errors.WITHHELD if f'"{code}"' not in source and f"'{code}'" not in source]
    assert unused_withheld == []


def test_the_library_imports_no_network_or_process_module():
    forbidden = {"socket", "ssl", "http", "urllib", "requests", "httpx", "aiohttp", "ftplib", "smtplib", "subprocess", "asyncio", "webbrowser", "ctypes"}
    found = set()
    for path in LIBRARY.glob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                found.update(item.name.split(".")[0] for item in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
                found.add(node.module.split(".")[0])
    assert found & forbidden == set()


def test_a_fresh_interpreter_that_ran_the_example_loaded_no_new_network_module():
    code = textwrap.dedent(
        f"""
        import sys
        sys.path.insert(0, {str(PACKAGE_DIR)!r})
        import conftest
        names = ("http.client", "urllib.request", "requests", "httpx", "urllib3", "aiohttp", "ftplib", "smtplib", "xmlrpc.client")
        before = {{n for n in names if n in sys.modules}}
        import genoarch_report_ext
        from genoarch_report_ext.walkthrough import run_example
        run_example()
        print(sorted({{n for n in names if n in sys.modules}} - before))
        """
    )
    done = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True, timeout=120, check=False)
    assert done.returncode == 0, done.stderr[-400:]
    assert done.stdout.strip() == "[]"


def test_the_test_run_refuses_connections():
    import socket

    with pytest.raises(OSError):
        socket.create_connection(("127.0.0.1", 9), timeout=0.1)


def test_every_example_file_carries_the_synthetic_notice():
    names = sorted(p.name for p in EXAMPLES.glob("*.json"))
    assert len(names) >= 5
    for name in names:
        assert json.loads((EXAMPLES / name).read_text(encoding="utf-8"))["synthetic_notice"] == NOTICE


def test_the_worked_example_equals_its_golden_file_byte_for_byte_and_is_stable():
    text = walkthrough.render(walkthrough.run_example())
    assert text == (EXAMPLES / "worked_output.json").read_text(encoding="utf-8")
    assert text == walkthrough.render(walkthrough.run_example())


def test_the_example_loader_refuses_a_file_without_the_notice(tmp_path):
    for name in ("s16_request.synthetic.json", "s17_report.synthetic.json", "release_meta.synthetic.json", "fragment_optin.synthetic.json"):
        data = json.loads((EXAMPLES / name).read_text(encoding="utf-8"))
        del data["synthetic_notice"]
        (tmp_path / name).write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ValueError):
        walkthrough.run_example(tmp_path)


def test_no_workspace_path_and_no_address_in_any_committed_file():
    pieces = [r"/home/" + "claude", r"/ro" + "ot/", "[A-Za-z0-9._-]+" + "@" + "[A-Za-z0-9-]+" + r"\.[a-z]{2,}"]
    pattern = re.compile("|".join(pieces))
    offenders = [
        str(p.relative_to(PACKAGE_DIR))
        for p in PACKAGE_DIR.rglob("*")
        if p.is_file() and p.suffix in {".py", ".json", ".md", ".toml"} and "__pycache__" not in p.parts and pattern.search(p.read_text(encoding="utf-8"))
    ]
    assert offenders == []


def test_the_command_line_prints_the_golden_summary_from_the_package_folder():
    done = subprocess.run([sys.executable, "-m", "genoarch_report_ext"], cwd=PACKAGE_DIR, capture_output=True, text=True, timeout=120, check=False)
    assert done.returncode == 0, done.stderr[-400:]
    assert done.stdout == (EXAMPLES / "worked_output.json").read_text(encoding="utf-8")
