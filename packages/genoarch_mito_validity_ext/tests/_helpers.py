"""Shared helpers for the tests. SYNTHETIC data only."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
from typing import Any, Dict

HERE = Path(__file__).resolve().parent
PACKAGE = HERE.parent
EXAMPLES = PACKAGE / "examples"
MODULE_DIR = PACKAGE / "genoarch_mito_validity_ext"
REPO = PACKAGE.parent.parent


def example_text(name: str) -> str:
    return (EXAMPLES / name).read_text(encoding="utf-8")


def example_case() -> Dict[str, Any]:
    return json.loads(example_text("synthetic_case.json"))


def builder():
    """The example builder, loaded from its file (it is not an importable package)."""
    spec = importlib.util.spec_from_file_location("imp63_build_example", EXAMPLES / "build_example.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def example_files() -> Dict[str, str]:
    return {name: example_text(name) for name in ("frequency_synthetic.tsv", "gene_annotation_synthetic.tsv", "mitomap_status_synthetic.tsv")}
