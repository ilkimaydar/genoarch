"""S16-13: the hand-offs of the pedigree stage to S03, S04 and S05 and the CaseSpec v2 edge, written against the real packages (task S16-13).

IMP23 kept four local shims because no package existed for Steps 2 to 5. S03 (`genoarch_annotate`), S04 (`genoarch_evidence`) and S05 (`genoarch_reconcile`)
exist on the branch now, so this module imports them and calls their own parser, screen and model.

* Two phases (IFC04 theme TH16, amendment AM07): `phase1` builds and validates the pedigree before S03 and reads no genotype; `phase2` runs the segregation
  after S03, from the genotype calls S03 holds.
* S03: the validated pedigree as a PED text and as a Phenopacket Family block, parsed again by S03's own parser as a check (`s03_parse`).
* S04 (theme TH18, owner decision D-S16-4, default `prefill_with_confirmation`): the run becomes a *proposal*, never an item. The item that S04's screen takes
  carries the strength and no points, because S04 counts 1, 2, 4 or 8 and refuses fractional points (VER12-009). A person supplies the citation, the as-of
  date and the reviewer reference; nothing here invents one. No points are passed on for an autosomal recessive or X-linked run (S16 section 7).
* S05 (theme TH21): rows for `NextEvidence`, checked against S05's own model. S05's `source` list lacks `S16`, so the rows are reported as not admitted until
  the owner widens it; nothing is relabelled.
* A segregation permit from S02 that is not `True` blocks the run (themes TH17; VER12-008; SB4 section 7).

Every output carries the DEFAULT_ASSUMED labels and no person id that failed the shape rule. Research use only: a proposal is a triage item for a person.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any, Optional

from genoarch_annotate import parse_pedigree
from genoarch_evidence.entered import screen_user_evidence
from genoarch_evidence.models import Strength
from genoarch_pedigree import NOTICE, PedigreeParseError, read_family, run, to_family, to_ped
from genoarch_pedigree.model import DATE_SHAPE, ID_PATTERN
from genoarch_pedigree.shims import S02Report
from genoarch_reconcile import NextEvidence
from genoarch_reconcile.constants import S05_NEXT_KINDS
from genoarch_schema import identifier_shape
from pydantic import ValidationError

from .decisions import Settings, assumed, default_settings, require_built
from .errors import WITHHELD, ExtRefused

STRENGTH_WORD = {"Supporting": "supporting", "Moderate": "moderate", "Strong": "strong", "VeryStrong": "very_strong"}
JARVIK_WORD = {"Supporting": "supporting", "Moderate": "moderate", "Strong": "strong"}
GAIN_UNIT = "log10 Bayes factor, a model expectation of S16 and not a measured benefit"


NOTICE_FIELD = (
    "synthetic_notice"  # carried by example files (R13 brief, item 7); the S16 driver takes only `_`-prefixed notes, so it is dropped before the call
)


def driver_request(request: Mapping[str, Any]) -> dict[str, Any]:
    """The request as the S16 driver takes it: without the example notice field (and a copy, so the caller's mapping is never changed)."""
    return {k: v for k, v in request.items() if k != NOTICE_FIELD}


def _mapping(value: Any) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise ExtRefused("S16_REQUEST_TYPE")
    return value


def _safe_id(text: Any) -> bool:
    """The shape rule of the pedigree validator: a short token that is not a date and does not look like a name or an identifier."""
    return isinstance(text, str) and bool(ID_PATTERN.match(text)) and not DATE_SHAPE.match(text) and identifier_shape(text) is None


def safe_checks(checks: Iterable[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Check rows with the ids that fail the shape rule left out and counted (the base branch still echoes them: VER12-005, VER12-006)."""
    rows = []
    for check in checks:
        ids = list(check.get("ids", []))
        kept = [i for i in ids if _safe_id(i)]
        rows.append({"code": check["code"], "severity": check["severity"], "ids": kept, "n_ids_withheld": len(ids) - len(kept)})
    return rows


def phase1(request: Mapping[str, Any], *, settings: Optional[Settings] = None) -> dict[str, Any]:
    """Phase 1: the pedigree is built and validated, no genotype is read, and S03 receives the pedigree (TH16, AM07)."""
    s = settings or default_settings()
    req = _mapping(request)
    out = run({k: v for k, v in driver_request(req).items() if k != "genotypes"}, max_persons=s.s16_size_cap)
    block = out.get("pedigree", {})
    invalid = any(a.get("code") == "PEDIGREE_INVALID" for a in out.get("abstentions", []))
    result: dict[str, Any] = {
        "schema": "udp.report_ext.s16_phase1/1",
        "phase": 1,
        "research_use_only": True,
        "notice": NOTICE,
        "usable": not invalid,
        "abstention_code": "PEDIGREE_INVALID" if invalid else None,
        "n_persons": block.get("n_persons", 0),
        "checks": safe_checks(block.get("checks", [])),
        "pedigree_family_block": None,
        "ped_text": None,
        "s03_parse": None,
        "default_assumed": assumed(s, "D-S16-8"),
        "themes": ["TH16", "TH03"],
    }
    if invalid:
        return result
    try:
        pedigree = read_family(req["family"]).pedigree
    except PedigreeParseError:  # the driver already gave the same verdict; this keeps the adapter closed if the two ever differ
        result.update(usable=False, abstention_code="PEDIGREE_INVALID")
        return result
    ped_text, family = to_ped(pedigree), to_family(pedigree)
    parsed = parse_pedigree(ped_text)
    from_block = parse_pedigree(family)
    same = (
        parsed.pedigree is not None
        and from_block.pedigree is not None
        and len(parsed.pedigree.persons) == len(from_block.pedigree.persons) == len(pedigree.persons)
    )
    result.update(
        pedigree_family_block=family,
        ped_text=ped_text,
        s03_parse={"ok": same, "n_persons": len(pedigree.persons), "notes": list(parsed.notes) + list(from_block.notes)},
    )
    return result


def strict_s02(report: Optional[Mapping[str, Any]]) -> Optional[S02Report]:
    """The S02 shim of IMP23 with the segregation permit read strictly: anything but `True` becomes `False`; other permits are dropped (S16 reads one)."""
    if report is None:
        return None
    body = _mapping(report)
    permits = body.get("permits", {})
    strict = {"segregation": permits.get("segregation") is True} if isinstance(permits, Mapping) and "segregation" in permits else {}
    return S02Report.from_dict({"permits": strict, "relatedness": body.get("relatedness") or []})


def phase2(
    request: Mapping[str, Any], *, s03_genotypes: Mapping[str, str], s02_report: Optional[Mapping[str, Any]] = None, settings: Optional[Settings] = None
) -> dict[str, Any]:
    """Phase 2: the segregation run with the genotype calls that S03 holds (call words ref, het, hom, hemi, nocall; TH03). Returns the S16 output."""
    s = settings or default_settings()
    req = driver_request(_mapping(request))
    req["genotypes"] = dict(_mapping(s03_genotypes))
    return run(req, max_persons=s.s16_size_cap, s02=strict_s02(s02_report))


def _withheld(base: dict[str, Any], code: str) -> dict[str, Any]:
    return {**base, "status": "WITHHELD", "code": code, "message": WITHHELD[code]}


def s04_proposal(output: Mapping[str, Any], *, variant_id: Optional[str] = None, settings: Optional[Settings] = None) -> dict[str, Any]:
    """The S04 proposal of an S16 output under D-S16-4 (theme TH18). Status `PROPOSED`, `DISPLAY_ONLY` or `WITHHELD`; a proposal is never an item."""
    s = settings or default_settings()
    require_built(s, "s16_prefill_mode")
    out = _mapping(output)
    base: dict[str, Any] = {
        "schema": "udp.report_ext.s04_proposal/1",
        "research_use_only": True,
        "notice": NOTICE,
        "default_assumed": assumed(s, "D-S16-4"),
        "themes": ["TH18"],
    }
    seg = out.get("segregation")
    if not isinstance(seg, Mapping) or seg.get("status") != "OK" or seg.get("criterion") not in ("PP1", "BS4"):
        return _withheld(base, "NO_SCORED_ITEM")
    if (seg.get("model") or {}).get("mode") != "AD":
        return _withheld(base, "AR_XL_POINTS_WITHHELD")
    if s.s16_prefill_mode == "jarvik_tiers_only":
        word = JARVIK_WORD.get(seg.get("strength_jarvik2016_single_family"))
        basis = "jarvik_single_family_tier"
        if word is None:
            return _withheld(base, "JARVIK_BELOW_TIER")
    else:
        word, basis = STRENGTH_WORD.get(seg.get("strength_tavtigian")), "tavtigian_points_label"
        if word is None:
            return _withheld(base, "NO_SCORED_ITEM")
    sign = 1 if seg["criterion"] == "PP1" else -1
    s04_points = sign * Strength(word).points
    return {
        **base,
        "status": "DISPLAY_ONLY" if s.s16_prefill_mode == "display_only" else "PROPOSED",
        "variant": variant_id,
        "code": seg["criterion"],
        "strength": word,
        "strength_basis": basis,
        "s16_points": seg["points"],
        "s04_points": s04_points,
        "s16_ruleset": seg["ruleset"],
        "pp4_coupled": bool(seg.get("pp4_coupled", True)),
        "points_cap": seg.get("points_cap"),
        "human_confirmation_required": True,
        "needs_from_person": ["asserted_by_ref", "as_of", "citation"],
    }


def s04_user_item(proposal: Mapping[str, Any], *, confirmed_by_person: bool, citation: str, as_of: str, asserted_by_ref: str) -> dict[str, Any]:
    """The raw item that S04's person-entered screen takes: the strength and no points. Call it only after a person confirmed the proposal."""
    p = _mapping(proposal)
    if p.get("status") == "DISPLAY_ONLY":
        raise ExtRefused("PROPOSAL_DISPLAY_ONLY")
    if p.get("status") != "PROPOSED" or not isinstance(p.get("variant"), str):
        raise ExtRefused("S16_REQUEST_TYPE")
    if confirmed_by_person is not True or any(not isinstance(v, str) or not v for v in (citation, as_of, asserted_by_ref)):
        raise ExtRefused("PROPOSAL_FIELD")
    return {
        "variant": p["variant"],
        "code": p["code"],
        "strength": p["strength"],
        "citation": citation,
        "as_of": as_of,
        "origin": "person",
        "asserted_by_ref": asserted_by_ref,
    }


def screen_in_s04(raw_items: list[Any], *, variant_ids: set[str], run_as_of: Optional[str]) -> dict[str, Any]:
    """S04's own screen over raw items: the counts and the refusals with their fixed sentences."""
    result = screen_user_evidence(raw_items, variant_ids=variant_ids, run_as_of=run_as_of)
    return {"n_accepted": len(result.accepted), "accepted_codes": [a.item.code for a in result.accepted], "refused": [r.to_dict() for r in result.refused]}


def _s05_admits_s16() -> bool:
    try:
        NextEvidence(kind="segregation", source="S16", target_ranks=[], detail="probe", gain=None)  # type: ignore[arg-type]
    except ValidationError:
        return False
    return True


def s05_rows(output: Mapping[str, Any], *, parent_ids: Iterable[str] = ()) -> dict[str, Any]:
    """`NextEvidence` rows from the next-best tests (or, for an abstention, from its `resolves_with` rows), checked against S05's model (theme TH21)."""
    out = _mapping(output)
    parents = set(parent_ids)
    from_abstention = [r for a in out.get("abstentions", []) for r in a.get("resolves_with", []) if "id" in r]
    items = (out.get("segregation") or {}).get("next_best_tests") or from_abstention
    rows = []
    for item in items:
        kind = "parental_genotypes" if item["id"] in parents else "segregation"
        if kind not in S05_NEXT_KINDS:
            raise ExtRefused("S05_KIND_UNKNOWN")
        rows.append(
            {
                "kind": kind,
                "source": "S16",
                "target_ranks": [],
                "detail": f"genotype relative {item['id']}",
                "gain": item.get("expected_log10_bf_gain", item.get("value")),
            }
        )
    admitted = _s05_admits_s16()
    return {
        "schema": "udp.report_ext.s05_rows/1",
        "rows": rows,
        "s05_model": "ADMITTED" if admitted else "SOURCE_NOT_ADMITTED_BY_S05",
        "gain_unit": GAIN_UNIT,
        "proposed_s05_change": None if admitted else "add S16 to the source list of NextEvidence (owner decision, theme TH21)",
        "themes": ["TH21"],
    }


def integrate(request: Mapping[str, Any], *, s02_report: Optional[Mapping[str, Any]] = None, settings: Optional[Settings] = None) -> dict[str, Any]:
    """Both phases and the three hand-offs for one request whose `genotypes` are the calls S03 holds. The S16 output itself is returned as `s16`."""
    s = settings or default_settings()
    req = _mapping(request)
    first = phase1(req, settings=s)
    out = phase2(req, s03_genotypes=req.get("genotypes") or {}, s02_report=s02_report, settings=s)
    pedigree = read_family(req["family"]).pedigree if first["usable"] else None
    parents = {p for p in (pedigree.person(pedigree.proband).father, pedigree.person(pedigree.proband).mother) if p} if pedigree and pedigree.proband else set()
    variant = (req.get("candidate") or {}).get("variant_id")
    return {
        "schema": "udp.report_ext.s16_links/1",
        "research_use_only": True,
        "notice": NOTICE,
        "phase1": first,
        "s16": out,
        "s04": s04_proposal(out, variant_id=variant, settings=s),
        "s05": s05_rows(out, parent_ids=parents),
    }


__all__ = [
    "GAIN_UNIT",
    "JARVIK_WORD",
    "NOTICE_FIELD",
    "STRENGTH_WORD",
    "driver_request",
    "integrate",
    "phase1",
    "phase2",
    "s04_proposal",
    "s04_user_item",
    "s05_rows",
    "safe_checks",
    "screen_in_s04",
    "strict_s02",
]
