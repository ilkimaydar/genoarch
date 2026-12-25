"""Scope guard and identifier hygiene: research use only, no real coordinates, no personal identifier, no secret-looking value in any file of the package."""

import json
import re
from pathlib import Path

from genoarch_structure import NOTICE, lint_message
from genoarch_structure.gate import STOP_REASON, make_gate
from genoarch_structure.harness import EXAMPLES_DIR

from ._helpers import query

PACKAGE_DIR = Path(__file__).resolve().parent.parent
TEXT_SUFFIXES = {".py", ".md", ".json", ".tsv", ".txt", ".toml"}


def package_text_files() -> list[Path]:
    return sorted(p for p in PACKAGE_DIR.rglob("*") if p.is_file() and p.suffix in TEXT_SUFFIXES and "__pycache__" not in p.parts)


# Patterns are assembled from pieces so that this file does not itself contain a secret-looking literal.
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+" + "@" + r"[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")
URL_CREDENTIALS = re.compile(r"[a-z]+://[^/\s:@]+:[^/\s@]+" + "@")
TOKEN_PREFIXES = ["hf" + "_", "gh" + "p_", "gh" + "s_", "sk" + "-", "AK" + "IA", "xox" + "b-", "ya29" + "."]
TOKEN_SHAPES = [re.compile(re.escape(prefix) + r"[A-Za-z0-9_\-]{20,}") for prefix in TOKEN_PREFIXES]
PRIVATE_KEY = "-----BEGIN " + "[A-Z ]*PRIVATE KEY-----"
HEX64 = re.compile(r"\b[0-9a-f]{64}\b")
PDB_RECORD = re.compile(r"^(ATOM  |HETATM)", re.MULTILINE)


def test_no_file_holds_an_email_address_or_credentialed_url():
    for path in package_text_files():
        text = path.read_text(encoding="utf-8")
        assert not EMAIL.search(text), (path.name, EMAIL.search(text).group(0))
        assert not URL_CREDENTIALS.search(text), path.name


def test_no_file_holds_a_token_shaped_value_or_a_private_key():
    for path in package_text_files():
        text = path.read_text(encoding="utf-8")
        for shape in TOKEN_SHAPES:
            assert not shape.search(text), (path.name, shape.pattern)
        assert not re.search(PRIVATE_KEY, text), path.name


def test_a_sixty_four_digit_hex_value_appears_only_on_a_line_that_names_a_digest():
    for path in package_text_files():
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if HEX64.search(line):
                assert re.search(r"sha256|digest|hash", line), (path.name, number)


def test_no_file_holds_real_coordinates_in_a_structure_file_format():
    for path in package_text_files():
        assert not PDB_RECORD.search(path.read_text(encoding="utf-8")), path.name
    assert not [p for p in PACKAGE_DIR.rglob("*") if p.suffix.lower() in {".pdb", ".cif", ".mmcif", ".ent"}]


def test_every_golden_stop_message_names_the_notice_and_passes_the_stand_in_lint():
    stops = 0
    for path in sorted((EXAMPLES_DIR / "golden").glob("*.golden.json")):
        gate = json.loads(path.read_text(encoding="utf-8"))["output"]["gate"]
        if gate["answered"]:
            assert gate["message"] is None
            continue
        stops += 1
        assert lint_message(gate["message"]) == [] and gate["message"].endswith(NOTICE)
    assert stops == 4


def test_every_structure_stop_code_gives_a_message_that_passes_the_lint():
    for code in STOP_REASON:
        gate = make_gate(
            code,
            subject="SYNG1 p.Ala75Trp",
            query=[query(75)],
            accession="P0SYN1",
            structure="the supplied candidates",
            p=None,
            p_lower=None,
            alpha=0.1,
            window=(None, None),
        )
        assert gate.answered is False and lint_message(gate.message) == [], code


def test_the_lint_stand_in_flags_clinical_and_design_wording_and_a_missing_notice():
    assert lint_message("This variant is pathogenic.") != []
    assert lint_message("Design a ligand for this pocket. " + NOTICE) != []
    assert lint_message("A plain sentence without the notice.") == ["message does not end with the research-use notice"]
    assert lint_message("A plain sentence. " + NOTICE) == []


def test_the_structure_message_never_claims_the_absence_of_a_site():
    gate = make_gate(
        "low_structural_confidence", subject="SYNG1", query=[query(75)], accession="P0SYN1", structure="x", p=0.1, p_lower=0.0, alpha=0.1, window=(70, 80)
    )
    assert "This does not mean the region has no binding site." in gate.message


def test_the_project_file_names_the_package_its_version_and_its_dependencies_and_no_author_or_address():
    text = (PACKAGE_DIR / "pyproject.toml").read_text(encoding="utf-8")
    assert 'name = "genoarch-structure"' in text and 'version = "0.1.0"' in text and "dependencies = [" in text
    for forbidden in ("authors", "maintainers", "[project.urls]", "[project.scripts]", "homepage", "Homepage"):
        assert forbidden not in text


def test_the_readme_opens_with_the_research_use_notice():
    lines = (PACKAGE_DIR / "README.md").read_text(encoding="utf-8").splitlines()
    assert lines[0] == "# genoarch_structure" and "Research use only; not clinical advice." in lines[2]
