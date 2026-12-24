"""SYNTHETIC IMP01-shaped cases for the ledger, prior-variant, hand-off and assessment tests.

Every case here is the synthetic base of `genoarch_intake.synth` (identifiers start with SYNTH, gene tokens are made up, the transcript accession is not a
real one) with a few operations applied. Nothing describes a real person or report.
"""
import ast
from pathlib import Path
from typing import Any

from genoarch_intake import synth
from genoarch_intake.engine import triage
from genoarch_schema import CaseIntake, CaseSpec, TriageResult, canonical_json

SYNTHETIC_TRANSCRIPT = "NM_999000001.1"


def variant(variant_id: str = "V01", **changes: Any) -> dict[str, Any]:
    """A SYNTHETIC prior variant of test T01 (a made-up gene, a made-up transcript); `changes` override fields."""
    row: dict[str, Any] = {
        "variant_id": variant_id, "test_id": "T01", "gene": "GENEA", "hgvs_g": "chr2:g.200000001C>T", "hgvs_c": None, "assembly": "GRCh38",
        "reported_class": "UNCERTAIN_SIGNIFICANCE", "zygosity": "HET", "origin": "DE_NOVO", "reported_gene_moi": "AD", "lab_phenotype_fit": "FIT",
    }
    row.update(changes)
    return row


def c_variant(variant_id: str = "V01", **changes: Any) -> dict[str, Any]:
    """A SYNTHETIC prior variant that has a c. change and no genomic coordinate."""
    base = {"hgvs_g": None, "hgvs_c": f"{SYNTHETIC_TRANSCRIPT}:c.1234A>T", "assembly": "UNKNOWN"}
    base.update(changes)
    return variant(variant_id, **base)


def variant_ops(*variants: dict[str, Any]) -> list[list[Any]]:
    """Operations that list the given prior variants in the intake."""
    return [["set", "intake.prior_variants_status", "LISTED"], ["set", "intake.prior_variants", list(variants)]]


def build(*ops: list[Any]) -> tuple[CaseSpec, CaseIntake]:
    """The synthetic base case and intake with the operations applied, as shipped models."""
    case, intake = synth.build_case("test", list(ops)).models()
    assert intake is not None
    return case, intake


def triaged(*ops: list[Any]) -> tuple[CaseSpec, CaseIntake, TriageResult]:
    """`build(*ops)` and its triage result."""
    case, intake = build(*ops)
    return case, intake, triage(case, intake)


def blob(models: Any) -> str:
    """Canonical JSON text of a model or of a list of models (the schema's `canonical_json` takes a single model), for byte for byte comparisons."""
    if isinstance(models, (list, tuple)):
        return canonical_json([m.model_dump(mode="json", by_alias=True) for m in models])
    return canonical_json(models)


def imported_top_level(module: Any) -> set[str]:
    """The top-level names a module imports (absolute imports only), read from its source without importing anything."""
    tree = ast.parse(Path(module.__file__).read_text(encoding="utf-8"))
    names = {alias.name.split(".")[0] for node in ast.walk(tree) if isinstance(node, ast.Import) for alias in node.names}
    return names | {(node.module or "").split(".")[0] for node in ast.walk(tree) if isinstance(node, ast.ImportFrom) and node.level == 0}
