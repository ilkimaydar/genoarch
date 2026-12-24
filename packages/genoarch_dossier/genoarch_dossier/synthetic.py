"""Synthetic dossier inputs built from the stage examples of the plan (S01 to S16). SYNTHETIC: every name, identifier, number and date is invented.

Three inputs: `full_reported` (every stage reported), `abstained_ranking` (the gene ranking abstained and the steps that depend on it did not run)
and `denied_stage` (the routing stage was denied for a missing consent and the translation package did not run). Rows are simplified from the stage
examples named in `BUILT_FROM`; messages quoted from an example keep its wording, and each number a message quotes is a field of `statistic`.
Run `python -m genoarch_dossier.synthetic --out DIR` to write the three input files; the tests compare them with the committed copies.
"""

from __future__ import annotations

import argparse
import copy
from pathlib import Path
from typing import Any, Optional, Sequence

from .canonical import pretty_json

ASOF = "2026-12-23"
LABEL = (
    "SYNTHETIC EXAMPLE. Every name, identifier, number and date in this document is invented for testing; none is engine output or real data. "
    "It describes no real person and no real case."
)
BUILT_FROM = [
    "S01_examples/S01_worked_example.synthetic.json",
    "S02_examples/S02_worked_example.synthetic.json",
    "S03_examples/synthetic_trio_output.json",
    "S04_examples/example_output.json",
    "S05_examples/example_answered.output.json",
    "S06_examples/S06_worked_example.synthetic.json",
    "S07_examples (skeleton outputs)",
    "S08_examples/example_denied.output.json",
    "S09_examples/S09_worked_example.synthetic.json",
    "S10_examples/example_answered.synthetic.json",
    "S11_examples/s11_fixture.synthetic.json",
    "S12_examples/S12_worked_example.synthetic.json",
    "S13_examples/S13_worked_example.synthetic.json",
    "S14_examples/S14_worked_example.synthetic.json",
    "S15_examples/S15_dossier.synthetic.json",
    "S16_examples/example_input.json",
    "S17_examples/s17_input.synthetic.json",
]


def _pin(pin_id: str, resource: str, label: str, kind: str, published: str, licence: str, digest: Optional[str] = None) -> dict:
    pin = {
        "pin_id": pin_id,
        "resource": resource,
        "version_label": label,
        "version_kind": kind,
        "published_at": published,
        "retrieved_at": ASOF,
        "licence_class": licence,
        "attribution": f"SYNTHETIC attribution for {resource}; a real run copies the registry's attribution text here without change.",
    }
    if digest:
        pin["digest"] = digest
    return pin


PINS = [
    _pin("pin-hpo", "Human Phenotype Ontology", "v2026-09-01", "declared", "2026-09-01", "A"),
    _pin("pin-hpoa", "HPO annotations", "2026-09-02", "observed_date", "2026-09-02", "A"),
    _pin("pin-freq", "Population frequency table (SYNTHETIC)", "synthetic-2026-12", "declared", "2026-12-01", "B"),
    _pin("pin-ot", "Open Targets Platform (SYNTHETIC pin)", "26.09", "declared", "2026-09-24", "A"),
    _pin("pin-clingen", "ClinGen dosage sensitivity (SYNTHETIC pin)", "2026-12-23", "observed_date", ASOF, "A"),
    _pin("pin-gwas", "GWAS Catalog (SYNTHETIC pin)", "2026-12-23", "observed_date", ASOF, "A"),
    _pin("pin-gtex", "GTEx (licence class D: id only, never cited by a row)", "gtex_v8", "declared", "2026-06-01", "D"),
    _pin("pin-struct", "Structure repository (SYNTHETIC pin)", "synthetic-2026-12", "declared", "2026-12-01", "A"),
    _pin("pin-compounds", "Compound activity database (SYNTHETIC pin)", "synthetic-2026-12", "declared", "2026-12-01", "B", "sha256:" + "ab" * 32),
]


def row(
    label: str,
    value: Any,
    source: str,
    *,
    unit: Optional[str] = None,
    basis: str = "reported_by_source",
    pin: Optional[str] = None,
    note: Optional[str] = None,
    prov: Optional[list] = None,
    as_of: str = ASOF,
) -> dict:
    """One evidence row dict."""
    out: dict = {"label": label, "value": value, "source": source, "as_of": as_of, "basis": basis}
    for key, item in (("unit", unit), ("pin", pin), ("note", note), ("prov", prov)):
        if item is not None:
            out[key] = item
    return out


def gap(kind: str, code: str, detail: str, resolves: Optional[list] = None, *, blocked_by: Optional[list] = None, statistic: Optional[dict] = None) -> dict:
    """One gap dict; `resolves` is a list of action texts."""
    out: dict = {"kind": kind, "code": code, "detail": detail}
    if resolves:
        out["resolves_with"] = [{"action": text} for text in resolves]
    if blocked_by:
        out["blocked_by"] = blocked_by
    if statistic:
        out["statistic"] = statistic
    return out


def step(
    stage: str,
    status: str = "SUCCEEDED",
    summary: Optional[str] = None,
    *,
    rows: Optional[list] = None,
    gaps: Optional[list] = None,
    limits: Optional[list] = None,
    model: Optional[str] = None,
    guarantee: Optional[str] = None,
    pins: Optional[list] = None,
) -> dict:
    """One stage result dict."""
    out: dict = {"stage": stage, "status": status}
    for key, item in (
        ("summary", summary),
        ("rows", rows),
        ("gaps", gaps),
        ("limits", limits),
        ("model_version", model),
        ("guarantee", guarantee),
        ("pins", pins),
    ):
        if item:
            out[key] = item
    out["prov"] = [f"ledger:{stage}"]
    return out


def blocked(stage: str, upstream: str, status: str = "BLOCKED") -> dict:
    """A step that did not run because the step it depends on gave no answer."""
    detail = f"This step did not run because {upstream}, which it depends on, gave no answer."
    return step(stage, status, gaps=[gap("not_run", "upstream_no_answer", detail, blocked_by=[upstream])])


def _reported_steps() -> dict:
    """The sixteen reported stage results of the full dossier, keyed by stage."""
    s = {}
    s["S01"] = step(
        "S01",
        summary=(
            "Phenotype terms were extracted and mapped, and diseases and genes were ranked by phenotype "
            "similarity. The ranking is for hypothesis generation only."
        ),
        rows=[
            row("Leading disease SYNTH:D1, posterior", 0.41, "Phenotype ranker (SYNTHETIC)", unit="probability", basis="uncalibrated"),
            row("Leading gene GENE_A, posterior", 0.47, "Phenotype ranker (SYNTHETIC)", unit="probability", basis="uncalibrated"),
            row("Second gene GENE_B, posterior", 0.19, "Phenotype ranker (SYNTHETIC)", unit="probability", basis="uncalibrated"),
            row(
                "Candidate diseases kept in the answer set at the stated error budget",
                4,
                "Phenotype ranker (SYNTHETIC)",
                unit="diseases",
                basis="calibrated_stratum",
            ),
        ],
        gaps=[gap("limit", "RELEASES_BEHIND", "Ontology releases behind the newest known release: 1.", statistic={"releases_behind": 1})],
        limits=["The order depends on the phenotype terms supplied; a missing term can change it."],
        model="engine 0.1.0; lexical_matcher ILLUSTRATIVE-REVISION",
        guarantee="stratum",
        pins=["pin-hpo", "pin-hpoa"],
    )
    s["S02"] = step(
        "S02",
        summary="The variant file was read and checked against the stated genome build.",
        rows=[
            row("Genome build", "GRCh38", "Variant file QC summary (SYNTHETIC)"),
            row("Records read", 5120, "Variant file QC summary (SYNTHETIC)", unit="records"),
            row("Records passing quality control", 4980, "Variant file QC summary (SYNTHETIC)", unit="records"),
        ],
        model="ingest 0.1.0 (SYNTHETIC)",
        guarantee="none",
    )
    s["S03"] = step(
        "S03",
        summary="Variants were annotated and filtered by population frequency and inheritance pattern.",
        rows=[
            row("Variants kept after the filters", 3, "Filter summary (SYNTHETIC)", unit="variants"),
            row("Population allele frequency of 1-1000100-G-A in GENE_A", 0.00001, "Population frequency table (SYNTHETIC)", unit="fraction", pin="pin-freq"),
        ],
        model="annotate 0.1.0 (SYNTHETIC)",
        guarantee="none",
        pins=["pin-freq"],
    )
    s["S04"] = step(
        "S04",
        summary="Points were assigned to each kept variant by the points scheme of the stage.",
        rows=[
            row(
                "Points for 1-1000100-G-A in GENE_A",
                6,
                "Points scheme (SYNTHETIC)",
                unit="points",
                note="Points are shown as the stage reported them; this document does not recompute them.",
            ),
            row("Points for 7-2000300-T-C in GENE_B", 2, "Points scheme (SYNTHETIC)", unit="points"),
        ],
        model="points scheme 0.1.0 (SYNTHETIC)",
        guarantee="none",
    )
    s["S05"] = step(
        "S05",
        summary=(
            "The reconciliation stage answered at its stated error budget: leading hypothesis GENE_A with "
            "SYNTH:D1. This is a hypothesis for investigator review."
        ),
        rows=[
            row(
                "Leading hypothesis GENE_A with SYNTH:D1, model-estimated probability",
                0.871,
                "Reconciliation stage (SYNTHETIC)",
                unit="probability",
                basis="uncalibrated",
            ),
            row("Probability needed to answer", 0.78, "Reconciliation stage (SYNTHETIC)", unit="probability", basis="calibrated_marginal"),
            row("Target error budget", 0.1, "Reconciliation stage (SYNTHETIC)", unit="fraction", basis="calibrated_marginal"),
        ],
        model="reconciliation 0.1.0 (SYNTHETIC)",
        guarantee="gate",
    )
    s["S06"] = step(
        "S06",
        summary="Mechanism evidence was assessed gene by gene. GENE_A is plausible; the evidence for GENE_B and GENE_C does not carry a verdict.",
        rows=[row("GENE_A mechanism evidence, log likelihood ratio", 3.1, "Mechanism stage (SYNTHETIC)", unit="log likelihood ratio", basis="uncalibrated")],
        gaps=[
            gap(
                "abstention",
                "FAMILY_COVERAGE_LOW",
                "Fewer than two independent evidence families have data for GENE_B, so no verdict was issued. Available: expression.",
                ["Enable an evidence family whose licence permits this deployment (owner decision)."],
                statistic={"min_families": 2},
            ),
            gap(
                "abstention",
                "IMPLAUSIBLE_WITHHELD",
                "The evidence for GENE_C points against a mechanism (likelihood ratio 0.17, 80% interval 0.05 to "
                "0.55), but only 62 calibration cases exist for this phenotype "
                "stratum and an implausible verdict needs 100 to carry an error guarantee. The evidence is shown and not counted.",
                ["Add calibration cases for this phenotype stratum until the stage has the number it needs."],
                statistic={"likelihood_ratio": 0.17, "interval_level_percent": 80, "interval_low": 0.05, "interval_high": 0.55, "n_cal": 62, "n_required": 100},
            ),
        ],
        model="mechanism 0.1.0 (SYNTHETIC)",
        guarantee="none",
        pins=["pin-gtex"],
    )
    s["S07"] = step(
        "S07",
        summary="The transcriptome lane was tested for GENE_A and was uninformative.",
        rows=[row("Expression z-score of GENE_A in the supplied RNA-seq", -0.4, "RNA-seq summary (SYNTHETIC)", unit="z-score", basis="uncalibrated")],
        gaps=[gap("limit", "LANE_NOT_TESTABLE", "The proteomics lane was not testable because no protein data were supplied.")],
        model="omics corroboration 0.1.0 (SYNTHETIC)",
        guarantee="none",
    )
    s["S08"] = step(
        "S08",
        summary="The case is routed to matchmaking preparation. Nothing was sent.",
        rows=[row("Route", "matchmaking export prepared with HPO terms and gene symbols only", "Routing stage (SYNTHETIC)")],
        model="routing 0.1.0 (SYNTHETIC)",
        guarantee="none",
    )
    s["S09"] = step(
        "S09",
        summary="Public curation was read for the direction of effect of GENE_A.",
        rows=[
            row("Mechanism set for GENE_A from curated sources", "GoF", "Open Targets evidence rows (SYNTHETIC pin)", pin="pin-ot"),
            row("Evidence tier", 2, "Target assessment stage (SYNTHETIC)", unit="tier", note="A tier is a category of evidence, not a suggestion."),
        ],
        model="target assessment 0.1.0 (SYNTHETIC)",
        guarantee="none",
        pins=["pin-ot"],
    )
    s["S10"] = step(
        "S10",
        summary="An experimental structure with a defined binding site exists for the protein of GENE_A.",
        rows=[
            row("Structure source", "experimental structure", "Structure repository (SYNTHETIC pin)", pin="pin-struct"),
            row("Resolution", 2.1, "Structure repository (SYNTHETIC pin)", unit="angstrom", pin="pin-struct"),
        ],
        model="structure lookup 0.1.0 (SYNTHETIC)",
        guarantee="none",
        pins=["pin-struct"],
    )
    s["S11"] = step(
        "S11",
        summary="Existing compounds with measured activity against the target were retrieved for planning. This is retrieval only.",
        rows=[
            row(
                "CMPD_SYN_1, measured IC50 against TGT_SYN_1",
                120,
                "Compound activity database (SYNTHETIC pin)",
                unit="nM",
                pin="pin-compounds",
                note="Reported by the source; not a statement about use in any person.",
            ),
            row("CMPD_SYN_2, measured IC50 against TGT_SYN_1", 450, "Compound activity database (SYNTHETIC pin)", unit="nM", pin="pin-compounds"),
        ],
        model="compound retrieval 0.1.0 (SYNTHETIC)",
        guarantee="none",
        pins=["pin-compounds"],
    )
    s["S12"] = step(
        "S12",
        summary="Compounds were ordered by predicted affinity. The order is by rank only.",
        rows=[row("CMPD_SYN_1, predicted affinity rank", 1, "Affinity model (SYNTHETIC)", unit="rank", basis="uncalibrated")],
        gaps=[
            gap(
                "abstention",
                "COVERAGE_AUDIT_FAILED",
                "Prediction intervals for TGT_SYN_1 were withheld and compounds are shown by rank only. In a test on "
                "compounds first reported after 2016, intervals meant to "
                "contain 90% of measured values contained 73.88% (65.8 to 82.14). Research use only.",
                ["Add measured compounds from recent assays."],
                statistic={"cutoff_year": 2016, "nominal_percent": 90, "observed_percent": 73.88, "interval_low": 65.8, "interval_high": 82.14},
            ),
            gap(
                "abstention",
                "MODEL_NO_GAIN",
                "On compounds from assays or documents it had not seen, the model's top picks were not shown to beat "
                "ranking by similarity to known actives (split by document year 2016, "
                "top 50 compounds, gain 0.16, interval -0.08 to 0.46). Treat this list as a similarity list.",
                ["Add measured compounds from assays the model has not seen."],
                statistic={"cutoff_year": 2016, "top_k": 50, "gain": 0.16, "gain_low": -0.08, "gain_high": 0.46},
            ),
        ],
        model="affinity model 0.1.0 (SYNTHETIC)",
        guarantee="none",
    )
    s["S13"] = step(
        "S13",
        summary="An exploratory perturbation screen was run in the stated cell type. The label is EXPLORATORY.",
        rows=[row("Perturbation p1, readout shift score", 0.42, "Perturbation reference screen (SYNTHETIC)", unit="score", basis="uncalibrated")],
        model="perturbation screen 0.1.0 (SYNTHETIC)",
        guarantee="none",
    )
    s["S14"] = step(
        "S14",
        summary="Public sources were read for reasons to look closer at the target. One source could not be read; its limit is listed below.",
        rows=[
            row("Open Targets target query, rows read", 41, "Open Targets target query (SYNTHETIC pin)", unit="rows", pin="pin-ot"),
            row("ClinGen dosage sensitivity, rows read", 1, "ClinGen dosage sensitivity (SYNTHETIC pin)", unit="rows", pin="pin-clingen"),
            row("GWAS Catalog gene-mapped associations, rows read", 12, "GWAS Catalog (SYNTHETIC pin)", unit="rows", pin="pin-gwas"),
        ],
        gaps=[
            gap(
                "limit",
                "SOURCE_NOT_ASSESSED",
                "Not assessed: FinnGen R12 PheWeb, gene region. HTTP 503 after 3 attempts.",
                statistic={"http_status": 503, "attempts": 3},
            )
        ],
        limits=[
            "A flag is a reason to look closer, not a prediction of harm to anyone.",
            "Finding no flag means nothing was found in the sources assessed; it does not show safety.",
        ],
        model="safety screen 0.1.0 (SYNTHETIC)",
        guarantee="none",
        pins=["pin-ot", "pin-clingen", "pin-gwas"],
    )
    s["S15"] = step(
        "S15",
        summary="A translation package was prepared for investigator review. Nothing was sent.",
        rows=[row("Package state", "prepared, not sent", "Translation stage (SYNTHETIC)")],
        model="translation package 0.1.0 (SYNTHETIC)",
        guarantee="none",
    )
    s["S16"] = step(
        "S16",
        summary="The supplied pedigree was checked for segregation of the kept variants.",
        rows=[row("Segregation Bayes factor for 1-1000100-G-A", 1.8, "Pedigree stage (SYNTHETIC)", unit="Bayes factor", basis="derived")],
        model="pedigree 0.1.0 (SYNTHETIC)",
        guarantee="none",
    )
    return s


COVERAGE = [
    {"gene": "GENE_D", "state": "assessed_adequately", "source": "Coverage report SYNTH-COV-1", "as_of": ASOF},
    {
        "gene": "GENE_E",
        "state": "assessed_with_gaps",
        "source": "Coverage report SYNTH-COV-1",
        "as_of": ASOF,
        "detail": "the first coding exon has low read depth",
    },
    {
        "gene": "GENE_C",
        "state": "not_assessed",
        "source": "Coverage report SYNTH-COV-1",
        "as_of": ASOF,
        "detail": "the gene is not in the targeted capture panel",
    },
]
REVIEWS = [
    {
        "variant_id": "1-1000100-G-A",
        "state": "live",
        "decision": "candidate",
        "reason_code": "evidence_reviewed",
        "reviewer": "REVIEWER_A (SYNTHETIC)",
        "decided_at": ASOF,
    },
    {
        "variant_id": "7-2000300-T-C",
        "state": "needs_second_review",
        "decision": "unknown",
        "reason_code": "segregation_pending",
        "reviewer": "REVIEWER_A (SYNTHETIC)",
        "decided_at": ASOF,
    },
]


def _assemble(run_id: str, steps: dict, reviews: Optional[list]) -> dict:
    out: dict = {
        "schema": "genoarch.dossier.input/1",
        "synthetic": True,
        "synthetic_label": LABEL,
        "built_from": BUILT_FROM,
        "run": {"case_id": "SYNTH-CASE-001", "run_id": run_id, "knowledge_asof": ASOF, "assembled_at": ASOF},
        "pins": copy.deepcopy(PINS),
        "steps": [steps[stage] for stage in sorted(steps)],
        "coverage": copy.deepcopy(COVERAGE),
    }
    if reviews:
        out["reviews"] = copy.deepcopy(reviews)
    return out


def full_reported() -> dict:
    """Every stage reported; two investigator decisions recorded."""
    return _assemble("SYNTH-RUN-0001", _reported_steps(), REVIEWS)


def abstained_ranking() -> dict:
    """The gene ranking abstained (S01, message of the S01 example); the steps that depend on it did not run; the variant side reported; no review recorded."""
    steps = _reported_steps()
    steps["S01"] = step(
        "S01",
        "ABSTAINED",
        gaps=[
            gap(
                "abstention",
                "SET_TOO_LARGE",
                "These phenotypes do not separate the candidate diseases at your error budget (37 diseases remain "
                "plausible). Examining Seizure, Microcephaly or Hypotonia would narrow them most.",
                ["Examine Seizure, Microcephaly or Hypotonia, which would narrow the candidates most."],
                statistic={"diseases_remaining": 37},
            )
        ],
        model="engine 0.1.0; lexical_matcher ILLUSTRATIVE-REVISION",
        guarantee="stratum",
        pins=["pin-hpo", "pin-hpoa"],
    )
    steps["S05"] = blocked("S05", "S01")
    steps["S06"] = blocked("S06", "S05")
    steps["S07"] = step("S07", "SKIPPED", gaps=[gap("not_run", "no_omics_supplied", "This step was skipped because no omics data were supplied.")])
    for stage in ("S08", "S09", "S10", "S11", "S12", "S13", "S14", "S15"):
        steps[stage] = blocked(stage, "S05")
    return _assemble("SYNTH-RUN-0002", steps, None)


def denied_stage() -> dict:
    """The routing stage was denied for a missing consent attestation (message of the S08 example); the translation package did not run."""
    steps = _reported_steps()
    steps["S08"] = step(
        "S08",
        "DENIED",
        gaps=[
            gap(
                "denial",
                "consent_missing",
                "Export blocked: level-2 content needs a live consent attestation, and none is on record. Add one, or export HPO terms and gene symbols only.",
                ["Record a consent attestation in an interactive session, or switch the export scope to level 1."],
                statistic={"requested_level": 2, "allowed_level": 1},
            )
        ],
        model="routing 0.1.0 (SYNTHETIC)",
        guarantee="none",
    )
    steps["S15"] = blocked("S15", "S08")
    return _assemble("SYNTH-RUN-0003", steps, REVIEWS[:1])


BUILDERS = {"full_reported": full_reported, "abstained_ranking": abstained_ranking, "denied_stage": denied_stage}


def input_text(name: str) -> str:
    """The canonical JSON text of a synthetic input, as committed under examples/."""
    return pretty_json(BUILDERS[name]())


def write_inputs(directory: Path) -> list:
    """Write the three inputs as `<name>.input.json` into a folder and return the paths."""
    directory.mkdir(parents=True, exist_ok=True)
    paths = []
    for name in BUILDERS:
        path = directory / f"{name}.input.json"
        path.write_bytes(input_text(name).encode("utf-8"))
        paths.append(path)
    return paths


def main(argv: Optional[Sequence[str]] = None) -> int:
    """`python -m genoarch_dossier.synthetic --out DIR` writes the three synthetic input files."""
    parser = argparse.ArgumentParser(prog="genoarch_dossier.synthetic", description="Write the three SYNTHETIC dossier inputs.")
    parser.add_argument("--out", required=True)
    for path in write_inputs(Path(parser.parse_args(argv).out)):
        print(f"wrote {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
