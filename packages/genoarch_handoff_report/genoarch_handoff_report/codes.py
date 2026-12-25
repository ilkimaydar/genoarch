"""Refusal codes of the hand-off adapters (research use only).

Every adapter that cannot convert a value raises `HandoffRefusal` with one of the codes below. The message is fixed text: it never holds the input, so a refused
value cannot travel into a log or a report. `rows` names the IFC02 contract-table rows that raise the point (the table is in the planning folder, not here).
An adapter never repairs a refusal by guessing: no key is invented for a variant, no id for a disease, no hash for a sign-off.
"""

from __future__ import annotations

from typing import Optional

REFUSALS: dict[str, tuple[str, tuple[str, ...]]] = {
    "HR-KEY-TEXT": (
        "the text is not an A10 genomic substitution of the form contig:g.position, reference bases, a greater-than sign and alternate bases",
        ("IF02-002", "IF02-009"),
    ),
    "HR-KEY-REFUSED": ("the variant has no canonical key here; the code of the interop normaliser is in detail_code", ("IF02-002", "IF02-009", "IF02-010")),
    "HR-NO-HGVSG-FORM": (
        "this key has no single-base A10 substitution text (an indel, a multi-base change or the mitochondrion); it stays a key and is held back",
        ("IF02-009",),
    ),
    "HR-ID-FORM": ("an identifier does not have the shape of its class", ("IF02-010", "IF02-092", "IF02-129")),
    "HR-HASH-FORM": ("the value is not a 64-character lower-case hexadecimal digest", ("IF02-061",)),
    "HR-HASH-INPUT": ("the object cannot be written in the canonical form that every hash uses", ("IF02-098", "IF02-102")),
    "HR-PROV-REF": (
        "the value is not a provenance reference (an integer or prov_event: followed by an integer)",
        ("IF02-011", "IF02-012", "IF02-037", "IF02-045"),
    ),
    "HR-AUDIT-FIELD": ("an audit line takes only action, case_ref, at, code and row_id", ("IF02-101", "IF02-110", "IF02-126")),
    "HR-AUDIT-ACTION": ("the audit action is not in the list the specifications name (the audit-action registry SF2 is not built)", ("IF02-101", "IF02-126")),
    "HR-AUDIT-VALUE": ("an audit value is not a plain token (ids, hashes and codes only)", ("IF02-101", "IF02-110", "IF02-126")),
    "HR-CASCADE-TYPE": ("the S05 gate has no boolean answered field", ("IF02-013",)),
    "HR-CASCADE-DISAGREE": ("S05 and S08 disagree about the cascade status; the report is not assembled and nothing is repaired", ("IF02-056", "IF02-057")),
    "HR-STATUS-WORD": ("the status word is not in the table (fail closed)", ("IF02-033",)),
    "HR-S06-NO-VERDICTS": ("S06 gave no verdicts, so there is no stage word to derive", ("IF02-040",)),
    "HR-SKIP-WORD": ("the skip word is not in the table", ("IF02-100",)),
    "HR-REPLAY-WORD": ("the replay outcome has no genoarch_dag verdict word; report it as a new run, not a replay", ("IF02-106",)),
    "HR-VERDICT-WORD": ("the S17 verdict word has no dossier status in the table", ("IF02-067", "IF02-068", "IF02-069")),
    "HR-REASON-UNMAPPED": (
        "the stage reason or code has no A10 reason in the table; the interop code is in detail_code",
        ("IF02-028", "IF02-041", "IF02-048", "IF02-058", "IF02-083", "IF02-131"),
    ),
    "HR-DETAIL-LONG": ("the detail text is longer than 300 characters; shorten the template, do not cut it", ("IF02-043",)),
    "HR-RESOLVE-TOKEN": ("the resolving step has no registered action token; register one and keep the sentence in detail", ("IF02-042", "IF02-084")),
    "HR-PIN-QUALITY": (
        "the pin date quality has no PinRef word (release or observed)",
        ("IF02-023", "IF02-050", "IF02-062", "IF02-072", "IF02-073", "IF02-105"),
    ),
    "HR-PIN-FORM": (
        "the pin does not fit the PinRef model or the report pin (an id, a resource, a version label and a release date are needed)",
        ("IF02-050", "IF02-062"),
    ),
    "HR-PIN-REGISTER": ("the resource register has no row for this pin, so its licence class and retrieval date are unknown", ("IF02-050", "IF02-062")),
    "HR-MECH-WORD": ("the mechanism word is not one of the six S07 words", ("IF02-001",)),
    "HR-S07-VARIANT": ("the S07 candidate model cannot hold this variant form (for example the mitochondrial key)", ("IF02-002",)),
    "HR-NOTA-MASS": ("the none-of-the-above mass is not a number from 0 to 1", ("IF02-006",)),
    "HR-ASOF-CONFLICT": ("as_of and knowledge_asof are both given and differ", ("IF02-003",)),
    "HR-LICENCE-LETTER": ("the licence class is not one of A, B, C, D or U", ("IF02-044", "IF02-066")),
    "HR-RANK-LINK": ("the S07 candidate has no one-to-one S05 hypothesis, so it carries no rank; S17 refuses without the link", ("IF02-049",)),
    "HR-NEXT-KIND": ("the next-evidence kind is not in the registered union; adding one is an owner decision", ("IF02-022", "IF02-053", "IF02-111")),
    "HR-NEXT-SOURCE": ("the next-evidence source is not one of the registered origins", ("IF02-022", "IF02-053")),
    "HR-NEXT-S05-MODEL": (
        "the genoarch_reconcile NextEvidence model does not accept this source or kind until it is widened (PATCH_NOTES)",
        ("IF02-022", "IF02-053", "IF02-111"),
    ),
    "HR-S08-NO-S06": ("S08 needs an S06 verdict for each candidate gene and S06 gave none for this gene", ("IF02-016",)),
    "HR-DISEASE-NONE": ("the hypothesis has no disease id and the consumer needs a string; no id is invented", ("IF02-031",)),
    "HR-MEASURED": ("a number needs a known label and at least one provenance id", ("IF02-029", "IF02-032")),
    "HR-SIGNOFF-HASH": ("S17 needs the evidence and wording hashes apart; the bound hash of the review cannot be split", ("IF02-117",)),
    "HR-SIGNOFF-DECISION": ("the review decision word has no S17 decision word", ("IF02-117", "IF02-118")),
    "HR-SIGNOFF-HUMAN": ("a sign-off is stored only from an interactive human session; nothing is defaulted", ("IF02-118", "IF02-123")),
    "HR-SIGNOFF-REASON": ("the review decision has no reason code that the S17 coded list holds; no reason is invented", ("IF02-117", "IF02-118")),
    "HR-SIGNOFF-SUBJECT": ("the review subject has no variant key, so there is no S17 sign-off subject", ("IF02-117", "IF02-119")),
    "HR-GATE-FORM": ("the S05 gate lacks a number that the report needs (a threshold)", ("IF02-013",)),
    "HR-GATE-CONTRADICTS": (
        "the S05 gate says answered but its confidence is below its threshold; the report is not assembled from a contradictory gate",
        ("IF02-013",),
    ),
    "HR-GATE-FLAG": ("the flag is not in the registry of known flags; the gate fails closed", ("IF02-124", "IF02-125")),
    "HR-GATE-DEST": ("the export destination has no sharing level in the table", ("IF02-125",)),
    "HR-RUN-SPLIT": (
        "the board run request cannot be split: a provider name is missing for a bring-your-own-key resource",
        ("IF02-082", "IF02-085", "IF02-097", "IF02-104"),
    ),
    "HR-STAGE-TOKEN": ("the stage label has no registered token, or the token is not a Token", ("IF02-091",)),
    "HR-DEMO-CASE": ("the demo case cannot be converted to a CaseSpec view", ("IF02-079", "IF02-080", "IF02-081", "IF02-127", "IF02-128")),
    "HR-PENDING": (
        "an owner decision or a specification amendment is still open for this item",
        ("IF02-007", "IF02-016", "IF02-019", "IF02-020", "IF02-021", "IF02-031"),
    ),
    "HR-LIST-GAP": ("a list in one specification has a member the other does not accept", ("IF02-074",)),
}


class HandoffRefusal(ValueError):
    """An adapter's refusal: a code, its fixed message, the IFC02 rows behind it and, where an interop code explains it, `detail_code`. Never holds the
    input."""

    def __init__(self, code: str, detail_code: Optional[str] = None) -> None:
        message, rows = REFUSALS[code]
        self.code = code
        self.rows = rows
        self.detail_code = detail_code
        self.message = message
        suffix = f" [{detail_code}]" if detail_code else ""
        super().__init__(f"{code}: {message}{suffix}")


__all__ = ["REFUSALS", "HandoffRefusal"]
