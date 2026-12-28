"""NCBI E-utilities adapters: esearch and esummary for PubMed and ClinVar, efetch (XML) for PubMed.

Endpoint source: A4 section 2.9 (PubMed: `esearch`, `efetch` with `retmode=xml`) and section 2.2 (ClinVar: `esearch` with
`db=clinvar`, then `esummary`). Pacing, `tool` value and the no-email rule: tracker rows CE-023, CE-065, CE-024. Response
shapes were read from recorded responses (fixtures/recorded); each parser reads only fields that appear there.
ClinVar efetch is not built: A4 lists none, and the one recording attempt was refused by the sandbox proxy (UNVERIFIED).
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from typing import Any, Sequence

from ..egress import (
    require_api_key,
    require_choice,
    require_non_negative_int,
    require_page_size,
    require_search_text,
    require_uids,
)
from ..errors import InvalidArgumentError, ParseError, UpstreamError, UpstreamUnavailableError
from ..fixtures_io import RECORDED
from ..hosts import NCBI_TOOL
from ..policy import E1, AdapterPolicy
from ..results import ConnectorResult
from ..wire import Request, Response, make_request
from .base import Adapter, as_int, as_str, as_year, require_list, require_mapping

BASE_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/"
ESEARCH_URL = BASE_URL + "esearch.fcgi"
ESUMMARY_URL = BASE_URL + "esummary.fcgi"
EFETCH_URL = BASE_URL + "efetch.fcgi"
DATABASES = ("pubmed", "clinvar")
EFETCH_DATABASES = ("pubmed",)
MAX_IDS = 200

_COMMON: dict[str, Any] = {
    "host": "eutils.ncbi.nlm.nih.gov",
    "base_url": BASE_URL,
    "min_interval_s": 0.5,
    "rate_limit_note": (
        "3 requests per second without an API key, 10 with one (A4 section 2.9, L02A-51). CE-065 caps the thin server at 3 per second. "
        "This package paces at 2 per second. Large jobs belong outside US peak hours (A4)."
    ),
    "egress_level": E1,
    "egress_note": (
        "The query holds public identifiers only (a gene symbol or a disease or drug name). A variant string is an E2 egress and is refused "
        "unless the caller passes egress_gate_passed=True after the consent-ledger check (SF3 section 4.6); that flag is not consent."
    ),
    "auth_note": (
        "`tool` is sent; no email address is sent (CE-023, CE-065). An API key is optional, travels as a secret parameter and is never "
        "stored in a fixture, a key, a log line or provenance."
    ),
}

PUBMED_POLICY = AdapterPolicy(
    source="NCBI E-utilities: PubMed",
    terms_note=(
        "NLM terms apply (L02A-51). Abstracts may be publisher copyright (CE-065), so this package drops abstracts and affiliations. "
        "A4 says `tool` and `email` are required by policy; the project sends no email, so how NCBI treats that is UNVERIFIED."
    ),
    licence_note="A4 section 2.9 says public domain; CE-065 sets class B because abstracts may be publisher copyright. Class B is used.",
    licence_class="B",
    plan_sections=("A4 2.9", "CE-023", "CE-065", "L02A-51"),
    unverified=(
        "NCBI treatment of requests that carry `tool` but no `email` (A4 says both are required by policy; the project forbids the email)",
        "The PubMed terms page was not read in this build; L02A-51 is the register's summary",
        "In-body error shapes ({'error': ...} and esearchresult.ERROR) come from SB3 section 3 and model knowledge, not from a recording",
        "ELink and PubTator3 are not covered",
    ),
    **_COMMON,
)

CLINVAR_POLICY = AdapterPolicy(
    source="NCBI E-utilities: ClinVar",
    terms_note=(
        "Credit ClinVar and state that its records are not for direct diagnostic use (CE-024, L02A-02). A4 section 2.2 prefers the bulk "
        "mirror to per-variant E-utilities calls; use this adapter for interactive lookups only. Keep the SCV ids: esummary does not carry the submitter."
    ),
    licence_note=(
        "NCBI asserts no copyright over the records it distributes (A4 section 2.2); the register's class is B (attribution) with the diagnostic-use limit."
    ),
    licence_class="B",
    plan_sections=("A4 2.2", "CE-023", "CE-024", "L02A-02", "S03 4.3"),
    unverified=(
        "NCBI treatment of requests that carry `tool` but no `email`",
        "The ClinVar terms page was not read in this build; L02A-02 is the register's summary",
        "ClinVar efetch is not built: A4 lists only esearch and esummary for ClinVar and one recording attempt was refused by the sandbox proxy",
        "Submitter names are not in esummary; the VCV XML would carry them but was not read",
    ),
    **_COMMON,
)

_POLICIES = {"pubmed": PUBMED_POLICY, "clinvar": CLINVAR_POLICY}


def _db_of(request: Request) -> str:
    return dict(request.params).get("db", "pubmed")


# ----- result types -----------------------------------------------------------------------------------------------


@dataclass(frozen=True, kw_only=True)
class NcbiESearchResult(ConnectorResult):
    """Ids matching a term, with the service's own translation of the term and any warnings."""

    db: str
    ids: tuple[str, ...]
    retstart: int
    query_translation: str
    warnings: tuple[str, ...]


@dataclass(frozen=True)
class PubMedSummary:
    """One PubMed esummary document. Abstracts and affiliations are not part of esummary and are not kept."""

    uid: str
    title: str
    authors: tuple[str, ...]
    source: str
    full_journal_name: str
    pubdate: str
    epubdate: str
    volume: str
    issue: str
    pages: str
    pub_types: tuple[str, ...]
    languages: tuple[str, ...]
    doi: str | None
    pmcid: str | None
    has_abstract: bool
    pmc_ref_count: int | None
    retracted: bool


@dataclass(frozen=True)
class ClinVarSummary:
    """One ClinVar esummary document, limited to the fields the recorded responses carry."""

    uid: str
    accession_version: str
    title: str
    variant_type: str
    genes: tuple[str, ...]
    molecular_consequences: tuple[str, ...]
    protein_change: str
    cdna_change: str
    canonical_spdi: str
    grch38_chr: str | None
    grch38_start: int | None
    grch38_stop: int | None
    germline_classification: str
    germline_review_status: str
    germline_last_evaluated: str | None
    traits: tuple[str, ...]
    scv_ids: tuple[str, ...]
    rcv_ids: tuple[str, ...]


@dataclass(frozen=True, kw_only=True)
class NcbiESummaryResult(ConnectorResult):
    """Summaries for the requested ids. `missing_ids` lists ids the service answered with a per-record error."""

    db: str
    records: tuple[PubMedSummary | ClinVarSummary, ...]
    missing_ids: tuple[str, ...]


@dataclass(frozen=True)
class PubMedArticle:
    """One PubMed record from efetch XML. The abstract is dropped; only its presence is kept."""

    pmid: str
    title: str
    journal: str
    journal_abbreviation: str
    pub_year: int | None
    pub_month: str
    authors: tuple[str, ...]
    pub_types: tuple[str, ...]
    languages: tuple[str, ...]
    doi: str | None
    pmcid: str | None
    has_abstract: bool
    retracted: bool


@dataclass(frozen=True, kw_only=True)
class NcbiEFetchResult(ConnectorResult):
    """PubMed articles parsed from an efetch XML response."""

    db: str
    articles: tuple[PubMedArticle, ...]


# ----- helpers ---------------------------------------------------------------------------------------------------

_NCBI_DATE = re.compile(r"^([0-9]{4})/([0-9]{2})/([0-9]{2})(?:\s|$)")


def ncbi_date(value: Any) -> str | None:
    """'2023/01/23 00:00' to '2023-01-23'. NCBI's empty marker ('1/01/01 00:00') and anything else give None."""
    match = _NCBI_DATE.match(as_str(value))
    return f"{match.group(1)}-{match.group(2)}-{match.group(3)}" if match else None


def _is_retracted(pub_types: Sequence[str]) -> bool:
    return any(t.strip().lower() == "retracted publication" for t in pub_types)


def _str_list(value: Any) -> tuple[str, ...]:
    return tuple(as_str(v) for v in value if as_str(v)) if isinstance(value, list) else ()


def _raise_in_body_error(source: str, body: Any, status: int) -> None:
    """NCBI can answer 200 with an error object (SB3 section 3 saw one on a back-to-back call). It is 'upstream unavailable'. Never echoed."""
    if isinstance(body, dict) and "error" in body and "result" not in body and "esearchresult" not in body:
        raise UpstreamUnavailableError(source, status, None, "the service returned an error object in the body")


class _NcbiAdapter(Adapter):
    """Shared request plumbing for the three E-utilities."""

    fixture_kind = RECORDED
    policy = PUBMED_POLICY

    def policy_for(self, request: Request) -> AdapterPolicy:
        """PubMed and ClinVar carry different terms; pick by the request's `db` parameter."""
        return _POLICIES.get(_db_of(request), self.policy)

    def _request(self, url: str, params: dict[str, Any], accept: str, api_key: str | None) -> Request:
        secret = {"api_key": require_api_key(api_key)} if api_key is not None else None
        return make_request("GET", url, params=params, headers={"accept": accept}, secret_params=secret)


# ----- esearch ---------------------------------------------------------------------------------------------------


class NcbiESearch(_NcbiAdapter):
    """`esearch.fcgi`: record ids for a term, in PubMed or ClinVar."""

    name = "ncbi.esearch"

    def build_request(
        self,
        *,
        db: str,
        term: str,
        retmax: int = 20,
        retstart: int = 0,
        egress_gate_passed: bool = False,
        api_key: str | None = None,
    ) -> Request:
        """Validate the inputs and build the GET request (JSON)."""
        params = {
            "db": require_choice(db, DATABASES, "database"),
            "term": require_search_text(term, allow_variant=egress_gate_passed is True),
            "retmode": "json",
            "retmax": require_page_size(retmax, low=1, high=1000),
            "retstart": require_non_negative_int(retstart, "retstart"),
            "tool": NCBI_TOOL,
        }
        return self._request(ESEARCH_URL, params, "application/json", api_key)

    def parse_response(self, request: Request, response: Response, *, retrieved_at: str) -> NcbiESearchResult:
        """Parse `esearchresult`: count (a string in the wire format), idlist, translation and warnings."""
        body = self._json(response, request)
        source = self.policy_for(request).source
        _raise_in_body_error(source, body, response.status)
        result = require_mapping(require_mapping(body, "response").get("esearchresult"), "esearchresult")
        if "ERROR" in result:
            raise UpstreamError(source, response.status, "the service reported an error in the body")
        ids = tuple(as_str(i) for i in require_list(result.get("idlist"), "idlist"))
        count = as_int(result.get("count"))
        if count is None:
            raise ParseError("esearchresult has no numeric count")
        warning_list = result.get("warninglist")
        warnings = _str_list(warning_list.get("outputmessages")) if isinstance(warning_list, dict) else ()
        return NcbiESearchResult(
            **self._envelope(request, response, retrieved_at, returned_count=len(ids), total_count=count, truncated=len(ids) < count),
            db=_db_of(request),
            ids=ids,
            retstart=as_int(result.get("retstart")) or 0,
            query_translation=as_str(result.get("querytranslation")),
            warnings=warnings,
        )


# ----- esummary --------------------------------------------------------------------------------------------------


def _pubmed_summary(doc: dict[str, Any]) -> PubMedSummary:
    ids = {as_str(i.get("idtype")): as_str(i.get("value")) for i in doc.get("articleids", []) if isinstance(i, dict)}
    pub_types = _str_list(doc.get("pubtype"))
    authors = tuple(as_str(a.get("name")) for a in doc.get("authors", []) if isinstance(a, dict) and as_str(a.get("name")))
    return PubMedSummary(
        uid=as_str(doc.get("uid")),
        title=as_str(doc.get("title")),
        authors=authors,
        source=as_str(doc.get("source")),
        full_journal_name=as_str(doc.get("fulljournalname")),
        pubdate=as_str(doc.get("pubdate")),
        epubdate=as_str(doc.get("epubdate")),
        volume=as_str(doc.get("volume")),
        issue=as_str(doc.get("issue")),
        pages=as_str(doc.get("pages")),
        pub_types=pub_types,
        languages=_str_list(doc.get("lang")),
        doi=ids.get("doi") or None,
        pmcid=ids.get("pmc") or None,
        has_abstract="Has Abstract" in _str_list(doc.get("attributes")),
        pmc_ref_count=as_int(doc.get("pmcrefcount")),
        retracted=_is_retracted(pub_types),
    )


def _clinvar_summary(doc: dict[str, Any]) -> ClinVarSummary:
    variation_sets = doc.get("variation_set")
    variation = variation_sets[0] if isinstance(variation_sets, list) and variation_sets and isinstance(variation_sets[0], dict) else {}
    grch38 = next(
        (
            loc
            for loc in variation.get("variation_loc", [])
            if isinstance(loc, dict) and loc.get("assembly_name") == "GRCh38" and loc.get("status") == "current"
        ),
        {},
    )
    germline = doc.get("germline_classification")
    germline = germline if isinstance(germline, dict) else {}
    traits = tuple(as_str(t.get("trait_name")) for t in germline.get("trait_set", []) if isinstance(t, dict) and as_str(t.get("trait_name")))
    submissions = doc.get("supporting_submissions")
    submissions = submissions if isinstance(submissions, dict) else {}
    genes = tuple(as_str(g.get("symbol")) for g in doc.get("genes", []) if isinstance(g, dict) and as_str(g.get("symbol")))
    return ClinVarSummary(
        uid=as_str(doc.get("uid")),
        accession_version=as_str(doc.get("accession_version")),
        title=as_str(doc.get("title")),
        variant_type=as_str(doc.get("obj_type")),
        genes=genes,
        molecular_consequences=_str_list(doc.get("molecular_consequence_list")),
        protein_change=as_str(doc.get("protein_change")),
        cdna_change=as_str(variation.get("cdna_change")),
        canonical_spdi=as_str(variation.get("canonical_spdi")),
        grch38_chr=as_str(grch38.get("chr")) or None,
        grch38_start=as_int(grch38.get("start")),
        grch38_stop=as_int(grch38.get("stop")),
        germline_classification=as_str(germline.get("description")),
        germline_review_status=as_str(germline.get("review_status")),
        germline_last_evaluated=ncbi_date(germline.get("last_evaluated")),
        traits=traits,
        scv_ids=_str_list(submissions.get("scv")),
        rcv_ids=_str_list(submissions.get("rcv")),
    )


class NcbiESummary(_NcbiAdapter):
    """`esummary.fcgi`: document summaries for a list of ids, in PubMed or ClinVar."""

    name = "ncbi.esummary"

    def build_request(self, *, db: str, ids: Sequence[str], api_key: str | None = None) -> Request:
        """Validate the inputs and build the GET request (JSON). Ids are numeric Entrez UIDs."""
        params = {
            "db": require_choice(db, DATABASES, "database"),
            "id": ",".join(require_uids(ids, max_items=MAX_IDS)),
            "retmode": "json",
            "tool": NCBI_TOOL,
        }
        return self._request(ESUMMARY_URL, params, "application/json", api_key)

    def parse_response(self, request: Request, response: Response, *, retrieved_at: str) -> NcbiESummaryResult:
        """Parse `result`: the uid list plus one document per uid. A document that carries `error` is reported in `missing_ids`."""
        body = self._json(response, request)
        _raise_in_body_error(self.policy_for(request).source, body, response.status)
        result = require_mapping(require_mapping(body, "response").get("result"), "result")
        uids = [as_str(u) for u in require_list(result.get("uids"), "uids")]
        db = _db_of(request)
        records: list[PubMedSummary | ClinVarSummary] = []
        missing: list[str] = []
        for uid in uids:
            doc = result.get(uid)
            if not isinstance(doc, dict) or "error" in doc:
                missing.append(uid)
            else:
                records.append(_pubmed_summary(doc) if db == "pubmed" else _clinvar_summary(doc))
        return NcbiESummaryResult(
            **self._envelope(request, response, retrieved_at, returned_count=len(records), total_count=len(uids)),
            db=db,
            records=tuple(records),
            missing_ids=tuple(missing),
        )


# ----- efetch (PubMed XML) ---------------------------------------------------------------------------------------


def _text(node: ET.Element | None) -> str:
    """All text under an element (markup inside titles included), whitespace collapsed."""
    if node is None:
        return ""
    return " ".join("".join(node.itertext()).split())


def _author_name(author: ET.Element) -> str:
    collective = _text(author.find("CollectiveName"))
    if collective:
        return collective
    return " ".join(part for part in (_text(author.find("LastName")), _text(author.find("Initials"))) if part)


def _pubmed_article(node: ET.Element) -> PubMedArticle:
    citation = node.find("MedlineCitation")
    article = citation.find("Article") if citation is not None else None
    if citation is None or article is None:
        raise ParseError("PubmedArticle has no MedlineCitation/Article")
    pmid = _text(citation.find("PMID"))
    if not pmid:
        raise ParseError("PubmedArticle has no PMID")
    pub_date = article.find("Journal/JournalIssue/PubDate")
    year_text = _text(pub_date.find("Year")) if pub_date is not None else ""
    month = _text(pub_date.find("Month")) if pub_date is not None else ""
    pub_types = tuple(t for t in (_text(p) for p in article.findall("PublicationTypeList/PublicationType")) if t)
    ids = {a.get("IdType", ""): _text(a) for a in node.findall("PubmedData/ArticleIdList/ArticleId")}
    return PubMedArticle(
        pmid=pmid,
        title=_text(article.find("ArticleTitle")),
        journal=_text(article.find("Journal/Title")),
        journal_abbreviation=_text(article.find("Journal/ISOAbbreviation")),
        pub_year=as_year(year_text),
        pub_month=month,
        authors=tuple(n for n in (_author_name(a) for a in article.findall("AuthorList/Author")) if n),
        pub_types=pub_types,
        languages=tuple(t for t in (_text(p) for p in article.findall("Language")) if t),
        doi=ids.get("doi") or None,
        pmcid=ids.get("pmc") or None,
        has_abstract=article.find("Abstract") is not None,
        retracted=_is_retracted(pub_types),
    )


def parse_xml(body: bytes) -> ET.Element:
    """Parse XML with the standard library after refusing entity declarations (entity expansion is the only parser hazard here)."""
    if b"<!ENTITY" in body:
        raise ParseError("XML entity declarations are refused")
    try:
        return ET.fromstring(body)
    except ET.ParseError:
        raise ParseError("response body is not well-formed XML") from None


class NcbiEFetch(_NcbiAdapter):
    """`efetch.fcgi` with `retmode=xml`: full PubMed records for a list of ids."""

    name = "ncbi.efetch"

    def build_request(self, *, db: str, ids: Sequence[str], api_key: str | None = None) -> Request:
        """Validate the inputs and build the GET request (XML). Only PubMed is supported; ids are numeric PMIDs."""
        if db == "clinvar":
            raise InvalidArgumentError("efetch is built for pubmed only; ClinVar efetch is UNVERIFIED and not built")
        params = {
            "db": require_choice(db, EFETCH_DATABASES, "database"),
            "id": ",".join(require_uids(ids, max_items=MAX_IDS)),
            "retmode": "xml",
            "tool": NCBI_TOOL,
        }
        return self._request(EFETCH_URL, params, "application/xml", api_key)

    def parse_response(self, request: Request, response: Response, *, retrieved_at: str) -> NcbiEFetchResult:
        """Parse a PubmedArticleSet. Only PubmedArticle children are read; anything else is ignored."""
        self._check_status(response, request)
        root = parse_xml(response.body)
        if root.tag != "PubmedArticleSet":
            raise ParseError("expected a PubmedArticleSet document")
        articles = tuple(_pubmed_article(node) for node in root.findall("PubmedArticle"))
        return NcbiEFetchResult(
            **self._envelope(request, response, retrieved_at, returned_count=len(articles), total_count=len(articles)),
            db=_db_of(request),
            articles=articles,
        )
