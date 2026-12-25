"""Hygiene: no network or process modules, no identifiers or secret-looking strings in shipped files, SYNTHETIC headers, goldens reproduce byte for byte,
and the research-use-only line holds on every shipped output. Secret-looking and address-looking patterns are built from fragments so that this file
does not match itself."""
import ast
import io
import json
import re
import socket
import subprocess
import sys
import textwrap
from contextlib import redirect_stdout
from pathlib import Path

import pytest
from genoarch_reconcile.__main__ import check_examples, main

PACKAGE = Path(__file__).resolve().parent.parent
LIBRARY = PACKAGE / "genoarch_reconcile"
EXAMPLES = PACKAGE / "examples"
FORBIDDEN_MODULES = {"socket", "ssl", "http", "urllib", "urllib3", "requests", "httpx", "aiohttp", "ftplib", "smtplib", "telnetlib", "imaplib", "poplib",
                     "xmlrpc", "subprocess", "asyncio", "multiprocessing", "webbrowser", "socketserver", "select", "selectors", "ctypes", "pty", "shlex"}
ALLOWED_THIRD_PARTY = {"pydantic", "numpy", "genoarch_dag", "genoarch_interop", "genoarch_phenotyping", "genoarch_schema", "genoarch_reconcile"}
HEADER = "SYNTHETIC"


def imported_top_level(path):
    found = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            found.update(item.name.split(".")[0] for item in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            found.add(node.module.split(".")[0])
    return found


def text_files():
    skip = {"__pycache__", ".pytest_cache", ".ruff_cache"}
    return [p for p in sorted(PACKAGE.rglob("*")) if p.is_file() and not skip & set(p.parts) and p.suffix in {".py", ".json", ".md", ".toml", ".txt", ".tsv"}]


def test_the_test_run_refuses_outgoing_connections():
    with pytest.raises(OSError, match="refuse network"):
        socket.create_connection(("host.invalid", 80))


def test_no_library_module_imports_a_network_or_process_module():
    for path in sorted(LIBRARY.glob("*.py")):
        assert not imported_top_level(path) & FORBIDDEN_MODULES, path.name


def test_the_library_imports_only_the_standard_library_the_declared_dependencies_and_siblings():
    stdlib = set(sys.stdlib_module_names) if hasattr(sys, "stdlib_module_names") else None
    for path in sorted(LIBRARY.glob("*.py")):
        for name in imported_top_level(path):
            assert name in ALLOWED_THIRD_PARTY or stdlib is None or name in stdlib, (path.name, name)


def test_the_library_reads_no_environment_variable_and_no_wall_clock():
    for path in sorted(LIBRARY.glob("*.py")):
        text = path.read_text(encoding="utf-8")
        assert "os.environ" not in text and "getenv" not in text, path.name
        assert "datetime.now" not in text and "time.time" not in text and "utcnow" not in text and "date.today" not in text, path.name


def test_a_fresh_interpreter_gains_no_network_module_from_this_library():
    """Compare `sys.modules` before and after importing the library and running one example of each step; a module that a dependency loaded first
    (3.12 pulls in socket through pydantic) is not this library's doing, so the proof is the difference."""
    code = textwrap.dedent(
        """
        import json, sys
        sys.path[:0] = json.loads(sys.argv[1])
        import numpy, pydantic, genoarch_dag, genoarch_interop, genoarch_phenotyping, genoarch_schema
        before = set(sys.modules)
        import genoarch_reconcile
        from genoarch_reconcile.__main__ import check_examples
        check_examples()
        print(json.dumps(sorted(m for m in set(sys.modules) - before if m.split(".")[0] in json.loads(sys.argv[2]))))
        """
    )
    out = subprocess.run([sys.executable, "-c", code, json.dumps(sys.path), json.dumps(sorted(FORBIDDEN_MODULES))], capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stderr[-500:]
    assert json.loads(out.stdout.strip().splitlines()[-1]) == []


ADDRESS = re.compile(r"[A-Za-z0-9._%+-]+" + "@" + r"[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")
SECRETS = [re.compile(p) for p in (
    "gh" + "p_[A-Za-z0-9]{20,}", "github" + "_pat_[A-Za-z0-9_]{20,}", "AK" + "IA[0-9A-Z]{16}", "-----BEGIN [A-Z ]*PRIV" + "ATE KEY",
    "xo" + "x[abp]-[A-Za-z0-9-]{10,}",
    "s" + "k-[A-Za-z0-9]{24,}", "hf" + "_[A-Za-z0-9]{30,}", "Bear" + "er [A-Za-z0-9._-]{30,}")]
HOSTS = re.compile(r"https?://(?:[A-Za-z0-9.-]*proxy[A-Za-z0-9.-]*|\d{1,3}(?:\.\d{1,3}){3})")
SESSION = re.compile("sess" + r"ion_[A-Za-z0-9]{8,}")


def test_no_shipped_file_holds_an_address_a_secret_looking_string_a_proxy_host_or_a_session_id():
    files = text_files()
    assert len(files) > 30
    for path in files:
        text = path.read_text(encoding="utf-8")
        assert not ADDRESS.search(text), (path.name, "address-shaped string")
        assert not any(p.search(text) for p in SECRETS), (path.name, "secret-looking string")
        assert not HOSTS.search(text) and not SESSION.search(text), (path.name, "host or session id")


def test_no_model_or_example_field_is_named_like_a_credential():
    bad = re.compile(r"(?:^|_)(?:key|secret|token|password)$")
    names = set()

    def walk(obj):
        if isinstance(obj, dict):
            for k, v in obj.items():
                names.add(k)
                walk(v)
        elif isinstance(obj, list):
            for v in obj:
                walk(v)

    for path in [*EXAMPLES.rglob("*.json"), *(PACKAGE / "tests" / "fixtures").rglob("*.json")]:
        walk(json.loads(path.read_text(encoding="utf-8")))
    import genoarch_reconcile.models_s05 as m5
    import genoarch_reconcile.models_sb5 as mb
    for module in (m5, mb):
        for obj in vars(module).values():
            fields = getattr(obj, "model_fields", None)
            if isinstance(fields, dict):
                names.update(fields)
    names -= {"tests_done_key"}  # a field name from SB5 section 4 (the ledger key a candidate tests against), not a credential
    assert not [n for n in names if bad.search(n)], sorted(n for n in names if bad.search(n))


def test_every_shipped_example_and_copied_spec_file_carries_its_synthetic_header():
    for path in sorted(EXAMPLES.glob("*.json")):
        doc = json.loads(path.read_text(encoding="utf-8"))
        if path.name.startswith("hpo_slice"):
            continue  # a verbatim copy of the spec's public-ontology slice, which has its own header
        assert str(doc.get("_label", "")).startswith(HEADER), path.name
    for path in sorted((PACKAGE / "tests" / "fixtures" / "spec").glob("*.json")):
        assert str(json.loads(path.read_text(encoding="utf-8")).get("_label", "")).startswith(HEADER), path.name
    for path in sorted(EXAMPLES.glob("*.synthetic.json")) + [EXAMPLES / "worked_case.input.json"]:
        assert str(json.loads(path.read_text(encoding="utf-8"))["_label"]).startswith("SYNTHETIC, not a real person"), path.name


def test_the_shipped_examples_reproduce_their_golden_files_byte_for_byte():
    buffer = io.StringIO()
    with redirect_stdout(buffer):
        assert check_examples() == 0
    assert "SUMMARY 6 of 6" in buffer.getvalue() and "FAIL" not in buffer.getvalue()


FORBIDDEN_KEYS = {"diagnosis", "diagnostic", "treatment", "therapy", "dose", "dosage", "drug", "compound", "points", "total_points", "verdict",
                  "classification", "acmg_class", "recommendation", "prognosis"}
FORBIDDEN_WORDS = re.compile(r"\b(?:prescrib\w*|dosage|dose|treat\w*|therap\w*|cure\w*|you have|you are diagnosed)\b", re.IGNORECASE)


def walk(obj, keys, strings):
    if isinstance(obj, dict):
        for k, v in obj.items():
            keys.add(k)
            walk(v, keys, strings)
    elif isinstance(obj, list):
        for v in obj:
            walk(v, keys, strings)
    elif isinstance(obj, str):
        strings.append(obj)


def test_no_shipped_output_has_a_verdict_points_or_clinical_field_and_no_clinical_wording():
    keys, strings = set(), []
    for path in [*sorted((EXAMPLES / "golden").glob("*.json")), *sorted((PACKAGE / "tests" / "fixtures" / "spec").glob("*.json"))]:
        walk(json.loads(path.read_text(encoding="utf-8")), keys, strings)
    assert not keys & FORBIDDEN_KEYS, keys & FORBIDDEN_KEYS
    for text in strings:
        cleaned = text.replace("not a diagnosis or clinical advice", "")
        assert not FORBIDDEN_WORDS.search(cleaned), text[:120]


def test_every_s05_output_says_research_use_only():
    for name in ("s05_answered", "s05_abstained", "worked_case"):
        doc = json.loads((EXAMPLES / "golden" / f"{name}.json").read_text(encoding="utf-8"))
        assert doc["output"]["research_use_only"] is True


def test_the_cli_runs_each_step_and_prints_sorted_json(capsys):
    assert main(["6a", str(EXAMPLES / "6a.input.json")]) == 0
    printed = capsys.readouterr().out
    assert json.loads(printed) and printed == json.dumps(json.loads(printed), sort_keys=True, indent=2, ensure_ascii=False) + "\n"
    assert main(["check-examples"]) == 0


def test_no_string_in_a_shipped_json_file_looks_like_a_personal_identifier():
    """Uses the schema package's own detector (email, government id, record number, nine or more digits in a row); the phone test is off because
    it also matches ISO dates."""
    from genoarch_schema import identifier_shape

    strings = []
    for path in [*EXAMPLES.rglob("*.json"), *(PACKAGE / "tests" / "fixtures").rglob("*.json")]:
        walk(json.loads(path.read_text(encoding="utf-8")), set(), strings)
    assert len(strings) > 500
    assert [s[:40] for s in strings if identifier_shape(s, phone=False)] == []
