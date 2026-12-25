"""The public surface: every exported name resolves, the version matches pyproject, and the README table names only things that exist."""
import importlib
import re
from pathlib import Path

import genoarch_runpolicy

PACKAGE_DIR = Path(__file__).resolve().parent.parent
README = (PACKAGE_DIR / "README.md").read_text(encoding="utf-8")


def test_every_name_in_all_resolves_and_is_listed_once():
    names = list(genoarch_runpolicy.__all__)
    assert len(names) == len(set(names))
    assert [n for n in names if not hasattr(genoarch_runpolicy, n)] == []


def test_the_version_matches_pyproject():
    text = (PACKAGE_DIR / "pyproject.toml").read_text(encoding="utf-8")
    assert re.search(r'^version = "([^"]+)"', text, re.M).group(1) == genoarch_runpolicy.__version__ == "0.1.0"


def test_the_readme_api_table_names_only_existing_things():
    section = README.split("## Public API", 1)[1].split("## Rules worth knowing", 1)[0]
    table = "\n".join(line for line in section.splitlines() if line.startswith("|"))
    missing = []
    for token in re.findall(r"`([^`]+)`", table):
        name = token.split("(")[0].strip()
        if not name or name.startswith(".") or " " in name or "=" in name or name.endswith(".json") or name == "Fraction":
            continue
        if name.startswith("genoarch_") and not name.startswith("genoarch_runpolicy."):
            continue  # another package's name
        if name.startswith("genoarch_runpolicy."):
            parts = name.split(".")
            module = importlib.import_module(".".join(parts[:-1]))
            if not hasattr(module, parts[-1]):
                missing.append(name)
            continue
        head, *rest = name.split(".")
        target = getattr(genoarch_runpolicy, head, None)
        if target is None:
            missing.append(name)
            continue
        for attribute in rest:
            if not hasattr(target, attribute):
                missing.append(name)
                break
    assert missing == []


def test_the_readme_lists_the_shims_and_the_unverified_picks():
    for needle in ("integration shim", "UNVERIFIED", "Not built", "Decisions for the owner", "SYNTHETIC"):
        assert needle.lower() in README.lower()


def test_every_task_id_the_package_answers_is_named_in_the_readme():
    for task in ("SX1-12", "SX1-13", "SX1-14", "SX1-15", "SX1-17", "SX1-18", "SX1-20", "SX1-21", "SX2-13", "SX2-14", "SX2-15", "SX2-16", "SX2-17"):
        assert task in README, task
