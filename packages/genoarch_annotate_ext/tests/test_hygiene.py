"""Scope guard, identifier hygiene, no network, Python 3.10 syntax and file-content rules for this package."""

import ast
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import genoarch_annotate_ext as pkg
import genoarch_annotate_ext.consumer as consumer
import genoarch_annotate_ext.decisions as decisions
import genoarch_annotate_ext.demo as demo
import pytest
from genoarch_annotate.codes import RUO_NOTICE

from ._helpers import EXAMPLES, FIXTURES, NOTICE, PACKAGE_DIR

SOURCE_DIR = Path(pkg.__file__).resolve().parent
PACKAGE_FILES = [p for p in PACKAGE_DIR.rglob("*") if p.is_file() and "__pycache__" not in p.parts and p.suffix in (".py", ".json", ".md", ".toml", ".txt")]
SIBLINGS = ("genoarch_annotate", "genoarch_connectors", "genoarch_gov", "genoarch_interop", "genoarch_prov", "genoarch_schema")
RISK = re.compile(r"\b(diagnos\w*|treat\w*|dos(?:e|es|age)\b|patient-ready|clinical\w*|safe\w*|pathogenic\w*|prescri\w*|therap\w*|ruled "
    r"out|healthy|negative result|cure\w*)", re.I)


def _strings(path: Path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    doc_nodes = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and node.body and isinstance(node.body[0], ast.Expr):
            value = getattr(node.body[0], "value", None)
            if isinstance(value, ast.Constant) and isinstance(value.value, str):
                doc_nodes.add(id(value))
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in doc_nodes:
            yield node.value


def test_no_string_the_code_can_emit_makes_a_clinical_claim():
    hits = []
    for path in sorted(SOURCE_DIR.glob("*.py")):
        for text in _strings(path):
            cleaned = text.replace(RUO_NOTICE, "")
            hits += [(path.name, m.group(0), text[:80]) for m in RISK.finditer(cleaned)]
    assert hits == []


def test_no_emitted_output_makes_a_clinical_claim_beyond_the_exact_notice():
    blobs = [json.dumps(consumer.bundle()), json.dumps([s.stamp() for s in (cls() for cls, _ in _settings())])]
    for name in ("lanes", "tiering", "gnomad"):
        blobs.append(json.dumps(getattr(demo, "run_%s_example" % name)(str(EXAMPLES / ("%s_input.synthetic.json" % name)))))
    for blob in blobs:
        assert RISK.findall(blob.replace(RUO_NOTICE, "")) == []


def _settings():
    return [
        (decisions.AncestryPolicy, 0),
        (decisions.GnomadTermsPolicy, 0),
        (decisions.ServicePolicy, 0),
        (decisions.RegistryPolicy, 0),
        (decisions.PanelSourcePolicy, 0),
        (decisions.PanelSelectionPolicy, 0), (decisions.TierRulePolicy, 0), (decisions.AssetTermsPolicy, 0), (decisions.ConsumerEditPolicy, 0),
    ]


def test_the_only_notice_that_the_code_carries_is_the_exact_one():
    assert RUO_NOTICE == "Research use only. Not a diagnosis, not clinical advice."
    assert json.loads(json.dumps(consumer.bundle()))["notice"] == RUO_NOTICE


def test_absence_of_a_finding_is_never_worded_as_safety():
    text = " ".join(t for p in SOURCE_DIR.glob("*.py") for t in _strings(p)).lower()
    for phrase in ("no risk", "all clear", "nothing wrong", "is safe", "no problem found", "cleared"):
        assert phrase not in text, phrase


def test_no_file_holds_a_workspace_path_an_address_or_a_secret_shaped_string():
    patterns = {
        "workspace path": re.compile("/ho" + r"me/\w+|/ro" + "ot/|/t" + "mp/|/mn" + "t/|/sess" + "ions/"),
        "email address": re.compile(r"[\w.+-]+@[\w-]+\.[A-Za-z]{2,}"),  # a panel@version id such as X@2.3 is not an address
        "token shape": re.compile(r"\b(gh" + "p_|gh" + "o_|github" + "_pat_|s" + "k-[A-Za-z0-9]{10}|AK" + "IA[0-9A-Z]{8}|xo" + "x[bp]-)"),
        "bearer": re.compile(r"Bearer\s+[A-Za-z0-9._-]{12,}"),
        "private key": re.compile("-----BEGIN [A-Z ]*" + "PRIVATE KEY"),
    }
    found = []
    for path in PACKAGE_FILES:
        text = path.read_text(encoding="utf-8")
        for name, pattern in patterns.items():
            if name == "email address" and path.name == "pyproject.toml":
                continue
            if pattern.search(text):
                found.append((path.name, name))
    assert found == []


def test_hash_fields_are_named_digest_hash_or_sha256_never_key_secret_or_token():
    bad = re.compile(r"(_key|_secret|_token|password)$", re.I)
    found = []

    def walk(node, where):
        if isinstance(node, dict):
            for key, value in node.items():
                if isinstance(key, str) and bad.search(key) and where != "reference-allele-key":
                    found.append(key)
                walk(value, where)
        elif isinstance(node, list):
            for item in node:
                walk(item, where)

    for path in list(FIXTURES.glob("*.json")) + list(EXAMPLES.glob("*.json")):
        walk(json.loads(path.read_text(encoding="utf-8")), "")
    assert found == []


@pytest.mark.parametrize("path", sorted(list(FIXTURES.glob("*.json")) + list(EXAMPLES.glob("*.json"))), ids=lambda p: p.name)
def test_every_json_example_and_fixture_carries_the_synthetic_notice(path):
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["synthetic_notice"] == NOTICE


def test_every_source_file_parses_as_python_3_10():
    for path in list(SOURCE_DIR.glob("*.py")) + list((PACKAGE_DIR / "tests").glob("*.py")) + [PACKAGE_DIR / "conftest.py"]:
        ast.parse(path.read_text(encoding="utf-8"), filename=str(path), feature_version=(3, 10))


def test_the_library_reads_no_environment_variable_no_wall_clock_and_no_randomness():
    banned = re.compile(r"os\.environ|os\.getenv|time\.time\(|datetime\.now|datetime\.utcnow|\brandom\b|uuid4|time\.sleep|\bopen\(")
    found = [(p.name, m.group(0)) for p in SOURCE_DIR.glob("*.py") for m in banned.finditer(p.read_text(encoding="utf-8")) if p.name != "demo.py"]
    assert found == []


def test_no_source_file_of_this_package_imports_a_network_module():
    banned = {"socket", "ssl", "http", "urllib", "requests", "httpx", "aiohttp", "urllib3", "ftplib", "smtplib", "xmlrpc", "asyncio", "subprocess"}
    found = []
    for path in SOURCE_DIR.glob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom) and node.level == 0:
                names = [node.module or ""]
            else:
                names = []
            found += [(path.name, n) for n in names if n.split(".")[0] in banned]
    assert found == []


def test_importing_the_package_loads_no_network_module_beyond_what_its_sibling_connectors_already_loaded():
    # genoarch_connectors itself loads http.client, ssl and urllib.request (its live transport module); this package adds nothing to that, and its default
    # transport refuses.
    siblings = [str(PACKAGE_DIR.parent / n) for n in SIBLINGS]
    code = (
        "import sys, json\n"
        "sys.path[:0] = %r\n" % ([str(PACKAGE_DIR)] + siblings)
        + "import genoarch_connectors, genoarch_annotate, genoarch_gov, genoarch_interop, genoarch_prov, genoarch_schema\n"
        "names = ('urllib.request', 'http.client', 'ssl', 'requests', 'httpx', 'aiohttp', 'urllib3', 'ftplib', 'smtplib', 'xmlrpc.client', "
        "'socketserver')\n"
        "before = {n for n in names if n in sys.modules}\n"
        "import genoarch_annotate_ext\n"
        "after = {n for n in names if n in sys.modules}\n"
        "print(json.dumps(sorted(after - before)))\n"
    )
    result = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True, cwd=str(PACKAGE_DIR.parent.parent), timeout=60)
    assert result.returncode == 0, result.stderr[-400:]
    assert json.loads(result.stdout.strip().splitlines()[-1]) == []


def test_the_guard_refuses_a_connection_with_its_own_exception_type(network_refused_type):
    import socket

    with pytest.raises(network_refused_type):  # not a bare OSError: a timeout or an unreachable host would also be one (VER11-014)
        socket.create_connection(("192.0.2.1", 9), timeout=0.01)
    with pytest.raises(network_refused_type):
        socket.getaddrinfo("example.invalid", 80)
    sock = socket.socket()
    try:
        with pytest.raises(network_refused_type):
            sock.connect(("127.0.0.1", 9))
    finally:
        sock.close()


def test_the_test_run_did_not_opt_in_to_network_access():
    assert os.environ.get("GENOARCH_ALLOW_NETWORK") != "1"


def test_the_package_declares_its_siblings_and_has_the_files_the_brief_names():
    text = (PACKAGE_DIR / "pyproject.toml").read_text(encoding="utf-8")
    for name in ("genoarch-annotate", "genoarch-connectors", "genoarch-gov", "genoarch-interop", "genoarch-prov", "genoarch-schema", "pydantic"):
        assert name in text, name
    assert 'version = "0.1.0"' in text and (PACKAGE_DIR / "README.md").is_file() and (PACKAGE_DIR / "conftest.py").is_file()
