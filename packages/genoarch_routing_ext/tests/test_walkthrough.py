"""The worked example: the golden text, the README block and the command line entry point stay byte-identical."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from genoarch_routing.common import RoutingError
from genoarch_routing_ext.walkthrough import run

PACKAGE = Path(__file__).resolve().parents[1]
EXAMPLE = PACKAGE / "examples" / "walkthrough_ext.synthetic.json"
GOLDEN = PACKAGE / "examples" / "walkthrough_ext.golden.txt"


def example():
    return json.loads(EXAMPLE.read_text(encoding="utf-8"))


def test_the_text_equals_the_golden_file_byte_for_byte_and_repeats():
    text = run(example())
    assert text.encode("utf-8") == GOLDEN.read_bytes() and run(example()) == text
    assert text.splitlines()[0] == "SYNTHETIC, not a real person"


def test_the_readme_block_equals_the_golden_file():
    readme = (PACKAGE / "README.md").read_text(encoding="utf-8")
    start, end = "<!-- walkthrough:start -->", "<!-- walkthrough:end -->"
    block = readme.split(start, 1)[1].split(end, 1)[0]
    body = block.strip().removeprefix("```text").removesuffix("```").strip("\n")
    assert body + "\n" == GOLDEN.read_text(encoding="utf-8")


def test_the_command_line_entry_prints_the_golden_text():
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join(sys.path)
    done = subprocess.run(
        [sys.executable, "-m", "genoarch_routing_ext.walkthrough", "examples/walkthrough_ext.synthetic.json"],
        cwd=PACKAGE,
        env=env,
        capture_output=True,
        timeout=80,
        check=False,
    )
    assert done.returncode == 0, done.stderr[-400:]
    assert done.stdout == GOLDEN.read_bytes()


def test_an_example_without_the_notice_is_refused():
    data = example()
    data.pop("synthetic_notice")
    with pytest.raises(RoutingError):
        run(data)
