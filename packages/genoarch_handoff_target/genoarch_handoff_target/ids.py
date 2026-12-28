"""Gene identity block (IFC03-A01, theme TH04 option a): symbol, HGNC, Ensembl and UniProt ids from lookup tables passed in.

No shipped package maps gene ids, so the tables are an argument. An adapter never invents an id: a gene the tables do not cover is refused with
the S09 code AMBIGUOUS_GENE_MAPPING named in the refusal (S09 section 5, as quoted in IFC03 row 2).
"""

from __future__ import annotations

import re
from typing import Mapping, Optional

from pydantic import BaseModel, ConfigDict

from .errors import refuse

# S09 section 2 and S18 section 2: an Ensembl gene id (ENSG and 11 digits) or the synthetic form SYNTH:<ID>. A test compares it with the sibling patterns.
ENSEMBL_ID = re.compile(r"^(ENSG[0-9]{11}|SYNTH:[A-Z0-9_]+)$")
# S09 section 2 disease.id: MONDO, ORPHA or EFO (SYNTH is the synthetic form in the S09 example schema).
DISEASE_ID = re.compile(r"^(MONDO:[0-9]{7}|ORPHA:[0-9]+|EFO:[0-9]+|SYNTH:[A-Z0-9_]+)$")


class GeneTables(BaseModel):
    """Lookup tables passed in by the caller (the resource that supplies them is not named by any spec: UNVERIFIED)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    ensembl_by_symbol: Mapping[str, str] = {}
    hgnc_by_symbol: Mapping[str, str] = {}
    uniprot_by_ensembl: Mapping[str, str] = {}


class GeneIdentity(BaseModel):
    """One identity block for the S05 to S09 and S09 to S10 boundaries. `ensembl` is required; the others are optional as in S09 section 2."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    ensembl: str
    symbol: Optional[str] = None
    hgnc: Optional[str] = None
    uniprot: Optional[str] = None


def resolve_gene(*, symbol: Optional[str] = None, ensembl: Optional[str] = None, tables: GeneTables) -> GeneIdentity:
    """Build the identity block, or refuse. A symbol and an Ensembl id given together must agree with the tables."""
    mapped = tables.ensembl_by_symbol.get(symbol) if symbol else None
    if ensembl is not None and not ENSEMBL_ID.match(ensembl):
        raise refuse("HO_GENE_UNMAPPED", "the Ensembl id does not have the S09 form", rows=("IFC03-L002",), stage_code="AMBIGUOUS_GENE_MAPPING")
    if ensembl is not None and mapped is not None and mapped != ensembl:
        raise refuse(
            "HO_GENE_UNMAPPED",
            "the symbol and the Ensembl id point to different genes in the tables",
            rows=("IFC03-L002",),
            stage_code="AMBIGUOUS_GENE_MAPPING",
        )
    chosen = ensembl or mapped
    if chosen is None:
        raise refuse(
            "HO_GENE_UNMAPPED",
            "no Ensembl id for this gene in the tables passed in",
            rows=("IFC03-L002",),
            resolves_with=("provide_gene_mapping",),
            stage_code="AMBIGUOUS_GENE_MAPPING",
        )
    if not ENSEMBL_ID.match(chosen):
        raise refuse("HO_GENE_UNMAPPED", "the table holds an Ensembl id of the wrong form", rows=("IFC03-L002",), stage_code="AMBIGUOUS_GENE_MAPPING")
    return GeneIdentity(
        ensembl=chosen,
        symbol=symbol,
        hgnc=tables.hgnc_by_symbol.get(symbol) if symbol else None,
        uniprot=tables.uniprot_by_ensembl.get(chosen),
    )
