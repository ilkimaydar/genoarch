"""S17-10: the Phenopacket fragment of a report, with the opt-in gate (S17 section 4.4 and task 10; owner decision D-SF4-3).

The fragment is prepared from the report's own review states and leaves only on the investigator's opt-in. Under the default of D-SF4-3 (no `Diagnosis` in any
export) the rules are the spec's: the status comes from a live decision, else `UNKNOWN_STATUS`; the class is `NOT_PROVIDED` unless a live decision gives one;
actionability is always `UNKNOWN_ACTIONABILITY`; progress is never `SOLVED`; no disease is asserted. The fragment is *rebuilt* from the report and
compared, so a
changed word, an added key or a different state is one coded failure (`FRAGMENT_INVALID`) and the check repeats no value.

What is not built: phenopacket-tools validation (a download; UNVERIFIED) and the status words `CONTRIBUTORY` and `CAUSATIVE`, which need the owner decisions
D-S17-3 and D-SF4-3 level 2. The word lists below come from S17 section 2 and from the synthetic example of the report package; the schema's own enum was not
re-read (UNVERIFIED). Research use only.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, Optional

from genoarch_prov import sha256_hex

from .decisions import Settings, assumed, default_settings, require_built
from .errors import ExtRefused
from .records import check_person_record

FRAGMENT_SCOPE = "phenopacket_fragment_export"
UNKNOWN_STATUS = "UNKNOWN_STATUS"
NOT_PROVIDED = "NOT_PROVIDED"
UNKNOWN_ACTIONABILITY = "UNKNOWN_ACTIONABILITY"
PROGRESS = "IN_PROGRESS"
DECISION_WORD = {"candidate": "CANDIDATE", "rejected": "REJECTED", "unknown": UNKNOWN_STATUS}  # S17 section 2 decisions that exist at the default (D-S17-3)
FORBIDDEN_KEY_PARTS = ("diagnosis", "disease", "solved")


def _live_review(variant: Mapping[str, Any]) -> Optional[Mapping[str, Any]]:
    review = variant.get("investigator_review")
    return review if isinstance(review, Mapping) and review.get("state") == "live" else None


def build_fragment(report: Mapping[str, Any], *, settings: Optional[Settings] = None) -> dict[str, Any]:
    """The fragment of `report`: one interpretation per variant, from the live review if there is one."""
    s = settings or default_settings()
    require_built(s, "sf4_fragment_status_words")
    if not isinstance(report, Mapping):
        raise ExtRefused("REPORT_SHAPE")
    header, variants = report.get("header"), report.get("variants")
    if not isinstance(header, Mapping) or not isinstance(variants, list) or not isinstance(header.get("case_id"), str):
        raise ExtRefused("REPORT_SHAPE")
    rows = []
    for variant in variants:
        live = _live_review(variant)
        if live is not None and live.get("decision") not in DECISION_WORD:
            raise ExtRefused("FRAGMENT_INVALID")  # a decision word that the default does not export
        status = DECISION_WORD[live["decision"]] if live is not None else UNKNOWN_STATUS
        acmg = str(live.get("acmg_class") or NOT_PROVIDED).upper() if live is not None else NOT_PROVIDED
        rows.append(
            {
                "interpretationStatus": status,
                "subjectOrBiosampleId": header["case_id"],
                "variantInterpretation": {
                    "acmgPathogenicityClassification": acmg,
                    "therapeuticActionability": UNKNOWN_ACTIONABILITY,
                    "variationDescriptor": {"id": variant.get("coordinates")},
                },
            }
        )
    return {"phenopacket_interpretations": rows, "progressStatus": PROGRESS}


def _keys(node: Any) -> list[str]:
    if isinstance(node, Mapping):
        return [str(k) for k in node] + [k for v in node.values() for k in _keys(v)]
    if isinstance(node, list):
        return [k for v in node for k in _keys(v)]
    return []


def check_fragment(report: Mapping[str, Any], fragment: Any, *, settings: Optional[Settings] = None) -> list[str]:
    """Problems found, as fixed codes with no value (`FRAGMENT_SHAPE`, `FRAGMENT_FORBIDDEN_KEY`, `FRAGMENT_PROGRESS`, `FRAGMENT_DIFFERS`); empty if none."""
    if not isinstance(fragment, Mapping) or not isinstance(fragment.get("phenopacket_interpretations"), list):
        return ["FRAGMENT_SHAPE"]
    problems = []
    if any(part in key.lower() for key in _keys(fragment) for part in FORBIDDEN_KEY_PARTS):
        problems.append("FRAGMENT_FORBIDDEN_KEY")
    if fragment.get("progressStatus") != PROGRESS:
        problems.append("FRAGMENT_PROGRESS")
    if fragment != build_fragment(report, settings=settings):
        problems.append("FRAGMENT_DIFFERS")
    return problems


def release_fragment(report: Mapping[str, Any], optin: Any = None, *, settings: Optional[Settings] = None) -> dict[str, Any]:
    """The report's fragment (`exports`, else rebuilt), checked against a rebuild, released only with the opt-in.

    The opt-in must be a person's record for this report's content digest (`OPTIN_REQUIRED`, `OPTIN_INVALID`, `OPTIN_STALE`).
    """
    s = settings or default_settings()
    if not isinstance(report, Mapping):
        raise ExtRefused("REPORT_SHAPE")
    own_export = report.get("exports")  # the report's own export is checked, not trusted
    fragment = own_export if own_export is not None else build_fragment(report, settings=s)
    if check_fragment(report, fragment, settings=s):
        raise ExtRefused("FRAGMENT_INVALID")
    if optin is None:
        raise ExtRefused("OPTIN_REQUIRED")
    digest = report["header"].get("content_sha256")
    check_person_record(
        optin,
        scope=FRAGMENT_SCOPE,
        ref_field="investigator_ref",
        digest_field="report_content_digest",
        digest=str(digest),
        invalid="OPTIN_INVALID",
        stale="OPTIN_STALE",
    )
    return {
        "schema": "udp.report_ext.s17_fragment/1",
        "research_use_only": True,
        "status": "RELEASED",
        "fragment": fragment,
        "fragment_digest": sha256_hex(fragment),
        "validator": "local rebuild-and-compare only; phenopacket-tools was not run (UNVERIFIED)",
        "default_assumed": assumed(s, "D-SF4-3"),
    }


__all__ = ["DECISION_WORD", "FRAGMENT_SCOPE", "build_fragment", "check_fragment", "release_fragment"]
