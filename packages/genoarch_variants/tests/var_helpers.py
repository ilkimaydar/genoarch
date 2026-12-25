"""Shared helpers: example paths, the standard bundle, runs of the examples and golden-file comparison (`GENOARCH_UPDATE_GOLDEN=1` rewrites a golden file)."""

from __future__ import annotations

import os
from pathlib import Path

from genoarch_resources import Register
from genoarch_variants import Declared, PedMember, load_bundle, run_s02

PACKAGE = Path(__file__).resolve().parent.parent
EXAMPLES = PACKAGE / "examples"
GOLDEN = Path(__file__).resolve().parent / "golden"
AT = "2026-12-25T00:00:00.000Z"
KEY = b"synthetic-test-key-0123456789abcdef"  # a test value; any 16 or more bytes work


def register() -> Register:
    return Register.from_files([EXAMPLES / "synthetic_register.tsv"])


def bundle(reference=True, panel=True, qc=True):
    return load_bundle(
        register(),
        EXAMPLES,
        reference=("SYN-V01", "synthetic_reference.tsv") if reference else None,
        panel=("SYN-V02", "synthetic_panel.tsv") if panel else None,
        qc_reference=("SYN-V03", "synthetic_qc_reference.json") if qc else None,
    )


def example_text(name: str) -> str:
    return (EXAMPLES / name).read_text(encoding="utf-8")


TRIO = [PedMember(id="SYN_PROBAND", father="SYN_FATHER", mother="SYN_MOTHER"), PedMember(id="SYN_FATHER"), PedMember(id="SYN_MOTHER")]


def run_example(name: str, **kwargs):
    kwargs.setdefault("declared", Declared(assay="WES"))
    kwargs.setdefault("bundle", bundle())
    return run_s02(example_text(name), at=AT, run_id="run_example", **kwargs)


def check_golden(name: str, text: str) -> None:
    path = GOLDEN / name
    if os.environ.get("GENOARCH_UPDATE_GOLDEN") == "1":
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")
    assert path.read_text(encoding="utf-8") == text, f"golden file {name} differs (rerun with GENOARCH_UPDATE_GOLDEN=1 and review the diff)"


# --- small builders for synthetic VCF text -------------------------------------------------------------------------------------------------------

CONTIG_LENGTHS = {"GRCh37": 249250621, "GRCh38": 248956422, "CHM13": 248387328}  # chromosome 1 lengths: S02 section 4.3 and the genoarch_interop contig table


def make_vcf(rows, samples=("SYN_SAMPLE_ONE",), contig_lengths=(("chr1", CONTIG_LENGTHS["GRCh38"]),), extra_header=(), fmt="GT:DP:GQ:AD", marker=True):
    """VCF text from tab-joined data rows (each a list of the eight fixed fields, then one cell per sample)."""
    lines = ["##SYNTHETIC, not a real person"] if marker else []
    lines.append("##fileformat=VCFv4.2")
    lines.extend(extra_header)
    lines.extend(f"##contig=<ID={name},length={length}>" for name, length in contig_lengths)
    lines.append("\t".join(["#CHROM", "POS", "ID", "REF", "ALT", "QUAL", "FILTER", "INFO", "FORMAT", *samples]))
    for row in rows:
        lines.append("\t".join(str(x) for x in row))
    return "\n".join(lines) + "\n"


def snv_row(pos, ref, alt, gt="0/1", dp=40, gq=99, ad=None, chrom="chr1", filt="PASS"):
    ad = ad if ad is not None else f"{dp // 2},{dp - dp // 2}"
    return [chrom, pos, ".", ref, alt, 60, filt, ".", "GT:DP:GQ:AD", f"{gt}:{dp}:{gq}:{ad}"]


def panel_vcf(build, n, header_build=None, mismatches=0, chrom="chr1", with_contig_line=True):
    """A VCF whose first `n` records sit on panel sites of `build` with the panel REF base (`mismatches` of them carry a different base)."""
    from genoarch_variants import BuildPanel

    panel = BuildPanel.from_text((EXAMPLES / "synthetic_panel.tsv").read_text(encoding="utf-8"))
    sites = sorted(panel.sites[build].items())[:n]
    rows = []
    for i, ((contig, pos), base) in enumerate(sites):
        ref = base if i >= mismatches else ("A" if base != "A" else "C")
        alt = "C" if ref != "C" else "G"
        rows.append(snv_row(pos, ref, alt, chrom=chrom))
    header = header_build or build
    return make_vcf(rows, contig_lengths=((chrom, CONTIG_LENGTHS[header]),) if with_contig_line else ())
