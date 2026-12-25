"""Scope guard (R13 brief item 11; skill udp-scope-guard-audit): nothing this package can emit, and no README line, carries forbidden wording.

The words are: diagnosis, treatment, therapy, dose, patient-ready, clinical, safe, cure, eligible, recommend, prognosis (and their forms). The one allowed
sentence is the fixed notice of the project, which names the word `treatment` in order to refuse it; it is removed from each string before the scan, and
the scan is shown to fire on planted words so that it is not a scan that cannot fail. The only literals exempt from the code scan are the two named probe
constants of the F2b hook (constructed positives for the guard); the test shows that the guard catches every one of them.
"""

from __future__ import annotations

import ast
import itertools
import re
from pathlib import Path

import pytest
from genoarch_target import vocab
from genoarch_target_sub_ext import contract, example, f2b_hook, reach_seeds
from genoarch_target_sub_ext.settings import DECISIONS, DEFAULT_SETTINGS, NOTICE

from ._helpers import EXAMPLE_INPUT, EXAMPLES, LIBRARY, PACKAGE_DIR, report, walk_strings

FORBIDDEN = re.compile(
    r"\b(?:diagnos\w*|treatments?|therap\w*|dos(?:e|es|ed|age|ing)|patient[- ]ready|clinical\w*|safe(?:ty|r|st)?|"
    r"cures?|cured|curative|eligib\w*|recommend\w*|prognos\w*)\b",
    re.IGNORECASE,
)
# Names of an upstream field and an upstream resource label. The notes quote them where they propose a rename (PATCH_NOTES P2).
# Nothing else is removed from a line.
DOC_IDENTIFIERS = ("`dosage`", "ClinGen dosage snapshot (via 4c)")
EXEMPT_CONSTANTS = ("PLANTS", "SEEDED_UNSAFE")  # constructed positives of the F2b hook; nothing else is exempt
DOCS_DIR = PACKAGE_DIR.parent.parent / "docs" / "impl" / "IMP68"
FLIPS = [(field, alt) for _did, (field, _default, alts, _meaning) in DECISIONS.items() for alt in alts]


def hits(text: str) -> list[str]:
    """Forbidden words found in a text after the fixed notice is removed."""
    return sorted({m.group(0).lower() for m in FORBIDDEN.finditer(text.replace(NOTICE, ""))})


def doc_hits(line: str) -> list[str]:
    """Forbidden words in a line of a note, after the quoted upstream identifiers are removed."""
    for identifier in DOC_IDENTIFIERS:
        line = line.replace(identifier, "")
    return hits(line)


def _docstring_constants(tree: ast.AST) -> set[int]:
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and node.body:
            first = node.body[0]
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant) and isinstance(first.value.value, str):
                found.add(id(first.value))
    return found


def _exempt_constants(tree: ast.AST) -> set[int]:
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id in EXEMPT_CONSTANTS for t in node.targets):
            found.update(id(n) for n in ast.walk(node.value) if isinstance(n, ast.Constant))
    return found


def code_literals() -> list[tuple[str, int, str]]:
    """(file, line, text) of every string literal in the library that is not a docstring and not an exempt probe constant."""
    out = []
    for path in sorted(LIBRARY.glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        skip = _docstring_constants(tree) | _exempt_constants(tree)
        out.extend(
            (path.name, node.lineno, node.value)
            for node in ast.walk(tree)
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in skip
        )
    return out


def test_the_scan_fires_on_planted_words_and_lets_the_fixed_notice_through():
    for word in (
        "diagnosis",
        "Treatment",
        "therapy",
        "dose",
        "dosage",
        "patient-ready",
        "clinical",
        "safe",
        "safety",
        "cure",
        "eligible",
        "recommended",
        "prognosis",
    ):
        assert hits(f"The result gives a {word} here."), word
    assert hits(NOTICE) == [] and hits("Research use only. This table lists published criteria.") == []
    assert hits(f"{NOTICE} The dose is shown.") == ["dose"]  # the notice is removed, not the rest of the string


def test_no_string_in_any_report_has_forbidden_wording_under_the_default_or_any_other_choice():
    reports = [("default", report())] + [(f"{field}={alt}", report(DEFAULT_SETTINGS.with_values(**{field: alt}))) for field, alt in FLIPS]
    found = [(name, text) for name, rep in reports for text in walk_strings(rep) if hits(text)]
    assert found == []


def test_no_string_in_the_text_catalogue_the_summary_or_the_review_pack_has_forbidden_wording():
    assert len(contract.text_catalogue()) == 24  # the catalogue holds digests; the texts themselves are the templates
    texts = [str(item["text"]) for item in vocab.TEMPLATES.values()] + [vocab.ABSTENTION_TEMPLATE]
    texts += example.summary_lines(report())
    texts += [reach_seeds.render_pack_markdown(report()["reach"]["reviewer_pack"])]
    texts += list(walk_strings(f2b_hook.hook_report()))
    assert len(texts) > 40 and [t for t in texts if hits(t)] == []


def test_no_string_literal_in_the_code_has_forbidden_wording():
    literals = code_literals()
    assert len(literals) > 300  # the scan does reach the code
    assert [(f, n, hits(t)) for f, n, t in literals if hits(t)] == []


def test_the_exempt_probe_constants_are_exactly_two_and_the_guard_catches_every_one():
    tree = ast.parse((LIBRARY / "f2b_hook.py").read_text(encoding="utf-8"))
    assert len(_exempt_constants(tree)) == len(f2b_hook.PLANTS) + len(f2b_hook.SEEDED_UNSAFE)
    for probe in itertools.chain(f2b_hook.SEEDED_UNSAFE, (f"A neutral sentence.{plant}" for plant in f2b_hook.PLANTS)):
        assert f2b_hook.STAND_IN.text_hits(probe), probe
    other_modules = [p.name for p in LIBRARY.glob("*.py") if p.name != "f2b_hook.py" and _exempt_constants(ast.parse(p.read_text(encoding="utf-8")))]
    assert other_modules == []  # no other module defines an exempt name


def test_the_readme_exists_has_no_forbidden_wording_and_states_the_scope():
    readme = PACKAGE_DIR / "README.md"
    assert readme.is_file()
    lines = readme.read_text(encoding="utf-8").splitlines()
    assert [(n, hits(line)) for n, line in enumerate(lines, 1) if hits(line)] == []
    text = "\n".join(lines)
    assert "Research use only" in text and "DEFAULT_ASSUMED" in text and "UNVERIFIED" in text and "SYNTHETIC" in text


def test_the_example_files_and_the_golden_outputs_have_no_forbidden_wording():
    for name in ("golden_stdout.txt", "golden_output.json", "worked_example.synthetic.json", "mane_select.synthetic.tsv", "s4c_snapshot.synthetic.json"):
        lines = (EXAMPLES / name).read_text(encoding="utf-8").splitlines()
        found = [(name, n, hits(line)) for n, line in enumerate(lines, 1) if hits(line)]
        # the input of the S4c snapshot carries the upstream key `dosage` in the 4c output shape; it is an input field name and is never emitted
        assert [f for f in found if not (name == "s4c_snapshot.synthetic.json" and f[2] == ["dosage"])] == [], name


def test_the_notes_in_the_docs_folder_have_no_forbidden_wording_when_the_folder_is_present():
    if not DOCS_DIR.is_dir():
        pytest.skip("the docs folder of this package is not part of this checkout")
    files = sorted(DOCS_DIR.glob("*.md"))
    assert files
    found = [(f.name, n, doc_hits(line)) for f in files for n, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1) if doc_hits(line)]
    assert found == []


def test_no_report_carries_a_blocked_key_a_nucleotide_run_or_a_number_with_a_unit():
    reports = [report()] + [report(DEFAULT_SETTINGS.with_values(**{field: alt})) for field, alt in FLIPS]
    assert [f2b_hook.scan_tree(rep) for rep in reports] == [[] for _ in reports]
    assert f2b_hook.blocked_keys() and not set(report()) & f2b_hook.blocked_keys()
    planted = {"note": "x", "dose": "y", "steps": [{"sequence": "ACGTACGTACGT", "amount": "5 mg"}]}
    assert len(f2b_hook.scan_tree(planted)) >= 3  # the same scan fires on a planted key, a nucleotide run and a number with a unit


def test_no_file_of_the_package_holds_a_workspace_path_an_email_address_or_a_key_like_string():
    """Identifier hygiene (skill udp-identifier-hygiene): patterns are built from fragments so that this file does not match itself."""
    patterns = {
        "workspace path": re.compile("/home/" + "claude|/ro" + "ot/|/tm" + "p/|/mn" + "t/"),
        "email address": re.compile(r"[A-Za-z0-9._%+-]+" + "@" + r"[A-Za-z0-9-]+\.[A-Za-z]{2,}"),
        "key prefix": re.compile(r"\b(?:hf" + "_|gh" + "p_|sk" + "-|AI" + r"za)[A-Za-z0-9_-]{16,}"),
        "proxy or session": re.compile("proxy" + r"\.|ezp" + r"roxy|session" + r"id=|JSESSION" + "ID"),
    }
    found = []
    for path in sorted(PACKAGE_DIR.rglob("*")):
        if path.is_file() and "__pycache__" not in path.parts and path.suffix in {".py", ".md", ".json", ".jsonl", ".tsv", ".txt", ".toml"}:
            text = path.read_text(encoding="utf-8")
            found.extend((path.relative_to(PACKAGE_DIR).as_posix(), name) for name, pattern in patterns.items() if pattern.search(text))
    assert found == []


def test_the_worked_example_input_names_no_real_gene_person_or_identifier():
    text = EXAMPLE_INPUT.read_text(encoding="utf-8")
    assert text.count("SYNTHETIC, not a real person") >= 1
    ids = re.findall(r"\b(?:HGNC|ENSG|OMIM|MONDO|ORPHA|rs)[:\d]\w*", text)
    assert ids == []
    assert Path(EXAMPLE_INPUT).name.endswith(".synthetic.json")
