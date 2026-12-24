"""Structural input guards run by `build_request`.

These are defence in depth, not the egress gate. The gate is `egress.send` (SF3 section 4.6: ceiling, provider terms,
consent ledger, privacy assessment), which sits above this package. A guard here refuses an input whose shape cannot be a
public identifier (an email-like string, control characters, a URL, an HPO id in a literature query, an oversize string).
Error messages name the rule and never repeat the value.
"""

from __future__ import annotations

import re
from typing import Sequence

from .errors import EgressRefusedError, InvalidArgumentError

_AT = "@"
_EMAIL_LIKE = re.compile(r"[\w.+-]+" + _AT + r"[\w-]+(?:\.[\w-]+)+")
_CONTROL = re.compile(r"[\x00-\x1f\x7f]")
_URL_LIKE = re.compile(r"[a-z][a-z0-9+.-]*://", re.I)
_HPO_ID = re.compile(r"\bHP:[0-9]{7}\b", re.I)
_VARIANT_LIKE = re.compile(
    r"\b[cgmnpr]\.[0-9*_+-]"  # HGVS body: c.8038A>G, g.48760301C>T
    r"|\bp\.\(?[a-z]{1,3}[0-9]+"  # HGVS protein: p.Arg123Cys, p.(R123C)
    r"|\brs[0-9]{3,}\b"  # dbSNP id
    r"|\b(?:chr)?(?:[0-9]{1,2}|[XYM]|MT)[-:][0-9]{3,}[-:][ACGT]+[-:>][ACGT]+\b",  # chrom-pos-ref-alt
    re.I,
)

_GENE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,38}@?\Z")
_UNIPROT = re.compile(r"^(?:[OPQ][0-9][A-Z0-9]{3}[0-9]|[A-NR-Z][0-9](?:[A-Z][A-Z0-9]{2}[0-9]){1,2})(?:-[0-9]{1,3})?\Z")
_ENSEMBL_GENE = re.compile(r"^ENSG[0-9]{11}(?:\.[0-9]{1,3})?\Z")
_CHEMBL_ID = re.compile(r"^CHEMBL[0-9]{1,10}\Z")
_PMID = re.compile(r"^[1-9][0-9]{0,8}\Z")
_HPO = re.compile(r"^HP:[0-9]{7}\Z")
_CURIE = re.compile(r"^[A-Za-z][A-Za-z0-9_.-]{0,19}:[A-Za-z0-9_.-]{1,40}\Z")
_BIOLINK = re.compile(r"^biolink:[A-Za-z]{1,80}\Z")
_CHROM = re.compile(r"^(?:[1-9]|1[0-9]|2[0-2]|X|Y|MT)\Z")
_BASES = re.compile(r"^[ACGT]{1,100}\Z")
_VARIANT_KEY = re.compile(r"^(?P<chrom>[A-Za-z0-9]{1,2})-(?P<pos>[1-9][0-9]{0,9})-(?P<ref>[A-Za-z]{1,100})-(?P<alt>[A-Za-z]{1,100})\Z")

MAX_VEP_VARIANTS = 200
"""Ensembl VEP REST region endpoint: 200 variants per POST (A4 section 2.2)."""
MAX_PHENOTYPE_TERMS = 100
"""Cap on HPO ids in one request. This package's pick (URL length); no source sets it."""


def _refuse(rule: str) -> EgressRefusedError:
    return EgressRefusedError(rule)


def _check_str(value: object, rule: str) -> str:
    if not isinstance(value, str):
        raise _refuse(f"{rule}: a string is required")
    return value


def looks_like_variant_string(text: str) -> bool:
    """True if the text holds an HGVS expression, an rsID or a chrom-pos-ref-alt string. Such a string is an E2 egress (SF3 section 4.6)."""
    return _VARIANT_LIKE.search(text) is not None


def require_search_text(value: object, *, max_len: int = 200, max_tokens: int = 30, allow_variant: bool = False) -> str:
    """A literature query string: bounded, printable, not email-like, not a URL, with no HPO id (no phenotype leaves, SB3-D6).

    A variant string (HGVS, rsID, coordinates) is refused unless `allow_variant` is true, because sending one is an E2 egress that
    needs the consent-ledger check performed above this package.
    """
    text = _check_str(value, "search text").strip()
    if not text:
        raise _refuse("search text must not be empty")
    if len(text) > max_len or len(text.split()) > max_tokens:
        raise _refuse("search text is too long for a public-identifier query")
    if _CONTROL.search(text):
        raise _refuse("search text must not hold control characters")
    if _EMAIL_LIKE.search(text):
        raise _refuse("search text must not hold an email-like string")
    if _URL_LIKE.search(text):
        raise _refuse("search text must not hold a URL")
    if _HPO_ID.search(text):
        raise _refuse("search text must not hold an HPO id (phenotype terms are E3 and never go to a literature query)")
    if not allow_variant and looks_like_variant_string(text):
        raise _refuse("search text must not hold a variant string (E2 egress needs allow_variant and the consent-ledger check)")
    return text


def require_gene_symbol(value: object) -> str:
    """An HGNC-style gene symbol: letters, digits, dot, underscore, hyphen, and one trailing at-sign for cluster symbols; at most 40 characters."""
    text = _check_str(value, "gene symbol").strip()
    if not _GENE.match(text):
        raise _refuse("gene symbol has an invalid shape")
    return text


def require_uniprot_accession(value: object) -> str:
    """A UniProtKB accession, optionally with an isoform suffix. Format per UniProt's published pattern (UNVERIFIED this session)."""
    text = _check_str(value, "UniProt accession").strip()
    if not _UNIPROT.match(text):
        raise _refuse("UniProt accession has an invalid shape")
    return text


def require_ensembl_gene_id(value: object) -> str:
    """An Ensembl human gene stable id, with an optional version."""
    text = _check_str(value, "Ensembl gene id").strip()
    if not _ENSEMBL_GENE.match(text):
        raise _refuse("Ensembl gene id has an invalid shape")
    return text


def require_chembl_id(value: object) -> str:
    """A ChEMBL id such as CHEMBL123."""
    text = _check_str(value, "ChEMBL id").strip()
    if not _CHEMBL_ID.match(text):
        raise _refuse("ChEMBL id has an invalid shape")
    return text


def require_pmids(values: object, *, max_items: int = 200) -> tuple[str, ...]:
    """One to `max_items` numeric PubMed ids."""
    if isinstance(values, str) or not isinstance(values, Sequence) or not 1 <= len(values) <= max_items:
        raise _refuse(f"PMIDs: between 1 and {max_items} ids are required")
    out = []
    for item in values:
        text = str(item).strip()
        if not _PMID.match(text):
            raise _refuse("a PMID has an invalid shape")
        out.append(text)
    return tuple(out)


def require_uids(values: object, *, max_items: int = 200) -> tuple[str, ...]:
    """One to `max_items` numeric Entrez UIDs (PubMed or ClinVar)."""
    return require_pmids(values, max_items=max_items)


def require_hpo_ids(values: object) -> tuple[str, ...]:
    """One to MAX_PHENOTYPE_TERMS HPO ids. Sending these to a third party is an E3 egress; the caller's gate decides."""
    if isinstance(values, str) or not isinstance(values, Sequence) or not 1 <= len(values) <= MAX_PHENOTYPE_TERMS:
        raise _refuse(f"HPO ids: between 1 and {MAX_PHENOTYPE_TERMS} ids are required")
    out = []
    for item in values:
        text = str(item).strip().upper()
        if not _HPO.match(text):
            raise _refuse("an HPO id has an invalid shape")
        out.append(text)
    if len(set(out)) != len(out):
        raise _refuse("HPO ids must be unique")
    return tuple(out)


def require_curie(value: object, *, prefixes: Sequence[str] | None = None) -> str:
    """A CURIE such as MONDO:0007947, optionally limited to some prefixes."""
    text = _check_str(value, "CURIE").strip()
    if not _CURIE.match(text):
        raise _refuse("CURIE has an invalid shape")
    if prefixes is not None and text.split(":", 1)[0] not in prefixes:
        raise _refuse("CURIE prefix is not allowed here")
    return text


def require_biolink_category(value: object) -> str:
    """A Biolink category CURIE such as biolink:DiseaseToPhenotypicFeatureAssociation."""
    text = _check_str(value, "category").strip()
    if not _BIOLINK.match(text):
        raise _refuse("category must look like biolink:Name")
    return text


def vep_region_line(variant_key: object) -> str:
    """Turn an SF4 variant key 'chrom-pos-ref-alt' into a VEP region line 'chrom pos . ref alt . . .' (S03 section 4.1).

    Chromosome names carry no 'chr' prefix and use MT for the mitochondrion. Only A, C, G, T bases are accepted.
    """
    text = _check_str(variant_key, "variant key").strip()
    match = _VARIANT_KEY.match(text)
    if match is None:
        raise _refuse("variant key must look like chrom-pos-ref-alt")
    chrom, pos, ref, alt = match.group("chrom"), match.group("pos"), match.group("ref").upper(), match.group("alt").upper()
    if not _CHROM.match(chrom):
        raise _refuse("variant key chromosome must be 1-22, X, Y or MT without a chr prefix")
    if not _BASES.match(ref) or not _BASES.match(alt):
        raise _refuse("variant key alleles must be A, C, G or T only")
    if int(pos) > 2**31 - 1:
        raise _refuse("variant key position is out of range")
    return f"{chrom} {pos} . {ref} {alt} . . ."


def require_page_size(value: object, *, low: int = 1, high: int = 100) -> int:
    """A bounded integer page size."""
    if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
        raise InvalidArgumentError(f"page size must be an integer from {low} to {high}")
    return value


def require_non_negative_int(value: object, what: str, *, high: int = 1_000_000) -> int:
    """A bounded non-negative integer (an offset)."""
    if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= high:
        raise InvalidArgumentError(f"{what} must be an integer from 0 to {high}")
    return value


def require_choice(value: object, choices: Sequence[str], what: str) -> str:
    """One of a fixed set of strings. The message lists the allowed names, never the rejected value."""
    if not isinstance(value, str) or value not in choices:
        raise InvalidArgumentError(f"{what} must be one of: {', '.join(choices)}")
    return value


_CURSOR = re.compile(r"^(?:\*|[A-Za-z0-9+/=_.-]{1,200})\Z")
_API_KEY = re.compile(r"^[A-Za-z0-9_-]{8,128}\Z")


def require_cursor_mark(value: object) -> str:
    """A Europe PMC cursor: '*' for the first page, or the opaque `nextCursorMark` text from the previous page."""
    if not isinstance(value, str) or not _CURSOR.match(value):
        raise InvalidArgumentError("cursor mark must be '*' or the token from the previous page")
    return value


def require_api_key(value: object) -> str:
    """An NCBI API key by shape only (letters, digits, hyphen, underscore; 8 to 128 characters). The value is never echoed."""
    if not isinstance(value, str) or not _API_KEY.match(value):
        raise InvalidArgumentError("API key has an invalid shape")
    return value
