"""Scope guard, identifier and path hygiene, no network, README and golden file, public API."""

from __future__ import annotations

import ast
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import genoarch_evidence_ext as pkg
import pytest
from genoarch_curation import SYNTHETIC_TABLES, BridgeInput, PointTables, S03Variant
from genoarch_evidence_ext import (
    DEFAULT_SETTINGS,
    TEMPLATES,
    WordingError,
    build_sidecar,
    combine_from_reads,
    draft_case_evidence,
    emittable_strings,
    ensure_tree_clean,
    export_all,
    find_forbidden,
    read_g2p_snapshot,
    render,
    retrieve_splice_scores,
    review_output,
    walk_strings,
    worked_example,
)

from .helpers import AS_OF, PACKAGE, SYNTHETIC, accepted_workspace, clock, example_doc, g2p_input, splice_transport

SOURCE_FILES = sorted((PACKAGE / "genoarch_evidence_ext").glob("*.py"))
TEXT_SUFFIXES = {".py", ".md", ".json", ".txt", ".toml", ".tsv"}


def _frag(*parts: str) -> str:
    return "".join(parts)


# Words of the scope guard, built from pieces so that no literal in this file is one of them.
REFUSED = {
    "dx": _frag("diag", "nosis"),
    "dx_verb": _frag("diag", "nosed"),
    "ready": _frag("patient", "-ready"),
    "care_call": _frag("pathogenic ", "call for care"),
    "clin": _frag("clin", "ical"),
    "clin_result": _frag("clin", "ical result"),
    "tx": _frag("treat", "ment"),
    "tx_verb": _frag("treat", "ed"),
    "dose": _frag("do", "se"),
    "dosage": _frag("do", "sage"),
    "safe": _frag("sa", "fe"),
    "safety": _frag("sa", "fety"),
    "cure": _frag("cu", "re"),
    "therapy": _frag("the", "rapy"),
    "action": _frag("action", "able"),
    "prescribe": _frag("pre", "scribe"),
}


# ---- scope guard -----------------------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("name", sorted(REFUSED))
def test_the_lint_refuses_each_word_class_even_inside_a_negation(name):
    word = REFUSED[name]
    assert find_forbidden(f"This is {word} for you.")
    assert find_forbidden(f"This is not {word}.")
    assert find_forbidden(f"This is NOT {word.upper()}.")
    assert find_forbidden(f"This is {word[:2]}\u200b{word[2:]}.")


def test_the_lint_passes_the_package_notice_and_plain_research_words():
    assert find_forbidden(pkg.RUO_NOTICE) == []
    assert find_forbidden("A variant, a gene, a score and a reviewer. Research use only.") == []


def test_render_refuses_a_hole_value_that_holds_a_refused_word():
    with pytest.raises(WordingError):
        render("NO_ROW_FOR_GENE", gene=REFUSED["tx"], release="v1")
    with pytest.raises(WordingError):
        render("NO_ROW_FOR_GENE", gene="GENE_A")  # a hole is missing
    with pytest.raises(WordingError):
        render("NO_ROW_FOR_GENE", gene="a\nb", release="v1")  # outside the closed alphabet


def test_every_template_and_the_notice_are_clean_with_sample_values():
    strings = emittable_strings()
    assert len(strings) == len(TEMPLATES) + 1
    assert [s for s in strings if find_forbidden(s)] == []


def _string_literals(path: Path) -> list[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    return [node.value for node in ast.walk(tree) if isinstance(node, ast.Constant) and isinstance(node.value, str)]


@pytest.mark.parametrize("path", SOURCE_FILES, ids=lambda p: p.name)
def test_no_string_literal_or_docstring_of_the_package_holds_a_refused_word(path):
    assert [s[:60] for s in _string_literals(path) if find_forbidden(s)] == []


def test_every_readme_line_the_golden_file_and_the_example_input_are_clean():
    readme = (PACKAGE / "README.md").read_text(encoding="utf-8").splitlines()
    assert [line[:60] for line in readme if find_forbidden(line)] == []
    assert find_forbidden((PACKAGE / "examples" / "example_output.golden.txt").read_text(encoding="utf-8")) == []
    assert [s[:60] for s in walk_strings(example_doc()) if find_forbidden(s)] == []


def test_every_output_the_modules_build_is_clean():
    doc = example_doc()
    kw = dict(clock=clock, release="SYN-REL-1", egress_gate_passed=True, as_of=AS_OF)
    variants = [S03Variant.from_dict(v) for v in doc["variants"]]
    outputs = [retrieve_splice_scores(variants, splice_transport(), licence_mode=m, **kw) for m in ("academic_nc", "open_only")]
    outputs.append(retrieve_splice_scores(variants, splice_transport(), licence_mode="academic_nc", **dict(kw, egress_gate_passed=False)))
    data, pin = g2p_input()
    reads = [read_g2p_snapshot(data, pin, archive_date=d) for d in ("2026-01-05", "2026-06-01")]
    outputs += [combine_from_reads(reads, SYNTHETIC_TABLES, as_of=a) for a in (None, AS_OF, "2025-01-01")] + [r.report for r in reads]
    outputs.append(read_g2p_snapshot(data + b"x", pin, archive_date="2026-06-01").report)
    bridge = BridgeInput.from_dict(dict(doc["svi"]["bridge"], as_of=AS_OF))
    outputs.append(draft_case_evidence(bridge, PointTables(ruleset="SYN", ps2={"L_mid": 2})))
    outputs.append(draft_case_evidence(BridgeInput.from_dict(dict(doc["svi"]["bridge"], person={}, as_of=AS_OF)), PointTables(ruleset="SYN", ps2={"L_mid": 2})))
    for citations in ({"SYN-CASE-1": "pmid:90000001"}, {}):
        ws, _ = accepted_workspace()
        out = review_output(ws, "2026-12-11T00:00:00Z", citations)
        outputs.append(out)
        sidecar = build_sidecar(out["s04_hand_off"], as_of=AS_OF)
        outputs += (
            [sidecar, build_sidecar({"items": []}, as_of=AS_OF)]
            + export_all(sidecar)
            + export_all(sidecar, DEFAULT_SETTINGS.with_value("SB4:D8", "sidecar_and_export_stubs"))
        )
    ws, _ = accepted_workspace(accept=False)
    outputs.append(review_output(ws, "2026-12-11T00:00:00Z", {}))
    assert len(outputs) > 15
    for out in outputs:
        ensure_tree_clean(out)


def test_the_worked_example_text_is_clean_and_stamps_every_decision_it_uses():
    text = worked_example.run(example_doc())
    assert find_forbidden(text) == [] and text.count("DEFAULT_ASSUMED") >= 9
    for decision_id in ("S04:O1", "S04:O3", "S04:WORDING_REVIEW", "SB4:D2", "SB4:D4", "SB4:D5", "SB4:D6", "SB4:D7", "SB4:D8"):
        assert decision_id in text


# ---- hygiene ---------------------------------------------------------------------------------------------------------------------------------------
def _package_text_files() -> list[Path]:
    return [p for p in sorted(PACKAGE.rglob("*")) if p.is_file() and p.suffix in TEXT_SUFFIXES and "__pycache__" not in p.parts]


FORBIDDEN_IN_FILES = {
    "email": re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+\.[A-Za-z]{2,}"),
    "workspace_path": re.compile(_frag("/ho", "me/", "claude") + "|" + _frag("/ro", "ot/") + "|" + _frag("/tm", "p/")),
    "token_shape": re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{20,}|sk-[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{12,}|xox[bap]-[A-Za-z0-9-]{10,})\b"),
    "proxy_word": re.compile(_frag("pro", "xy"), re.I),
    "session_word": re.compile(_frag("session", "_", "id"), re.I),
}


@pytest.mark.parametrize("name", sorted(FORBIDDEN_IN_FILES))
def test_no_file_of_the_package_holds_an_address_a_workspace_path_a_token_or_a_proxy_word(name):
    pattern = FORBIDDEN_IN_FILES[name]
    hits = [str(p.relative_to(PACKAGE)) for p in _package_text_files() if pattern.search(p.read_text(encoding="utf-8")) and p.name != "test_guards.py"]
    assert hits == []


SECRET_ASSIGNMENT = re.compile(
    r"(?i)(?:"
    + "|".join([_frag("tok", "en"), _frag("sec", "ret"), _frag("pass", "word"), _frag("au", "th"), _frag("cred", "ential"), _frag("api", "_?key")])
    + r")\w*\s*[:=]\s*[rbf]?[\"'][^\"'\s]{16,}[\"']"
)


def test_no_name_that_suggests_a_credential_is_assigned_a_long_quoted_value():
    hits = [
        str(p.relative_to(PACKAGE)) for p in _package_text_files() if p.name != "test_guards.py" and SECRET_ASSIGNMENT.search(p.read_text(encoding="utf-8"))
    ]
    assert hits == []
    assert SECRET_ASSIGNMENT.search(_frag("TOK", "EN_FORM = ") + '"' + "x" * 22 + '"')


def test_the_example_files_carry_the_synthetic_notice():
    assert example_doc()["synthetic_notice"] == SYNTHETIC
    golden = (PACKAGE / "examples" / "example_output.golden.txt").read_text(encoding="utf-8")
    assert golden.splitlines()[0].startswith(SYNTHETIC)
    for path in (PACKAGE / "examples").glob("*.json"):
        assert json.loads(path.read_text(encoding="utf-8"))["synthetic_notice"] == SYNTHETIC
    for path in (PACKAGE / "tests" / "fixtures").glob("*"):
        text = path.read_text(encoding="utf-8")
        assert (json.loads(text)["synthetic_notice"] if path.suffix == ".json" else text.splitlines()[0]) == SYNTHETIC


def test_the_input_is_refused_when_it_is_not_marked_synthetic(tmp_path, capsys):
    doc = example_doc()
    doc["synthetic_notice"] = "something else"
    path = tmp_path / "in.json"
    path.write_text(json.dumps(doc), encoding="utf-8")
    assert worked_example.main(["x", str(path)]) == 2
    assert capsys.readouterr().out == ""
    assert worked_example.main(["x"]) == 2


def test_no_example_field_name_looks_like_a_credential():
    names = re.compile(r"(?:api|key|secret|token|password|auth|credential|access)", re.I)

    def keys(node):
        if isinstance(node, dict):
            for k, v in node.items():
                yield k
                yield from keys(v)
        elif isinstance(node, list):
            for v in node:
                yield from keys(v)

    assert [k for k in keys(example_doc()) if names.search(k)] == []


# ---- no network ------------------------------------------------------------------------------------------------------------------------------------
NETWORK_MODULES = {"socket", "ssl", "http", "urllib", "urllib3", "requests", "httpx", "aiohttp", "ftplib", "smtplib", "telnetlib", "websocket", "websockets"}


@pytest.mark.parametrize("path", SOURCE_FILES, ids=lambda p: p.name)
def test_no_module_of_the_package_imports_a_network_library(path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    imported = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported |= {a.name.split(".")[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module.split(".")[0])
    assert imported & NETWORK_MODULES == set()


def test_importing_the_package_loads_no_network_module_beyond_its_siblings():
    code = (
        "import sys, json\n"
        "sys.path[:0] = json.loads(sys.argv[1])\n"
        "import genoarch_connectors, genoarch_curation, genoarch_evidence, genoarch_review, genoarch_resources\n"
        "before = set(sys.modules)\n"
        "import genoarch_evidence_ext\n"
        "new = {m.split('.')[0] for m in set(sys.modules) - before}\n"
        "print(json.dumps(sorted(new & set(json.loads(sys.argv[2])))))\n"
    )
    paths = [p for p in sys.path if p]
    done = subprocess.run([sys.executable, "-c", code, json.dumps(paths), json.dumps(sorted(NETWORK_MODULES))], capture_output=True, text=True, timeout=60)
    assert done.returncode == 0 and json.loads(done.stdout) == []


@pytest.mark.skipif(os.environ.get("GENOARCH_ALLOW_NETWORK") == "1", reason="GENOARCH_ALLOW_NETWORK=1 lifts the refusal of the conftest on purpose")
def test_a_socket_connect_is_refused_during_the_tests():
    """Review VER21-024: the four calls that the conftest replaces must raise its own error, a plain OSError with its fixed message. A bare `Exception` would
    also pass when the connection merely failed (a timeout, no route) and so said nothing about the fixture."""
    import socket

    refusal = "the genoarch_evidence_ext tests refuse network access (GENOARCH_ALLOW_NETWORK=1 lifts this)"
    address = ("192.0.2.1", 9)  # a documentation address: even without the fixture nothing answers there
    with socket.socket() as sock:
        calls = (
            lambda: socket.create_connection(address, timeout=1),
            lambda: socket.getaddrinfo("example.invalid", 80),
            lambda: sock.connect(address),
            lambda: sock.connect_ex(address),
        )
        for call in calls:
            with pytest.raises(OSError) as caught:
                call()
            assert type(caught.value) is OSError and str(caught.value) == refusal


# ---- README, golden file, public API --------------------------------------------------------------------------------------------------------------
def test_the_command_output_equals_the_golden_file_byte_for_byte():
    golden = (PACKAGE / "examples" / "example_output.golden.txt").read_bytes()
    assert worked_example.run(example_doc()).encode("utf-8") == golden
    assert worked_example.run(example_doc()).encode("utf-8") == golden  # a second run is the same


def test_the_readme_embeds_the_golden_text_and_names_every_decision_and_task():
    readme = (PACKAGE / "README.md").read_text(encoding="utf-8")
    golden = (PACKAGE / "examples" / "example_output.golden.txt").read_text(encoding="utf-8")
    assert "```text\n" + golden.rstrip("\n") + "\n```" in readme
    for decision_id in pkg.DECISIONS:
        assert decision_id in readme
    for task in ("S4-04", "S4-09", "S4-11", "S4-12", "SB4-03", "SB4-07", "SB4-11", "SB4-15", "SB4-18"):
        assert task in readme
    for heading in ("## What this does not do", "## Worked example", "## Public API", "## UNVERIFIED"):
        assert heading in readme
    assert "TODO" not in readme and "python -m genoarch_evidence_ext.worked_example" in readme


def test_the_readme_input_file_is_rebuilt_byte_for_byte_by_the_generator(tmp_path):
    namespace: dict = {}
    exec(
        compile((PACKAGE / "examples" / "make_example.py").read_text(encoding="utf-8"), "make_example", "exec"),
        {"__name__": "make_example_check", "__file__": str(tmp_path / "x.py")},
        namespace,
    )
    rebuilt = json.dumps(namespace["DOC"], indent=2, sort_keys=True) + "\n"
    assert rebuilt == (PACKAGE / "examples" / "example_input.synthetic.json").read_text(encoding="utf-8")


def test_python_310_syntax_only():
    for path in SOURCE_FILES + sorted((PACKAGE / "tests").glob("*.py")) + [PACKAGE / "conftest.py"]:
        ast.parse(path.read_text(encoding="utf-8"), feature_version=(3, 10))


def test_public_api_resolves_and_version_matches_the_project_file():
    assert [n for n in pkg.__all__ if not hasattr(pkg, n)] == [] and len(set(pkg.__all__)) == len(pkg.__all__)
    project = (PACKAGE / "pyproject.toml").read_text(encoding="utf-8")
    assert f'version = "{pkg.__version__}"' in project and 'name = "genoarch-evidence-ext"' in project and "dependencies" in project
    assert "[project.scripts]" not in project


def test_every_module_function_that_is_public_has_a_docstring():
    for path in SOURCE_FILES:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        assert ast.get_docstring(tree), path.name
        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.ClassDef)) and not node.name.startswith("_"):
                assert ast.get_docstring(node), f"{path.name}:{node.name}"


@pytest.mark.parametrize("seed", ["0", "1"])
def test_the_command_prints_the_golden_text_under_two_hash_seeds(seed):
    code = (
        "import sys, json\n"
        "sys.path[:0] = json.loads(sys.argv[1])\n"
        "from genoarch_evidence_ext import worked_example\n"
        "raise SystemExit(worked_example.main(['x', sys.argv[2]]))\n"
    )
    env = {"PYTHONHASHSEED": seed, "PATH": "/usr/bin:/bin"}
    done = subprocess.run(
        [sys.executable, "-c", code, json.dumps([p for p in sys.path if p]), str(PACKAGE / "examples" / "example_input.synthetic.json")],
        capture_output=True,
        env=env,
        timeout=120,
    )
    assert done.returncode == 0 and done.stdout == (PACKAGE / "examples" / "example_output.golden.txt").read_bytes()
