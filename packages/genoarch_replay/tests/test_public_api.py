"""The public API: every name in ``__all__`` resolves and is documented in the README table, and the README names nothing that does not exist."""
from __future__ import annotations

import re
from pathlib import Path

import genoarch_replay

README = (Path(__file__).resolve().parents[1] / "README.md").read_text(encoding="utf-8")


def api_section():
    start = README.index("## Public API")
    end = README.index("\n## ", start + 5)
    return README[start:end]


def test_every_exported_name_exists_once_and_is_listed_in_the_readme_api_table():
    names = genoarch_replay.__all__
    assert len(names) == len(set(names)) and all(hasattr(genoarch_replay, n) for n in names)
    section = api_section()
    missing = [n for n in names if f"`{n}`" not in section]
    assert missing == [], missing


def test_the_readme_api_table_names_only_things_that_exist():
    listed = set(re.findall(r"`([A-Za-z_][A-Za-z0-9_]*)`", api_section()))
    pool = set(genoarch_replay.__all__) | {"genoarch_replay", "synthetic", "worked_example", "decisions", "catalogue", "usage", "messages", "audit", "register"}
    unknown = sorted(n for n in listed if n not in pool and not hasattr(genoarch_replay, n))
    assert unknown == [], unknown


def test_the_version_is_the_package_version():
    pyproject = (Path(__file__).resolve().parents[1] / "pyproject.toml").read_text(encoding="utf-8")
    assert f'version = "{genoarch_replay.__version__}"' in pyproject and genoarch_replay.__version__ == "0.1.0"
