"""The README's worked-example command runs as written from the repository root and writes the golden files (VER14-F19)."""

import os
import re
import shlex
import subprocess
import sys
from pathlib import Path

PACKAGE = Path(__file__).resolve().parents[1]
ROOT = PACKAGE.parent.parent
README = (PACKAGE / "README.md").read_text(encoding="utf-8")


def documented_command() -> list:
    """The words of the first command in the README's "Run the worked example" block (line continuations joined, comments dropped)."""
    block = README.split("## Run the worked example")[1].split("```bash")[1].split("```")[0]
    command = []
    for line in block.splitlines():
        if line.lstrip().startswith("#") or line.lstrip().startswith("python -m pytest"):
            continue
        command.append(line.rstrip("\\").strip())
    return shlex.split(" ".join(command))


def test_the_documented_command_runs_from_the_repository_root_and_writes_the_golden_files(tmp_path):
    words = documented_command()
    env = dict(word.split("=", 1) for word in words if re.match(r"^[A-Z_]+=", word))
    args = [word for word in words if not re.match(r"^[A-Z_]+=", word)]
    assert args[:3] == ["python", "-m", "genoarch_translation"], words
    out_json, out_md = tmp_path / "dossier.json", tmp_path / "dossier.md"
    swap = {"dossier.json": str(out_json), "dossier.md": str(out_md)}
    run = subprocess.run(
        [sys.executable, *[swap.get(a, a) for a in args[1:]]],
        cwd=ROOT,
        env={**env, "PATH": os.environ.get("PATH", "")},
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert run.returncode == 0, run.stderr[-1500:]
    assert out_json.read_bytes() == (PACKAGE / "examples" / "golden" / "dossier.golden.json").read_bytes()
    assert out_md.read_bytes() == (PACKAGE / "examples" / "golden" / "dossier.golden.md").read_bytes()


def test_the_readme_names_no_absolute_workspace_path():
    assert not any(part in README for part in ("/tmp", "/home/", "/root"))
