"""Hygiene checks on the package itself, so that the promises of the README, the docs and the brief stay true.

* Python 3.10: every file parses with feature_version (3, 10) and none uses a library name that arrived in 3.11 or later. No 3.10 interpreter was
  available when the package was written; these checks stand in for running the suite on one.
* Determinism and privacy: the source imports no network, clock, random, logging or process library; no file holds an email address, a token, a
  proxy address or an emoji.
* Every TODO names an owner step; every constant marked PICK is an owner decision listed in OPEN_CONSTANTS, or a named guard.
* Type hints and docstrings; the closed vocabularies of constants and models agree.
* The three exact messages equal S01 section 5; the README example runs and prints what the README shows; the docs show the constants and cue
  counts the code has; the port notes name every golden, schema and data file; a headline accuracy number never appears without the strict one.
"""
import ast
import json
import re
import typing
from pathlib import Path

from genoarch_phenotyping import __all__ as exported
from genoarch_phenotyping import constants as C
from genoarch_phenotyping import models
from genoarch_phenotyping.rules import PRE_POST_CLASSES

PACKAGE = Path(__file__).resolve().parents[1]
ROOT = PACKAGE.parents[1]
THIS = Path(__file__).resolve()
SKIP_DIRS = {".hypothesis", "__pycache__", ".pytest_cache"}
SRC_DIR = PACKAGE / "genoarch_phenotyping"


def package_files(suffixes):
    """Every file of the package with one of the suffixes, without caches."""
    return sorted(p for p in PACKAGE.rglob("*") if p.is_file() and p.suffix in suffixes and not SKIP_DIRS & set(p.relative_to(PACKAGE).parts))


PY_FILES = package_files({".py"})
TEXT_FILES = package_files({".py", ".json", ".jsonl", ".md", ".txt", ".toml"})
SRC_FILES = sorted(SRC_DIR.glob("*.py"))


def rel(path):
    return str(path.relative_to(PACKAGE))


def imported_modules(tree):
    """Top-level names of every module imported anywhere in a syntax tree."""
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                yield alias.name.split(".")[0]
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            yield node.module.split(".")[0]


# --------------------------------------------------------------------------------------------------------------------------- Python 3.10
NEWER_NAMES = {  # library and typing names that arrived in Python 3.11 or later
    "tomllib", "ExceptionGroup", "BaseExceptionGroup", "StrEnum", "Self", "assert_never", "assert_type", "LiteralString", "Never", "Required",
    "NotRequired", "Unpack", "TypeVarTuple", "reveal_type", "dataclass_transform", "override", "batched", "file_digest", "TaskGroup", "sumprod",
    "cbrt", "exp2", "UTC",
}


def test_every_python_file_parses_as_python_3_10_and_uses_no_newer_library_name():
    problems = []
    for path in PY_FILES:
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path), feature_version=(3, 10))
        except SyntaxError as error:
            problems.append(f"{rel(path)}: {error}")
            continue
        for node in ast.walk(tree):
            names = set()
            if isinstance(node, ast.Name):
                names.add(node.id)
            elif isinstance(node, ast.Attribute):
                names.add(node.attr)
            elif isinstance(node, ast.alias):
                names.update({node.name, node.name.split(".")[0]})
            if names & NEWER_NAMES:
                problems.append(f"{rel(path)}:{node.lineno} uses {sorted(names & NEWER_NAMES)}")
            if hasattr(ast, "TryStar") and isinstance(node, ast.TryStar):
                problems.append(f"{rel(path)}:{node.lineno} uses except*")
    assert problems == []


def test_the_declared_python_floor_is_3_10():
    text = (PACKAGE / "pyproject.toml").read_text(encoding="utf-8")
    assert 'requires-python = ">=3.10"' in text and "data/*.json" in text and "schemas/*.json" in text


# ------------------------------------------------------------------------------------------------------------- determinism, network, privacy
FORBIDDEN_IMPORTS = {  # the source of the package reads no clock, no random source, no network, no process and writes no log
    "socket", "ssl", "http", "urllib", "urllib3", "httpx", "requests", "aiohttp", "ftplib", "smtplib", "asyncio", "subprocess", "webbrowser",
    "time", "datetime", "random", "secrets", "uuid", "logging",
}


def test_the_source_imports_no_network_clock_random_logging_or_process_library():
    problems = []
    for path in SRC_FILES:
        found = set(imported_modules(ast.parse(path.read_text(encoding="utf-8")))) & FORBIDDEN_IMPORTS
        if found:
            problems.append(f"{path.name}: {sorted(found)}")
    assert problems == []


def test_the_source_has_no_dynamic_import_eval_exec_or_environment_reader():
    problems = []
    for path in SRC_FILES:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        called = {node.func.id for node in ast.walk(tree) if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)}
        attributes = {node.attr for node in ast.walk(tree) if isinstance(node, ast.Attribute)}
        if {"__import__", "eval", "exec", "compile"} & called or {"environ", "getenv", "import_module"} & attributes:
            problems.append(path.name)
    assert problems == []


EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")
SECRET_SHAPES = [  # written in pieces so that this file does not match itself
    re.compile(r"\bgh[pousr]" + r"_[A-Za-z0-9]{20,}"), re.compile(r"\bhf" + r"_[A-Za-z0-9]{20,}"), re.compile(r"\bsk" + r"-[A-Za-z0-9_-]{20,}"),
    re.compile(r"\bAKIA" + r"[0-9A-Z]{16}"), re.compile(r"\bxox" + r"[abprs]-[A-Za-z0-9-]{10,}"), re.compile(r"-----BEGIN [A-Z ]*PRIVATE" + r" KEY-----"),
    re.compile(r"\beyJ" + r"[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}"),
]
PROXY_SHAPES = [
    re.compile(r"https?://[^\s\"']*prox", re.IGNORECASE), re.compile(r"HTTPS?_" + r"PROXY", re.IGNORECASE), re.compile(r"mail" + r"to:", re.IGNORECASE),
    re.compile(r"\.c" + r"cr\b"),
]
EMOJI = re.compile("[\U0001f000-\U0001faff\u2600-\u27bf\u2b50\u2b55\ufe0f\u200d]")


def test_no_file_holds_an_email_address_a_token_a_proxy_address_or_an_emoji():
    problems = []
    for path in TEXT_FILES:
        text = path.read_text(encoding="utf-8")
        for name, pattern in [("email", EMAIL), *[("secret", p) for p in SECRET_SHAPES], *[("proxy", p) for p in PROXY_SHAPES], ("emoji", EMOJI)]:
            if pattern.search(text):
                problems.append(f"{rel(path)}: {name}")
    assert problems == []


def test_the_synthetic_corpus_and_the_golden_files_say_they_are_synthetic():
    corpus = (PACKAGE / "tests" / "data" / "corpus.synthetic.txt").read_text(encoding="utf-8")
    assert "SYNTHETIC" in corpus.splitlines()[0].upper()
    for path in (PACKAGE / "tests" / "golden").glob("*.json"):
        assert json.loads(path.read_text(encoding="utf-8"))["_label"].startswith("SYNTHETIC"), path.name


# ----------------------------------------------------------------------------------------------------------------------- open constants
def test_every_todo_names_an_owner_step():
    pattern = re.compile(r"TODO(?! owner: \S)")
    problems = []
    for path in TEXT_FILES:
        if path != THIS:
            problems += [f"{rel(path)}:{n}" for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1) if pattern.search(line)]
    assert problems == []


GUARDS = {"MAX_PHRASE_TOKENS", "MAX_UNRESOLVED_CHARS", "CONFORMAL_TOLERANCE", "QUANTILE_TOLERANCE"}  # implementation limits, not decisions


def constant_notes():
    """Name to text for each assignment of constants.py: its own lines and the comment lines directly above it."""
    lines = (SRC_DIR / "constants.py").read_text(encoding="utf-8").splitlines()
    notes = {}
    for node in ast.parse("\n".join(lines)).body:
        if isinstance(node, (ast.Assign, ast.AnnAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            first = node.lineno - 1
            while first > 0 and lines[first - 1].lstrip().startswith("#"):
                first -= 1
            for target in targets:
                if isinstance(target, ast.Name):
                    notes[target.id] = "\n".join(lines[first:node.end_lineno])
    return notes


def test_every_constant_marked_pick_or_author_wording_is_an_owner_decision_or_a_guard():
    registry = " ".join(name for name, *_ in C.OPEN_CONSTANTS)
    problems = []
    for name, note in constant_notes().items():
        if name == "OPEN_CONSTANTS" or name in GUARDS:
            continue
        marked = "PICK" in note or "AUTHOR WORDING" in note or "TODO owner" in note
        if marked and "TODO owner" not in note and "AUTHOR WORDING" not in note:
            problems.append(f"{name}: marked PICK without an owner step")
        covered = name in registry or (name.startswith("CONF_") and "CONF_*" in registry)
        if marked and not covered:
            problems.append(f"{name}: not in OPEN_CONSTANTS")
    assert problems == []


def test_the_open_constant_registry_is_well_formed():
    assert all(len(row) == 4 and all(str(part) != "" for part in (row[0], row[2], row[3])) for row in C.OPEN_CONSTANTS)
    assert len({row[0] for row in C.OPEN_CONSTANTS}) == len(C.OPEN_CONSTANTS)


# ----------------------------------------------------------------------------------------------------------------- hints, docstrings, names
def test_every_module_class_and_public_function_has_a_docstring_and_every_function_has_type_hints():
    problems = []
    for path in SRC_FILES:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        if not ast.get_docstring(tree):
            problems.append(f"{path.name}: module docstring")
        owners = [tree] + [n for n in tree.body if isinstance(n, ast.ClassDef)]
        for owner in owners:
            for node in owner.body:
                if isinstance(node, (ast.FunctionDef, ast.ClassDef)) and not node.name.startswith("_") and not ast.get_docstring(node):
                    problems.append(f"{path.name}: {node.name} docstring")
        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef):
                args = node.args
                every = args.posonlyargs + args.args + args.kwonlyargs + [a for a in (args.vararg, args.kwarg) if a]
                if any(a.annotation is None for a in every if a.arg not in ("self", "cls")) or (node.returns is None and node.name != "__init__"):
                    problems.append(f"{path.name}:{node.lineno} {node.name} type hints")
    assert problems == []


def test_every_exported_name_exists():
    import genoarch_phenotyping

    assert sorted(exported) == sorted(set(exported)) and [n for n in exported if not hasattr(genoarch_phenotyping, n)] == []


def test_the_closed_vocabularies_of_the_models_are_the_constants():
    assert typing.get_args(models.FlagCode) == C.FLAG_CODES
    assert typing.get_args(models.ReviewReason) == C.REVIEW_REASONS
    assert typing.get_args(models.ReasonCode) == C.REASON_CODES


def test_the_three_exact_messages_are_the_ones_of_the_specification():
    assert C.MSG_1A == "Not enough clinical text to extract phenotypes. Add findings or enter HPO terms directly."
    assert C.MSG_1B == "The findings contradict each other: {term} is recorded as both present and excluded. Resolve the conflict to continue."
    assert C.MSG_1D == (
        "These phenotypes do not separate the candidate diseases at your error budget ({N} diseases remain plausible). "
        "Examining {next_1}, {next_2} or {next_3} would narrow them most."
    )
    assert C.MSG_1D_HEAD + C.MSG_1D_NEXT[3] == C.MSG_1D


# ------------------------------------------------------------------------------------------------------------------------------ the docs
def block(path, name):
    """The text of the fenced block that follows the marker `<!-- name -->` in a markdown file."""
    text = path.read_text(encoding="utf-8")
    match = re.search(rf"<!-- {re.escape(name)} -->\s*```[a-z]*\n(.*?)```", text, re.DOTALL)
    assert match, f"{name} block missing in {rel(path)}"
    return match.group(1)


def test_the_readme_example_runs_and_prints_what_the_readme_shows(real_engine, monkeypatch, capsys):
    readme = PACKAGE / "README.md"
    code, shown = block(readme, "example"), block(readme, "output")
    monkeypatch.chdir(ROOT)
    exec(compile(code, "README.md", "exec"), {"__name__": "__readme__"})
    assert capsys.readouterr().out == shown


def test_the_docs_show_the_constants_and_cue_counts_the_code_has():
    doc = PACKAGE / "docs" / "lexical_rules.md"
    names = [
        "TAU_TERM_MILLI", "TAU_REVIEW_FLOOR_MILLI", "CONF_BASE_MILLI", "CONF_LEN_MILLI", "CONF_IC_HIGH_IC6", "CONF_IC_HIGH_MILLI", "CONF_IC_MID_IC6",
        "CONF_IC_MID_MILLI", "CONF_AMBIGUITY_MILLI", "CONF_AMBIGUITY_CAP_MILLI", "CONF_ASSERTION_MILLI", "CONF_FLOOR_MILLI", "CONF_CAP_MILLI",
        "REVIEW_ON_NEGATION", "MIN_TERMS_FOR_1A", "OVER_GENERAL_IC6", "MAX_REPLACED_BY_HOPS", "MIN_STRATUM_CAL", "DEFAULT_K_MAX",
    ]
    assert block(doc, "constants").splitlines() == [f"{name} = {getattr(C, name)!r}" for name in names]
    rules = json.loads((SRC_DIR / "data" / "assertion_rules.json").read_text(encoding="utf-8"))
    expected = [f"{cls:<10} window {rules['windows'][cls]:>2}  phrases {len(rules['classes'][cls]):>3}" for cls in PRE_POST_CLASSES]
    expected += [f"{key:<10} phrases {len(rules[key]):>3}" for key in ("pseudo", "terminators", "family_terminators")]
    assert block(doc, "cues").splitlines() == expected


def test_the_port_notes_name_every_golden_schema_and_data_file():
    notes = (PACKAGE / "docs" / "js_port_notes.md").read_text(encoding="utf-8")
    needed = [p.name for folder in (PACKAGE / "tests" / "golden", SRC_DIR / "schemas", SRC_DIR / "data") for p in sorted(folder.glob("*.json"))]
    assert len(needed) >= 14 and [name for name in needed if name not in notes] == []


def test_a_headline_ranking_number_never_appears_without_the_strict_number():
    problems = []
    for path in package_files({".py", ".md", ".toml"}):  # prose and code; the JSON files hold numbers that can look alike by chance
        if path == THIS:
            continue
        text = path.read_text(encoding="utf-8")
        for match in re.finditer(r"0\.613|0\.658|top-1(?! posterior)", text):
            if "0.232" not in text[max(0, match.start() - 600):match.end() + 600]:
                problems.append(f"{rel(path)}: {match.group(0)} at {match.start()}")
    assert problems == []


def test_the_readme_says_what_the_package_does_not_do():
    text = (PACKAGE / "README.md").read_text(encoding="utf-8")
    assert "## What this does not do" in text and "No clinical accuracy claim" in text and "synthetic" in text.lower()
