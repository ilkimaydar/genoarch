"""S3-03 remainder: the VCF-style key to the gnomAD id and to SPDI, and the way back for single-position substitutions (S03 section 10).

* A canonical key (`chrom-pos-ref-alt`, positions 1-based, as `genoarch_interop` writes it) is the gnomAD variant id for contigs 1 to 22, X and Y: the gnomAD
  client of the sibling package already sends keys unchanged. How gnomAD spells the mitochondrial contig is not read from any file here (UNVERIFIED),
  so MT is refused.
* SPDI is `accession:position:deleted:inserted` with a 0-based position and the shared prefix and suffix cut off (S03 section 4.3 gives the example
  VCF 5227002 T>A as `NC_000011.10:5227001:T:A`). The accession comes from the `genoarch_interop` contig table of the build (GRCh37 or GRCh38).
* SPDI to key is built only where no reference base is needed: a substitution or a delins with both parts non-empty and already minimal. An insertion or a
  deletion needs the base before the change, so it is refused (no reference sequence is read here).
Every refusal is an `IdentifierError` whose text names the rule and never repeats the input.
"""

from __future__ import annotations

import re
from typing import Tuple

from genoarch_interop import contig_accession, format_key
from genoarch_interop.contigs import BUILDS, contigs_for_accession
from genoarch_interop.variant_key import KEY_PATTERN

_SPDI = re.compile(r"^(NC_[0-9]{6}\.[0-9]{1,3}):([0-9]{1,10}):([ACGT]{0,50}):([ACGT]{0,50})\Z")  # \Z, not $: a line break after the text is not accepted


class IdentifierError(ValueError):
    """The text is not an identifier this mapper converts. The message names the rule and never repeats what was typed."""


def _key_parts(key: object) -> Tuple[str, int, str, str]:
    # fullmatch: the interop pattern ends in `$`, which also accepts a line break after the key (reported in the README of genoarch_annotate_ext)
    if not isinstance(key, str) or KEY_PATTERN.fullmatch(key) is None:
        raise IdentifierError("not a canonical key (chrom-pos-ref-alt with bases A, C, G, T)")
    contig, pos, ref, alt = key.split("-")
    return contig, int(pos), ref, alt


def _check_build(build: object) -> str:
    if build not in BUILDS:
        raise IdentifierError("the build must be GRCh37 or GRCh38")
    return str(build)


def gnomad_id(key: str) -> str:
    """The gnomAD variant id of a canonical key (the same text). The mitochondrial contig is refused: its gnomAD spelling is UNVERIFIED here."""
    contig, _, _, _ = _key_parts(key)
    if contig == "MT":
        raise IdentifierError("the gnomAD spelling of the mitochondrial contig is not known here")
    return key


def key_to_spdi(key: str, build: str) -> str:
    """The SPDI string of a canonical key on a supported build: accession, 0-based position of the first changed base, deleted bases, inserted bases."""
    contig, pos, ref, alt = _key_parts(key)
    accession = contig_accession(_check_build(build), contig)
    start = pos - 1
    while ref and alt and ref[0] == alt[0]:
        ref, alt, start = ref[1:], alt[1:], start + 1
    while ref and alt and ref[-1] == alt[-1]:
        ref, alt = ref[:-1], alt[:-1]
    return "%s:%d:%s:%s" % (accession, start, ref, alt)


def spdi_to_key(spdi: str, build: str) -> str:
    """The canonical key of an SPDI substitution (or minimal delins) on a supported build. An insertion or a deletion is refused: it needs a reference base."""
    build = _check_build(build)
    match = _SPDI.match(spdi) if isinstance(spdi, str) else None
    if match is None:
        raise IdentifierError("not an SPDI string of the form NC accession, 0-based position, deleted bases, inserted bases")
    accession, start, deleted, inserted = match.group(1), int(match.group(2)), match.group(3), match.group(4)
    contigs = [contig for named, contig in contigs_for_accession(accession) if named == build]
    if not contigs:
        raise IdentifierError("the accession is not a primary chromosome of this build")
    if not deleted or not inserted:
        raise IdentifierError("an insertion or a deletion needs the reference base before the change, which is not read here")
    if deleted[0] == inserted[0] or deleted[-1] == inserted[-1]:
        raise IdentifierError("the SPDI string is not minimal (the deleted and inserted bases share an end)")
    try:
        return format_key(contigs[0], start + 1, deleted, inserted)
    except ValueError:
        raise IdentifierError("the parts do not make a canonical key") from None


__all__ = ["IdentifierError", "gnomad_id", "key_to_spdi", "spdi_to_key"]
