"""Shared test helpers: fixture loading, the golden-file check and a small synthetic case."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

PACKAGE_DIR = Path(__file__).resolve().parent.parent
EXAMPLES = PACKAGE_DIR / "examples"
GOLDEN = Path(__file__).resolve().parent / "golden"
SYNTHETIC = "SYNTHETIC, not a real person"


def load_example(name: str, *, drop_notice: bool = True) -> Any:
    """Read a JSON example from `examples/`; the `synthetic_notice` field is checked and removed by default (the importers count unknown fields)."""
    data = json.loads((EXAMPLES / name).read_text(encoding="utf-8"))
    assert data.get("synthetic_notice") == SYNTHETIC
    if drop_notice:
        data = {k: v for k, v in data.items() if k != "synthetic_notice"}
    return data


def golden_json(value: Any) -> str:
    """A golden JSON text: sorted keys, one member per line (a long single line trips line-based secret scanners on harmless words)."""
    return json.dumps(value, indent=1, sort_keys=True, ensure_ascii=False) + "\n"


def check_golden(name: str, text: str) -> None:
    """Compare text with the golden file; set GENOARCH_UPDATE_GOLDEN=1 to rewrite it after a reviewed change."""
    path = GOLDEN / name
    if os.environ.get("GENOARCH_UPDATE_GOLDEN") == "1":
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")
    assert path.read_text(encoding="utf-8") == text, f"golden file {name} differs; review the change and regenerate with GENOARCH_UPDATE_GOLDEN=1"


def trio_case():
    """The CaseSpec of the synthetic trio, from the importer of `genoarch_interop`."""
    from genoarch_interop import import_phenopacket

    result = import_phenopacket(load_example("family_trio.input.synthetic.json"), case_id="case_synth00001", created_year=2026)
    assert result.case is not None
    return result.case


def live_attestation(scope: str = "level2_phenotype_variant") -> dict:
    """A synthetic attestation record in the shape `attestation_is_live` reads (scope, expires_at, revoked_at)."""
    return {"attestation_id": "att_synth0001", "scope": scope, "expires_at": "2027-01-31", "revoked_at": None}
