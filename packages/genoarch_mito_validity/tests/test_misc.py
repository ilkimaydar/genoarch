"""Shared helpers, provenance events, the command line, the golden worked example, the scope lint, file hygiene and the no-network proof."""

from __future__ import annotations

import ast
import importlib.util
import io
import json
import re
import subprocess
import sys
import textwrap
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

import genoarch_mito_validity as mv
import pytest
from genoarch_mito_validity import (
    FORBIDDEN_STEMS,
    RUO_NOTICE,
    Abstention,
    S4cInput,
    digest_of,
    dump,
    make_abstention,
    record_stage,
    run_4a,
    run_4c,
    scope_findings,
)
from genoarch_mito_validity.cli import HEADER, main, render, run_document
from genoarch_mito_validity.common import check_date_field, is_digest, parse_date
from genoarch_prov import ProvenanceLog
from genoarch_prov.chain import verify_chain
from pydantic import ValidationError

from ._helpers import EXAMPLE, GOLDEN, PACKAGE_DIR, example_document, gene_refs, make_store, sb3_4a_input

LIBRARY = PACKAGE_DIR / "genoarch_mito_validity"
ACTION_TOKEN = re.compile(r"^[a-z][a-z0-9_]{1,47}$")


# ----------------------------------------------------------------------------- helpers
def test_abstention_shape_follows_the_interop_form():
    item = make_abstention("SOME_CODE", "A reason in plain words.", "give_consent", "supply_pmid_or_doi", subject="GENE_A")
    assert isinstance(item, Abstention) and item.subject == "GENE_A"
    assert [r.action for r in item.resolves_with] == ["give_consent", "supply_pmid_or_doi"]
    assert all(ACTION_TOKEN.match(r.action) for r in item.resolves_with)
    with pytest.raises(ValidationError):
        make_abstention("X", "m", "Not A Token")


def _abstaining_runs():
    from genoarch_mito_validity import FunctionSource, GenCCRow, LiteratureRecord, S4dInput, run_4d

    from ._helpers import sb3_rows

    runs = [
        run_4a(sb3_4a_input(reference_length=16571)),
        run_4a(sb3_4a_input(calls=[], events=[])),
        run_4a(sb3_4a_input()),
        run_4a(sb3_4a_input(as_of="2021-01-01")),
    ]
    runs.append(run_4a(sb3_4a_input(qc_imports={"contamination": "suspected", "haplogroup": {"name": "SYN_H1"}})))
    runs.append(run_4c(S4cInput(genes=gene_refs(("GENE_A",)), as_of="2023-12-31"), make_store()))
    unmapped = sb3_rows() + [GenCCRow(gene="GENE_A", disease="DIS_9", moi="AD", submitter="S9", term="Confirmed", evaluated="2024-01-01")]
    runs.append(run_4c(S4cInput(genes=gene_refs(("GENE_A",))), make_store(unmapped)))
    base = {"case_id": "syn_case_0001", "targets": [{"gene": "GENE_A", "variant": {"hgvs": "p.Arg34Gly"}}]}
    record = LiteratureRecord(id="SYN:1", first_index="2020-01-01", first_pub="2020-01-01", text="Nothing here.")
    for extra in ({}, {"cgr_ceiling": "E0"}, {"cgr_ceiling": "E1"}):
        runs.append(run_4d(S4dInput(**base, **extra), FunctionSource("synthetic_replay", lambda q: [record])))
    return runs


def test_every_abstention_uses_action_tokens_and_names_a_reason():
    seen = 0
    for out in _abstaining_runs():
        for item in out.abstentions:
            seen += 1
            assert item.code and item.message and item.resolves_with
            assert all(ACTION_TOKEN.match(r.action) for r in item.resolves_with)
    assert seen >= 9


def test_digest_helpers():
    assert is_digest(digest_of({"a": 1})) and digest_of({"a": 1, "b": 2}) == digest_of({"b": 2, "a": 1}) and digest_of(1) != digest_of(2)
    assert not is_digest("abc") and not is_digest(None)


def test_date_helpers_name_the_field_and_do_not_echo_long_input():
    assert parse_date("2021-03-01", "as_of").isoformat() == "2021-03-01" and check_date_field(None, "x") is None
    for bad in ("2021-02-30", "21-03-01", "", 5, "2021-03-01T00:00:00"):
        with pytest.raises(ValueError):
            parse_date(bad, "as_of")
    with pytest.raises(ValueError) as caught:
        parse_date("x" * 500, "as_of")
    assert "as_of" in str(caught.value) and len(str(caught.value)) < 100


def test_dump_uses_aliases_and_plain_json_types():
    out = dump(run_4a(sb3_4a_input()))
    assert "class" in out["variants"][0]["hf"] and json.loads(json.dumps(out)) == out


def test_notice_names_the_research_use_line():
    assert RUO_NOTICE.startswith("Research use only") and "no points" in RUO_NOTICE


# ----------------------------------------------------------------------------- scope lint
def test_lint_flags_each_forbidden_stem_and_names_the_path():
    for stem in FORBIDDEN_STEMS:
        assert scope_findings({"a": ["fine", "text with " + stem.upper() + " inside"]}) == [f"$.a[1]: {stem}"]


def test_lint_passes_neutral_text_and_walks_nested_values():
    assert scope_findings({"a": ("one", {"b": "reading list and candidate labels"})}) == []
    assert scope_findings({"a": {"b": ["x", {"c": "patient-ready"}]}}) == ["$.a.b[1].c: patient-ready"]


def test_the_three_outputs_and_the_example_files_pass_the_lint():
    result = run_document(example_document())
    assert scope_findings(result) == []
    assert scope_findings(example_document()) == []
    for section in ("4a", "4c", "4d"):
        assert result[section]["notice"] == RUO_NOTICE


def test_library_source_has_no_clinical_wording_in_strings():
    words = tuple(FORBIDDEN_STEMS)
    for path in sorted(LIBRARY.glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                if path.name == "common.py" and node.value in FORBIDDEN_STEMS:
                    continue
                low = node.value.lower()
                hits = [w for w in words if w in low]
                assert not hits, (path.name, hits, node.value[:60])


# ----------------------------------------------------------------------------- provenance
def test_each_run_writes_a_started_and_a_finished_event_and_the_chain_verifies(tmp_path):
    log = ProvenanceLog(tmp_path / "events.jsonl")
    inp = sb3_4a_input()
    out_a = run_4a(inp)
    assert record_stage(log, run_id="run_syn_0001", at="2026-12-25T00:00:00Z", stage="mt_evidence", params=inp.params, output=out_a) == 2
    s4c = S4cInput(genes=gene_refs())
    record_stage(log, run_id="run_syn_0001", at="2026-12-25T00:00:01Z", stage="validity_resolve", params=s4c.params, output=run_4c(s4c, make_store()))
    report = verify_chain(tmp_path / "events.jsonl")
    assert report.ok and report.count == 4
    kinds = [json.loads(line)["kind"] for line in (tmp_path / "events.jsonl").read_text().splitlines()]
    assert kinds == ["stage_started", "stage_succeeded", "stage_started", "stage_succeeded"]


def test_an_abstained_run_is_recorded_as_abstained(tmp_path):
    log = ProvenanceLog(tmp_path / "events.jsonl")
    inp = sb3_4a_input(reference_length=16571)
    record_stage(log, run_id="run_syn_0002", at="2026-12-25T00:00:00Z", stage="mt_evidence", params=inp.params, output=run_4a(inp))
    kinds = [json.loads(line)["kind"] for line in (tmp_path / "events.jsonl").read_text().splitlines()]
    assert kinds == ["stage_started", "stage_abstained"]


def test_a_changed_event_breaks_the_chain(tmp_path):
    path = tmp_path / "events.jsonl"
    log = ProvenanceLog(path)
    inp = sb3_4a_input()
    record_stage(log, run_id="run_syn_0001", at="2026-12-25T00:00:00Z", stage="mt_evidence", params=inp.params, output=run_4a(inp))
    lines = path.read_text().splitlines()
    lines[1] = lines[1].replace("stage_succeeded", "stage_abstained")
    path.write_text("\n".join(lines) + "\n")
    assert not verify_chain(path).ok


def test_unknown_stage_is_refused(tmp_path):
    inp = sb3_4a_input()
    with pytest.raises(ValueError):
        record_stage(ProvenanceLog(tmp_path / "e.jsonl"), run_id="r", at="2026-12-25T00:00:00Z", stage="nope", params=inp.params, output=run_4a(inp))


# ----------------------------------------------------------------------------- command line and golden example
def test_the_example_and_golden_files_carry_the_synthetic_header():
    for path in (EXAMPLE, GOLDEN):
        document = json.loads(path.read_text(encoding="utf-8"))
        assert document["_header"] == HEADER == "SYNTHETIC, not a real person"
    assert example_document()["synthetic"] is True


def test_the_committed_example_is_what_the_builder_writes():
    spec = importlib.util.spec_from_file_location("build_example", PACKAGE_DIR / "examples" / "build_example.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert json.dumps(module.build(), indent=2, ensure_ascii=True) + "\n" == EXAMPLE.read_text(encoding="utf-8")


def test_the_golden_file_is_what_the_library_prints():
    assert render(run_document(example_document())) == GOLDEN.read_text(encoding="utf-8")


def test_main_prints_the_golden_text():
    buffer = io.StringIO()
    with redirect_stdout(buffer):
        assert main([str(EXAMPLE)]) == 0
    assert buffer.getvalue() == GOLDEN.read_text(encoding="utf-8")


def test_main_refuses_wrong_usage_and_bad_files(tmp_path):
    errors = io.StringIO()
    with redirect_stderr(errors):
        assert main([]) == 2
        assert main([str(tmp_path / "missing.json")]) == 2
        no_header = tmp_path / "no_header.json"
        no_header.write_text(json.dumps({"case_id": "syn_case_0001"}))
        assert main([str(no_header)]) == 2
    assert "usage" in errors.getvalue() and "/" not in errors.getvalue().replace("usage: python -m genoarch_mito_validity <example.json>", "")


def test_run_document_needs_the_header_and_skips_absent_sections():
    with pytest.raises(ValueError):
        run_document({"case_id": "syn_case_0001"})
    assert set(run_document({"_header": HEADER, "case_id": "syn_case_0001"})) == {"_header"}


def test_python_dash_m_matches_the_golden_file_in_a_fresh_interpreter():
    code = (
        "import sys, runpy; sys.path[:0] = %r; sys.argv = ['genoarch_mito_validity', %r]; "
        "runpy.run_module('genoarch_mito_validity', run_name='__main__')"
        % ([str(PACKAGE_DIR)] + [str(PACKAGE_DIR.parent / n) for n in ("genoarch_schema", "genoarch_prov", "genoarch_interop")], str(EXAMPLE))
    )
    run = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True, timeout=80, check=False)
    assert run.returncode == 0, run.stderr[-500:]
    assert run.stdout == GOLDEN.read_text(encoding="utf-8")


def test_worked_example_headline_numbers():
    golden = json.loads(GOLDEN.read_text(encoding="utf-8"))
    assert golden["4a"]["verdict"] == "partial" and [v["id"] for v in golden["4a"]["variants"]][:2] == ["MT-3500-A-G", "MT-5300-C-T"]
    assert [g["hgnc"] for g in golden["4c"]["genes"]][:2] == ["GENE_A", "GENE_B"]
    assert [r["id"] for r in golden["4d"]["reading_list"]] == ["SYN:1003", "SYN:1001", "SYN:1002", "SYN:1004"]
    assert golden["4d"]["groups"][0]["count"] == 5


# ----------------------------------------------------------------------------- hygiene
def _text_files():
    for path in sorted(PACKAGE_DIR.rglob("*")):
        if path.is_file() and "__pycache__" not in path.parts and ".hypothesis" not in path.parts and path.suffix in (".py", ".json", ".md", ".toml", ".txt"):
            yield path


def test_no_file_holds_an_address_token_session_id_or_local_path():
    at = "@"
    patterns = {
        "email": re.compile(r"[A-Za-z0-9._%+-]+" + at + r"[A-Za-z0-9-]+\.[A-Za-z]{2,}"),
        "token": re.compile(r"(?:gh" + "p_|github" + "_pat_|sk-[A-Za-z0-9]|AK" + "IA[0-9A-Z]{8}|xox[bp]-)"),
        "private_block": re.compile("-----BEGIN [A-Z ]*" + "PRIVATE"),
        "bearer": re.compile(r"Bearer\s+[A-Za-z0-9._-]{12,}"),
        "local_path": re.compile("(?:/ho" + "me/|/ro" + "ot/|/Us" + r"ers/|C:\\Us" + "ers)"),
        "proxy": re.compile(r"(?:https?_" + "proxy|ht" + r"tps?://[^\s\"']*proxy)", re.I),
    }
    for path in _text_files():
        text = path.read_text(encoding="utf-8", errors="ignore")
        for name, pattern in patterns.items():
            found = pattern.search(text)
            assert not found, (path.relative_to(PACKAGE_DIR).as_posix(), name)


def test_the_library_reads_no_environment_variable_and_no_clock():
    for path in sorted(LIBRARY.glob("*.py")):
        text = path.read_text(encoding="utf-8")
        assert "os.environ" not in text and "getenv" not in text, path.name
        for needle in ("datetime.now", "date.today", "time.time", "utcnow", "import random", "from random", "uuid4", "time.sleep"):
            assert needle not in text, (path.name, needle)


def test_pyproject_lists_name_version_and_dependencies_only():
    text = (PACKAGE_DIR / "pyproject.toml").read_text(encoding="utf-8")
    assert 'name = "genoarch-mito-validity"' in text and 'version = "0.1.0"' in text and "dependencies" in text
    assert mv.__version__ == "0.1.0"


# ----------------------------------------------------------------------------- no network
FORBIDDEN_MODULES = {
    "socket", "ssl", "http", "urllib", "urllib3", "requests", "httpx", "aiohttp", "ftplib", "smtplib", "telnetlib", "imaplib", "poplib", "xmlrpc",
    "subprocess", "asyncio", "multiprocessing", "webbrowser", "socketserver", "select", "selectors", "ctypes", "pty", "shlex",
}  # fmt: skip


def imported_modules(path: Path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found.update(item.name.split(".")[0] for item in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            found.add(node.module.split(".")[0])
    return found


def imported_module_paths(path: Path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found.update(item.name for item in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            found.add(node.module)
    return found


def test_no_library_module_imports_a_network_or_process_module():
    for path in sorted(LIBRARY.glob("*.py")):
        assert not imported_modules(path) & FORBIDDEN_MODULES, (path.name, imported_modules(path) & FORBIDDEN_MODULES)


def test_the_library_depends_on_pydantic_and_sibling_genoarch_packages_only():
    allowed = {"pydantic", "genoarch_schema", "genoarch_prov", "genoarch_interop", "genoarch_mito_validity", "__future__"}
    stdlib = set(sys.stdlib_module_names) if hasattr(sys, "stdlib_module_names") else None
    for path in sorted(LIBRARY.glob("*.py")):
        for name in imported_modules(path):
            assert name in allowed or stdlib is None or name in stdlib, (path.name, name)


def test_the_test_run_refuses_outgoing_connections():
    import socket

    with pytest.raises(OSError, match="refuse network"):
        socket.create_connection(("host.invalid", 80))
    with pytest.raises(OSError, match="refuse network"):
        socket.getaddrinfo("host.invalid", 80)


def _fresh_interpreter_added_modules(extra_line: str = "pass"):
    """Forbidden modules that the library added in a fresh interpreter, beyond what its own dependencies had already loaded.

    The proof is a difference of `sys.modules` before and after importing the library, as in genoarch_gov.
    """
    dependencies = sorted({name for path in LIBRARY.glob("*.py") for name in imported_module_paths(path) if not name.startswith("genoarch_mito_validity")})
    code = textwrap.dedent(
        """
        import importlib, json, sys
        sys.path[:0] = %r
        for name in %r:
            importlib.import_module(name)
        before = set(sys.modules)
        from genoarch_mito_validity import cli
        document = json.load(open(%r))
        cli.run_document(document)
        %s
        added = sorted((set(sys.modules) - before) & %r)
        print(json.dumps(added))
        """
    ) % (
        [str(PACKAGE_DIR)] + [str(PACKAGE_DIR.parent / n) for n in ("genoarch_schema", "genoarch_prov", "genoarch_interop")],
        dependencies,
        str(EXAMPLE),
        extra_line,
        FORBIDDEN_MODULES,
    )
    run = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True, timeout=80, check=False)
    assert run.returncode == 0, run.stderr[-1500:]
    return json.loads(run.stdout.strip().splitlines()[-1])


def test_a_fresh_interpreter_that_ran_all_three_stages_loaded_no_network_module_through_the_library():
    assert _fresh_interpreter_added_modules() == []


def test_the_fresh_interpreter_check_can_fail():
    """Negative control: a network module imported after the baseline is reported."""
    assert "ftplib" in _fresh_interpreter_added_modules("import ftplib")
