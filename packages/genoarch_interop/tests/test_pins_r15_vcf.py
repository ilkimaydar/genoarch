"""R15 pin for the gVCF placeholder alleles of the VCF reader (row PIN15-interop-020).

`PLACEHOLDER_ALTS` is the pair of ALT values that mean no variant here (`<*>` and `<NON_REF>`). The module docstring states it: a record whose only ALT is a
placeholder is a reference block, and a placeholder next to a real ALT is skipped. Any other symbolic allele is not a placeholder: it is unresolved as
`E_SYMBOLIC_ALLELE`. That docstring marks these VCF 4.5 details UNVERIFIED (written from memory of the specification, not checked against its text), so the
pin fixes the current reading and is no evidence for the specification. The VCF text is synthetic and built in the test; nothing reads a file or the network.
"""

from genoarch_interop import read_vcf

T = "\t"
HEADER = T.join(["#CHROM", "POS", "ID", "REF", "ALT", "QUAL", "FILTER", "INFO"])


def _record(position, alt):
    return T.join(["chr7", str(position), ".", "C", alt, "50", "PASS", "."])


def test_only_the_two_gvcf_placeholders_are_skipped_and_other_symbolic_alleles_are_unresolved():
    """Seven records: three reference blocks (`<*>`, `<NON_REF>`, both together), two placeholder alleles beside other ALTs, three unresolved symbolic ALTs."""
    alts = ["<*>", "<NON_REF>", "T,<NON_REF>", "<DEL>", "<X>", "<*>,<NON_REF>", "<*>,<X>"]
    records = [_record(100000100 + 100 * i, alt) for i, alt in enumerate(alts)]
    text = "\n".join(["##fileformat=VCFv4.2", "##contig=<ID=chr7,length=159345973>", HEADER, *records]) + "\n"
    read = read_vcf(text)
    assert read.ok and read.keys == ["7-100000300-C-T"]
    assert read.counts["records"] == 7 and read.counts["reference_blocks"] == 3 and read.counts["placeholder_alleles"] == 2
    unresolved = [(item.record, item.allele, item.code) for item in read.unresolved]
    assert unresolved == [(4, 1, "E_SYMBOLIC_ALLELE"), (5, 1, "E_SYMBOLIC_ALLELE"), (7, 2, "E_SYMBOLIC_ALLELE")]
