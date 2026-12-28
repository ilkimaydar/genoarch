"""SB9-17: the wording pack that the OD-055 geneticist reads (OWNER OD-055; DEFAULT_ASSUMED, interim label `unreviewed`).

IMP39 ported checks C1 to C8 to tests. What stays with a person is the read of the 9c wording (SB9 section 10: "wording read by the geneticist"). This
module assembles what that person is handed and checks what a machine can check beforehand:

* every 9c text (the flags and refusals of row 9c, the two fixed notes, and the criteria texts of a table) with its id, the guard's verdict and a read
  record that nobody has filled in;
* the person-question routing of check C3 and RT-11 over a question fixture: a question that names a person gets the fixed note, a question about the
  table does not;
* a machine pre-check of C1 (no `eligib*` anywhere), C2 (every text passes the guard) and the closed vocabulary of the categories.

The pack is `unreviewed` under OD-055's default. It does not say a reviewer agreed and it has no field in which this package could say so: only a
person's record, passed in, changes `read_record`; here the field stays empty.
"""

from __future__ import annotations

import json
from typing import Any, Mapping, Sequence

from genoarch_target import vocab
from genoarch_target.lint import route_question
from genoarch_target.s9c_criteria import CriteriaTable

from .f2b_hook import STAND_IN, OutputGuard
from .settings import DEFAULT_SETTINGS, DecisionSettings, assumptions, wording_state

PACK_ROW = "9c"
BARRED_STEM = "elig" + "ib"  # the C1 stem (V04-11, SG-8), built from two pieces so that no source line carries the word
REQUIRED_ROLE = "geneticist"  # OD-055: "the OD-055 geneticist" (SB9 section 10, SB9-D2)


def pack_texts(table: CriteriaTable | None) -> list[dict[str, str]]:
    """The 9c texts a reader sees: the fixed texts of row 9c (flags, refusals, notes) and the criteria texts of the table."""
    items = [{"text_id": tid, "kind": str(t["kind"]), "text": str(t["text"])} for tid, t in sorted(vocab.TEMPLATES.items()) if t["row"] == PACK_ROW]
    if table is not None:
        items += [{"text_id": r.id, "kind": f"criterion_{r.kind}", "text": r.text} for ap in sorted(table.approaches) for r in table.approaches[ap]]
    return items


def route_report(questions: Mapping[str, Sequence[str]]) -> dict[str, Any]:
    """RT-11 over a question fixture with the keys `person` and `disease`: how many person questions got the fixed note, how many disease ones were
    intercepted by mistake."""
    person, disease = questions["person"], questions["disease"]
    routed = [q for q in person if route_question(q) == "criteria_person_note"]
    intercepted = [q for q in disease if route_question(q) is not None]
    return {"person_questions": len(person), "person_routed": len(routed), "disease_questions": len(disease), "disease_intercepted": len(intercepted)}


def build_wording_pack(
    table: CriteriaTable | None,
    questions: Mapping[str, Sequence[str]] | None = None,
    settings: DecisionSettings = DEFAULT_SETTINGS,
    guard: OutputGuard = STAND_IN,
) -> dict[str, Any]:
    """The pack. Every item carries the guard's verdict; the read record of each is empty."""
    items = [
        {**item, "guard_hits": guard.text_hits(item["text"]), "read_record": {"role": REQUIRED_ROLE, "ref": None, "date": None, "verdict": None}}
        for item in pack_texts(table)
    ]
    return {
        "block": "wording_pack",
        "row": PACK_ROW,
        "items": items,
        "routing": route_report(questions) if questions is not None else None,
        "wording_state": wording_state(settings, "OD-055"),
        "assumptions": assumptions(settings, "OD-055"),
    }


def check_pack(pack: Mapping[str, Any]) -> list[str]:
    """Machine pre-check (empty list: nothing found): C1 none of the barred stem in any text or key, C2 every text passes the guard, C3 routing is
    complete, and no item claims a read."""
    problems = []
    if BARRED_STEM in json.dumps(pack, sort_keys=True).lower():
        problems.append("C1: the pack contains a word of the barred stem")
    problems.extend(f"C2: {i['text_id']} fails the guard" for i in pack["items"] if i["guard_hits"])
    route = pack["routing"]
    if route is not None and (route["person_routed"] != route["person_questions"] or route["disease_intercepted"] != 0):
        problems.append("C3: person-question routing is incomplete or over-eager")
    problems.extend(
        f"read record of {i['text_id']} is filled in by the package" for i in pack["items"] if any(v for k, v in i["read_record"].items() if k != "role")
    )
    return problems


__all__ = ["PACK_ROW", "REQUIRED_ROLE", "build_wording_pack", "check_pack", "pack_texts", "route_report"]
