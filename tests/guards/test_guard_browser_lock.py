"""UX03-10 and SEC01-002 (INT06): the hash-pinned Playwright lock and the activated Pages workflow stay in step with the draft.

The browser gate of the Pages workflow installed Playwright by version alone. infra/requirements-browser.lock pins it with SHA-256 hashes (made by
scripts/make_browser_lock.py from the wheels that pip downloaded), and infra/drafts/pages.activated.yml is the draft that installs from it. Activation
is the owner's: nothing here touches .github/workflows/.
"""
from __future__ import annotations

import os
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

import make_browser_lock as M  # noqa: E402

LOCK = ROOT / "infra" / "requirements-browser.lock"
DRAFT = ROOT / "infra" / "drafts" / "pages.yml"
ACTIVATED = ROOT / "infra" / "drafts" / "pages.activated.yml"
ACTIVATION = ROOT / "infra" / "drafts" / "ACTIVATION.md"
INSTALL = "python -m pip install --require-hashes --no-deps -r infra/requirements-browser.lock"


def requirements(text: str) -> dict[str, list[str]]:
    """name -> hashes, for every pinned requirement of a pip requirements file (continuation lines joined, comments dropped)."""
    joined = re.sub(r"\\\n", " ", text)
    out: dict[str, list[str]] = {}
    for line in joined.splitlines():
        line = line.split("  #")[0].strip()
        if not line or line.startswith("#"):
            continue
        m = re.match(r"^([A-Za-z0-9_.-]+)==([0-9][A-Za-z0-9_.!+]*)((?:\s+--hash=sha256:[0-9a-f]{64})*)\s*$", line)
        assert m, f"not a pinned, hashed requirement line: {line!r}"
        out[f"{m.group(1)}=={m.group(2)}"] = re.findall(r"sha256:([0-9a-f]{64})", m.group(3))
    return out


def unhashed(text: str) -> list[str]:
    return [name for name, hashes in requirements(text).items() if not hashes]


def test_the_lock_pins_every_package_with_at_least_one_sha256_hash() -> None:
    text = LOCK.read_text(encoding="utf-8")
    reqs = requirements(text)
    assert {k.split("==")[0] for k in reqs} == {"playwright", "greenlet", "pyee", "typing-extensions"}
    assert unhashed(text) == []
    assert all(len(set(h)) == len(h) for h in reqs.values())
    assert "--index-url" not in text and "--extra-index-url" not in text and "http" not in text.replace("https://", "")


def test_the_check_fails_on_a_requirement_without_a_hash() -> None:
    bare = LOCK.read_text(encoding="utf-8").replace("pyee==13.0.1 \\\n    --hash=sha256:", "pyee==13.0.1 \\\n    # --hash=sha256:", 1)
    assert unhashed(bare) == ["pyee==13.0.1"]  # a commented-out hash line leaves the requirement without a hash
    assert unhashed("playwright==1.63.0\n") == ["playwright==1.63.0"]
    with pytest.raises(AssertionError):
        requirements("playwright>=1.63\n")  # an unpinned line is refused


def test_the_lock_and_the_drafts_name_the_same_playwright_version() -> None:
    version = next(k.split("==")[1] for k in requirements(LOCK.read_text(encoding="utf-8")) if k.startswith("playwright=="))
    assert f'python -m pip install "playwright=={version}"' in DRAFT.read_text(encoding="utf-8")
    assert f"version {version}" in ACTIVATION.read_text(encoding="utf-8") or f"Playwright {version}" in ACTIVATION.read_text(encoding="utf-8")


def test_the_activated_variant_differs_from_the_draft_only_in_the_playwright_install() -> None:
    yaml = pytest.importorskip("yaml")
    draft, act = (yaml.safe_load(p.read_text(encoding="utf-8")) for p in (DRAFT, ACTIVATED))
    assert {k: v for k, v in draft.items() if k != "jobs"} == {k: v for k, v in act.items() if k != "jobs"}
    for job in ("ci", "build", "deploy"):
        assert draft["jobs"][job] == act["jobs"][job], job
    d_browser, a_browser = draft["jobs"]["browser"], act["jobs"]["browser"]
    assert {k: v for k, v in d_browser.items() if k != "steps"} == {k: v for k, v in a_browser.items() if k != "steps"}
    changed = [(d, a) for d, a in zip(d_browser["steps"], a_browser["steps"]) if d != a]
    assert len(d_browser["steps"]) == len(a_browser["steps"]) and len(changed) == 2  # the cache path of setup-python and the install step
    (_, a_setup), (d_install, a_install) = changed
    assert "infra/requirements-browser.lock" in a_setup["with"]["cache-dependency-path"] and "requirements-dev.lock" in a_setup["with"]["cache-dependency-path"]
    assert a_install["run"] == INSTALL and d_install["run"].startswith('python -m pip install "playwright==')


def test_the_activated_variant_installs_nothing_unhashed_in_the_browser_job() -> None:
    yaml = pytest.importorskip("yaml")
    steps = yaml.safe_load(ACTIVATED.read_text(encoding="utf-8"))["jobs"]["browser"]["steps"]
    installs = [str(s.get("run", "")) for s in steps if "pip install" in str(s.get("run", ""))]
    assert installs == ["python -m pip install --require-hashes --no-deps -r requirements-dev.lock", INSTALL]
    assert "playwright==" not in ACTIVATED.read_text(encoding="utf-8").replace("playwright==VERSION", "")


def test_the_activation_guide_gives_the_owner_steps_and_marks_what_is_unverified() -> None:
    text = ACTIVATION.read_text(encoding="utf-8")
    section = text[text.index("## Pages gate (UX03-10, SEC01-002): the owner steps"):]
    for needle in ("cp infra/drafts/pages.activated.yml .github/workflows/pages.yml", "Require status checks to pass", "UNVERIFIED",
                   "job id `test`", "`Shield`", "gh api repos/OWNER/REPO/rules/branches/main", "`deploy` must show as skipped"):
        assert needle in section, needle
    assert "| `pages.activated.yml` |" in text


BROWSER_WHEELS = os.environ.get("GENOARCH_BROWSER_WHEELS", "")


@pytest.mark.skipif(not BROWSER_WHEELS or not Path(BROWSER_WHEELS).is_dir(), reason="GENOARCH_BROWSER_WHEELS (the directory pip download filled) is not set")
def test_the_lock_is_what_the_downloaded_wheels_hash_to() -> None:
    assert M.lock_text(Path(BROWSER_WHEELS)) == LOCK.read_text(encoding="utf-8")
