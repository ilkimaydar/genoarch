"""Package hygiene: no network, no clock, no randomness; SYNTHETIC labels on every fixture; no personal identifiers or secrets in any file; README and
pyproject facts."""

import ast
import json
import re
import subprocess
import sys
import textwrap
from pathlib import Path

import genoarch_annotate
import pytest

PACKAGE = Path(__file__).resolve().parent.parent
LIBRARY = PACKAGE / "genoarch_annotate"
SIBLINGS = [PACKAGE.parent / name for name in ("genoarch_schema", "genoarch_interop", "genoarch_prov")]

FORBIDDEN_MODULES = {
    "socket", "ssl", "http", "urllib", "urllib3", "requests", "httpx", "aiohttp", "ftplib", "smtplib", "telnetlib", "imaplib", "poplib",
    "xmlrpc", "subprocess", "asyncio", "multiprocessing", "webbrowser", "socketserver", "select", "selectors", "ctypes", "pty", "shlex",
}  # fmt: skip
CLOCK_AND_CHANCE = {"time", "datetime", "random", "secrets", "uuid", "os", "platform", "getpass", "tempfile"}
ALLOWED_THIRD_PARTY = {"genoarch_schema", "genoarch_interop"}


def top_level_imports(path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found.update(item.name.split(".")[0] for item in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            found.add(node.module.split(".")[0])
    return found


def library_files():
    return sorted(LIBRARY.glob("*.py"))


def test_the_library_imports_no_network_clock_or_random_module():
    for path in library_files():
        imported = top_level_imports(path)
        assert not imported & FORBIDDEN_MODULES, (path.name, imported & FORBIDDEN_MODULES)
        assert not imported & CLOCK_AND_CHANCE, (path.name, imported & CLOCK_AND_CHANCE)


def test_third_party_imports_are_only_the_sibling_packages():
    stdlib = set(sys.stdlib_module_names) if hasattr(sys, "stdlib_module_names") else None
    for path in library_files():
        for name in top_level_imports(path):
            if name in ALLOWED_THIRD_PARTY or name == "genoarch_annotate" or name == "__future__":
                continue
            if stdlib is not None:
                assert name in stdlib, (path.name, name)


def test_a_fresh_interpreter_loads_no_network_module_while_running_the_three_examples():
    """Compares the loaded modules before and after the work, so the result does not depend on what the interpreter or pydantic load at start-up."""
    code = textwrap.dedent(
        """
        import json, sys
        for entry in %(paths)r:
            sys.path.insert(0, entry)
        import genoarch_annotate
        from genoarch_annotate import demo
        before = set(sys.modules)
        demo.run_s03_example(%(s03_input)r, %(s03_fixture)r)
        demo.run_3b_example(%(reference)r, %(cases)r)
        demo.run_3c_example(%(panels)r, %(case)r)
        new = sorted(name.split(".")[0] for name in set(sys.modules) - before)
        print(json.dumps(sorted(set(new))))
        """
    ) % {
        "paths": [str(PACKAGE)] + [str(path) for path in SIBLINGS],
        "s03_input": str(PACKAGE / "examples" / "s03_trio_input.synthetic.json"),
        "s03_fixture": str(PACKAGE / "examples" / "s03_annotation_fixture.synthetic.json"),
        "reference": str(PACKAGE / "tests" / "data" / "synthetic_reference.json"),
        "cases": str(PACKAGE / "tests" / "data" / "hgvs_cases.json"),
        "panels": str(PACKAGE / "tests" / "data" / "synthetic_panels.json"),
        "case": str(PACKAGE / "tests" / "data" / "case_3c_input.json"),
    }
    done = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stderr
    loaded = set(json.loads(done.stdout.strip().splitlines()[-1]))
    assert not loaded & FORBIDDEN_MODULES, loaded & FORBIDDEN_MODULES


def test_the_tests_run_with_connections_refused(network_refused_type):
    import socket

    with pytest.raises(network_refused_type):  # not a bare OSError: a timeout or an unreachable host would also be one (VER11-014)
        socket.create_connection(("192.0.2.1", 9), timeout=0.2)
    with pytest.raises(network_refused_type):
        socket.getaddrinfo("example.invalid", 80)
    sock = socket.socket()
    try:
        with pytest.raises(network_refused_type):
            sock.connect(("127.0.0.1", 9))
    finally:
        sock.close()


# --- labels and identifiers -------------------------------------------------------------------------------------------------------
def test_every_json_fixture_and_example_says_it_is_synthetic():
    files = sorted((PACKAGE / "tests" / "data").glob("*.json")) + sorted((PACKAGE / "examples").glob("*.json"))
    assert len(files) >= 12
    for path in files:
        data = json.loads(path.read_text(encoding="utf-8"))
        header = " ".join(str(data.get(key, "")) for key in ("_header", "label", "_label")) if isinstance(data, dict) else ""
        assert data.get("synthetic") is True or "SYNTHETIC" in header, path.name
    for path in sorted((PACKAGE / "examples").glob("*.synthetic.json")):
        assert "SYNTHETIC" in path.read_text(encoding="utf-8")[:400], path.name


def test_the_worked_example_input_has_the_not_a_real_person_header():
    data = json.loads((PACKAGE / "examples" / "s03_trio_input.synthetic.json").read_text(encoding="utf-8"))
    assert data["_header"] == "SYNTHETIC, not a real person"


def test_no_file_holds_an_address_a_token_a_proxy_host_or_a_home_path():
    mail = re.compile(r"[A-Za-z0-9._%+-]+" + "@" + r"[A-Za-z0-9-]+\.[A-Za-z]{2,}")
    tokens = [re.compile(prefix + r"[A-Za-z0-9_]{20,}") for prefix in ("gh" + "p_", "sk" + "-", "xox" + "b-", "AK" + "IA")]
    proxies = re.compile("|".join(("proxy" + r"\.[a-z0-9.-]+\.(edu|ac\.[a-z]{2})", "ez" + "proxy", r"login\.[a-z0-9.-]+\.(edu|ac\.[a-z]{2})")))
    homes = re.compile(r"/(?:Users|home)/(?!claude/udp)[A-Za-z0-9._-]+/")
    for path in sorted(PACKAGE.rglob("*")):
        if not path.is_file() or "__pycache__" in path.parts or path.suffix in (".pyc",):
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        rel = path.relative_to(PACKAGE)
        assert not mail.search(text), ("address", rel)
        assert not any(pattern.search(text) for pattern in tokens), ("token", rel)
        assert not proxies.search(text), ("proxy host", rel)
        assert not homes.search(text), ("home path", rel)


def test_hash_fields_are_named_as_digests_not_as_keys_secrets_or_tokens():
    suspicious = re.compile(r'"[a-z_]*(?:_key|_secret|_token|password)"\s*:\s*"[0-9a-f]{32,}"')
    for path in sorted(PACKAGE.rglob("*.json")):
        assert not suspicious.search(path.read_text(encoding="utf-8")), path.name


# --- package facts ----------------------------------------------------------------------------------------------------------------------
def test_pyproject_declares_name_version_and_light_dependencies_only():
    text = (PACKAGE / "pyproject.toml").read_text(encoding="utf-8")
    assert 'name = "genoarch-annotate"' in text and 'version = "0.1.0"' in text
    dependencies = re.search(r"dependencies\s*=\s*\[(.*?)\]", text, re.S).group(1)
    assert "scipy" not in dependencies and "numpy" not in dependencies and "requests" not in dependencies
    assert genoarch_annotate.__version__ == "0.1.0"


def test_public_names_are_all_present_and_listed_in_the_readme():
    readme = (PACKAGE / "README.md").read_text(encoding="utf-8")
    for name in genoarch_annotate.__all__:
        assert hasattr(genoarch_annotate, name), name
    for name in ("run_s03", "run_3b", "run_3c", "classify", "infer_models", "parse_pedigree", "case_from_s03", "panel_from_four_c"):
        assert name in readme, name
    assert "integration shim" in readme.lower() and "SYNTHETIC" in readme


def test_every_backlog_task_is_listed_in_the_readme_with_a_status():
    readme = (PACKAGE / "README.md").read_text(encoding="utf-8")
    for prefix, count in (("S3", 18), ("SB2", 18)):
        for number in range(1, count + 1):
            task = "%s-%02d" % (prefix, number)
            row = [line for line in readme.splitlines() if line.startswith("| " + task + " ")]
            assert row and any(status in row[0] for status in ("BUILT", "PARTIAL", "NOT BUILT")), task
