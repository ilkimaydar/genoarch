"""The README's runnable example runs, prints what the README says, and the README names every adapter and every refresh flag."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from conn_helpers import PACKAGE_DIR
from genoarch_connectors import ADAPTERS, PREPARERS

README = PACKAGE_DIR / "README.md"
FENCE = re.compile(r"^```(?P<lang>[a-z]*)\n(?P<body>.*?)^```$", re.S | re.M)


def blocks(language: str) -> list[str]:
    return [m.group("body") for m in FENCE.finditer(README.read_text(encoding="utf-8")) if m.group("lang") == language]


def test_the_quick_start_runs_offline_and_prints_the_documented_output(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    code, expected = blocks("python")[0], blocks("text")[0]
    monkeypatch.chdir(Path(PACKAGE_DIR).parents[1])
    exec(compile(code, "README.md", "exec"), {"__name__": "__readme__"})
    assert capsys.readouterr().out == expected


def test_the_readme_names_every_registered_adapter() -> None:
    text = README.read_text(encoding="utf-8")
    missing = [name for name in (*ADAPTERS, *PREPARERS) if f"`{name}`" not in text]
    assert missing == []


@pytest.mark.parametrize(
    "flag", ["--list", "--only", "--write", "--ack", "EGRESS_EXAMPLES_ONLY", "SHARE_ALIKE", "GENOARCH_ALLOW_NETWORK=1", "GENOARCH_UPDATE_GOLDEN=1"]
)
def test_the_readme_documents_each_switch(flag: str) -> None:
    assert flag in README.read_text(encoding="utf-8")


def test_the_readme_says_what_it_does_not_do() -> None:
    assert "## What this does not do" in README.read_text(encoding="utf-8")
