"""Vocabulary adapters: genotype to call word, PED rows, build words, inheritance words, as-of arguments.

Rows: IFC01-GTVOCAB, IFC01-PEDCODES, IFC01-BUILDCHM13, IFC01-S02BUILD, IFC01-S03BUILD, IFC01-MOIVOCAB, IFC01-S05MOIUNK, IFC01-ASOF (IFC04 themes TH03,
TH05, TH06 and TH07). Each function
maps between words that two shipped packages already use and refuses a word it does not know; none of them guesses. TH06 carries an owner decision (inheritance
and tier words); the only choices made here are refusals, so no value stands in for the owner.
"""
from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Optional, get_args

from genoarch_annotate.codes import BUILD_UNSUPPORTED, S03_MESSAGES, S03_RESOLVES
from genoarch_annotate.codes import abstention as _s03_abstention
from genoarch_interop import normalise_build
from genoarch_reconcile.models_s05 import Moi as S05_MOI
from genoarch_schema.case import Build, Call, Inheritance

from .errors import HandoffRefused

CALLS: tuple[str, ...] = get_args(Call)
SCHEMA_MOI: tuple[str, ...] = get_args(Inheritance)
SCHEMA_BUILDS: tuple[str, ...] = get_args(Build)
CHM13_TAGS = ("CHM13", "T2T-CHM13", "T2T_CHM13")  # the S02 word is `CHM13`; the schema word is `T2T_CHM13` (IFC01-S02BUILD); other spellings UNVERIFIED
_SEX_CHROM = frozenset({"X", "Y"})
_DAY = re.compile(r"^[0-9]{4}-(?:0[1-9]|1[0-2])-(?:0[1-9]|[12][0-9]|3[01])$")


# ---- genotype to call ------------------------------------------------------------------------------------------------------------


def _alleles(gt: Any) -> Optional[tuple[Optional[int], ...]]:
    if gt is None:
        return None
    if isinstance(gt, str):
        parts = re.split(r"[/|]", gt.strip())
        raw: Sequence[Any] = [None if p in (".", "") else (int(p) if p.isdigit() else -1) for p in parts]
    elif isinstance(gt, (tuple, list)):
        raw = gt
    else:
        raise HandoffRefused("GENOTYPE_UNUSABLE")
    out: list[Optional[int]] = []
    for allele in raw:
        if allele is None:
            out.append(None)
        elif isinstance(allele, int) and not isinstance(allele, bool) and 0 <= allele <= 1:
            out.append(allele)
        else:
            raise HandoffRefused("GENOTYPE_UNUSABLE")  # more than one alternate allele, or not an allele: S02 splits multiallelic records first
    if not 1 <= len(out) <= 2:
        raise HandoffRefused("GENOTYPE_UNUSABLE")
    return tuple(out)


def call_from_genotype(gt: Any, *, chrom: Optional[str] = None, sex: Optional[str] = None, non_par: bool = False) -> str:
    """The CaseSpec call word (`ref`, `het`, `hom`, `hemi`, `nocall`) for an S02 genotype such as `(0, 1)`, `"0/1"`, `"1"` or `None`.

    A missing allele or no genotype is `nocall`; it is never read as `ref`. On the non-pseudoautosomal part of X or Y a male has one copy, so `1` or `(1, 1)` is
    `hemi`; whether a position is in that part is for the caller to say (`non_par`), because no table of the regions was read for this package, and the
    sex has to
    be given or the call is refused (`SEX_NEEDED_FOR_SEX_CHROMOSOME`). A het call in a male on that part, a haploid call elsewhere, or a second alternate allele
    is refused (`GENOTYPE_UNUSABLE`).
    """
    sex_chrom = non_par and (chrom is None or chrom in _SEX_CHROM)
    if sex_chrom and sex not in ("M", "F"):
        raise HandoffRefused("SEX_NEEDED_FOR_SEX_CHROMOSOME")
    alleles = _alleles(gt)
    if alleles is None or any(a is None for a in alleles):
        return "nocall"
    present = tuple(a for a in alleles if a is not None)
    if len(present) == 1 or (sex_chrom and sex == "M"):
        if not (sex_chrom and sex == "M") or len(set(present)) != 1:
            raise HandoffRefused("GENOTYPE_UNUSABLE")
        return "hemi" if present[0] == 1 else "ref"
    return {0: "ref", 1: "het", 2: "hom"}[sum(present)]


# ---- PED rows for S03 ------------------------------------------------------------------------------------------------------------

_PED_SEX = {"M": "1", "F": "2", "unknown": "0"}
_PED_PHENO = {"affected": "2", "unaffected": "1", "unknown": "0"}


def ped_rows(members: Sequence[Mapping[str, Any]], *, family: str = "FAM1") -> list[dict[str, str]]:
    """PED rows (`FID IID PAT MAT SEX PHENO` as strings) for S03, from CaseSpec members (`id`, `father`, `mother`, `sex`, `affected`).

    The platform keeps its own words (`M`, `F`, `affected`) and PED digits stay at this edge (IFC01-PEDCODES); a founder's parents are `0`, the PED convention.
    The proband is not marked in a PED file, so S03's own `proband` argument stays the caller's to give.
    """
    rows: list[dict[str, str]] = []
    for member in members:
        try:
            rows.append({
                "FID": family, "IID": str(member["id"]), "PAT": str(member.get("father") or "0"), "MAT": str(member.get("mother") or "0"),
                "SEX": _PED_SEX[member.get("sex", "unknown")], "PHENO": _PED_PHENO[member.get("affected", "unknown")],
            })
        except (KeyError, TypeError) as error:
            raise HandoffRefused("PEDIGREE_INVALID", cause="member") from error
    return rows


# ---- builds ----------------------------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class BuildDecision:
    """`build` is the CaseSpec build word; `supported` says whether S03, S04 and S20 can take it; `abstention` is the S03-shaped abstention to end the case
    with when they cannot (S03 section 5, BUILD_UNSUPPORTED), or None."""

    build: str
    supported: bool
    abstention: Optional[dict[str, Any]]


def chain_build(tag: Any) -> BuildDecision:
    """The build word of the chain for an S02 build tag.

    `GRCh37`, `GRCh38`, `hg19` and `hg38` map through `genoarch_interop.normalise_build`. `CHM13` becomes the schema's `T2T_CHM13`, which S03 does not support:
    the case ends with the coded abstention, not a crash. `None` or an unknown tag gives `UNKNOWN` with the same abstention: nothing is assumed to be GRCh38.
    """
    normal = normalise_build(tag)
    if normal is not None:
        return BuildDecision(normal, True, None)
    word = "T2T_CHM13" if tag in CHM13_TAGS else "UNKNOWN"
    note = _s03_abstention(BUILD_UNSUPPORTED, S03_MESSAGES, S03_RESOLVES[BUILD_UNSUPPORTED], build=word)
    return BuildDecision(word, False, note)


# ---- inheritance words -----------------------------------------------------------------------------------------------------------


def moi_to_schema(word: Any) -> str:
    """The CaseSpec inheritance word for a word from S16 (`AD`, `AR`, `XL`, `MT`, `unknown`), S19 (`UNKNOWN`) or the schema itself.

    `XL` is refused: the schema has `XLD` and `XLR` and a bare `XL` does not say which (IFC01-MOIVOCAB); the adapter never picks XLR.
    """
    if word == "XL":
        raise HandoffRefused("MOI_X_LINKED_AMBIGUOUS")
    if word == "UNKNOWN":
        return "unknown"
    if isinstance(word, str) and word in SCHEMA_MOI:
        return word
    raise HandoffRefused("MOI_UNKNOWN_WORD")


def moi_for_s05(word: Any) -> Optional[str]:
    """The S05 `Moi` word, or None for `unknown`: S05's vocabulary has no unknown member, so the entry is dropped and the gene keeps no stated inheritance
    (IFC01-S05MOIUNK). A word that is not a platform word is refused."""
    schema = moi_to_schema(word)
    return None if schema == "unknown" else schema if schema in get_args(S05_MOI) else None


# ---- as-of arguments -------------------------------------------------------------------------------------------------------------


def as_of_date(value: Any) -> str:
    """A calendar day `YYYY-MM-DD` for a day, or for a timestamp that begins with one (the part after `T` is cut). Anything else is refused (`ASOF_INVALID`);
    no date is read from a clock here."""
    if isinstance(value, str):
        day = value[:10] if re.match(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}T", value) else value
        if _DAY.match(day):
            return day
    raise HandoffRefused("ASOF_INVALID")


__all__ = [
    "CALLS", "CHM13_TAGS", "SCHEMA_BUILDS", "SCHEMA_MOI", "BuildDecision", "as_of_date", "call_from_genotype", "chain_build", "moi_for_s05", "moi_to_schema",
    "ped_rows",
]
