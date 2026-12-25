"""The worked example against its golden file, and the hygiene rules of the R13 brief (no path, no network, SYNTHETIC headers, wording scan)."""

import ast
import re
import subprocess
import sys
from pathlib import Path

from genoarch_svcnv_ext import example, scan_object, scan_text
from genoarch_svcnv_ext.constants import SYNTHETIC_NOTICE

PACKAGE = Path(__file__).resolve().parent.parent
FILES = [p for p in PACKAGE.rglob("*") if p.is_file() and "__pycache__" not in p.parts and p.suffix in {".py", ".md", ".json", ".tsv", ".toml", ".txt"}]


def test_golden_output_is_byte_stable():
    first, second = example.render(example.run()), example.render(example.run())
    assert first == second == example.golden_text()


def test_example_output_passes_the_wording_scan_and_names_the_decisions():
    out = example.run()
    assert scan_object(out) == [] and out["label"] == "research triage" and out["synthetic_notice"] == SYNTHETIC_NOTICE
    labels = [r["label"] for r in out["corpus"]["default_assumed"] + out["gene_overlap"]["default_assumed"] + out["repeats"]["default_assumed"]]
    assert labels == ["DEFAULT_ASSUMED"] * 3


def test_every_example_file_is_marked_synthetic():
    for path in sorted((PACKAGE / "examples").glob("*.*")):
        text = path.read_text(encoding="utf-8")
        if path.suffix == ".json":
            assert f'"synthetic_notice": "{SYNTHETIC_NOTICE}"' in text, path.name
        else:
            assert text.splitlines()[0] == SYNTHETIC_NOTICE, path.name
    for path in sorted((PACKAGE / "tests" / "fixtures").glob("*.*")):
        assert path.read_text(encoding="utf-8").splitlines()[0] == SYNTHETIC_NOTICE, path.name


def test_no_absolute_workspace_path_address_or_credential_in_any_file():
    patterns = [
        "/" + "home/" + "claude",
        "/" + "root/",
        "/" + "tmp/",
        r"https?://[^\s\"')]*idm\.oclc",
        r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[a-z]{2,}",
        r"(?i)bearer\s+[a-z0-9]{12,}",
    ]
    for path in FILES:
        text = path.read_text(encoding="utf-8", errors="replace")
        for pattern in patterns:
            assert not re.search(pattern, text), f"{path.name}: {pattern}"


def test_the_library_imports_no_network_module_and_opens_no_address():
    banned = {"socket", "urllib", "http", "requests", "httpx", "ssl", "ftplib", "smtplib"}
    for path in (PACKAGE / "genoarch_svcnv_ext").glob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            names = (
                [a.name.split(".")[0] for a in node.names]
                if isinstance(node, ast.Import)
                else [node.module.split(".")[0]]
                if isinstance(node, ast.ImportFrom) and node.module and node.level == 0
                else []
            )
            assert not banned & set(names), f"{path.name} imports {banned & set(names)}"


def test_importing_the_library_loads_no_new_network_module():
    code = (
        "import sys\nsys.path[:0] = sys.argv[1:]\nbefore = set(sys.modules)\nimport genoarch_svcnv_ext\n"
        "new = {m.split('.')[0] for m in set(sys.modules) - before}\nprint(sorted(new & {'requests', 'httpx', 'ftplib', 'smtplib'}))"
    )
    paths = [str(PACKAGE)] + [
        str(PACKAGE.parent / n)
        for n in ("genoarch_schema", "genoarch_prov", "genoarch_dag", "genoarch_interop", "genoarch_connectors", "genoarch_svcnv", "genoarch_casebook")
    ]
    result = subprocess.run([sys.executable, "-c", code, *paths], capture_output=True, text=True, check=True)
    assert result.stdout.strip() == "[]"


def test_a_connection_attempt_is_refused_inside_the_tests():
    import socket

    import pytest

    with pytest.raises(OSError) as refused:
        socket.create_connection(("192.0.2.1", 9))
    assert type(refused.value).__name__ == "NetworkRefused"  # the guard of conftest.py, not a real connection error


def test_decision_ids_in_the_readme_match_the_code():
    readme = (PACKAGE / "README.md").read_text(encoding="utf-8")
    from genoarch_svcnv_ext.decisions import DECISION_SPECS

    assert all(spec.decision_id in readme for spec in DECISION_SPECS)
    assert scan_text("Research use only. Not a diagnosis.") == []
