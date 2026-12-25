"""SB9-11: the assumed seeds of the 9b rule table and the reviewer pack (OWNER SB9-D2 and OD-056; DEFAULT_ASSUMED).

IMP39 built the table schema, the loader and the draft-or-signed gate. What was left: the seeds ("Seeds are `assumed`", SB9 section 4) and "reviewer pack"
(SB9 section 10, SB9-11). Under the defaults the table is a DRAFT: every row is `assumed`, no row is signed, and the pack is what a named reviewer would be
handed. The pack never signs anything and never fills a verdict. Without a signed table 9b gives zero `reachable` cells (SB9 section 4).

The seed notes are statements that SB9 section 4 makes about two published sources; they are carried as notes for the reviewer to check and are
UNVERIFIED here (neither source was re-read). They are NOT engine defaults: the engine has no default capacity (S09 section 4) and reads the capacity a
person enters. A seed row names a family, a tissue set, a reach class, a strength and a source id, and holds no administration plan.
"""

from __future__ import annotations

from typing import Any, Mapping

from genoarch_target.s9b_reach import ReachRuleTable

from .f2b_hook import STAND_IN, OutputGuard
from .settings import DEFAULT_SETTINGS, SYNTHETIC_NOTICE, DecisionSettings, assumptions, wording_state

SEED_NOTES = (
    {
        "id": "NOTE-CAPACITY",
        "text": "SB9 section 4 states that a common viral genome is about 4.7 kb and that the optimum is under 5.0 kb once regulatory elements are counted.",
        "source_ref": "WA19",
        "status": "UNVERIFIED: a statement of the spec, the source was not re-read; not an engine default",
    },
    {
        "id": "NOTE-CNS-REACH",
        "text": "SB9 section 4 states that one serotype reaches the central nervous system after systemic delivery.",
        "source_ref": "WA19",
        "status": "UNVERIFIED: a statement of the spec, the source was not re-read",
    },
    {
        "id": "NOTE-TISSUE-EXAMPLES",
        "text": "SB9 section 4 points to delivery examples by tissue in the N=1 Collaborative paper; its supplements are unread.",
        "source_ref": "N1C25",
        "status": "UNVERIFIED: supplements unread",
    },
    {
        "id": "NOTE-PERSON-FACTORS",
        "text": "Tissue is the only person-adjacent input; the further factors that two review papers list stay with a person.",
        "source_ref": "LA24; SC25",
        "status": "UNVERIFIED: a statement of the spec",
    },
)


def seed_table(doc: Mapping[str, Any]) -> ReachRuleTable:
    """A DRAFT `ReachRuleTable` from a seed document. Every row must be `assumed`; a document that asks for another strength or a signed state is refused."""
    if doc.get("synthetic_notice") != SYNTHETIC_NOTICE:
        raise ValueError("a seed document carries the synthetic notice")
    if any(row.get("strength") != "assumed" for row in doc["rows"]):
        raise ValueError("every seed row is `assumed`")
    return ReachRuleTable(version=doc["version"], state="draft", rows=doc["rows"])


def check_seed_table(table: ReachRuleTable, guard: OutputGuard = STAND_IN) -> list[str]:
    """Problems with a seed table (empty list: none): not a draft, a row that is not `assumed`, a missing source id, a duplicate id, a scope-guard hit."""
    problems: list[str] = []
    if table.state != "draft" or table.signed_on or table.reviewer_ref:
        problems.append("a seed table is a draft with no signature")
    ids = [r.id for r in table.rows]
    if len(ids) != len(set(ids)):
        problems.append("row ids are not unique")
    for row in table.rows:
        if row.strength != "assumed":
            problems.append(f"{row.id}: a seed row is `assumed`")
        if not row.source_ref:
            problems.append(f"{row.id}: no source id")
    problems.extend(f"scope guard: {path} {klass}" for path, klass in guard.tree_hits(table.model_dump(by_alias=True)))
    return problems


def build_reviewer_pack(table: ReachRuleTable, settings: DecisionSettings = DEFAULT_SETTINGS) -> dict[str, Any]:
    """What a named reviewer is handed: each row with an empty verdict, the notes to check, and the sign-off form with nothing filled in."""
    return {
        "block": "reviewer_pack",
        "table": {"version": table.version, "state": table.state, "rows": len(table.rows)},
        "rows": [
            {
                "id": r.id,
                "family": r.family,
                "tissues": list(r.tissues),
                "reach_class": r.reach_class,
                "strength": r.strength,
                "source_ref": r.source_ref,
                "question": "Does the source support this row for these tissues?",
                "reviewer_verdict": None,
            }
            for r in table.rows
        ],
        "notes": [dict(n) for n in SEED_NOTES],
        "sign_off": {
            "required_role": "expert_reviewer",
            "second_person_diff_required": settings.sb9_d2_second_person,
            "reviewer_ref": None,
            "signed_on": None,
            "second_person_ref": None,
            "signed": False,
        },
        "wording_state": wording_state(settings, "OD-056"),
        "effect_of_no_signature": "zero reachable cells; every cell is conditional or not assessable",
        "assumptions": assumptions(settings, "SB9-D2", "OD-056"),
    }


def render_pack_markdown(pack: Mapping[str, Any]) -> str:
    """The pack as plain Markdown, byte-stable, for a reviewer to read outside the platform. It states that it is an unsigned draft."""
    lines = [
        "# Reach table review pack (draft, unsigned)",
        "",
        f"Table version {pack['table']['version']}, state {pack['table']['state']}, {pack['table']['rows']} rows. Research use only.",
        "",
        "| id | family | tissues | reach class | strength | source | verdict |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for r in pack["rows"]:
        lines.append(f"| {r['id']} | {r['family']} | {', '.join(r['tissues'])} | {r['reach_class']} | {r['strength']} | {r['source_ref']} | (empty) |")
    lines += ["", "Notes to check (each is UNVERIFIED here):", ""]
    lines += [f"- {n['id']}: {n['text']} Source: {n['source_ref']}." for n in pack["notes"]]
    sign = pack["sign_off"]
    lines += ["", f"Sign-off: role {sign['required_role']}; second person required: {sign['second_person_diff_required']}; signed: {sign['signed']}.", ""]
    return "\n".join(lines)


__all__ = ["SEED_NOTES", "build_reviewer_pack", "check_seed_table", "render_pack_markdown", "seed_table"]
