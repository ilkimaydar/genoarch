"""UX01 F22: the container image opts in to server detection, so the "Compute with" switch stays in the image that serves the API.

The page asks for the optional API (`health`) only when its `<head>` holds `<meta name="genoarch-server" content="detect">` (web/js/firstuse.js,
serverDetectionOn). The static hosts ship without the tag; the image, which serves the API next to the page, adds it with one sed line after `COPY web ./web`.
This test reads that line from the Dockerfile and its draft and runs the same sed command on a copy of web/index.html. It does not build an image.
"""

from __future__ import annotations

import re
import shlex
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
TAG = '<meta name="genoarch-server" content="detect">'
DOCKERFILES = [ROOT / "Dockerfile", ROOT / "infra" / "drafts" / "Dockerfile"]


def instructions(path: Path) -> list[str]:
    return [line.strip() for line in path.read_text(encoding="utf-8").splitlines() if line.strip() and not line.lstrip().startswith("#")]


def sed_line(path: Path) -> str:
    lines = instructions(path)
    copy = lines.index("COPY web ./web")
    return lines[copy + 1]


def gnu_sed() -> bool:
    sed = shutil.which("sed")
    return bool(sed) and "GNU sed" in subprocess.run([sed, "--version"], capture_output=True, text=True, check=False).stdout


@pytest.mark.parametrize("dockerfile", DOCKERFILES, ids=["root", "draft"])
def test_the_line_after_copy_web_adds_the_detect_tag_to_the_head_of_the_page(dockerfile):
    line = sed_line(dockerfile)
    assert line.startswith("RUN sed -i ") and line.endswith(" web/index.html") and TAG in line, line
    # the page reads exactly this tag
    assert 'meta[name="genoarch-server"]' in (ROOT / "web" / "js" / "firstuse.js").read_text(encoding="utf-8")


@pytest.mark.skipif(not gnu_sed(), reason="the image is Debian based and uses GNU sed; this machine has another sed")
@pytest.mark.parametrize("dockerfile", DOCKERFILES, ids=["root", "draft"])
def test_the_sed_command_of_the_dockerfile_puts_one_tag_in_the_head_and_changes_nothing_else(dockerfile, tmp_path):
    argv = shlex.split(sed_line(dockerfile))[1:]
    assert argv[0] == "sed" and argv[-1] == "web/index.html"
    (tmp_path / "web").mkdir()
    original = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
    (tmp_path / "web" / "index.html").write_text(original, encoding="utf-8")
    subprocess.run(argv, cwd=tmp_path, check=True)
    changed = (tmp_path / "web" / "index.html").read_text(encoding="utf-8")
    assert changed.count(TAG) == 1 and TAG not in original
    head = re.search(r"<head>.*?</head>", changed, re.S)
    assert head is not None and TAG in head.group(0)
    assert changed.replace("\n" + TAG, "", 1) == original
