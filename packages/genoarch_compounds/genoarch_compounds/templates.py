"""Fixed-string registry with digests (SB10 backlog SB10-01; S11 section 5 messages).

Every sentence that reaches a reader comes from this registry or from a join of values into one of its templates; nothing else writes prose. Each template
has a SHA-256 digest, so a changed word is a visible change (SB10 G10: "notices are identical on every surface"; G11: lay text equals a join of fixed
fragments, checked by hash). The strings marked SPEC are copied from the spec text (S11 section 5 or the SB10 `sb10_templates.json` example); the strings
marked PROPOSED are written for this build because the spec gives the code but not the wording, and are UNVERIFIED until the wording review of SB10-D9
(counsel and a patient-advocate reader). All carry the research-use-only notice.
"""

import hashlib
import string
from typing import Dict, List

TEMPLATES: Dict[str, str] = {
    # --- notices -----------------------------------------------------------------------------------------------------------------------------------
    "notices.compound_retrieval": (  # PROPOSED (S11 section 12 asks for the banner; no exact string is given)
        "Research use only; not a treatment recommendation. These are existing published records, not suggestions. "
        "They are grouped by evidence category, never by expected benefit, and say nothing about any person."
    ),
    "notices.treatment_reports": (  # SPEC: sb10_templates.json
        "Research use only; not a treatment recommendation. These are published reports, not suggestions. "
        "They are ordered by study design and size, never by outcome, and every extracted field is unconfirmed."
    ),
    # --- S11 abstention messages ---------------------------------------------------------------------------------------------------------------------
    "messages.NO_MEASURED_ACTIVES": (  # SPEC: S11 section 5, exact message
        "No measured activity of a small molecule against {symbol} ({uniprot}) clears this platform's evidence rules in the sources searched "
        "({sources}, as of {date}), so it will not rank compounds for this target. {n} approved or clinical-stage drugs are linked to it by mechanism "
        "annotation only; they are listed unranked, without potency, and are not suggestions. The evidence that would change this is listed below. "
        "Research use only; not a treatment recommendation."
    ),
    "messages.EVIDENCE_FLOOR_NOT_MET": (  # PROPOSED
        "Measured activity was found for {symbol} ({uniprot}) in {sources} as of {date}, but none of it clears this platform's evidence floor, so it "
        "will not rank compounds for this target. {n} records are shown unranked, without a tier, and are not suggestions. "
        "Research use only; not a treatment recommendation."
    ),
    "messages.DIRECTION_ALL_OPPOSED": (  # PROPOSED
        "Every compound with measured activity against {symbol} ({uniprot}) in {sources} as of {date} acts in the direction opposite to the one this "
        "platform established for this gene, so none is listed as a match. {n} such compounds are shown as excluded, with the reason. "
        "Research use only; not a treatment recommendation."
    ),
    "messages.NOT_ASSESSED_LICENCE": (  # SPEC: sb10_templates.json (same code name)
        "Not assessed: ChEMBL-derived rows. The share-alike panel is off. This is a gap in what was checked, not a finding."
    ),
    "messages.NO_DIRECTION": (  # PROPOSED
        "Compound retrieval for {symbol} was skipped because Step 9 did not establish a direction of effect. Research use only; not a treatment recommendation."
    ),
    "messages.NO_SINGLE_PROTEIN_TARGET": (  # PROPOSED
        "No single-protein target could be matched to {symbol} ({uniprot}), so no compound retrieval was run. "
        "Research use only; not a treatment recommendation."
    ),
    # --- 11e messages (SPEC: sb10_templates.json) ----------------------------------------------------------------------------------------------------
    "messages.NO_TREATMENT_REPORTS_FOUND": (
        "No published report of a treatment attempt was found for {symbol} and {disease} in {sources} as of {date}. "
        "This does not show that none was made: failures often go unpublished. Research use only; not a treatment recommendation."
    ),
    "messages.EXTRACTION_NOT_VALIDATED": (
        "{n} reports were found for {symbol} and {disease}, but the field {field} is left blank: it has not been shown to be read reliably "
        "(lower bound {lb} on {m} labelled records; {min} needed). Research use only; not a treatment recommendation."
    ),
    "messages.AMBIGUOUS_GENE_SYMBOL": (
        "The symbol {symbol} also names other things in the literature, so no reports were listed. A disease term would resolve this. Research use only."
    ),
    "statements.FEWER_THAN_THREE": (  # SPEC: SB10 section 5
        "Fewer than three {items} were found. They are shown as records. They are not a ranking and not a treatment recommendation."
    ),
    # --- S11 resolves_with (free text in the spec, S11 section 5: fixed strings here) ---------------------------------------------------------------------
    "resolves_with.NO_MEASURED_ACTIVES.1": (
        "a potency of 1 micromolar or better for this target in a document not yet in ChEMBL, BindingDB or PubChem "
        "(one gives T2, two give T1)"
    ),
    "resolves_with.NO_MEASURED_ACTIVES.2": "a deposited screen or probe record, which enables the PubChem lane",
    "resolves_with.NO_MEASURED_ACTIVES.3": "measured actives for a close homologue plus a pocket comparison from Step 10 (retrieval only, no extrapolation)",
    "resolves_with.NO_MEASURED_ACTIVES.4": "a user assay table (class D, request-scoped)",
    "resolves_with.NO_MEASURED_ACTIVES.5": "another modality from the Step 9 table",
    "resolves_with.EVIDENCE_FLOOR_NOT_MET.1": "a second independent document that reports the same compound and target",
    "resolves_with.DIRECTION_ALL_OPPOSED.1": (
        "measured activity for a compound whose action type is compatible with, or not stated against, the established direction"
    ),
    "resolves_with.NOT_ASSESSED_LICENCE.1": "the share-alike panel switched on by the owner (decision D1)",
    "resolves_with.NO_DIRECTION.1": "an established direction of effect from Step 9",
    "resolves_with.NO_SINGLE_PROTEIN_TARGET.1": "a UniProt accession for the gene that maps to a single-protein target",
    # --- gap and coverage words ----------------------------------------------------------------------------------------------------------------------
    "gap_row": "Not assessed: {source}. {reason}. This is a gap in what was checked, not a finding.",
}


def digest(text: str) -> str:
    """SHA-256 of one template, UTF-8."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def template_digests() -> Dict[str, str]:
    """The digest of every registered template, by key, in key order."""
    return {key: digest(TEMPLATES[key]) for key in sorted(TEMPLATES)}


def registry_digest() -> str:
    """One digest over the whole registry (sorted keys), for the golden file and the tests."""
    joined = "\n".join(f"{key}\t{TEMPLATES[key]}" for key in sorted(TEMPLATES))
    return digest(joined)


def placeholders_in(table: Dict[str, str], key: str, /) -> List[str]:
    """The placeholder names of the template `key` of `table`, in order of first appearance (a registry that keeps its own table passes it in)."""
    names: List[str] = []
    for _text, field, _spec, _conv in string.Formatter().parse(table[key]):
        if field and field not in names:
            names.append(field)
    return names


def render_from(table: Dict[str, str], key: str, /, **values: object) -> str:
    """Fill the template `key` of `table`. Every placeholder must be given and no extra value may be passed, so a typo cannot pass silently."""
    if key not in table:
        raise KeyError(f"unregistered template {key}")
    wanted = placeholders_in(table, key)
    if sorted(values) != sorted(wanted):
        raise ValueError(f"template {key} needs exactly {wanted}")
    return table[key].format(**values)


def placeholders(key: str) -> List[str]:
    """The placeholder names of a template, in order of first appearance."""
    return placeholders_in(TEMPLATES, key)


def render(key: str, **values: object) -> str:
    """Fill a registered template. Every placeholder must be given and no extra value may be passed, so a typo cannot pass silently."""
    return render_from(TEMPLATES, key, **values)
