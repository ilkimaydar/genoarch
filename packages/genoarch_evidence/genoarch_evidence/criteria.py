"""Automated criteria of S04 section 4.4: PM2 (Supporting), BA1 and BS1, PM4 and BP3, PVS1 and PP3/BP4 (missense and splice routes).

Not automated here, by the specification's own lists: PS2/PM6, PM3, PP1/BS4, PS3/BS3, PS4 and BS2 are person-entered (module `entered`); PP2/BP1, PP4 and
PP5/BP6 are withheld by design; PS1/PM5 wait for a ClinVar codon index (S04 4.4 says v1). No function in this module can return a code from those
lists (a test walks the whole input space it can reach).

Each evaluator returns an `Outcome`: the evidence items, the criteria it evaluated (even at zero points), what it could not evaluate and what it needs,
the abstentions it raises (as code plus message values; the engine renders the sentence), the predictors it used or was refused, and banners.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional

from . import licences
from .combiners import concordant_points as _concordant
from .combiners import mechanism_cap, route_consequence, splice_points
from .models import Direction, EvidenceItem, GeneContext, Params, S03Variant, strength_for_points
from .tables import band_label, band_points, earliest_table_date, select_table
from .wording import BANNER_MECHANISM_CAP, BANNER_PP3_CAP, NEEDS, is_safe_value, render

BG25_DOI = "doi:10.1016/j.gim.2025.101402"
W23_DOI = "doi:10.1016/j.ajhg.2023.06.002"
AT18_DOI = "doi:10.1002/humu.23626"
BA1_POINTS = -8  # my pick, UNVERIFIED: S04 4.4 automates BA1 but gives it no points; the stand-alone criterion is mapped to the Very Strong row
BS1_POINTS = -4  # Strong, the nominal strength of the code's prefix
PM4_POINTS = 2  # Moderate, nominal
BP3_POINTS = -1  # Supporting, nominal
PM2_POINTS = 1  # Supporting (S04 section 2 example, 4.4)
PVS1_POINTS = 8  # Very Strong; the AT18 strength tree is not built, so PVS1 is either Very Strong or not evaluated


@dataclass
class Outcome:
    """What one evaluator found. Lists only grow; `merge` joins two outcomes."""

    items: list[EvidenceItem] = field(default_factory=list)
    evaluated: list[str] = field(default_factory=list)
    not_evaluated: list[dict[str, str]] = field(default_factory=list)
    abstentions: list[tuple[str, dict[str, Any]]] = field(default_factory=list)
    used: list[str] = field(default_factory=list)
    denied: list[dict[str, str]] = field(default_factory=list)
    banners: list[str] = field(default_factory=list)
    edges: list[dict[str, str]] = field(default_factory=list)
    discordant: bool = False

    def merge(self, other: "Outcome") -> "Outcome":
        for name in ("items", "evaluated", "not_evaluated", "abstentions", "used", "denied", "banners", "edges"):
            getattr(self, name).extend(x for x in getattr(other, name) if x not in getattr(self, name))
        self.discordant = self.discordant or other.discordant
        return self


def _auto(code: str, points: int, source: str, as_of: Optional[str], detail: Optional[dict] = None) -> EvidenceItem:
    return EvidenceItem(
        code=code,
        direction=Direction.PATHOGENIC if points > 0 else Direction.BENIGN,
        strength=strength_for_points(points),
        points=points,
        automation="auto",
        asserted_by="software_rule",
        source=source,
        as_of=as_of,
        detail=detail,
    )


def evaluate_frequency(variant: S03Variant, as_of: Optional[str]) -> Outcome:
    """PM2 (Supporting), BA1 and BS1 from the upstream frequency flags. Missing or unresolved frequency is never read as rare (S04 section 7)."""
    out = Outcome()
    freq = variant.freq
    if freq is None or freq.state in ("UNRESOLVED_ANCESTRY", "UNRESOLVED_SPARSE"):
        out.not_evaluated += [{"code": "PM2", "needs": NEEDS["BA1/BS1"]}, {"code": "BA1/BS1", "needs": NEEDS["BA1/BS1"]}]
        return out
    out.evaluated += ["PM2", "BA1/BS1"]
    if freq.pm2_eligible:
        out.items.append(_auto("PM2", PM2_POINTS, f"S03 freq.state {freq.state}", as_of))
    if freq.ba1_candidate:
        out.items.append(_auto("BA1", BA1_POINTS, "S03 freq.ba1_candidate", as_of, {"points_note": "stand-alone mapped to the Very Strong row (UNVERIFIED)"}))
    if freq.bs1_candidate:
        out.items.append(_auto("BS1", BS1_POINTS, "S03 freq.bs1_candidate", as_of))
    return out


def evaluate_inframe(variant: S03Variant, as_of: Optional[str]) -> Outcome:
    """PM4 or BP3 for an in-frame indel, only when the upstream step says whether the change lies in a repeat region."""
    out = Outcome()
    repeat = variant.vep.in_repeat_region
    if repeat is None:
        out.not_evaluated.append({"code": "PM4/BP3", "needs": NEEDS["PM4/BP3"]})
    else:
        out.evaluated.append("PM4/BP3")
        out.items.append(_auto("BP3" if repeat else "PM4", BP3_POINTS if repeat else PM4_POINTS, "VEP consequence and repeat annotation (S04 4.4)", as_of))
    consequence = variant.vep.consequence if is_safe_value(variant.vep.consequence) else "this consequence"  # joined VEP terms contain an ampersand
    out.abstentions.append(("NO_PREDICTOR_IN_DOMAIN", {"consequence": consequence}))
    return out


def evaluate_pvs1(variant: S03Variant, context: Optional[GeneContext], as_of: Optional[str]) -> Outcome:
    """PVS1 at Very Strong only when every condition of S04 4.3 holds: an established loss-of-function mechanism, VEP `LoF` high confidence and `NMD`
    predicted. Anything else is "not evaluated" with the need stated; the AT18 strength tree is not built."""
    out = Outcome()
    ok = context is not None and context.mechanism == "LoF" and context.pvs1_allowed is not False and variant.vep.lof == "HC" and variant.vep.nmd is True
    if ok:
        out.evaluated.append("PVS1")
        out.items.append(_auto("PVS1", PVS1_POINTS, f"VEP LoF and NMD; {AT18_DOI}", as_of))
    else:
        out.not_evaluated.append({"code": "PVS1", "needs": NEEDS["PVS1"]})
    return out


def _gate_predictor(name: str, params: Params, as_of: Optional[str], out: Outcome, *, needed: bool) -> bool:
    decision = licences.gate(name, params.licence_mode, as_of)
    if decision.allowed:
        out.used.append(name)
        return True
    out.denied.append({"id": name, "reason": decision.reason})
    if needed:
        if decision.reason == "MODE_FORBIDS":
            out.abstentions.append(("LICENCE_DENIED", {"predictor": licences.REGISTER[name].display, "mode": params.licence_mode}))
        else:
            out.abstentions.append(
                ("ASOF_NO_VERSION", {"predictor": licences.REGISTER[name].display if name in licences.REGISTER else name, "as_of": as_of or "none"})
            )
    return False


def evaluate_missense(variant: S03Variant, context: Optional[GeneContext], params: Params, as_of: Optional[str]) -> Outcome:
    """PP3 or BP4 from the declared primary predictor, weakened by a second predictor when one is declared (S04 4.2)."""
    out = Outcome()
    table = select_table(as_of)
    if table is None or table.bands is None:
        out.abstentions.append(("ASOF_BEFORE_TABLE", {"as_of": as_of or "none", "table_date": earliest_table_date()}))
        return out
    primary = params.primary_predictor
    if not _gate_predictor(primary, params, as_of, out, needed=True):
        return out
    if primary not in variant.scores:
        out.abstentions.append(("PREDICTOR_NOT_SUPPLIED", {"predictor": licences.REGISTER[primary].display}))
        return out
    score = variant.scores[primary]
    primary_points = band_points(score, table.bands[primary])
    detail: dict[str, Any] = {"primary": {"predictor": primary, "score": score, "band": band_label(score, table.bands[primary]), "points": primary_points}}
    second_points: Optional[int] = None
    second = params.second_predictor
    if second is not None and _gate_predictor(second, params, as_of, out, needed=False) and second in variant.scores:
        second_score = variant.scores[second]
        second_points = band_points(second_score, table.bands[second])
        detail["concordance"] = {"predictor": second, "score": second_score, "band": band_label(second_score, table.bands[second]), "points": second_points}
    combined = _concordant(primary_points, second_points)
    detail["rule"] = "primary predictor alone" if second_points is None else "weaker magnitude of the two predictors"
    if second_points is not None and primary_points != 0 and combined == 0:
        out.discordant = True
        out.abstentions.append(("PREDICTOR_DISCORDANT", {"A": licences.REGISTER[primary].display, "B": licences.REGISTER[str(second)].display}))
    capped, why = mechanism_cap(combined, context.mechanism if context else "unknown", context.pp3_cap if context else None)
    if why is not None:
        detail["cap"] = why
        out.banners.append(render(BANNER_MECHANISM_CAP, mechanism=context.mechanism) if why == "mechanism" and context else BANNER_PP3_CAP)
    out.evaluated.append("PP3/BP4")
    if capped != 0:
        out.items.append(_auto("PP3" if capped > 0 else "BP4", capped, f"{BG25_DOI} Table 1", table.published, detail))
        for name in [primary] + ([second] if second_points is not None and second else []):
            out.edges.append(
                {"from": f"{name}:{variant.id}", "to": f"{'PP3' if capped > 0 else 'BP4'}:{variant.id}", "type": "supports", "source": BG25_DOI, "stage": "S04"}
            )
    return out


def evaluate_splice(variant: S03Variant, params: Params, as_of: Optional[str]) -> Outcome:
    """PP3 or BP4 from a SpliceAI-type delta score (S04 4.2). The predictor is class D: refused in an `open_only` run."""
    out = Outcome()
    if not _gate_predictor("spliceai", params, as_of, out, needed=True):
        return out
    if "spliceai" not in variant.scores:
        out.abstentions.append(("PREDICTOR_NOT_SUPPLIED", {"predictor": licences.REGISTER["spliceai"].display}))
        return out
    delta = variant.scores["spliceai"]
    points = splice_points(delta)
    out.evaluated.append("PP3/BP4")
    if points != 0:
        out.items.append(
            _auto(
                "PP3" if points > 0 else "BP4", points, f"{W23_DOI} thresholds", as_of, {"primary": {"predictor": "spliceai", "score": delta, "points": points}}
            )
        )
        out.edges.append(
            {"from": f"spliceai:{variant.id}", "to": f"{'PP3' if points > 0 else 'BP4'}:{variant.id}", "type": "supports", "source": W23_DOI, "stage": "S04"}
        )
    return out


def evaluate_variant(variant: S03Variant, context: Optional[GeneContext], params: Params, as_of: Optional[str]) -> Outcome:
    """All automated criteria for one variant, routed by consequence (S04 4.1)."""
    out = evaluate_frequency(variant, as_of)
    route, _term = route_consequence(variant.vep.consequence)
    if route == "missense":
        out.merge(evaluate_missense(variant, context, params, as_of))
    elif route == "splice":
        out.merge(evaluate_splice(variant, params, as_of))
    elif route == "lof":
        out.merge(evaluate_pvs1(variant, context, as_of))
    elif route == "inframe":
        out.merge(evaluate_inframe(variant, as_of))
    else:
        out.abstentions.append(
            ("NO_PREDICTOR_IN_DOMAIN", {"consequence": variant.vep.consequence if is_safe_value(variant.vep.consequence) else "this consequence"})
        )
    return out
