"""Hygiene: the research-use-only line, no personal identifiers, no absolute paths, no secret-shaped text, every example marked synthetic."""

from __future__ import annotations

import ast
import json
import re

import pytest
from genoarch_governance_ext import SYNTHETIC_NOTICE

from tests._helpers import EXAMPLES, FIXTURES, PACKAGE

TEXT_SUFFIXES = {".py", ".md", ".txt", ".json", ".csv", ".sql", ".toml"}
FILES = sorted(p for p in PACKAGE.rglob("*") if p.is_file() and p.suffix in TEXT_SUFFIXES and "__pycache__" not in p.parts and ".pytest_cache" not in p.parts)
# the research-use-only vocabulary: words that would turn a research record into a statement about care or safety
FORBIDDEN = re.compile(r"diagnos|treatment|\bdos(e|age|ing)\b|patient|clinical|\bsafe(ty)?\b|pathogenic", re.I)
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+\.[A-Za-z]{2,}")
ABSOLUTE = re.compile("(" + "/ho" + "me/|/ro" + "ot/|/tm" + "p/|/Us" + "ers/|[A-Za-z]:" + r"\\\\" + ")")
# secret shapes are assembled from pieces so this file does not match itself
SECRET_SHAPES = [
    re.compile("gh" + r"[pousr]_[A-Za-z0-9]{20,}"),
    re.compile("s" + r"k-[A-Za-z0-9]{20,}"),
    re.compile("AK" + r"IA[0-9A-Z]{16}"),
    re.compile("xo" + r"x[abp]-[0-9A-Za-z-]{10,}"),
    re.compile("-----BEGIN " + r"[A-Z ]*PRIVATE KEY"),
    re.compile("e" + r"yJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\."),
    re.compile(r"Bearer\s+[A-Za-z0-9._-]{20,}"),
]


def string_constants_without_docstrings(path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    docstrings = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and node.body:
            first = node.body[0]
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant) and isinstance(first.value.value, str):
                docstrings.add(id(first.value))
    return [n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in docstrings]


def test_the_scan_sees_the_package():
    assert len(FILES) > 40


@pytest.mark.parametrize("path", sorted((PACKAGE / "genoarch_governance_ext").glob("*.py")), ids=lambda p: p.name)
def test_no_string_the_code_can_emit_uses_care_or_safety_wording(path):
    bad = [s for s in string_constants_without_docstrings(path) if FORBIDDEN.search(s)]
    assert bad == []


@pytest.mark.parametrize(
    "path",
    [p for p in FILES if p.suffix in {".md", ".txt", ".json", ".csv", ".sql"} and p.parent.name != "tests"] or [None],
    ids=lambda p: p.name if p else "none",
)
def test_documents_and_examples_use_no_care_or_safety_wording(path):
    text = path.read_text(encoding="utf-8")
    if path.name == "case_governance_record.schema.json":
        text = re.sub(r"safe_harbor", "", text)  # an enum value copied from the spec schema, not text this package writes
    assert FORBIDDEN.findall(text) == []


def test_golden_and_fixture_text_stays_inside_the_line():
    for name in ("policy_default.expected.md", "data_flow_summary.expected.md"):
        assert not FORBIDDEN.search((FIXTURES / name).read_text(encoding="utf-8"))


@pytest.mark.parametrize("path", FILES, ids=lambda p: str(p.relative_to(PACKAGE)))
def test_no_email_absolute_path_or_secret_shape_in_any_file(path):
    text = path.read_text(encoding="utf-8")
    assert EMAIL.findall(text) == []
    assert ABSOLUTE.findall(text) == []
    assert [shape.pattern for shape in SECRET_SHAPES if shape.search(text)] == []


def test_every_text_example_starts_with_the_synthetic_line_and_every_json_example_carries_the_notice():
    texts = [p for p in [*EXAMPLES.glob("*"), *FIXTURES.glob("*")] if p.is_file() and p.suffix in {".txt", ".md", ".csv"}]
    assert texts and all(p.read_text(encoding="utf-8").splitlines()[0] == SYNTHETIC_NOTICE for p in texts)
    sql = [p for p in FIXTURES.glob("*.sql")]
    assert sql and all(SYNTHETIC_NOTICE in p.read_text(encoding="utf-8").splitlines()[0] for p in sql)
    for path in [*EXAMPLES.glob("*.json"), FIXTURES / "redteam_cases.synthetic.json"]:
        assert json.loads(path.read_text(encoding="utf-8"))["synthetic_notice"] == SYNTHETIC_NOTICE


def test_copied_governance_records_keep_their_example_marker_and_use_synthetic_ids():
    for path in (FIXTURES / "sf1_cgr").glob("*.json"):
        data = json.loads(path.read_text(encoding="utf-8"))
        assert data["example_marker"] == "SYNTHETIC_EXAMPLE_NOT_REAL_DATA" and "synth" in data["case_id"]
