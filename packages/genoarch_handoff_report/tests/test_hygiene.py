"""Hygiene: no network, research-use-only wording, no workspace paths, synthetic markers, dependency list and syntax level of the package itself."""

import ast
import json
import re
import subprocess
import sys
import textwrap
from pathlib import Path

import genoarch_handoff_report
import pytest
from genoarch_handoff_report import DECISIONS, DEFAULT_PICKS, OPEN_ITEMS, REFUSALS
from genoarch_handoff_report.example import golden_text, run_example
from handoff_helpers import EXAMPLES, example_input

PACKAGE_DIR = Path(__file__).resolve().parent.parent
SOURCE_DIR = PACKAGE_DIR / "genoarch_handoff_report"
NOTICE = "SYNTHETIC, not a real person"
DOCS_DIR = PACKAGE_DIR.parent.parent / "docs" / "impl" / "IMP51"
# the scope guard of the platform: no diagnosis, treatment, dose, readiness for patients, clinical claim or safety claim in anything this package writes
FORBIDDEN = re.compile(
    r"\b(diagnos\w*|treat\w*|therap\w*|dos(?:e|es|ing|age)|patient-ready|clinical\w*|safe|safely|safety|pathogenic call for care)\b", re.IGNORECASE
)


def strings_in(value):
    """Every string inside a nested structure (keys and values)."""
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for key, item in value.items():
            yield from strings_in(key)
            yield from strings_in(item)
    elif isinstance(value, (list, tuple)):
        for item in value:
            yield from strings_in(item)


def package_files():
    return sorted(
        p for p in PACKAGE_DIR.rglob("*") if p.is_file() and "__pycache__" not in p.parts and p.suffix in (".py", ".md", ".json", ".txt", ".toml", ".tsv")
    )


def test_importing_the_library_opens_no_connection_and_loads_no_client_module():
    script = textwrap.dedent(
        """
        import json, socket, sys
        def refuse(*args, **kwargs):
            raise RuntimeError("network call at import")
        socket.socket.connect = refuse
        socket.create_connection = refuse
        socket.getaddrinfo = refuse
        before = set(sys.modules)
        for entry in json.loads(sys.argv[1]):
            sys.path.insert(0, entry)
        import genoarch_handoff_report  # noqa: F401
        clients = ("http.client", "urllib.request", "ssl", "requests", "httpx", "aiohttp", "ftplib", "smtplib", "urllib3", "xmlrpc.client")
        print(json.dumps(sorted(m for m in set(sys.modules) - before if m in clients)))
        """
    )
    packages = PACKAGE_DIR.parent
    paths = [str(PACKAGE_DIR), str(packages.parent / "core"), *(str(p) for p in sorted(packages.iterdir()) if p.is_dir())]
    done = subprocess.run([sys.executable, "-I", "-c", script, json.dumps(paths)], capture_output=True, text=True, timeout=120, check=False)
    assert done.returncode == 0, done.stderr[-400:]
    assert json.loads(done.stdout.strip().splitlines()[-1]) == []  # compared before and after: the import adds no client module


def test_no_source_file_imports_a_network_client():
    banned = {"socket", "ssl", "http", "urllib", "requests", "httpx", "aiohttp", "ftplib", "smtplib", "urllib3", "xmlrpc", "subprocess"}
    for path in SOURCE_DIR.rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            names = [a.name for a in node.names] if isinstance(node, ast.Import) else [node.module or ""] if isinstance(node, ast.ImportFrom) else []
            assert not {n.split(".")[0] for n in names} & banned, path.name


def test_every_string_the_package_writes_passes_the_scope_guard():
    emitted = list(strings_in({code: row[0] for code, row in REFUSALS.items()}))
    emitted += list(strings_in(DECISIONS)) + [f"{i.what} {i.needs} {i.kind}" for i in OPEN_ITEMS]
    table = {k: dict(v) if hasattr(v, "items") else v for k, v in vars(DEFAULT_PICKS).items()}
    table["resolve_tokens"] = list(DEFAULT_PICKS.resolve_tokens.values())  # the keys are the first words of S06's own sentences, which are matched, not written
    emitted += list(strings_in(table))
    data = example_input()
    data.pop("s06_verdicts")  # the S06 package writes these sentences (one has the word clinically, VER13 and PATCH_NOTES); they pass through unchanged
    emitted += list(strings_in(data)) + [golden_text(run_example(example_input()))]
    result = run_example(example_input())
    for envelope in result["report_input"]["envelopes"][4:]:  # the envelopes of S05 to S08 that the adapters wrote, without the S06 pass-through
        if envelope["stage"] != "S06":
            emitted += list(strings_in(envelope))
    hits = sorted({m.group(0) for text in emitted for m in FORBIDDEN.finditer(text)})
    assert hits == [], hits


def test_the_readme_and_the_docs_hold_the_same_line():
    for path in [PACKAGE_DIR / "README.md", *sorted(DOCS_DIR.glob("*.md"))]:
        if path.exists():
            assert FORBIDDEN.findall(path.read_text(encoding="utf-8")) == [], path.name


def test_no_committed_file_names_a_workspace_path_or_a_personal_identifier():
    # the directory names are joined at run time so that this file holds no workspace path itself
    dir_patterns = ["/" + part + "/" for part in ("ho" + "me", "ro" + "ot", "tm" + "p", "Us" + "ers")]
    patterns = [re.compile(re.escape(p)) for p in dir_patterns]
    patterns += [re.compile(p) for p in (r"[A-Za-z]:\\\\", r"\b[\w.+-]+@[\w-]+\.[\w.]+\b", r"https?://")]
    roots = [PACKAGE_DIR, *([DOCS_DIR] if DOCS_DIR.exists() else [])]
    for root in roots:
        for path in sorted(
            p for p in root.rglob("*") if p.is_file() and "__pycache__" not in p.parts and p.suffix in (".py", ".md", ".json", ".txt", ".toml", ".tsv")
        ):
            if path.name == "test_hygiene.py":
                continue
            text = path.read_text(encoding="utf-8")
            for pattern in patterns:
                assert not pattern.search(text), (path.name, pattern.pattern)


def test_example_files_carry_the_synthetic_marker():
    for path in sorted(EXAMPLES.glob("*.txt")) + sorted(EXAMPLES.glob("*.md")):
        assert path.read_text(encoding="utf-8").splitlines()[0] == NOTICE, path.name
    for path in sorted(EXAMPLES.glob("*.json")) + sorted((PACKAGE_DIR / "tests" / "fixtures").glob("*.json")):
        assert json.loads(path.read_text(encoding="utf-8"))["synthetic_notice"] == NOTICE, path.name
    golden = (EXAMPLES / "worked_example.golden.txt").read_bytes()
    assert golden.endswith(b"\n") and b"\r" not in golden and golden == golden_text(run_example(example_input())).encode("utf-8")  # byte-stable


def test_the_source_uses_only_syntax_of_python_3_10():
    for path in SOURCE_DIR.rglob("*.py"):
        ast.parse(path.read_text(encoding="utf-8"), filename=path.name, feature_version=(3, 10))
    for path in sorted((PACKAGE_DIR / "tests").glob("*.py")) + [PACKAGE_DIR / "conftest.py"]:
        ast.parse(path.read_text(encoding="utf-8"), filename=path.name, feature_version=(3, 10))


def test_pyproject_declares_every_sibling_package_the_source_imports():
    imported = set()
    for path in SOURCE_DIR.rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            names = (
                [a.name for a in node.names]
                if isinstance(node, ast.Import)
                else [node.module or ""]
                if isinstance(node, ast.ImportFrom) and not node.level
                else []
            )
            imported |= {n.split(".")[0] for n in names if n.startswith("genoarch_") and n.split(".")[0] != "genoarch_handoff_report"}
    declared = set(re.findall(r'"(genoarch-[a-z0-9-]+)>=', (PACKAGE_DIR / "pyproject.toml").read_text(encoding="utf-8")))
    assert {name.replace("_", "-") for name in imported} == declared  # the gap that VER13-018 and VER15-10 to VER15-12 name in other packages
    conftest = (PACKAGE_DIR / "conftest.py").read_text(encoding="utf-8")
    assert all(f'"{name}"' in conftest for name in imported)  # and every one of them is on the test path


def test_pyproject_has_a_name_a_version_and_dependencies_only():
    text = (PACKAGE_DIR / "pyproject.toml").read_text(encoding="utf-8")
    assert 'name = "genoarch-handoff-report"' in text and 'version = "0.1.0"' in text and genoarch_handoff_report.__version__ == "0.1.0"


def test_every_public_name_exists_and_every_module_has_a_docstring():
    assert all(hasattr(genoarch_handoff_report, name) for name in genoarch_handoff_report.__all__)
    for path in SOURCE_DIR.glob("*.py"):
        assert ast.get_docstring(ast.parse(path.read_text(encoding="utf-8"))), path.name


def test_refusal_messages_never_repeat_an_input():
    from genoarch_handoff_report import HandoffRefusal, hgvsg_to_key, to_pinref

    secret = "chrZ:g.1A>Q-canary-value"
    with pytest.raises(HandoffRefusal) as caught:
        hgvsg_to_key(secret, "GRCh38")
    assert "canary" not in str(caught.value) and caught.value.__cause__ is None and caught.value.__context__ is None
    with pytest.raises(HandoffRefusal) as wrapped:  # a refusal that wraps a validation error of another package hides it, so no traceback repeats the value
        to_pinref({"pin_id": 1, "resource": "canary-value", "release": "r", "published_at": "not a date", "date_quality": "release"})
    assert "canary" not in str(wrapped.value) and wrapped.value.__cause__ is None and wrapped.value.__suppress_context__
    assert all("\n" not in message for message, _ in REFUSALS.values())


def test_no_refusal_is_raised_inside_an_except_block_without_hiding_the_cause():
    for path in SOURCE_DIR.glob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.ExceptHandler):
                for sub in ast.walk(node):
                    assert not (isinstance(sub, ast.Raise) and sub.exc is not None and sub.cause is None), (path.name, sub.lineno)
