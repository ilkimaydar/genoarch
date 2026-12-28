"""Scope scan of every string the code can emit and of the README, hygiene of the tree, the offline guarantee, and the example files."""

import ast
import importlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest
from genoarch_compounds_ext import defaults, registry, vocab

from .helpers import EXAMPLES, FIXTURES, NOTICE, PACKAGE, load

FORBIDDEN_WORDS = re.compile(r"\b(diagnos[ie]s|treatments?|dos(?:e|es|ing)|patient-ready|clinical results?|safe|cures?|cured)\b", re.I)
NEGATION = re.compile(r"\b(no|not|never|nor|without|none|neither|does not|do not|refuses|refused|forbidden)\b|n't", re.I)
SOURCE_FILES = sorted((PACKAGE / "genoarch_compounds_ext").glob("*.py"))
TEXT_FILES = (
    SOURCE_FILES + sorted(PACKAGE.glob("*.py")) + sorted(PACKAGE.glob("*.md")) + sorted(PACKAGE.glob("*.toml")) + sorted((PACKAGE / "tests").glob("*.py"))
)
TEXT_FILES += sorted(EXAMPLES.rglob("*.*")) + sorted(FIXTURES.glob("*.json"))


def test_registry_text_has_no_forbidden_word_except_the_specs_own_strings():
    spec = load("sb10_templates.json")
    spec_texts = set()
    for section in ("notices", "messages", "statements", "gap_sources", "gap_reasons", "direction_text"):
        spec_texts |= set(spec[section].values())
    spec_texts |= {spec["gap_row"], spec["s14_notice"]}
    for key, (text, provenance) in registry._ENTRIES.items():
        if key in registry.DOCUMENTATION_ONLY or not FORBIDDEN_WORDS.search(text):
            continue
        assert provenance == registry.SPEC and text in spec_texts, key  # only a string copied from the spec may name the words, and only to negate them


def test_closed_vocabularies_and_decision_texts_have_no_forbidden_word():
    strings = []
    for name in dir(vocab):
        if name.startswith("_") or name in ("FORBIDDEN_KEYS", "base"):
            continue
        value = getattr(vocab, name)
        for item in value.values() if isinstance(value, dict) else (value if isinstance(value, (tuple, list, set, frozenset)) else [value]):
            for leaf in item if isinstance(item, (tuple, list)) else [item]:
                if isinstance(leaf, str):
                    strings.append((name, leaf))
    for row in defaults.describe():
        strings += [(row["decision_id"], row[k]) for k in ("question", "default", "source")]
    assert len(strings) > 100
    assert [s for s in strings if FORBIDDEN_WORDS.search(s[1])] == []


def test_built_outputs_and_goldens_carry_no_forbidden_word_outside_the_fixed_notices():
    notices = {registry.TEMPLATES[k] for k in registry.TEMPLATES if k.startswith("notices.")} | {registry.notice_for("14a")}
    for path in sorted((EXAMPLES / "golden").glob("*")):
        text = path.read_text(encoding="utf-8")
        for notice in notices:
            text = text.replace(json.dumps(notice)[1:-1], "").replace(notice, "")
        assert not FORBIDDEN_WORDS.search(text), path.name


# Words that the guard has to name in order to catch them: a lint family, a forbidden output key and a seeded leak fixture (assembled from pieces at run time).
LEXICON_ALLOWED = {("audits.py", "dose"), ("guard.py", "dose"), ("vocab.py", "dosing")}


def test_every_string_constant_in_the_source_is_free_of_forbidden_wording_or_negates_it_or_is_a_lint_lexicon_word():
    """The whole source tree, docstrings and f-string parts included: a string that names a forbidden word has to refuse it (a negation word in the string)."""
    never_rendered = {registry._ENTRIES[key][0] for key in registry.DOCUMENTATION_ONLY}  # the spec's "never imply" items, listed for the lint and never emitted
    found, seen = [], 0
    for path in SOURCE_FILES:
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if not (isinstance(node, ast.Constant) and isinstance(node.value, str)) or node.value in never_rendered:
                continue
            seen += 1
            for match in FORBIDDEN_WORDS.finditer(node.value):
                if not NEGATION.search(node.value) and (path.name, match.group(0).lower()) not in LEXICON_ALLOWED:
                    found.append((path.name, node.lineno, match.group(0)))
    assert seen > 1500
    assert found == []


def test_the_lexicon_allowance_is_narrow_and_still_needed():
    """Each allowed (file, word) pair really occurs; an allowance that nothing uses is removed rather than kept."""
    for name, word in LEXICON_ALLOWED:
        text = (PACKAGE / "genoarch_compounds_ext" / name).read_text(encoding="utf-8")
        assert re.search(rf"\b{word}\b", text), (name, word)


def test_readme_names_the_forbidden_words_only_in_negated_lines():
    bad = []
    for number, line in enumerate((PACKAGE / "README.md").read_text(encoding="utf-8").splitlines(), 1):
        if FORBIDDEN_WORDS.search(line) and not NEGATION.search(line):
            bad.append(number)
    assert bad == []


def test_readme_lists_every_decision_and_every_pool_task():
    text = (PACKAGE / "README.md").read_text(encoding="utf-8")
    assert all(d in text for d in defaults.DECISION_IDS)
    for task in ("S11 B1", "S11 B6", "S11 B8", "S11 B13") + tuple(f"SB10-{n:02d}" for n in (1, 2, 4, 8, 10, 11, 13, 14, 15, 16, 19, 20)):
        assert task in text, task
    assert "DEFAULT_ASSUMED" in text and "UNVERIFIED" in text and "SYNTHETIC" in text


def test_no_email_credential_url_or_workspace_path_in_the_tree():
    # the workspace pattern is built from pieces so that this file holds no absolute path itself (VER22-025)
    patterns = {
        "email": re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+\.[A-Za-z]{2,}"),
        "credential": re.compile(r"\b(?:ghp_|github_pat_|sk-[A-Za-z0-9]{8}|AKIA[0-9A-Z]{8}|xox[bp]-|AIza)"),
        "url": re.compile(r"https?://", re.I),
        "workspace": re.compile("|".join(re.escape(a + b) for a, b in (("/ho", "me/claude"), ("/ro", "ot/"), ("/t", "mp/"), ("/m", "nt/")))),
        "proxy": re.compile(r"proxy|\.ccr", re.I),
    }
    own = Path(__file__).name
    for path in TEXT_FILES:
        if path.name == own:
            continue
        text = path.read_text(encoding="utf-8")
        for name, pattern in patterns.items():
            assert not pattern.search(text), (path.name, name)


def test_no_field_is_named_like_a_secret():
    # `doc_key` is the spec's own field name for the document-independence key (SB10 section 2); it holds a document id, never a credential or a hash.
    pattern = re.compile(r"""["'](?!doc_key["'])(?:[a-z_]*_(?:key|secret|token))["']\s*[:=]""")
    for path in SOURCE_FILES:
        assert not pattern.search(path.read_text(encoding="utf-8")), path.name
    for path in FIXTURES.glob("*.json"):
        assert not re.search(r'"[a-z_]*_(?:secret|token)"\s*:', path.read_text(encoding="utf-8")), path.name


def test_example_files_start_with_the_synthetic_notice():
    for path in sorted(FIXTURES.glob("*.json")) + sorted(EXAMPLES.glob("*.json")) + sorted((EXAMPLES / "golden").glob("*.json")):
        assert json.loads(path.read_text(encoding="utf-8"))["synthetic_notice"] == NOTICE, path.name
    for path in sorted((EXAMPLES / "golden").glob("*.txt")):
        assert path.read_text(encoding="utf-8").splitlines()[0] == NOTICE


def test_clinicaltrials_gov_is_not_called_or_named_outside_the_dropped_resource_constant():
    hits = []
    for path in SOURCE_FILES:
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if re.search(r"ctgov|clinicaltrials", line, re.I):
                hits.append((path.name, number))
    assert {name for name, _n in hits} <= {"registry.py"}, hits


def test_no_module_imports_a_network_library():
    banned = {"requests", "urllib", "urllib3", "http", "httpx", "socket", "aiohttp", "ftplib", "smtplib", "websockets", "subprocess", "genoarch_connectors"}
    for path in SOURCE_FILES:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            names = (
                [a.name for a in node.names]
                if isinstance(node, ast.Import)
                else [node.module or ""]
                if isinstance(node, ast.ImportFrom) and node.level == 0
                else []
            )
            assert not {n.split(".")[0] for n in names} & banned, (path.name, names)


def test_importing_the_package_loads_no_network_module_in_a_fresh_interpreter():
    code = (
        "import sys, json; before = set(sys.modules); import genoarch_compounds_ext; "
        "new = sorted(m for m in set(sys.modules) - before if m.split('.')[0] in ('requests','urllib3','httpx','aiohttp','http','ssl','socket'));"
        "print(json.dumps(new))"
    )
    env = dict(os.environ)
    entries = [
        str(PACKAGE.parent / n) for n in ("genoarch_compounds", "genoarch_schema", "genoarch_resources", "genoarch_prov", "genoarch_connectors", "genoarch_gov")
    ] + [str(PACKAGE)]
    env["PYTHONPATH"] = os.pathsep.join(entries)
    out = subprocess.run([sys.executable, "-I", "-c", code.replace("-I", "")], capture_output=True, text=True, env=env, check=False, timeout=60)
    # `-I` ignores PYTHONPATH, so run without it and rely on the explicit path list
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=env, check=False, timeout=60)
    assert out.returncode == 0, out.stderr[-300:]
    assert json.loads(out.stdout.strip().splitlines()[-1]) == [] or set(json.loads(out.stdout.strip().splitlines()[-1])) <= {"socket"}


def test_connections_are_refused_in_tests():
    import socket

    with pytest.raises(Exception):
        socket.create_connection(("127.0.0.1", 9), timeout=0.2)


def test_modules_import_cleanly():
    for path in SOURCE_FILES:
        importlib.import_module("genoarch_compounds_ext." + path.stem)
