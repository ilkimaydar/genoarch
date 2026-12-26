"""FIX09B: statements of docs/ARCHITECTURE.md and README.md checked against the tree by script.

Each test ties a clause of a package row to what the package source shows (an ast scan, no import of the package). No network, no clock, no planning folder.
"""
from __future__ import annotations

import ast
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PACKAGES = ROOT / "packages"
ARCHITECTURE = (ROOT / "docs" / "ARCHITECTURE.md").read_text(encoding="utf-8")
ROW = re.compile(r"^\| `packages/(genoarch_[a-z0-9_]+)/` \|(.*)\|$", re.M)


def imported_top_level_modules(package: str) -> set[str]:
    """The top-level module names that the source of a package imports (an ast scan of packages/<package>/<package>/**/*.py; tests and examples are
    not read)."""
    found: set[str] = set()
    for path in sorted((PACKAGES / package / package).rglob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                found.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                found.add(node.module.split(".")[0])
    return found


def third_party_imports(package: str) -> set[str]:
    names = imported_top_level_modules(package)
    return {name for name in names if name not in sys.stdlib_module_names and not name.startswith("genoarch_") and name != package}


def claimed_third_party(row: str):
    """The set of third-party modules that a row claims, or None when the row has no such clause. Four clause forms are read: 'X is the only third-party
    import', 'third-party imports are X, Y and Z', 'standard library only (IMPnn)' and 'X only (IMPnn)' (VER31B-001: the last two were not read, so a row that
    said 'pydantic only' beside six imports of pydantic_core was never compared)."""
    only = re.search(r"(\w+) is the only third-party import", row)
    if only:
        return {only.group(1)}
    listed = re.search(r"third-party imports are ((?:\w+, )*\w+(?: and \w+)?)", row)
    if listed:
        return set(re.split(r", | and ", listed.group(1)))
    short = re.search(r"; (standard library|\w+) only \([A-Z]+\d+\)", row)
    if short:
        return set() if short.group(1) == "standard library" else {short.group(1)}
    return None


MULTI_ROW = re.compile(r"^\| ((?:`packages/genoarch_[a-z0-9_]+/`(?:, )?)+) \|(.*)\|$", re.M)


def architecture_rows():
    """(package, row text) for each package named in the first cell of a row, so that the row of genoarch_dag and genoarch_prov is read for both."""
    return [(package, text) for cell, text in MULTI_ROW.findall(ARCHITECTURE) for package in re.findall(r"packages/(genoarch_[a-z0-9_]+)/", cell)]


# FIX12A (VER33A-004): the rows whose clause the pin reads (twelve). The floor is the length of this table, so a clause that is deleted from one row, or a
# row that the reader no longer sees, turns the pin red (the earlier floor of six let a deletion of three clauses at once pass). A new row with a clause
# is added here.
CLAUSE_ROWS = (
    "genoarch_schema", "genoarch_dag", "genoarch_prov", "genoarch_dossier", "genoarch_evidence", "genoarch_dossier_core_ext",
    "genoarch_gov", "genoarch_interop", "genoarch_omics", "genoarch_privacy", "genoarch_qa", "genoarch_variants_ext",
)


def test_every_third_party_clause_of_an_architecture_row_equals_an_ast_scan_of_the_package():
    checked = []
    for package, row in architecture_rows():
        names = claimed_third_party(row)
        if names is not None:
            checked.append(package)
            assert names == third_party_imports(package), f"{package}: the row says {sorted(names)}, the source imports {sorted(third_party_imports(package))}"
    assert len(checked) >= len(CLAUSE_ROWS), (len(checked), len(CLAUSE_ROWS), checked)
    assert not set(CLAUSE_ROWS) - set(checked), f"no clause is read for {sorted(set(CLAUSE_ROWS) - set(checked))}"


def readme_of(package: str) -> str:
    return (PACKAGES / package / "README.md").read_text(encoding="utf-8")


def test_the_tests_section_of_the_omics_readme_types_no_timing_and_keeps_the_count_and_run_date():
    """VER29C-003: the typed range of seconds had no retained printed source; the count and the run date stay. The pin lives here and not in the package, so
    that the package keeps the count that its README states."""
    section = readme_of("genoarch_omics").split("\n## Tests", 1)[1].split("\n## ", 1)[0]
    # FIX10A (VER31B-002, m09): secs and mins were not read
    assert re.findall(r"\b\d+(?:\.\d+)?\s*(?:ms|s|sec|secs|second|seconds|min|mins|minute|minutes)\b", section) == []
    assert re.search(r"\b\d{3} tests pass on Python 3\.12 and on 3\.13 in the run of 2026-12-25\b", section)
    assert "the count is that of the runs, not a promise for later changes" in " ".join(section.split())


def evidence_sources() -> str:
    return "\n".join(path.read_text(encoding="utf-8") for path in sorted((PACKAGES / "genoarch_evidence" / "genoarch_evidence").glob("*.py")))


def test_the_evidence_readme_says_it_ships_calibration_code_and_no_calibration_set_and_whose_table_it_walks_through():
    """VER29C-005: the opening paragraph said the package calibrates nothing itself, and the walk-through called the BG25 bands the calibrated table, although
    calibration.py holds fit_table and CalibrationTable. The wording is the one of the root README row."""
    text = readme_of("genoarch_evidence")
    flat = " ".join(text.split())
    source = evidence_sources()
    assert "def fit_table(" in source and "class CalibrationTable" in source  # the code that the sentence says is shipped
    assert "calibrates nothing itself" not in flat
    opening = " ".join(text.split("\n\n", 2)[1].split())
    assert "the package ships calibration code and no calibration set, so it issues no firm tier" in opening
    assert "+2 band of the calibrated table" not in flat
    assert "falls in the +2 band of the BG25 table" in flat


def test_the_evidence_readme_says_that_mechanism_set_is_accepted_and_not_read_and_what_it_waits_for():
    """VER29B-005: GeneContext accepts mechanism_set (U571) and the engine never reads it, where SB4 line 175 says S04 section 4.3 reads it.
    FIX10A (VER32D-002): line 175 is row 3 of the table under the heading 'Conflicts with neighbouring specifications' of SB4, not a line of its
    section 2 (Contract); the row names the table."""
    for module in ("criteria.py", "engine.py"):
        assert "mechanism_set" not in (PACKAGES / "genoarch_evidence" / "genoarch_evidence" / module).read_text(encoding="utf-8"), module
    label = "| SB4, Conflicts with neighbouring specifications, row 3"
    row = next(line for line in readme_of("genoarch_evidence").splitlines() if line.startswith(label) and "mechanism_set" in line)
    assert "S04 section 4.3 reads `mechanism_set`" in row and "does not read it" in row and "OWN05-287" in row and "UNVERIFIED" in row


README_ROW = re.compile(r"^\| `packages/(genoarch_[a-z0-9_]+)` \|(.*)\|$", re.M)
README_TEXT = (ROOT / "README.md").read_text(encoding="utf-8")


def genoarch_imports(package: str) -> set[str]:
    return {name for name in imported_top_level_modules(package) if name.startswith("genoarch_") and name != package}


def named_imports(row: str):
    clause = re.search(r"imports ((?:`genoarch_\w+`(?:, | and )?)+)", row)
    return set(re.findall(r"genoarch_\w+", clause.group(1))) if clause else None


# Packages that gained a row of docs/ARCHITECTURE.md (the table says it names a first set only) and of the README.md package list in FIX09B.
ARCHITECTURE_ROWS_ADDED = ("genoarch_dossier_core_ext", "genoarch_variants_ext")
README_ROWS_ADDED = ("genoarch_dossier_core_ext", "genoarch_landscape", "genoarch_landscape_ext")


def test_a_package_row_added_by_fix09b_exists_and_its_import_clause_equals_an_ast_scan():
    """VER29C-004: the IMP71 proposals (an ARCHITECTURE row and a README line for genoarch_dossier_core_ext) were hidden by the digest class INFO."""
    architecture = dict(ROW.findall(ARCHITECTURE))
    for package in ARCHITECTURE_ROWS_ADDED:
        assert package in architecture, f"docs/ARCHITECTURE.md has no row for {package}"
        assert named_imports(architecture[package]) == genoarch_imports(package), package
        assert claimed_third_party(architecture[package]) == third_party_imports(package), package
    readme = dict(README_ROW.findall(README_TEXT))
    for package in README_ROWS_ADDED:
        assert package in readme, f"README.md has no row for {package}"
        # FIX10A (VER31B-002, m24): a README row without its import clause was accepted (None)
        assert named_imports(readme[package]) == genoarch_imports(package), f"the README row of {package} needs its import clause"


NETWORK_MODULES = {"socket", "ssl", "http", "urllib", "ftplib", "smtplib", "xmlrpc", "requests", "httpx", "aiohttp"}


def network_imports(package: str):
    """(file name, module, stands inside a function) for each import of a network-related module in the source of a package (an ast scan)."""
    found = []

    def visit(node, inside, name):
        for child in ast.iter_child_nodes(node):
            if isinstance(child, ast.Import):
                found.extend((name, alias.name.split(".")[0], inside) for alias in child.names if alias.name.split(".")[0] in NETWORK_MODULES)
            elif isinstance(child, ast.ImportFrom) and child.level == 0 and child.module and child.module.split(".")[0] in NETWORK_MODULES:
                found.append((name, child.module.split(".")[0], inside))
            visit(child, inside or isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)), name)

    for path in sorted((PACKAGES / package / package).rglob("*.py")):
        visit(ast.parse(path.read_text(encoding="utf-8")), False, path.name)
    return found


def test_the_variants_ext_row_names_its_one_network_related_import_and_where_it_stands():
    """FIX10A (VER31B-002, m22): the row said where the one network-related import is and what it does; a false sentence in its place kept every test green.
    The ast fact is that the package has one such import, of socket, in companion.py, inside a function (so that importing the package loads no
    network module)."""
    assert network_imports("genoarch_variants_ext") == [("companion.py", "socket", True)]
    row = dict(ROW.findall(ARCHITECTURE))["genoarch_variants_ext"]
    assert "its one import of a network-related module (`socket`, inside a function in `companion.py`) only lists interface names" in row


def test_the_variants_ext_readme_names_the_public_gene_state_that_exon_pin_imports():
    """VER29B-003 (1): after U566 exon_pin imports gene_state; the README still named the private name and said a public name would be cleaner."""
    tree = ast.parse((PACKAGES / "genoarch_variants_ext" / "genoarch_variants_ext" / "exon_pin.py").read_text(encoding="utf-8"))
    imports = [node for node in ast.walk(tree) if isinstance(node, ast.ImportFrom) and node.module == "genoarch_variants.coverage"]
    imported = {alias.name for node in imports for alias in node.names}
    assert "gene_state" in imported and "_gene_state" not in imported
    flat = " ".join(readme_of("genoarch_variants_ext").split())
    assert "`genoarch_variants.coverage.gene_state`" in flat
    assert "coverage._gene_state`" not in flat and "a public name in `genoarch_variants` would be cleaner" not in flat
    assert "the old private name `_gene_state` stays as an alias for one release" in flat


def test_the_evidence_readme_lists_every_4e_field_of_gene_context_as_an_extension_field():
    """VER29B-003 (2): the README called pvs1_allowed and pp3_cap the extension fields of sub-step 4e; U571 added mechanism_set as a third."""
    tree = ast.parse((PACKAGES / "genoarch_evidence" / "genoarch_evidence" / "models.py").read_text(encoding="utf-8"))
    context = next(node for node in ast.walk(tree) if isinstance(node, ast.ClassDef) and node.name == "GeneContext")
    fields = {item.target.id for item in context.body if isinstance(item, ast.AnnAssign) and isinstance(item.target, ast.Name)}
    four_e = {"mechanism_set", "pvs1_allowed", "pp3_cap"}
    assert four_e <= fields
    text = readme_of("genoarch_evidence")
    row = next(line for line in text.splitlines() if line.startswith("| `GeneContext`, `Params`, `S04Input`"))
    assert all(f"`{name}`" in row for name in four_e), row
    bullet = " ".join(text.split("## Extension points", 1)[1].split("\n* Score sources", 1)[0].split())
    assert "`GeneContext.mechanism_set` is accepted and not read" in bullet
    assert all(f"`GeneContext.{name}`" in bullet for name in ("pvs1_allowed", "pp3_cap"))


def test_the_mito_validity_ext_readme_snippet_runs_as_written_from_the_repository_root_and_prints_three_lines():
    """VER29A-002 (the IMP63 half of VER21-021): the snippet imported the package with no path setup and failed on the first sibling import. The README now
    shows the PYTHONPATH line; the test runs the snippet in a child process with that path only (the conftest path setup of the package does not help it)."""
    import os
    import subprocess
    import tempfile

    text = readme_of("genoarch_mito_validity_ext")
    found = re.search(r"^ {4}PYTHONPATH=(\S+) \\\n {8}python3 snippet\.py$", text, re.M)
    assert found is not None, "the README shows the PYTHONPATH line before the snippet"
    path_value = found.group(1)
    paragraph = " ".join(text[: found.start()].rstrip().split("\n\n")[-1].split())  # FIX10A (VER31B-002, m29): the two lines above the path line were not read
    assert "needs the sibling packages on the path" in paragraph, paragraph
    assert "From the repository root, save it as `snippet.py` and run it with:" in paragraph, paragraph
    assert all((ROOT / entry).is_dir() for entry in path_value.split(":")), path_value
    code = re.search(r"```python\n(.*?)```", text, re.S).group(1)
    with tempfile.TemporaryDirectory() as scratch:
        (Path(scratch) / "snippet.py").write_text(code, encoding="utf-8")
        env = {"PATH": os.environ.get("PATH", ""), "PYTHONPATH": path_value}  # relative entries, read from the repository root as the README says
        done = subprocess.run([sys.executable, "-B", str(Path(scratch) / "snippet.py")], cwd=ROOT, env=env, capture_output=True, timeout=120)
    assert done.returncode == 0 and done.stderr == b"", done.stderr
    lines = done.stdout.decode("utf-8").splitlines()
    assert lines[0].startswith("('HOLD', 'state CONFLICT") and "'NC_012920.1:m.3243A>G'" in lines[1] and lines[2] == "none", lines


def test_the_refdata_runtime_ext_readme_lists_every_placeholder_word_of_texts_py_as_a_pick_that_is_unverified():
    """VER29A-007: the placeholder words of a failed shape are in no specification and no row of OWN05 to OWN10 (searched 2026-12-26); the README lists them."""
    tree = ast.parse((PACKAGES / "genoarch_refdata_runtime_ext" / "genoarch_refdata_runtime_ext" / "texts.py").read_text(encoding="utf-8"))
    words = sorted(
        node.value.value
        for node in tree.body
        if isinstance(node, ast.Assign)
        and isinstance(node.value, ast.Constant)
        and isinstance(node.value.value, str)
        and re.fullmatch(r"\(not an? [a-z ]+\)", node.value.value)
    )
    assert words == ["(not a date)", "(not a digest)", "(not a release id)", "(not a resource id)"]
    text = readme_of("genoarch_refdata_runtime_ext")
    section = " ".join(text.split("\n## UNVERIFIED", 1)[1].split("\n## ", 1)[0].split())
    assert all(f"`{word}`" in section for word in words), section
    assert "picks of this package" in section
    assert "no specification names them, no row of the owner registers OWN05 to OWN10 (rows and additions) holds them (searched on 2026-12-26)" in section
    assert "no specification or register row" not in section
    # FIX10A (VER31B-002, m31): the heading above the sentence is not part of the section text, so the sentence has to carry the label itself
    assert "they are UNVERIFIED" in section, section


# --- shared sentence helper of the pick pins (VER34C-001): five identical copies; tests/docs_user/test_docs_user_fix12c.py compares them ---
ABSENCE = re.compile(
    r"\b(no|none|neither|nor|never|absent|without|lacks?|not)\b[^.]{0,80}\b(registers?|rows?)\b"
    r"|\b(registers?|rows?)\b[^.]{0,80}\b(no|none|neither|nor|never|absent|without|lacks?|not)\b",
    re.IGNORECASE,
)


def blocks_naming(text: str, words) -> list[str]:
    """The list items and paragraphs of a README that name one of the words, on one line each."""
    blocks = re.split(r"\n\s*\n|\n(?=[-*] )", text)
    return [" ".join(block.split()) for block in blocks if any(word in block for word in words)]


def other_absence_wording(text: str, words, expected: str) -> list[str]:
    """Sentences of those blocks that say, beyond the expected clause, that no register or row names something (a different false sentence)."""
    found = []
    for block in blocks_naming(text, words):
        for sentence in re.split(r"(?<=[.!?])\s+(?=[A-Z`(\[])", block):
            if ABSENCE.search(sentence.replace(expected, "")):
                found.append(sentence)
    return found
# --- end of the shared sentence helper ---


def test_no_other_sentence_about_the_four_placeholder_words_says_that_no_register_or_row_names_them():
    """VER34C-001: a README that adds a different sentence saying that no register row names the words is refused, not only the old phrase."""
    expected = "no specification names them, no row of the owner registers OWN05 to OWN10 (rows and additions) holds them (searched on 2026-12-26)"
    words = ("(not a resource id)", "(not a release id)", "(not a date)", "(not a digest)")
    assert other_absence_wording(readme_of("genoarch_refdata_runtime_ext"), words, expected) == []
