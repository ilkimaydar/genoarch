"""Retrieval-first structure selection among supplied candidates (backlog tasks 3, 4 and 13), residue mapping and tier rules.

Order (spec sections 1 and 4): experimental entries first (E1, then E2), then the AlphaFold DB model (M), then a predicted model (P, never produced
here: no predictor is wired), then a user-supplied structure (U, last: a package pick, the spec does not place it). Inside a tier the rule is the
supplied order of the best-structures list (`source_rank`), then the entry id; for models the higher version, then the entry id. The spec gives the tier
order and the per-tier conditions but no tie-break, so the tie-break is a package pick (UNVERIFIED) and is written into every `rejected` line.

Every candidate that is not used leaves one line in `rejected` with its reason (the contract asks for an auditable list).
"""

from dataclasses import dataclass, field
from datetime import date
from typing import Any

from .asof import afdb_asof_exact, pdb_released_by, pdb_revised_after_asof
from .config import TIER_ORDER, S10Config
from .contract import ResidueQuery, S10Input
from .evidence import AfdbCandidate, CaTable, PdbCandidate, S10Evidence, UserCandidate


def split_accession(accession: str) -> tuple[str, int]:
    """Base accession and isoform number; no suffix means the canonical isoform, which is isoform 1."""
    base, _, iso = accession.partition("-")
    return base, int(iso) if iso else 1


@dataclass(frozen=True)
class Choice:
    """A candidate that can serve the residues of interest, with its tier and what it needs flagged."""

    source: str  # pdb, afdb or user_upload
    entry_id: str
    tier: str
    method: str
    resolution_A: float | None
    released: date | None
    uniprot_range: tuple[int, int]
    observed_fraction: float | None
    candidate: Any
    sort_key: tuple
    flags: tuple[str, ...] = ()  # confidence flags decided here: engineered_mutation_near_site, isoform_numbering
    notes: tuple[str, ...] = ()  # why a tier is E2, in words
    revised_after_asof: bool = False
    model_postdates_asof: bool = False
    table: CaTable | None = None  # coordinates of a model, for C1


@dataclass
class Selection:
    chosen: Choice | None
    rejected: list[str]
    mismatch_seen: bool
    provenance_flags: list[str] = field(default_factory=list)
    stop_code: str | None = None  # detail_code when nothing can serve the residues
    ranked: list[Choice] = field(default_factory=list)


def _pdb_choice(cand: PdbCandidate, inp: S10Input, cfg: S10Config, degraded: bool) -> tuple[Choice | None, str | None, bool]:
    """Evaluate one experimental entry: (choice, rejection line, residue-identity mismatch)."""
    asof = inp.knowledge_asof
    if not pdb_released_by(cand, asof):
        return None, f"{cand.entry_id}: released {cand.initial_release_date.isoformat()}, after knowledge_asof {asof.isoformat()}", False
    target_base, target_iso = split_accession(inp.target.uniprot)
    base, iso = split_accession(cand.mapped_uniprot)
    if base != target_base:
        return None, f"{cand.entry_id}: maps {cand.mapped_uniprot}, not the target {inp.target.uniprot}", False
    rows = {r.uniprot_position: r for r in cand.mapping}
    for q in inp.residues:
        row = rows.get(q.position)
        if row is None:
            return None, f"{cand.entry_id}: does not map residue {q.position}", False
        if row.author_residue_number is None:
            return None, f"{cand.entry_id}: residue {q.position} has no coordinates (listed as unobserved in the entry)", False
        if row.structure_aa is None:
            return None, f"{cand.entry_id}: residue {q.position} is mapped but its amino acid is not given", False
        if row.structure_aa != q.ref_aa:
            if q.position in cand.engineered_positions:
                return None, f"{cand.entry_id}: residue {q.position} is an engineered change (entry has {row.structure_aa}, reference {q.ref_aa})", False
            return None, f"{cand.entry_id}: residue at {q.position} is {row.structure_aa} but the query says {q.ref_aa} (numbering does not match)", True
    flags: list[str] = []
    notes: list[str] = []
    e2: list[str] = []  # conditions of tier E1 that fail (spec 4.2); any one of them makes the entry E2
    if iso != target_iso:
        flags.append("isoform_numbering")
        notes.append(f"mapping refers to isoform {iso}, the target is isoform {target_iso}")
    if any(abs(e - q.position) <= cfg.engineered_window for e in cand.engineered_positions for q in inp.residues):
        flags.append("engineered_mutation_near_site")
        e2.append(f"an engineered change lies within {cfg.engineered_window} positions of a residue of interest")
    if cand.method_class in ("xray", "em"):
        if cand.resolution_A is None:
            e2.append("resolution not given")
        elif cand.resolution_A > cfg.max_resolution_A:
            e2.append(f"resolution {cand.resolution_A} A is above {cfg.max_resolution_A} A")
    elif cand.method_class == "other":
        e2.append("method class other: the resolution rule cannot be applied")
    if not cand.observation_confirmed or degraded:
        e2.append("observed residues not confirmed against coordinates (SIFTS degraded)")
    tier = "E2" if e2 else "E1"
    notes.extend(e2)
    chosen = Choice(
        source="pdb",
        entry_id=cand.entry_id,
        tier=tier,
        method=cand.method,
        resolution_A=cand.resolution_A,
        released=cand.initial_release_date,
        uniprot_range=cand.uniprot_range,
        observed_fraction=cand.observed_fraction,
        candidate=cand,
        sort_key=(TIER_ORDER[tier], cand.source_rank, cand.entry_id),
        flags=tuple(flags),
        notes=tuple(notes),
        revised_after_asof=pdb_revised_after_asof(cand, asof),
    )
    return chosen, None, False


def _model_choice(
    entry_id: str,
    accession: str,
    table: CaTable,
    uniprot_range: tuple[int, int],
    source: str,
    tier: str,
    method: str,
    released: date | None,
    sort_key: tuple,
    inp: S10Input,
    candidate: Any,
    model_postdates: bool,
) -> tuple[Choice | None, str | None, bool]:
    """Evaluate one model (AlphaFold DB or user-supplied): it must cover every residue of interest with the reference residue at that position."""
    if source == "afdb" and split_accession(accession)[0] != split_accession(inp.target.uniprot)[0]:
        return None, f"{entry_id}: models {accession}, not the target {inp.target.uniprot}", False
    atoms = table.by_position()
    for q in inp.residues:
        lo, hi = uniprot_range
        atom = atoms.get(q.position)
        if not lo <= q.position <= hi or atom is None:
            return None, f"{entry_id}: range {lo}-{hi} does not cover residue {q.position}", False
        if atom.aa != q.ref_aa:
            return None, f"{entry_id}: residue at {q.position} is {atom.aa} but the query says {q.ref_aa} (numbering does not match)", True
    chosen = Choice(
        source=source,
        entry_id=entry_id,
        tier=tier,
        method=method,
        resolution_A=None,
        released=released,
        uniprot_range=uniprot_range,
        observed_fraction=None,
        candidate=candidate,
        sort_key=sort_key,
        model_postdates_asof=model_postdates,
        table=table,
    )
    return chosen, None, False


def select_structure(inp: S10Input, ev: S10Evidence, cfg: S10Config) -> Selection:
    """Rank every supplied candidate that can serve the residues of interest and name why each other one is not used."""
    rejected: list[str] = []
    prov_flags: list[str] = []
    choices: list[Choice] = []
    mismatch = False
    unavailable = set(ev.unavailable_sources)
    degraded = "sifts" in unavailable
    if degraded:
        prov_flags.append("sifts_degraded")
    positions = ", ".join(str(q.position) for q in inp.residues) or "the target"
    if "rcsb" in unavailable:
        prov_flags.append("source_unavailable")
    else:
        for pdb in sorted(ev.pdb_candidates, key=lambda c: (c.source_rank, c.entry_id)):
            choice, reason, mm = _pdb_choice(pdb, inp, cfg, degraded)
            mismatch = mismatch or mm
            if choice is not None:
                choices.append(choice)
            elif reason is not None:
                rejected.append(reason)
        if not ev.pdb_candidates:
            rejected.append(
                f"no PDB entry maps residue {positions} with coordinates (SIFTS lists none)" if inp.residues else "no PDB entry was supplied for the target"
            )
    if "afdb" in unavailable:
        if "source_unavailable" not in prov_flags:
            prov_flags.append("source_unavailable")
    else:
        for model in sorted(ev.afdb_candidates, key=lambda c: (-c.version, c.entry_id)):
            choice, reason, mm = _afdb(model, inp)
            mismatch = mismatch or mm
            if choice is not None:
                choices.append(choice)
            elif reason is not None:
                rejected.append(reason)
    if inp.user_structure is not None:
        user = ev.user_candidate
        if user is None or user.file_ref != inp.user_structure.file_ref:
            rejected.append(f"user structure {inp.user_structure.file_ref}: its coordinates were not supplied")
        else:
            choice, reason, mm = _user(user, inp)
            mismatch = mismatch or mm
            if choice is not None:
                choices.append(choice)
            elif reason is not None:
                rejected.append(reason)
    choices.sort(key=lambda c: c.sort_key)
    chosen = choices[0] if choices else None
    for other in choices[1:]:
        if chosen is not None and chosen.tier.startswith("E") and not other.tier.startswith("E"):
            rejected.append(f"{other.entry_id}: not needed, an experimental entry of tier {chosen.tier} covers the residue")
        elif chosen is not None:
            rejected.append(f"{other.entry_id}: outranked by {chosen.entry_id} ({chosen.tier}; order: tier, then supplied rank, then entry id)")
    stop = None
    if chosen is None:
        if mismatch:
            stop = "variant_residue_mismatch"
        elif inp.allow_prediction and len(ev.uniprot.sequence) > cfg.prediction_length_cap:
            stop = "coverage_gap_unpredictable"
        else:
            stop = "no_structure"
    if chosen is not None and chosen.revised_after_asof:
        prov_flags.append("pdb_revised_after_asof")
    return Selection(chosen=chosen, rejected=rejected, mismatch_seen=mismatch, provenance_flags=prov_flags, stop_code=stop, ranked=choices)


def _afdb(model: AfdbCandidate, inp: S10Input) -> tuple[Choice | None, str | None, bool]:
    return _model_choice(
        model.entry_id,
        model.accession,
        model.coordinates,
        model.uniprot_range,
        "afdb",
        "M",
        model.method,
        model.model_created,
        (TIER_ORDER["M"], -model.version, model.entry_id),
        inp,
        model,
        not afdb_asof_exact(model, inp.knowledge_asof),
    )


def _user(user: UserCandidate, inp: S10Input) -> tuple[Choice | None, str | None, bool]:
    return _model_choice(
        f"user_upload:{user.file_ref}",
        inp.target.uniprot,
        user.coordinates,
        user.uniprot_range,
        "user_upload",
        "U",
        "user-supplied structure",
        None,
        (TIER_ORDER["U"], 0, user.file_ref),
        inp,
        user,
        False,
    )


def query_positions(residues: list[ResidueQuery]) -> list[int]:
    """The positions of interest, ascending and without repeats."""
    return sorted({q.position for q in residues})
