"""The worked example (golden bytes, CLI), the spec example copies, and the hygiene rules: wording, paths, hash-field names, no network."""

import ast
import importlib.util
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest
from genoarch_target_ext import scopeguard

HERE = Path(__file__).resolve().parent
PACKAGE_DIR = HERE.parent
CODE_DIR = PACKAGE_DIR / "genoarch_target_ext"
EXAMPLES = PACKAGE_DIR / "examples"
NOTICE = "SYNTHETIC, not a real person"
SIBLINGS = ("genoarch_schema", "genoarch_prov", "genoarch_resources", "genoarch_connectors", "genoarch_target", "genoarch_structure")


def _env():
    paths = [str(PACKAGE_DIR.parent / name) for name in SIBLINGS] + [str(PACKAGE_DIR)]
    return {**os.environ, "PYTHONPATH": os.pathsep.join(paths)}


def _builder():
    spec = importlib.util.spec_from_file_location("build_examples", EXAMPLES / "build_examples.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# ---- the worked example ----------------------------------------------------------------------------------------------------------------------------


def test_the_golden_output_is_what_the_input_produces_byte_for_byte():
    assert _builder().build() == (EXAMPLES / "golden_output.json").read_text(encoding="utf-8")


def test_the_command_line_reproduces_the_golden_output():
    done = subprocess.run(
        [sys.executable, "-m", "genoarch_target_ext", "run", str(EXAMPLES / "worked_example.synthetic.json")],
        cwd=PACKAGE_DIR,
        env=_env(),
        capture_output=True,
        text=True,
        timeout=80,
    )
    assert done.returncode == 0 and done.stdout == (EXAMPLES / "golden_output.json").read_text(encoding="utf-8")


def test_the_command_line_lists_the_nine_decisions():
    done = subprocess.run([sys.executable, "-m", "genoarch_target_ext", "decisions"], cwd=PACKAGE_DIR, env=_env(), capture_output=True, text=True, timeout=60)
    assert done.returncode == 0 and len(json.loads(done.stdout)) == 9


def test_a_document_without_the_notice_is_refused_and_not_echoed(tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({"synthetic_notice": "a value that must not be echoed"}), encoding="utf-8")
    done = subprocess.run(
        [sys.executable, "-m", "genoarch_target_ext", "run", str(bad)], cwd=PACKAGE_DIR, env=_env(), capture_output=True, text=True, timeout=60
    )
    assert done.returncode == 2 and "must not be echoed" not in done.stdout + done.stderr


def test_the_example_run_changes_when_a_default_assumed_setting_is_changed(example_doc):
    from genoarch_target_ext.defaults import DEFAULT_SETTINGS
    from genoarch_target_ext.example_run import run_worked_example

    default = run_worked_example(example_doc)
    caller = run_worked_example(
        example_doc, DEFAULT_SETTINGS.changed(user_prediction_upload="accept_class_d_tainted", afdb_terms="cc_by_confirmed", licence_authority="spec_wins")
    )
    assert default["s10_admission"]["default"]["admitted"] is False and caller["s10_admission"]["default"]["admitted"] is True
    assert default["b7_licence_wiring"]["conflicts"] != caller["b7_licence_wiring"]["conflicts"]
    assert default["s10_retrieval"]["model_records"][0]["storage"] != caller["s10_retrieval"]["model_records"][0]["storage"]
    assert {a["label"] for a in default["assumptions"]} == {"DEFAULT_ASSUMED"}


# ---- synthetic notices and the spec copies ---------------------------------------------------------------------------------------------------------


def test_every_json_example_carries_the_exact_notice_at_the_top_level():
    files = sorted(EXAMPLES.glob("*.json"))
    assert len(files) == 2
    for path in files:
        assert json.loads(path.read_text(encoding="utf-8"))["synthetic_notice"] == NOTICE


def test_every_text_example_starts_with_the_synthetic_line():
    for path in sorted(
        [*EXAMPLES.glob("*.txt"), *EXAMPLES.glob("*.tsv"), *EXAMPLES.glob("*.csv"), *(HERE / "fixtures").glob("*.tsv"), *(HERE / "fixtures").glob("*.txt")]
    ):
        assert path.read_text(encoding="utf-8").splitlines()[0] == NOTICE


def test_the_spec_example_copies_keep_their_own_synthetic_headers():
    s09 = json.loads((HERE / "fixtures" / "S09_worked_example.synthetic.json").read_text(encoding="utf-8"))
    assert s09["_label"].startswith("SYNTHETIC")
    for name in ("example_answered.synthetic.json", "example_abstained.synthetic.json"):
        doc = json.loads((HERE / "fixtures" / name).read_text(encoding="utf-8"))
        assert doc["synthetic"] is True and doc["note"].startswith("SYNTHETIC")


def test_the_stage_ten_spec_inputs_are_accepted_by_the_sibling_input_model():
    from genoarch_structure import S10Input

    for name in ("example_answered.synthetic.json", "example_abstained.synthetic.json"):
        doc = json.loads((HERE / "fixtures" / name).read_text(encoding="utf-8"))
        assert S10Input.model_validate(doc["input"]).target.uniprot.startswith("P0SYN")


SPEC_COPIES = (
    ("S09_examples", "S09_worked_example.synthetic.json"),
    ("S10_examples", "example_answered.synthetic.json"),
    ("S10_examples", "example_abstained.synthetic.json"),
)


def spec_copy_states(root):
    """For each spec example copy, in order: ("same" | "differs" | "missing", file name). The originals sit in `<root>/stages/<folder>/`."""
    states = []
    for sub, name in SPEC_COPIES:
        original = Path(root) / "stages" / sub / name
        if not original.is_file():
            states.append(("missing", name))
        elif original.read_bytes() == (HERE / "fixtures" / name).read_bytes():
            states.append(("same", name))
        else:
            states.append(("differs", name))
    return states


def test_the_copies_equal_the_originals_when_the_spec_folder_is_given():
    root = os.environ.get("GENOARCH_SPEC_DIR")
    if not root:
        pytest.skip("GENOARCH_SPEC_DIR is not set")
    states = spec_copy_states(root)
    assert [name for state, name in states if state == "differs"] == []
    missing = sum(state == "missing" for state, _ in states)
    if missing:  # a folder without the originals compared nothing before this check: say so instead of passing (VER26-002)
        pytest.skip(
            "GENOARCH_SPEC_DIR must name the planning folder that holds stages/ with S09_examples and S10_examples; "
            f"{missing} of {len(states)} originals are not there"
        )


def _write_originals(root, changed=()):
    """A planning folder that holds the three originals: byte for byte the copies, except the named ones."""
    for sub, name in SPEC_COPIES:
        (root / "stages" / sub).mkdir(parents=True, exist_ok=True)
        (root / "stages" / sub / name).write_bytes(b"changed" if name in changed else (HERE / "fixtures" / name).read_bytes())


def test_the_spec_copy_check_tells_same_from_differs_from_missing(tmp_path):
    first, second, third = SPEC_COPIES
    _write_originals(tmp_path, changed=(second[1],))
    (tmp_path / "stages" / third[0] / third[1]).unlink()
    assert spec_copy_states(tmp_path) == [("same", first[1]), ("differs", second[1]), ("missing", third[1])]


def test_a_spec_folder_without_the_originals_is_skipped_with_the_expected_folder_named_and_never_echoed(tmp_path, monkeypatch):
    monkeypatch.setenv("GENOARCH_SPEC_DIR", str(tmp_path))
    with pytest.raises(pytest.skip.Exception, match="the planning folder that holds stages/") as caught:
        test_the_copies_equal_the_originals_when_the_spec_folder_is_given()
    assert "3 of 3" in str(caught.value) and str(tmp_path) not in str(caught.value)


def test_a_spec_folder_with_equal_originals_passes_and_one_with_a_differing_original_fails(tmp_path, monkeypatch):
    equal, differing = tmp_path / "equal", tmp_path / "differing"
    _write_originals(equal)
    _write_originals(differing, changed=(SPEC_COPIES[1][1],))
    monkeypatch.setenv("GENOARCH_SPEC_DIR", str(equal))
    test_the_copies_equal_the_originals_when_the_spec_folder_is_given()
    monkeypatch.setenv("GENOARCH_SPEC_DIR", str(differing))
    with pytest.raises(AssertionError):
        test_the_copies_equal_the_originals_when_the_spec_folder_is_given()


# ---- wording (scope guard) ------------------------------------------------------------------------------------------------------------------------


def test_no_string_the_code_can_emit_carries_forbidden_wording():
    assert scopeguard.scan_package(CODE_DIR) == []


def test_the_golden_output_and_the_example_input_carry_no_forbidden_wording():
    assert scopeguard.scan_tree(json.loads((EXAMPLES / "golden_output.json").read_text(encoding="utf-8"))) == []
    # the embedded bundle carries the sibling contract's own field name for the ClinGen gene copy-number score; only that name is allowed
    doc = json.loads((EXAMPLES / "worked_example.synthetic.json").read_text(encoding="utf-8"))
    assert scopeguard.scan_tree(doc, allowed_keys=frozenset({"do" + "sage"})) == []


def test_no_readme_line_carries_forbidden_wording():
    assert scopeguard.scan_lines((PACKAGE_DIR / "README.md").read_text(encoding="utf-8")) == []


def test_the_readme_states_the_scope_in_its_first_lines():
    head = "\n".join((PACKAGE_DIR / "README.md").read_text(encoding="utf-8").splitlines()[:12])
    assert "Research use only" in head or "research use only" in head.lower()


# ---- hygiene ---------------------------------------------------------------------------------------------------------------------------------------


def _files():
    for path in sorted(PACKAGE_DIR.rglob("*")):
        if path.is_file() and "__pycache__" not in path.parts and path.suffix in {".py", ".md", ".json", ".toml", ".tsv", ".txt"}:
            yield path


def test_no_committed_file_holds_an_absolute_workspace_path_or_an_address():
    patterns = [
        re.compile(p)
        for p in (
            "/" + "home/",
            "/" + "root/",
            "/" + "Users/",
            "/" + "sessions/",
            "/" + "mnt/",
            "[A-Za-z]:" + r"\\",
            r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b",
            "pro" + "xy",
        )
    ]
    for path in _files():
        text = path.read_text(encoding="utf-8")
        for pattern in patterns:
            assert not pattern.search(text), f"{path.name} matches {pattern.pattern}"


def test_hash_fields_are_never_named_key_secret_or_token():
    bad = re.compile(r"^[a-z][a-z0-9_]*_(?:key|secret|token)$")

    def keys(node):
        if isinstance(node, dict):
            for k, v in node.items():
                yield k
                yield from keys(v)
        elif isinstance(node, list):
            for v in node:
                yield from keys(v)

    for name in ("golden_output.json", "worked_example.synthetic.json"):
        for key in keys(json.loads((EXAMPLES / name).read_text(encoding="utf-8"))):
            assert not bad.match(key)
    for path in CODE_DIR.rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and bad.match(node.value):
                pytest.fail(f"{path.name}:{node.lineno} uses {node.value!r} as a field name")


def test_the_package_source_imports_no_network_client():
    banned = {"requests", "httpx", "aiohttp", "urllib3", "urllib.request", "http.client", "socket", "ftplib", "smtplib", "websocket", "websockets"}
    for path in CODE_DIR.rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            names = [a.name for a in node.names] if isinstance(node, ast.Import) else [node.module or ""] if isinstance(node, ast.ImportFrom) else []
            assert not banned & set(names), f"{path.name} imports a network module"


def test_importing_the_package_adds_no_third_party_http_client_to_the_interpreter():
    code = (
        "import sys; before=set(sys.modules); import genoarch_target_ext; new=set(sys.modules)-before; "
        "print(sorted(m for m in new if m.split('.')[0] in {'requests','httpx','aiohttp','urllib3'}))"
    )
    done = subprocess.run([sys.executable, "-c", code], cwd=PACKAGE_DIR, env=_env(), capture_output=True, text=True, timeout=60)
    assert done.returncode == 0 and done.stdout.strip() == "[]"


def test_the_pyproject_holds_name_version_and_dependencies_only():
    text = (PACKAGE_DIR / "pyproject.toml").read_text(encoding="utf-8")
    project = re.search(r"^\[project\]\n(.*?)(?=^\[|\Z)", text, re.S | re.M).group(1)
    assert 'name = "genoarch-target-ext"' in project and 'version = "0.1.0"' in project
    assert sorted(re.findall(r"^([a-z-]+)\s*=", project, re.M)) == ["dependencies", "name", "version"]
    assert "[project." not in text
