#!/usr/bin/env python3
"""Write infra/requirements-browser.lock, the hash-pinned lock for the Playwright for Python install of the browser job (UX03-10, SEC01-002).

Usage: python scripts/make_browser_lock.py WHEEL_DIR [--out infra/requirements-browser.lock]

WHEEL_DIR holds the wheels that `pip download` fetched from the package index (the command is in the lock's header). The script reads each file name
(distribution and version) and computes the SHA-256 of the file with hashlib; nothing is typed by hand. The lock covers the wheels it was made from
(CPython 3.12 on Linux x86_64, the ubuntu-latest runner); a runner that needs another wheel fails the hash check, which is the intended behaviour.
"""
from __future__ import annotations

import argparse
import hashlib
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "infra" / "requirements-browser.lock"
WHEEL = re.compile(r"^(?P<dist>[A-Za-z0-9_.]+)-(?P<version>[0-9][A-Za-z0-9_.!+]*)-[A-Za-z0-9_.]+-[A-Za-z0-9_.]+-[A-Za-z0-9_.]+\.whl$")

HEADER = """\
# Hash-pinned lock for the Playwright for Python install of the browser job (infra/drafts/pages.activated.yml; UX03-10 and SEC01-002).
# Scope: CPython 3.12 on Linux x86_64 (the ubuntu-latest runner), wheels only. Each hash is the SHA-256 of a wheel file that `pip download`
# fetched from the package index; scripts/make_browser_lock.py computed it with hashlib from the downloaded file. Nothing here is typed by hand.
# Refresh (new Playwright version or a new runner platform):
#   pip download "playwright==VERSION" --dest WHEEL_DIR --python-version 3.12 --implementation cp --abi cp312 \\
#       --platform manylinux_2_17_x86_64 --platform manylinux2014_x86_64 --platform manylinux1_x86_64 --only-binary=:all:
#   python scripts/make_browser_lock.py WHEEL_DIR
# Install:
#   python -m pip install --require-hashes --no-deps -r infra/requirements-browser.lock
# The browser binary is not covered: the job uses the Chrome of the runner when it exists (GENOARCH_CHROME) and otherwise runs
# `python -m playwright install --with-deps chromium`, which downloads a browser that this lock does not pin.
"""


def normalise(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def lock_text(wheel_dir: Path) -> str:
    wheels = sorted(p for p in wheel_dir.iterdir() if p.suffix == ".whl")
    if not wheels:
        raise SystemExit(f"{wheel_dir}: no wheel files")
    entries: dict[str, list[tuple[str, str, str]]] = {}
    for path in wheels:
        m = WHEEL.match(path.name)
        if not m:
            raise SystemExit(f"{path.name}: not a wheel file name")
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        entries.setdefault(normalise(m["dist"]), []).append((m["version"], digest, path.name))
    out = [HEADER.rstrip("\n")]
    for name in sorted(entries):
        versions = {v for v, _, _ in entries[name]}
        if len(versions) != 1:
            raise SystemExit(f"{name}: more than one version among the wheels: {sorted(versions)}")
        (version,) = versions
        out.append(f"{name}=={version} \\")
        files = sorted(entries[name], key=lambda t: t[1])
        out += [f"    --hash=sha256:{digest}" + (" \\" if i < len(files) - 1 else "") for i, (_, digest, _) in enumerate(files)]
        out += [f"    # wheel: {fname}" for _, _, fname in files]
    return "\n".join(out) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("wheel_dir")
    ap.add_argument("--out", default=str(OUT))
    args = ap.parse_args()
    text = lock_text(Path(args.wheel_dir))
    Path(args.out).write_text(text, encoding="utf-8")
    print(f"{args.out}: {text.count('--hash=')} hashes for {sum(1 for ln in text.splitlines() if re.match(r'^[a-z0-9-]+==', ln))} packages")
    return 0


if __name__ == "__main__":
    sys.exit(main())
