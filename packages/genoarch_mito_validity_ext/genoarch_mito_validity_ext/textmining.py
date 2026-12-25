"""Variant-name matching and text-mining adapters read from fixtures (backlog SB3-12, owner decision SB3-D7, LICENCE flag).

Matching: `all_forms` extends the forms of `genoarch_mito_validity.variant_forms` with m. notation for a chrM id and with caller-supplied aliases (an rsID or a
ClinVar id cannot be resolved offline, so a caller passes them). PubTator 3 and LitVar 2 stay switched off under the recorded default
(DEFAULT_ASSUMED, SB3-D7): a person
must read their terms and endpoints first, so `PubTatorSearch.build_request` refuses unless `terms_read` is true. The two request paths below are second-hand
(SB3 section 3, from A4) and UNVERIFIED; no LitVar 2 request is built at all because no endpoint was read. Responses are parsed only from fixtures, and only
into this package's own normalised shape (`NormalisedMention`); how a real response maps onto it is UNVERIFIED and is a person's step after the terms are read.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any, Dict, List, Literal, Optional, Sequence, Tuple

from genoarch_connectors import ConnectorResult
from genoarch_connectors.adapters.base import Adapter, as_str, require_list, require_mapping
from genoarch_connectors.egress import require_search_text
from genoarch_connectors.errors import InvalidArgumentError, ParseError
from genoarch_connectors.fixtures_io import SYNTHETIC
from genoarch_connectors.policy import E1, AdapterPolicy
from genoarch_connectors.wire import Request, Response, make_request
from genoarch_mito_validity import LiteratureRecord, find_forms, variant_forms
from pydantic import field_validator

from ._base import Strict
from .assumed import DEFAULT_SETTINGS, Settings

_MT_ID = re.compile(r"^MT-([0-9]{1,5})-([ACGT])-([ACGT])$")
_GENE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,38}$")
_PMID = re.compile(r"^[1-9][0-9]{0,8}$")
PUBTATOR_SEARCH_URL = "https://www.ncbi.nlm.nih.gov/research/pubtator3-api/search/"  # second-hand, UNVERIFIED (SB3 section 3, A4)
PUBTATOR_EXPORT_URL = "https://www.ncbi.nlm.nih.gov/research/pubtator3-api/publications/export/biocjson"  # second-hand, UNVERIFIED


def mt_forms(variant_id: str) -> List[str]:
    """Forms of a chrM id `MT-<pos>-<ref>-<alt>`: `m.3243A>G` and `NC_012920.1:m.3243A>G` (HGVS, SB3 section 4a), plus `3243A>G` and `A3243G` (this
    package's picks, UNVERIFIED)."""
    match = _MT_ID.match(variant_id.strip())
    if not match:
        return []
    pos, ref, alt = match.groups()
    return sorted({f"m.{pos}{ref}>{alt}", f"NC_012920.1:m.{pos}{ref}>{alt}", f"{pos}{ref}>{alt}", f"{ref}{pos}{alt}"})


def mt_target(gene: str, variant_id: str) -> Dict[str, Any]:
    """A 4d target for a chrM id, with the variant written as HGVS `m.<pos><ref>><alt>`.

    The base package has no name forms for an id of the form `MT-<pos>-<ref>-<alt>` (its `variant_forms` gives none), so a target built from the id alone would
    match no text. Raises ValueError for any other shape; the message does not repeat the input.
    """
    match = _MT_ID.match(variant_id.strip())
    if not match:
        raise ValueError("a chrM id looks like MT-<position>-<ref>-<alt>")
    pos, ref, alt = match.groups()
    return {"gene": gene, "variant": {"hgvs": f"m.{pos}{ref}>{alt}"}}


def all_forms(variant: str, aliases: Sequence[str] = ()) -> List[str]:
    """Every form to look for: those of `variant_forms`, the chrM forms when the text is a chrM id, and the forms of each alias. Sorted and unique;
    never a guess."""
    forms = set(variant_forms(variant)) | set(mt_forms(variant))
    for alias in aliases:
        forms |= set(variant_forms(alias))
    return sorted(forms)


class MatchReport(Strict):
    """Which forms were found as whole names in one text, and the route: `title_or_abstract` text only, since these records carry no more."""

    forms_found: Tuple[str, ...]
    matched: bool


def match_text(text: str, forms: Sequence[str]) -> MatchReport:
    """The forms that occur in `text` as whole names (`find_forms` of the base package)."""
    found = tuple(find_forms(text, list(forms)))
    return MatchReport(forms_found=found, matched=bool(found))


# ----------------------------------------------------------------------------- normalised mentions (this package's own shape)
class NormalisedMention(Strict):
    """One mention of a gene, a variant or a disease in one record, as a text-mining service would give it once mapped onto this shape (UNVERIFIED mapping)."""

    pmid: str
    kind: Literal["gene", "variant", "disease"]
    text: str
    identifier: str
    section: Literal["abstract", "fulltext"]

    @field_validator("pmid")
    @classmethod
    def _pmid(cls, value: str) -> str:
        if not _PMID.match(value):
            raise ValueError("a PMID is 1 to 9 digits")
        return value

    @field_validator("text", "identifier")
    @classmethod
    def _short(cls, value: str) -> str:
        if not 0 < len(value) <= 120:
            raise ValueError("text and identifier are short")
        return value


PUBTATOR_POLICY = AdapterPolicy(
    source="PubTator 3 (not read)",
    host="www.ncbi.nlm.nih.gov",
    base_url="https://www.ncbi.nlm.nih.gov/research/pubtator3-api/",
    min_interval_s=0.34,
    rate_limit_note="about 3 requests per second, second-hand (SB3 section 3, from A4); UNVERIFIED.",
    terms_note="UNVERIFIED: the documentation pages returned only a title (SB3 section 3).",
    licence_note="UNVERIFIED: no register row. Class D until a person reads the terms (SB3-D7).",
    licence_class="D",
    egress_level=E1,
    egress_note="A gene symbol only. Nothing about a case, no variant string and no phenotype term is sent.",
    auth_note="None.",
    plan_sections=("SB3 section 3", "SB3-D7"),
    unverified=("both request paths", "the rate limit", "the terms", "the response shape and its mapping onto NormalisedMention"),
)


@dataclass(frozen=True, kw_only=True)
class MentionsResult(ConnectorResult):
    """The mentions read from one response."""

    mentions: Tuple[NormalisedMention, ...]


class PubTatorSearch(Adapter):
    """A gene search request for PubTator 3. Refuses to build anything until a person has said the terms were read (SB3-D7)."""

    name = "pubtator3.search"
    policy = PUBTATOR_POLICY
    fixture_kind = SYNTHETIC

    def build_request(self, *, gene: str, terms_read: bool = False) -> Request:
        """The GET request for one gene symbol; `terms_read` must be true (a person's statement, not a default)."""
        if terms_read is not True:
            raise InvalidArgumentError("the PubTator 3 terms and endpoints have not been read (SB3-D7), so no request is built")
        if not isinstance(gene, str) or not _GENE.match(gene):
            raise InvalidArgumentError("the gene is a short symbol")
        return make_request("GET", PUBTATOR_SEARCH_URL, params={"text": require_search_text(gene, allow_variant=False)}, headers={"accept": "application/json"})

    def parse_response(self, request: Request, response: Response, *, retrieved_at: str) -> MentionsResult:
        """Read the package's own normalised shape: `{"mentions": [{pmid, kind, text, identifier, section}]}`. Any other shape is a parse error."""
        body = require_mapping(self._json(response, request), "response")
        mentions: List[NormalisedMention] = []
        for entry in require_list(body.get("mentions"), "mentions"):
            item = require_mapping(entry, "mention")
            try:
                mentions.append(
                    NormalisedMention(
                        pmid=as_str(item.get("pmid")),
                        kind=as_str(item.get("kind")),  # type: ignore[arg-type]
                        text=as_str(item.get("text")),
                        identifier=as_str(item.get("identifier")),
                        section=as_str(item.get("section")),  # type: ignore[arg-type]
                    )
                )
            except ValueError:
                raise ParseError("a mention does not fit the normalised shape") from None
        return MentionsResult(**self._envelope(request, response, retrieved_at, returned_count=len(mentions)), mentions=tuple(mentions))


def parse_litvar_fixture(body: bytes) -> Tuple[NormalisedMention, ...]:
    """Mentions from a LitVar 2 fixture in the normalised shape. No request builder exists: no LitVar 2 endpoint was read (SB3 section 3, UNVERIFIED)."""
    try:
        data = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        raise ParseError("the fixture is not valid JSON") from None
    items = require_list(require_mapping(data, "fixture").get("mentions"), "mentions")
    out: List[NormalisedMention] = []
    for entry in items:
        item = require_mapping(entry, "mention")
        try:
            out.append(NormalisedMention(**{key: as_str(item.get(key)) for key in ("pmid", "kind", "text", "identifier", "section")}))  # type: ignore[arg-type]
        except ValueError:
            raise ParseError("a mention does not fit the normalised shape") from None
    return tuple(out)


def apply_mentions(
    records: Sequence[LiteratureRecord], mentions: Sequence[NormalisedMention], *, variant_ids: Sequence[str], settings: Settings = DEFAULT_SETTINGS
) -> Tuple[LiteratureRecord, ...]:
    """Records with `match_basis` raised where a normalised variant mention names one of `variant_ids`: `fulltext_results` for a full-text mention,
    else `abstract`.

    Under the default setting (terms unread) the records come back unchanged: the service output is not used before a person has read its terms (SB3-D7).
    A record is never lowered, and no text is copied from a mention into a record.
    """
    if not settings.text_mining_terms_read:
        return tuple(records)
    wanted = {v.lower() for v in variant_ids}
    best: Dict[str, str] = {}
    for mention in mentions:
        if mention.kind == "variant" and mention.identifier.lower() in wanted:
            route = "fulltext_results" if mention.section == "fulltext" else "abstract"
            if best.get(mention.pmid) != "fulltext_results":
                best[mention.pmid] = route
    rank = {"fulltext_results": 0, "abstract": 1, "gene_only": 2, None: 3}
    out: List[LiteratureRecord] = []
    for record in records:
        route: Optional[str] = best.get(record.id.split(":", 1)[-1]) if record.id.startswith("PMID:") else None
        if route is not None and rank[route] < rank[record.match_basis]:
            out.append(record.model_copy(update={"match_basis": route}))
        else:
            out.append(record)
    return tuple(out)
