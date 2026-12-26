"""The gate, its messages and the next evidence (backlog task 10), research use only.

Two messages are exact in the spec (section 5) and are filled here placeholder by placeholder: the structure-stop message and the site-stop message.
The other stops have no spec text; their wording below is the package's own (UNVERIFIED) and ends with the same notice. A stop never claims that a
region has no binding site, and the sites list of a stopped run is empty at the structure stage ("not resolved") or holds candidates for display
only at the site stage.

Which kinds of next evidence go with which stop is a package pick: the spec lists the kinds (section 5, "Next evidence") but not the mapping.
The three kinds of the spec's worked example for a low-confidence model are kept in the same order and wording.
"""

from collections.abc import Sequence

from .config import NOTICE
from .contract import Gate, NextEvidence, ResidueQuery

# Section 5 table: detail_code -> the A10 reason. `input_out_of_domain` is a reason with no detail code (the contract's detail_code list lacks it).
STOP_REASON = {
    "no_structure": "no_evidence_found",
    "coverage_gap_unpredictable": "sequence_too_long",
    "variant_residue_mismatch": "ambiguous_mapping",
    "low_structural_confidence": "below_threshold",
    "disordered_region": "below_threshold",
    "no_site_above_threshold": "no_evidence_found",
    "use_restricted_input": "licence_forbids",
}
STOP_STAGE = {code: "structure" for code in STOP_REASON}
STOP_STAGE["no_site_above_threshold"] = "site"
OUT_OF_DOMAIN = "input_out_of_domain"

THREE_LETTER = {
    "A": "Ala",
    "C": "Cys",
    "D": "Asp",
    "E": "Glu",
    "F": "Phe",
    "G": "Gly",
    "H": "His",
    "I": "Ile",
    "K": "Lys",
    "L": "Leu",
    "M": "Met",
    "N": "Asn",
    "P": "Pro",
    "Q": "Gln",
    "R": "Arg",
    "S": "Ser",
    "T": "Thr",
    "V": "Val",
    "W": "Trp",
    "Y": "Tyr",
}

NEXT_BY_CODE: dict[str, tuple[str, ...]] = {
    "low_structural_confidence": ("experimental_structure", "ensemble_or_md", "functional_site_evidence"),
    "disordered_region": ("experimental_structure", "ensemble_or_md", "functional_site_evidence"),
    "no_structure": ("experimental_structure", "reanalysis_later"),
    "coverage_gap_unpredictable": ("experimental_structure", "functional_site_evidence"),
    "variant_residue_mismatch": ("numbering_check",),
    "no_site_above_threshold": ("homolog_with_ligand", "ensemble_or_md", "functional_site_evidence", "reanalysis_later"),
    "use_restricted_input": (),
    OUT_OF_DOMAIN: (),
}


# Resolution text for the two stops that no next-evidence kind of the contract can express (package wording, UNVERIFIED).
FIXED_EVIDENCE = {
    OUT_OF_DOMAIN: "a human UniProt accession of at least 16 residues, or the owner's decision to admit other targets (open decision D9, spec section 12)",
    "use_restricted_input": "a structure whose terms allow the requested step, or a review of the upload's terms by the owner",
}


def variant_label(query: Sequence[ResidueQuery]) -> str:
    """`p.Gly88Asp` for a change, `Gly88` for a position without an alternative; several residues are joined with a comma."""
    parts = []
    for q in query:
        ref = THREE_LETTER[q.ref_aa]
        parts.append(f"p.{ref}{q.position}{THREE_LETTER[q.alt_aa]}" if q.alt_aa else f"{ref}{q.position}")
    return ", ".join(parts)


def positions_label(query: Sequence[ResidueQuery]) -> str:
    """`residue 88` or `residues 88, 212`; `the target` when there is no residue of interest."""
    positions = sorted({q.position for q in query})
    if not positions:
        return "the target"
    return f"residue {positions[0]}" if len(positions) == 1 else "residues " + ", ".join(str(p) for p in positions)


def structure_label(source: str, entry_id: str) -> str:
    """A reader's name for the structure: `AlphaFold DB AF-P0SYN2-F1, version 6`, `PDB entry 0SYN chain A` or the upload."""
    if source == "afdb" and "@v" in entry_id:
        name, _, version = entry_id.partition("@v")
        return f"AlphaFold DB {name}, version {version}"
    if source == "pdb" and ":" in entry_id:
        code, _, chain = entry_id.partition(":")
        return f"PDB entry {code} chain {chain}"
    if source == "user_upload":
        return "your uploaded structure"
    return entry_id


def _fragment(kind: str, accession: str, positions_text: str, lo: int | None, hi: int | None) -> tuple[str, str]:
    """(sentence fragment for the message, detail for the NextEvidence row) of one kind."""
    span = f"residues {lo} to {hi}" if lo is not None and hi is not None else positions_text
    dash = f"residues {lo}-{hi}" if lo is not None and hi is not None else positions_text
    table = {
        "experimental_structure": (f"an experimental structure that covers {span}", f"structure covering {dash} of {accession} (any method)"),
        "ensemble_or_md": ("an ensemble or molecular-dynamics study of this region", "conformational ensemble of the region, if the segment is flexible"),
        "functional_site_evidence": ("functional evidence on the site itself", f"mutagenesis or binding data placing {positions_text} in a functional site"),
        "homolog_with_ligand": (
            "a ligand-bound structure of a close homologue",
            f"a ligand-bound homologue structure covering the region around {positions_text}",
        ),
        "numbering_check": (
            "a check of the residue numbering against the UniProt reference sequence",
            f"confirm the position and the amino acid at {positions_text} against {accession}",
        ),
        "reanalysis_later": ("reanalysis after later PDB releases", f"rerun after a later structure release covering {positions_text}"),
    }
    return table[kind]


def next_evidence(code: str, accession: str, query: Sequence[ResidueQuery], window: tuple[int | None, int | None]) -> tuple[list[NextEvidence], str]:
    """The NextEvidence rows for a stop and the sentence that lists them in the message (kinds joined by semicolons)."""
    positions_text = positions_label(query)
    rows, parts = [], []
    for kind in NEXT_BY_CODE[code]:
        fragment, detail = _fragment(kind, accession, positions_text, window[0], window[1])
        rows.append(NextEvidence(kind=kind, detail=detail))
        parts.append(fragment)
    return rows, "; ".join(parts)


def _num(value: float | None) -> str:
    return "not available" if value is None else f"{value:.2f}"


def calibration_word(calibration_id: str | None) -> str:
    """SCOPE03-003: "calibrated" is printed only when the input names a calibration id; with none the word is "uncalibrated".

    This is the viewer's rule (web/js/structview.js, calibrationWord). No calibration on real data was done (README, "What it does not do"),
    so a calibrator that is named is the only ground for the word.
    """
    return "calibrated" if isinstance(calibration_id, str) and calibration_id.strip() != "" else "uncalibrated"


def structure_stop_message(
    subject: str,
    structure: str,
    positions: str,
    p: float | None,
    p_lower: float | None,
    alpha: float,
    evidence: str,
    floor: float | None = None,
    calibration_id: str | None = None,
) -> str:
    """The exact structure-stop message of spec section 5; a missing `p` or `p_lower` is written `not available`.

    `floor` is the window-mean pLDDT floor and is given only for a stop that the floor alone causes, because the conservative bound already meets the
    error budget (VER16-24: at alpha 0.99 the budget needs 0.01, so the sentence "your error budget needs at least 0.01" does not explain the stop).
    That one sentence is then replaced by wording of the package's own (UNVERIFIED: the spec gives no text for it); every other stop keeps the spec text.
    `calibration_id` is the calibrator that produced `p`; the spec word "calibrated" is printed only when one is named (SCOPE03-003), otherwise "uncalibrated".
    """
    if floor is None:
        budget = f"and your error budget needs at least {1 - alpha:.2f}"
    else:
        budget = (
            f"which meets your error budget (at least {1 - alpha:.2f}), "
            f"but the window-mean pLDDT is under the floor of {floor:g} that this step applies at any error budget"
        )
    return (
        f"Structure-based analysis stopped for {subject}. The best available model ({structure}) is not reliable enough at {positions} to support a pocket "
        f"or contact call: the {calibration_word(calibration_id)} chance that the local backbone is correct is {_num(p)} "
        f"(conservative bound {_num(p_lower)}), {budget}. "
        f"No binding-site ranking, docking or screening step was run. This does not mean the region has no binding site. "
        f"What would resolve it: {evidence}. {NOTICE}"
    )


def site_stop_message(alpha: float, evidence: str, calibration_id: str | None = None) -> str:
    """The exact site-stop message of spec section 5; "calibrated" is printed only when a site calibration id is named (SCOPE03-003).

    SCOPE03-013: the figure of about 60% is a number from a third-party benchmark (LIGYSIS) and this package holds no source id for it, so the message
    marks it UNVERIFIED. The S10 criteria register (genoarch_qa, criterion S10-SITE) gives a DOI for the benchmark; it was not re-checked here.
    The sentence that a missing pocket is not evidence that none exists stays.
    """
    return (
        f"No binding site reached the {calibration_word(calibration_id)} threshold for your error budget ({1 - alpha:.2f}). "
        "Detected pockets are shown as candidates only and are not passed on. A missing pocket is not evidence that none exists: "
        "the best detector setting in the LIGYSIS benchmark found about 60% of known sites within its top N+2 guesses "
        "(a third-party figure, UNVERIFIED here), "
        f"and cryptic pockets are invisible in one static structure. What would resolve it: {evidence}. {NOTICE}"
    )


def other_stop_message(code: str, subject: str, positions: str, evidence: str) -> str:
    """Wording for the stops the spec gives no text for (package wording, UNVERIFIED)."""
    head = f"Structure-based analysis stopped for {subject}. "
    tail = f" This does not mean the region has no structure or no binding site. {NOTICE}"
    if code == "no_structure":
        body = f"No structure that observes {positions} was found among the supplied candidates, and no prediction was run."
    elif code == "coverage_gap_unpredictable":
        body = f"No structure covers {positions}, and a prediction would be needed but the sequence is longer than the platform length cap."
    elif code == "variant_residue_mismatch":
        body = (
            f"The amino acid at {positions} in the reference sequence or in the mapped structure does not match the query, so the numbering cannot be trusted."
        )
    elif code == OUT_OF_DOMAIN:
        body = "This target is outside what the step handles (not human, or a sequence shorter than the minimum length)."
    elif code == "use_restricted_input":
        body = "An input carries a use restriction that forbids the requested step."
    else:
        raise ValueError(f"no wording for stop {code!r}")
    where = f" What would resolve it: {evidence}." if evidence else ""
    return head + body + where + tail


def make_gate(
    code: str,
    *,
    subject: str,
    query: Sequence[ResidueQuery],
    accession: str,
    structure: str,
    p: float | None,
    p_lower: float | None,
    alpha: float,
    window: tuple[int | None, int | None],
    floor: float | None = None,
    calibration_id: str | None = None,
) -> Gate:
    """A stopped gate for `code` (a detail code of the section 5 table or `input_out_of_domain`), with message and next evidence.
    `floor` and `calibration_id` are passed on to the structure-stop message (see `structure_stop_message`); `calibration_id` also reaches the site stop."""
    rows, evidence = next_evidence(code, accession, query, window)
    evidence = evidence or FIXED_EVIDENCE.get(code, "")
    positions = positions_label(query)
    if code in ("low_structural_confidence", "disordered_region"):
        message = structure_stop_message(subject, structure, positions, p, p_lower, alpha, evidence, floor, calibration_id)
    elif code == "no_site_above_threshold":
        message = site_stop_message(alpha, evidence, calibration_id)
    else:
        message = other_stop_message(code, subject, positions, evidence)
    if code == OUT_OF_DOMAIN:
        return Gate(answered=False, stopped_at="structure", reason=OUT_OF_DOMAIN, detail_code=None, message=message, next_evidence=rows)
    return Gate(answered=False, stopped_at=STOP_STAGE[code], reason=STOP_REASON[code], detail_code=code, message=message, next_evidence=rows)


def passed_gate() -> Gate:
    """The gate of an answered run."""
    return Gate(answered=True)
