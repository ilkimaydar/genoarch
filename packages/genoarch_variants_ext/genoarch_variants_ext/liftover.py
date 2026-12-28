"""S02 task T-07 (flag OWNER, decision D26): chain liftover of a GRCh37 variant set to GRCh38, with the REF check, swap recovery and the two rates.

S02 section 4.5: "Chain interval mapping, then a REF check against the target slice, swap recovery for flipped SNPs (as Picard LiftoverVcf does), strand and
indel-span handling. Two rates are reported, tool failures and post-lift REF mismatches, since the second is silent." Working build GRCh38; originals are
kept as `orig`; hg19 chrM is held out; CHM13 is detected elsewhere and abstains as unsupported in v0.

What is read: a synthetic chain file only. The chain layout (a `chain` header line of thirteen fields, then `size dt dq` lines and a last `size` line, 0-based
half-open coordinates, a `-` query strand counted from the far end of the query) is written from memory and is UNVERIFIED: no plan file records it, and the
real UCSC chain files are not read here (their terms are decision D26).

Decision D26 (default `DEFAULT_ASSUMED:D26`): (a) chains ship only in the non-commercial profile `academic_nc`, and only when a licence record for the chain
is held; (b) otherwise liftover is disabled and a GRCh37 set passes through with a notice (S02 section 11: "UCSC terms refused or unmet: liftover disabled;
GRCh37 passes through with a notice"). A synthetic chain (`origin="synthetic"`) never needs the record: nothing of UCSC is in it.

Outcome words per variant: `lifted`, `swapped` (REF and ALT exchanged to match the target; genotypes of such a record must be flipped, see `flip_gt`),
`failed` (no chain block holds the whole REF span, no target slice, or an allele that is not a plain sequence), `ref_mismatch_unrecovered`, `held_out`
(chrM). The abstention LIFT_FAILURE is raised when (failed + unrecovered REF mismatches) / attempted exceeds `lift_fail_max` (2%, S02's own pick); then
nothing is lifted and the source set stays as it is. Held-out variants are listed, never counted as attempted (a reading, UNVERIFIED).
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Optional

from genoarch_variants import QcThresholds, make_abstention

from ._common import IngestError, norm_contig, normalise_build_label, require_marker
from .assumptions import DEFAULTS, Assumptions, label

LIFT_LABEL = label("D26")
Reference = Callable[[str, int], Optional[str]]
_COMPLEMENT = str.maketrans("ACGTacgt", "TGCAtgca")
NOTICE_DISABLED = (
    "Liftover is off in this deployment because the chain terms are not met here. Your GRCh37 variants are used as they are, "
    "and resources that exist only on GRCh38 are not joined to them."
)  # wording is this package's (UNVERIFIED)


def revcomp(sequence: str) -> str:
    return sequence.translate(_COMPLEMENT)[::-1]


def flip_gt(gt: Sequence[Optional[int]]) -> tuple[Optional[int], ...]:
    """Genotype after a REF/ALT swap at a biallelic site: allele 0 becomes 1 and 1 becomes 0 (missing stays missing)."""
    return tuple({0: 1, 1: 0}.get(a, a) if a is not None else None for a in gt)


@dataclass(frozen=True)
class Block:
    t_start: int
    q_start: int
    size: int


@dataclass(frozen=True)
class Chain:
    score: int
    t_name: str
    q_name: str
    q_size: int
    q_strand: str
    chain_id: str
    blocks: tuple[Block, ...]


class ChainSet:
    """Chains indexed by source contig; higher score first, then lower id, so the choice never depends on file order."""

    def __init__(self, chains: Sequence[Chain]) -> None:
        self.chains = tuple(chains)
        self._by_contig: dict[str, list[Chain]] = {}
        for chain in sorted(chains, key=lambda c: (-c.score, c.chain_id)):
            self._by_contig.setdefault(norm_contig(chain.t_name), []).append(chain)

    def map_span(self, contig: str, start0: int, end0: int) -> Optional[tuple[str, int, int, str]]:
        """`(query contig, start0, end0, strand)` when one aligned block holds the whole span, else None (a span over a gap does not lift)."""
        for chain in self._by_contig.get(norm_contig(contig), []):
            for block in chain.blocks:
                if block.t_start <= start0 and end0 <= block.t_start + block.size:
                    q0 = block.q_start + (start0 - block.t_start)
                    q1 = q0 + (end0 - start0)
                    if chain.q_strand == "-":
                        q0, q1 = chain.q_size - q1, chain.q_size - q0
                    return norm_contig(chain.q_name), q0, q1, chain.q_strand
        return None


def parse_chains(text: str) -> ChainSet:
    """Read chains from text whose first lines say SYNTHETIC (`#` comment lines and the notice line are skipped)."""
    require_marker(text)
    chains: list[Chain] = []
    head: Optional[list[str]] = None
    blocks: list[Block] = []
    t = q = 0

    def close() -> None:
        if head is not None:
            chains.append(Chain(int(head[1]), head[2], head[7], int(head[8]), head[9], head[12], tuple(blocks)))

    for line in text.splitlines():
        if not line.strip() or line.startswith("#") or line.startswith("SYNTHETIC"):
            continue
        cells = line.split()
        if cells[0] == "chain":
            close()
            if len(cells) != 13 or cells[4] != "+" or cells[9] not in ("+", "-"):
                raise IngestError("CHAIN_HEADER", "a chain header has thirteen fields and a plus source strand")
            head, blocks, t, q = cells, [], int(cells[5]), int(cells[10])
        elif head is None or not all(c.isdigit() for c in cells) or len(cells) not in (1, 3):
            raise IngestError("CHAIN_BLOCK", "a block line is `size dt dq`, or `size` as the last line of a chain")
        else:
            size = int(cells[0])
            blocks.append(Block(t, q, size))
            if len(cells) == 3:
                t, q = t + size + int(cells[1]), q + size + int(cells[2])
    close()
    if not chains:
        raise IngestError("CHAIN_EMPTY", "no chain was found")
    return ChainSet(chains)


def _plain(sequence: str) -> bool:
    return bool(sequence) and set(sequence.upper()) <= set("ACGT")


def lift_one(variant: Mapping[str, Any], chains: ChainSet, target: Reference, *, recover_swaps: bool = True) -> dict[str, Any]:
    """Lift one `{contig, pos (1-based), ref, alt}`. The result always holds `orig`; `new` is set when the record lifted (swapped or not).

    `target(contig, pos)` is asked for one base of the target reference, 1-based, with the contig written without the `chr` prefix (None where it has no slice).
    """
    contig, pos, ref, alt = norm_contig(str(variant["contig"])), int(variant["pos"]), str(variant["ref"]).upper(), str(variant["alt"]).upper()
    orig = {"alt": alt, "contig": contig, "pos": pos, "ref": ref}
    base: dict[str, Any] = {"id": f"{contig}-{pos}-{ref}-{alt}", "new": None, "orig": orig, "reason": None, "status": "failed"}
    if contig == "M":
        return {**base, "reason": "CHRM_HELD_OUT", "status": "held_out"}
    if not (_plain(ref) and _plain(alt)):
        return {**base, "reason": "ALLELE_NOT_SEQUENCE"}
    hit = chains.map_span(contig, pos - 1, pos - 1 + len(ref))
    if hit is None:
        return {**base, "reason": "NO_BLOCK_HOLDS_SPAN"}
    q_contig, q0, q1, strand = hit
    new_ref, new_alt = (ref, alt) if strand == "+" else (revcomp(ref), revcomp(alt))
    here = "".join(target(q_contig, p) or "?" for p in range(q0 + 1, q1 + 1))
    if "?" in here:
        return {**base, "reason": "NO_TARGET_SLICE"}
    new_pos = q0 + 1
    if here == new_ref:
        return {**base, "new": {"alt": new_alt, "contig": q_contig, "pos": new_pos, "ref": new_ref}, "status": "lifted"}
    if recover_swaps and len(ref) == 1 and len(alt) == 1 and here == new_alt:
        return {**base, "new": {"alt": new_ref, "contig": q_contig, "pos": new_pos, "ref": new_alt}, "status": "swapped"}
    return {**base, "reason": "REF_DIFFERS_ON_TARGET", "status": "ref_mismatch_unrecovered"}


def policy(settings: Assumptions = DEFAULTS, *, origin: str = "synthetic", licence_record: Optional[str] = None) -> dict[str, Any]:
    """D26: is liftover on? A UCSC chain needs the non-commercial profile and a held licence record; a synthetic chain needs neither."""
    if origin == "synthetic":
        return {"enabled": True, "label": LIFT_LABEL, "notice": None}
    record = licence_record or settings.chain_licence_record
    enabled = settings.operator_profile == "academic_nc" and bool(record)
    return {"enabled": enabled, "label": LIFT_LABEL, "notice": None if enabled else NOTICE_DISABLED}


def lift_variants(
    variants: Sequence[Mapping[str, Any]],
    chains: ChainSet,
    target: Reference,
    *,
    chain_sha256: str,
    source_build: str,
    target_build: str = "GRCh38",
    th: Optional[QcThresholds] = None,
    settings: Assumptions = DEFAULTS,
    origin: str = "synthetic",
) -> dict[str, Any]:
    """Lift a variant set. `status` is `lifted`, `abstained` (LIFT_FAILURE, nothing lifted), `disabled` (D26) or `not_needed` (already on the target)."""
    th = th or QcThresholds()
    src, dst = normalise_build_label(source_build), normalise_build_label(target_build)
    if "T2T_CHM13" in (src, dst):
        raise IngestError("BUILD_UNSUPPORTED", "liftover from or to T2T_CHM13 is not offered in this version")
    if "UNKNOWN" in (src, dst):
        raise IngestError("BUILD_UNKNOWN", "liftover needs a known source and target build")
    gate = policy(settings, origin=origin)
    out: dict[str, Any] = {"abstention": None, "default_labels": [LIFT_LABEL], "lift": None, "notice": gate["notice"], "unlifted": [], "variants": []}
    if src == dst:
        return {**out, "status": "not_needed", "variants": [dict(v) for v in variants]}
    if not gate["enabled"]:
        return {**out, "status": "disabled", "variants": [dict(v) for v in variants]}
    results = [lift_one(v, chains, target) for v in variants]
    count = {k: sum(1 for r in results if r["status"] == k) for k in ("lifted", "swapped", "failed", "ref_mismatch_unrecovered", "held_out")}
    n = len(results) - count["held_out"]
    bad = count["failed"] + count["ref_mismatch_unrecovered"]
    share = bad / n if n else 0.0
    rate = round(share, 6)  # reported rounded to six places; the limit below is tested on the share itself (VER20-24)
    out["unlifted"] = [{"id": r["id"], "reason": r["reason"], "status": r["status"]} for r in results if r["status"] not in ("lifted", "swapped")]
    out["counts"] = {"attempted": n, **count}
    out["rates"] = {
        "failed": round(count["failed"] / n, 6) if n else 0.0,
        "limit": th.lift_fail_max,
        "ref_mismatch_unrecovered": round(count["ref_mismatch_unrecovered"] / n, 6) if n else 0.0,
        "total": rate,
    }
    out["lift"] = {"chain_sha256": chain_sha256, "failed": count["failed"], "rate": rate, "ref_mismatch_unrecovered": count["ref_mismatch_unrecovered"]}
    if share > th.lift_fail_max:
        fields = {"k": bad, "n": n, "pct": f"{100 * rate:.2f}", "src": src, "dst": dst, "limit": f"{100 * th.lift_fail_max:g}"}
        out["abstention"] = make_abstention("LIFT_FAILURE", **fields).model_dump(mode="json")
        return {**out, "status": "abstained"}
    out["variants"] = [r for r in results if r["status"] in ("lifted", "swapped")]
    return {**out, "status": "lifted"}


def select_chain(manifest: Sequence[Mapping[str, str]], pinned_sha256: str, as_of: Optional[str]) -> dict[str, Any]:
    """S02 section 9: an "as of D" run uses the pinned chain, or the archived older one when D predates the pinned chain, else says `as_of: approximate`.

    `manifest` rows are `{chain_sha256, upstream_date}` (ISO dates compare as text); the archive is keyed on sha256, never on a file name.
    """
    pinned = next((m for m in manifest if m["chain_sha256"] == pinned_sha256), None)
    if pinned is None:
        raise IngestError("CHAIN_NOT_IN_ARCHIVE", "the pinned chain is not in the archive manifest")
    if as_of is None or pinned["upstream_date"] <= as_of:
        return {"as_of": "exact" if as_of else "not_requested", "chain_sha256": pinned_sha256}
    older = [m for m in manifest if m["upstream_date"] <= as_of]
    if older:
        newest = max(older, key=lambda m: (m["upstream_date"], m["chain_sha256"]))
        return {"as_of": "exact", "chain_sha256": newest["chain_sha256"]}
    return {"as_of": "approximate", "chain_sha256": pinned_sha256}


__all__ = [
    "LIFT_LABEL",
    "NOTICE_DISABLED",
    "Chain",
    "ChainSet",
    "flip_gt",
    "lift_one",
    "lift_variants",
    "parse_chains",
    "policy",
    "revcomp",
    "select_chain",
]
