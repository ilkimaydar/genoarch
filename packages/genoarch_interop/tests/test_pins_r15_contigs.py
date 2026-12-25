"""R15 pin for the table of recognised but unsupported chromosomes (row PIN15-interop-012).

`UNSUPPORTED_TABLE` holds the T2T-CHM13v2.0 RefSeq chromosomes (accession.version and length) that the library recognises and refuses by name. The module
docstring states the accession range NC_060925.1 to NC_060948.1 and the length of chromosome 1; the other lengths were read from a lookup that this wave did
not repeat (UNVERIFIED here). The table below is therefore the current value, copied so that a changed accession or length fails: a change is a data decision
for the owner, not a bug. The tests read the table only through the two public functions that use it. Nothing reads a file or the network.
"""

import pytest
from genoarch_interop import contigs

CHM13 = {
    "1": ("NC_060925.1", 248387328), "2": ("NC_060926.1", 242696752), "3": ("NC_060927.1", 201105948), "4": ("NC_060928.1", 193574945),
    "5": ("NC_060929.1", 182045439), "6": ("NC_060930.1", 172126628), "7": ("NC_060931.1", 160567428), "8": ("NC_060932.1", 146259331),
    "9": ("NC_060933.1", 150617247), "10": ("NC_060934.1", 134758134), "11": ("NC_060935.1", 135127769), "12": ("NC_060936.1", 133324548),
    "13": ("NC_060937.1", 113566686), "14": ("NC_060938.1", 101161492), "15": ("NC_060939.1", 99753195), "16": ("NC_060940.1", 96330374),
    "17": ("NC_060941.1", 84276897), "18": ("NC_060942.1", 80542538), "19": ("NC_060943.1", 61707364), "20": ("NC_060944.1", 66210255),
    "21": ("NC_060945.1", 45090682), "22": ("NC_060946.1", 51324926), "X": ("NC_060947.1", 154259566), "Y": ("NC_060948.1", 62460029),
}


def test_the_table_names_one_unsupported_build_with_the_24_chromosomes_and_no_other_accession():
    """Chromosomes 1 to 22, X and Y of one build; the accession just past the stated range is not unsupported."""
    assert list(contigs.UNSUPPORTED_TABLE) == ["T2T-CHM13v2.0"] and len(CHM13) == 24
    assert len(contigs.UNSUPPORTED_TABLE["T2T-CHM13v2.0"]) == 24
    assert not contigs.is_unsupported_accession("NC_060949.1") and not contigs.is_unsupported_accession("NC_060924.1")


@pytest.mark.parametrize("contig", list(CHM13))
def test_each_chm13_chromosome_is_an_unsupported_accession_and_its_exact_length_is_unsupported_evidence(contig):
    """The accession is refused by name and is not a supported contig; the exact length alone reads as `unsupported`, one more base matches nothing."""
    accession, length = CHM13[contig]
    assert contigs.is_unsupported_accession(accession) and contigs.contigs_for_accession(accession) == []
    assert contigs.build_from_lengths({contig: length}) == (None, "unsupported")
    assert contigs.build_from_lengths({contig: length + 1}) == (None, "none")
