"""11e query builder (SB10 section 4 "Resolve" and "Retrieve"; backlog SB10-05), offline.

Two routes per source, unioned and deduplicated later: publication-type tags (case reports, clinical and randomized trials, preprints) and a text
route over title and
abstract (treated with, off-label, responded, refractory). Queries carry gene and disease terms only: never a case id, a drug name or a variant
(SB10 section 12,
egress E1 of SF3 section 4.6). Variant-level queries (E2) are not built in v1.

Each query is checked twice: by the rules here (no drug label from the same run's S11 result, no case-id shape) and by the connectors package's own screen
(`require_search_text`, through the adapters' `build_request`), which refuses an email-like string, a URL, an HPO id and a variant string. This
module sends nothing:
the connectors' live transport is never constructed.

UNVERIFIED: the field names of the Europe PMC query syntax (`PUB_TYPE`, `SRC`, `ABSTRACT`) and of PubMed (`[Title/Abstract]`, `[pt]`) were not read
in this session
(only `SRC:MED` appears in the connectors README); a live run must contract-test them. A fixture for either service in the tests is SYNTHETIC.
"""

import hashlib
import re
from typing import Dict, Iterable, List, Sequence

from .models import QueryRecord, ReportsCase

TEXT_PHRASES = ("treated with", "off-label", "responded", "refractory")  # SB10 section 4, route 2
_CASE_ID_SHAPE = re.compile(r"\bcase[_-][A-Za-z0-9]{3,}\b", re.I)


class QueryRefused(ValueError):
    """A query that would carry more than a gene and a disease term, or that the connectors' screen refuses."""


def _group(terms: Sequence[str]) -> str:
    return "(" + " OR ".join(f'"{t}"' if " " in t else t for t in terms) + ")"


def check_terms(terms: Iterable[str], forbidden_labels: Iterable[str]) -> None:
    """Refuse a term that is a drug label of the same run's S11 result (listed or held back), or that has the shape of a case id."""
    labels = [label.lower() for label in forbidden_labels]
    for term in terms:
        low = term.lower()
        if any(label in low for label in labels):
            raise QueryRefused("a query term names a compound; queries carry a gene and a disease term only")
        if _CASE_ID_SHAPE.search(term):
            raise QueryRefused("a query term has the shape of a case id")


def build_query_texts(case: ReportsCase) -> List[Dict[str, str]]:
    """The query text for each (source, kind), in a fixed order: europepmc tag, europepmc text, pubmed tag, pubmed text."""
    gene_terms = [case.gene] + list(case.aliases)
    disease_terms = list(case.disease_terms) or [case.disease]
    genes, diseases = _group(gene_terms), _group(disease_terms)
    out = []
    for source in case.sources:
        if source == "europepmc":
            tag = '(PUB_TYPE:"Case Reports" OR PUB_TYPE:"Clinical Trial" OR PUB_TYPE:"Randomized Controlled Trial" OR SRC:PPR)'
            text = "(" + " OR ".join(f'ABSTRACT:"{p}"' for p in TEXT_PHRASES) + ")"
            out.append({"source": source, "kind": "tag", "text": f"{genes} AND {diseases} AND {tag}"})
            out.append({"source": source, "kind": "text", "text": f"{genes} AND {diseases} AND {text}"})
        else:
            g = _group([f"{t}[Title/Abstract]" for t in gene_terms])
            d = _group([f"{t}[Title/Abstract]" for t in disease_terms])
            tag = '("case reports"[pt] OR "clinical trial"[pt] OR "randomized controlled trial"[pt])'
            text = "(" + " OR ".join(f'"{p}"[Title/Abstract]' for p in TEXT_PHRASES) + ")"
            out.append({"source": source, "kind": "tag", "text": f"{g} AND {d} AND {tag}"})
            out.append({"source": source, "kind": "text", "text": f"{g} AND {d} AND {text}"})
    return out


def validate_with_connectors(source: str, text: str) -> str:
    """Build the request through the connectors adapter, which applies its own screen; return the query text it accepted. Nothing is sent."""
    from genoarch_connectors import EuropePmcSearch, NcbiESearch
    from genoarch_connectors.errors import ConnectorError

    try:
        if source == "europepmc":
            EuropePmcSearch().build_request(query=text, page_size=25, result_type="core")
        else:
            NcbiESearch().build_request(db="pubmed", term=text, retmax=20)
    except ConnectorError as exc:
        raise QueryRefused(f"the connectors screen refused a query for {source}") from exc
    return text.strip()


def build_queries(case: ReportsCase, forbidden_labels: Iterable[str]) -> List[QueryRecord]:
    """The E1 query records for the output: source, kind and the SHA-256 of the query text (the text itself is not stored)."""
    check_terms([case.gene, *case.aliases, *case.disease_terms, case.disease], forbidden_labels)
    records = []
    for item in build_query_texts(case):
        accepted = validate_with_connectors(item["source"], item["text"])
        # type: ignore[arg-type]
        records.append(QueryRecord(egress="E1", source=item["source"], kind=item["kind"], text_sha256=hashlib.sha256(accepted.encode("utf-8")).hexdigest()))
    return records
