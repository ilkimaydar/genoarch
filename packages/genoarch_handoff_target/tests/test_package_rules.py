"""Rules every file of this package keeps: no network, no personal or workspace text, research-use wording, closed vocabularies that match the siblings."""

from __future__ import annotations

import ast
import json
import re
import socket
import subprocess
import sys
from pathlib import Path

import genoarch_handoff_target as package
import pytest
from genoarch_handoff_target import errors, ids, s09_s18, settings, stubs, to_s15, vocab
from genoarch_schema import AbstentionReason
from genoarch_schema.stage import A10_STAGE_NAMES

from .helpers import FIXTURES, NOTICE

ROOT = Path(package.__file__).resolve().parent
PACKAGE_DIR = ROOT.parent
SOURCE_FILES = sorted(ROOT.glob("*.py"))


def text_files():
    skip = {"__pycache__", ".pytest_cache"}
    return [
        path for path in PACKAGE_DIR.rglob("*") if path.is_file() and not (set(path.parts) & skip) and path.suffix in {".py", ".md", ".json", ".toml", ".txt"}
    ]


def test_the_network_guard_of_conftest_is_active():
    with pytest.raises(OSError):
        socket.create_connection(("127.0.0.1", 9), timeout=1)
    with pytest.raises(OSError):
        socket.getaddrinfo("localhost", 80)


def test_importing_the_package_loads_no_network_client_in_a_fresh_interpreter():
    paths = [entry for entry in sys.path if entry]
    code = (
        "import json, sys\n"
        "sys.path[:0] = json.loads(sys.argv[1])\n"
        "import genoarch_schema, genoarch_target, genoarch_structure, genoarch_compounds, genoarch_safety, genoarch_feasibility\n"
        "import genoarch_landscape, genoarch_translation, genoarch_report, genoarch_reconcile\n"
        "before = set(sys.modules)\n"
        "import genoarch_handoff_target, genoarch_handoff_target.gate, genoarch_handoff_target.to_s15, genoarch_handoff_target.s09_s18\n"
        "import genoarch_handoff_target.s15_s17, genoarch_handoff_target.stubs, genoarch_handoff_target.s05_s09, genoarch_handoff_target.s09_s10\n"
        "new = sorted(set(sys.modules) - before)\n"
        "print(json.dumps(new))\n"
    )
    done = subprocess.run([sys.executable, "-I", "-c", code, json.dumps(paths)], capture_output=True, text=True, timeout=60, check=True)
    new = set(json.loads(done.stdout.strip().splitlines()[-1]))
    network = {"requests", "httpx", "urllib3", "aiohttp", "http.client", "urllib.request", "ftplib", "smtplib", "websockets", "websocket"}
    assert not (new & network), sorted(new & network)
    assert "genoarch_handoff_target.gate" in new and "genoarch_handoff_target.to_s15" in new


def test_no_module_of_the_package_imports_a_network_client():
    banned = {"requests", "httpx", "urllib", "urllib3", "aiohttp", "http", "ftplib", "smtplib", "socket", "websockets", "subprocess"}
    for path in SOURCE_FILES:
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            names = [alias.name for alias in node.names] if isinstance(node, ast.Import) else [node.module or ""] if isinstance(node, ast.ImportFrom) else []
            for name in names:
                assert name.split(".")[0] not in banned, (path.name, name)


def test_no_file_holds_a_workspace_path_an_email_address_or_a_token_shape():
    forbidden = [
        "/home" + "/claude",
        "/ro" + "ot/",
        "/tm" + "p/",
        "/mn" + "t/",
        "ghp" + "_",
        "AK" + "IA",
        "BEGIN " + "PRIVATE",
        "sk" + "-ant",
        "Bearer" + " ",
    ]
    email = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+\.[A-Za-z]{2,}")
    for path in text_files():
        content = path.read_text(encoding="utf-8")
        for needle in forbidden:
            assert needle not in content, (path.name, needle)
        assert not email.search(content), path.name


def test_every_json_file_starts_with_the_synthetic_notice():
    found = sorted(PACKAGE_DIR.glob("tests/fixtures/*.json")) + sorted(PACKAGE_DIR.glob("examples/*.json"))
    assert found
    for path in found:
        assert json.loads(path.read_text(encoding="utf-8"))["synthetic_notice"] == NOTICE, path.name


def test_hash_fields_are_named_as_hashes_and_never_as_keys_secrets_or_tokens():
    for module in (to_s15, s09_s18, errors, ids):
        for value in vars(module).values():
            fields = getattr(value, "model_fields", None)
            if fields and getattr(value, "__module__", "") == module.__name__:
                for name in fields:
                    assert not re.search(r"(_key|_secret|_token)$", name), (module.__name__, name)


FORBIDDEN_WORDS = re.compile(r"\b(diagnos\w*|treatment|treat|dose|dosing|dosage|patient-ready|clinical|safe|pathogenic call for care)\b", re.IGNORECASE)
ALLOWED_TOKENS = {"no_clinical", "no_healthcare_decisions", "no_docking_feed", "no_docking_screening"}


def emitted_strings(path: Path):
    """Every string constant of a module except docstrings (what the code can put into an output or an exception)."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    docstrings = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and node.body and isinstance(node.body[0], ast.Expr):
            value = node.body[0].value
            if isinstance(value, ast.Constant) and isinstance(value.value, str):
                docstrings.add(id(value))
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in docstrings:
            yield node.value


def test_scope_guard_no_emitted_string_diagnoses_treats_doses_or_calls_anything_safe():
    for path in SOURCE_FILES:
        for text in emitted_strings(path):
            if text in ALLOWED_TOKENS:
                continue
            hit = FORBIDDEN_WORDS.search(text)
            assert hit is None, (path.name, hit.group(0))
    assert vocab.RUO_NOTICE.startswith("Research use only")
    assert not FORBIDDEN_WORDS.search(to_s15.FIXED_LIMIT) and not FORBIDDEN_WORDS.search(stubs.STUB_DETAIL)


def test_absence_is_never_worded_as_safety_or_as_a_negative_finding():
    for text in (to_s15.NO_LIMIT_STATED, stubs.STUB_DETAIL):
        assert "not a finding" in text or "no screen or simulation was run" in text
        assert "no risk" not in text.lower() and "harmless" not in text.lower()


def test_the_patterns_copied_from_the_siblings_equal_theirs():
    from genoarch_feasibility import models as feasibility
    from genoarch_target import models as target

    assert ids.ENSEMBL_ID.pattern == target.ENSEMBL_PATTERN
    assert ids.DISEASE_ID.pattern == target.DISEASE_PATTERN
    assert s09_s18._IDENT.pattern == feasibility.Ident.__metadata__[0].pattern


def test_the_stage_and_reason_words_exist_in_the_schema_package():
    reasons = {member.value for member in AbstentionReason}
    for _, (reason, meaning) in errors.REFUSAL_CODES.items():
        assert reason in reasons and meaning
    for names in vocab.STAGE_TO_A10.values():
        assert set(names) <= set(A10_STAGE_NAMES)


def test_every_default_assumed_choice_has_a_label_and_a_second_value_that_validates():
    assert set(settings.DEFAULT_ASSUMED_LABELS) == {
        "moi_when_several",
        "stub_status",
        "no_modality_fit_status",
        "s05_withheld",
        "partial_panels",
        "target_id_separator",
    }
    for name in settings.DEFAULT_ASSUMED_LABELS:
        assert settings.Settings().labels(name)[0].startswith(f"DEFAULT_ASSUMED:{name}=")
    with pytest.raises(ValueError):
        settings.Settings(stub_status="MAYBE")


def test_a_refusal_longer_than_the_limit_is_cut_not_rejected():
    refusal = errors.refuse("HO_BAD_SHAPE", "x" * 500).refusal
    assert len(refusal.detail) == 300
    assert errors.refuse("HO_BAD_SHAPE", "x").refusal.to_abstention().reason.value == "input_out_of_domain"
    with pytest.raises(KeyError):
        errors.refuse("NO_SUCH_CODE", "x")


def test_the_fixture_folder_holds_only_synthetic_files():
    assert FIXTURES.is_dir()
    assert all(path.suffix in {".json", ".py"} for path in FIXTURES.iterdir() if path.name != "__pycache__")
