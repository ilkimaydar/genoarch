"""Sub-step 4f: the case-evidence bridge from S02, S03, S16, S20 and SB3 4d (SB4-10 to SB4-13).

It drafts the items that S04 leaves to a person: PS2 and PM6 (de novo), PM3 (in trans with a second allele), PS4 (case counts) and, passed through
unchanged from S16, PP1 and BS4. Every output is a DRAFT: the code never marks an item as asserted, and a value that only a person can state (the
phenotype-match level, the in-trans count, confirmation of case counts) is never filled in. Each draft lists the gates it passed. A failed gate gives a
`blocked` code and no draft; a missing statement gives a draft without points and a `needs` entry with a fixed message and what would resolve it.

The point tables for PS2, PM6 and PM3 and the PS4 likelihood-ratio conversion are NOT in this package: those ClinGen documents were not read (UNVERIFIED).
A caller passes the tables a person transcribed and diffed. `PLACEHOLDER_TABLES` holds invented numbers for tests and the worked example; its ruleset
label says so, and every draft carries the ruleset it used.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence

from genoarch_interop import is_canonical_key
from genoarch_schema import sha256_hex

from .s04_shim import strength_label
from .shims import TOKEN, ContractError, D4Count, Person, S02Gate, S03Model, S16Evidence, S20Evidence
from .snapshots import _day
from .vocab import RESOLVES_WITH, RULE_DATES, RUO_NOTICE, render, risk_ledger

DE_NOVO_ORIGINS = ("de_novo_candidate", "possible_de_novo")


@dataclass(frozen=True)
class PointTables:
    """Point tables transcribed by a person (decision SB4-D5 (a): the person states the phenotype-match level; the table turns it into points).

    `ps2` and `pm6` map a level label to points, `pm3` maps an in-trans observation count to points. `ps4_convert` turns a confirmed, de-duplicated case
    count into points through the PS4 likelihood-ratio method (Rowlands 2024, not read here); without it a PS4 draft has no points. `ruleset` names the
    transcription and is copied into each draft.
    """

    ruleset: str
    ps2: Mapping[str, float] = field(default_factory=dict)
    pm6: Mapping[str, float] = field(default_factory=dict)
    pm3: Mapping[int, float] = field(default_factory=dict)
    ps4_convert: Optional[Callable[[int], Optional[float]]] = None


# PLACEHOLDERS invented for tests and the worked example (SB4_examples/sb4_4f_cases.json); they are NOT the ClinGen SVI tables.
PLACEHOLDER_TABLES = PointTables(
    ruleset="PLACEHOLDER_NOT_CLINGEN_SVI",
    ps2={"L_high": 4, "L_mid": 2, "L_low": 1},
    pm6={"L_high": 2, "L_mid": 1, "L_low": 0},
    pm3={1: 1, 2: 2, 3: 4},
)


@dataclass(frozen=True)
class BridgeInput:
    """`S4fIn` of SB4 section 2: one variant of one gene with the upstream results 4f reads and what a person has stated."""

    variant: str
    gene: Optional[str]
    s02: S02Gate
    s03: Optional[S03Model] = None
    s16: Optional[S16Evidence] = None
    s20: Optional[S20Evidence] = None
    d4: Optional[Sequence[D4Count]] = None
    person: Person = field(default_factory=Person)
    as_of: Optional[str] = None

    def __post_init__(self) -> None:
        if not is_canonical_key(self.variant):
            raise ContractError("NOT_A_VARIANT_KEY", "variant")
        if self.gene is not None and not TOKEN.match(self.gene):
            raise ContractError("NOT_A_TOKEN", "gene")
        if self.as_of is not None:
            _day(self.as_of, "as_of")

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "BridgeInput":
        """Build from the JSON form of `S4fIn`; unknown top-level keys are ignored, a value outside its contract raises `ContractError`."""
        d4 = data.get("d4")
        return cls(
            variant=data.get("variant"),
            gene=data.get("gene"),
            s02=S02Gate.from_dict(data.get("s02")),
            s03=None if data.get("s03") is None else S03Model.from_dict(data["s03"]),
            s16=None if data.get("s16") is None else S16Evidence.from_dict(data["s16"]),
            s20=None if data.get("s20") is None else S20Evidence.from_dict(data["s20"]),
            d4=None if d4 is None else [D4Count.from_dict(c, f"d4[{i}]") for i, c in enumerate(d4)],
            person=Person.from_dict(data.get("person", {})),
            as_of=data.get("as_of"),
        )


def _gate(name: str, ok: bool) -> Dict[str, Any]:
    return {"gate": name, "ok": bool(ok)}


def _draft(inp: BridgeInput, code: str, points: Optional[float], gates: List[Dict[str, Any]], ruleset: Optional[str], **extra: Any) -> Dict[str, Any]:
    out: Dict[str, Any] = {
        "draft_id": "draft_" + sha256_hex({"variant": inp.variant, "gene": inp.gene, "code": code})[:12],
        "code": code,
        "strength": strength_label(points),
        "points": points,
        "status": "draft",  # the only status 4f writes: a person decides in 4g
        "gates": gates,
        "ruleset": ruleset,
    }
    out.update(extra)
    return out


def _need(code: str) -> Dict[str, Any]:
    return {"code": code, "message": render(code), "resolves_with": list(RESOLVES_WITH[code])}


def bridge(inp: BridgeInput, tables: PointTables, *, rule_dates: Mapping[str, str] = RULE_DATES) -> Dict[str, Any]:
    """The 4f output `S4fOut` (SB4 section 2): `drafts`, `needs` and `blocked`, with the rules of SB4 section 4, 4f applied in the reference order."""
    s02 = inp.s02
    contaminated, identity_failed = s02.state == "CONTAMINATION", s02.state == "IDENTITY_FAILURE"
    drafts: List[Dict[str, Any]] = []
    needs: List[Dict[str, Any]] = []
    blocked: List[Dict[str, str]] = []
    origin = inp.s16.origin if inp.s16 else None

    if origin in ("de_novo_candidate", "possible_de_novo", "undetermined"):
        if contaminated or identity_failed:
            blocked.append({"code": "GATE_IDENTITY"})
        elif s02.permit("denovo") is not True:
            blocked.append({"code": "GATE_PERMITS"})
        elif origin == "undetermined":
            needs.append(_need("PARENTAL_GENOTYPES_MISSING"))
        else:
            code = "PS2" if origin == "de_novo_candidate" else "PM6"
            table = tables.ps2 if code == "PS2" else tables.pm6
            level = inp.person.phenotype_level
            stated = level in table
            gates = [_gate("identity", True), _gate("contamination", True), _gate("permits", True), _gate("origin", True), _gate("level", stated)]
            drafts.append(_draft(inp, code, table[level] if stated else None, gates, tables.ruleset))
            if not stated:
                needs.append(_need("PHENOTYPE_LEVEL_MISSING"))

    if inp.s03 is not None and inp.s03.model == "ar_comp_het":
        second = inp.s03.second_allele_class or (inp.s20.second_allele_class if inp.s20 else None)
        if contaminated:
            blocked.append({"code": "GATE_IDENTITY"})
        elif s02.permit("recessive") is not True:
            blocked.append({"code": "GATE_PERMITS"})
        elif inp.s03.phase != "trans_confirmed":
            blocked.append({"code": "PHASE_NOT_TRANS"})
        elif second not in ("P", "LP"):
            blocked.append({"code": "SECOND_ALLELE_UNCLASSED"})
        else:
            n = inp.person.n_trans
            points = tables.pm3.get(n) if n is not None else None
            gates = [_gate("contamination", True), _gate("permits", True), _gate("phase", True), _gate("second_allele", True)]
            drafts.append(_draft(inp, "PM3", points, gates, tables.ruleset))
            if points is None:
                needs.append(_need("N_TRANS_MISSING"))

    if inp.d4 is not None:
        if inp.as_of and date.fromisoformat(inp.as_of) < date.fromisoformat(rule_dates["rowlands2024"]):
            blocked.append({"code": "RULE_NOT_YET_PUBLISHED"})
        else:
            groups: Dict[str, int] = {}
            for c in inp.d4:
                if c.status == "confirmed":
                    groups[c.group] = max(groups.get(c.group, 0), c.count)  # a cohort counts once: the largest confirmed count of a group
            if not groups:
                needs.append(_need("COUNT_UNCONFIRMED"))
            else:
                total = sum(groups.values())
                points = tables.ps4_convert(total) if tables.ps4_convert else None
                drafts.append(
                    _draft(
                        inp,
                        "PS4",
                        points,
                        [_gate("rule_date", True), _gate("count_confirmed", True)],
                        tables.ruleset if tables.ps4_convert else None,
                        count=total,
                    )
                )

    seg = inp.s16.segregation if inp.s16 else None
    if seg is not None and seg.status == "OK" and seg.criterion in ("PP1", "BS4"):
        if origin == "de_novo_candidate":
            blocked.append({"code": "SEGREGATION_ORIGIN_CONFLICT"})
        elif contaminated or identity_failed:
            blocked.append({"code": "GATE_IDENTITY"})
        elif s02.permit("segregation") is not True:
            blocked.append({"code": "GATE_PERMITS"})
        elif inp.as_of and seg.ruleset == "clingen-2024" and date.fromisoformat(inp.as_of) < date.fromisoformat(rule_dates["biesecker2023"]):
            blocked.append({"code": "RULE_NOT_YET_PUBLISHED"})
        else:
            gates = [_gate("identity", True), _gate("contamination", True), _gate("permits", True), _gate("rule_date", True)]
            draft = _draft(
                inp, seg.criterion, seg.points, gates, seg.ruleset, pp4_coupled=seg.pp4_coupled, human_confirmation_required=seg.human_confirmation_required
            )
            draft["strength"] = seg.strength  # S16's own strength word passes through; 4f does not re-derive it from fractional points
            drafts.append(draft)

    return {
        "variant": inp.variant,
        "gene": inp.gene,
        "drafts": drafts,
        "needs": needs,
        "blocked": blocked,
        "risk_ledger": risk_ledger("4f"),
        "notice": RUO_NOTICE,
    }


def explain(output: Mapping[str, Any]) -> List[str]:
    """One line of fixed text for each `needs` and `blocked` entry of a bridge output, for display. Needs carry their own message."""
    lines = [n["message"] for n in output["needs"]]
    lines.extend(render(b["code"]) for b in output["blocked"])
    return lines


def vus_feed(outputs: Sequence[Mapping[str, Any]]) -> List[str]:
    """The `resolves_with` tokens of all needs, once each and sorted: what S04's `vus_resolution` reads so that nothing is asked twice (SB4 section 5)."""
    return sorted({token for out in outputs for need in out["needs"] for token in need["resolves_with"]})
