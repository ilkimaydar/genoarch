#!/usr/bin/env python3
"""Time the Genoarch engine on synthetic patients (no patient data, no network).

Synthetic patients are drawn with a fixed seed: a disease is picked, then n of its directly
annotated terms. Usage:

    python scripts/bench_engine.py [--index web/data/index.json.gz] [--sizes 5,20,100] [--reps 5] [--null-samples 100]

Writes a TSV to stdout: n_terms, reps, null_samples, mean_s, p95_s, max_s, peak_rss_mb.
"""
from __future__ import annotations

import argparse
import json
import resource
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "core"))

from genoarch_core.engine import Engine  # noqa: E402
from genoarch_core.index_io import read_index  # noqa: E402
from genoarch_core.prng import Mulberry32, fnv1a32  # noqa: E402


def synthetic_patient(kb, n: int, rng: Mulberry32) -> list[str]:
    """n distinct directly annotated terms, drawn from diseases with enough annotations."""
    ids: list[str] = []
    guard = 0
    while len(ids) < n and guard < 10000:
        guard += 1
        d = int(rng.next() * kb.n_diseases)
        terms = [int(t) for t in kb.ann_terms[d]]
        if not terms:
            continue
        t = terms[int(rng.next() * len(terms))]
        if kb.term_ids[t] not in ids:
            ids.append(kb.term_ids[t])
    return ids


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--index", default=str(ROOT / "web" / "data" / "index.json.gz"))
    ap.add_argument("--calibration", default=str(ROOT / "web" / "data" / "calibration.json"))
    ap.add_argument("--sizes", default="5,20,100")
    ap.add_argument("--reps", type=int, default=5)
    ap.add_argument("--null-samples", type=int, default=None)
    ap.add_argument("--seed", default="bench")
    args = ap.parse_args()
    cal_path = Path(args.calibration)
    cal = json.loads(cal_path.read_text()) if cal_path.exists() else {}
    t0 = time.perf_counter()
    eng = Engine(read_index(args.index), cal)
    print(f"# index load {time.perf_counter() - t0:.2f} s", file=sys.stderr)
    print("n_terms\treps\tnull_samples\tmean_s\tp95_s\tmax_s\tpeak_rss_mb")
    for n in [int(x) for x in args.sizes.split(",")]:
        rng = Mulberry32(fnv1a32(f"{args.seed}|{n}"))
        times = []
        for _ in range(args.reps):
            terms = synthetic_patient(eng.kb, n, rng)
            t = time.perf_counter()
            eng.analyze(terms, null_samples=args.null_samples)
            times.append(time.perf_counter() - t)
        rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024.0
        ns = args.null_samples if args.null_samples is not None else eng.settings()["null_samples"]
        print(f"{n}\t{args.reps}\t{ns}\t{np.mean(times):.3f}\t{np.percentile(times, 95):.3f}\t{max(times):.3f}\t{rss:.0f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
