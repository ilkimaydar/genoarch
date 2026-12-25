"""The lock files pin every package with hashes and agree with the requirement files (ENG-002).

requirements.lock (runtime), requirements-dev.lock (runtime plus tests and linting) and infra/requirements-ci-tools.lock (the audit and SBOM
tools of the workflow drafts) are written by pip-compile with --generate-hashes. This guard passes while a lock file is absent; once it
exists it must be fully pinned (``name==version`` and at least one sha256 hash, nothing else), the dev lock must contain the runtime
lock at the same versions, every range in requirements.txt and requirements-dev.txt must be satisfied by the locked version, and every
install command in a draft or the Dockerfile that reads a lock file must say ``--require-hashes``. Nothing here reads the network, so the
guard cannot say whether a locked version has a newer release or a known vulnerability (the audit job of the security draft does that).
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest
from guard_support import ROOT

LOCKS = {"runtime": ROOT / "requirements.lock", "dev": ROOT / "requirements-dev.lock", "tools": ROOT / "infra" / "requirements-ci-tools.lock"}
REQUIREMENT = re.compile(r"^(?P<name>[A-Za-z0-9][A-Za-z0-9._-]*)==(?P<version>[0-9][A-Za-z0-9.!+_-]*)(?P<marker>\s*;\s*[^\\]+?)?\s*$")
HASH = re.compile(r"--hash=sha256:([0-9a-f]{64})(?![0-9a-f])")


def canonical(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def parse_lock(text: str) -> tuple[dict[str, tuple[str, int]], list[str]]:
    """({canonical name: (version, number of hashes)}, problems). Comment lines and the backslash continuations of pip-compile are understood."""
    pins: dict[str, tuple[str, int]] = {}
    problems: list[str] = []
    logical, start = "", 0
    lines = text.splitlines()
    for number, raw in enumerate(lines, 1):
        line = raw.strip()
        if not logical and (not line or line.startswith("#")):
            continue
        if not logical:
            start = number
        logical += " " + line.rstrip("\\").strip()
        if line.endswith("\\") and number < len(lines):
            continue
        entry, logical = logical.strip(), ""
        hashes = HASH.findall(entry)
        core = HASH.sub("", entry).strip()
        match = REQUIREMENT.match(core)
        if not match:
            problems.append(f"line {start}: {core[:50]!r} is not an exact name==version pin (options, URLs, ranges and editables are not allowed)")
            continue
        if not hashes:
            problems.append(f"line {start}: {match['name']} has no sha256 hash")
        name = canonical(match["name"])
        if name in pins:
            problems.append(f"line {start}: {name} is pinned twice")
        pins[name] = (match["version"], len(hashes))
    if not pins:
        problems.append("no pinned requirement")
    return pins, problems


def existing_locks() -> dict[str, Path]:
    return {kind: path for kind, path in LOCKS.items() if path.is_file()}


def test_the_parser_flags_what_a_lock_file_must_not_contain():
    sha = "a" * 64
    other = "b" * 64
    good = (f"# header\nnumpy==2.5.5 \\\n    --hash=sha256:{sha} \\\n    --hash=sha256:{other}\n    # via fastapi\n"
            f'x-y_z==1.0 ; python_version < "3.11" \\\n    --hash=sha256:{sha}\n')
    pins, problems = parse_lock(good)
    assert problems == [] and pins == {"numpy": ("2.5.5", 2), "x-y-z": ("1.0", 1)}
    for what, text in {
        "a range": f"numpy>=1.24 \\\n    --hash=sha256:{sha}\n",
        "no hash": "numpy==2.5.5\n",
        "a short hash": f"numpy==2.5.5 \\\n    --hash=sha256:{sha[:60]}\n",
        "an index option": f"--extra-index-url https://example.org/simple\nnumpy==2.5.5 \\\n    --hash=sha256:{sha}\n",
        "a url requirement": f"pkg @ https://example.org/pkg.whl \\\n    --hash=sha256:{sha}\n",
        "an editable": f"-e .\nnumpy==2.5.5 \\\n    --hash=sha256:{sha}\n",
        "a duplicate": f"numpy==2.5.5 \\\n    --hash=sha256:{sha}\nNumPy==2.5.6 \\\n    --hash=sha256:{sha}\n",
        "an empty file": "# nothing\n",
    }.items():
        assert parse_lock(text)[1] != [], what


@pytest.mark.parametrize("kind", sorted(LOCKS))
def test_each_lock_file_is_fully_pinned_with_hashes(kind):
    path = LOCKS[kind]
    if not path.is_file():
        pytest.skip(f"{path.name} does not exist yet")
    pins, problems = parse_lock(path.read_text(encoding="utf-8"))
    assert problems == [], path.name
    assert len(pins) >= 2


def test_runtime_and_dev_locks_exist_together():
    assert LOCKS["runtime"].is_file() == LOCKS["dev"].is_file()


def test_the_dev_lock_contains_the_runtime_lock_at_the_same_versions():
    if not (LOCKS["runtime"].is_file() and LOCKS["dev"].is_file()):
        pytest.skip("lock files do not exist yet")
    runtime = parse_lock(LOCKS["runtime"].read_text(encoding="utf-8"))[0]
    dev = parse_lock(LOCKS["dev"].read_text(encoding="utf-8"))[0]
    assert {name: pin[0] for name, pin in runtime.items() if dev.get(name, ("missing",))[0] != pin[0]} == {}
    assert {"pytest", "ruff", "httpx"} <= set(dev)


def requirement_lines(path: Path) -> list[str]:
    lines = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.split("#", 1)[0].strip()
        if line and not line.startswith("-"):
            lines.append(line)
    return lines


@pytest.mark.parametrize(("requirements", "lock"), [("requirements.txt", "runtime"), ("requirements-dev.txt", "dev")])
def test_every_range_in_the_requirement_files_is_met_by_the_locked_version(requirements, lock):
    packaging = pytest.importorskip("packaging.requirements")
    if not LOCKS[lock].is_file():
        pytest.skip(f"{LOCKS[lock].name} does not exist yet")
    pins = parse_lock(LOCKS[lock].read_text(encoding="utf-8"))[0]
    missing, unmet = [], []
    for line in requirement_lines(ROOT / requirements):
        req = packaging.Requirement(line)
        name = canonical(req.name)
        if name not in pins:
            missing.append(name)
        elif not req.specifier.contains(pins[name][0], prereleases=True):
            unmet.append(f"{req.name}{req.specifier} but locked {pins[name][0]}")
    assert missing == [] and unmet == [], "regenerate the lock files (command in CONTRIBUTING.md)"


def test_the_lock_python_matches_the_interpreter_that_ci_and_the_image_use():
    if not LOCKS["runtime"].is_file():
        pytest.skip("lock files do not exist yet")
    header = LOCKS["runtime"].read_text(encoding="utf-8").splitlines()[:6]
    versions = re.findall(r"with Python (\d+\.\d+)", "\n".join(header))
    assert len(versions) == 1, header
    lock_python = versions[0]
    candidates = [*sorted((ROOT / "infra" / "drafts").glob("*.yml")), *sorted((ROOT / ".github" / "workflows").glob("*.yml"))]
    for path in candidates:
        for used in re.findall(r"python-version:\s*[\"']?(\d+\.\d+)", path.read_text(encoding="utf-8")):
            assert used == lock_python, f"{path.name} runs Python {used} but the lock was resolved with {lock_python}"
    for path in (ROOT / "Dockerfile", ROOT / "infra" / "drafts" / "Dockerfile"):
        if path.is_file():
            for used in re.findall(r"^FROM python:(\d+\.\d+)", path.read_text(encoding="utf-8"), re.M):
                assert used == lock_python, f"{path.name} uses Python {used} but the lock was resolved with {lock_python}"


def test_every_install_from_a_lock_file_requires_the_hashes():
    sources = [*sorted((ROOT / "infra" / "drafts").glob("*")), *sorted((ROOT / ".github" / "workflows").glob("*.yml")), ROOT / "Dockerfile"]
    seen = 0
    for path in sources:
        if not path.is_file():
            continue
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if line.lstrip().startswith("#") or ".lock" not in line or "pip install" not in line:
                continue
            seen += 1
            assert "--require-hashes" in line and "--no-deps" in line, f"{path.name}:{number}"
    assert seen >= 1 or not any(p.is_file() for p in LOCKS.values())


def test_the_drafts_read_the_lock_files_that_exist_in_the_repository():
    for path in sorted((ROOT / "infra" / "drafts").glob("*")):
        for name in re.findall(r"(?:-r\s+|COPY\s+)((?:infra/)?requirements[\w-]*\.lock)", path.read_text(encoding="utf-8")):
            assert (ROOT / name).is_file(), f"{path.name} reads {name}, which does not exist"
