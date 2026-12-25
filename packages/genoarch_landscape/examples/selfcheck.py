#!/usr/bin/env python3
"""Self-check of the SYNTHETIC S21 example: one PASS or FAIL line per gate and a SUMMARY line. Offline. Run: python3 -I examples/selfcheck.py

SYNTHETIC, not a real person: every disease, gene, count and identifier here is invented. Research use only. The wording lint named below is a STAND-IN
(eight phrase families and one negation rule); it is not the production wording guard and it is not a clinical-claim detector.
"""

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PACKAGES = HERE.parents[1]
for name in ("genoarch_schema", "genoarch_prov", "genoarch_dag", "genoarch_resources", "genoarch_connectors", "genoarch_dossier", "genoarch_landscape"):
    sys.path.insert(0, str(PACKAGES / name))
sys.dont_write_bytecode = True

from genoarch_landscape import cli, dated, evaluation, render, templates, verify  # noqa: E402

RESULTS = []


def gate(name, ok, detail=""):
    RESULTS.append(bool(ok))
    print(("PASS " if ok else "FAIL ") + name + ("" if ok else "  -> " + str(detail)[:200]))


def main():
    input_path, fixture_path = HERE / "s21_input.synthetic.json", HERE / "s21_replay_fixture.synthetic.json"
    labels = [json.loads(p.read_text(encoding="utf-8")).get("_label", "") for p in (input_path, fixture_path)]
    gate("example files carry a SYNTHETIC label", all(label.startswith("SYNTHETIC") for label in labels), labels)
    gate("input header says SYNTHETIC, not a real person", "SYNTHETIC, not a real person" in input_path.read_text(encoding="utf-8"))
    land, pop = cli.run_files(input_path, fixture_path)
    outputs = list(land.outputs) + list(pop.outputs)
    gate("three candidates and three targets were processed", len(land.outputs) == 3 and len(pop.outputs) == 3, (len(land.outputs), len(pop.outputs)))
    again = cli.run_files(input_path, fixture_path)
    gate("two runs give byte-identical output", cli.dump_run(land, pop) == cli.dump_run(*again))
    golden = (HERE / "golden" / "run.golden.json").read_text(encoding="utf-8")
    gate("run output equals the golden file byte for byte", cli.dump_run(land, pop) == golden)
    section = render.render_markdown(land, pop)
    gate(
        "rendered section equals the golden file",
        section + ("" if section.endswith("\n") else "\n") == (HERE / "golden" / "section.golden.md").read_text(encoding="utf-8"),
    )
    try:
        numbers = sum(len(dated.dated_numbers(o)) for o in outputs if o.status == "SUCCEEDED")
        gate("every number carries source, version, retrieval time and as-of date", numbers > 20, numbers)
    except dated.UndatedKnowledgeError as exc:
        gate("every number carries source, version, retrieval time and as-of date", False, exc)
    paths = [p for o in outputs for p in verify.forbidden_key_paths(o.to_plain())]
    gate("no variant, phenotype, age or case-id key anywhere in any output (whole tree walked)", not paths, paths)
    gate(
        "outbound queries use the closed key list and carry no case id or variant",
        not verify.audit_outbound(outputs, ["SYNTH-CASE-0001", "SYNTH-VAR-1", "SYNTH-VAR-2", "SYNTH-VAR-3"]),
    )
    gate(
        "stored values equal their recomputation from the components",
        not [f for o in land.outputs for f in verify.failed(verify.verify_landscape(o))]
        and not [f for o in pop.outputs for f in verify.failed(verify.verify_population(o))],
    )
    gate(
        "every user-facing sentence is a fixed template and ends with the research-use-only line (stand-in lint clean)",
        not evaluation.t5_wording(outputs),
        evaluation.t5_wording(outputs),
    )
    abstained = [o for o in land.outputs if o.status == "ABSTAINED"]
    gate(
        "the ambiguous candidate abstains and stops for review; no count is shown for it",
        len(abstained) == 1 and abstained[0].stop_rule.outcome == "stop_for_review" and abstained[0].trials is None,
    )
    gate("counts for the target population are labelled lower bounds", all(o.counts.lower_bound for o in pop.outputs))
    gate("the US-only banner is shown", land.banners == (templates.BANNER_US_ONLY,), land.banners)
    print(f"SUMMARY {sum(RESULTS)}/{len(RESULTS)} gates pass" + ("" if all(RESULTS) else "; FAILURES PRESENT"))
    return 0 if all(RESULTS) else 1


if __name__ == "__main__":
    sys.exit(main())
