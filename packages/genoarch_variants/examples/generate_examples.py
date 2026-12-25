"""Generate the SYNTHETIC example inputs of genoarch_variants from one seeded recipe (rerunning it changes nothing).

Everything written here is invented: a random reference window on a real contig name, three probe panels (each build has its own sites), a reference cohort of
invented QC numbers, three VCF-style files (single sample, trio, header-rewritten conflict) and a register file whose `pins` cell holds the sha256
and size of each asset.
No file holds a real person's data. Run: `python3 examples/generate_examples.py` from the package folder.
"""

from __future__ import annotations

import hashlib
import json
import random
from pathlib import Path

HERE = Path(__file__).resolve().parent
MARKER = "SYNTHETIC, not a real person"
WINDOW = 2400
A_SITES = [100 + 10 * i for i in range(60)]  # GRCh38 panel sites (positions 100 .. 690)
B_SITES = [1000 + 10 * i for i in range(60)]  # GRCh37 panel sites (1000 .. 1590)
C_SITES = [1800 + 10 * i for i in range(60)]  # CHM13 panel sites (1800 .. 2390)
OVERLAP_B, OVERLAP_C = [100, 110, 120], [130, 140, 150, 160]  # sites where another build's panel sits on a GRCh38 site with a different base
BASES = "ACGT"
GRCH38_CHR1, GRCH37_CHR1 = 248956422, 249250621  # public chr1 lengths (genoarch_interop's table, NCBI)


def other(rng: random.Random, base: str) -> str:
    return rng.choice([b for b in BASES if b != base])


TRANSITION = {"A": "G", "G": "A", "C": "T", "T": "C"}


def alt_for(rng: random.Random, base: str) -> str:
    """A substitution with a realistic transition bias (about three in four), so the example's Ti/Tv lands near the invented reference cohort."""
    if rng.random() < 0.76:
        return TRANSITION[base]
    return rng.choice([b for b in BASES if b not in (base, TRANSITION[base])])


def build_reference(rng: random.Random) -> str:
    seq = [rng.choice(BASES) for _ in range(WINDOW)]
    for i, base in enumerate("GTTTTTTA", start=800):  # a T homopolymer after a G, for left-alignment tests (positions 800 to 807)
        seq[i - 1] = base
    for i, base in enumerate("GCACACACAT", start=850):  # a CA repeat (positions 850 to 859)
        seq[i - 1] = base
    return "".join(seq)


def write(path: Path, text: str) -> None:
    path.write_text(text, encoding="utf-8", newline="\n")


def vcf_header(callers: bool, contig_length: int, samples: list[str]) -> list[str]:
    lines = [f"##{MARKER}", "##fileformat=VCFv4.2"]
    if callers:
        lines += ["##source=SynCallerA v3.2.1", "##SYN_AlignerX=0.7.4"]
    lines += [
        '##FORMAT=<ID=GT,Number=1,Type=String,Description="Genotype">',
        f"##contig=<ID=chr1,length={contig_length}>",
        "#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\tFORMAT\t" + "\t".join(samples),
    ]
    return lines


def call(gt: str, dp: int, gq: int, ad: tuple[int, int] | None = None) -> str:
    return f"{gt}:{dp}:{gq}:{ad[0]},{ad[1]}" if ad else f"{gt}:{dp}:{gq}"


def sample_gt(rng: random.Random) -> tuple[str, tuple[int, int], int]:
    gt = rng.choice(["0/1", "0/1", "0/1", "1/1", "1/1"])
    dp = rng.randint(28, 60)
    alt = dp // 2 + rng.randint(-4, 4) if gt == "0/1" else dp - rng.randint(0, 2)
    return gt, (dp - alt, alt), dp


def single_file(rng: random.Random, ref: str, panel_bases: dict[int, str]) -> str:
    rows: list[str] = []

    def add(pos, ref_allele, alt, gt, dp, gq, ad, filt="PASS", chrom="chr1", qual="60") -> None:
        rows.append("\t".join([chrom, str(pos), ".", ref_allele, alt, qual, filt, ".", "GT:DP:GQ:AD", call(gt, dp, gq, ad)]))

    wrong = {400, 450, 500}  # three panel sites carry a wrong REF base: the build test's expected error rate, and a named REF mismatch for record QC
    for pos in A_SITES:
        base = panel_bases[pos]
        gt, ad, dp = sample_gt(rng)
        ref_allele = other(rng, base) if pos in wrong else base
        add(pos, ref_allele, alt_for(rng, ref_allele), gt, dp, 99, ad)
    for pos in range(205, 700, 20):  # plain SNVs at non-panel positions
        base = ref[pos - 1]
        gt, ad, dp = sample_gt(rng)
        add(pos, base, alt_for(rng, base), gt, dp, rng.randint(60, 99), ad)
    add(
        315, ref[314], ",".join([TRANSITION[ref[314]], [b for b in BASES if b not in (ref[314], TRANSITION[ref[314]])][0]]), "1/2", 44, 99, (3, 20)
    )  # multiallelic: split into two records
    rows.append(
        "\t".join(["chr1", "804", ".", "TT", "T", "60", "PASS", ".", "GT:DP:GQ:AD", call("0/1", 40, 99, (20, 20))])
    )  # deletion inside the T repeat, not left-aligned
    rows.append("\t".join(["chr1", "856", ".", "A", "ACA", "60", "PASS", ".", "GT:DP:GQ:AD", call("0/1", 38, 99, (19, 19))]))  # insertion inside the CA repeat
    rows.append("\t".join(["chr1", "905", ".", ref[904], "<DEL>", "60", "PASS", ".", "GT:DP:GQ:AD", call("0/1", 40, 99, (20, 20))]))  # symbolic: dropped
    rows.append("\t".join(["chrSYN9", "10", ".", "A", "C", "60", "PASS", ".", "GT:DP:GQ:AD", call("0/1", 40, 99, (20, 20))]))  # unknown contig: dropped
    add(925, ref[924], alt_for(rng, ref[924]), "0/1", 41, 99, (20, 21), filt="LowQual")  # failed filter: flagged
    add(935, ref[934], alt_for(rng, ref[934]), "0/1", 6, 99, (3, 3))  # low depth: flagged
    add(945, ref[944], alt_for(rng, ref[944]), "0/1", 40, 12, (20, 20))  # low GQ: flagged
    add(955, ref[954], alt_for(rng, ref[954]), "0/1", 40, 99, (3, 37))  # het allele balance out of band: flagged
    add(965, ref[964], alt_for(rng, ref[964]), "0/1", 40, 99, (20, 20))
    rows.append(rows[-1])  # an exact duplicate: the second is dropped
    rows.append(
        "\t".join(["chr1", "5000", ".", "TT", "T", "60", "PASS", ".", "GT:DP:GQ:AD", call("0/1", 40, 99, (20, 20))])
    )  # outside the reference slices, could slide left: flagged
    rows.append("\t".join(["chr1", "975", ".", ref[974], "N", "60", "PASS", ".", "GT:DP:GQ:AD", call("0/1", 40, 99, (20, 20))]))  # ambiguous base: dropped
    return "\n".join(vcf_header(True, GRCH38_CHR1, ["SYN_SAMPLE_ONE"]) + rows) + "\n"


def trio_file(rng: random.Random, ref: str, panel_bases: dict[int, str], error_sites: int) -> str:
    names = ["SYN_PROBAND", "SYN_FATHER", "SYN_MOTHER"]
    rows: list[str] = []
    positions = A_SITES + list(range(205, 1000, 5))
    seen = set()
    for pos in positions:
        if pos in seen or 800 <= pos <= 860:
            continue
        seen.add(pos)
        base = panel_bases.get(pos, ref[pos - 1])
        alt = alt_for(rng, base)
        freq = rng.choice([0.3, 0.4, 0.5])
        father = [int(rng.random() < freq) for _ in range(2)]
        mother = [int(rng.random() < freq) for _ in range(2)]
        child = [father[rng.randint(0, 1)], mother[rng.randint(0, 1)]]
        if error_sites and len(rows) % 9 == 0:  # inject a Mendelian error: child genotype not explainable by the parents
            father, mother = [0, 0], [0, 0]
            child = [1, 1]
            error_sites -= 1

        def text(g):
            return f"{g[0]}/{g[1]}"

        cells = []
        for g in (child, father, mother):
            dp = rng.randint(30, 50)
            cells.append(call(text(g), dp, 99, (dp // 2, dp - dp // 2) if g[0] != g[1] else None))
        if child == father == mother == [0, 0]:
            continue
        rows.append("\t".join(["chr1", str(pos), ".", base, alt, "60", "PASS", ".", "GT:DP:GQ:AD"] + cells))
    return "\n".join(vcf_header(True, GRCH38_CHR1, names) + rows) + "\n"


def conflict_file(rng: random.Random, panel37: dict[int, str]) -> str:
    rows = []
    for i, pos in enumerate(B_SITES + OVERLAP_B):
        base = panel37[pos]
        ref_allele = other(rng, base) if i in (7, 21, 33) else base
        dp = rng.randint(28, 60)
        rows.append("\t".join(["chr1", str(pos), ".", ref_allele, alt_for(rng, ref_allele), "60", "PASS", ".", "GT:DP:GQ", f"0/1:{dp}:99"]))
    return "\n".join(vcf_header(True, GRCH38_CHR1, ["SYN_SAMPLE_ONE"]) + rows) + "\n"  # the header says GRCh38 (length) while the REF alleles are GRCh37


def qc_reference(rng: random.Random) -> str:
    centres = {
        "titv": (3.0, 0.5),
        "het_hom_ratio": (1.9, 0.6),
        "indel_ratio": (1.0, 0.4),
        "variant_count": (100.0, 25.0),
        "mean_dp": (42.0, 4.0),
        "allele_balance_het": (0.5, 0.03),
    }
    strata = {"WES|unassigned|SYN_CALLER_A": {m: [round(max(0.05, rng.gauss(mu, sd)), 4) for _ in range(200)] for m, (mu, sd) in centres.items()}}
    return (
        json.dumps(
            {"synthetic": True, "note": "SYNTHETIC, not a real cohort: invented numbers for tests", "version": "SYN-0", "strata": strata},
            sort_keys=True,
            indent=1,
        )
        + "\n"
    )


def register(rows: list[tuple[str, str, str, str, str, str]]) -> str:
    cols = [
        "dataset_id",
        "name",
        "kind",
        "series",
        "release_or_version",
        "release_date",
        "licence",
        "licence_class",
        "cost",
        "commercial_use",
        "status",
        "verified_on",
        "verified_by",
        "genome_build",
        "pins",
    ]
    out = ["\t".join(cols)]
    for rid, name, version, filename, build, series in rows:
        data = (HERE / filename).read_bytes()
        pin = f"{filename}|{hashlib.sha256(data).hexdigest()}|{len(data)}"
        out.append(
            "\t".join(
                [
                    rid,
                    name,
                    "data",
                    series,
                    version,
                    "2026-12-25",
                    "SYNTHETIC test asset",
                    "OPEN_CC0",
                    "FREE",
                    "YES",
                    "VERIFIED_OPEN",
                    "2026-12-25",
                    "SYNTHETIC",
                    build,
                    pin,
                ]
            )
        )
    return "\n".join(out) + "\n"


def main() -> None:
    rng = random.Random(22)
    ref = build_reference(rng)
    panel38 = {pos: ref[pos - 1] for pos in A_SITES}
    panel37 = {pos: other(rng, ref[pos - 1]) if pos in OVERLAP_B else rng.choice(BASES) for pos in B_SITES + OVERLAP_B}
    panel13 = {pos: other(rng, ref[pos - 1]) if pos in OVERLAP_C else rng.choice(BASES) for pos in C_SITES + OVERLAP_C}
    write(HERE / "synthetic_reference.tsv", f"# SYNTHETIC: invented sequence on a real contig name, not the genome\ncontig\tstart\tsequence\n1\t1\t{ref}\n")
    panel_lines = ["# SYNTHETIC: invented probe panel, not a real build panel", "build\tcontig\tpos\tref_base"]
    for build, sites in (("GRCh37", panel37), ("GRCh38", panel38), ("CHM13", panel13)):
        panel_lines += [f"{build}\t1\t{pos}\t{base}" for pos, base in sorted(sites.items())]
    write(HERE / "synthetic_panel.tsv", "\n".join(panel_lines) + "\n")
    write(HERE / "synthetic_qc_reference.json", qc_reference(rng))
    write(HERE / "synthetic_single_grch38.vcf", single_file(rng, ref, panel38))
    write(HERE / "synthetic_trio_grch38.vcf", trio_file(rng, ref, panel38, error_sites=0))
    write(HERE / "synthetic_conflict_rewritten_header.vcf", conflict_file(rng, panel37))
    write(
        HERE / "synthetic_register.tsv",
        register(
            [
                ("SYN-V01", "SYNTHETIC reference slices", "SYN-0", "synthetic_reference.tsv", "GRCh38", "syn-reference"),
                ("SYN-V02", "SYNTHETIC build probe panel", "SYN-0", "synthetic_panel.tsv", "", "syn-panel"),
                ("SYN-V03", "SYNTHETIC QC reference cohort", "SYN-0", "synthetic_qc_reference.json", "", "syn-qc-reference"),
            ]
        ),
    )


if __name__ == "__main__":
    main()
