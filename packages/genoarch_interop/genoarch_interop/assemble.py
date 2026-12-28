"""Put the pieces together: a CaseSpec (from a Phenopacket or built by the caller) plus a read VCF and a read PED (SF4 task 13, the intake contract).

`attach_genotypes` takes a case that holds no variants, pedigree or assembly, the keys of a VCF that was read, and optionally the pedigree of a PED that was
read. It links the VCF's samples to the PED's people (by the same name, or by the caller's `links`), writes the calls by member, and returns a new case with
the assembly, the variants and the pedigree set. It refuses rather than guesses: a case that already has genotype data, a VCF that was refused, more than 25
distinct keys, or a proband that cannot be told apart. A sample that is not in the pedigree is dropped and counted, and a proband with no sample gets `nocall`.
Conflicting calls for one key (the same key from two records) become `nocall` and are counted.
"""
from __future__ import annotations

from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Optional

from genoarch_schema import Abstention, AbstentionReason, CaseSpec, ResolveWith
from pydantic import ValidationError

from .pedigree import MAX_PEDIGREE
from .phenopacket_in import MAX_VARIANTS
from .vcf import VcfRead

ASSEMBLE_CODES: dict[str, tuple[str, tuple[str, ...]]] = {
    "E_VCF_NOT_READ": ("the VCF was refused or is missing", ()),
    "E_PED_NOT_READ": ("the PED was refused", ()),
    "E_CASE_HAS_GENOTYPES": ("the case already has variants, a pedigree or an assembly; attach to a case without them", ("remove_variants_from_case",)),
    "E_CAP_VARIANTS": ("the file has more than 25 distinct variant keys", ("choose_variants_to_analyse",)),
    "E_PROBAND_SAMPLE_UNKNOWN": ("with no pedigree and more than one sample, the proband's sample must be named", ("name_the_proband_sample",)),
    "E_PROBAND_SAMPLE_NOT_FOUND": ("the named proband sample is not a sample of the VCF", ("name_the_proband_sample",)),
    "E_CASESPEC": ("the assembled case failed CaseSpec validation", ()),
}


@dataclass(frozen=True)
class AttachResult:
    """`case` is the new CaseSpec, or None with a refusal `code`; `warnings` are counts by name (no ids or values)."""

    ok: bool
    case: Optional[CaseSpec]
    code: Optional[str]
    warnings: dict[str, int]

    @property
    def message(self) -> Optional[str]:
        """The static explanation of a refusal code, or None."""
        return None if self.code is None else ASSEMBLE_CODES[self.code][0]

    def to_abstention(self) -> Abstention:
        """A refusal as IMP01's `Abstention` (reason `input_out_of_domain`). Raises ValueError for a case."""
        if self.code is None:
            raise ValueError("a case is not an abstention")
        return Abstention(
            reason=AbstentionReason.INPUT_OUT_OF_DOMAIN, detail=f"{self.code}: {ASSEMBLE_CODES[self.code][0]}"[:300], code=self.code,
            resolves_with=[ResolveWith(action=action) for action in ASSEMBLE_CODES[self.code][1]],
        )


def _refused(code: str, warnings: Optional[Counter] = None) -> AttachResult:
    return AttachResult(False, None, code, dict(sorted((warnings or {}).items())))


class LinkError(ValueError):
    """The samples cannot be linked: `code` is `E_PROBAND_SAMPLE_UNKNOWN` or `E_PROBAND_SAMPLE_NOT_FOUND`."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def link_members(
    vcf: VcfRead, ped: Any = None, *, links: Optional[Mapping[str, str]] = None, proband_sample: Optional[str] = None,
) -> tuple[dict[str, str], Counter]:
    """Map each VCF sample pseudonym (`V1` ...) to a member id (`P`, `F`, ...). Returns the map and the warning counts; raises `LinkError` on a refusal."""
    warnings: Counter = Counter()
    by_name = vcf.client_only.sample_map
    out: dict[str, str] = {}
    if ped is None:
        if not by_name:
            return {}, warnings
        if proband_sample is None:
            if len(by_name) > 1:
                raise LinkError("E_PROBAND_SAMPLE_UNKNOWN")
            return {next(iter(by_name.values())): "P"}, warnings
        if proband_sample not in by_name:
            raise LinkError("E_PROBAND_SAMPLE_NOT_FOUND")
        out[by_name[proband_sample]] = "P"
        warnings["SAMPLE_NOT_IN_PEDIGREE"] += len(by_name) - 1
        return out, warnings
    for name, pseudonym in by_name.items():
        iid = (links or {}).get(name, name)
        member = ped.client_only.id_map.get(iid)
        if member is None:
            warnings["SAMPLE_NOT_IN_PEDIGREE"] += 1
            continue
        out[pseudonym] = member
    return out, warnings


def _merge(per_key: dict[str, list[dict[str, str]]], warnings: Counter) -> dict[str, dict[str, str]]:
    merged: dict[str, dict[str, str]] = {}
    for key, entries in per_key.items():
        calls: dict[str, str] = {}
        for entry in entries:
            for member, call in entry.items():
                if member in calls and calls[member] != call:
                    warnings["CALL_CONFLICT"] += 1
                    calls[member] = "nocall"
                else:
                    calls.setdefault(member, call)
        merged[key] = calls
    return merged


def attach_genotypes(
    case: CaseSpec, vcf: Optional[VcfRead], ped: Any = None, *, links: Optional[Mapping[str, str]] = None, proband_sample: Optional[str] = None,
) -> AttachResult:
    """Return a new case with the VCF's keys as variants, the PED's people as the pedigree and the VCF's build as the assembly (see the module docstring)."""
    if vcf is None or not vcf.ok or vcf.build is None:
        return _refused("E_VCF_NOT_READ")
    if ped is not None and not ped.ok:
        return _refused("E_PED_NOT_READ")
    if case.variants or case.pedigree or case.assembly is not None:
        return _refused("E_CASE_HAS_GENOTYPES")
    keys = vcf.keys
    if len(keys) > MAX_VARIANTS:
        return _refused("E_CAP_VARIANTS")
    try:
        sample_member, warnings = link_members(vcf, ped, links=links, proband_sample=proband_sample)
    except LinkError as error:
        return _refused(error.code)
    per_key: dict[str, list[dict[str, str]]] = {key: [] for key in keys}
    for variant in vcf.variants:
        per_key[variant.key].append({sample_member[s]: c for s, c in variant.calls.items() if s in sample_member})
    merged = _merge(per_key, warnings)
    members = [dict(m) for m in ped.members] if ped is not None else []
    if ped is not None and len(members) > MAX_PEDIGREE:
        return _refused("E_CASESPEC", warnings)
    if ped is not None and case.sex != "unknown":
        proband_sex = next((m["sex"] for m in members if m["id"] == "P"), "unknown")
        if proband_sex not in ("unknown", case.sex):
            warnings["PROBAND_SEX_DISAGREES"] += 1
    variants = []
    for key in keys:
        calls = dict(sorted(merged[key].items()))
        if "P" not in calls:
            calls["P"] = "nocall"
            warnings["PROBAND_CALL_ADDED_NOCALL"] += 1
        variants.append({"key": key, "calls": calls})
    data = case.model_dump(mode="json")
    data.update({"assembly": vcf.build, "variants": variants, "pedigree": members})
    try:
        built = CaseSpec.model_validate(data)
    except ValidationError:
        return _refused("E_CASESPEC", warnings)
    return AttachResult(True, built, None, dict(sorted(warnings.items())))


__all__ = ["ASSEMBLE_CODES", "AttachResult", "LinkError", "attach_genotypes", "link_members"]
