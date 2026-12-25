"""Ranked binding-site tables from supplied records (backlog tasks 8 and 9), research use only.

Four kinds of evidence stay four kinds (spec section 4, step 6): observed ligand contacts in PDB entries, curated UniProt features, and pockets from
detectors, which are either a consensus of two or more detectors or a single detector's own pocket. Native detector scores are never mixed into one
number; a detector pocket that overlaps an observed or curated site is listed on that site as native scores (the spec's worked example does this).
Order: observed_ligand, uniprot_curated, detector_consensus, detector_single, then the calibrated `p_site`.

Package picks the spec leaves open (UNVERIFIED, in the README): two pockets of different detectors form a consensus when they share at least
`min_shared_residues` residues, and consensus groups are the connected components of that overlap; ties after `p_site` go to the site that contains a
residue of interest, then to the lowest first residue, then to the residue list. Co-fold poses (`origin: predicted_pose`) are never ranked (step 7).
The additive-ligand exclusion list is supplied by the caller and has no default: without it no observed-ligand site is built (backlog task 8 says the
owner reviews that list).
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date

from .calibration import Calibrator
from .config import BASIS_ORDER
from .contract import Site
from .evidence import CuratedFeature, LigandContact, PocketRecord


@dataclass(frozen=True)
class SiteDraft:
    basis: str
    residues: tuple[int, ...]
    p_site: float | None = None
    p_site_lower: float | None = None
    calibration_id: str | None = None
    detectors: tuple[tuple[str, float], ...] = ()
    ligands_seen: tuple[str, ...] = ()


def overlap_components(groups: Sequence[frozenset[int]], min_shared: int, allowed: Sequence[Sequence[bool]] | None = None) -> list[list[int]]:
    """Connected components of the graph whose edges join two groups that share at least `min_shared` residues (and are `allowed` to join)."""
    parent = list(range(len(groups)))

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i in range(len(groups)):
        for j in range(i + 1, len(groups)):
            if (allowed is None or allowed[i][j]) and len(groups[i] & groups[j]) >= min_shared:
                parent[find(j)] = find(i)
    out: dict[int, list[int]] = {}
    for i in range(len(groups)):
        out.setdefault(find(i), []).append(i)
    return sorted(out.values(), key=lambda members: members[0])


def observed_ligand_sites(contacts: Sequence[LigandContact], exclusion: Sequence[str] | None, asof: date, min_shared: int) -> tuple[list[SiteDraft], list[str]]:
    """Sites from ligand contacts of entries released by `asof`, additives removed; contacts that overlap are merged. Returns drafts and notes."""
    if exclusion is None:
        return [], (["observed-ligand sites withheld: the additive-ligand exclusion list was not supplied (owner review, backlog task 8)"] if contacts else [])
    skip = set(exclusion)
    notes: list[str] = []
    kept: list[LigandContact] = []
    for c in sorted(contacts, key=lambda c: (c.entry_id, c.ligand_id)):
        if c.released > asof:
            notes.append(f"{c.entry_id} {c.ligand_id}: released {c.released.isoformat()}, after knowledge_asof {asof.isoformat()}")
        elif c.ligand_id in skip:
            notes.append(f"{c.entry_id} {c.ligand_id}: on the additive-ligand exclusion list")
        elif not c.contact_residues:
            notes.append(f"{c.entry_id} {c.ligand_id}: no contact residues")
        else:
            kept.append(c)
    groups = [frozenset(c.contact_residues) for c in kept]
    drafts = []
    for members in overlap_components(groups, min_shared):
        residues = sorted(set().union(*(groups[i] for i in members)))
        ligands = sorted({kept[i].ligand_id for i in members})
        drafts.append(SiteDraft(basis="observed_ligand", residues=tuple(residues), ligands_seen=tuple(ligands)))
    return drafts, notes


def curated_sites(features: Sequence[CuratedFeature]) -> list[SiteDraft]:
    """One site per curated binding or active-site feature; curated sites are never merged with observed or detector sites."""
    return [SiteDraft(basis="uniprot_curated", residues=tuple(sorted(set(f.residues)))) for f in features if f.residues]


def detector_sites(
    pockets: Sequence[PocketRecord], anchors: Sequence[SiteDraft], calibrator: Calibrator | None, tier: str, alpha: float, min_shared: int
) -> tuple[list[SiteDraft], list[str]]:
    """Attach detector pockets to the observed or curated site they overlap, group the rest into consensus and single sites, calibrate with a C2 artefact.

    A pocket that overlaps an anchor site (observed first, then curated, in list order) adds its native score to that site's `detectors` and nothing else:
    the site keeps its own residues and basis and its `p_site` stays None (it is not a prediction). The remaining pockets form consensus groups of two or
    more detectors or single-detector sites; their `p_site` comes from the C2 artefact when one is supplied and stays None otherwise. Returns all drafts.
    """
    notes: list[str] = []
    usable = []
    for p in sorted(pockets, key=lambda p: (p.detector, p.pocket_id)):
        if p.origin != "detector":
            notes.append(f"{p.pocket_id}: co-fold pose, excluded from ranking (spec section 4, step 7)")
        else:
            usable.append(p)
    attached: list[dict[str, float]] = [dict(a.detectors) for a in anchors]
    free = []
    for pocket in usable:
        residues = set(pocket.residues)
        home = next((i for i, a in enumerate(anchors) if len(residues & set(a.residues)) >= min_shared), None)
        if home is None:
            free.append(pocket)
        else:
            attached[home][pocket.detector] = max(attached[home].get(pocket.detector, pocket.native_score), pocket.native_score)
    drafts = [
        SiteDraft(
            basis=a.basis,
            residues=a.residues,
            p_site=a.p_site,
            p_site_lower=a.p_site_lower,
            calibration_id=a.calibration_id,
            detectors=tuple(sorted(attached[i].items())),
            ligands_seen=a.ligands_seen,
        )
        for i, a in enumerate(anchors)
    ]
    groups = [frozenset(p.residues) for p in free]
    allowed = [[a.detector != b.detector for b in free] for a in free]
    for members in overlap_components(groups, min_shared, allowed):
        best: dict[str, float] = {}
        for i in members:
            d = free[i].detector
            best[d] = max(best.get(d, free[i].native_score), free[i].native_score)
        residues = sorted(set().union(*(groups[i] for i in members)))
        basis = "detector_consensus" if len(best) > 1 else "detector_single"
        p_site, p_lower, cal_id = _calibrate_site(calibrator, best, len(residues), tier, alpha)
        drafts.append(
            SiteDraft(basis=basis, residues=tuple(residues), p_site=p_site, p_site_lower=p_lower, calibration_id=cal_id, detectors=tuple(sorted(best.items())))
        )
    return drafts, notes


def _calibrate_site(
    calibrator: Calibrator | None, scores: dict[str, float], size: int, tier: str, alpha: float
) -> tuple[float | None, float | None, str | None]:
    """C2 for one site: the smallest calibrated `p` and lower bound over its detectors; all None when any detector lacks a curve, a size bin or a stratum."""
    if calibrator is None or calibrator.estimand != "p_true_ligand_site":
        return None, None, None
    size_bin = calibrator.bin_of("size", float(size))
    if size_bin is None:
        return None, None, None
    ps, lows = [], []
    for detector, score in sorted(scores.items()):
        p = calibrator.p_hat(detector, score)
        low = None if p is None else calibrator.p_lower(f"{detector}|{tier}|{size_bin.name}", p, alpha)
        if p is None or low is None:
            return None, None, None
        ps.append(p)
        lows.append(low)
    return min(ps), min(lows), calibrator.calibration_id


def rank_sites(drafts: Sequence[SiteDraft], query: Sequence[int]) -> list[Site]:
    """Order drafts by basis, then calibrated `p_site` (descending, uncalibrated last), then the package tie-break; assign ranks from 1."""
    wanted = set(query)

    def key(d: SiteDraft) -> tuple:
        contains = bool(wanted & set(d.residues))
        has_p = d.p_site is not None
        return (BASIS_ORDER[d.basis], 0 if has_p else 1, -(d.p_site or 0.0), 0 if contains else 1, d.residues[0], d.residues)

    out = []
    for rank, d in enumerate(sorted(drafts, key=key), start=1):
        out.append(
            Site(
                rank=rank,
                basis=d.basis,
                residues=list(d.residues),
                p_site=d.p_site,
                p_site_lower=d.p_site_lower,
                calibration_id=d.calibration_id,
                detectors=dict(d.detectors),
                ligands_seen=list(d.ligands_seen),
                contains_query=sorted(wanted & set(d.residues)),
            )
        )
    return out


def reaches_threshold(site: Site, alpha: float) -> bool:
    """Observed and curated sites are not predictions and always count; a detector site counts when its lower bound reaches 1 - alpha."""
    if site.basis in ("observed_ligand", "uniprot_curated"):
        return True
    return site.p_site_lower is not None and site.p_site_lower >= round(1 - alpha, 12)
