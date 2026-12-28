"""Write the worked-example inputs under `examples/` (SYNTHETIC; the goldens next to them are the printed output of the commands in the README).

python packages/genoarch_training/tools/make_examples.py
"""

from __future__ import annotations

import copy
import json
from pathlib import Path

PKG = Path(__file__).resolve().parents[1]
DEMO = PKG / "genoarch_training" / "demo_cases"
OUT = PKG / "examples"


def dump(path: Path, obj: object) -> None:
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def stage_outputs() -> dict:
    out: dict = {
        "_label": "SYNTHETIC, not a real person. Stage outputs for the genoarch_training worked example: SYNTH-0001 equals its expectation, SYNTH-0002 has two "
        "ids swapped and one value moved far, SYNTH-0003 has one value moved inside the tolerance. Research use only."
    }
    for n in ("0001", "0002", "0003"):
        out[f"SYNTH-{n}.phenotype_rank"] = json.loads((DEMO / f"demo_case_SYNTH-{n}.expected_step1.json").read_text(encoding="utf-8"))
    drifted = out["SYNTH-0002.phenotype_rank"]
    first, second = drifted["top5"][0], drifted["top5"][1]
    first["id"], second["id"] = second["id"], first["id"]
    first["posterior"] = round(first["posterior"] + 0.01, 4)
    out["SYNTH-0003.phenotype_rank"]["uncertainty"]["top1_posterior"] = round(out["SYNTH-0003.phenotype_rank"]["uncertainty"]["top1_posterior"] + 0.0001, 4)
    return out


def toy_registry() -> dict:
    def stage(name: str, step: str, inputs: list, outputs: list, resources: list) -> dict:
        return {
            "name": name,
            "step": step,
            "tier": "t1_cpu",
            "resources": resources,
            "typical_cost": "0 credits (invented)",
            "version": "1.0.0",
            "inputs": inputs,
            "outputs": outputs,
            "failure_classes": ["abstained: no_evidence_found (invented)", "failed: infrastructure (invented)"],
            "validation_evidence": ["Checked only on invented inputs by the package tests; no accuracy is claimed."],
            "licences": [{"resource": r, "licence": "SYNTHETIC licence text for " + r} for r in resources],
            "version_history": ["1.0.0: invented first version"],
            "limitations": ["Invented stage: it exists only to show the card layout."],
            "ai_use_disclosure": "This card was written by an AI agent from invented data; a person has not reviewed it.",
            "synthetic": True,
            "no_external_resources": not resources,
        }

    return {
        "_label": (
            "SYNTHETIC, not a real person. Three invented stages with every card field filled, for the genoarch_training worked example. Research use only."
        ),
        "source": "invented for the worked example",
        "stages": [
            stage("toy_rank", "1", ["case_terms"], ["ranked_list"], ["synthetic_release_db"]),
            stage("toy_filter", "2", ["ranked_list"], ["filtered_list"], []),
            stage("toy_report", "3", ["filtered_list"], ["report"], ["synthetic_release_db"]),
        ],
    }


def run_record() -> dict:
    pins = []
    for name, mode, sha in (
        ("synthetic_release_db", "exact", "a" * 64),
        ("synthetic_dated_archive", "approximate", "b" * 64),
        ("synthetic_live_api_expired", "refused", None),
    ):
        pins.append(
            {
                "artifact_retained": sha is not None,
                "asof_mode": mode,
                "licence_class": "B" if sha else None,
                "pin": f"synthetic-{name}",
                "pin_kind": "release_tag",
                "resource": name,
                "retrieved": "2026-12-23",
                "sha256": sha,
                "url": f"https://example.invalid/udp-synthetic/{name}",
            }
        )
    return {
        "label": "SYNTHETIC, not a real person. A trimmed run record with invented resources, for the genoarch_training worked example.",
        "run_id": "run_synthetic0001",
        "status": "PARTIAL",
        "request": {
            "case_ref": "SYN-CASE-0001",
            "governance_id": "SYN-GOV-0001",
            "knowledge_asof": "2026-11-30",
            "case_input_hashes": {"case_summary": "c" * 64},
        },
        "resource_pins": pins,
        "stage_runs": [
            {"stage": "toy_rank", "status": "SUCCEEDED"},
            {"stage": "toy_filter", "status": "ABSTAINED"},
            {"stage": "toy_report", "status": "SUCCEEDED"},
        ],
    }


def citations() -> dict:
    return {
        "_label": "SYNTHETIC, not a real person. One invented citation record for the genoarch_training worked example. Research use only.",
        "entries": [
            {
                "resource": "synthetic_release_db",
                "citation": "SYNTHETIC citation: Invented Authors. An invented database. No year, no journal.",
                "attribution_statement": "SYNTHETIC statement: this product uses an invented database.",
                "terms": "SYNTHETIC terms: attribution only",
            }
        ],
    }


def main() -> None:
    OUT.mkdir(exist_ok=True)
    dump(OUT / "stage_outputs.synthetic.json", stage_outputs())
    dump(OUT / "registry.synthetic.json", toy_registry())
    dump(OUT / "run_record.synthetic.json", run_record())
    dump(OUT / "citations.synthetic.json", citations())
    assert copy.deepcopy(1) == 1


if __name__ == "__main__":
    main()
