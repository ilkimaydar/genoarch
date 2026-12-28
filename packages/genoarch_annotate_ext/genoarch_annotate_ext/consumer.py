"""SB2-17: consumer edits (SB2-C1 to SB2-C12) and message rows and cards for the 29 new codes (SB2-C13), as data. Proposed, never applied (OWNER flag).

The 29 codes are the 26 of the R12 registry (16 statuses and 10 warnings, SB2-01) plus the three PANEL codes of SB2 section 5. Rows follow the columns of
the message register
(`id`, `source spec and section`, `code`, `exact text`, `trigger`, `step or layer`, `audience`, `plain-language note`); cards follow SL11 section 2
(`key{stage, code}`, `a10_reason`, `verbatim_parts[]`, `plain{headline, what_happened, not_meaning, what_would_change_it, read_more}`).

Honesty about the text:

* Exact text exists in SB2 only for four HGVS codes and three PANEL codes (SB2 section 5). For the other 22 the row says `[NO EXACT TEXT IN SPEC]`, the
register's own marker.
  The two service codes that the lanes can emit have wording written in `lanes.SERVICE_MESSAGES`; it is this package's own (UNVERIFIED) and is not the
  register's exact text.
* Triggers come from SB2 sections 4, 5, 7 and from the reference script in SB2_examples for the codes the spec names without describing; where only the
script says what a code
  means, the trigger says so.
* The register ids are proposals that continue the register's 174 rows (SB2-C13); the tracker agent or the owner assigns the real ones.
* `a10_reason` is a proposal drawn from the closed vocabulary of `genoarch_schema.AbstentionReason` plus `licence_forbids` (interop theme TH13, option a).
A per-item code is not an
  abstention (SB2 section 5), so it has none. `what_would_change_it` takes the stage's own `resolves_with` action where SB2 gives one; otherwise it is a
  proposal marked UNVERIFIED.
* A card never says ruled out, healthy or negative result, and every card has a does-not-mean line (SL11 section 4.3 and its rules).
"""

from __future__ import annotations

from typing import Any, Dict, List, Mapping, Optional, Tuple

from genoarch_annotate.codes import HGVS_CODES, HGVS_STATUS_OF, HGVS_WARNING_CODES, RUO_NOTICE, SB2_MESSAGES, SB2_RESOLVES

from .decisions import ConsumerEditPolicy, stamps
from .lanes import SERVICE_MESSAGES

PANEL_CODES: Tuple[str, ...] = ("PANEL_NOT_CHOSEN", "PANEL_TERMS_REFUSED", "PANEL_ASOF_REFUSED")
ALL_CODES: Tuple[str, ...] = tuple(sorted(HGVS_CODES)) + PANEL_CODES
FIRST_PROPOSED_ID = 175  # the register holds 174 rows (SB2-C13)
NO_EXACT_TEXT = "[NO EXACT TEXT IN SPEC]"
FORBIDDEN_IN_CARDS = ("ruled" + " out", "heal" + "thy", "negative" + " result")  # SL11 section 4 rules

# code -> (section, trigger, headline, not_meaning, a10_reason or None, proposed next action or None when SB2 gives resolves_with)
_ROWS: Dict[str, Tuple[str, str, str, str, Optional[str], Optional[str]]] = {
    "HGVS_SYNTAX": ("SB2 section 4 (3b step 2)", "the string does not parse in the subset grammar", "The description could not be read", "It does not say "
    "the variant is wrong, only that this text is not in a form the checker "
    "reads.", None, "write the description in the subset grammar, or give a genomic form"),
    "HGVS_REF_MISMATCH": ("SB2 section 7", "the reference base or bases in the description differ from the pinned sequence; the text is never "
    "repaired", "The reference base does not match", "It does not say the variant does not exist; the description and the pinned genome "
    "disagree.", None, "check the build and the transcript version, then give the corrected description"),
    "HGVS_POSITION_OUT_OF_RANGE": ("SB2 section 7", "a position lies outside the transcript, or is position "
    "0", "A position is outside the transcript", "It does not say the variant is absent; the position cannot be placed on this "
    "transcript.", None, "check the position against the transcript version"),
    "HGVS_REF_EQ_ALT": ("SB2_examples reference script", "a substitution names the same base before and "
    "after", "No change is described", "It does not say anything about the person's genome.", None, "check the description"),
    "HGVS_RANGE_ORDER": ("SB2_examples reference script", "the start of a range is after its end", "A range is written backwards", "It does not say the "
    "variant is wrong, only that the range cannot be read.", None, "write the range from the lower to the higher position"),
    "HGVS_INS_FLANKS": ("SB2_examples reference script", "an insertion does not name two neighbouring "
    "positions", "An insertion is not placed between two neighbours", "It does not say the insertion is absent.", None, "name the two positions on either "
    "side of the insertion"),
    "HGVS_OFFSET_NOT_AT_EXON_EDGE": ("SB2 section 7", "an intronic offset is given on a base that is not next to an exon "
    "edge", "An intron offset is not next to an exon edge", "It does not say the variant is outside the "
    "gene.", None, "check the offset against the exon table"),
    "HGVS_OFFSET_INSIDE_EXON": ("SB2_examples reference script", "an intronic offset lands inside an "
    "exon", "An intron offset lands inside an exon", "It does not say the variant is absent.", None, "check the offset against the exon table"),
    "HGVS_SYSTEM_MISMATCH": ("SB2_examples reference script", "the coordinate system letter does not fit the sequence "
    "accession", "The coordinate type does not fit the sequence", "It does not say the variant is wrong, only that the letter "
    "and the accession disagree.", None, "check the letter before the dot against the accession"),
    "HGVS_SERVICE_DISAGREES": ("SB2 section 7", "a service answer failed the re-check against the pinned genome and was "
    "dropped", "The service answer did not match the reference genome", "It does not say the variant is absent; the answer was not "
    "trusted.", "evidence_conflict", None),
    "HGVS_UNVERSIONED": ("SB2 section 5", "the accession has no version", "No transcript version was given", "It does not say the variant is wrong; no "
    "version was assumed.", "ambiguous_mapping", None),
    "HGVS_NOT_PINNED": ("SB2 section 5", "the transcript or its version is outside the pinned set and the service is "
    "off", "The transcript is outside the offline reference set", "It does not say the variant is wrong; it was not checked.", "input_out_of_domain", None),
    "HGVS_NO_COORDS_FOR_BUILD": ("SB2 section 5", "the case build is not the pinned build", "No coordinates exist offline for this build", "It does not "
    "say the variant is absent; it was not placed on a genome.", "input_out_of_domain", None),
    "HGVS_OUT_OF_DOMAIN": ("SB2 sections 4 and 7", "a repeat, inversion, conversion, structural variant, unplaced contig or unsplit "
    "multiallelic", "This kind of change is not handled here", "It does not say the variant is unimportant; it is listed as out of "
    "domain.", "input_out_of_domain", "use a tool that handles this kind of change"),
    "HGVS_PROTEIN_ONLY": ("SB2 section 5", "the string is a protein change, which does not name one DNA "
    "change", "A protein change does not name one DNA change", "It does not say which DNA change was meant; none was used.", "ambiguous_mapping", None),
    "HGVS_IDENTITY": ("SB2_examples reference script", "the description names no change from the "
    "reference", "No change from the reference is described", "It does not say anything about the person's genome.", None, "check the description"),
    "HGVS_NOT_3PRIME": ("SB2 section 2 (worked example)", "a deletion, duplication or insertion was not written at the 3-prime position on the transcript "
    "strand and was rewritten", "The description was moved to its 3-prime position", "It does not change which allele is meant.", None, None),
    "HGVS_INS_IS_DUP": ("SB2_examples reference script", "an insertion is a duplication and was written as "
    "one", "An insertion was rewritten as a duplication", "It does not change which allele is meant.", None, None),
    "HGVS_FORM_CHANGED": ("SB2_examples reference script", "the description was rewritten into an equivalent "
    "form", "The description was rewritten in an equivalent form", "It does not change which allele is meant.", None, None),
    "HGVS_DELINS_SIMPLIFIED": ("SB2_examples reference script", "a delins reduces to a simpler change and was written that "
    "way", "A deletion-insertion was simplified", "It does not change which allele is meant.", None, None),
    "HGVS_VCF_NOT_NORMALIZED": ("SB2_examples reference script", "a chrom-pos-ref-alt string was not left-normalized and was rewritten to the "
    "key", "The coordinates were left-normalized", "It does not change which allele is meant.", None, None),
    "HGVS_SHIFT_AT_EXON_EDGE": ("SB2 section 4 (3b step 5)", "the shift of an indel crossed an exon edge: the allele is the same, the coding-position text "
    "depends on convention", "The shift crossed an exon edge", "It does not change which allele is meant.", None, None),
    "HGVS_GENE_ONLY_MANE_SELECT": ("SB2 section 2 and SB2-D4", "a bare gene symbol took the MANE Select transcript", "A gene symbol was read as its MANE "
    "Select transcript", "It does not say this is the "
    "transcript the report meant.", None, None),
    "HGVS_VIA_SERVICE": ("SB2 section 4 (3b step 7)", "the answer came through the service lane and passed the genome "
    "re-check", "A validation service answered", "It does not show that the service understood the string, only that "
    "its answer "
    "fits the "
    "pinned genome.", None, None),
    "HGVS_SERVICE_REFUSED": ("SB2 section 7", "the string was not sent because the egress gate did not allow "
    "it", "The validation service was not used", "It does not say the variant is wrong; nothing was sent off the device.", None, "ask the case owner to "
    "allow the service for this case, or give a genomic form"),
    "HGVS_SERVICE_NO_ANSWER": ("SB2 section 7", "the service was down, rate-limited or silent", "The validation service gave no answer", "It does not say "
    "the variant is wrong; the item stays unresolved.", "no_evidence_found", None),
    "PANEL_NOT_CHOSEN": ("SB2 section 5", "no panel was chosen, or a restriction was not confirmed", "No gene panel was chosen", "It does not say the "
    "shortlist has no panel genes; no tiers were made.", "no_evidence_found", None),
    "PANEL_TERMS_REFUSED": ("SB2 section 5", "the panel is class U or D without a recorded terms decision, or open_only was set with a restricted "
    "class", "A panel was not used because of its terms", "It does not say the panel is wrong; its terms are not recorded as allowing this "
    "use.", None, None),
    "PANEL_ASOF_REFUSED": ("SB2 section 5", "the panel's history cannot support the as-of "
    "date", "A panel cannot be shown as of this date", "It does not say the panel was empty on that date.", "input_out_of_domain", None),
}


def _reason_status(code: str, reason: Optional[str]) -> str:
    if reason:
        return "proposed, not confirmed (TH13 option a)"
    if code == "PANEL_TERMS_REFUSED":
        return (
            "none proposed: A10 section 2.3 lists licence_forbids but SF6 section 4.1 (2) moves it to the denial codes, "
            "and the schema package has no such reason (spec conflict)"
        )
    return "none: per-item code, not an abstention (SB2 section 5)"


def _exact_text(code: str) -> str:
    return SB2_MESSAGES.get(code, NO_EXACT_TEXT)


def _next_action(code: str) -> Tuple[Optional[str], str]:
    if code in SB2_RESOLVES:
        return SB2_RESOLVES[code]["action"], "spec"
    proposed = _ROWS[code][5]
    return proposed, "proposed (UNVERIFIED)" if proposed else "none"


def _stage(code: str) -> str:
    return "3c" if code.startswith("PANEL_") else "3b"


def si1_rows(first_row_number: int = FIRST_PROPOSED_ID) -> List[Dict[str, str]]:
    """One message-register row per code, with proposed ids continuing the register (from `first_row_number`)."""
    rows = []
    for offset, code in enumerate(ALL_CODES):
        section, trigger, headline, _, reason, _ = _ROWS[code]
        text = _exact_text(code)
        kind = "run-level abstention" if code in SB2_MESSAGES else ("per-item status code" if code in HGVS_STATUS_OF else "per-item warning code")
        note = "[GAP] %s; the code name is SB2's. " % ("no exact text in the spec" if text == NO_EXACT_TEXT else "exact text copied from SB2 section 5")
        if code in SERVICE_MESSAGES:
            note += "The lane writes its own wording (UNVERIFIED), see lanes.SERVICE_MESSAGES. "
        rows.append(
            {
                "id": "SI1-M%03d" % (first_row_number + offset),
                "source spec and section": section,
                "code": "%s %s" % (_stage(code), code),
                "exact text": text,
                "trigger": trigger,
                "step or layer": "SB2 (Step %s)" % _stage(code),
                "audience": "researcher",
                "plain-language note": note + "Kind: %s. Proposed row, not yet in the register." % kind,
            }
        )
    return rows


def sl11_cards() -> List[Dict[str, Any]]:
    """One card per code in the shape of SL11 section 2 (`AbstentionCard`)."""
    cards = []
    for code in ALL_CODES:
        section, trigger, headline, not_meaning, reason, _ = _ROWS[code]
        action, source = _next_action(code)
        text = _exact_text(code)
        cards.append(
            {
                "key": {"stage": _stage(code), "code": code},
                "a10_reason": reason,
                "a10_reason_status": _reason_status(code, reason),
                "verbatim_parts": [] if text == NO_EXACT_TEXT else [text],
                "plain": {
                    "headline": headline,
                    "what_happened": "The checker found that %s." % trigger,
                    "not_meaning": not_meaning,
                    "what_would_change_it": action,
                    "what_would_change_it_source": source,
                    "read_more": section,
                },
            }
        )
    return cards


# SB2 section 'Conflicts with neighbouring specifications', rows C1 to C12: (id, where, what disagrees, proposed resolution)
_EDITS: Tuple[Tuple[str, str, str, str], ...] = (
    ("SB2-C1", "S17 task 8, D-S17-8, section 2", "S17 builds its own HGVS validation service (16 h) and leaves hgvs_checks[] untyped", "the service part "
        "moves to SB2-08; checks[] is the shape; S17's HGVS refusal reads status"),
    ("SB2-C2", "SF4 D-SF4-2, task 4", "offline-only default; policy and parser pick (16 h)", "keep the default; SB2-02 builds after task 4; the service "
        "lane is opt-in (SB2-D1)"),
    ("SB2-C3", "SF5 D-SF5-6, T-11", "no registry lookups for patient variants; T-11 owns allele "
        "identity", "3b registers through T-11 and reads only for public alleles"),
    ("SB2-C4", "S04 sections 3 and 9; SF3 section 4.6", "S04 posts about 20 variants to the registry and VEP; E2 allows strings only and hosted C2 and C3 "
        "stop at E1", "S04 calls through 3b's lane; the origin tag decides"),
    ("SB2-C5", "SL08 sections 2 and 4.5, D-SL08-7, task 13", "entries hold hgnc_symbol only; source has licence_status but no history, version or "
        "terms-recorded field; imports are files only", "add the fields (SB2-11), keep the private-until-terms rule, adapters live in 3c"),
    ("SB2-C6", "SB3 4c, SB3-09; SB3 conflict 10", "4c is gene to pairs with no disease-to-genes view; 3c should call "
        "4c", "SB2-12 adds the view on the same pinned file; no second GenCC reader"),
    ("SB2-C7", "SB1-C13, SB1-11", "one pinned MANE asset is planned already, GRCh38 only", "3b reuses that pin and adds sequence"),
    ("SB2-C8", "A10 section 2.1 HgvsG", "the pattern takes chr:g. substitutions; SF4's profile of store 0.1.27 shows 0 of 10,810 hgvs.g strings "
        "accepted", "handle it as a format filter or widen it; 3b validates"),
    ("SB2-C9", "S19 section 7", "hgvs_c is a format filter; S04 and F4 normalize", "3b is the normalizer"),
    ("SB2-C10", "S05 sections 2 and 4 (M1)", "the GenCC tier is a feature; VariantId rejects MT", "the tier is display only (SB2-D8); accept "
        "MT-pos-ref-alt"),
    ("SB2-C11", "S03 S3-03", "HGVS mapping sits in a 6 h identifier mapper", "S3-03 keeps VCF, SPDI, gnomAD id and calls 3b for HGVS"),
    ("SB2-C12", "SF5 history table; H01 L02A-13", "SF5 marks PanelApp history none; H01 reads versioned retrieval in source code and saw one version in a "
        "stored copy", "keep none until content for two versions is seen"),
)


def consumer_edits() -> List[Dict[str, str]]:
    """The twelve proposed edits to neighbouring specifications, as rows. None is applied: a person approves each edit."""
    return [
        {"id": i, "consumer": where, "what_disagrees": what, "proposed_resolution": fix, "status": "proposed, not applied", "approval": "owner or "
            "integration agent"}
        for i, where, what, fix in _EDITS
    ]


def bundle(policy: Optional[ConsumerEditPolicy] = None) -> Dict[str, Any]:
    """Rows, cards and edits with the stamp of the decision (no id in the spec for SB2-17)."""
    policy = policy or ConsumerEditPolicy()
    return {
        "synthetic_notice": "SYNTHETIC, not a real person",
        "notice": RUO_NOTICE,
        "codes": len(ALL_CODES),
        "si1_rows": si1_rows(policy.first_row_number),
        "sl11_cards": sl11_cards(),
        "consumer_edits": consumer_edits(),
        "default_assumed": stamps(policy),
    }


def to_tsv(rows: List[Mapping[str, str]], columns: Tuple[str, ...]) -> str:
    """Tab-separated text with a header line; tabs and line breaks inside a cell become spaces. Byte-stable."""
    def cell(value: Any) -> str:
        return " ".join(str(value).replace("\t", " ").split())

    return "\n".join(["\t".join(columns)] + ["\t".join(cell(row[c]) for c in columns) for row in rows]) + "\n"


SI1_COLUMNS = ("id", "source spec and section", "code", "exact text", "trigger", "step or layer", "audience", "plain-language note")
__all__ = ["ALL_CODES", "PANEL_CODES", "bundle", "consumer_edits", "si1_rows", "sl11_cards", "to_tsv", "HGVS_WARNING_CODES", "SI1_COLUMNS"]
