"""Build the shipped demo-case folder: SYNTH-0001 is copied from the spec's example folder; the other cases are drawn here and run through the Step 1 engine.

Tool, not library: run it from the repository root with the repository's `core/` importable.
    PYTHONPATH=core:packages/genoarch_schema:packages/genoarch_qa:packages/genoarch_training python packages/genoarch_training/tools/make_demo_cases.py OUT_DIR

Selection effect, stated: the extra cases are the first draw (diseases in index order, seed 1 upwards) that met a stated engine condition, so the
condition is part of each case's `purpose`. No person reviewed them (`human_review.status` is none). Everything is SYNTHETIC; research use only.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from genoarch_core.engine import Engine
from genoarch_core.index_io import read_index
from genoarch_training.democase import parse_demo_case
from genoarch_training.generator import IndexProfiles, build_envelope, check_source_allowed, load_index
from genoarch_training.manifest import DemoManifest, ManifestCase, digest_of, expectation_from_output, new_case_entry, with_expectation, write_manifest
from genoarch_training.policy import load_policy
from genoarch_training.step1 import SPEC, STAGE, project_step1, step1_field_rules

MAX_DRAWS = 40


def main(out: Path, repo: Path) -> int:
    policy = load_policy()
    data = repo / "web" / "data"
    index = load_index(data / "index.json.gz")
    source = IndexProfiles(index)
    engine = Engine(read_index(str(data / "index.json.gz")), json.loads((data / "calibration.json").read_text(encoding="utf-8")))
    shipped = Path(__file__).resolve().parents[1] / "genoarch_training" / "demo_cases"
    first = json.loads((shipped / "demo_case_SYNTH-0001.synthetic.json").read_text(encoding="utf-8"))
    corpus = {first["case_id"]: first["case_spec"]["present_phenotypes"]}
    wanted = [
        (
            "SYNTH-0002",
            "the source disease is ranked first and the open-world check does not abstain (a clear case)",
            lambda out_: (
                bool(out_["source_disease_ranks_same_name_ids"])
                and min(out_["source_disease_ranks_same_name_ids"].values()) == 1
                and out_["uncertainty"]["open_world"]["abstain"] is False
            ),
        ),
        (
            "SYNTH-0003",
            "the open-world check of the Step 1 engine abstains (an abstaining case)",
            lambda out_: out_["uncertainty"]["open_world"]["abstain"] is True,
        ),
    ]
    candidates = []
    for did in source.disease_ids():
        if not did.startswith("ORPHA:"):
            continue
        try:
            check_source_allowed(source.profile(did), policy)
        except ValueError:
            continue
        candidates.append(did)
    made: dict[str, tuple[dict, dict, str]] = {}
    for number_id, condition, test in wanted:
        number = int(number_id.split("-")[1])
        found = None
        tried = 0
        for did in candidates[:MAX_DRAWS]:
            tried += 1
            env = build_envelope(source, did, 1, number, policy, corpus=corpus)
            if not env["overlap_check"]["passed"]:
                continue
            case = parse_demo_case(env)
            result = engine.analyze(case.case_spec.present_phenotypes, absent=case.case_spec.absent_phenotypes)
            projected = project_step1(result, env, index.get("meta"))
            if test(projected):
                env["generator"]["human_review"] = {
                    "status": "none",
                    "seed_choice": f"first draw in index order at seed 1 for which {condition}; {tried} draws tried for this case",
                }
                found = (env, projected)
                break
        if found is None:
            print(f"no draw met the condition for {number_id}: {condition}", file=sys.stderr)
            continue
        made[number_id] = (found[0], found[1], condition)
        corpus[number_id] = found[0]["case_spec"]["present_phenotypes"]
    out.mkdir(parents=True, exist_ok=True)
    cases = [
        ManifestCase(
            case_id="SYNTH-0001",
            kind="A_profile_sample",
            purpose="the spec's worked example: a Marfan-like picture whose source disease is ranked third (an ambiguous case)",
            case_file="demo_case_SYNTH-0001.synthetic.json",
            case_file_digest=digest_of(first),
            spec_hash=first["spec_hash"],
            review=first["generator"]["human_review"]["status"],
        )
    ]
    manifest = DemoManifest(
        **{
            "_label": (
                "SYNTHETIC demo-case manifest of genoarch_training. Every case is invented from disease-level annotations; none is a person. Research use only."
            ),
            "manifest_version": "1",
            "synthetic_marker": "SYNTHETIC",
            "cases": cases,
        }
    )
    (out / "demo_case_SYNTH-0001.synthetic.json").write_text((shipped / "demo_case_SYNTH-0001.synthetic.json").read_text(encoding="utf-8"), encoding="utf-8")
    expected_first = json.loads((shipped / "demo_case_SYNTH-0001.expected_step1.json").read_text(encoding="utf-8"))
    (out / "demo_case_SYNTH-0001.expected_step1.json").write_text(
        (shipped / "demo_case_SYNTH-0001.expected_step1.json").read_text(encoding="utf-8"), encoding="utf-8"
    )
    manifest = with_expectation(
        manifest,
        "SYNTH-0001",
        expectation_from_output("SYNTH-0001", STAGE, SPEC, expected_first, "demo_case_SYNTH-0001.expected_step1.json", step1_field_rules()),
    )
    for number_id, (env, projected, condition) in sorted(made.items()):
        name = f"demo_case_{number_id}.synthetic.json"
        exp_name = f"demo_case_{number_id}.expected_step1.json"
        (out / name).write_text(json.dumps(env, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        (out / exp_name).write_text(json.dumps(projected, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        case = parse_demo_case(env)
        entry = new_case_entry(case, name, f"Step 1 demo: {condition}", env["generator"]["human_review"]["status"])
        manifest = manifest.model_copy(update={"cases": [*manifest.cases, entry]})
        manifest = with_expectation(manifest, number_id, expectation_from_output(number_id, STAGE, SPEC, projected, exp_name, step1_field_rules()))
    write_manifest(manifest, out)
    print("wrote", len(manifest.cases), "cases to", out)
    return 0


if __name__ == "__main__":
    repo_root = Path(__file__).resolve().parents[3]
    sys.exit(main(Path(sys.argv[1]), repo_root))
