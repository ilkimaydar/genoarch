"""M0 resolve (S11 M0, backlog B2): a gene to its ChEMBL single-protein targets, with family and complex targets excluded and logged.

The gene reaches ChEMBL through its UniProt accession and the accession of each target component. A protein-family target (the live example in S11 M0:
SIGMAR1 also sits in a family target with TMEM97) and a complex are excluded and logged, never merged into the single-protein list. If no single-protein
target remains, the step abstains with reason `ambiguous_mapping`. This module reads records that a caller passes in; it calls no service.
"""

from typing import List, NamedTuple, Optional, Sequence

from .abstain import s11_abstention
from .models import ChemblTargetRecord, GeneRef, S11Abstention

HUMAN_ORGANISMS = ("Homo sapiens", "human")


class TargetResolution(NamedTuple):
    """The M0 result: the ids kept, the ids excluded and logged with their type, and the abstention if nothing is kept."""

    selected: List[str]
    excluded: List[str]
    abstention: Optional[S11Abstention]


def resolve_targets(gene: GeneRef, records: Sequence[ChemblTargetRecord], *, sources: str, date: str) -> TargetResolution:
    """Select the single-protein, human targets whose only component is the gene's UniProt accession."""
    symbol = gene.symbol or gene.ensembl
    uniprot = gene.uniprot or "no accession"
    selected: List[str] = []
    excluded: List[str] = []
    for record in sorted(records, key=lambda r: r.target_chembl_id):
        matches = gene.uniprot is not None and gene.uniprot in record.component_accessions
        if not matches:
            continue  # a target that does not hold the accession is not about this gene and is not logged
        human = record.organism is None or record.organism in HUMAN_ORGANISMS
        if record.target_type == "single_protein" and len(record.component_accessions) == 1 and human:
            selected.append(record.target_chembl_id)
        else:
            excluded.append(f"{record.target_chembl_id}:{record.target_type if human else 'non_human'}")
    if selected:
        return TargetResolution(selected, excluded, None)
    abstention = s11_abstention("NO_SINGLE_PROTEIN_TARGET", symbol=symbol, uniprot=uniprot)
    return TargetResolution([], excluded, abstention)
