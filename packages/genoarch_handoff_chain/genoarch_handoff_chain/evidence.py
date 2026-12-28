"""Evidence that enters S04 from S16, from the mitochondrial sub-step 4a and from the curation sub-step 4g (IFC01-S04POINTS, -S04RULESET, -S04PP4, -S04STRENGTH,
-S04UEVID; IFC04 themes TH18 and TH06; findings VER12-009, VER12-012, VER12-013).

S04 takes person-entered evidence only: an item needs a public citation (a DOI, a PubMed or a PubMed Central identifier), an as-of date and a pseudonymous
reviewer reference, and its points come from its strength, never from the sender (S04 section 4.4). The stages that propose evidence have none of those:
S16 gives fractional points and a ruleset name S04 does not know, 4a gives items with no points and the ruleset `acmg2015_combining`, 4g gives rows without an
as-of date or a reviewer and with an internal citation reference.

So an adapter here produces an `EvidenceDraft`: the code and strength a stage proposes, nothing more. A draft becomes an item only through `complete_draft`,
which needs the three facts from a person. Nothing is invented, no ruleset name of another stage is forwarded as S04's, and fractional points are never rounded
into a strength. The result is checked by S04's own `screen_user_evidence` in the tests, not copied here.
"""
from __future__ import annotations

import string
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Optional

from genoarch_evidence.codes import AUTOMATED_CODES, ENTERED_BY_CODE
from genoarch_evidence.models import CITATION, Direction, Strength
from genoarch_interop import is_canonical_key

from .errors import HandoffRefused
from .settings import DEFAULT_SEGREGATION_POLICY, SegregationPolicy, assumed_label
from .vocab import as_of_date

STRENGTH_WORDS = tuple(member.value for member in Strength)
_REF_OK = frozenset(string.ascii_letters + string.digits + "_.-")  # the characters of a reviewer reference (S04 reads `^[A-Za-z][A-Za-z0-9_.-]{1,39}$`)


def _ref_ok(value: Any) -> bool:
    return isinstance(value, str) and 2 <= len(value) <= 40 and value[0].isalpha() and all(ch in _REF_OK for ch in value)


@dataclass(frozen=True)
class EvidenceDraft:
    """A proposal for S04. `origin` is `person` for a draft that a person will assert and `curated_draft` for a row that a person already accepted in 4g."""

    source: str
    variant: str
    code: str
    strength: str
    origin: str = "person"
    item_id: Optional[str] = None
    citation: Optional[str] = None
    as_of: Optional[str] = None
    asserted_by_ref: Optional[str] = None
    notes: tuple[str, ...] = ()

    def missing(self) -> tuple[str, ...]:
        """The facts a person still has to give before S04 can take the item."""
        return tuple(
            name for name, value in (("citation", self.citation), ("as_of", self.as_of), ("asserted_by_ref", self.asserted_by_ref)) if not value
        )

    def to_item(self) -> dict[str, Any]:
        """The raw item `screen_user_evidence` reads. Refused while a fact is missing (`EVIDENCE_DRAFT_INCOMPLETE`); points are left out (S04 derives them)."""
        if self.missing():
            raise HandoffRefused("EVIDENCE_DRAFT_INCOMPLETE", cause=",".join(self.missing()))
        item = {
            "variant": self.variant, "code": self.code, "strength": self.strength, "citation": self.citation, "as_of": self.as_of,
            "origin": self.origin, "asserted_by_ref": self.asserted_by_ref,
        }
        if self.item_id is not None:
            item["item_id"] = self.item_id
        return item


@dataclass(frozen=True)
class DraftBatch:
    """`drafts` are the proposals; `held` lists each source item that was not turned into one, as (reference, reason code); `notes` are batch-level words;
    `default_assumed` names the pick that shaped the strength or the held row (D-S16-4, label DEFAULT_ASSUMED; empty for a batch no pick shaped)."""

    drafts: tuple[EvidenceDraft, ...]
    held: tuple[tuple[str, str], ...] = ()
    notes: tuple[str, ...] = field(default_factory=tuple)
    default_assumed: tuple[str, ...] = ()


def complete_draft(
    draft: EvidenceDraft, *, asserted_by_ref: Optional[str] = None, citation: Optional[str] = None, as_of: Optional[str] = None,
) -> EvidenceDraft:
    """The draft with the facts a person gave. A value that fails S04's own shape rule is refused here (`EVIDENCE_DRAFT_INCOMPLETE`), so a bad one never reaches
    S04. Nothing is read from a clock: the date is the person's."""
    ref, cite, day = asserted_by_ref or draft.asserted_by_ref, citation or draft.citation, as_of or draft.as_of
    if not _ref_ok(ref) or not (isinstance(cite, str) and CITATION.match(cite)):
        raise HandoffRefused("EVIDENCE_DRAFT_INCOMPLETE", cause="citation or reviewer")
    return EvidenceDraft(draft.source, draft.variant, draft.code, draft.strength, draft.origin, draft.item_id, cite, as_of_date(day), ref, draft.notes)


# ---- S16 -------------------------------------------------------------------------------------------------------------------------


def draft_from_segregation(variant: str, segregation: Any, *, policy: SegregationPolicy = DEFAULT_SEGREGATION_POLICY) -> DraftBatch:
    """A PP1 or BS4 draft from the `segregation` block of S16 (IFC01-S04POINTS, -S04RULESET, -S04PP4, -S04STRENGTH; VER12-009).

    The strength label is the one `policy.strength_source` names (`strength_tavtigian` by default); the fractional `points` are not forwarded (note
    `POINTS_NOT_FORWARDED`), the ruleset name `clingen-2024` is S16's own and is not S04's (note `RULESET_NOT_FORWARDED`), and `pp4_coupled` is carried as
    a note
    only (S04 has no PP4 entry by design). A block whose status is not OK or that has no criterion gives no draft. A model outside `policy.allowed_modes` gives
    no draft and a held row (`SEGREGATION_MODE_NOT_SANCTIONED`).
    """
    if not isinstance(variant, str) or not is_canonical_key(variant):
        raise HandoffRefused("VARIANT_ID_INVALID")
    if not isinstance(segregation, Mapping) or "status" not in segregation or not isinstance(segregation.get("model"), Mapping):
        raise HandoffRefused("SEGREGATION_BLOCK_INVALID")
    if segregation["status"] != "OK" or segregation.get("criterion") is None:
        return DraftBatch((), (("S16", "SEGREGATION_NOT_OK"),))
    mode = segregation["model"].get("mode")
    if mode not in policy.allowed_modes:
        return DraftBatch((), (("S16", "SEGREGATION_MODE_NOT_SANCTIONED"),), (), (assumed_label(policy),))
    key = "strength_tavtigian" if policy.strength_source == "tavtigian" else "strength_jarvik2016_single_family"
    label = segregation.get(key)
    code = segregation["criterion"]
    if not isinstance(label, str) or label.lower() not in STRENGTH_WORDS or code not in ENTERED_BY_CODE:
        raise HandoffRefused("SEGREGATION_BLOCK_INVALID", cause="strength or criterion")
    notes = ["POINTS_NOT_FORWARDED", "RULESET_NOT_FORWARDED"]
    if segregation.get("pp4_coupled"):
        notes.append("PP4_COUPLED_NOT_FORWARDED")
    if segregation.get("human_confirmation_required"):
        notes.append("HUMAN_CONFIRMATION_REQUIRED")
    return DraftBatch((EvidenceDraft("S16", variant, code, label.lower(), notes=tuple(sorted(notes))),), (), (), (assumed_label(policy),))


# ---- 4a (mitochondrial) ----------------------------------------------------------------------------------------------------------


def drafts_from_mito(variant: str, evidence: Sequence[Mapping[str, Any]], *, entered: Optional[Mapping[str, Mapping[str, str]]] = None) -> DraftBatch:
    """Drafts from the `evidence` list of one 4a variant (VER12-012).

    Only an item with status `person_entered` and a code S04 lets a person enter becomes a draft; its `source` is the item id and `entered[source]` may give
    `citation`, `as_of` and `asserted_by_ref` that the person gave when entering it. An `automated` item is held (S04 computes those codes itself from the
    frequency flags, and refuses them as user evidence); `withheld` and `rejected` items are held with their status. The ruleset `acmg2015_combining` that
    4a names is not forwarded (S04 refuses it): the batch carries the note `MT_RULESET_NOT_FORWARDED`. Which entry path and ruleset the mitochondrial items
    should have is an open owner decision, so this function builds no path for the automated items.
    """
    if not isinstance(variant, str) or not is_canonical_key(variant):
        raise HandoffRefused("VARIANT_ID_INVALID")
    drafts: list[EvidenceDraft] = []
    held: list[tuple[str, str]] = []
    for row in evidence:
        if not isinstance(row, Mapping) or not isinstance(row.get("code"), str) or not isinstance(row.get("status"), str):
            raise HandoffRefused("EVIDENCE_ROW_INVALID")
        code, status, source = row["code"], row["status"], row.get("source")
        ref = f"{code}:{source}" if isinstance(source, str) else code
        if status == "automated" or code in AUTOMATED_CODES:
            held.append((ref, "AUTOMATED_CODE_COMPUTED_BY_S04"))
        elif status != "person_entered":
            held.append((ref, f"ITEM_{status.upper()}"[:40]))
        elif code not in ENTERED_BY_CODE or row.get("strength") not in STRENGTH_WORDS:
            held.append((ref, "CODE_OR_STRENGTH_NOT_ENTERABLE"))
        else:
            facts = (entered or {}).get(source, {}) if isinstance(source, str) else {}
            drafts.append(EvidenceDraft(
                "4a", variant, code, row["strength"], item_id=source if isinstance(source, str) else None, citation=facts.get("citation"),
                as_of=facts.get("as_of"), asserted_by_ref=facts.get("asserted_by_ref"), notes=("MT_RULESET_NOT_FORWARDED",),
            ))
    return DraftBatch(tuple(drafts), tuple(held), ("MT_RULESET_NOT_FORWARDED",))


# ---- 4g (curation) ---------------------------------------------------------------------------------------------------------------


def drafts_from_curation(
    output: Mapping[str, Any], *, citations: Optional[Mapping[str, str]] = None, asserted_by: Optional[Mapping[str, str]] = None,
) -> DraftBatch:
    """Drafts from the `to_s04` rows of a 4g output (VER12-013). Each row was accepted by a person, so its origin stays `curated_draft`.

    * `as_of`: the day of `output["replay"]["as_of"]`.
    * `citation`: the row's own text when it is already a DOI or PubMed identifier; else `citations[row citation]` when the caller maps it to one; else
      the row is
      held (`CITATION_NOT_PUBLIC_ID`): an internal reference is never turned into a public one.
    * `asserted_by_ref`: `asserted_by[item_id]` when given, else the one actor that `graph_edges` lists for the item; two or more actors, or none, hold the row
      (`ASSERTER_NOT_SINGLE`), because naming one of them would be a guess.
    * `strength`: the label of the row; a row whose points have no label (fractional) is held (`STRENGTH_NOT_A_LABEL`), never rounded.
    """
    rows, replay = output.get("to_s04"), output.get("replay")
    if not isinstance(rows, list) or not isinstance(replay, Mapping):
        raise HandoffRefused("EVIDENCE_ROW_INVALID")
    day = as_of_date(replay.get("as_of"))
    actors: dict[str, set[str]] = {}
    for edge in output.get("graph_edges") or []:
        if isinstance(edge, Mapping) and isinstance(edge.get("item_id"), str) and _ref_ok(edge.get("actor")):
            actors.setdefault(edge["item_id"], set()).add(edge["actor"])
    drafts: list[EvidenceDraft] = []
    held: list[tuple[str, str]] = []
    for row in rows:
        if not isinstance(row, Mapping) or not all(isinstance(row.get(k), str) for k in ("item_id", "variant", "code")):
            raise HandoffRefused("EVIDENCE_ROW_INVALID")
        item_id = row["item_id"]
        citation = row.get("citation") if isinstance(row.get("citation"), str) else None
        if citation is None or not CITATION.match(citation):
            citation = (citations or {}).get(citation) if citation is not None else None
        who = (asserted_by or {}).get(item_id) or (next(iter(actors[item_id])) if len(actors.get(item_id, ())) == 1 else None)
        if not is_canonical_key(row["variant"]) or row["code"] not in ENTERED_BY_CODE:
            held.append((item_id, "VARIANT_OR_CODE_NOT_ENTERABLE"))
        elif row.get("strength") not in STRENGTH_WORDS:
            held.append((item_id, "STRENGTH_NOT_A_LABEL"))
        elif citation is None or not CITATION.match(citation):
            held.append((item_id, "CITATION_NOT_PUBLIC_ID"))
        elif not _ref_ok(who):
            held.append((item_id, "ASSERTER_NOT_SINGLE"))
        else:
            sign_points = Direction(ENTERED_BY_CODE[row["code"]].direction).sign * Strength(row["strength"]).points
            notes = () if row.get("points") in (None, sign_points) else ("POINTS_NOT_FORWARDED",)
            drafts.append(EvidenceDraft("4g", row["variant"], row["code"], row["strength"], "curated_draft", item_id, citation, day, who, notes))
    return DraftBatch(tuple(drafts), tuple(held), ())


__all__ = [
    "STRENGTH_WORDS", "DraftBatch", "EvidenceDraft", "complete_draft", "draft_from_segregation", "drafts_from_curation", "drafts_from_mito",
]
