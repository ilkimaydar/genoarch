"""The kind and direction table as reviewed data (task B2) and the vital-organ panel label (task B7), both under decision S14:O1.

S14 4 fixes the evidence level and the direction of every flag kind, and says the schema repeats the table and a test checks that they agree.
`genoarch_safety.rules.KINDS` is that engine table. This module holds the same table a second time, typed from the S14 4 text, as plain rows with a
digest, so that three things become possible without editing the engine: (1) a test compares two independently typed tables, (2) a person's sign-off
can be bound to the exact table it covers (the digest changes when any row changes, and a stale sign-off stops applying), and (3) the output can say
that the levels and the panel are an assumed default until that sign-off exists. The level names where a record comes from; it never names how harmful
a record is, and no row has a score, probability, rate or rank field.

Research use only. This module signs nothing off and cannot tell whether a review took place.
"""

from __future__ import annotations

from dataclasses import dataclass, fields
from typing import Any, Mapping, Optional

from genoarch_safety import rules
from genoarch_schema import sha256_hex

from .defaults import ASSUMED_LABEL, SET_LABEL, Settings

LEVELS = ("EV1", "EV2", "EV3", "EV4", "EV5")
DIRECTIONS = ("both", "increase", "decrease")
OWN_DIRECTION_KINDS = ("phewas_locus", "mendelian_randomisation", "ot_safety_event")  # S14 4: the flag carries the direction of its own record


@dataclass(frozen=True)
class KindRow:
    """One row of the S14 4 table. `applies_to` is None where the record states its own direction."""

    kind: str
    level: str
    applies_to: Optional[str]


# Typed from the table "Levels and direction" of S14 4 (not copied from the engine table).
REVIEWED_KIND_TABLE: tuple[KindRow, ...] = tuple(
    KindRow(kind, level, applies)
    for level, applies, kinds in (
        ("EV1", "both", ("label_boxed", "label_contraindication", "label_change", "rems_submission", "withdrawal")),
        ("EV2", "both", ("trial_stop_safety", "trial_serious_events")),
        ("EV3", "decrease", ("lof_constraint", "haploinsufficiency", "human_lof_disease")),
        ("EV3", "increase", ("triplosensitivity", "human_gof_disease")),
        ("EV3", None, ("phewas_locus", "mendelian_randomisation")),
        ("EV4", "both", ("faers_signal",)),
        ("EV5", "decrease", ("essentiality", "ko_phenotype")),
        ("EV5", None, ("ot_safety_event",)),
        ("EV5", "both", ("expression_vital", "in_vitro_liability", "class_prior")),
    )
    for kind in kinds
)


def table_digest(rows: tuple[KindRow, ...] = REVIEWED_KIND_TABLE) -> str:
    """The digest that a sign-off is bound to: a hash over every row, so any change of a kind, a level or a direction changes it."""
    return sha256_hex([{"kind": r.kind, "level": r.level, "applies_to": r.applies_to} for r in sorted(rows, key=lambda r: r.kind)])


def invariants(rows: tuple[KindRow, ...] = REVIEWED_KIND_TABLE) -> list[str]:
    """Problems found in a table; an empty list means the checks below passed (S14 2 and S14 4)."""
    problems: list[str] = []
    seen: set[str] = set()
    for row in rows:
        if row.kind in seen:
            problems.append(f"{row.kind}: listed twice")
        seen.add(row.kind)
        if row.level not in LEVELS:
            problems.append(f"{row.kind}: level is not one of EV1 to EV5")
        if row.applies_to is not None and row.applies_to not in DIRECTIONS:
            problems.append(f"{row.kind}: direction is not one of both, increase, decrease or the record's own")
        if row.level in ("EV1", "EV2", "EV4") and row.applies_to != "both":
            problems.append(f"{row.kind}: a regulator, trial or spontaneous-report kind applies to both directions (S14 4)")
        if (row.applies_to is None) != (row.kind in OWN_DIRECTION_KINDS):
            problems.append(f"{row.kind}: only the variant-effect and Open Targets direction kinds carry their own direction (S14 4)")
    allowed = {"kind", "level", "applies_to"}
    if {f.name for f in fields(KindRow)} != allowed:
        problems.append("a row has a field beyond kind, level and applies_to (no field that could carry a figure of that kind may exist)")
    return problems


def compare_with_engine(rows: tuple[KindRow, ...] = REVIEWED_KIND_TABLE, kinds: Optional[Mapping[str, Any]] = None) -> list[str]:
    """Differences between this table and the engine table of `genoarch_safety` (levels, directions and the set of kinds)."""
    engine = rules.KINDS if kinds is None else kinds
    problems: list[str] = []
    mine = {r.kind: r for r in rows}
    for kind in sorted(set(mine) - set(engine)):
        problems.append(f"{kind}: in the reviewed table, not in the engine")
    for kind in sorted(set(engine) - set(mine)):
        problems.append(f"{kind}: in the engine, not in the reviewed table")
    for kind in sorted(set(mine) & set(engine)):
        if mine[kind].level != engine[kind].level:
            problems.append(f"{kind}: level differs")
        if mine[kind].applies_to != engine[kind].applies_to:
            problems.append(f"{kind}: direction differs")
    return problems


def review_state(settings: Settings, rows: tuple[KindRow, ...] = REVIEWED_KIND_TABLE) -> dict[str, Any]:
    """What is on record for the table: the digest, the sign-off state (none, bound or stale) and the label that follows from it."""
    digest = table_digest(rows)
    state = settings.signoff_state(digest)
    return {
        "decision_id": "S14:O1",
        "label": SET_LABEL if state == "bound" else ASSUMED_LABEL,
        "signoff": state,
        "table_digest": digest,
        "n_kinds": len(rows),
    }


def panel_label(settings: Settings) -> dict[str, Any]:
    """The vital-organ panel in use (B7), with its organs and the label of the decision: the contents are a pick until a person signs them off."""
    organs = rules.VITAL_PANELS.get(settings.vital_panel)
    if organs is None:
        raise ValueError("unknown vital-organ panel")
    return {
        "decision_id": "S14:O1",
        "label": ASSUMED_LABEL if settings.vital_panel == "v1" else SET_LABEL,
        "panel": settings.vital_panel,
        "organs": list(organs),
        "contents": "a pick that S14 4 marks as such; exposure is context, not an outcome",
    }
