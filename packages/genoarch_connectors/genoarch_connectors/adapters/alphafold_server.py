"""AlphaFold Server preparer: builds the input a researcher pastes into the service in a browser, and a link-out record.

This module makes no HTTP call. It imports no network, process or browser module and it never touches a transport; tests prove both
(a static check of this file's imports and a runtime check with every socket blocked). A13 section C and decision A13-D1: the service has
no verified public API and its terms are unread (UNVERIFIED), the platform prepares input and links out, and the researcher signs in,
accepts the provider's terms and submits. Nothing here submits, queues, pools, caches or imports results; results are class D.

The attestation is a record produced by a person in the user interface. This module only checks that the record exists, says
non-commercial and carries no personal identifier. It cannot tell a person from a program and it never creates the record.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from typing import Any, Protocol, Sequence

from ..errors import HandoffRefusedError, HumanStepRequiredError
from ..policy import E0, AdapterPolicy

LINK_OUT_URL = "https://alphafoldserver.com/"
"""The service's page as the owner pasted it (A13 brief). No query, no fragment, nothing about the case."""

AMINO_ACIDS = "ACDEFGHIKLMNPQRSTVWY"
TOKEN_LIMIT = 5000
"""5,000 tokens a job: secondary papers only (A13 section C), UNVERIFIED."""
WARN_FRACTION = 0.9
"""Warn from 90 percent of the limit. This package's pick; no source sets it."""
MAX_CODES = 10
"""Most ligand and ion codes in one record. This package's pick; no source sets it."""

_THREE_TO_ONE = {
    "Ala": "A", "Arg": "R", "Asn": "N", "Asp": "D", "Cys": "C", "Gln": "Q", "Glu": "E", "Gly": "G", "His": "H", "Ile": "I",
    "Leu": "L", "Lys": "K", "Met": "M", "Phe": "F", "Pro": "P", "Ser": "S", "Thr": "T", "Trp": "W", "Tyr": "Y", "Val": "V",
}  # fmt: skip
_ONE_LETTER = re.compile(r"^(?:p\.)?([A-Z])([1-9][0-9]{0,4})([A-Z])\Z")
_THREE_LETTER = re.compile(r"^(?:p\.)?([A-Z][a-z]{2})([1-9][0-9]{0,4})([A-Z][a-z]{2})\Z")
_CODE = re.compile(r"^[A-Z0-9]{1,5}\Z")
_REF = re.compile(r"^[A-Za-z0-9_.:-]{1,64}\Z")
_TIMESTAMP = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z\Z")
_ACCESSION = re.compile(r"^(?:[OPQ][0-9][A-Z0-9]{3}[0-9]|[A-NR-Z][0-9](?:[A-Z][A-Z0-9]{2}[0-9]){1,2})\Z")

TERMS_BANNER = (
    "AlphaFold Server is a non-commercial service. This platform has not read its terms (UNVERIFIED) and does not run jobs, hold a login, "
    "queue work for other people or keep results. You sign in with your own account, accept the provider's terms yourself and submit the "
    "job yourself. The sequence below leaves your control for the provider when you submit it. Results are class D: use them only for yourself, "
    "do not share them with commercial organisations, and do not pass them to docking or screening."
)
EGRESS_NOTICE = "Submitting sends the sequence to Google. You make that submission, not the platform (A13 section C, item 5)."
STEPS_FOR_RESEARCHER = (
    "Open the link in your browser and sign in with your own account.",
    "Read and accept the provider's terms yourself. The platform cannot do this for you.",
    "Paste each block below into the matching field of the web form, check the sequence and codes, and submit the job yourself.",
    "Keep the results to yourself. Do not upload them back unless the owner has enabled that (OD-022 default: not accepted).",
)

POLICY = AdapterPolicy(
    source="AlphaFold Server (hand-off only)",
    host=None,
    base_url=None,
    min_interval_s=None,
    rate_limit_note="No API and no HTTP call. Quotas of 30 jobs a day and 5,000 tokens a job come from secondary papers (A13 section C) and are UNVERIFIED.",
    terms_note=(
        "Non-commercial server (Nature 2024, A13 section C). The provider's terms are unread by agents; the researcher accepts them in the browser. No "
        "pooling across people."
    ),
    licence_note=(
        "Results are class D: request-scoped, never cached or re-served, never passed to S11 or S12; taint no_docking_screening (S10 section 3, A13 section C)."
    ),
    licence_class="D",
    egress_level=E0,
    egress_note=(
        "Nothing leaves this package. The researcher sends the sequence to Google by submitting it; the platform's egress rules should say so (A13 section "
        "C, item 5)."
    ),
    auth_note="None. The platform never uses a login for this service, its own or anyone else's.",
    plan_sections=("A13 C", "A13-D1", "S10 3", "A2 B1", "OD-022", "SL06"),
    unverified=(
        "The provider's terms (unread), eligibility, account sharing, automation clauses and retention of submitted sequences",
        "The 30 jobs a day and 5,000 token limits (secondary papers only)",
        "The provider's own job-file format: this record is the platform's own format and is not the provider's",
        "Which ligand and ion codes the provider allows: codes are checked by shape only",
        "Whether tokens for ligands count towards the limit and how many each uses (not counted here)",
    ),
)


class SequenceSource(Protocol):
    """Anything with a UniProt accession and the reference sequence, such as `UniProtRecord`. Free-text sequences are not accepted."""

    @property
    def accession(self) -> str:  # pragma: no cover - protocol
        """UniProtKB accession."""
        ...

    @property
    def sequence(self) -> str | None:  # pragma: no cover - protocol
        """Reference sequence in one-letter codes, or None."""
        ...


@dataclass(frozen=True)
class NonCommercialAttestation:
    """What a person said in the interface. The platform shows the banner and stores this record; it never creates it."""

    statement_id: str
    user_ref: str
    attested_at: str
    non_commercial: bool
    organisation_is_commercial: bool


@dataclass(frozen=True)
class AlphaFoldServerHandoff:
    """Everything the researcher needs, and the limits that travel with it. `platform_submits` is always False."""

    link_out_url: str
    input_json: str
    input_sha256: str
    paste_blocks: tuple[tuple[str, str], ...]
    residue_count: int
    token_estimate: int
    warnings: tuple[str, ...]
    terms_banner: str
    egress_notice: str
    steps_for_researcher: tuple[str, ...]
    attestation_statement_id: str
    attested_user_ref: str
    prepared_at: str
    nc_attestation_required: bool = True
    platform_submits: bool = False
    pooling_allowed: bool = False
    cache_results: bool = False
    results_licence_class: str = "D"
    results_taint: str = "no_docking_screening"


def _parse_substitution(text: str, sequence: str) -> tuple[str, int, str]:
    """'R123C', 'p.R123C' or 'Arg123Cys' to (ref, position, alt). The reference residue must match the sequence at that position."""
    value = text.strip()
    one = _ONE_LETTER.match(value)
    three = _THREE_LETTER.match(value)
    if one:
        ref, pos, alt = one.group(1), int(one.group(2)), one.group(3)
    elif three and three.group(1) in _THREE_TO_ONE and three.group(3) in _THREE_TO_ONE:
        ref, pos, alt = _THREE_TO_ONE[three.group(1)], int(three.group(2)), _THREE_TO_ONE[three.group(3)]
    else:
        raise HandoffRefusedError("substitution must look like R123C or Arg123Cys")
    if ref not in AMINO_ACIDS or alt not in AMINO_ACIDS or ref == alt:
        raise HandoffRefusedError("substitution must change one standard amino acid to a different one")
    if pos > len(sequence):
        raise HandoffRefusedError("substitution position is beyond the end of the sequence")
    if sequence[pos - 1] != ref:
        raise HandoffRefusedError("substitution reference residue does not match the sequence at that position")
    return ref, pos, alt


def _codes(values: Sequence[str] | None, what: str) -> tuple[str, ...]:
    if values is None:
        return ()
    if isinstance(values, str):
        raise HandoffRefusedError(f"{what} must be a list of codes")
    out = tuple(values)
    for code in out:
        if not isinstance(code, str) or not _CODE.match(code):
            raise HandoffRefusedError(f"{what} codes must be 1 to 5 capital letters or digits")
    return out


def _check_attestation(attestation: NonCommercialAttestation | None) -> NonCommercialAttestation:
    if attestation is None:
        raise HandoffRefusedError("a non-commercial attestation from the person is required (nc_attestation_required)")
    if attestation.non_commercial is not True or attestation.organisation_is_commercial is not False:
        raise HandoffRefusedError("the person did not attest non-commercial use, or said they are at a commercial organisation")
    if not _REF.match(attestation.user_ref) or not _REF.match(attestation.statement_id):
        raise HandoffRefusedError("attestation references must be 1 to 64 letters, digits or . _ : - (use an opaque reference; an email address cannot match)")
    if not _TIMESTAMP.match(attestation.attested_at):
        raise HandoffRefusedError("attestation time must look like 2026-12-23T12:00:00Z")
    return attestation


class AlphaFoldServerPreparer:
    """Prepares a hand-off. There is no request to build and no response to parse: both raise HumanStepRequiredError."""

    name = "alphafold_server.prepare"
    policy = POLICY
    fixture_kind = "NONE"

    def build_request(self, **_: Any) -> Any:
        """Always raises: submitting to AlphaFold Server is a human step in a browser."""
        raise HumanStepRequiredError("AlphaFold Server has no API in this platform: the researcher submits in a browser")

    def parse_response(self, *_: Any, **__: Any) -> Any:
        """Always raises: the platform never receives results from AlphaFold Server."""
        raise HumanStepRequiredError("AlphaFold Server results are not imported by this package")

    def prepare(
        self,
        *,
        source: SequenceSource,
        attestation: NonCommercialAttestation | None,
        prepared_at: str,
        substitution: str | None = None,
        ligands: Sequence[str] | None = None,
        ions: Sequence[str] | None = None,
    ) -> AlphaFoldServerHandoff:
        """Build the record. One observed substitution at most, applied to the reference sequence and checked against it."""
        checked = _check_attestation(attestation)
        if not _TIMESTAMP.match(prepared_at):
            raise HandoffRefusedError("prepared_at must look like 2026-12-23T12:00:00Z")
        accession, reference = str(source.accession), source.sequence
        if not _ACCESSION.match(accession):
            raise HandoffRefusedError("the source has no valid UniProt accession")
        if not isinstance(reference, str) or not reference or any(ch not in AMINO_ACIDS for ch in reference):
            raise HandoffRefusedError("the source has no sequence of standard amino acids")
        ligand_codes, ion_codes = _codes(ligands, "ligand"), _codes(ions, "ion")
        if len(ligand_codes) + len(ion_codes) > MAX_CODES:
            raise HandoffRefusedError(f"at most {MAX_CODES} ligand and ion codes are allowed in one record")

        final, label = reference, "reference sequence"
        entity: dict[str, Any] = {
            "kind": "protein",
            "uniprot_accession": accession,
            "reference_sequence_sha256": hashlib.sha256(reference.encode()).hexdigest(),
        }
        if substitution is not None:
            ref, pos, alt = _parse_substitution(substitution, reference)
            final = reference[: pos - 1] + alt + reference[pos:]
            label = f"sequence with the observed substitution {ref}{pos}{alt} (no other change)"
            entity["substitution"] = f"{ref}{pos}{alt}"
        entity["sequence"] = final
        entities = [entity] + [{"kind": "ligand", "ccd_code": c} for c in ligand_codes] + [{"kind": "ion", "code": c} for c in ion_codes]
        document = {
            "format": "genoarch-alphafold-server-handoff/1",
            "note": "The platform's own record, not the provider's job format (unread). Paste each block into the matching field of the web form.",
            "entities": entities,
        }
        input_json = json.dumps(document, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
        blocks = [(f"Protein ({accession}, {label})", final)] + [("Ligand code", c) for c in ligand_codes] + [("Ion code", c) for c in ion_codes]
        tokens = len(final) + len(ion_codes)
        warnings = ["Ligand tokens are not counted in the estimate; the provider's allowed ligand list was not read (UNVERIFIED)."] if ligand_codes else []
        if tokens >= TOKEN_LIMIT:
            warnings.append(f"The estimate reaches the {TOKEN_LIMIT}-token limit reported by secondary sources (UNVERIFIED); the provider may refuse this job.")
        elif tokens >= WARN_FRACTION * TOKEN_LIMIT:
            warnings.append(f"The estimate is close to the {TOKEN_LIMIT}-token limit reported by secondary sources (UNVERIFIED).")
        return AlphaFoldServerHandoff(
            link_out_url=LINK_OUT_URL,
            input_json=input_json,
            input_sha256=hashlib.sha256(input_json.encode("utf-8")).hexdigest(),
            paste_blocks=tuple(blocks),
            residue_count=len(final),
            token_estimate=tokens,
            warnings=tuple(warnings),
            terms_banner=TERMS_BANNER,
            egress_notice=EGRESS_NOTICE,
            steps_for_researcher=STEPS_FOR_RESEARCHER,
            attestation_statement_id=checked.statement_id,
            attested_user_ref=checked.user_ref,
            prepared_at=prepared_at,
        )
