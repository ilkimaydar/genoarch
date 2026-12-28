"""The no-network rule, the no-wall-clock rule and the dependency rule for genoarch_prov, proved by running the code and by scanning its source."""
import ast
import socket
import sys
from pathlib import Path

import pytest
from genoarch_prov import ProvenanceLog, build_run_crate, validate_crate_dir, validate_run_crate, verify_chain, write_run_crate
from prov_helpers import example_events, example_record

PACKAGE_DIR = Path(__file__).resolve().parents[1]
SOURCE = sorted((PACKAGE_DIR / "genoarch_prov").glob("*.py"))
NETWORK_MODULES = {"socket", "http", "urllib", "requests", "httpx", "ssl", "ftplib", "smtplib", "telnetlib", "xmlrpc", "aiohttp", "websockets", "subprocess"}
RANDOM_MODULES = {"random", "secrets"}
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


def test_the_scanners_catch_what_they_are_meant_to_catch():
    source = "import socket\nfrom urllib.request import urlopen\nimport time, random\ntime.time()\nuuid.uuid4()\n"
    tree = ast.parse(source)
    assert imported_roots(tree) & NETWORK_MODULES == {"socket", "urllib"} and imported_roots(tree) & RANDOM_MODULES == {"random"}
    assert clock_calls(tree) == [("time", "time", 4), ("uuid", "uuid4", 5)] and clock_calls(ast.parse("clock.now()\nvalue = at")) == []


def test_the_source_files_were_found():
    assert {p.name for p in SOURCE} >= {"canonical.py", "chain.py", "crate.py", "validate.py", "errors.py", "__init__.py"}


@pytest.mark.parametrize("path", SOURCE, ids=lambda p: p.name)
def test_no_module_imports_a_network_or_process_library(path):
    assert imported_roots(parse(path)) & NETWORK_MODULES == set()


@pytest.mark.parametrize("path", SOURCE, ids=lambda p: p.name)
def test_every_import_is_standard_library_or_the_package_itself(path):
    assert imported_roots(parse(path)) - (set(sys.stdlib_module_names) | {"genoarch_prov", "__future__"}) == set()


@pytest.mark.parametrize("path", SOURCE, ids=lambda p: p.name)
def test_no_module_reads_the_wall_clock_or_system_randomness(path):
    assert clock_calls(parse(path)) == [] and imported_roots(parse(path)) & RANDOM_MODULES == set()


def test_pyproject_declares_no_runtime_dependency():
    text = (PACKAGE_DIR / "pyproject.toml").read_text(encoding="utf-8")
    assert "dependencies = []" in text and 'name = "genoarch-prov"' in text and 'version = "0.1.0"' in text


def test_the_whole_flow_opens_no_socket(monkeypatch, tmp_path):
    def refuse(*args, **kwargs):
        raise AssertionError("network access attempted")

    monkeypatch.setattr(socket, "socket", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)
    monkeypatch.setattr(socket, "getaddrinfo", refuse)
    monkeypatch.setattr(socket, "gethostbyname", refuse)
    log = ProvenanceLog(tmp_path / "prov.jsonl")
    chained = [log.append(e["kind"], **{k: v for k, v in e.items() if k != "kind"}) for e in example_events()]
    assert verify_chain(log.path, anchor=log.anchor()).ok
    write_run_crate(tmp_path / "crate", example_record(), events=chained)
    assert validate_crate_dir(tmp_path / "crate") == []
    crate, sidecar = build_run_crate(example_record(), events=chained)
    assert validate_run_crate(crate, sidecar) == []


def test_the_log_and_the_exporter_write_only_the_files_they_are_given(tmp_path):
    log = ProvenanceLog(tmp_path / "logs" / "prov.jsonl")
    for e in example_events()[:3]:
        log.append(e["kind"], **{k: v for k, v in e.items() if k != "kind"})
    write_run_crate(tmp_path / "crate", example_record())
    assert sorted(p.name for p in (tmp_path / "logs").iterdir()) == ["prov.jsonl"]
    assert sorted(p.name for p in (tmp_path / "crate").iterdir()) == ["ro-crate-metadata.json", "udp-run-sidecar.json"]
    assert sorted(p.name for p in tmp_path.iterdir()) == ["crate", "logs"]
