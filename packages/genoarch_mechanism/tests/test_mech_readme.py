"""The README's example block runs and prints what the README says; the README names every exported name and every backlog task."""

from __future__ import annotations

import os
import re
import subprocess
import sys

import genoarch_mechanism
from mech_helpers import PACKAGE

README = (PACKAGE / "README.md").read_text(encoding="utf-8")
SIBLINGS = ("genoarch_schema", "genoarch_prov", "genoarch_resources", "genoarch_connectors", "genoarch_interop")


def block_after(marker: str) -> str:
    match = re.search(re.escape(marker) + r"\s*```[a-z]*\n(.*?)```", README, re.S)
    assert match, marker
    return match.group(1)


def test_readme_example_prints_what_it_says():
    code = block_after("<!-- readme-test:run -->")
    expected = block_after("<!-- readme-test:expect -->")
    root = PACKAGE.parents[1]
    paths = os.pathsep.join(str(p) for p in [PACKAGE, *(PACKAGE.parent / name for name in SIBLINGS)])
    env = {"PATH": os.environ.get("PATH", ""), "PYTHONPATH": paths, "PYTHONHASHSEED": "0"}
    result = subprocess.run([sys.executable, "-c", code], cwd=root, env=env, capture_output=True, text=True, timeout=60, check=False)
    assert result.returncode == 0, result.stderr[-2000:]
    assert result.stdout == expected


def test_readme_names_every_exported_name_and_the_version():
    assert genoarch_mechanism.__all__
    for name in genoarch_mechanism.__all__:
        assert name.startswith("__") or name in README, name
    assert f"Version {genoarch_mechanism.__version__}" in README


def test_readme_lists_all_thirteen_backlog_tasks_and_the_safety_lines():
    rows = re.findall(r"^\| (\d+) \| .+ \| (BUILT|PARTIAL|NOT BUILT)", README, re.M)
    assert [int(n) for n, _ in rows] == list(range(1, 14))
    for phrase in ("Research use only", "SYNTHETIC, not a real person", "integration shim", "UNVERIFIED", "What this does not do", "Spec conflicts"):
        assert phrase in README or phrase.lower() in README.lower(), phrase


def test_the_golden_digest_in_the_readme_matches_the_golden_file():
    import json

    from genoarch_mechanism import S06Output, output_digest

    golden = S06Output.model_validate(json.loads((PACKAGE / "examples" / "golden_scenario1.synthetic.json").read_text(encoding="utf-8")))
    assert output_digest(golden) in README
