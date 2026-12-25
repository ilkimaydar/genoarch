"""Parser for VCF-SV-like text (S20 §4.1, backlog S20-04). Text in, calls and dropped-record codes out; no file reads, no network, no clock.

A record becomes a call when it is S20's: a symbolic ALT, breakend notation, or a length difference of 50 bp or more (S20 §2). The checks are the ones S20 §4.1
lists: END not before POS, SVLEN consistent with END, breakend mates paired, PASS only by default, an explicit CIPOS on a precise ALT inside an IMPRECISE
record.
A record that fails a check is dropped with a code and its line number; the record's text is never kept or echoed. A malformed line never raises: the fuzz
test in the harness (A4) feeds one thousand mutated lines through this function.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import replace
from typing import Optional

from genoarch_interop import normalise_contig

from .constants import MAX_LINE_BYTES, MAX_RECORDS, MIN_SV_LEN, SV_TYPES
from .models import Drop, ParseResult, SvCall

_CONTIG = re.compile(r"^##contig=<(.*)>\s*$")
_BREAKEND = re.compile(r"[\[\]]([^:\[\]]+):([0-9]+)[\[\]]")
_GT = re.compile(r"^[0-9.]([/|][0-9.])*$")
ROLE_NAMES = ("proband", "father", "mother")


def _int(text: object) -> Optional[int]:
    """An ASCII integer (optionally signed) or None; no floats, no spaces, no underscores."""
    if isinstance(text, str) and re.fullmatch(r"[+-]?[0-9]{1,12}", text):
        return int(text)
    return None


def parse_info(text: str) -> dict[str, str]:
    """INFO as a dict: `key=value` pairs and bare flags (value `""`). The first occurrence of a key wins."""
    out: dict[str, str] = {}
    for item in text.split(";"):
        if not item or item == ".":
            continue
        key, sep, value = item.partition("=")
        if key and key not in out:
            out[key] = value if sep else ""
    return out


def _pair(text: Optional[str]) -> Optional[tuple[int, int]]:
    """Two comma-separated integers with the first not above the second, or None."""
    if text is None:
        return None
    parts = text.split(",")
    if len(parts) != 2:
        return None
    lo, hi = _int(parts[0]), _int(parts[1])
    if lo is None or hi is None or lo > hi:
        return None
    return lo, hi


def _contig_header(line: str) -> Optional[tuple[str, int]]:
    """`(ID, length)` from a `##contig=<ID=...,length=...>` line, or None."""
    match = _CONTIG.match(line)
    if not match:
        return None
    fields = dict(part.partition("=")[::2] for part in match.group(1).split(",") if "=" in part)
    length = _int(fields.get("length"))
    if "ID" not in fields or length is None or length < 1:
        return None
    return fields["ID"], length


def _genotypes(fields: list[str], samples: tuple[str, ...], roles: Mapping[str, str]) -> tuple[tuple[str, str], ...]:
    """(role, GT text) for each configured role whose sample column is present; an unreadable GT becomes `.`."""
    if len(fields) < 10 or not roles:
        return ()
    format_keys = fields[8].split(":")
    if "GT" not in format_keys:
        return ()
    gt_index = format_keys.index("GT")
    out = []
    for role in ROLE_NAMES:
        name = roles.get(role)
        if name is None or name not in samples:
            continue
        column = 9 + samples.index(name)
        if column >= len(fields):
            continue
        parts = fields[column].split(":")
        value = parts[gt_index] if gt_index < len(parts) else "."
        out.append((role, value if _GT.match(value) else "."))
    return tuple(out)


def _format_value(fields: list[str], samples: tuple[str, ...], role_sample: Optional[str], key: str) -> Optional[str]:
    """One FORMAT value (for example CN) of the named sample."""
    if len(fields) < 10 or role_sample is None or role_sample not in samples:
        return None
    keys = fields[8].split(":")
    if key not in keys:
        return None
    parts = fields[9 + samples.index(role_sample)].split(":")
    index = keys.index(key)
    return parts[index] if index < len(parts) else None


def parse_sv_vcf(
    text: str,
    *,
    caller: str,
    source_kind: str = "sv_vcf",
    roles: Optional[Mapping[str, str]] = None,
    pass_only: bool = True,
    max_records: int = MAX_RECORDS,
) -> ParseResult:
    """Parse VCF-SV-like text. `roles` maps proband, father and mother to sample column names (needed for `origin`); `caller` labels every call.

    Returns a `ParseResult`. Never raises on malformed records: they are dropped with a code (`constants.DROP_CODES`). Non-text input raises TypeError.
    """
    if not isinstance(text, str):
        raise TypeError("text must be a string")
    roles = roles or {}
    result = ParseResult()
    samples: tuple[str, ...] = ()
    pending: list[tuple[SvCall, str, str]] = []  # (call, own id, mate id) for breakends, resolved after the last line
    for line_no, raw in enumerate(text.split("\n"), 1):
        line = raw.rstrip("\r")
        if not line.strip():
            continue
        if line.startswith("##"):
            contig = _contig_header(line)
            if contig is not None:
                result.contig_lengths.setdefault(contig[0], contig[1])
            continue
        if line.startswith("#"):
            columns = line.lstrip("#").split("\t")
            samples = tuple(columns[9:]) if len(columns) > 9 else ()
            result.samples = samples
            continue
        result.records += 1
        if result.records > max_records:
            result.truncated = True
            result.records -= 1
            break
        if len(line.encode("utf-8", "replace")) > MAX_LINE_BYTES:
            result.drops.append(Drop("RECORD_TOO_LONG", line_no, caller))
            continue
        outcome = _record(line, line_no, caller, source_kind, samples, roles, pass_only)
        if isinstance(outcome, str):
            result.drops.append(Drop(outcome, line_no, caller))
            continue
        call, own_id, mate_id = outcome
        if call.svtype == "BND":
            pending.append((call, own_id, mate_id))
        else:
            result.calls.append(call)
    _pair_breakends(pending, result, caller)
    result.calls.sort(key=lambda item: item.line_no)
    seen: set[tuple[str, int, int, str]] = set()
    unique: list[SvCall] = []
    for call in result.calls:  # the same caller listing the same call twice is one call
        signature = (call.chrom, call.pos, call.end, call.svtype)
        if signature in seen:
            result.drops.append(Drop("DUPLICATE_CALL", call.line_no, caller))
            continue
        seen.add(signature)
        unique.append(call)
    result.calls = unique
    return result


def _pair_breakends(pending: list[tuple[SvCall, str, str]], result: ParseResult, caller: str) -> None:
    """Keep the first mate of every paired breakend; a breakend without a mate that names it back is dropped (MATE_UNPAIRED)."""
    by_id = {own: (call, mate) for call, own, mate in pending if own}
    used: set[str] = set()
    for call, own, mate in pending:
        if own in used:
            continue
        partner = by_id.get(mate) if mate else None
        if not own or partner is None or partner[1] != own or mate == own:
            result.drops.append(Drop("MATE_UNPAIRED", call.line_no, caller))
            continue
        used.add(own)
        used.add(mate)
        if call.mate_chrom == call.chrom and call.mate_pos is not None and call.mate_pos < call.pos:  # the event is the same whichever mate comes first
            call = replace(call, pos=call.mate_pos, end=call.pos)
        result.calls.append(call)
        result.mates_merged += 1


def _record(line: str, line_no: int, caller: str, source_kind: str, samples: tuple[str, ...], roles: Mapping[str, str], pass_only: bool) -> object:
    """One data line: a drop code (str) or a tuple `(call, own id, mate id)`."""
    fields = line.split("\t")
    if len(fields) < 8:
        return "FIELD_COUNT"
    chrom_raw, pos_raw, own_id, ref, alt, _qual, filt, info_raw = fields[:8]
    chrom = normalise_contig(chrom_raw)
    if chrom is None:
        return "CONTIG_UNKNOWN"
    pos = _int(pos_raw)
    if pos is None or pos < 1:
        return "POS_INVALID"
    if pass_only and filt != "PASS":
        return "FILTER_NOT_PASS"
    if not alt or alt in (".", "*") or "," in alt or alt in ("<*>", "<NON_REF>"):
        return "ALT_UNSUPPORTED"
    info = parse_info(info_raw)
    symbolic = alt.startswith("<") and alt.endswith(">") and len(alt) > 2
    breakend = bool(_BREAKEND.search(alt)) and not symbolic
    subtype: Optional[str] = None
    if symbolic:
        base, _, rest = alt[1:-1].partition(":")
        svtype, subtype = base.upper(), (rest or None)
        if "SVTYPE" in info and info["SVTYPE"].upper() != svtype:
            return "SVTYPE_UNSUPPORTED"
    elif breakend:
        svtype = "BND"
    else:
        delta = len(alt) - len(ref)
        if abs(delta) < MIN_SV_LEN:
            return "NOT_SV"
        svtype = info.get("SVTYPE", "DEL" if delta < 0 else "INS").upper()
        if svtype not in ("DEL", "INS", "DUP", "INV"):
            return "SVTYPE_UNSUPPORTED"
    if svtype not in SV_TYPES:
        return "SVTYPE_UNSUPPORTED"
    sample_of = {role: roles.get(role) for role in ROLE_NAMES}
    copy_number = _int(info.get("CN")) if "CN" in info else _int(_format_value(fields, samples, sample_of["proband"], "CN"))
    if svtype == "CNV":
        if copy_number is None or copy_number == 2:
            return "SVTYPE_UNSUPPORTED"
        svtype, subtype = ("DEL" if copy_number < 2 else "DUP"), "from_copy_number"
    svlen = _int(info["SVLEN"]) if "SVLEN" in info else None
    mate_chrom: Optional[str] = None
    mate_pos: Optional[int] = None
    mate_id = info.get("MATEID", "").split(",")[0]
    if breakend:
        found = _BREAKEND.search(alt)
        mate_chrom = normalise_contig(found.group(1)) if found else None
        mate_pos = _int(found.group(2)) if found else None
        if mate_chrom is None or mate_pos is None:
            return "MATE_UNPAIRED"
    end = _int(info["END"]) if "END" in info else None
    if end is None:
        if svtype == "BND":
            end = max(pos, mate_pos) if mate_chrom == chrom and mate_pos is not None else pos
        elif svtype == "INS":
            end = pos
        elif not symbolic and svtype == "DEL":
            end = pos + len(ref) - 1
        elif svlen is not None and svtype in ("DEL", "DUP", "INV"):
            end = pos + abs(svlen)
        else:
            return "END_MISSING"
    if end < pos:
        return "END_BEFORE_POS"
    if svlen is not None and svtype in ("DEL", "DUP", "INV") and abs(svlen) != end - pos:
        return "SVLEN_MISMATCH"
    ci_pos, ci_end = (0, 0), (0, 0)
    for name, slot in (("CIPOS", 0), ("CIEND", 1)):
        if name in info:
            pair = _pair(info[name])
            if pair is None:
                return "CI_INVALID"
            if slot == 0:
                ci_pos = pair
            else:
                ci_end = pair
    imprecise = "IMPRECISE" in info
    if imprecise and not symbolic and not breakend and "CIPOS" not in info:
        return "IMPRECISE_NO_CIPOS"
    call = SvCall(
        call_id=f"{caller}:{line_no}",
        caller=caller,
        source_kind=source_kind,
        chrom=chrom,
        pos=pos,
        end=end,
        svtype=svtype,
        svlen=svlen,
        ci_pos=ci_pos,
        ci_end=ci_end,
        imprecise=imprecise,
        copy_number=copy_number,
        genotypes=_genotypes(fields, samples, roles),
        mate_chrom=mate_chrom,
        mate_pos=mate_pos,
        subtype=subtype,
        line_no=line_no,
    )
    return call, own_id, mate_id
