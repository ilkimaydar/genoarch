"""HGVS policy as a gate (SF4 task 4, D-SF4-2): a variant written as HGVS becomes a key, an unresolved record, or a refusal. It is not a validator.

What the gate does, offline and without echoing the input:

* It accepts a VERSIONED RefSeq accession (`NC_`, `NM_`, `NR_`) with a coordinate type that fits it (`g.` or `m.` on `NC_`, `c.` on `NM_`, `n.` on
  `NR_`) and a position and edit written in the grammar below. Everything else is refused with a code, and each code carries the S19 or SF4
  reason code it corresponds to.
* A genomic single-base substitution on a chromosome accession of a supported build becomes a key (`NC_000007.14:g.100000100C>T` is
  `7-100000100-C-T` on GRCh38). The build comes from the accession version; a declared build that disagrees is `E_HGVS_BUILD_CONFLICT`.
  The mitochondrial accession names both builds, so a build must be declared for it.
* A transcript description (`c.`, `n.`) cannot become a key without the F5 transcript snapshot, and a genomic insertion, deletion, duplication,
  inversion or delins cannot without the reference sequence. These are `unresolved`, never guessed: the result carries an `Abstention` that names
  what would resolve it (`supply_transcript_snapshot`, `supply_reference_sequence`; both action names are my picks, no spec names them).
* A transcript description also needs a declared build, because the later c. to g. step is per build (SF4: strings without a build are refused).

Grammar (a format filter, in the spirit of S19's `HgvsC` filter and not HGVS validation; the HGVS text itself was not read here, UNVERIFIED):
position `[0-9]+` for `g.` and `m.`; `[-*]?[0-9]+([+-][0-9]+)?` for `c.` and `n.` (S19's `_POS`); an optional range `_` second position; an edit
`X>Y`, `del`, `delN`, `dup`, `dupN`, `insN`, `delinsN`, `inv` or `=` (S19's `_EDIT`). Allele and uncertainty notation (`[ ]`, `;`, `( )`, `?`) is refused
as syntax. Nothing here calls a service: VariantValidator and similar services send variants to a third party and are not used (D-SF4-2).
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Optional

from genoarch_schema import Abstention, AbstentionReason, ResolveWith

from .contigs import BUILDS, build_status, contig_length, contigs_for_accession, is_unsupported_accession
from .variant_key import normalise_variant

MAX_HGVS_LENGTH = 200
# A10's CaseSpec `HgvsG` pattern, copied from S19's contract (`s19_contract.py`); the gate does not use it, tests show what it rejected.
A10_HGVS_G_PATTERN = r"^(chr)?[\dXYM]+:g\.\d+[ACGT]+>[ACGT]+$"

_G_POS = r"[1-9][0-9]{0,9}"
_C_POS = r"(?:[-*]?[0-9]+(?:[+-][0-9]+)?)"
_EDIT = (
    r"(?:(?P<sub_ref>[ACGT])>(?P<sub_alt>[ACGT])|(?P<del>del[ACGT]*)|(?P<dup>dup[ACGT]*)|(?P<ins>ins[ACGT]+)"
    r"|(?P<delins>delins[ACGT]+)|(?P<inv>inv)|(?P<same>=))"
)
_G_BODY = re.compile(rf"^(?P<start>{_G_POS})(?:_(?P<end>{_G_POS}))?{_EDIT}$")
_C_BODY = re.compile(rf"^(?P<start>{_C_POS})(?:_(?P<end>{_C_POS}))?{_EDIT}$")
_ACCESSION = re.compile(r"^(?P<prefix>[A-Z]{2})_(?P<number>[0-9]{6,9})(?:\.(?P<version>[0-9]{1,3}))?$")
_ENSEMBL = re.compile(r"^ENS[A-Z]{0,3}[TGP][0-9]{11}(?:\.[0-9]{1,3})?$")
_FITS = {"NC": ("g", "m"), "NM": ("c",), "NR": ("n",)}

# code -> (message, S19 code, SF4 code, resolves_with actions). Messages never contain the input.
HGVS_CODES: dict[str, tuple[str, Optional[str], Optional[str], tuple[str, ...]]] = {
    "E_HGVS_INPUT_TYPE": ("an HGVS description must be a string", "HOLD_SCHEMA", None, ()),
    "E_HGVS_SYNTAX": ("the description is not in the accepted accession:type.position-edit form", "HOLD_SCHEMA", None, ()),
    "E_HGVS_NO_ACCESSION": ("the description has no RefSeq accession (a chromosome name is not one)", "HOLD_SCHEMA", None, ("supply_versioned_accession",)),
    "E_HGVS_UNVERSIONED": ("the accession has no version", "HOLD_SCHEMA", None, ("supply_versioned_accession",)),
    "E_HGVS_ACCESSION_UNSUPPORTED": ("only NC_, NM_ and NR_ accessions are accepted", "HOLD_SCHEMA", None, ("supply_versioned_accession",)),
    "E_HGVS_TYPE_MISMATCH": ("the coordinate type does not fit the accession type", "HOLD_SCHEMA", None, ()),
    "E_HGVS_PROTEIN_ONLY": ("a protein description gives no genomic position", "HOLD_SCHEMA", None, ("supply_versioned_accession",)),
    "E_HGVS_NOT_A_VARIANT": ("the description states no change", "HOLD_SCHEMA", None, ()),
    "E_HGVS_BUILD_MISSING": ("a genome build is required and none was declared", "PRIOR_VARIANT_ASSEMBLY_UNKNOWN", None, ("name_genome_build",)),
    "E_HGVS_BUILD_UNKNOWN": ("the build tag or accession version is not one the gate knows", "PRIOR_VARIANT_ASSEMBLY_UNKNOWN", None, ("name_genome_build",)),
    "E_HGVS_BUILD_UNSUPPORTED": ("the build is recognised but only GRCh37 and GRCh38 are supported", None, None, ("lift_over_to_supported_build",)),
    "E_HGVS_BUILD_CONFLICT": ("the declared build disagrees with the accession version", None, "E_ASSEMBLY", ("name_genome_build",)),
    "E_HGVS_POSITION_OUT_OF_RANGE": ("the position lies beyond the end of the contig", None, None, ()),
    "E_HGVS_KEY": ("the substitution could not be turned into a key", None, None, ()),
}
UNRESOLVED_CODES: dict[str, tuple[str, str]] = {
    "HGVS_NEEDS_TRANSCRIPT_SNAPSHOT": ("a transcript description needs the F5 transcript snapshot to become a genomic key", "supply_transcript_snapshot"),
    "HGVS_NEEDS_REFERENCE_SEQUENCE": ("this genomic edit needs the reference sequence to become a key", "supply_reference_sequence"),
}
_EDIT_CLASS = {
    "sub_ref": "substitution", "del": "deletion", "dup": "duplication", "ins": "insertion", "delins": "delins", "inv": "inversion", "same": "identity",
}


@dataclass(frozen=True)
class HgvsGate:
    """The gate's answer: `status` is `keyed`, `unresolved` or `refused`. A key never comes with a code; the other two always have one."""

    status: str
    code: Optional[str] = None
    key: Optional[str] = None
    contig: Optional[str] = None
    build: Optional[str] = None
    accession_prefix: Optional[str] = None
    coordinate_type: Optional[str] = None
    edit_class: Optional[str] = None
    notes: tuple[str, ...] = ()

    @property
    def message(self) -> Optional[str]:
        """The static explanation of the code (no input is echoed)."""
        if self.code in HGVS_CODES:
            return HGVS_CODES[self.code][0]
        return UNRESOLVED_CODES[self.code][0] if self.code in UNRESOLVED_CODES else None

    @property
    def s19_code(self) -> Optional[str]:
        """The S19 reason code this refusal corresponds to (`HOLD_SCHEMA`, `PRIOR_VARIANT_ASSEMBLY_UNKNOWN`), or None."""
        return HGVS_CODES[self.code][1] if self.code in HGVS_CODES else None

    @property
    def sf4_code(self) -> Optional[str]:
        """The SF4 code: `E_ASSEMBLY` for a build conflict, `VARIANT_NEEDS_NORMALISATION` (a warning, not a refusal) for an unresolved description."""
        if self.status == "unresolved":
            return "VARIANT_NEEDS_NORMALISATION"
        return HGVS_CODES[self.code][2] if self.code in HGVS_CODES else None

    @property
    def resolves_with(self) -> tuple[str, ...]:
        """Action names that would settle the case (my picks)."""
        if self.code in HGVS_CODES:
            return HGVS_CODES[self.code][3]
        return (UNRESOLVED_CODES[self.code][1],) if self.code in UNRESOLVED_CODES else ()

    def to_dict(self) -> dict[str, Any]:
        """A JSON-like dict with every field and the two external codes, in a fixed order."""
        return {
            "status": self.status, "code": self.code, "key": self.key, "contig": self.contig, "build": self.build, "accession_prefix": self.accession_prefix,
            "coordinate_type": self.coordinate_type, "edit_class": self.edit_class, "s19_code": self.s19_code, "sf4_code": self.sf4_code,
            "notes": list(self.notes),
        }

    def to_abstention(self) -> Abstention:
        """The refusal or the unresolved description as IMP01's `Abstention`. Raises ValueError for a key.

        A refusal is `input_out_of_domain`; an unresolved description is `ambiguous_mapping` (valid input that has no single key with what was
        supplied; my pick). `resolves_with` names what to supply.
        """
        if self.status == "keyed" or self.code is None or self.message is None:
            raise ValueError("a key is not an abstention")
        reason = AbstentionReason.AMBIGUOUS_MAPPING if self.status == "unresolved" else AbstentionReason.INPUT_OUT_OF_DOMAIN
        return Abstention(
            reason=reason, detail=f"{self.code}: {self.message}"[:300], code=self.code, resolves_with=[ResolveWith(action=a) for a in self.resolves_with],
        )


def _refuse(code: str, **fields: Any) -> HgvsGate:
    return HgvsGate(status="refused", code=code, **fields)


def _declared_build(build: Any) -> tuple[Optional[str], Optional[HgvsGate]]:
    """`(build, None)` for a usable tag, `(None, None)` when none was declared, `(None, refusal)` for a tag that is not usable."""
    if build is None:
        return None, None
    canonical, problem = build_status(build)
    if canonical is None:
        return None, _refuse("E_HGVS_BUILD_UNSUPPORTED" if problem == "unsupported" else "E_HGVS_BUILD_UNKNOWN")
    return canonical, None


def _shape_ok(edit: str, start: str, end: Optional[str], genomic: bool) -> bool:
    """Position rules that the regular expression cannot state: substitutions are one position, an insertion sits between two neighbours, ranges run upward."""
    if edit == "sub_ref":
        return end is None
    if not genomic:
        return True  # transcript positions carry offsets and markers; order is not checked without the snapshot
    if end is None:
        return edit not in ("ins", "inv")
    first, last = int(start), int(end)
    if edit == "ins":
        return last == first + 1
    return last > first


def gate_hgvs(text: Any, *, build: Any = None) -> HgvsGate:
    """Gate one HGVS description; see the module docstring. `build` is a tag such as `hg38` or `GRCh37` and is optional for `NC_` chromosome accessions."""
    if not isinstance(text, str):
        return _refuse("E_HGVS_INPUT_TYPE")
    if len(text) > MAX_HGVS_LENGTH or text != text.strip() or not text.isascii():
        return _refuse("E_HGVS_SYNTAX")
    head, colon, tail = text.partition(":")
    if not colon or ":" in tail:
        return _refuse("E_HGVS_NO_ACCESSION" if not colon else "E_HGVS_SYNTAX")
    match = _ACCESSION.match(head)
    if match is None:
        return _refuse("E_HGVS_ACCESSION_UNSUPPORTED" if _ENSEMBL.match(head) else "E_HGVS_NO_ACCESSION")
    prefix, version = match.group("prefix"), match.group("version")
    if version is None:
        return _refuse("E_HGVS_UNVERSIONED", accession_prefix=prefix)
    if prefix not in _FITS:
        return _refuse("E_HGVS_PROTEIN_ONLY" if prefix == "NP" else "E_HGVS_ACCESSION_UNSUPPORTED", accession_prefix=prefix)
    coordinate, dot, body = tail[:1], tail[1:2], tail[2:]
    if dot != "." or coordinate not in tuple("gcnmpor"):
        return _refuse("E_HGVS_SYNTAX", accession_prefix=prefix)
    if coordinate == "p":
        return _refuse("E_HGVS_PROTEIN_ONLY", accession_prefix=prefix)
    if coordinate not in _FITS[prefix]:
        return _refuse("E_HGVS_TYPE_MISMATCH", accession_prefix=prefix, coordinate_type=coordinate)
    declared, bad = _declared_build(build)
    if bad is not None:
        return HgvsGate(status="refused", code=bad.code, accession_prefix=prefix, coordinate_type=coordinate)
    genomic = prefix == "NC"
    parsed = (_G_BODY if genomic else _C_BODY).match(body)
    if parsed is None:
        return _refuse("E_HGVS_SYNTAX", accession_prefix=prefix, coordinate_type=coordinate)
    edit = next(name for name in _EDIT_CLASS if parsed.group(name) is not None)
    edit_class = _EDIT_CLASS[edit]
    shared = {"accession_prefix": prefix, "coordinate_type": coordinate, "edit_class": edit_class}
    if edit == "same":
        return _refuse("E_HGVS_NOT_A_VARIANT", **shared)
    if not _shape_ok(edit, parsed.group("start"), parsed.group("end"), genomic):
        return _refuse("E_HGVS_SYNTAX", **shared)
    if not genomic:
        if declared is None:
            return _refuse("E_HGVS_BUILD_MISSING", **shared)
        return HgvsGate(status="unresolved", code="HGVS_NEEDS_TRANSCRIPT_SNAPSHOT", build=declared, **shared)
    places = contigs_for_accession(head)
    if not places:
        return _refuse("E_HGVS_BUILD_UNSUPPORTED" if is_unsupported_accession(head) else "E_HGVS_BUILD_UNKNOWN", **shared)
    contig = places[0][1]
    builds = sorted({b for b, _ in places})
    if declared is not None and declared not in builds:
        return _refuse("E_HGVS_BUILD_CONFLICT", **shared)
    if declared is None and len(builds) > 1:  # the mitochondrion is the same accession in both builds
        return _refuse("E_HGVS_BUILD_MISSING", **shared)
    resolved = declared or builds[0]
    if coordinate == "m" and contig != "MT":
        return _refuse("E_HGVS_TYPE_MISMATCH", **shared)
    notes = ["BUILD_FROM_ACCESSION"] if declared is None else []
    last = int(parsed.group("end") or parsed.group("start"))
    if int(parsed.group("start")) > contig_length(resolved, contig) or last > contig_length(resolved, contig):
        return _refuse("E_HGVS_POSITION_OUT_OF_RANGE", build=resolved, contig=contig, **shared)
    if edit != "sub_ref":
        return HgvsGate(status="unresolved", code="HGVS_NEEDS_REFERENCE_SEQUENCE", build=resolved, contig=contig, notes=tuple(notes), **shared)
    result = normalise_variant(contig, int(parsed.group("start")), parsed.group("sub_ref"), parsed.group("sub_alt"), build=resolved)
    if not result.ok:
        return _refuse("E_HGVS_NOT_A_VARIANT" if result.code == "E_NOT_A_VARIANT" else "E_HGVS_KEY", build=resolved, contig=contig, **shared)
    return HgvsGate(status="keyed", key=result.key, build=resolved, contig=contig, notes=tuple(notes + ["REF_NOT_CHECKED"]), **shared)


__all__ = ["A10_HGVS_G_PATTERN", "BUILDS", "HGVS_CODES", "UNRESOLVED_CODES", "HgvsGate", "gate_hgvs"]
