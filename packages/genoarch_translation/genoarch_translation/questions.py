"""The partner-question list (S15 section 4.8): fixed templates, slots filled by rule, no language model.

Each template fires once per matching ledger entry, section state, trial row or retrieval row. Only partner types the case asked for are used.
Questions are numbered ``Q01`` upward in partner order, then template order, then match order. ``derived_from`` names what caused the question:
ledger ids, a registry id, ``retrieval:<entity>``, ``case`` or a section name. No question carries a number, a protocol or a procedure
(S15 section 4.8; owner decision D-S15-3 asks a clinical geneticist and a regulatory-affairs reader to review the wording).

A template whose slot cannot be filled does not fire: a question with an empty slot would be a wrong question.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Sequence, Tuple

from .dossier import LedgerEntry, Question, RegulatoryMap, RetrievalRow, Target, TrialLandscape
from .questions_data import PARTNER_ORDER, TEMPLATE_SET_VERSION, TEMPLATES

SLOT = re.compile(r"\{([a-z_]+)\}")

__all__ = ["TEMPLATE_SET_VERSION", "build_questions"]


def _fill(text: str, slots: Dict[str, Optional[str]]) -> Optional[str]:
    """The text with its slots filled, or ``None`` when any slot has no value."""
    names = SLOT.findall(text)
    if any(not slots.get(name) for name in names):
        return None
    return SLOT.sub(lambda m: str(slots[m.group(1)]), text)


def _gene_of(entry_subject: str, default_gene: Optional[str]) -> Optional[str]:
    return default_gene if entry_subject in ("case", "") else entry_subject


def build_questions(
    *,
    partner_types: Sequence[str],
    profile: str,
    jurisdictions: Sequence[str],
    ledger: Sequence[LedgerEntry],
    landscape: TrialLandscape,
    retrieval: Sequence[RetrievalRow],
    regulatory_map: RegulatoryMap,
    orphan_status: str,
    targets: Sequence[Target],
    top_gene: Optional[str],
) -> List[Question]:
    """The ordered questions. A template fires once per matching ledger entry, trial row or retrieval row; the same template, gene and registry id
    never fire twice. A template with a ``profile`` trigger fires on the profile alone; every other template needs its partner type requested."""
    default_gene = top_gene or "the top candidate"
    juris = " and ".join(jurisdictions)
    out: List[Tuple[str, str, str, List[str]]] = []
    seen: set = set()

    def add(template: Dict[str, Any], derived: List[str], **slots: Optional[str]) -> None:
        slots.setdefault("gene", default_gene)
        slots.setdefault("jurisdictions", juris)
        slots.setdefault("partner", "the receiving partner")
        key = (template["template_id"], slots.get("gene"), slots.get("nct_id"))
        text = _fill(template["text"], slots)
        if key in seen or text is None:
            return
        seen.add(key)
        out.append((template["template_id"], template["partner_type"], text, derived))

    for partner in PARTNER_ORDER:
        for template in (t for t in TEMPLATES if t["partner_type"] == partner):
            trigger: Dict[str, Any] = template["trigger"]
            kind = trigger["kind"]
            if partner not in set(partner_types) and kind != "profile":
                continue
            if kind == "ledger_code":
                for entry in ledger:
                    if entry.code in trigger["match"]:
                        add(template, [entry.ledger_id], gene=_gene_of(entry.subject, default_gene))
            elif kind == "resolves_kind":
                for entry in ledger:
                    if any(r.kind in trigger["match"] for r in entry.resolves_with):
                        add(template, [entry.ledger_id], gene=_gene_of(entry.subject, default_gene))
            elif kind == "trial_relation":
                for study in landscape.studies:
                    if study.mechanism_relation in trigger["match"]:
                        add(template, [study.id], gene=study.matched_gene or default_gene, nct_id=study.id)
            elif kind == "evidence_level":
                for row in retrieval:
                    if row.evidence_level in trigger["match"]:
                        add(template, [f"retrieval:{row.entity_id}"], gene=row.gene)
            elif kind == "section_present" and "regulatory_map" in trigger["match"] and regulatory_map.rows:
                add(template, ["regulatory_map"])
            elif kind == "section_status" and trigger["section"] == "orphan_designations" and orphan_status == trigger["status"]:
                add(template, ["orphan_designations"])
            elif kind == "profile" and profile in trigger["match"]:
                add(template, ["header.profile"])
            elif kind == "always":
                add(template, ["case"])
    return [Question(qid=f"Q{i + 1:02d}", template_id=t, partner_type=p, text=text, derived_from=d) for i, (t, p, text, d) in enumerate(out)]
