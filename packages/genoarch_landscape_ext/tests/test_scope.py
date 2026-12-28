"""Scope, identifier and network hygiene: research-use-only wording, no identifiers or workspace paths in files, Python 3.10 syntax, no network in a
fresh interpreter."""

import ast
import json
import re
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest
from genoarch_landscape_ext.audit import scan_emitted
from genoarch_landscape_ext.defaults import DECISIONS

from .helpers import EXAMPLES

PACKAGE_DIR = Path(__file__).resolve().parent.parent
LIBRARY = PACKAGE_DIR / "genoarch_landscape_ext"
TEXT_FILES = [
    p for p in PACKAGE_DIR.rglob("*") if p.is_file() and p.suffix in {".py", ".md", ".json", ".toml", ".txt", ".tsv", ".xml"} and "__pycache__" not in p.parts
]


def _docstring_nodes(tree):
    nodes = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and node.body and isinstance(node.body[0], ast.Expr):
            if isinstance(node.body[0].value, ast.Constant) and isinstance(node.body[0].value.value, str):
                nodes.add(id(node.body[0].value))
    return nodes


def test_no_string_the_library_can_emit_holds_a_scope_word():
    """Every string constant of the library except docstrings and the lexicon of `audit.py` (which holds the word lists themselves) is scanned."""
    found = {}
    for path in sorted(LIBRARY.glob("*.py")):
        if path.name == "audit.py":
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        skip = _docstring_nodes(tree)
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in skip:
                hits = scan_emitted([node.value])
                if hits:
                    found[f"{path.name}:{node.lineno}"] = hits
    assert found == {}


def test_the_decision_texts_and_the_example_report_hold_no_scope_word():
    assert scan_emitted([d.meaning for d in DECISIONS.values()]) == []
    assert scan_emitted([(EXAMPLES / "golden" / "report.golden.json").read_text(encoding="utf-8")]) == []


def test_no_email_key_proxy_host_or_workspace_path_in_any_file():
    at, dot = "@", "."
    patterns = {
        "email": re.compile(r"[A-Za-z0-9_.+-]+" + at + r"[A-Za-z0-9-]+\." + r"[A-Za-z]{2,}"),
        "proxy": re.compile("idm" + dot + "oclc"),
        "key prefix": re.compile(r"\b(?:" + "|".join(["hf_", "ghp_", "sk-", "AIza"]) + r")[A-Za-z0-9_-]{16,}"),
        "workspace path": re.compile("(?:/" + "home/|/" + "root/|/" + "tmp/|/" + "mnt/)"),
    }
    hits = []
    for path in TEXT_FILES:
        if path.name == "test_scope.py":
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        hits += [f"{path.name}:{name}" for name, pattern in patterns.items() if pattern.search(text)]
    assert hits == []


def parse_as_3_10(text):
    """The one place that names the oldest supported syntax level; the check after the next test proves that it refuses newer syntax (VER23-020)."""
    return ast.parse(text, feature_version=(3, 10))


def test_the_library_parses_as_python_3_10():
    paths = sorted(LIBRARY.glob("*.py")) + sorted((PACKAGE_DIR / "tests").glob("*.py"))
    modules = [parse_as_3_10(path.read_text(encoding="utf-8")) for path in paths]
    assert len(modules) == len(paths)
    assert sum(1 for path in paths if path.parent == LIBRARY) >= 15  # the library modules are inside the list that was parsed (15 when this test was written)
    assert sum(1 for path in paths if path.parent != LIBRARY) >= 1  # and so are the test files: a tests glob that finds nothing fails here (VER30A-006)
    assert all(isinstance(module, ast.Module) for module in modules)


@pytest.mark.parametrize(
    "source",
    ["type Alias = int\n", "try:\n    pass\nexcept* ValueError:\n    pass\n", "def f[T](x: T) -> T:\n    return x\n"],
    ids=["type_statement_3_12", "except_star_3_11", "type_parameters_3_12"],
)
def test_the_3_10_check_refuses_syntax_of_a_later_version(source):
    with pytest.raises(SyntaxError):
        parse_as_3_10(source)


def test_the_library_imports_no_network_module_directly():
    forbidden = {"socket", "ssl", "http", "urllib", "urllib3", "requests", "httpx", "aiohttp", "ftplib", "smtplib", "subprocess", "asyncio"}
    for path in sorted(LIBRARY.glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        names = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                names.update(item.name.split(".")[0] for item in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
                names.add(node.module.split(".")[0])
        assert not names & forbidden, path.name


def test_a_fresh_interpreter_opens_no_connection_while_running_the_whole_example(tmp_path):
    """Compare before and after: patch every connection entry point to record a call, run the example, and expect no call (the module list is not
    asserted: pydantic loads socket on 3.12)."""
    code = textwrap.dedent(
        """
        import json, socket, sys
        from pathlib import Path
        calls = []
        def record(*a, **k):
            calls.append("call")
            raise OSError("refused")
        socket.socket.connect = record
        socket.socket.connect_ex = record
        socket.create_connection = record
        socket.getaddrinfo = record
        before = set(sys.modules)
        from genoarch_landscape_ext.pipeline import run_pipeline, dump_report
        result = run_pipeline(Path(sys.argv[1]))
        loaded = set(sys.modules) - before
        clients = sorted(m for m in loaded if m.split(".")[0] in {"requests", "httpx", "urllib3", "aiohttp"})
        print(json.dumps({"calls": len(calls), "third_party_clients": clients, "bytes": len(dump_report(result))}))
        """
    )
    root = PACKAGE_DIR.parent
    path = ":".join(
        str(root / name)
        for name in (
            "genoarch_landscape",
            "genoarch_schema",
            "genoarch_prov",
            "genoarch_dag",
            "genoarch_resources",
            "genoarch_connectors",
            "genoarch_landscape_ext",
        )
    )
    env = {"PYTHONPATH": path, "PYTHONDONTWRITEBYTECODE": "1"}
    done = subprocess.run(
        [sys.executable, "-c", code, str(EXAMPLES / "input.synthetic.json")], capture_output=True, text=True, env=env, cwd=tmp_path, check=False
    )  # an empty cwd: nothing is imported from it
    assert done.returncode == 0, done.stderr[-500:]
    out = json.loads(done.stdout)
    assert out["calls"] == 0 and out["third_party_clients"] == [] and out["bytes"] > 1000
