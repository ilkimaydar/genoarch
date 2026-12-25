"""A tiny invented spec directory with stand-ins for the example folders the T1 runner reads. Nothing here is copied from the real specs."""
from __future__ import annotations

from pathlib import Path

S04 = '''
C = 350.0
BANDS = {"X": [(None, 0.0, -1), (0.1, None, 1)]}
def lr(points): return {1: 2.0797, 2: 4.3253, 4: 18.7083, 8: 350.0}.get(points, 1.0)
def posterior(points): return float(points)
def tier_from_points(points): return "T6" if points == 6 else "T" + str(points)
def tier_from_posterior(p): return "T" + str(int(p))
def band_points(score, bands):
    for lo, hi, pts in bands:
        if (lo is None or score >= lo) and (hi is None or score <= hi):
            return pts
    return 0
'''
S04_BAD = S04.replace('return "T6" if points == 6 else "T" + str(points)', 'return "TX" if points in (6, 7) else "T" + str(points)')

S03 = '''
UNKNOWN_REQUIRED = ("afr", "amr", "eas", "mid", "nfe", "sas")
def an_required(t): return int(3 / t)
def exact_error_rates(an, t): return (0.0498, 0.0462)
def classify(groups, weights, t):
    need = an_required(t)
    short = {g: max(0, need - groups.get(g, (0, 0))[1]) for g in UNKNOWN_REQUIRED}
    state = "UNRESOLVED_ANCESTRY" if any(short.values()) else "RARE_RESOLVED"
    return {"state": state, "alleles_short": short}
'''
S03_BAD = S03.replace('state = "UNRESOLVED_ANCESTRY" if any(short.values()) else "RARE_RESOLVED"', 'state = "RARE_RESOLVED"')
S03_OVER = S03.replace("return (0.0498, 0.0462)", "return (0.0498, 0.051)")

S14_OK = 'import sys\nfor n in range(5):\n    print("PASS check", n)\nprint()\nprint("ALL CHECKS PASSED")\n'
S14_BAD = 'import sys\nprint("PASS one")\nprint("FAIL two")\nsys.exit(1)\n'
WRITES = 'open("scratch.txt", "w").write("x")\nprint("PASS wrote")\nprint("ALL CHECKS PASSED")\n'

S15_WORDING = ('print("core positives: pre-repair rules refused 1 of 13; repaired lint refused 13 of 13")\n'
               'print("core negatives: pre-repair rules refused 1 of 3; repaired lint refused 0 of 3")\n'
               'print("extended positives: pre-repair 1 of 19; repaired 19 of 19")\n'
               'print("extended negatives: pre-repair 2 of 16; repaired 0 of 16")\n'
               'print("61 of 61 wording checks behaved as specified")\n')
S15_WORDING_BAD = S15_WORDING.replace("repaired lint refused 13 of 13", "repaired lint refused 12 of 13")
S15_CHECKS = 'print("55 of 55 checks behaved as specified")\n'

S13 = 'print("PASS something")\nprint("0 failure(s)")\n'


def build(root: Path, *, s04: str = S04, s03: str = S03, s14: str = S14_OK, s15w: str = S15_WORDING) -> Path:
    """Write the stand-in folders under `root` and return it."""
    for folder, files in {"S03_examples": {"frequency_rule.py": s03}, "S04_examples": {"s04_reference.py": s04},
                          "S13_examples": {"validate_examples.py": S13}, "S14_examples": {"validate_examples.py": s14},
                          "S15_examples": {"s15_wording_checks.py": s15w, "s15_checks.py": S15_CHECKS}}.items():
        (root / folder).mkdir(parents=True, exist_ok=True)
        for name, text in files.items():
            (root / folder / name).write_text(text, encoding="utf-8")
    return root
