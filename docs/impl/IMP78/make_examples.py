#!/usr/bin/env python3
"""IMP78: build the SYNTHETIC example files of the two static pages and embed the demo data in the page scripts.

Research use only. Nothing here reads a network or a real person's data. Three modes (any combination):

  --from-spec DIR   copy the examples of the specifications SX3 and SB4 (DIR holds the two example folders) into docs/impl/IMP78/examples/, adding the
                    top-level field `synthetic_notice`; the `lint` block (seeded wording positives for another task) and the free-text note lists are left out.
  --embed           write the demo data into web/js/limits.js and web/js/curation.js between their EXAMPLE_DATA markers.
  --check           compare the two script blocks with what --embed would write; exit 1 on a difference (a test runs this).

The examples are copies: the originals in the specification folders are never edited.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

DOCS = Path(__file__).resolve().parent
ROOT = DOCS.parents[2]
EXAMPLES = DOCS / "examples"
NOTICE = "SYNTHETIC, not a real person"
BEGIN = "/* EXAMPLE_DATA_BEGIN"
END = "/* EXAMPLE_DATA_END */"
LIMITS_INPUT = "17f_input.synthetic.json"
OUTPUTS = ["17f_view.synthetic.json", "17f_view_nocard.synthetic.json", "17f_view_refused.synthetic.json"]
CURATION = "curation_events.synthetic.json"
CURATION_KEEP = ["_synthetic", "_note", "base_points", "reason_codes", "items", "events", "replay_expect", "it3_changed_sha256"]
TARGETS = {
    ROOT / "web" / "js" / "limits.js": (LIMITS_INPUT, "EXAMPLE_INPUT"),
    ROOT / "web" / "js" / "curation.js": (CURATION, "EXAMPLE_DATA"),
}


def dump(obj: dict) -> str:
    return json.dumps(obj, indent=1, ensure_ascii=True) + "\n"


def with_notice(obj: dict) -> dict:
    return {"synthetic_notice": NOTICE, **{k: v for k, v in obj.items() if k != "synthetic_notice"}}


def copy_from_spec(spec: Path) -> list[str]:
    EXAMPLES.mkdir(parents=True, exist_ok=True)
    wrote = []
    sx3, sb4 = spec / "SX3_examples", spec / "SB4_examples"
    src = json.loads((sx3 / LIMITS_INPUT).read_text(encoding="utf-8"))
    src.pop("lint", None)
    (EXAMPLES / LIMITS_INPUT).write_text(dump(with_notice(src)), encoding="utf-8")
    wrote.append(LIMITS_INPUT)
    for name in OUTPUTS:
        out = json.loads((sx3 / name).read_text(encoding="utf-8"))
        (EXAMPLES / name).write_text(dump(with_notice(out)), encoding="utf-8")
        wrote.append(name)
    ev = json.loads((sb4 / "sb4_4g_events.json").read_text(encoding="utf-8"))
    (EXAMPLES / CURATION).write_text(dump(with_notice({k: ev[k] for k in CURATION_KEEP})), encoding="utf-8")
    wrote.append(CURATION)
    return wrote


def block(name: str, source: str, const: str) -> str:
    data = json.loads((EXAMPLES / name).read_text(encoding="utf-8"))
    body = json.dumps(data, ensure_ascii=True, separators=(",", ":")).replace("</", "<\\/")
    return (f"  {BEGIN} (written by docs/impl/IMP78/make_examples.py from docs/impl/IMP78/examples/{name}; a test compares them) */\n"
            f"  const {const} = {body};\n  {END}")


def embedded(path: Path) -> str:
    name, const = TARGETS[path]
    text = path.read_text(encoding="utf-8")
    start, end = text.index("  " + BEGIN), text.index(END) + len(END)
    return text[:start] + block(name, path.name, const) + text[end:]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--from-spec", metavar="DIR")
    ap.add_argument("--embed", action="store_true")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args(argv)
    if args.from_spec:
        print("wrote", ", ".join(copy_from_spec(Path(args.from_spec))))
    status = 0
    for path in TARGETS:
        new = embedded(path)
        if args.embed:
            path.write_text(new, encoding="utf-8")
            print("embedded into", path.relative_to(ROOT).as_posix())
        elif args.check and new != path.read_text(encoding="utf-8"):
            print("differs:", path.relative_to(ROOT).as_posix())
            status = 1
    if not (args.from_spec or args.embed or args.check):
        ap.print_help()
    return status


if __name__ == "__main__":
    sys.exit(main())
