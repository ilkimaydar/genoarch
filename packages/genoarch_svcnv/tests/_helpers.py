"""Shared helpers for the genoarch_svcnv tests. Every record here is SYNTHETIC (invented genes, coordinates and calls; no real person)."""

from __future__ import annotations

import json
from pathlib import Path

from genoarch_svcnv.cli import load_oracle
from genoarch_svcnv.example import ExampleBundle, load_example

PACKAGE_DIR = Path(__file__).resolve().parent.parent
EXAMPLES = PACKAGE_DIR / "examples"
ORACLE_DIR = Path(__file__).resolve().parent / "oracle"
ORACLE_COPY = "s20_reference.py.txt"  # byte-identical copy of the spec file, kept as .txt so no linter touches it
HEADER = "#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\tFORMAT\tPROBAND\tFATHER\tMOTHER"
ROLES = {"proband": "PROBAND", "father": "FATHER", "mother": "MOTHER"}


def bundle(name: str = "case.synthetic.json") -> ExampleBundle:
    return load_example(EXAMPLES / name)


def vcf(*rows: str, header: str = HEADER, extra: str = "") -> str:
    """A small SYNTHETIC VCF text: file format line, optional extra header lines, the column line, then the rows."""
    return "##fileformat=VCFv4.5\n##source=SYNTHETIC test file, not a real person\n" + extra + header + "\n" + "\n".join(rows) + "\n"


def row(chrom="3", pos=1000000, alt="<DEL>", info="SVTYPE=DEL;END=1180000;SVLEN=-180000", filt="PASS", ref="N", vid="SYN1", gts="0/1\t0/0\t0/0") -> str:
    return f"{chrom}\t{pos}\t{vid}\t{ref}\t{alt}\t.\t{filt}\t{info}\tGT\t{gts}"


def oracle_module():
    """The spec's reference script (a byte-identical copy in examples/), loaded as a module."""
    return load_oracle(str(EXAMPLES / ORACLE_COPY))


def spec_example() -> dict:
    return json.loads((ORACLE_DIR / "S20_worked_example.synthetic.json").read_text(encoding="utf-8"))
