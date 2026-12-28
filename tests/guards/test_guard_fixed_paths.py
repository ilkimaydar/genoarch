"""The paths that workflows, the smoke check and the release rely on stay where they are: scripts/build_static.py, dist/site, dist/genoarch.html.

ENG-004 says to keep dist/site. A move of the build script or its output folder would break the Pages workflow, the rollback and the release
silently, because a draft is not run by the test suite. This guard builds the site once into a scratch folder and checks the files that the
drafts name (the page that the smoke check fetches, the compact index it asks for, the single-file page that the release attaches).
The drafts must also stay equal to the files they replace except for what they are meant to change.
"""
from __future__ import annotations

import re
import subprocess
import sys

import pytest
from guard_support import ROOT

DRAFTS = ROOT / "infra" / "drafts"


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    out = tmp_path_factory.mktemp("guard_paths") / "dist"
    run = subprocess.run([sys.executable, str(ROOT / "scripts" / "build_static.py"), "--out", str(out)], capture_output=True, text=True)
    assert run.returncode == 0, run.stderr[-500:]
    return out


def test_the_build_script_keeps_its_name_and_its_default_output_folder():
    source = (ROOT / "scripts" / "build_static.py").read_text(encoding="utf-8")
    assert re.search(r"""add_argument\("--out", default=str\(ROOT / "dist"\)\)""", source)
    assert re.search(r"""site = out / "site"\n""", source)
    assert re.search(r"""\(out / "genoarch\.html"\)|genoarch\.html""", source)


def test_the_build_writes_what_the_drafts_fetch_and_attach(built):
    for name in ("site/index.html", "site/404.html", "site/data/index.json.gz", "site/data/calibration.json", "genoarch.html"):
        assert (built / name).is_file(), name
    assert "research use only" in (built / "site" / "index.html").read_text(encoding="utf-8").lower()  # the phrase of the Pages smoke check


def test_every_pages_artifact_path_in_a_workflow_or_draft_is_dist_site():
    paths = []
    for folder in (DRAFTS, ROOT / ".github" / "workflows"):
        for path in sorted(folder.glob("*.yml")):
            text = path.read_text(encoding="utf-8")
            for match in re.finditer(r"uses: actions/upload-pages-artifact@\S+[^\n]*\n(?:\s+with:\n)?\s+path: (\S+)", text):
                paths.append((path.name, match.group(1)))
    assert paths and {p for _, p in paths} == {"dist/site"}, paths


def test_the_dockerfile_draft_differs_from_the_root_dockerfile_only_in_the_install_lines():
    if not (DRAFTS / "Dockerfile").is_file():
        pytest.skip("the Dockerfile draft was activated and removed")

    def body(path):
        lines = [line for line in path.read_text(encoding="utf-8").splitlines() if line.strip() and not line.lstrip().startswith("#")]
        return [line for line in lines if not re.match(r"(COPY requirements|RUN pip install)", line)]

    assert body(DRAFTS / "Dockerfile") == body(ROOT / "Dockerfile")


def test_the_ci_and_pages_drafts_keep_the_steps_of_the_active_files():
    for name in ("ci.yml", "pages.yml"):
        if not (DRAFTS / name).is_file():
            continue
        active = (ROOT / ".github" / "workflows" / name).read_text(encoding="utf-8")
        draft = (DRAFTS / name).read_text(encoding="utf-8")
        for command in re.findall(r"^\s+run: (python scripts/build_static\.py|python -m pytest -q|ruff check [^\n]+)$", active, re.M):
            assert command in draft, f"{name}: the draft dropped {command!r}"
        for action in re.findall(r"uses: ([\w./-]+@[0-9a-f]{40})", active):
            assert action in draft, f"{name}: the draft dropped {action}"
