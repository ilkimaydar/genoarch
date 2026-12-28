"""SB5-12 (and the D5 label of SB5-11): 6a intake from an uploaded table: the mapping check, the human attestations, the draft lane and the hand-off to row 4g.

`genoarch_reconcile.run_6a` is the rule engine (SB5-11, built in R12); it trusts the mapping and attestation fields of its input. This module builds
that input from an upload and
checks what the engine does not:

* the table is read from text the caller passes in (the upload); no file, network or MaveDB call is made (decision SB5-D6, default: upload now);
* the mapping check applies SB5 section 4, 6a item 4: a variant attaches only on the same transcript and the same amino-acid change, else
`VARIANT_NOT_MAPPABLE` (the engine
  reads status `none`); only single amino-acid substitutions in three-letter form are parsed, anything else is `none` (the HGVS libraries SB5 names
  are not used);
* the four attestations are a person's: the table's columns are never read for them, a column that looks like one is ignored and flagged, and an assay
with no attestation record
  stays `AWAITING_ATTESTATION` (SB5 section 12);
* decision SB5-D5: a result becomes an unconfirmed draft in a pending lane for a person to accept in row 4g; the setting `draft_lane="none"` returns
the assessments only. Nothing
  here confirms a draft or produces points;
* hand-off to 4g: each draft gets a citation reference (a DOI when the citation holds one, else a digest of the text) so one published assay that
arrives twice, as a 4d PS3
  candidate and as a 6a result, is recognised (SB5 Conflicts item 7). `S04UserEvidencePending` is an integration shim for the pending lane (row 4g is
  not built).

The column names of the upload are this package's own (UNVERIFIED): they follow the fields of `S6aAssay` and `AssayControls`.
"""

from __future__ import annotations

import csv
import io
import re
from collections.abc import Mapping, Sequence
from datetime import date
from typing import Any, Literal, Optional

from genoarch_reconcile import S6aInput, S6aOutput, run_6a
from genoarch_reconcile.models_sb5 import AssayControls, Attestations, S04UserEvidenceDraft, S6aAssay, VariantMapping

from ._base import SYNTHETIC_NOTICE, Id, Short, Strict, digest
from .defaults import DEFAULT_SETTINGS, ExtSettings, assumed_all

COLUMNS = (
    "assay_id",
    "citation",
    "origin",
    "licence",
    "result_date",
    "gene",
    "variant",
    "assay_variant",
    "target_transcript",
    "assay_class",
    "result",
    "plate_negative",
    "plate_positive",
    "replicates",
    "n_p_abnormal",
    "n_p_normal",
    "n_b_abnormal",
    "n_b_normal",
    "n_indeterminate",
    "dynamic_range_attested",
    "route",
    "oddspath_supplied",
)
ATTESTATION_NAMES = ("human_confirmed", "mechanism_match", "assay_class_applicable", "controls_independent")
_PROTEIN = re.compile(r"^p\.([A-Z][a-z]{2})(\d+)([A-Z][a-z]{2})$")
_TRANSCRIPT = re.compile(r"^([A-Za-z0-9_]+)(?:\.(\d+))?$")
_DOI = re.compile(r"10\.\d{4,9}/[^\s\"<>]+")
_TRUE = {"true", "1", "yes"}
_FALSE = {"false", "0", "no", ""}


class UploadError(ValueError):
    """The upload is not a usable table. The message names columns or a row number, never a cell value."""


def _flag(value: str, column: str, row: int) -> bool:
    v = value.strip().lower()
    if v in _TRUE:
        return True
    if v in _FALSE:
        return False
    raise UploadError(f"row {row}: column {column} is not a yes or no value")


def _count(value: str, column: str, row: int) -> int:
    try:
        n = int(value.strip() or "0")
    except ValueError as exc:
        raise UploadError(f"row {row}: column {column} is not a whole number") from exc
    if n < 0:
        raise UploadError(f"row {row}: column {column} is negative")
    return n


def parse_upload(text: str) -> tuple[list[dict[str, str]], list[str]]:
    """Rows of the uploaded CSV as dictionaries, and flags. The synthetic notice line and `#` lines are skipped. A column named like an attestation is
    ignored and flagged
    `ATTESTATION_COLUMNS_IGNORED`; a missing column is an `UploadError`."""
    lines = [ln for ln in text.splitlines() if ln.strip() and not ln.startswith("#") and ln.strip() != SYNTHETIC_NOTICE]
    if not lines:
        raise UploadError("the upload is empty")
    reader = csv.DictReader(io.StringIO("\n".join(lines)))
    names = list(reader.fieldnames or [])
    missing = [c for c in COLUMNS if c not in names]
    if missing:
        raise UploadError("the upload lacks the columns: " + ", ".join(missing))
    flags = ["ATTESTATION_COLUMNS_IGNORED"] if any(n in ATTESTATION_NAMES for n in names) else []
    return [{k: (v or "") for k, v in row.items() if k in COLUMNS} for row in reader], flags


def check_mapping(assay_transcript: str, assay_variant: str, case_transcript: str, case_hgvs_p: str) -> VariantMapping:
    """SB5 section 4, 6a item 4: same transcript and same amino-acid change attach (`exact`); the same accession with another version and the same
    change is `approximate`
    (the engine does not attach it); anything else, or a form this parser does not read, is `none`."""
    a, b = _PROTEIN.match(assay_variant.strip()), _PROTEIN.match(case_hgvs_p.strip())
    if a is None or b is None:
        return VariantMapping(status="none", basis="protein change not in the single-substitution three-letter form this check reads")
    ta, tb = _TRANSCRIPT.match(assay_transcript.strip()), _TRANSCRIPT.match(case_transcript.strip())
    if ta is None or tb is None:
        return VariantMapping(status="none", basis="transcript accession not readable")
    if a.groups() != b.groups():
        return VariantMapping(status="none", basis="different amino-acid change")
    if ta.group(1) != tb.group(1):
        return VariantMapping(status="none", basis="different transcript")
    if ta.group(2) != tb.group(2):
        return VariantMapping(status="approximate", basis="same accession, different version")
    return VariantMapping(status="exact", basis="same transcript and protein change")


def build_input(
    rows: Sequence[Mapping[str, str]],
    *,
    case_id: str,
    knowledge_asof: date,
    case_transcript: str,
    case_hgvs_p: str,
    attestations: Optional[Mapping[str, Attestations]] = None,
    all_results_entered: bool = False,
    hosted_copy: bool = False,
) -> S6aInput:
    """The engine's input from upload rows. `attestations` maps assay ids to a person's four booleans; an assay without an entry gets four false
    values. The case variant's own
    transcript and protein change come from the caller (they are not in the upload)."""
    assays = []
    no_att = Attestations(human_confirmed=False, mechanism_match=False, assay_class_applicable=False, controls_independent=False)
    for n, r in enumerate(rows, 1):
        controls = AssayControls(
            plate_negative=_flag(r["plate_negative"], "plate_negative", n),
            plate_positive=_flag(r["plate_positive"], "plate_positive", n),
            replicates=_flag(r["replicates"], "replicates", n),
            n_p_abnormal=_count(r["n_p_abnormal"], "n_p_abnormal", n),
            n_p_normal=_count(r["n_p_normal"], "n_p_normal", n),
            n_b_abnormal=_count(r["n_b_abnormal"], "n_b_abnormal", n),
            n_b_normal=_count(r["n_b_normal"], "n_b_normal", n),
            n_indeterminate=_count(r["n_indeterminate"], "n_indeterminate", n),
            dynamic_range_attested=_flag(r["dynamic_range_attested"], "dynamic_range_attested", n),
        )
        odds = r["oddspath_supplied"].strip()
        assays.append(
            S6aAssay(
                assay_id=r["assay_id"],
                citation=r["citation"],
                origin=r["origin"],
                licence=r["licence"],
                result_date=r["result_date"],
                gene=r["gene"],
                variant=r["variant"],
                assay_variant=r["assay_variant"],
                assay_class=r["assay_class"],
                result=r["result"],
                controls=controls,
                mapping=check_mapping(r["target_transcript"], r["assay_variant"], case_transcript, case_hgvs_p),
                attest=(attestations or {}).get(r["assay_id"], no_att),
                route=r["route"] or "control_count",
                oddspath_supplied=float(odds) if odds else None,
            )
        )
    return S6aInput(case_id=case_id, knowledge_asof=knowledge_asof, hosted_copy=hosted_copy, all_results_entered=all_results_entered, assays=assays)


# ---------------------------------------------------------------------------------------------------------------- hand-off to row 4g
def citation_ref(citation: str) -> str:
    """One reference per published source: the DOI in lower case when the citation holds one, else a short digest of the text. Used to recognise one
    assay arriving twice."""
    m = _DOI.search(citation)
    return "doi:" + m.group(0).rstrip(".,;)").lower() if m else "text:" + digest(" ".join(citation.lower().split()))[:16]


class S04UserEvidencePending(Strict):
    """A draft in the pending lane of S04's `user_evidence` (integration shim for row 4g: SB5 Conflicts item 4). Never confirmed here."""

    draft: S04UserEvidenceDraft
    citation_ref: Id
    lane: Literal["pending"] = "pending"
    duplicate_of_4d: bool = False


def to_pending(output: S6aOutput, known_4d: Sequence[tuple[str, str]] = ()) -> list[S04UserEvidencePending]:
    """The drafts of a 6a result as pending records. `known_4d` lists (variant, citation_ref) pairs already offered as 4d candidates; a draft with the
    same pair is marked a duplicate
    so row 4g keeps one."""
    seen = set(known_4d)
    out = []
    for d in output.drafts:
        ref = citation_ref(d.citation)
        out.append(S04UserEvidencePending(draft=d, citation_ref=ref, duplicate_of_4d=(d.variant, ref) in seen))
    return out


class IntakeResult(Strict):
    output: S6aOutput
    pending: list[S04UserEvidencePending]
    flags: list[Short]
    default_assumed: list[dict[str, Any]]
    research_use_only: Literal[True] = True


def run_intake(inp: S6aInput, settings: ExtSettings = DEFAULT_SETTINGS, *, flags: Sequence[str] = (), known_4d: Sequence[tuple[str, str]] = ()) -> IntakeResult:
    """Run the 6a engine and apply D5: under `pending_unconfirmed` the drafts go to the pending lane, under `none` the result carries assessments only
    and no draft."""
    out = run_6a(inp)
    if settings.draft_lane == "none":
        out = out.model_copy(update={"drafts": []})
    return IntakeResult(output=out, pending=to_pending(out, known_4d), flags=sorted(set(flags)), default_assumed=assumed_all(("SB5-D5", "SB5-D6"), settings))


__all__ = [
    "ATTESTATION_NAMES",
    "COLUMNS",
    "IntakeResult",
    "S04UserEvidencePending",
    "UploadError",
    "build_input",
    "check_mapping",
    "citation_ref",
    "parse_upload",
    "run_intake",
    "to_pending",
]
