"""Consent-gated level-1 export files (S08 sections 4.1 and 4.2, backlog tasks 4 and 5): the payload, the "what leaves" diff, a privacy-utility
generaliser, a Phenopacket (composed from `genoarch_interop.export_level1`), a Matchmaker Exchange patient body and a GeneMatcher submission body.

Every function returns data. Nothing is sent, nothing is stored, nothing reads a clock: the caller passes the timestamp. Contact and submitter
fields are typed by the person at export time and are never defaulted (S08 section 4.1 (1)).

What is built from the specification text and what is not checked (UNVERIFIED):
* MME body fields (`patient.id`, `contact{name,href}`, `features[{id}]`, `genomicFeatures[{gene{id}}]`) and the media type come from S08 section 3. Whether
  the MME v1.2 envelope differs, and whether HPO ids work as GeneMatcher `featureID`, were not checked.
* The four GeneMatcher submitter field names are read from a SYNTHETIC example file of the S08 folder, not from the live API.
* Level-2 content (variants) is carried only in a sidecar list here; no MME or GeneMatcher variant field is written, because the specification names none.
* HPO ancestors come from a parent map the caller passes (no HPO file is read here). Where a term has several parents the smallest identifier is used
  (IMP29 pick).
"""

from __future__ import annotations

import hashlib
import re
from datetime import date
from typing import Any, Dict, List, Mapping, Optional, Sequence

from genoarch_interop import ExportRefused, export_id, export_level1
from genoarch_schema import CaseSpec, identifier_shape, sha256_hex

from .common import RoutingError, envelope, make_abstention, seal
from .consent import attestation_is_live
from .contract import S08Input

MME_MEDIA_TYPE = "application/vnd.ga4gh.matchmaker.v1.0+json"  # S08 section 3
GENEMATCHER_MEDIA_TYPE = "application/vnd.jhu.genematcher.v2.0+json"  # S08 section 3
GENEMATCHER_MAX_GENES = 10  # S08 section 4.1 (5)
EXPORT_VERDICTS = ("plausible",)  # IMP29 pick: the S08 example exports only the plausible candidate
HPO_ROOT = "HP:0000001"
NEVER_EXPORTED = ("case id", "dates", "free text", "VCF or genotype files", "account contact data", "variants at level 1")  # S08 section 4.1 (1)
SUBMITTER_FIELDS = ("submitterEmail", "submitterFirstName", "submitterLastName", "submitterInstitution")
_GENE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,30}$")
_TARGET_KEY = {"phenopacket": "pp", "mme": "mme", "genematcher": "gm"}


def _digest(body: Any) -> str:
    return "sha256:" + sha256_hex(body)


def case_spec_for_export(inp: S08Input, terms: Sequence[str], absent: Sequence[str]) -> CaseSpec:
    """A pseudonymous `CaseSpec` for the export library. Its id is a hash of the S08 case id, so the S08 id never reaches an export.

    Spec conflict: S08 section 2 leaves `case_id` free text, `genoarch_schema.CaseSpec` needs `case_` plus 8 to 26 characters of [0-9a-z].
    """
    digest = hashlib.sha256(("s08|" + inp.case_id).encode("utf-8")).hexdigest()[:16]
    pseudonym = "case_" + "".join(chr(ord("a") + int(ch, 16)) for ch in digest)  # letters only: a digit run can trip the identifier screen
    rows = [{"hpo_id": term, "status": "present"} for term in terms] + [{"hpo_id": term, "status": "excluded"} for term in absent]
    return CaseSpec.model_validate({"case_id": pseudonym, "created_year": 2026, "phenotype_terms": rows, "requested_stages": ["phenotype_rank"]})


def generalise_terms(terms: Sequence[str], parents: Mapping[str, Sequence[str]], depth: int) -> List[str]:
    """Replace each HPO term by its ancestor `depth` steps up (the privacy-utility knob, S08 section 4.1 (3)).

    `parents` maps a term to its parent terms (the caller reads them from a pinned HPO release). A term with no entry stays as it is; the root stops
    the climb; with several parents the smallest identifier is followed (IMP29 pick). The result is sorted and has no repeats.
    """
    if depth < 1:
        raise RoutingError("generalise depth must be at least 1")
    out = set()
    for term in terms:
        current = term
        for _ in range(depth):
            options = sorted(parents.get(current, ()))
            if not options or current == HPO_ROOT:
                break
            current = options[0]
        out.add(current)
    return sorted(out)


def build_payload(inp: S08Input, *, parents: Optional[Mapping[str, Sequence[str]]] = None) -> Dict[str, Any]:
    """The level-1 payload after the knobs: present terms, absent terms (only if asked), genes of plausible candidates, nothing else.

    Level-2 content (variant strings) is added only when the share scope is level 2; whether it may leave is decided by `export_gate`.
    """
    share = inp.share
    terms = [] if share.gene_only else sorted(set(inp.hpo_present))
    absent = [] if (share.gene_only or not share.include_absent_terms) else sorted(set(inp.hpo_absent))
    generalised = False
    if share.generalise_hpo_depth is not None and not share.gene_only:
        if parents is None:
            raise RoutingError("generalisation needs an HPO parent map; none was given, so nothing was exported")
        terms = generalise_terms(terms, parents, share.generalise_hpo_depth)
        absent = generalise_terms(absent, parents, share.generalise_hpo_depth) if absent else []
        generalised = True
    genes: List[str] = []
    for candidate in inp.candidates:
        if candidate.s06_verdict in EXPORT_VERDICTS and candidate.gene_symbol not in genes:
            genes.append(candidate.gene_symbol)
    variants: List[str] = []
    if share.scope == "level2_phenotype_variant":
        for candidate in inp.candidates:
            if candidate.s06_verdict in EXPORT_VERDICTS:
                variants.extend(candidate.variants)
    return {
        "level": 2 if share.scope == "level2_phenotype_variant" else 1,
        "hpo_terms": terms,
        "absent_terms": absent,
        "genes": genes,
        "variants": sorted(set(variants)),
        "generalised": generalised,
    }


def export_gate(inp: S08Input, payload: Mapping[str, Any], *, on: date) -> Optional[Dict[str, Any]]:
    """The S08 section 5 (i) denial test. Returns an abstention (the export is DENIED) or None (the export may be built).

    DENIED when level-2 content lacks a live attestation on day `on`, when the payload holds no HPO term and no gene, or when a field looks like an
    identifier. Order: identifier, then consent, then payload size (a consent problem is more useful to a person than an empty payload).
    """
    for gene in payload.get("genes", ()):
        if not _GENE.match(gene) or identifier_shape(gene) is not None:
            return make_abstention("identifier_detected")
    if payload.get("level") == 2 and not attestation_is_live(inp.share.consent, scope="level2_phenotype_variant", on=on):
        return make_abstention("consent_missing_export", {"live_attestations": 0})
    if not payload.get("hpo_terms") and not payload.get("genes"):
        return make_abstention("payload_below_minimum", {"hpo_terms": 0, "genes": 0})
    return None


def what_leaves(inp: S08Input, payload: Mapping[str, Any]) -> Dict[str, Any]:
    """The "what leaves" diff (S08 section 4.1 (3)): what is in the files, what the settings held back, and what never leaves at all."""
    share = inp.share
    candidate_genes = [c.gene_symbol for c in inp.candidates]
    withheld_genes = [g for g in candidate_genes if g not in payload.get("genes", ())]
    kept_over_cap = list(payload.get("genes", ()))[GENEMATCHER_MAX_GENES:]
    held: List[str] = []
    if share.gene_only:
        held.append("all phenotype terms (gene only)")
    if inp.hpo_absent and not payload.get("absent_terms"):
        held.append("absent terms")
    if payload.get("generalised"):
        held.append("original terms (replaced by ancestors)")
    if payload.get("level") == 1 and any(c.variants for c in inp.candidates):
        held.append("variants (level 2 only)")
    if withheld_genes:
        held.append("genes of candidates that are not plausible")
    if kept_over_cap:
        held.append("genes beyond the first 10 (GeneMatcher file only)")
    return {
        "leaves": {
            "hpo_terms": list(payload.get("hpo_terms", ())),
            "absent_terms": list(payload.get("absent_terms", ())),
            "genes": list(payload.get("genes", ())),
            "variants": list(payload.get("variants", ())),
        },
        "held_back_by_settings": held,
        "never_exported": list(NEVER_EXPORTED),
        "note": "No de-identification is claimed: a rare phenotype with a gene can identify a person.",
    }


def build_phenopacket(case: CaseSpec, *, hpo_version: str, created: str) -> Dict[str, Any]:
    """A level-1 Phenopacket (UNSOLVED, no disease assignment) composed from `genoarch_interop.export_level1`; the artefact id is the library's export id."""
    try:
        result = export_level1(case, hpo_version=hpo_version, created=created)
    except ExportRefused as error:  # pragma: no cover - the library refuses an unsafe case; the message carries no input
        raise RoutingError("the level-1 export library refused the case: " + str(error)) from None
    return {"kind": "phenopacket", "export_id": export_id(case), "body": result.artefact, "sidecar": result.sidecar, "loss_manifest": result.loss_manifest}


def _typed(mapping: Optional[Mapping[str, str]], names: Sequence[str], what: str) -> Dict[str, str]:
    if not mapping:
        raise RoutingError(what + " must be typed by the person at export; none was given")
    unknown = sorted(set(mapping) - set(names))
    if unknown:
        raise RoutingError(what + " has a field that is not allowed: " + ", ".join(unknown))
    missing = [name for name in names if not str(mapping.get(name, "")).strip()]
    if missing:
        raise RoutingError(what + " is missing: " + ", ".join(missing))
    return {name: str(mapping[name]) for name in names}


def build_mme_patient(export: str, hpo_terms: Sequence[str], genes: Sequence[str], contact: Optional[Mapping[str, str]]) -> Dict[str, Any]:
    """The Matchmaker Exchange patient body (S08 section 3). `contact` is `{name, href}` typed by the person; it is the submitter, not the patient."""
    typed = _typed(contact, ("name", "href"), "the MME contact")
    body = {
        "patient": {
            "id": export,
            "contact": typed,
            "features": [{"id": term} for term in hpo_terms],
            "genomicFeatures": [{"gene": {"id": gene}} for gene in genes],
        }
    }
    return {"kind": "mme", "media_type": MME_MEDIA_TYPE, "export_id": export, "body": body}


def build_genematcher_submission(export: str, genes: Sequence[str], submitter: Optional[Mapping[str, str]], *, test: bool = True) -> Dict[str, Any]:
    """The GeneMatcher submission body (S08 sections 3 and 4.1 (5)): genes only, at most 10, `test` true by default, no forwarding key."""
    typed = _typed(submitter, SUBMITTER_FIELDS, "the GeneMatcher submitter")
    listed = list(genes)[:GENEMATCHER_MAX_GENES]
    submission: Dict[str, Any] = {"identifier": export}
    submission.update(typed)
    submission["resultList"] = [{"geneSymbol": gene} for gene in listed]
    body = {"phenoDB": {"test": bool(test), "submission": submission}}
    return {
        "kind": "genematcher",
        "media_type": GENEMATCHER_MEDIA_TYPE,
        "export_id": export,
        "body": body,
        "genes_dropped": max(0, len(genes) - GENEMATCHER_MAX_GENES),
    }


def run_export(
    inp: S08Input,
    *,
    on: date,
    hpo_version: str,
    created: str,
    contact: Optional[Mapping[str, str]] = None,
    submitter: Optional[Mapping[str, str]] = None,
    parents: Optional[Mapping[str, Sequence[str]]] = None,
    pins: Sequence[Mapping[str, Any]] = (),
    cascade_status: str = "ABSTAINED",
) -> Dict[str, Any]:
    """Build every file the share settings ask for, or a DENIED output with the exact S08 message. Returns the sealed output and the artefacts.

    The result is `{"output": <S08 envelope with exports and output_hash>, "artefacts": {target: artefact}, "diff": <what leaves>}`; `artefacts` is empty
    for a denial. Nothing is sent: the files are for a person to review and submit in the node's own page.
    """
    if inp.share.mode != "export_only":
        out = seal(envelope("SKIPPED", cascade_status=cascade_status, exports={}, pins=pins, knowledge_asof=_asof(inp)))
        return {"output": out, "artefacts": {}, "diff": None}
    payload = build_payload(inp, parents=parents)
    denial = export_gate(inp, payload, on=on)
    diff = what_leaves(inp, payload)
    if denial is not None:
        out = seal(envelope("DENIED", cascade_status=cascade_status, abstention=denial, exports={}, pins=pins, knowledge_asof=_asof(inp)))
        return {"output": out, "artefacts": {}, "diff": diff}
    case = case_spec_for_export(inp, payload["hpo_terms"], payload["absent_terms"]) if payload["hpo_terms"] else None
    export = export_id(case) if case is not None else "exp_" + sha256_hex({"s08": inp.case_id, "genes": payload["genes"]})[:16]
    artefacts: Dict[str, Dict[str, Any]] = {}
    for target in inp.share.targets:
        if target == "phenopacket":
            if case is None:
                continue  # a gene-only share has no phenotype terms, and a Phenopacket here holds phenotype terms only (S08 section 4.2)
            artefacts[target] = build_phenopacket(case, hpo_version=hpo_version, created=created)
        elif target == "mme":
            artefacts[target] = build_mme_patient(export, payload["hpo_terms"], payload["genes"], contact)
        elif target == "genematcher":
            artefacts[target] = build_genematcher_submission(export, payload["genes"], submitter)
    for artefact in artefacts.values():
        artefact["digest"] = _digest(artefact["body"])
    if payload["variants"]:
        artefacts["sidecar_variants"] = {
            "kind": "sidecar",
            "export_id": export,
            "body": {"variants": payload["variants"]},
            "digest": _digest(payload["variants"]),
        }
    ids = {target: "artefact:" + export + "-" + _TARGET_KEY.get(target, "side") + "-1" for target in artefacts if target in _TARGET_KEY}
    out = seal(envelope("ANSWERED", cascade_status=cascade_status, exports=ids, pins=pins, knowledge_asof=_asof(inp)))
    return {"output": out, "artefacts": artefacts, "diff": diff}


def _asof(inp: S08Input) -> Optional[str]:
    return inp.knowledge_asof.isoformat() if inp.knowledge_asof else None
