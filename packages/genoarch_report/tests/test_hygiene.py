"""No network, no subprocess, no wall clock, no random value, no environment read: proved by the import list, by a fresh interpreter (compared before
and after the
library loads, with a negative control) and by the test run itself refusing connections. Plus hygiene scans of the files the package ships."""

from __future__ import annotations

import ast
import functools
import json
import re
import socket
import subprocess
import sys
import textwrap

import pytest
from genoarch_report import scan_text

from ._helpers import EXAMPLES, PACKAGE_DIR

LIBRARY = PACKAGE_DIR / "genoarch_report"
SIBLINGS = ("genoarch_schema", "genoarch_prov", "genoarch_interop", "genoarch_qa", "genoarch_dossier")
FORBIDDEN_MODULES = {
    "socket",
    "ssl",
    "http",
    "urllib",
    "urllib3",
    "requests",
    "httpx",
    "aiohttp",
    "ftplib",
    "smtplib",
    "telnetlib",
    "imaplib",
    "poplib",
    "xmlrpc",
    "subprocess",
    "asyncio",
    "multiprocessing",
    "webbrowser",
    "socketserver",
    "select",
    "selectors",
    "ctypes",
    "pty",
    "shlex",
}
NONDETERMINISTIC_MODULES = {"random", "secrets", "uuid"}
ALLOWED_THIRD_PARTY = {"pydantic", "jsonschema"} | set(SIBLINGS)  # jsonschema is only imported by tests, never by the library


def imported_module_paths(path):
    """Full dotted names of every absolute import in one file."""
    found = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            found.update(item.name for item in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            found.add(node.module)
    return found


def imported_modules(path):
    return {name.split(".")[0] for name in imported_module_paths(path)}


def test_the_test_run_itself_refuses_outgoing_connections():
    with pytest.raises(OSError, match="refuse network"):
        socket.create_connection(("host.invalid", 80))
    with pytest.raises(OSError, match="refuse network"):
        socket.getaddrinfo("host.invalid", 80)
    with pytest.raises(OSError, match="refuse network"):
        socket.socket().connect(("host.invalid", 80))


def test_no_library_module_imports_a_network_process_or_nondeterministic_module():
    for path in sorted(LIBRARY.glob("*.py")):
        names = imported_modules(path)
        assert not names & FORBIDDEN_MODULES, (path.name, names & FORBIDDEN_MODULES)
        assert not names & NONDETERMINISTIC_MODULES, (path.name, names & NONDETERMINISTIC_MODULES)


def test_the_library_imports_only_the_standard_library_pydantic_and_the_named_sibling_packages():
    stdlib = set(sys.stdlib_module_names)
    for path in sorted(LIBRARY.glob("*.py")):
        for name in imported_modules(path):
            assert name in ("genoarch_report", "__future__") or name in stdlib or name in (ALLOWED_THIRD_PARTY - {"jsonschema"}), (path.name, name)


def test_no_library_module_reads_the_environment_or_the_wall_clock():
    for path in sorted(LIBRARY.glob("*.py")):
        text = path.read_text(encoding="utf-8")
        for needle in ("os.environ", "getenv", "datetime.now", "time.time", "utcnow", "date.today", "perf_counter", "monotonic"):
            assert needle not in text, (path.name, needle)


class Counter:
    def __init__(self):
        self.calls = 0

    def __call__(self, *args, **kwargs):
        self.calls += 1
        raise OSError("counted")


@pytest.fixture
def counted(monkeypatch):
    counter = Counter()
    for owner, name in ((socket.socket, "connect"), (socket.socket, "connect_ex"), (socket, "create_connection"), (socket, "getaddrinfo")):
        monkeypatch.setattr(owner, name, counter)
    return counter


def test_every_entry_point_makes_no_connection_attempt(counted, tmp_path):
    from genoarch_report import (
        build_cards,
        build_report,
        cards_bundle,
        parse_card_inputs,
        render_html,
        render_json,
        render_markdown,
        report_schema,
        verify_report,
    )
    from genoarch_report.cli import main

    from ._helpers import load_card_inputs, load_input

    raw = load_input()
    report = build_report(raw)
    render_json(report), render_markdown(report), render_html(report), report_schema()
    assert verify_report(report.model_dump(mode="json"), raw) == []
    build_cards(parse_card_inputs(load_card_inputs()))
    cards_bundle(parse_card_inputs(load_card_inputs()))
    assert main(["build", str(EXAMPLES / "s17_input.synthetic.json"), "--format", "md", "--out", str(tmp_path / "r.md")]) == 0
    assert counted.calls == 0


@functools.lru_cache(maxsize=1)
def _fresh_interpreter_report():
    """One fresh interpreter, two answers: the forbidden modules that the library added while it built, verified and rendered a report (beyond what its own
    dependencies had already loaded), and the same list after a forbidden module was imported on purpose (the negative control). Python 3.12 loads socket and
    urllib as a side effect of importing pydantic; Python 3.13 does not, so the proof is a difference, not an absolute."""
    dependencies = sorted(
        {n for path in LIBRARY.glob("*.py") for n in imported_module_paths(path) if not n.startswith("genoarch_report") and n != "__future__"}
    )
    paths = [str(PACKAGE_DIR)] + [str(PACKAGE_DIR.parent / name) for name in SIBLINGS]
    code = textwrap.dedent(
        """
        import importlib, json, sys
        sys.path[:0] = %r
        for name in %r:
            importlib.import_module(name)
        before = set(sys.modules)
        import genoarch_report as gr
        from genoarch_report.cli import main
        raw = json.load(open(%r))
        report = gr.build_report(raw)
        gr.render_json(report); gr.render_markdown(report); gr.render_html(report)
        assert gr.verify_report(report.model_dump(mode="json"), raw) == []
        gr.report_schema()
        watched = %r
        added = sorted((set(sys.modules) - before) & watched)
        import ftplib
        after_control = sorted((set(sys.modules) - before) & watched)
        print(json.dumps({"added": added, "after_control": after_control}))
        """
    ) % (paths, dependencies, str(EXAMPLES / "s17_input.synthetic.json"), FORBIDDEN_MODULES | NONDETERMINISTIC_MODULES)
    run = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True, timeout=120)
    assert run.returncode == 0, run.stderr[-2000:]
    return json.loads(run.stdout.strip().splitlines()[-1])


def test_a_fresh_interpreter_that_built_and_rendered_a_report_has_loaded_no_network_module():
    assert _fresh_interpreter_report()["added"] == []


def test_the_fresh_interpreter_check_can_fail():
    """Negative control: a forbidden module imported after the baseline is reported."""
    assert "ftplib" in _fresh_interpreter_report()["after_control"]


# ------------------------------------------------------------------------------------------------------------------------------------ hygiene
def shipped_files():
    for path in sorted(PACKAGE_DIR.rglob("*")):
        if path.is_file() and "__pycache__" not in path.parts and path.suffix in {".py", ".json", ".md", ".html", ".toml", ".txt"}:
            yield path


def test_no_shipped_file_holds_an_address_a_token_a_key_block_or_a_proxy_host():
    rules = {
        "email address": re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+\.[A-Za-z]{2,}"),
        "token-shaped string": re.compile(
            "|".join(["gh" + "[pousr]_[A-Za-z0-9]{20,}", "sk" + "-[A-Za-z0-9]{20,}", "xox" + "[abprs]-[A-Za-z0-9-]{10,}", "AKIA" + "[0-9A-Z]{16}"])
        ),
        "key block": re.compile("-----BEGIN [A-Z ]*" + "PRIVATE KEY"),
        "bearer header": re.compile("Bearer" + r"\s+[A-Za-z0-9._-]{16,}"),
        "proxy host": re.compile("|".join(["ez" + "proxy", r"\.proxy\.", "lib" + "proxy"]), re.I),
        "session address": re.compile(r"session[_-]?id\s*[:=]\s*[A-Za-z0-9]{12,}", re.I),
    }
    for path in shipped_files():
        text = path.read_text(encoding="utf-8")
        for name, rx in rules.items():
            assert not rx.search(text), (path.relative_to(PACKAGE_DIR), name)


def test_every_example_file_says_it_is_synthetic():
    for name in ("s17_input.synthetic.json", "s17_report.synthetic.json", "method_cards.synthetic.json"):
        document = json.loads((EXAMPLES / name).read_text(encoding="utf-8"))
        assert "SYNTHETIC" in document.get("_label", ""), name
    assert json.loads((EXAMPLES / "card_inputs.synthetic.json").read_text(encoding="utf-8"))["example_marker"] == "SYNTHETIC_EXAMPLE_NOT_REAL_DATA"
    for name in ("s17_report.synthetic.md", "s17_report.synthetic.html"):
        assert "SYNTHETIC EXAMPLE" in (EXAMPLES / name).read_text(encoding="utf-8"), name


def test_the_example_input_holds_invented_names_only():
    text = (EXAMPLES / "s17_input.synthetic.json").read_text(encoding="utf-8")
    assert "SYNTH-CASE-0001" in text and "GENE_A" in text
    assert not re.search(r"\b(?:patient|proband)\s+[A-Z][a-z]+\b", text)


def test_the_readme_makes_no_positive_clinical_claim():
    lines = (PACKAGE_DIR / "README.md").read_text(encoding="utf-8").splitlines()
    offenders = [line for line in lines if not line.startswith(("|", "```")) and scan_text(line)]
    assert offenders == []


def test_the_package_pins_only_its_own_name_version_and_dependencies():
    text = (PACKAGE_DIR / "pyproject.toml").read_text(encoding="utf-8")
    assert 'name = "genoarch-report"' in text and 'version = "0.1.0"' in text
    assert "[tool.ruff" not in text and "[tool.pytest" not in text
