"""Command line of the package: `profile`, `exposure`, `settings` and `gates`. Every command reads files named on the command line, prints JSON with sorted keys
and makes no network call. Outward steps stay drafts: nothing is sent anywhere.
"""

import argparse
import json
import sys
from typing import Any, Dict, List, Optional

from . import defaults, exposure, gates, profile
from .defaults import Settings


def _load(path: str) -> Dict[str, Any]:
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def _print(obj: Any) -> None:
    sys.stdout.write(json.dumps(obj, indent=1, sort_keys=True, ensure_ascii=False) + "\n")


def _settings(args: argparse.Namespace) -> Settings:
    return Settings(share_alike_panel=bool(getattr(args, "share_alike_panel", False)), prediction_lane=bool(getattr(args, "prediction_lane", False)))


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(prog="genoarch_compounds_ext", description="Compound review sub-steps, research use only; offline.")
    sub = parser.add_subparsers(dest="command", required=True)
    p12b = sub.add_parser("profile", help="12b profile from an activity table file")
    p12b.add_argument("input")
    p12b.add_argument("--as-of")
    p12b.add_argument("--retrieved", required=True)
    p12b.add_argument("--share-alike-panel", action="store_true", help="turn the share-alike lane on (decision S11-D1; default off)")
    for name in ("exposure14a", "exposure12a"):
        pe = sub.add_parser(name, help=f"{name[-3:]} exposure view from an exposure input file")
        pe.add_argument("input")
        pe.add_argument("--as-of")
        pe.add_argument("--label-snapshot", required=True)
        pe.add_argument("--chembl-release", required=True)
        pe.add_argument("--retrieved", required=True)
        pe.add_argument("--share-alike-panel", action="store_true")
        pe.add_argument("--prediction-lane", action="store_true", help="read a supplied prediction table (decision SB10-D5; default off)")
    sub.add_parser("settings", help="list the owner decisions and their defaults")
    pg = sub.add_parser("gates", help="run the gate rows on fixture files")
    pg.add_argument("--admission")
    pg.add_argument("--known-bad")
    pg.add_argument("--outputs", required=True)
    args = parser.parse_args(argv)
    if args.command == "settings":
        _print(defaults.describe())
        return 0
    if args.command == "profile":
        inp = profile.validate_input(_load(args.input))
        _print(profile.build_profile(inp, sorted(inp.activities), settings=_settings(args), as_of=args.as_of, retrieved=args.retrieved))
        return 0
    if args.command in ("exposure14a", "exposure12a"):
        doc = _load(args.input)
        inp = exposure.ExposureInput.model_validate(doc)
        pins = {"label_snapshot": args.label_snapshot, "chembl_release": args.chembl_release, "retrieved": args.retrieved}
        build = exposure.build_14a if args.command == "exposure14a" else exposure.build_12a
        _print(build(inp, sorted(inp.compounds), pins=pins, asof=args.as_of, settings=_settings(args)))
        return 0
    outputs = _load(args.outputs)
    result = gates.run_gates(
        _load(args.admission) if args.admission else None, _load(args.known_bad) if args.known_bad else None, outputs.get("outputs", outputs)
    )
    _print(result)
    return 1 if result["release_decision"] == "HOLD" else 0
