"""VER22-025: no committed file of the package holds an absolute workspace path, the test files that scan for such paths included.

The older scan in test_scope_hygiene.py skips its own file because that file once spelled the paths out in a pattern. This scan skips nothing:
its own pattern is built from fragments, and so must every other pattern in the tree be.
"""

import re

from .helpers import PACKAGE

_FRAGMENTS = (("/ho", "me/cl", "aude"), ("/ro", "ot/"), ("/t", "mp/"), ("/m", "nt/"), ("/ses", "sions/"))
WORKSPACE = re.compile("|".join(re.escape("".join(parts)) for parts in _FRAGMENTS))
SUFFIXES = {".py", ".md", ".toml", ".json", ".txt", ".tsv"}


def test_no_file_of_the_package_spells_out_an_absolute_workspace_path():
    checked = 0
    hits = []
    for path in sorted(PACKAGE.rglob("*")):
        if not path.is_file() or path.suffix not in SUFFIXES or "__pycache__" in path.parts:
            continue
        checked += 1
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if WORKSPACE.search(line):
                hits.append(f"{path.relative_to(PACKAGE)}:{number}")
    assert checked > 40, checked  # the walk reached the sources, tests, fixtures, examples and the README
    assert not hits, hits


def test_the_scan_pattern_matches_the_paths_it_is_built_for():
    for sample in ("".join(parts) + "x" for parts in _FRAGMENTS):
        assert WORKSPACE.search(sample), sample
    assert not WORKSPACE.search("a relative path such as packages/genoarch_compounds_ext/tests")
