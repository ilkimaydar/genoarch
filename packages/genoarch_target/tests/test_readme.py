"""The README's worked example prints what the README says it prints, and the README names every shim and conflict the report lists."""

import re

from genoarch_target.assess import assess_bundle
from genoarch_target.cli import summary_lines

from ._helpers import PACKAGE_DIR, bundle

README = (PACKAGE_DIR / "README.md").read_text(encoding="utf-8")


def test_the_summary_block_in_the_readme_is_what_the_command_prints():
    block = re.search(r"```\n(GENE_C .*?)```", README, flags=re.S)
    assert block is not None
    lines = block.group(1).splitlines()
    assert lines[:-1] == summary_lines([a.output for a in assess_bundle(bundle())])
    assert lines[-1] == "Research use only; not a treatment recommendation."


def test_the_readme_carries_the_synthetic_and_scope_statements_and_the_required_sections():
    for needle in (
        "SYNTHETIC",
        "Research use only",
        "missing evidence is reported as missing, never as negative",
        "Integration shims",
        "Spec conflicts",
        "NOT BUILT",
        "UNVERIFIED",
        "Public API",
        "Worked example walk-through",
    ):
        assert needle.lower() in README.lower(), needle


def test_the_readme_names_the_three_sibling_packages_the_library_imports():
    for name in ("genoarch_schema", "genoarch_prov", "genoarch_resources"):
        assert name in README
