"""Shared builders for the tests: the copied SB3 examples, the worked example and small synthetic stores. Everything here is SYNTHETIC."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from genoarch_mito_validity import (
    ArchivedTable,
    FrequencyTable,
    GenCCRow,
    GeneRef,
    GeneSpan,
    LiteratureRecord,
    PinInfo,
    S4aInput,
    ValidityStore,
)

PACKAGE_DIR = Path(__file__).resolve().parent.parent
FIXTURES = Path(__file__).resolve().parent / "fixtures" / "sb3_examples"
EXAMPLE = PACKAGE_DIR / "examples" / "synthetic_case.json"
GOLDEN = PACKAGE_DIR / "examples" / "synthetic_case.golden.json"
HEADER = "SYNTHETIC, not a real person"
DIGEST_A = "a" * 63 + "1"
DIGEST_B = "b" * 63 + "2"
GENES_4C = ("GENE_A", "GENE_B", "GENE_C", "GENE_D", "GENE_X1", "GENE_X2")


def load_json(name: str) -> Dict[str, Any]:
    """One of the copied SB3 example JSON files."""
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def load_reference() -> Any:
    """The copied SB3 reference script (sb3_checks.py) as a module, so the package can be compared with it rule by rule."""
    spec = importlib.util.spec_from_file_location("sb3_checks_reference", FIXTURES / "sb3_checks.py")
    if spec is None or spec.loader is None:
        raise RuntimeError("reference script not found")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def example_document() -> Dict[str, Any]:
    """The committed worked example as a dictionary."""
    return json.loads(EXAMPLE.read_text(encoding="utf-8"))


def sb3_genes() -> List[GeneSpan]:
    """The three synthetic genes of the SB3 4a example, as protein genes."""
    genes = load_json("sb3_4a_mt_case.json")["genes"]
    return [GeneSpan(name=name, start=bounds[0], end=bounds[1], kind="protein") for name, bounds in genes.items()]


def sb3_4a_fields(**overrides: Any) -> Dict[str, Any]:
    """The SB3 4a example as keyword fields for S4aInput: gnomAD frequency source on and a known haplogroup, so BA1 and PM2 have their inputs."""
    ex = load_json("sb3_4a_mt_case.json")
    calls: List[Dict[str, Any]] = []
    events: List[Dict[str, Any]] = []
    for c in ex["calls"]:
        if c["type"] == "snv":
            _, pos, ref, alt = c["id"].split("-")
            calls.append({"pos": int(pos), "ref": ref, "alt": alt, "hf": c["hf"]})
        else:
            events.append({"id": c["id"], "start": c["start"], "end": c["end"], "hf": c["hf"]})
    fields: Dict[str, Any] = {
        "case_id": "syn_case_0001",
        "build": "rCRS",
        "reference_length": ex["reference_length"],
        "calls": calls,
        "events": events,
        "genes": [g.model_dump() for g in sb3_genes()],
        "frequency": {"source": "gnomad_v3.1", "n": 56434, "counts": {k: v["ac"] for k, v in ex["freq"].items()}},
        "qc_imports": {"contamination": ex["contamination"], "haplogroup": {"name": "SYN_H1"}},
        "params": {"freq_source": "gnomad_v3.1"},
    }
    fields.update(overrides)
    return fields


def sb3_4a_input(**overrides: Any) -> S4aInput:
    """The SB3 4a example as an S4aInput (see sb3_4a_fields)."""
    return S4aInput(**sb3_4a_fields(**overrides))


def sb3_rows() -> List[GenCCRow]:
    """The rows of the SB3 4c example."""
    return [GenCCRow(**r) for r in load_json("sb3_4c_validity_case.json")["rows"]]


def gene_refs(names: Tuple[str, ...] = GENES_4C) -> List[GeneRef]:
    """Gene references for S4cInput."""
    return [GeneRef(hgnc=n) for n in names]


def make_store(rows: Optional[List[GenCCRow]] = None, archives: Tuple[ArchivedTable, ...] = (), admitted: bool = False) -> ValidityStore:
    """A store over the SB3 4c rows (or the given rows) with a synthetic pin."""
    return ValidityStore(
        rows=tuple(rows if rows is not None else sb3_rows()),
        pin=PinInfo(pin="synthetic_pin", last_modified="2025-01-15", sha256=DIGEST_A),
        archives=archives,
        row_filter_admitted=admitted,
    )


def make_archive(pin_date: str, rows: List[GenCCRow]) -> ArchivedTable:
    """A synthetic archived snapshot holding the rows evaluated on or before its date."""
    kept = tuple(r for r in rows if r.evaluated <= pin_date)
    return ArchivedTable(pin_date=pin_date, pin=PinInfo(pin="synthetic_archive_" + pin_date, last_modified=pin_date, sha256=DIGEST_B), rows=kept)


def example_records(gene: str = "GENE_A") -> List[LiteratureRecord]:
    """The records of the worked example for one gene."""
    return [LiteratureRecord(**r) for r in example_document()["4d"]["records_by_gene"][gene]]


def freq_table(counts: Dict[str, int], n: int = 56434, **extra: Any) -> FrequencyTable:
    """A synthetic frequency table."""
    return FrequencyTable(source="gnomad_v3.1", n=n, counts=counts, **extra)
