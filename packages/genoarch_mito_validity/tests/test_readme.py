"""The README is part of the contract: its commands run, its API table matches `__all__`, its walk-through matches the golden file."""

from __future__ import annotations

import json
import re

import genoarch_mito_validity as mv
from genoarch_mito_validity import FORBIDDEN_STEMS, scope_findings

from ._helpers import GOLDEN, PACKAGE_DIR

README = (PACKAGE_DIR / "README.md").read_text(encoding="utf-8")


def test_readme_opens_with_the_research_use_line():
    assert README.startswith("# genoarch-mito-validity")
    assert "Research use only. Not a clinical report and not medical advice." in README.split("\n\n")[1]


def test_readme_has_every_required_section():
    for heading in (
        "## Run it",
        "## Worked example (SYNTHETIC, not a real person)",
        "## Public API",
        "## Integration shims",
        "## Spec conflicts",
        "## UNVERIFIED",
        "## Decisions for the owner",
        "## What this does not do",
        "## Tests",
    ):
        assert heading in README, heading
    assert "SYNTHETIC, not a real person" in README and "integration shim" in README


def test_the_api_table_lists_exactly_the_public_names():
    section = README.split("## Public API", 1)[1].split("## Integration shims", 1)[0]
    listed = re.findall(r"^\| `([^`]+)` \| (?:class|function|value) \|", section, flags=re.M)
    assert sorted(listed) == sorted(mv.__all__) and len(listed) == len(set(listed))


def test_the_readme_commands_name_existing_files():
    commands = re.findall(r"^python -m (?:genoarch_mito_validity|pytest) .*$", README, flags=re.M)
    assert len(commands) == 2
    example = [c for c in commands if "synthetic_case.json" in c][0].split()[-1]
    assert (PACKAGE_DIR.parent.parent / example).is_file()
    assert (PACKAGE_DIR / "examples" / "synthetic_case.golden.json").is_file()


def test_the_walk_through_numbers_match_the_golden_file():
    golden = json.loads(GOLDEN.read_text(encoding="utf-8"))
    order = ", ".join(r["id"] for r in golden["4d"]["reading_list"])
    assert f"The reading order is {order}." in README
    assert f"Group G1 (two reports of one cohort) counts {golden['4d']['groups'][0]['count']}" in README
    by_id = {v["id"]: v for v in golden["4a"]["variants"]}
    assert "1.24 percent" in README and 700 / 56434 > 0.01 and by_id["MT-4100-T-C"]["freq"]["ac"] == 700
    genes = {g["hgnc"]: g for g in golden["4c"]["genes"]}
    assert genes["GENE_A"]["pairs"][0]["state"] == "CONFLICT" and genes["GENE_A"]["gate_hint"] == "HOLD" and genes["GENE_B"]["dosage"]["hi"] == "3"
    for gene, levels in (("GENE_X1", "true, false, false"), ("GENE_X2", "true, true, false")):
        assert gene in README and levels in README


def test_the_readme_passes_the_scope_lint_and_names_the_forbidden_stems_nowhere():
    assert scope_findings(README) == [], [stem for stem in FORBIDDEN_STEMS if stem in README.lower()]


def test_every_added_code_in_the_readme_exists_in_the_library():
    section = README.split("## Codes and fields added by this package", 1)[1].split("## Tests", 1)[0]
    source = "".join(path.read_text(encoding="utf-8") for path in (PACKAGE_DIR / "genoarch_mito_validity").glob("*.py"))
    for code in re.findall(r"`([A-Z][A-Z0-9_]{5,})`", section):
        assert code in source, code
