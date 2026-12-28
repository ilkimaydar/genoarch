"""FIX12B pins of the user documents (2026-12-26).

1. VER33H-001: the pedigree row of PREVIEW_PAGES.md counts the check and refusal codes of web/js/pedigree.js. The generator (doc02_tables.py) counts the keys of
   its four named tables wherever a key stands on its line; this file counts the codes of the page script by a second method that names no table (every
   E_, W_ or I_ name outside a comment), so a code that the guide does not count turns a test red. Negative controls use scratch copies of the script text.
2. FIX12A-T01 and FIX12A-T02 (VER33A-001, VER33A-002): the patch notes of IMP83, IMP61 and IMP86 say what is applied and name the commits; the stale sentences are gone.
3. FIX12A-T06 (VER33C-006): the three sentences that name hide_input_in_errors in words say that it hides the printed error (str, repr) and that errors() and json() keep the typed value.
"""
# ruff: noqa: E501  (the quoted sentences of the notes and the long docstring lines read better on one line, as in the other files of this folder)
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


def cut_trailing_line_comment(line: str) -> str:
    """The line without a // comment that starts outside a string (a // inside a quoted text, such as a URL, stays; the quote state is kept per line)."""
    quote, i = "", 0
    while i < len(line):
        ch = line[i]
        if quote:
            i += 1 if ch == "\\" else 0
            quote = "" if ch == quote else quote
        elif ch in "\"'`":
            quote = ch
        elif line.startswith("//", i):
            return line[:i]
        i += 1
    return line


def second_method_codes(js: str) -> set[str]:
    """Every E_, W_ or I_ name that the script writes outside a comment, wherever it stands (key, quoted code, reference). No table is named.
    A comment is a /* ... */ block, a whole line that starts with //, or the tail of a line after a // outside a string (VER34C-004)."""
    no_block = re.sub(r"/\*.*?\*/", "", js, flags=re.S)
    code = "\n".join(cut_trailing_line_comment(ln) for ln in no_block.split("\n"))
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



def test_the_table_reader_skips_block_comments_and_a_brace_inside_one():
    """VER34C-006: a code named inside a /* */ comment is not counted, and a brace inside such a comment does not keep the depth above zero (the keys of the next table leaked in)."""
    sample = (
        'const CHECK_TABLE = {\n  /* E_BLOCK { */\n  W_ONE: ["warning", "a", ""],\n  // E_LINE: in a line comment\n};\n'
        'const PED_CODES = { E_C: "x" };\n'
    )
    assert T.table_codes(sample, "CHECK_TABLE") == {"W_ONE"}
    assert T.table_codes(sample, "PED_CODES") == {"E_C"}
    assert T.table_codes('const PAGE_CODES = { E_A: "x", /* unterminated E_B: "y" };', "PAGE_CODES") == {"E_A"}


def test_the_second_count_ignores_a_trailing_comment_and_keeps_a_code_inside_a_string():
    """VER34C-004: a comment after a key that names a code is not a code of the page (the pin read red with a wrong count); a // inside a quoted text is not a comment."""
    sample = 'W_PED_ONE: ["warning", "see https://example.invalid/x"], // see E_PED_COMMENTED\nE_PED_TWO: "E_PED_THREE//kept", /* E_PED_BLOCK */\n// E_PED_WHOLE\n'
    assert second_method_codes(sample) == {"W_PED_ONE", "E_PED_TWO", "E_PED_THREE"}
    assert cut_trailing_line_comment('a: "x//y", // z') == 'a: "x//y", '


NOTES = {
    "docs/impl/IMP83/PATCH_NOTES.md": {
        "gone": ["Nothing in this file is applied:", "(proposal, other package)", "(optional, inside genoarch_variants)"],
        "present": ["When this file was written nothing in it was applied", "rows U564, U565 and U566 of INT12A_applied.tsv", "c4bd16c01ec7, 8f11265d9a8c and 606caca43c1b",
                    "sections 4 and 5 were not re-checked at this tip (UNVERIFIED)",
                    "applied by INT12A, row U564, commit c4bd16c01ec7", "applied by INT12A, row U565, commit 8f11265d9a8c", "applied by INT12A, row U566, commit 606caca43c1b"],
    },
    "docs/impl/IMP61/PATCH_NOTES.md": {
        "gone": ["item 1 of section 2 was applied in round 17, see there)", "SYNTHETIC replay only).\n- `docs/ARCHITECTURE.md`", "by import.\n- Message register"],
        "present": ["the first two bullets of section 3 are done at this tip", "Done at this tip: the row stands in `README.md` (INT12B U327-README, commit 18709cf2bf7b).",
                    "Done at this tip: the row stands in `docs/ARCHITECTURE.md` (INT12B U327-ARCH, commit 606256b96468)."],
    },
    "docs/impl/IMP86/PATCH_NOTES.md": {
        "gone": ["Nothing below is applied;", "(not pool rows, not applied)"],
        "present": ["Nothing below was applied when this was written", "FIX09A, commit 445a6691b251", "(not pool rows; not applied when written, the first follow-up was applied in round 17)"],
    },
}


def test_the_patch_notes_of_imp83_imp61_and_imp86_no_longer_carry_the_stale_sentences_and_carry_the_new_ones():
    for path, words in NOTES.items():
        text = repo(path)
        assert [w for w in words["gone"] if w in text] == [], path
        assert [w for w in words["present"] if w not in text] == [], path
    # the history clause stays in each note
    assert "Proposals only." in repo("docs/impl/IMP86/PATCH_NOTES.md") and "none applied when written" in repo("docs/impl/IMP61/PATCH_NOTES.md")


HIDE_SITES = {
    "packages/genoarch_compounds/genoarch_compounds/models.py": "# hide_input_in_errors: the printed error (str, repr) names the field and the rule and never repeats the failing value; # errors() and json() keep it",
    "packages/genoarch_compounds_ext/genoarch_compounds_ext/contract.py": "# hide_input_in_errors: the printed error (str, repr) names the field and the rule and never repeats the failing value; # errors() and json() keep it",
    "packages/genoarch_landscape/genoarch_landscape/models.py": "`errors()` and `json()` keep the typed value (VER33C-006), so a caller that serialises either must drop it",
}
OLD_HIDE = ("# hide_input_in_errors: an error names the field and the rule and never repeats the failing value", "# hide_input_in_errors: a validation error names the field and the rule and never repeats the failing value",
            "A validation error names the path and the kind of failure")


def test_the_sentences_that_name_the_flag_say_that_it_hides_the_printed_error_only():
    for path, new in HIDE_SITES.items():
        text = " ".join(repo(path).split())
        assert new in text, path
        assert [old for old in OLD_HIDE if old in text] == [], path
