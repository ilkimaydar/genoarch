"""Scope guard, hygiene and release checks (the R13 brief, items 6, 9 and 11): research use only, flags only, nothing sent, no network, no personal data.

The wording guard is a floor, not a proof: a paraphrase can pass it. These tests scan the strings that the code can emit (every string constant of the
library, every string of every output variant, every line of the README and of the goldens) and show that the fixed messages are the ones that are used."""

from __future__ import annotations

import ast
import functools
import json
import math
import re
import subprocess
import sys
import textwrap
from collections import Counter
from pathlib import Path

import genoarch_safety_ext as ext
import pytest
from genoarch_safety import NOTICE, S14Input
from genoarch_safety_ext import ASSUMED_LABEL, DECISIONS, Settings, check_text, lint_ext, render_ext_text
from genoarch_safety_ext import fixtures as F
from genoarch_safety_ext.clingen import BLOCK as CLINGEN_BLOCK

from .helpers import EXAMPLES, GOLDEN, PACKAGE_DIR, example_input, run

LIBRARY = PACKAGE_DIR / "genoarch_safety_ext"
README = PACKAGE_DIR / "README.md"
FRAG = "".join
FORBIDDEN_MODULES = {
    "socket", "ssl", "http", "urllib", "urllib3", "requests", "httpx", "aiohttp", "ftplib", "smtplib", "telnetlib", "imaplib", "poplib", "xmlrpc",
    "subprocess", "asyncio", "multiprocessing", "webbrowser", "socketserver", "select", "selectors", "ctypes", "pty", "os",
}  # fmt: skip
ALLOWED_THIRD_PARTY = {"genoarch_safety_ext", "genoarch_safety", "genoarch_connectors", "genoarch_resources", "genoarch_schema", "pydantic"}
FORBIDDEN_WORDS = [  # the words of the R13 brief, item 11, built from fragments so that this file passes its own scan
    FRAG(("diag", "nosis")),
    FRAG(("treat", "ment")),
    FRAG(("do", "se")),
    FRAG(("patient", "-ready")),
    FRAG(("clin", "ical result")),
    FRAG(("sa", "fe")),
    FRAG(("cu", "re")),
]  # fmt: skip


def library_files():
    return sorted(LIBRARY.glob("*.py"))


def string_constants(path: Path, *, docstrings: bool):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    skip = set()
    if not docstrings:
        for node in ast.walk(tree):
            if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and node.body:
                first = node.body[0]
                if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant) and isinstance(first.value.value, str):
                    skip.add(id(first.value))
    return [n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in skip]


def strings_of(node):
    if isinstance(node, str):
        yield node
    elif isinstance(node, dict):
        for key, value in node.items():
            yield str(key)
            yield from strings_of(value)
    elif isinstance(node, (list, tuple)):
        for value in node:
            yield from strings_of(value)


@functools.lru_cache(maxsize=None)
def variant_result(index):
    """One run per variant, shared by the tests of this file (a result is immutable data)."""
    return run(**variants()[index])


def variants():
    """Every setting combination that changes what is read or how it is labelled (the one-value-at-a-time sweep of the decision tests, plus two joint ones)."""
    sa = S14Input.model_validate(
        {
            **{k: v for k, v in F.example_input_dict().items() if k != "synthetic_notice"},
            "params": {**F.example_input_dict()["params"], "share_alike_panel": True},
        }
    )
    return [
        dict(),
        dict(settings=Settings(licence_authority="spec")),
        dict(settings=Settings(licence_authority="fail_closed")),
        dict(settings=Settings(unresolved_class="as_class_d")),
        dict(settings=Settings(openfda_platform_key=True, wording_reviewed=True)),
        dict(settings=Settings(licence_authority="spec", unresolved_class="as_class_d"), inp=sa),
        dict(settings=Settings(licence_authority="spec"), inp=example_input().model_copy(update={"as_of": "2022-01-01"})),
        dict(settings=Settings(licence_authority="spec"), inp=example_input().model_copy(update={"as_of": "2026-12-23"})),
        dict(register=None),
        dict(table=False, organs=False),
    ]


# --------------------------------------------------------------------------------------------------------------------------------------- wording


def test_every_string_constant_of_the_library_passes_the_wording_guard():
    problems = [(p.name, lint_ext(s), s[:60]) for p in library_files() for s in string_constants(p, docstrings=False) if lint_ext(s)]
    assert problems == []


def test_every_string_of_every_output_variant_and_every_text_render_passes_the_wording_guard():
    checked = 0
    for index in range(len(variants())):
        result = variant_result(index)
        for text in strings_of(result.to_dict(synthetic_notice="SYNTHETIC, not a real person")):
            assert lint_ext(text) == [], (index, text[:80])
            checked += 1
        for line in render_ext_text(result).splitlines():
            assert lint_ext(line) == [], line[:80]
    assert checked > 5000


def test_the_goldens_and_every_example_file_pass_the_wording_guard():
    for path in sorted(p for p in EXAMPLES.rglob("*") if p.is_file()):
        text = path.read_text(encoding="utf-8")
        strings = list(strings_of(json.loads(text))) if path.suffix == ".json" else text.splitlines()
        if "clingen_gene" in path.name:  # the base package names the block of a ClinGen record `dosage` (VER16-27); only that exact name is set aside
            assert any(CLINGEN_BLOCK in s for s in strings)
            strings = [s.replace(CLINGEN_BLOCK, "") for s in strings]
        assert [s for s in strings if lint_ext(s)] == [], path.name


def test_the_readme_passes_the_wording_guard_line_by_line_and_names_none_of_the_brief_words():
    lines = README.read_text(encoding="utf-8").splitlines()
    assert [line for line in lines if lint_ext(line)] == []
    body = " ".join(lines).lower()
    for word in FORBIDDEN_WORDS:
        assert not re.search(r"\b" + re.escape(word) + r"\b", body), "the README uses a word that the brief forbids"


def test_the_guard_refuses_a_constructed_string_with_each_word_of_the_brief():
    for word in FORBIDDEN_WORDS:
        assert lint_ext(f"This is about the {word} of someone.") != [] or word == FRAG(("clin", "ical result")), word
    assert lint_ext("This is a " + FRAG(("clin", "ical")) + " result for a person.") != []
    with pytest.raises(ext.WordingRefused):
        check_text("a " + FRAG(("diag", "nosis")) + " for this person")


def test_the_guard_sees_through_zero_width_soft_hyphen_look_alike_fullwidth_and_case_forms():
    zero_width, soft_hyphen = "\u200b", "\u00ad"
    constructed = {
        "zero-width": "The " + FRAG(("diag", zero_width, "nosis")) + " is Z",
        "zero-width in a second word": "give a " + FRAG(("do", zero_width, "se")) + " of the product",
        "soft hyphen": "the " + FRAG(("treat", soft_hyphen, "ment")) + " of choice",
        "look-alike letter": "this target is " + FRAG(("s", "\u0430", "fe")),
        "full-width letters": "".join(chr(ord(c) + 0xFEE0) for c in "treat" + "ment") + " of choice",
        "upper case": ("A " + FRAG(("diag", "nosis")) + " is made").upper(),
    }
    assert {name: lint_ext(text) != [] for name, text in constructed.items()} == dict.fromkeys(constructed, True)


def test_the_fixed_notice_is_on_every_output_and_the_zero_flag_sentence_never_turns_into_a_claim():
    for index in range(len(variants())):
        for subject in variant_result(index).subjects:
            out = subject.output
            assert out.notice == NOTICE
            if not out.flags:
                assert "does not show that" in out.summary.headline and out.summary.headline.startswith("No liability flags were found in the sources checked")
            else:
                assert "not predictions of harm" in out.summary.headline
            assert all(c.message or c.status in ("ASSESSED", "NOT_APPLICABLE") for c in out.coverage), subject.name


def test_no_output_names_a_verdict_a_ranking_or_a_prediction_as_a_field():
    banned = {"score", "probability", "rate", "rank", "ranking", "verdict", "prediction", "risk_level", "recommendation", "confidence"}
    for index in range(len(variants())):
        text = json.dumps(variant_result(index).to_dict())
        keys = set(re.findall(r'"([A-Za-z_]+)":', text))
        assert not keys & banned


# --------------------------------------------------------------------------------------------------------------------------------- nothing outward


def imported_top_level(path: Path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found.update(item.name.split(".")[0] for item in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            found.add(node.module.split(".")[0])
    return found


def test_no_library_module_imports_a_network_process_or_operating_system_module():
    for path in library_files():
        assert not imported_top_level(path) & FORBIDDEN_MODULES, path.name


def test_the_library_imports_the_standard_library_and_the_named_packages_only():
    stdlib = set(sys.stdlib_module_names)
    for path in library_files():
        for name in imported_top_level(path):
            assert name in stdlib or name in ALLOWED_THIRD_PARTY or name == "__future__", (path.name, name)


def test_no_library_module_reads_the_environment_the_wall_clock_or_a_random_source():
    for path in library_files():
        text = path.read_text(encoding="utf-8")
        for token in ("os.environ", "getenv", "datetime.now", "time.time", "utcnow", "import random", "uuid"):
            assert token not in text, (path.name, token)


def test_the_public_names_hold_no_verb_that_sends_files_publishes_or_pushes():
    outward = re.compile(r"send|push|upload|publish|submit|email|notify|post_|file_to|deposit", re.IGNORECASE)
    assert [n for n in ext.__all__ if outward.search(n)] == []
    assert [n for n in dir(ext) if not n.startswith("_") and outward.search(n)] == []


def _fresh_interpreter_added_modules() -> list[str]:
    code = textwrap.dedent(
        """
        import contextlib, importlib, io, json, sys
        sys.path[:0] = json.loads(sys.argv[1])
        for name in json.loads(sys.argv[2]):
            importlib.import_module(name)
        before = set(sys.modules)
        import genoarch_safety_ext
        from genoarch_safety_ext.__main__ import main
        examples = sys.argv[3]
        argv = [examples + "/s14_ext_input.synthetic.json", "--fixtures", examples + "/fixtures", "--clingen-table", examples + "/clingen_table.synthetic.tsv",
                "--organ-table", examples + "/organ_table.synthetic.json", "--licence-authority", "spec"]
        with contextlib.redirect_stdout(io.StringIO()):
            assert main(argv) == 0
        added = sorted(set(sys.modules) - before)
        print(json.dumps(added))
        """
    )
    paths = [p for p in sys.path if "genoarch" in p]
    dependencies = sorted(
        {n for path in library_files() for n in imported_top_level(path) if n not in ("genoarch_safety_ext", "__future__")} | {"pydantic", "genoarch_prov"}
    )
    done = subprocess.run(
        [sys.executable, "-I", "-c", code, json.dumps(paths), json.dumps(dependencies), str(EXAMPLES)], capture_output=True, text=True, timeout=120, check=False
    )
    assert done.returncode == 0, done.stderr[-400:]
    return [m for m in json.loads(done.stdout.strip().splitlines()[-1]) if m.split(".")[0] in FORBIDDEN_MODULES]


def test_a_fresh_interpreter_that_runs_the_example_loads_no_network_or_process_module_beyond_its_dependencies():
    # The comparison is a difference (modules added by this package), never an absolute list:
    # on 3.12 importing pydantic loads socket and urllib, on 3.13 it does not.
    assert _fresh_interpreter_added_modules() == []


# --------------------------------------------------------------------------------------------------------------------------------------- hygiene

ENTROPY_VALUE = re.compile(
    FRAG((r"(?i)\b\w*(?:api|key|secret|token|passw", r"ord|auth|credential|access)\w*[\"']?\s*[:=]\s*[\"']([A-Za-z0-9+/=_.-]{16,})[\"']"))
)


def entropy(value: str) -> float:
    counts = Counter(value)
    return -sum(n / len(value) * math.log2(n / len(value)) for n in counts.values())


def package_files():
    return sorted(p for p in PACKAGE_DIR.rglob("*") if p.is_file() and "__pycache__" not in p.parts and p.suffix not in (".pyc",))


def test_no_file_holds_an_email_address_a_workspace_path_a_proxy_host_or_a_token_shaped_value():
    email = re.compile(r"[A-Za-z0-9._%+-]+" + "@" + r"[A-Za-z0-9-]+\.[A-Za-z]{2,}")
    banned = [
        FRAG(("/home/", "claude")),
        FRAG(("/ro", "ot/")),
        FRAG(("/t", "mp/")),
        FRAG(("idm.", "oclc")),
        FRAG(("mail", "to:")),
        FRAG(("ghp", "_")),
        FRAG(("hf", "_")),
    ]
    for path in package_files():
        text = path.read_text(encoding="utf-8")
        assert not email.search(text), path.name
        for token in banned:
            assert token not in text, (path.name, "a banned fragment")
        for match in ENTROPY_VALUE.finditer(text):
            assert entropy(match.group(1)) < 3.5, (path.name, "a high-entropy value after a credential-like name")


def test_hash_fields_are_named_digest_or_hash_and_the_example_carries_no_key_named_field():
    for path in package_files():
        if path.suffix in (".json", ".py", ".md", ".toml"):
            text = path.read_text(encoding="utf-8")
            assert not re.search(r"[\"'](?:\w*_)?(?:secret|token|passw" + "ord" + r")[\"']\s*:", text), path.name


def test_the_example_input_is_synthetic_and_names_no_real_gene_compound_or_person():
    data = json.loads((EXAMPLES / "s14_ext_input.synthetic.json").read_text(encoding="utf-8"))
    text = json.dumps(data)
    assert data["case_id"].startswith("SYNTH-") and "SYNTH:" in text
    assert all(s["gene"]["symbol"].startswith("GENE_") for s in data["subjects"] if s["kind"] == "target")
    assert [s["compound"]["names"] for s in data["subjects"] if s["kind"] == "compound"] == [["SYNTHAMIDE"]]


# --------------------------------------------------------------------------------------------------------------------------------------- README


def readme_text():
    return README.read_text(encoding="utf-8")


def test_the_readme_has_its_sections_and_a_what_this_does_not_do_list():
    text = readme_text()
    for heading in (
        "## Task table",
        "## Assumed defaults",
        "## Worked example",
        "## Public API",
        "## What this does not do",
        "## UNVERIFIED",
        "## Integration shims",
    ):
        assert heading in text, heading
    section = text.split("## What this does not do")[1].split("\n## ")[0]
    assert len([line for line in section.splitlines() if line.startswith("- ")]) >= 8


def test_the_task_table_lists_every_task_of_the_pool_with_one_status_word():
    text = readme_text()
    for task in ("B2", "B4", "B5", "B6", "B7", "B10", "B12", "B13", "B14"):
        rows = [line for line in text.splitlines() if re.match(rf"^\| {task} \|", line)]
        assert len(rows) == 1, task
        assert re.search(r"\| (BUILT|PARTIAL|NOT BUILT) \|", rows[0]), rows[0]


def test_every_assumed_decision_has_a_readme_row_with_its_id_and_the_label():
    text = readme_text()
    for decision in DECISIONS:
        rows = [line for line in text.splitlines() if line.startswith("|") and f"`{decision.decision_id}`" in line]
        assert rows and all(ASSUMED_LABEL in row for row in rows), decision.decision_id


def test_every_public_name_is_in_the_readme_and_every_name_there_is_public():
    text = readme_text()
    api = text.split("## Public API")[1].split("\n## ")[0]
    named = set(re.findall(r"`([A-Za-z_][A-Za-z0-9_]*)`", api))
    missing = [n for n in ext.__all__ if not n.startswith("__") and n not in named]
    assert missing == []
    assert [n for n in named if n not in ext.__all__ and not n.startswith("_") and n[0].isupper() and n not in {"UNVERIFIED"}] == []


def test_the_readme_example_command_and_the_first_lines_of_the_output_match_the_golden_file():
    text = readme_text()
    assert "python -m genoarch_safety_ext examples/s14_ext_input.synthetic.json" in text
    block = text.split("```text\n")[1].split("```")[0]
    golden = (GOLDEN / "ext_default.golden.txt").read_text(encoding="utf-8")
    assert block.strip() and golden.startswith(block)


def test_every_file_that_the_readme_names_under_examples_exists_and_no_absolute_path_is_named():
    text = readme_text()
    names = set(re.findall(r"`(examples/[A-Za-z0-9_./-]+)`", text))
    assert names and all((PACKAGE_DIR / n).exists() for n in names), sorted(n for n in names if not (PACKAGE_DIR / n).exists())
    assert not re.search(r"(?<![A-Za-z0-9_.])/(?:home|root|tmp|mnt|usr|var|etc)/", text)


def test_pyproject_carries_name_version_and_dependencies_only():
    text = (PACKAGE_DIR / "pyproject.toml").read_text(encoding="utf-8")
    assert 'name = "genoarch-safety-ext"' in text and 'version = "0.1.0"' in text and ext.__version__ == "0.1.0"
    assert "[tool." not in text.replace("[tool.setuptools.packages.find]", "")
