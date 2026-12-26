"""FIX12B pins of the user documents (2026-12-26).

1. VER33H-001: the pedigree row of PREVIEW_PAGES.md counts the check and refusal codes of web/js/pedigree.js. The generator (doc02_tables.py) counts the keys of
   its four named tables wherever a key stands on its line; this file counts the codes of the page script by a second method that names no table (every
   E_, W_ or I_ name outside a comment), so a code that the guide does not count turns a test red. Negative controls use scratch copies of the script text.
"""

from __future__ import annotations

import importlib.util
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent


def _load(name: str, filename: str):
    spec = importlib.util.spec_from_file_location(name, HERE / filename)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


T = _load("doc02_tables_for_fix12b", "doc02_tables.py")


def repo(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


def second_method_codes(js: str) -> set[str]:
    """Every E_, W_ or I_ name that the script writes outside a comment, wherever it stands (key, quoted code, reference). No table is named."""
    no_block = re.sub(r"/\*.*?\*/", "", js, flags=re.S)
    code = "\n".join(ln for ln in no_block.split("\n") if not ln.lstrip().startswith("//"))
    return set(re.findall(r"\b([EWI]_[A-Z0-9_]+)\b", code))


def guide_count() -> int:
    row = next(ln for ln in repo("docs/user/PREVIEW_PAGES.md").split("\n") if ln.startswith("| Pedigree form editor"))
    return int(re.search(r"(\d+) check and refusal codes", row).group(1))


def generator_count(js: str) -> int:
    return int(re.match(r"(\d+) check and refusal codes", T.codes_text({"file": "pedigree.html", "js": js})).group(1))


def test_the_guide_the_generator_and_a_second_count_of_the_pedigree_codes_agree():
    js = repo("web/js/pedigree.js")
    second = second_method_codes(js)
    assert guide_count() == generator_count(js) == len(second), (guide_count(), generator_count(js), len(second), sorted(second))


def test_the_four_named_tables_hold_every_code_that_the_page_script_writes():
    js = repo("web/js/pedigree.js")
    tables = set().union(*(T.table_codes(js, t) for t in T.CODE_TABLES))
    assert tables == second_method_codes(js), sorted(tables ^ second_method_codes(js))


def test_the_checks_fail_for_a_code_that_the_guide_does_not_count_and_the_old_pattern_missed_a_key_after_the_opening_brace():
    js = repo("web/js/pedigree.js")
    n = guide_count()
    # one more key inside a named table: the second count and the generator both reach 26, the guide says 25
    more = js.replace("  const CHECK_TABLE = {\n", '  const CHECK_TABLE = {\n    W_PED_SCRATCH: ["warning", "scratch", ""],\n', 1)
    assert more != js and len(second_method_codes(more)) == generator_count(more) == n + 1
    # one more key in a table that no one named: only the second count and the table check see it
    other = js + '\nconst EXTRA_CODES = { I_PED_SCRATCH: "scratch" };\n'
    assert len(second_method_codes(other)) == n + 1 and generator_count(other) == n
    assert set().union(*(T.table_codes(other, t) for t in T.CODE_TABLES)) != second_method_codes(other)
    # a key that stands after the opening brace (the shape of the line that opens PAGE_CODES): the old line-start pattern missed it, the table reader takes it
    sample = 'const PAGE_CODES = { E_PED_ONE: "x" };\nconst CHECK_TABLE = {\n  // E_PED_GONE: in a comment\n  W_PED_TWO: ["warning", "a: b", ""],\n};\n'
    assert set(re.findall(r"^\s+([EWI]_[A-Z_]+):", sample, re.M)) == {"W_PED_TWO"}
    assert T.table_codes(sample, "PAGE_CODES") == {"E_PED_ONE"} and T.table_codes(sample, "CHECK_TABLE") == {"W_PED_TWO"}
    assert second_method_codes(sample) == {"E_PED_ONE", "W_PED_TWO"}
