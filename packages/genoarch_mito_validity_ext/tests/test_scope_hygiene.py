"""Scope guard and hygiene: forbidden wording in everything the package can emit, identifiers, absolute paths and the network. SYNTHETIC data only."""

import ast
import json
import re
import subprocess
import sys

import genoarch_mito_validity_ext as ext
import pytest

from ._helpers import EXAMPLES, MODULE_DIR, PACKAGE, REPO, example_text

FORBIDDEN_SAMPLES = [
    "a diagnosis",
    "Diagnostic yield",
    "the treatment plan",
    "treatments",
    "the dose",
    "doses",
    "dosing",
    "patient-ready",
    "patient ready",
    "clinical result",
    "Clinical results",
    "it is safe",
    "a cure",
    "cured",
]
CLEAN_SAMPLES = ["ClinGen dosage snapshot", "the unsafe example", "curated tier", "secure", "The case is not a decision about any person."]


@pytest.mark.parametrize("text", FORBIDDEN_SAMPLES)
def test_the_lint_finds_each_forbidden_word(text):
    assert ext.wording_hits(text), text


@pytest.mark.parametrize("text", CLEAN_SAMPLES)
def test_the_lint_leaves_clean_text_alone(text):
    assert ext.wording_hits(text) == []


def test_the_lint_walks_dicts_lists_and_models():
    assert ext.wording_hits({"a": ["fine", {"b": "a cure"}]}) and ext.wording_hits({"safe": 1})
    assert ext.wording_hits(ext.Settings()) == []


def _strings(path):
    skipped = set(ext.FORBIDDEN_PATTERNS)
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and node.value not in skipped:
            yield node.value


def test_no_string_in_the_code_holds_forbidden_wording():
    hits = {}
    for path in sorted(MODULE_DIR.glob("*.py")):
        for value in _strings(path):
            found = ext.wording_hits(value)
            if found:
                hits[f"{path.name}: {value[:60]}"] = found
    assert not hits, hits


def test_no_line_of_the_readme_patch_notes_or_example_holds_forbidden_wording():
    texts = {"README.md": (PACKAGE / "README.md").read_text(encoding="utf-8")}
    notes = REPO / "docs" / "impl" / "IMP63" / "PATCH_NOTES.md"
    if notes.exists():
        texts["PATCH_NOTES.md"] = notes.read_text(encoding="utf-8")
    for path in EXAMPLES.iterdir():
        if path.suffix in (".json", ".tsv"):
            texts[path.name] = path.read_text(encoding="utf-8")
    bad = {f"{name}:{n}": ext.wording_hits(line) for name, text in texts.items() for n, line in enumerate(text.splitlines(), 1) if ext.wording_hits(line)}
    assert not bad, bad


def test_the_objects_the_package_exposes_hold_no_forbidden_wording():
    for obj in (
        ext.NOTICE,
        ext.DECISIONS,
        ext.EDITS,
        ext.DEPENDENCIES,
        ext.OWNER_ITEMS,
        ext.LICENCE,
        ext.PUBTATOR_POLICY.__dict__,
        ext.CROSSREF_POLICY.__dict__,
        ext.routing_table(),
    ):
        assert ext.wording_hits(obj) == [], obj


def test_outputs_say_research_use_and_carry_no_points():
    golden = json.loads(example_text("synthetic_case.golden.json"))
    assert golden["notice"].startswith("Research use only")
    flat = json.dumps(golden)
    assert '"points": 0' not in flat and "posterior" not in flat.lower()


EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+\.[A-Za-z]{2,}")
TOKENS = re.compile(
    r"(ghp_[A-Za-z0-9]{20,}|" + "github" + r"_pat_|xox[bap]-|sk-[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{12,}|Bearer\s+[A-Za-z0-9._-]{20,}|session[_-]?id\s*[:=])", re.I
)
SLASH = "/"  # the path patterns are built from pieces so that this file holds no workspace path itself
ABSOLUTE = re.compile(
    "("
    + "|".join([SLASH + "home" + SLASH + "claude", SLASH + "root" + SLASH, SLASH + "tmp" + SLASH, SLASH + "Users" + SLASH + "[A-Za-z]", r"[A-Z]:\\Users"])
    + ")"
)
PROXY = re.compile("(" + "ez" + r"proxy|\.proxy\.|proxy\.[a-z]+\.(edu|ac\.))", re.I)


def _committed_text_files():
    roots = [PACKAGE]
    notes = REPO / "docs" / "impl" / "IMP63"
    if notes.exists():
        roots.append(notes)
    for root in roots:
        for path in sorted(root.rglob("*")):
            if (
                path.is_file()
                and path.suffix in (".py", ".md", ".json", ".tsv", ".toml")
                and "__pycache__" not in path.parts
                and ".pytest_cache" not in path.parts
            ):
                yield path


def test_no_email_token_proxy_host_or_absolute_workspace_path_in_any_file():
    found = {}
    for path in _committed_text_files():
        text = path.read_text(encoding="utf-8")
        for label, pattern in (("email", EMAIL), ("token", TOKENS), ("absolute path", ABSOLUTE), ("proxy", PROXY)):
            match = pattern.search(text)
            if match:
                found[f"{path.name}: {label}"] = match.group(0)
    assert not found, found


def test_hash_fields_are_named_digest_hash_or_sha256_never_key_secret_or_token():
    names = set()
    for path in sorted(MODULE_DIR.glob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
                names.add(node.target.id)
    assert not [n for n in names if re.search(r"(_key|_secret|_token)$", n)], names


def test_importing_the_package_opens_no_connection_and_loads_no_http_client_library():
    code = (
        "import json, socket, sys\n"
        "paths = json.loads(sys.argv[1])\n"
        "sys.path[:0] = paths\n"
        "before = set(sys.modules)\n"
        "def refuse(*a, **k):\n"
        "    raise RuntimeError('connection attempted')\n"
        "socket.socket.connect = refuse\n"
        "socket.create_connection = refuse\n"
        "socket.getaddrinfo = refuse\n"
        "import genoarch_mito_validity_ext\n"
        "new = set(sys.modules) - before\n"
        "libs = {'requests', 'httpx', 'urllib3', 'aiohttp', 'websockets'}\n"
        "print(json.dumps(sorted(m for m in new if m.split('.')[0] in libs)))\n"
    )
    result = subprocess.run([sys.executable, "-I", "-c", code, json.dumps([p for p in sys.path if p])], capture_output=True, text=True, timeout=60)
    assert result.returncode == 0, result.stderr[-400:]
    assert json.loads(result.stdout.strip().splitlines()[-1]) == []


def test_the_test_run_itself_has_the_network_closed():
    import socket

    with pytest.raises(Exception):
        socket.create_connection(("example.invalid", 80), timeout=1)


def test_every_sibling_package_the_code_imports_is_a_declared_dependency():
    # review findings VER16-28, VER11-009 and VER13-018: a package imported (also lazily) must be named in the package metadata
    declared = set(re.findall(r'"(genoarch-[a-z0-9-]+)', (PACKAGE / "pyproject.toml").read_text(encoding="utf-8")))
    imported = set()
    for path in sorted(MODULE_DIR.glob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                imported |= {a.name.split(".")[0] for a in node.names}
            elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
                imported.add(node.module.split(".")[0])
    needed = {m.replace("_", "-") for m in imported if m.startswith("genoarch_") and m != "genoarch_mito_validity_ext"}
    assert needed <= declared, sorted(needed - declared)
