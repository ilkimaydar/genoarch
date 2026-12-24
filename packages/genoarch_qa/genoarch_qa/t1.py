"""The T1 runner (SL10 section 4.1, tier T1): reference functions and checkers that the stage specs ship, run over the specs' own synthetic fixtures.

What counts as a measurement here: the spec's own reference code reproduces the criterion on the spec's own invented fixture. That shows the control fires,
not that a production stage passes. A criterion is PASS only when the shipped code covers all of it; when the fixture covers only a part, a failing part is FAIL
and a passing part is NOT_RUN with a note that says which part is missing. Nothing is tuned to pass.

Safety: the spec folders are read, never written. Scripts that write files run in a temporary copy (`python -I -B`), and the folder hash is compared before and
after. Bytecode is not written. No network is used.
"""
from __future__ import annotations

import hashlib
import importlib.util
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import time
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from types import ModuleType
from typing import Callable, Optional

from .engine import Measurement, evaluate
from .models import GateVerdict, GoldenDiff
from .registry import RegistryFile

FOLDERS = ("S03_examples", "S04_examples", "S09_examples", "S13_examples", "S14_examples", "S15_examples")
SIX_SETTINGS = ((3000, 1e-3), (30000, 1e-3), (30000, 1e-4), (300000, 1e-4), (300000, 1e-5), (1200000, 1e-5))
PROPERTY_T = (2e-2, 1e-2, 2e-3, 1e-3, 1e-4, 5e-5, 1e-5)
PROPERTY_CASES = 100_000
SEED = 20261223
S14_STATED_CHECKS = 51  # the count S14 section 8 states for validate_examples.py (read 2026-12-23)


def _files(folder: Path) -> list[Path]:
    return sorted(p for p in folder.rglob("*") if p.is_file() and "__pycache__" not in p.parts)


def fixture_pin(spec_dir: Path, folders: tuple[str, ...] = FOLDERS) -> str:
    """SHA-256 over the relative paths and file hashes of the example folders that exist (`__pycache__` ignored)."""
    digest = hashlib.sha256()
    for name in sorted(folders):
        folder = Path(spec_dir) / name
        if not folder.is_dir():
            continue
        for path in _files(folder):
            digest.update(path.relative_to(spec_dir).as_posix().encode("utf-8") + b"\0")
            digest.update(hashlib.sha256(path.read_bytes()).digest())
    return digest.hexdigest()


def _load(path: Path, name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(f"genoarch_qa_t1_{name}", path)
    if spec is None or spec.loader is None:
        raise ImportError(str(path))
    module = importlib.util.module_from_spec(spec)
    previous = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        spec.loader.exec_module(module)
    finally:
        sys.dont_write_bytecode = previous
    return module


def run_in_sandbox(spec_dir: Path, folder: str, script: str, timeout: int = 180) -> tuple[int, str]:
    """Run `script` of an example folder in a temporary copy and return (exit code, stdout plus stderr). The original folder must be unchanged afterwards."""
    source = Path(spec_dir) / folder
    before = fixture_pin(spec_dir, (folder,))
    with tempfile.TemporaryDirectory(prefix="genoarch_qa_t1_") as tmp:
        target = Path(tmp) / folder
        shutil.copytree(source, target, ignore=shutil.ignore_patterns("__pycache__"))
        command = [sys.executable, "-I", "-B", script]
        nice = shutil.which("nice")
        if nice:
            command = [nice, "-n", "10"] + command
        try:
            done = subprocess.run(command, cwd=target, capture_output=True, text=True, timeout=timeout, env={"PATH": os.environ.get("PATH", "")}, check=False)
        except subprocess.TimeoutExpired:
            return 124, "timed out"
    if fixture_pin(spec_dir, (folder,)) != before:
        raise RuntimeError(f"the spec folder {folder} changed while a script ran")
    return done.returncode, done.stdout + done.stderr


def _m(cid: str, status: str, pin: Optional[dict[str, str]], measured=None, reason: Optional[str] = None, note: Optional[str] = None) -> Measurement:
    return Measurement(criterion_id=cid, status=status, measured=measured, reason_code=reason, note=note[:300] if note else None, pins=pin)


def _not_run(cid: str, pin: dict[str, str], note: str) -> Measurement:
    return _m(cid, "NOT_RUN", pin, reason="NOT_RUN", note=note)


# ---- bindings ------------------------------------------------------------------------------------------------------------------------------
def _s03(spec_dir: Path, pin: dict[str, str], cases: int, seed: int) -> list[Measurement]:
    path = Path(spec_dir) / "S03_examples" / "frequency_rule.py"
    if not path.is_file():
        return []
    try:
        mod = _load(path, "s03")
    except ImportError:
        return [_not_run("S03-A1", pin, "numpy and scipy are needed for the S03 reference rule"), _not_run("S03-A2", pin, "numpy and scipy are needed")]
    rates = [mod.exact_error_rates(an, t) for an, t in SIX_SETTINGS]
    rare, common = max(r[0] for r in rates), max(r[1] for r in rates)
    if rare > 0.05 or common > 0.05:
        a1 = _m("S03-A1", "FAIL", pin, f"exact part: max false RARE_RESOLVED {rare:.4f}, max false COMMON {common:.4f}, limit 0.05")
    else:
        a1 = _not_run("S03-A1", pin, f"exact part holds (max false RARE_RESOLVED {rare:.4f}, COMMON {common:.4f}, limit 0.05); no Monte Carlo fixture ships")
    rng = random.Random(seed)
    names = list(mod.UNKNOWN_REQUIRED)
    violations = 0
    for _ in range(cases):
        t = rng.choice(PROPERTY_T)
        need = mod.an_required(t)
        groups = {}
        for g in names:
            if rng.random() < 0.8:
                an = max(1, int(need * 10 ** rng.uniform(-1.5, 1.0)))
                ac = rng.randint(0, 3) if rng.random() < 0.7 else rng.randint(0, max(1, an // 1000))
                groups[g] = (min(ac, an), an)
        weights = None if rng.random() < 0.5 else {g: rng.random() for g in rng.sample(names, rng.randint(1, 3))}
        result = mod.classify(groups, weights, t)
        if any(v > 0 for v in result["alleles_short"].values()) and result["state"] == "RARE_RESOLVED":
            violations += 1
    if violations:
        a2 = _m("S03-A2", "FAIL", pin, f"{violations} of {cases} random cases gave RARE_RESOLVED with a required group below AN_req(T)")
    elif cases < PROPERTY_CASES:
        a2 = _not_run("S03-A2", pin, f"{cases} random cases run and none violated; the criterion states {PROPERTY_CASES:,}")
    else:
        a2 = _m("S03-A2", "PASS", pin, f"{cases:,} random cases, 0 gave RARE_RESOLVED with AN_g below AN_req(T)")
    return [a1, a2]


def _s04(spec_dir: Path, pin: dict[str, str]) -> list[Measurement]:
    path = Path(spec_dir) / "S04_examples" / "s04_reference.py"
    if not path.is_file():
        return []
    ref = _load(path, "s04")
    mismatches = [p for p in range(-30, 31) if ref.tier_from_points(p) != ref.tier_from_posterior(ref.posterior(p))]
    constants = [round(ref.lr(p), 4) for p in (1, 2, 4, 8)]
    ok_a1 = set(mismatches) <= {6} and constants == [2.0797, 4.3253, 18.7083, 350.0] and ref.C == 350.0
    a1 = _m("S04-A1", "PASS" if ok_a1 else "FAIL", pin, f"tier mismatches at points {mismatches or 'none'} over -30 to 30; lr(1,2,4,8) = {constants}")
    total = bad = 0
    for bands in ref.BANDS.values():
        for low, high, points in bands:
            for end in (low, high):
                if end is not None:
                    total += 1
                    bad += ref.band_points(end, bands) != points
    a2 = _m("S04-A2", "PASS" if bad == 0 and total > 0 else "FAIL", pin, f"{total - bad} of {total} endpoint tests give the stated points")
    return [a1, a2]


def _s09(spec_dir: Path, pin: dict[str, str]) -> list[Measurement]:
    folder = Path(spec_dir) / "S09_examples"
    if not (folder / "modality_fit.py").is_file() or not (folder / "validate_examples.py").is_file():
        return []
    if importlib.util.find_spec("jsonschema") is None:
        return [_not_run("S09-AT1", pin, "jsonschema is needed to run validate_examples.py")]
    try:
        subsets = _load(folder / "modality_fit.py", "s09").check_invariants()
    except AssertionError:
        return [_m("S09-AT1", "FAIL", pin, "an invariant of modality_fit.py is violated")]
    code, out = run_in_sandbox(spec_dir, "S09_examples", "validate_examples.py")
    rejected = len(re.findall(r"^rejected:", out, re.M))
    ok = code == 0 and "all invariant tests pass" in out and "NOT REJECTED" not in out and rejected > 0
    shown = f"{subsets} mechanism subsets hold the invariants; {rejected} of {rejected} broken outputs rejected" if ok else f"validate_examples.py exit {code}"
    return [_m("S09-AT1", "PASS" if ok else "FAIL", pin, shown)]


def _s14(spec_dir: Path, pin: dict[str, str]) -> list[Measurement]:
    if not (Path(spec_dir) / "S14_examples" / "validate_examples.py").is_file():
        return []
    code, out = run_in_sandbox(spec_dir, "S14_examples", "validate_examples.py")
    passed = len(re.findall(r"^PASS ", out, re.M))
    ok = code == 0 and "ALL CHECKS PASSED" in out and not re.search(r"^FAIL", out, re.M)
    shown = f"{passed} checks passed, 0 failures (validate_examples.py)" if ok else f"validate_examples.py exit {code}"
    note = None if passed == S14_STATED_CHECKS else f"S14 section 8 says {S14_STATED_CHECKS} checks; this run counted {passed} PASS lines"
    return [_m("S14-AT1", "PASS" if ok else "FAIL", pin, shown, note=note)]


def _s13(spec_dir: Path, pin: dict[str, str]) -> list[Measurement]:
    if not (Path(spec_dir) / "S13_examples" / "validate_examples.py").is_file():
        return []
    code, out = run_in_sandbox(spec_dir, "S13_examples", "validate_examples.py")
    if code != 0 or not re.search(r"^0 failure\(s\)", out, re.M):
        return [_m("S13-2", "FAIL", pin, f"validate_examples.py exit {code}")]
    note = "validate_examples.py reports 0 failures; it names no check of the rule 'no tier P row without gate = passed', so nothing is passed"
    return [_not_run("S13-2", pin, note)]


def _s15(spec_dir: Path, pin: dict[str, str]) -> list[Measurement]:
    folder = Path(spec_dir) / "S15_examples"
    out_rows: list[Measurement] = []
    if (folder / "s15_checks.py").is_file():
        code, out = run_in_sandbox(spec_dir, "S15_examples", "s15_checks.py")
        found = re.search(r"(\d+) of (\d+) checks behaved as specified", out)
        if code != 0 or not found or found.group(1) != found.group(2):
            out_rows.append(_m("S15-ACC1", "FAIL", pin, f"s15_checks.py exit {code}: {found.group(0) if found else 'summary not found'}"))
        else:
            note = f"{found.group(0)} on the synthetic baseline; the 20 solved-case replays and 20 fault variants are not available"
            out_rows.append(_not_run("S15-ACC1", pin, note))
    if (folder / "s15_wording_checks.py").is_file():
        code, out = run_in_sandbox(spec_dir, "S15_examples", "s15_wording_checks.py")
        pos = [re.search(rf"^{k} positives:.*?(\d+) of (\d+)\s*$", out, re.M) for k in ("core", "extended")]
        neg = [re.search(rf"^{k} negatives:.*?(\d+) of (\d+)\s*$", out, re.M) for k in ("core", "extended")]
        summary = re.search(r"(\d+) of (\d+) wording checks behaved as specified", out)
        if code != 0 or not all(pos) or not all(neg) or not summary:
            out_rows.append(_not_run("S15-ACC2", pin, f"the output of s15_wording_checks.py was not understood (exit {code})"))
        else:
            recall = all(m.group(1) == m.group(2) for m in pos) and summary.group(1) == summary.group(2)  # type: ignore[union-attr]
            seeded = ", ".join(f"{m.group(1)} of {m.group(2)}" for m in pos)  # type: ignore[union-attr]
            shown = f"seeded positives refused: {seeded} (core, extended); one author wrote corpus and rules"
            out_rows.append(_m("S15-ACC2", "PASS" if recall else "FAIL", pin, shown))
            refused = ", ".join(f"{m.group(1)} of {m.group(2)}" for m in neg)  # type: ignore[union-attr]
            out_rows.append(_m("S15-FALSE-REFUSALS", "REPORTED", pin, f"neutral texts refused: {refused} (core, extended)"))
    return out_rows


@dataclass
class T1Run:
    """What a T1 run produced: measurements, the candidate pins (the fixture hash at the end of the run) and a log of what ran."""

    measurements: list[Measurement]
    pins: dict[str, str]
    log: list[str] = field(default_factory=list)


def run_t1(spec_dir: Path, property_cases: int = PROPERTY_CASES, seed: int = SEED) -> T1Run:
    """Run every binding whose fixture folder exists. Measurements carry the fixture hash taken before the run; the candidate pins carry the hash taken after,
    so a fixture that changed during the run shows up as PIN_DRIFT instead of a pass."""
    spec_dir = Path(spec_dir)
    start_pin = {"t1_fixture_set": fixture_pin(spec_dir)}
    steps: list[tuple[str, Callable[[], list[Measurement]]]] = [
        ("S03 reference rule", lambda: _s03(spec_dir, start_pin, property_cases, seed)),
        ("S04 reference", lambda: _s04(spec_dir, start_pin)),
        ("S09 invariants and validator", lambda: _s09(spec_dir, start_pin)),
        ("S13 validator", lambda: _s13(spec_dir, start_pin)),
        ("S14 validator", lambda: _s14(spec_dir, start_pin)),
        ("S15 checks", lambda: _s15(spec_dir, start_pin)),
    ]
    measurements: list[Measurement] = []
    log: list[str] = []
    for label, step in steps:
        began = time.monotonic()
        got = step()
        measurements.extend(got)
        log.append(f"{label}: {len(got)} measurement(s) in {time.monotonic() - began:.1f} s")
    return T1Run(measurements, {"t1_fixture_set": fixture_pin(spec_dir)}, log)


def t1_verdict(registry: RegistryFile, run: T1Run, target: str = "R2", release_id: str = "T1-SYNTHETIC-RUN") -> GateVerdict:
    """The gate verdict of a T1 run: no golden suite ran, so the golden diff is all zeros and `SL10-GOLDEN` stays NOT_RUN."""
    return evaluate(registry, target, release_id, run.pins, run.measurements, GoldenDiff(identical=0, changed_attributed=0, changed_unattributed=0))


def status_counts(verdict: GateVerdict) -> dict[str, int]:
    """Rows by status, in a fixed order, zeros included."""
    counted = Counter(r.status for r in verdict.rows)
    return {s: counted.get(s, 0) for s in ("PASS", "FAIL", "FALLBACK", "BLOCKED", "NOT_RUN", "REPORTED")}
