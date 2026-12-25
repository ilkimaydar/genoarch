"""No network: the guard in conftest refuses sockets, and the package imports no module that could reach the network, the clock or the disk."""

import ast
import os
import socket
from pathlib import Path

import pytest

SOURCE = Path(__file__).resolve().parent.parent / "genoarch_interop"
FORBIDDEN = (
    "socket",
    "ssl",
    "http",
    "urllib",
    "urllib3",
    "httpx",
    "requests",
    "aiohttp",
    "ftplib",
    "smtplib",
    "telnetlib",
    "xmlrpc",
    "asyncio",
    "websockets",
    "subprocess",
    "multiprocessing",
    "ctypes",
    "time",
    "datetime",
    "random",
    "secrets",
    "uuid",
    "os",
    "pathlib",
    "shutil",
    "tempfile",
    "glob",
    "sqlite3",
    "pickle",
)


def imported_roots(path: Path) -> set[str]:
    roots: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            roots.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            roots.add(node.module.split(".")[0])
    return roots


@pytest.mark.parametrize("path", sorted(SOURCE.glob("*.py")), ids=lambda p: p.name)
def test_a_source_file_imports_nothing_that_reaches_outside_the_process(path):
    assert imported_roots(path) & set(FORBIDDEN) == set()


@pytest.mark.parametrize("path", sorted(SOURCE.glob("*.py")), ids=lambda p: p.name)
def test_a_source_file_does_not_open_files_or_print(path):
    calls = {node.func.id for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))) if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)}
    assert calls & {"open", "print", "input", "exec", "eval", "__import__"} == set()


def test_the_guard_refuses_a_connection():
    if os.environ.get("GENOARCH_ALLOW_NETWORK") == "1":
        pytest.skip("GENOARCH_ALLOW_NETWORK=1 lifts the guard")
    with pytest.raises(OSError, match="refuse network access"):
        socket.create_connection(("192.0.2.1", 9), timeout=0.1)


def test_the_guard_refuses_a_name_lookup_and_a_raw_connect():
    if os.environ.get("GENOARCH_ALLOW_NETWORK") == "1":
        pytest.skip("GENOARCH_ALLOW_NETWORK=1 lifts the guard")
    with pytest.raises(OSError, match="refuse network access"):
        socket.getaddrinfo("example.invalid", 80)
    with socket.socket() as sock, pytest.raises(OSError, match="refuse network access"):
        sock.connect(("192.0.2.1", 9))


def test_the_whole_pipeline_runs_with_the_guard_on():
    from genoarch_interop import attach_genotypes, export_level1, import_phenopacket, read_ped, read_vcf
    from genoarch_schema import CaseSpec

    from .helpers import fixture_text, trio_family

    result = import_phenopacket(trio_family(), case_id="case_synth00001", created_year=2026)
    assert result.case is not None
    assert export_level1(result.case, hpo_version="2026-12-09").artefact["metaData"]["phenopacketSchemaVersion"] == "2.0"
    vcf = read_vcf(fixture_text("vcf", "trio_grch38.synthetic.vcf"))
    ped = read_ped(fixture_text("ped", "trio.synthetic.ped"))
    assert vcf.ok and ped.ok
    attached = attach_genotypes(CaseSpec(case_id="case_synth00001", created_year=2026, requested_stages=["phenotype_rank"]), vcf, ped)
    assert attached.ok and attached.case is not None
