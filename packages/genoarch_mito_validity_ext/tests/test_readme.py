"""The README: its API table equals `__all__`, its example runs, and it names every task."""

import re

import genoarch_mito_validity_ext as ext

from ._helpers import PACKAGE

README = (PACKAGE / "README.md").read_text(encoding="utf-8")


def test_the_api_table_equals_all():
    block = README.split("<!-- api:start -->")[1].split("<!-- api:end -->")[0]
    names = re.findall(r"^\| `([A-Za-z0-9_]+)` \|", block, flags=re.M)
    assert names == sorted(ext.__all__) and len(names) == len(set(names))


def test_every_exported_name_exists():
    assert all(hasattr(ext, name) for name in ext.__all__)


def test_the_readme_example_runs():
    block = re.search(r"```python\n(.*?)```", README, flags=re.S).group(1)
    namespace = {}
    exec(compile(block, "README.md", "exec"), namespace)  # noqa: S102 - the README example is the code under test
    assert "ext" in namespace


def test_the_readme_names_every_task_and_decision():
    for task in ("SB3-04", "SB3-05", "SB3-06", "SB3-08", "SB3-10", "SB3-11", "SB3-12", "SB3-14"):
        assert task in README
    for number in range(1, 10):
        assert f"SB3-D{number}" in README
    assert "DEFAULT_ASSUMED" in README and "integration shim" in README.lower() and "UNVERIFIED" in README


def test_the_readme_opens_with_the_synthetic_notice_and_the_scope_line():
    head = README.split("\n\n")[1]
    assert head.startswith("SYNTHETIC, not a real person")
    assert "Research use only" in README
