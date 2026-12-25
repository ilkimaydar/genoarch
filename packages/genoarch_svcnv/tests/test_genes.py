"""Gene table loading, overlap queries and the part of a gene an interval meets (S20 §4.2, §2 `genes[].part`)."""

import pytest
from genoarch_svcnv.genes import GeneTable, GeneTableError, gene_part

from ._helpers import EXAMPLES

PLUS = "G_PLUS\t1\t1\t1001\t2000\t+\t1101\t1900\tprotein_coding\tfalse\t1001-1200;1401-1500;1801-2000"
MINUS = "G_MINUS\t2\t1\t5001\t6000\t-\t5101\t5900\tprotein_coding\ttrue\t5001-5200;5401-5500;5801-6000"
NONCODING = "G_NC\t3\t1\t9001\t9500\t+\t.\t.\tlncRNA\tfalse\t9001-9500"


def table(*lines):
    return GeneTable.from_text("#comment\n" + "\n".join(lines) + "\n", resource_id="synthetic_genes")


def test_shipped_table_loads_and_is_synthetic():
    text = (EXAMPLES / "toy_genes.tsv").read_text(encoding="utf-8")
    assert text.startswith("#SYNTHETIC, not a real person")
    loaded = GeneTable.from_text(text, resource_id="synthetic_genes")
    assert {g.symbol for g in loaded.genes} >= {"GENE_A", "GENE_D", "GENE_F"} and loaded.by_symbol["GENE_N"].protein_coding is False
    assert loaded.digest and len(loaded.digest) == 64


@pytest.mark.parametrize(
    "line",
    [
        "A\t1\t1\t10\t20\t+\t10\t20\tprotein_coding\tfalse",  # ten columns
        "A\t1\tchrQ\t10\t20\t+\t10\t20\tprotein_coding\tfalse\t10-20",
        "A\t1\t1\t10\t20\t*\t10\t20\tprotein_coding\tfalse\t10-20",
        "A\t1\t1\t10\t20\t+\t10\t20\tprotein_coding\tmaybe\t10-20",
        "A\t1\t1\t20\t10\t+\t10\t20\tprotein_coding\tfalse\t10-20",
        "A\t1\t1\t10\t20\t+\t10\t20\tprotein_coding\tfalse\t5-20",
        "A\t1\t1\t10\t20\t+\t10\t20\tprotein_coding\tfalse\t15-20;10-12",
        "A\t1\t1\tten\t20\t+\t10\t20\tprotein_coding\tfalse\t10-20",
        "\t1\t1\t10\t20\t+\t10\t20\tprotein_coding\tfalse\t10-20",
    ],
)
def test_bad_rows_are_refused_without_echoing_text(line):
    with pytest.raises(GeneTableError) as info:
        GeneTable.from_text(line + "\n", resource_id="synthetic_genes")
    assert "line 1" in str(info.value) and "protein_coding" not in str(info.value)


def test_duplicate_symbol_is_refused():
    with pytest.raises(GeneTableError):
        table(PLUS, PLUS)


def test_overlap_queries():
    t = table(PLUS, MINUS, NONCODING)
    assert [g.symbol for g in t.overlapping("1", 1, 100000)] == ["G_PLUS", "G_MINUS", "G_NC"]
    assert [g.symbol for g in t.overlapping("1", 2000, 2000)] == ["G_PLUS"] and t.overlapping("1", 2001, 3000) == []
    assert t.overlapping("2", 1, 100000) == [] and [g.symbol for g in t.containing_point("1", 5001)] == ["G_MINUS"]


@pytest.mark.parametrize(
    "start, end, part, hits, coding",
    [
        (900, 2100, "whole", 3, True),
        (1001, 2000, "whole", 3, True),
        (1250, 1350, "intragenic", 0, False),  # between exons 1 and 2, inside the gene
        (1450, 1460, "intragenic", 1, True),
        (900, 1450, "5p", 2, True),  # the left end is deleted; plus strand, so the 5' end
        (900, 1050, "5p", 1, False),  # only the first 50 bases: exon base 1001-1050 lies before the coding start 1101
        (1450, 2100, "3p", 2, True),
        (1950, 2100, "3p", 1, False),  # last exon beyond the coding end 1900
    ],
)
def test_parts_on_the_plus_strand(start, end, part, hits, coding):
    gene = table(PLUS).by_symbol["G_PLUS"]
    result = gene_part(gene, start, end, "DEL")
    assert (result.part, result.exons_hit, result.coding_involved, result.n_exons) == (part, hits, coding, 3)


def test_minus_strand_swaps_the_ends():
    gene = table(MINUS).by_symbol["G_MINUS"]
    assert gene_part(gene, 4900, 5450, "DEL").part == "3p" and gene_part(gene, 5450, 6100, "DEL").part == "5p"
    assert gene_part(gene, 4900, 6100, "DUP").part == "whole"


def test_non_copy_number_types_report_breakpoints():
    gene = table(PLUS).by_symbol["G_PLUS"]
    assert gene_part(gene, 500, 1500, "INV").part == "breakpoint_intragenic"
    assert gene_part(gene, 1500, 5000, "INV").part == "breakpoint_intragenic"
    assert gene_part(gene, 500, 3000, "INV").part == "whole"
    assert gene_part(gene, 1500, 1500, "INS").part == "breakpoint_intragenic" and gene_part(gene, 500, 500, "INS").part == "whole"


def test_noncoding_gene_has_no_coding_involvement():
    gene = table(NONCODING).by_symbol["G_NC"]
    result = gene_part(gene, 9000, 9600, "DEL")
    assert result.coding_involved is False and result.protein_coding is False
