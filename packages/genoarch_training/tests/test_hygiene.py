"""Package hygiene: no network or process modules, no clock, labelled data, no secrets or addresses, scope guard, Python 3.10 syntax, schema, spec copies."""

from __future__ import annotations

import ast
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest
from genoarch_training import __all__ as public_names
from genoarch_training import __dict__ as package_namespace
from genoarch_training import __version__, democase_json_schema, load_demo_case

from ._helpers import DEMO_DIR, EXAMPLES, PACKAGE_DIR

LIB = PACKAGE_DIR / "genoarch_training"
PY_FILES = sorted(p for p in PACKAGE_DIR.rglob("*.py") if "__pycache__" not in p.parts)
LIB_FILES = sorted(LIB.glob("*.py"))
TEXT_FILES = sorted(p for p in PACKAGE_DIR.rglob("*") if p.is_file() and "__pycache__" not in p.parts and p.suffix in {".py", ".json", ".md", ".txt", ".toml"})
JSON_FILES = sorted(p for p in PACKAGE_DIR.rglob("*.json") if "schemas" not in p.parts)

# Built from pieces so this file itself holds no such words (the gitleaks-style scan and the scope-guard sweep read the tests as well).
NETWORK_MODULES = {
    "socket",
    "ssl",
    "http",
    "urllib3",
    "requests",
    "httpx",
    "aiohttp",
    "ftplib",
    "smtplib",
    "poplib",
    "imaplib",
    "telnetlib",
    "xmlrpc",
    "asyncio",
    "subprocess",
    "webbrowser",
    "multiprocessing",
    "ctypes",
}
FORBIDDEN_URLLIB = ("urllib.request", "urllib.error", "urllib.response", "urllib.robotparser")
LABEL_STARTS = (
    "SYNTHETIC",
    "ENGINE OUTPUT on the SYNTHETIC",
    "MIRROR of the stage list",
    "EXAMPLE CONTENT for the SL11 spec",
    "DESIGN SKETCH",
    "DRAFT generator policy",
)


def imported_modules(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    found: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            found.add(node.module)
    return found


def test_the_library_source_imports_no_network_or_process_module():
    for path in LIB_FILES:
        mods = imported_modules(path)
        assert not {m for m in mods if m.split(".")[0] in NETWORK_MODULES}, path.name
        assert not {m for m in mods if m.startswith(FORBIDDEN_URLLIB)}, path.name


def test_importing_the_library_adds_no_network_or_process_module_to_a_fresh_interpreter():
    code = (
        "import json, sys\n"
        f"sys.path[:0] = {json.dumps(sys.path)}\n"
        "before = set(sys.modules)\n"
        "import genoarch_training\n"
        "print(json.dumps(sorted(set(sys.modules) - before)))\n"
    )
    out = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True, check=True, timeout=60)
    new = set(json.loads(out.stdout.strip().splitlines()[-1]))
    watched = {
        "ssl",
        "http.client",
        "urllib.request",
        "subprocess",
        "requests",
        "httpx",
        "urllib3",
        "aiohttp",
        "ftplib",
        "smtplib",
        "asyncio",
        "xmlrpc.client",
        "webbrowser",
    }
    assert not (new & watched), sorted(new & watched)
    assert "genoarch_training" in new and "genoarch_training.cli" not in new  # the command line module is not needed by the library


def test_the_library_reads_neither_the_clock_nor_the_environment():
    for path in LIB_FILES:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        mods = imported_modules(path)
        assert not ({"time", "datetime", "secrets", "uuid", "tempfile", "shutil"} & {m.split(".")[0] for m in mods}), path.name
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.Attribute)
                and isinstance(node.value, ast.Name)
                and node.value.id == "os"
                and node.attr in {"environ", "getenv", "system", "popen"}
            ):
                pytest.fail(f"{path.name} uses os.{node.attr}")
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Name) and node.func.value.id == "random":
                assert node.func.attr == "Random", f"{path.name} calls random.{node.func.attr}: only a seeded random.Random is allowed"


def test_every_data_and_example_file_carries_a_label():
    for path in JSON_FILES:
        data = json.loads(path.read_text(encoding="utf-8"))
        label = data.get("_label", data.get("label")) if isinstance(data, dict) else None
        assert isinstance(label, str) and label.startswith(LABEL_STARTS), path.relative_to(PACKAGE_DIR)
        if "demo_cases" in path.parts or "examples" in path.parts:
            assert list(data)[0] in {"_label", "label"}, path.name  # the label is the first key


def test_the_demo_case_labels_and_example_headers_say_synthetic_and_not_a_person():
    for path in sorted(DEMO_DIR.glob("*.synthetic.json")):
        assert "Not a person" in json.loads(path.read_text(encoding="utf-8"))["_label"]
    for path in sorted(EXAMPLES.glob("*.json")):
        assert "SYNTHETIC" in path.read_text(encoding="utf-8")[:300], path.name
    assert (EXAMPLES / "stage_outputs.synthetic.json").read_text(encoding="utf-8").startswith('{\n  "_label": "SYNTHETIC, not a real person')


ADDRESS_LIKE = re.compile(r"[A-Za-z0-9._%+-]+" + "@" + r"[A-Za-z0-9-]+\.[A-Za-z]{2,}")
SECRET_FIELD = re.compile(r'"[A-Za-z_]*(?:key|secret|token|password|passwd|auth|credential|access)[A-Za-z_]*"\s*:\s*"[A-Za-z0-9+/=_-]{10,}"', re.I)
SECRET_LITERALS = [
    re.compile("gh" + r"[pousr]_[A-Za-z0-9]{20,}"),
    re.compile("AK" + r"IA[0-9A-Z]{12,}"),
    re.compile("-----BEGIN [A-Z ]*PRIV" + "ATE"),
    re.compile("sk" + r"-[A-Za-z0-9]{20,}"),
    re.compile(r"[?&](?:token|key|sig|signature|session)=[A-Za-z0-9%._-]{8,}"),
]


def test_no_file_holds_an_address_a_credential_like_field_or_a_secret_literal():
    for path in TEXT_FILES:
        text = path.read_text(encoding="utf-8")
        assert not ADDRESS_LIKE.search(text), f"{path.relative_to(PACKAGE_DIR)}: an address-shaped string"
        assert not SECRET_FIELD.search(text), f"{path.relative_to(PACKAGE_DIR)}: a credential-like field name with a long value"
        for pattern in SECRET_LITERALS:
            assert not pattern.search(text), f"{path.relative_to(PACKAGE_DIR)}: matches {pattern.pattern[:12]}"


def test_hash_fields_use_the_digest_naming_the_secret_scanner_accepts():
    for path in JSON_FILES:
        text = path.read_text(encoding="utf-8")
        for name in set(re.findall(r'"([A-Za-z_]+)"\s*:\s*"(?:sha256:)?[0-9a-f]{64}"', text)):
            assert not re.search(r"key|secret|token|password|auth|credential|access|api", name, re.I), f"{path.name}: {name}"


# Words that would make a research tool sound like a clinical one. Assembled from pieces; the sweep reads the library, its data and its generated output.
FORBIDDEN_WORDS = [
    re.compile(r"\b" + w + r"\b", re.I)
    for w in (
        "pre" + "scribe",
        "pre" + "scribed",
        "dos" + "age",
        "dos" + "ing",
        "you have " + "the disease",
        "cure[sd]?",
        "recommended " + "therapy",
        "start " + "treatment",
        "confirmed " + "diagnosis",
    )
]


def test_the_scope_guard_sweep_finds_no_clinical_advice_wording_in_the_library_data_or_output():
    from genoarch_training import load_catalogue, load_registry, render_limitations, render_method_cards, render_understanding_results

    texts = {p.name: p.read_text(encoding="utf-8") for p in LIB_FILES + sorted((LIB / "data").glob("*.json")) + sorted(DEMO_DIR.glob("*.json"))}
    texts["understanding"] = render_understanding_results(load_catalogue())
    reg = load_registry(EXAMPLES / "registry.synthetic.json")
    texts.update({f"card:{k}": v for k, v in render_method_cards(reg).items()})
    texts["limitations"] = render_limitations(reg)
    for name, text in texts.items():
        for pattern in FORBIDDEN_WORDS:
            assert not pattern.search(text), f"{name}: {pattern.pattern}"


def test_the_demo_case_says_research_use_only_and_workflow_demo_only():
    for path in sorted(DEMO_DIR.glob("*.synthetic.json")):
        case = load_demo_case(path)
        assert case.use == "workflow_demo_only" and case.accuracy_claims_allowed is False and "esearch use only" in case.to_dict()["_label"]


def test_all_python_files_parse_as_python_3_10():
    for path in PY_FILES:
        ast.parse(path.read_text(encoding="utf-8"), filename=str(path), feature_version=(3, 10))


def test_every_public_name_exists_and_has_a_docstring():
    assert len(public_names) == len(set(public_names))
    for name in public_names:
        assert name in package_namespace, name
        obj = package_namespace[name]
        if callable(obj) and not isinstance(obj, (str, tuple, dict)) and getattr(obj, "__module__", "").startswith("genoarch_training"):
            assert (obj.__doc__ or "").strip(), name
    assert __version__ == "0.1.0"


def test_the_version_matches_pyproject_and_the_data_files_are_declared_as_package_data():
    tomllib = pytest.importorskip("tomllib")
    project = tomllib.loads((PACKAGE_DIR / "pyproject.toml").read_text(encoding="utf-8"))
    assert project["project"]["version"] == __version__ and project["project"]["name"] == "genoarch-training"
    assert all(("genoarch-" in d or d.startswith("pydantic")) for d in project["project"]["dependencies"])
    declared = project["tool"]["setuptools"]["package-data"]["genoarch_training"]
    assert set(declared) == {"data/*.json", "demo_cases/*.json", "schemas/*.json"}
    for pattern in declared:
        assert list(LIB.glob(pattern)), pattern


def test_the_json_schema_file_is_the_exported_schema_and_validates_the_shipped_cases():
    stored = json.loads((LIB / "schemas" / "democase.schema.json").read_text(encoding="utf-8"))
    assert stored == json.loads(json.dumps(democase_json_schema()))
    jsonschema = pytest.importorskip("jsonschema")
    for path in sorted(DEMO_DIR.glob("*.synthetic.json")):
        jsonschema.validate(json.loads(path.read_text(encoding="utf-8")), stored)
    bad = json.loads((DEMO_DIR / "demo_case_SYNTH-0001.synthetic.json").read_text(encoding="utf-8"))
    bad["surprise"] = 1
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(bad, stored)


SPEC_COPIES = {
    "synthetic_case_policy.json": LIB / "data" / "synthetic_case_policy.json",
    "abstention_catalogue.example.json": LIB / "data" / "abstention_catalogue.json",
    "docs_release_gate.example.json": LIB / "data" / "docs_release_gate.json",
    "demo_case_SYNTH-0001.synthetic.json": DEMO_DIR / "demo_case_SYNTH-0001.synthetic.json",
    "demo_case_SYNTH-0001.expected_step1.json": DEMO_DIR / "demo_case_SYNTH-0001.expected_step1.json",
    "cite_this_run.synthetic.json": EXAMPLES / "cite_this_run.spec_example.synthetic.json",
}


@pytest.mark.parametrize("spec_name", sorted(SPEC_COPIES))
def test_the_copied_spec_example_files_equal_the_originals(spec_root, spec_name):
    original = spec_root / "SL11_examples" / spec_name
    assert json.loads(original.read_text(encoding="utf-8")) == json.loads(SPEC_COPIES[spec_name].read_text(encoding="utf-8"))
