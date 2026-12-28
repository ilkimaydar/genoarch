"""Demonstration command line: `python -m genoarch_phenotyping [--index PATH] [--accept HP:...] [--rank] "clinical text"`.

Runs 1a on the text, 1b on its terms (plus any `--term HP:... [--excluded]`), and prints the s1a and s1b blocks as JSON. With `--rank` it also
ranks with the repository's engine and prints the 1d verdict, which is `GATE_NOT_CALIBRATED` because no calibration run exists yet. Text is read
from the argument only; nothing is stored and nothing leaves the machine. Research use only; no clinical accuracy claim.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Optional, Sequence

from . import Finding, Gate, LexicalProposer, Normaliser, findings_from_s1a, ranking_from_analysis


def _default_index() -> Path:
    return Path(__file__).resolve().parents[3] / "web" / "data" / "index.json.gz"


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Run the demonstration; returns the exit status."""
    parser = argparse.ArgumentParser(prog="python -m genoarch_phenotyping", description=__doc__)
    parser.add_argument("text", nargs="?", default="", help="clinical text (synthetic or your own; it is not stored or sent anywhere)")
    parser.add_argument("--index", type=Path, default=_default_index(), help="the Genoarch index (default: web/data/index.json.gz of the checkout)")
    parser.add_argument("--term", action="append", default=[], metavar="HP:ID", help="a typed HPO term (repeatable)")
    parser.add_argument("--excluded", action="store_true", help="mark the typed terms as excluded")
    parser.add_argument("--accept", action="append", default=[], metavar="HP:ID", help="accept a term held for review (repeatable)")
    parser.add_argument("--rank", action="store_true", help="also rank with the engine and print the 1d verdict")
    args = parser.parse_args(argv)
    if not args.index.exists():
        print(f"index not found: {args.index} (build it with `make index`)", file=sys.stderr)
        return 2
    from genoarch_core.engine import Engine
    from genoarch_core.index_io import read_index

    engine = Engine(read_index(args.index), {})
    proposer = LexicalProposer.from_kb(engine.kb)
    s1a = proposer.propose(args.text, n_user_terms=len(args.term)) if args.text else None
    findings = (findings_from_s1a(s1a) if s1a else []) + [Finding(t, excluded=args.excluded) for t in args.term]
    s1b = Normaliser(engine).normalise(findings, accepted=args.accept)
    out: dict = {"s1b": s1b.to_dict()}
    if s1a is not None:
        out = {"s1a": s1a.to_dict(), **out}
    if args.rank:
        ranking = None
        if s1b.present and s1b.abstain is None:
            ranking = ranking_from_analysis(engine.analyze(s1b.present, s1b.absent, top_k=engine.kb.n_diseases, n_next=3, parts=("rank", "next")))
        out["s1d"] = Gate().decide(s1b, s1a=s1a, ranking=ranking, alpha=0.1).to_dict()
    print(json.dumps(out, indent=2, sort_keys=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
