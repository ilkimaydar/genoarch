"""Regenerate the shipped examples and their golden outputs (a development tool; the tests read only the shipped files).

    python examples/make_examples.py [--spec-dir /path/to/plan/stages]

Without `--spec-dir` the spec copies are left as they are and only the golden files are rebuilt. The spec copies are byte copies of the synthetic example
inputs next to the specification (S05_examples, SB5_examples); they keep their own SYNTHETIC headers and are never edited. Files written here carry the header
"SYNTHETIC, not a real person". Rerunning changes nothing unless the code changed.
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PKG = HERE.parent
ROOT = PKG.parents[1]
for entry in (PKG, ROOT / "core", *(PKG.parent / n for n in ("genoarch_schema", "genoarch_phenotyping", "genoarch_interop", "genoarch_prov", "genoarch_dag"))):
    sys.path.insert(0, str(entry))

from genoarch_reconcile.__main__ import check_examples, read_json, render, run_reconcile  # noqa: E402
from genoarch_reconcile._base import dump  # noqa: E402
from genoarch_reconcile.assay import run_6a  # noqa: E402
from genoarch_reconcile.models_sb5 import S5aInput, S5bInput, S6aInput  # noqa: E402
from genoarch_reconcile.nextbest import rank_candidates  # noqa: E402
from genoarch_reconcile.ontology import OntologyView  # noqa: E402
from genoarch_reconcile.reverse import build_checklist  # noqa: E402

LABEL = "SYNTHETIC, not a real person. Invented numbers, placeholder coordinates and identifiers (prefix SYNTH / SYNTHG). Not a calibrated result."
PINS = {"hpo_release": "v2026-09-01", "gencc_download": "SYNTH-2026-12-01", "mondo_release": "SYNTH-2026-11-01"}
COPIES = {  # example name here <- file next to the specification
    "s05_answered.input.json": "S05_examples/example_answered.input.json", "s05_abstained.input.json": "S05_examples/example_abstained.input.json",
    "5a.input.json": "SB5_examples/example_5a.input.json", "5b.input.json": "SB5_examples/example_5b.input.json",
    "6a.input.json": "SB5_examples/example_6a.input.json", "hpo_slice_v2026-09-01.json": "SB5_examples/hpo_slice_v2026-09-01.json",
}
SPEC_OUTPUTS = {  # spec outputs kept for the parity tests
    "example_answered.output.json": "S05_examples/example_answered.output.json", "example_abstained.output.json": "S05_examples/example_abstained.output.json",
    "example_5a.output.json": "SB5_examples/example_5a.output.json", "example_5b.output.json": "SB5_examples/example_5b.output.json",
    "example_6a.output.json": "SB5_examples/example_6a.output.json",
}

RESOURCES = {
    "_label": LABEL,
    "gene_disease": [{"gene": "FBN1", "disease_id": "OMIM:154700", "gencc_tier": None}, {"gene": "FBN1", "disease_id": "ORPHA:558", "gencc_tier": None},
                     {"gene": "SYNTHG2", "disease_id": "SYNTH:0002", "gencc_tier": None},
                     {"gene": "SYNTHG101", "disease_id": "SYNTH:0101", "gencc_tier": None},
                     {"gene": "SYNTHG102", "disease_id": "SYNTH:0102", "gencc_tier": None}],
    "mondo_crosswalk": {"OMIM:154700": "MONDO:0007947", "ORPHA:558": "MONDO:0007947"},
    "pins": PINS,
    "evidence_refs": {"phenotype": "prov_event:1042", "15-1000100-C-T": "prov_event:1043", "15-1000200-G-A": "prov_event:1043",
                      "1-2000300-T-C": "prov_event:1044", "7-100000100-C-T": "prov_event:2043", "2-200000200-G-A": "prov_event:2044"},
}
CERTIFICATE = {
    "_label": LABEL, "calibration_id": "SYNTH-CAL-0001", "status": "SYNTHETIC", "training_cutoff": "2026-11-01", "temperature": 2.0, "nota_offset": 0.0,
    "pins": PINS,
    "age_buckets": [{"label": "0-90d", "max_days": 90}, {"label": "91-365d", "max_days": 365}],
    "tau": [{"mode": m, "stratum": s, "alpha": 0.1, "age_bucket": "0-90d", "tau": t} for m, s, t in (
        ("phenotype_and_genotype", "standard", 0.78), ("phenotype_and_genotype", "unresolved_ancestry", 0.9), ("genotype_led", "standard", 0.85),
        ("phenotype_only", "standard", 0.9))],
    "stratum": "SYNTH-stratum", "n_cal": 500, "guarantee": "marginal",
}
WORKED = {
    "_label": LABEL, "case_id": "SYNTH-worked-0001", "knowledge_asof": "2026-12-23", "alpha": 0.1,
    "phenotype": {"ontology_release": "2026-09-01", "annotation_release": "2026-09-02", "calibration_run_id": "SYNTH-RUN-0001", "no_known_gene_mass": 0.05,
                  "open_world_p": 0.01, "verdict": "proceed",
                  "diseases": [{"id": "SYNTH:0101", "name": "Synthetic recessive disease A", "posterior": 0.3},
                               {"id": "SYNTH:0102", "name": "Synthetic dominant disease B", "posterior": 0.16},
                               {"id": "SYNTH:0103", "name": "Synthetic disease C", "posterior": 0.08}]},
    "variants": [{"id": "7-100000100-C-T", "gene": "SYNTHG101", "tier": "LP", "p_bayes": 0.9, "p_calibrated": None, "freq_state": "RARE_RESOLVED",
                  "clinvar_stars": 2, "vus_resolution": []},
                 {"id": "2-200000200-G-A", "gene": "SYNTHG102", "tier": "VUS", "p_bayes": 0.35, "p_calibrated": None, "freq_state": "UNRESOLVED_ANCESTRY",
                  "clinvar_stars": None, "vus_resolution": [{"evidence_code": "PS2/PM6", "info_gain_bits": 0.18, "p_reach_lp": 0.2}]}],
    "models": {}, "gene_moi": {"SYNTHG101": ["AR"], "SYNTHG102": ["AD"]},
}


def write(path: Path, doc: dict) -> None:
    path.write_text(json.dumps(doc, sort_keys=True, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def goldens() -> list[dict]:
    """Run every example and write its golden file; return the manifest rows."""
    rows = []
    res, cert = "s05_resources.synthetic.json", "s05_certificate.synthetic.json"
    for name, inp in (("s05_answered", "s05_answered.input.json"), ("s05_abstained", "s05_abstained.input.json"), ("worked_case", "worked_case.input.json")):
        got = run_reconcile(str(HERE / inp), str(HERE / res), str(HERE / cert))
        (HERE / "golden" / f"{name}.json").write_text(render(got), encoding="utf-8")
        rows.append({"id": name, "step": "reconcile", "args": {"input": inp, "resources": res, "certificate": cert}, "golden": f"golden/{name}.json"})
    ont = OntologyView.from_slice(read_json(HERE / "hpo_slice_v2026-09-01.json"))
    (HERE / "golden" / "5a.json").write_text(render(dump(build_checklist(S5aInput(**read_json(HERE / "5a.input.json")), ont))), encoding="utf-8")
    rows.append({"id": "5a", "step": "5a", "args": {"input": "5a.input.json", "ontology": "hpo_slice_v2026-09-01.json"}, "golden": "golden/5a.json"})
    (HERE / "golden" / "5b.json").write_text(render(dump(rank_candidates(S5bInput(**read_json(HERE / "5b.input.json"))))), encoding="utf-8")
    rows.append({"id": "5b", "step": "5b", "args": {"input": "5b.input.json"}, "golden": "golden/5b.json"})
    (HERE / "golden" / "6a.json").write_text(render(dump(run_6a(S6aInput(**read_json(HERE / "6a.input.json"))))), encoding="utf-8")
    rows.append({"id": "6a", "step": "6a", "args": {"input": "6a.input.json"}, "golden": "golden/6a.json"})
    return rows


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--spec-dir")
    args = parser.parse_args()
    (HERE / "golden").mkdir(exist_ok=True)
    if args.spec_dir:
        spec = Path(args.spec_dir)
        for mine, theirs in COPIES.items():
            shutil.copyfile(spec / theirs, HERE / mine)
        fixtures = PKG / "tests" / "fixtures" / "spec"
        fixtures.mkdir(parents=True, exist_ok=True)
        for mine, theirs in SPEC_OUTPUTS.items():
            shutil.copyfile(spec / theirs, fixtures / mine)
    write(HERE / "s05_resources.synthetic.json", RESOURCES)
    write(HERE / "s05_certificate.synthetic.json", CERTIFICATE)
    write(HERE / "worked_case.input.json", WORKED)
    write(HERE / "manifest.json", {"_label": LABEL, "examples": goldens()})
    return check_examples(HERE)


if __name__ == "__main__":
    sys.exit(main())
