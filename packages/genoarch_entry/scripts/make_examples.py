"""Regenerate the SYNTHETIC example inputs and golden outputs of genoarch_entry from the shipped code and the synthetic records of genoarch_gov.

    python scripts/make_examples.py          # writes examples/*.json and examples/golden/*.txt
    python scripts/make_examples.py --check  # exits 1 if a committed file differs from what the code produces

The inputs are generated, not typed, so a change in a sibling package or in this one shows up as a diff to review. No clock, network or random value is used.
"""

import json
import sys
from pathlib import Path

PACKAGE = Path(__file__).resolve().parent.parent
for name in ("genoarch_schema", "genoarch_gov", "genoarch_prov", "genoarch_connectors", "genoarch_entry"):
    sys.path.insert(0, str(PACKAGE.parent / name) if name != "genoarch_entry" else str(PACKAGE))

from genoarch_entry.cli import consent_report, question_report  # noqa: E402
from genoarch_entry.synth import EXAMPLE_MARKER, HEADER, consent_scenario  # noqa: E402

GOV_BASE = PACKAGE.parent / "genoarch_gov" / "examples" / "sf1_cgr" / "cgr_c1_deidentified.synthetic.json"
FIXTURES = PACKAGE / "tests" / "fixtures"


def build() -> dict:
    cases = json.loads((FIXTURES / "question_cases.synthetic.json").read_text(encoding="utf-8"))
    allow = json.loads((FIXTURES / "question_allowlist.synthetic.json").read_text(encoding="utf-8"))
    question_input = {
        "example_marker": EXAMPLE_MARKER,
        "header": HEADER,
        "note": (
            "F1b. One invented question (identifiers outside the live HGNC, MONDO and ORPHA ranges). "
            "The gate records read NOT_RUN, so an outside user could not ask for step 11."
        ),
        "audience": "owner",
        "gate_records": allow["gate_records_example_now"],
        "allowlist": {k: allow[k] for k in ("version", "stages", "never_listed")},
        "question": cases["valid"],
    }
    consent_input = consent_scenario(json.loads(GOV_BASE.read_text(encoding="utf-8")))
    files = {
        "examples/question_run.input.synthetic.json": json.dumps(question_input, indent=2, sort_keys=True) + "\n",
        "examples/consent_run.input.synthetic.json": json.dumps(consent_input, indent=2, sort_keys=True) + "\n",
        "examples/golden/question_run.out.txt": "\n".join(question_report(question_input)) + "\n",
        "examples/golden/question_run_purpose.out.txt": "\n".join(question_report(question_input, owner_flag=True)) + "\n",
        "examples/golden/consent_withdrawn.out.txt": "\n".join(consent_report(consent_input, "withdrawn", "human_admin", None)) + "\n",
        "examples/golden/consent_scope_sharing.out.txt": "\n".join(consent_report(consent_input, "scope_sharing", "human_admin", None)) + "\n",
        "examples/golden/consent_script_refused.out.txt": "\n".join(consent_report(consent_input, "withdrawn", "script", None)) + "\n",
    }
    return files


def main(argv: list) -> int:
    files = build()
    check = "--check" in argv
    changed = []
    for rel, text in files.items():
        path = PACKAGE / rel
        if check:
            if not path.exists() or path.read_text(encoding="utf-8") != text:
                changed.append(rel)
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8", newline="\n")
    if check:
        for rel in changed:
            print("differs: " + rel)
        return 1 if changed else 0
    print("wrote %d files" % len(files))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
