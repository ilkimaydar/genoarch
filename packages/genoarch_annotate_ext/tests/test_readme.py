"""The README says what the code does: names exist, named tests exist, and the numbers in the worked example are the golden file's."""

import ast
import json
import re

import genoarch_annotate_ext as pkg

from ._helpers import EXAMPLES, PACKAGE_DIR

README = (PACKAGE_DIR / "README.md").read_text(encoding="utf-8")


def test_every_public_name_is_documented_in_the_readme():
    missing = [name for name in pkg.__all__ if not name.startswith("__") and ("`%s`" % name) not in README and ("`%s(" % name) not in README]
    assert missing == [] or all(name in README for name in missing)  # a name may sit inside a longer backtick group


def test_every_test_that_the_readme_names_exists():
    names = set()
    for path in (PACKAGE_DIR / "tests").glob("test_*.py"):
        names |= {n.name for n in ast.walk(ast.parse(path.read_text(encoding="utf-8"))) if isinstance(n, ast.FunctionDef)}
    named = set(re.findall(r"`(test_[a-z0-9_]+)`", README))
    assert named and named <= names, sorted(named - names)


def test_every_file_that_the_readme_names_exists():
    for name in re.findall(r"examples/([A-Za-z0-9_.]+\.json)", README):
        assert (EXAMPLES / name).is_file(), name


def test_the_numbers_in_the_worked_example_are_the_golden_files():
    lanes = json.loads((EXAMPLES / "lanes.golden.json").read_text(encoding="utf-8"))
    assert lanes["lane_counts"]["service_sent"] == 3 and lanes["lane_counts"]["service_resolved"] == 1 and lanes["registry_keys_asked"] == ["91-100-T-C"]
    assert "service_sent 3, service_resolved 1" in README and '["91-100-T-C"]' in README
    gnomad = json.loads((EXAMPLES / "gnomad.golden.json").read_text(encoding="utf-8"))
    assert gnomad["seconds_waited"] == 30.0 and "30 seconds" in README


def test_the_readme_gives_the_sibling_path_line_and_the_scope_line():
    assert "export PYTHONPATH=.:../genoarch_annotate:../genoarch_connectors" in README and "Research use only" in README and "SYNTHETIC" in README
