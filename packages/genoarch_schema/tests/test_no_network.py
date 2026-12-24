"""The package never touches the network, and the test run refuses it (the brief's no-network rule)."""
import ast
import os
import socket
import subprocess
import sys
from pathlib import Path

import pytest

PACKAGE_ROOT = Path(__file__).resolve().parent.parent
SOURCE = PACKAGE_ROOT / "genoarch_schema"
NETWORK_MODULES = {"socket", "ssl", "http", "urllib", "httpx", "requests", "aiohttp", "ftplib", "smtplib", "telnetlib", "xmlrpc", "websocket"}
NETWORK_ALLOWED = os.environ.get("GENOARCH_ALLOW_NETWORK") == "1"

pytestmark = pytest.mark.skipif(NETWORK_ALLOWED, reason="GENOARCH_ALLOW_NETWORK=1 lifts the network guard these tests check")


def test_a_connection_attempt_and_a_name_lookup_are_refused_during_the_tests():
    with pytest.raises(OSError, match="refuse network access"):
        socket.create_connection(("example.invalid", 80), timeout=1)
    with pytest.raises(OSError, match="refuse network access"):
        socket.getaddrinfo("example.invalid", 80)
    sock = socket.socket()
    try:
        with pytest.raises(OSError, match="refuse network access"):
            sock.connect(("192.0.2.1", 80))  # an address reserved for documentation
        with pytest.raises(OSError, match="refuse network access"):
            sock.connect_ex(("192.0.2.1", 80))
    finally:
        sock.close()


def _imported_modules(path: Path) -> set:
    names = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            names.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            names.add(node.module.split(".")[0])
    return names


def test_no_module_of_the_package_imports_anything_that_can_open_a_connection():
    sources = sorted(SOURCE.glob("*.py"))
    assert len(sources) >= 10
    offenders = {path.name: sorted(_imported_modules(path) & NETWORK_MODULES) for path in sources if _imported_modules(path) & NETWORK_MODULES}
    assert offenders == {}


def test_no_module_of_the_package_calls_a_dynamic_import_or_an_environment_reader():
    for path in sorted(SOURCE.glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        called = {node.func.id for node in ast.walk(tree) if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)}
        attributes = {node.attr for node in ast.walk(tree) if isinstance(node, ast.Attribute)}
        assert not ({"__import__", "eval", "exec"} & called), path.name
        assert not ({"environ", "getenv"} & attributes), path.name


WORKED_FLOW = """
import sys
sys.path.insert(0, sys.argv[1])
import importlib.metadata  # pydantic calls it at the first model class; on Python 3.11 and 3.12 it imports socket itself (INT01)
sys.modules['socket'] = None  # any import of socket from here on raises ImportError
import genoarch_schema as g
case = g.CaseSpec.model_validate({
    'schema_version': '2.0', 'case_id': 'case_synth00001', 'created_year': 2026, 'f1_case_ref': 'SYNTH-0001',
    'phenotype_terms': [{'hpo_id': 'HP:0001250', 'status': 'present'}], 'requested_stages': ['phenotype_rank'],
})
assert g.completeness_triage(case, None).verdict == 'HOLD'
assert g.json_schema('CaseSpec')['title'] == 'CaseSpec'
assert g.from_phenopacket(g.to_phenopacket(case, hpo_version='v2026-01-01'), case_id='case_synth00002', created_year=2026).case is not None
assert len(g.sha256_hex({'a': 1})) == 64
"""


def test_the_main_functions_run_in_a_process_where_the_socket_module_cannot_be_imported():
    done = subprocess.run([sys.executable, "-I", "-c", WORKED_FLOW, str(PACKAGE_ROOT)], capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stderr[-600:]
