"""The no-network rule, the no-wall-clock rule and the dependency rule, proved by running the code and by scanning its source."""
import ast
import socket
import sys
from pathlib import Path

import pytest
from genoarch_dag import worked_example as we

PACKAGE_DIR = Path(__file__).resolve().parents[1]
SOURCE = sorted((PACKAGE_DIR / "genoarch_dag").glob("*.py"))
NETWORK_MODULES = {"socket", "http", "urllib", "requests", "httpx", "ssl", "ftplib", "smtplib", "telnetlib", "xmlrpc", "aiohttp", "websockets", "subprocess"}
CLOCK_CALLS = {("time", "time"), ("time", "sleep"), ("time", "monotonic"), ("time", "perf_counter"), ("time", "time_ns"), ("datetime", "now"),
               ("datetime", "utcnow"), ("datetime", "today"), ("date", "today"), ("os", "urandom"), ("uuid", "uuid4"), ("uuid", "uuid1")}


def parse(path):
    return ast.parse(path.read_text(encoding="utf-8"), filename=str(path))


def imported_roots(tree):
    roots = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            roots |= {a.name.split(".")[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            roots.add(node.module.split(".")[0])
    return roots


def clock_calls(tree):
    found = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Name):
            if (node.func.value.id, node.func.attr) in CLOCK_CALLS:
                found.append((node.func.value.id, node.func.attr, node.lineno))
    return found


def random_misuse(tree):
    bad = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Name) and node.func.value.id == "random":
            if node.func.attr != "Random" or not (node.args or node.keywords):
                bad.append((node.func.attr, node.lineno))
    return bad


def test_the_scanners_catch_what_they_are_meant_to_catch():
    source = "import socket\nfrom urllib.request import urlopen\nimport time, random\ntime.time()\nrandom.random()\nrandom.Random()\nrandom.Random(3)\n"
    tree = ast.parse(source)
    assert imported_roots(tree) >= {"socket", "urllib", "time", "random"} and imported_roots(tree) & NETWORK_MODULES == {"socket", "urllib"}
    assert clock_calls(tree) == [("time", "time", 4)] and random_misuse(tree) == [("random", 5), ("Random", 6)]
    assert clock_calls(ast.parse("clock.now()\nrng = random.Random(seed)")) == [] and random_misuse(ast.parse("random.Random(seed)")) == []


def test_the_source_files_were_found():
    assert len(SOURCE) >= 15 and "runner.py" in {p.name for p in SOURCE}


@pytest.mark.parametrize("path", SOURCE, ids=lambda p: p.name)
def test_no_module_imports_a_network_or_process_library(path):
    assert imported_roots(parse(path)) & NETWORK_MODULES == set()


@pytest.mark.parametrize("path", SOURCE, ids=lambda p: p.name)
def test_every_import_is_standard_library_or_the_package_itself(path):
    allowed = set(sys.stdlib_module_names) | {"genoarch_dag", "genoarch_prov", "__future__"}
    assert imported_roots(parse(path)) - allowed == set()


@pytest.mark.parametrize("path", [p for p in SOURCE if p.name != "clock.py"], ids=lambda p: p.name)
def test_only_the_clock_module_touches_real_time_or_system_randomness(path):
    assert clock_calls(parse(path)) == []


@pytest.mark.parametrize("path", SOURCE, ids=lambda p: p.name)
def test_no_module_uses_the_global_random_generator_or_an_unseeded_one(path):
    assert random_misuse(parse(path)) == []


def test_the_system_clock_is_never_a_default():
    for path in SOURCE:
        for node in ast.walk(parse(path)):
            if isinstance(node, ast.FunctionDef):
                defaults = node.args.defaults + [d for d in node.args.kw_defaults if d is not None]
                assert not any(isinstance(d, ast.Call) and getattr(d.func, "id", "") == "SystemClock" for d in defaults), node.name


def test_pyproject_declares_no_runtime_dependency():
    text = (PACKAGE_DIR / "pyproject.toml").read_text(encoding="utf-8")
    assert "dependencies = []" in text and 'name = "genoarch-dag"' in text and 'version = "0.1.0"' in text


def test_running_the_whole_worked_example_opens_no_socket(monkeypatch, tmp_path, capsys):
    def refuse(*args, **kwargs):
        raise AssertionError("network access attempted")

    monkeypatch.setattr(socket, "socket", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)
    monkeypatch.setattr(socket, "getaddrinfo", refuse)
    monkeypatch.setattr(socket, "gethostbyname", refuse)
    assert we.main(["--out", str(tmp_path)]) == 0
    assert "FAIL" not in capsys.readouterr().out
