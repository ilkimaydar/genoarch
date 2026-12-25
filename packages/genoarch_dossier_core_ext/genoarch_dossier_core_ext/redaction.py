"""S15 task 14: redaction profiles, licence class C and D handling, and reuse of the S08 consent attestation (S15 section 4.8).

Rules (the plan text, with the owner choices labelled DEFAULT_ASSUMED; the alternatives are in ``assumptions``):

* two profiles exist, ``internal`` and ``partner_share``; there is no public profile and a request for one is refused;
* ``partner_share`` drops variant-level content unless a live level-2 attestation from S08 stands behind it (A10 does not change this rule);
* class D rows keep the identifier, the link and the digest only (decision A10-D4; the other option drops the row);
* class C rows carry the CC BY-SA 3.0 taint (decision A10-D1; the other option drops the row); the fixed statement is added by the dossier core;
* the attestation is never typed in: the level and liveness come from the S08 record through the S08 liveness rule, and a bare claim of liveness
  in the input is replaced.

The log of actions names a pointer and a rule, never a value. Nothing here reads a clock or a network.
"""

from __future__ import annotations

import copy
import re
import unicodedata
from dataclasses import dataclass
from datetime import date
from typing import Any, Dict, List, Mapping, Optional, Tuple

from genoarch_routing.consent import attestation_is_live
from genoarch_translation.egress import HGVS_RE, VARIANT_RE

from .assumptions import DEFAULTS, Assumptions

PROFILES = ("internal", "partner_share")
LEVEL2_SCOPE = "level2_phenotype_variant"
# The S08 attestation scope -> the level the dossier core reads. A repository deposit is a different act and never lifts the variant redaction.
SCOPE_LEVEL = {"level1_terms": 1, LEVEL2_SCOPE: 2, "repository_deposit": 0}
CLASS_C_TAINT = "CC-BY-SA-3.0"
CLASS_D_CLAIM = "Source row withheld: licence class D keeps only the identifier, the link and the digest."
VARIANT_TOKEN = "[variant withheld]"
# Shapes that the two patterns of the dossier core miss (found by probe on 2026-12-25; the list is not complete): a protein change in parentheses or in the
# one-letter form after the prefix p., and a genomic allele change after a chromosome name. Defence in depth, written from the HGVS description in the plan
# files; UNVERIFIED against the published text.
_AA3 = "Ala|Arg|Asn|Asp|Cys|Gln|Glu|Gly|His|Ile|Leu|Lys|Met|Phe|Pro|Ser|Thr|Trp|Tyr|Val"
_AA1 = "ACDEFGHIKLMNPQRSTVWY"
# VER23 additions (2026-12-25, still not complete; each shape was found unscrubbed by probe): an rsID in any letter case, a ClinVar accession, a genomic change
# written chrom:pos:ref:alt or with spaces, a coding change without the prefix c., a coding change with the position range in parentheses, a protein change
# written without the prefix p. (three-letter, or one-letter with 2 to 5 digits and no leading zero; step codes such as S15D are left alone, and a few
# cell-line names such as T47D are removed: over-redaction is the safe side of a partner-share profile).
EXTRA_VARIANT_RE = re.compile(
    r"\bp\.\(?(?:[A-Z][a-z]{2}|[A-Z])\d+[^\s,;]*"
    r"|\bchr(?:\d{1,2}|[XYM]|MT):\d+\s*[ACGTN]+\s*>\s*[ACGTN]+"
    r"|(?i:\brs\d{3,}\b)"
    r"|(?i:\b(?:VCV|RCV|SCV)\d{6,}(?:\.\d+)?\b)"
    r"|\b(?:chr)?(?:\d{1,2}|[XYM]|MT)[:_-]\d{3,}[:_-][ACGTN]+[:_>-][ACGTN]+\b"
    r"|\bchr(?:\d{1,2}|[XYM]|MT)\s+\d{3,}\s+[ACGTN]+\s+[ACGTN]+\b"
    r"|\b(?:IVS\d+[+-]\d+|\d+)[ACGT]\s*>\s*[ACGT]\b"
    r"|\bc\.\([\d_*+-]+\)\w*"
    rf"|\b(?:{_AA3})\d{{1,5}}(?:{_AA3}|del|dup|fs\S*|Ter|\*)"
    rf"|\b(?!S\d{{2}}[A-G]\b)[{_AA1}][1-9]\d{{1,4}}(?:[{_AA1}]|\*|X|del|dup|fs\S*)\b"
)
_ZERO_WIDTH = dict.fromkeys((0x00AD, 0x200B, 0x200C, 0x200D, 0x2060, 0xFEFF), None)


class RedactionRefused(ValueError):
    """A refusal that names a code and a pointer, never a value."""

    def __init__(self, code: str, pointer: str, reason: str) -> None:
        super().__init__(f"{code} {pointer}: {reason}")
        self.code = code
        self.pointer = pointer
        self.reason = reason


@dataclass(frozen=True)
class Action:
    pointer: str
    rule: str

    def as_dict(self) -> Dict[str, str]:
        return {"pointer": self.pointer, "rule": self.rule}


@dataclass(frozen=True)
class RedactionResult:
    document: Dict[str, Any]
    actions: Tuple[Action, ...]
    level2_live: bool
    profile: str
    stamp: Dict[str, Any]

    def counts(self) -> Dict[str, int]:
        out: Dict[str, int] = {}
        for action in self.actions:
            out[action.rule] = out.get(action.rule, 0) + 1
        return dict(sorted(out.items()))

    def report(self) -> Dict[str, Any]:
        """The log as data: label and decision ids, the profile, whether level 2 was live, counts per rule and the actions (pointer and rule only)."""
        return {
            "label": self.stamp["label"],
            "choices": self.stamp["choices"],
            "profile": self.profile,
            "level2_live": self.level2_live,
            "counts": self.counts(),
            "actions": [a.as_dict() for a in self.actions],
        }


def _field(obj: Any, name: str) -> Any:
    return obj.get(name) if isinstance(obj, Mapping) else getattr(obj, name, None)


def _pointer(*parts: Any) -> str:
    return "".join("/" + str(p).replace("~", "~0").replace("/", "~1") for p in parts)


def share_attestation_from_s08(attestation: Any, on: date) -> Optional[Dict[str, Any]]:
    """The two facts the dossier core reads (``level`` and ``live``) taken from an S08 attestation by the S08 liveness rule, on day ``on``.

    ``on`` is the day the dossier is assembled, never a clock reading. A scope the table does not know gives level 0 and not live (fail closed).
    """
    if attestation is None:
        return None
    scope = _field(attestation, "scope")
    level = SCOPE_LEVEL.get(scope, 0)
    live = level > 0 and attestation_is_live(attestation, scope=scope, on=on)
    return {"level": level, "live": bool(live)}


def level2_live(share: Optional[Mapping[str, Any]]) -> bool:
    return bool(share) and int(share.get("level", 0)) >= 2 and bool(share.get("live"))


def fold_text(text: str) -> str:
    """NFKC form without zero-width characters, so that full-width letters, look-alike dots and a hidden character inside a change do not hide it."""
    return unicodedata.normalize("NFKC", text).translate(_ZERO_WIDTH)


def scrub_variant_text(text: str) -> str:
    """Replace every variant-shaped fragment (genomic, HGVS, RefSeq accession, rsID) with a fixed token. A string with one is returned folded."""
    folded = fold_text(text)
    if not _variant_shaped(folded):
        return text
    return EXTRA_VARIANT_RE.sub(VARIANT_TOKEN, HGVS_RE.sub(VARIANT_TOKEN, VARIANT_RE.sub(VARIANT_TOKEN, folded)))


def _variant_shaped(text: str) -> bool:
    text = fold_text(text)
    return bool(VARIANT_RE.search(text) or HGVS_RE.search(text) or EXTRA_VARIANT_RE.search(text))


def _scrub(node: Any, path: Tuple[Any, ...], actions: List[Action]) -> Any:
    if isinstance(node, str):
        if _variant_shaped(node):
            actions.append(Action(_pointer(*path), "variant_text_removed"))
            return scrub_variant_text(node)
        return node
    if isinstance(node, list):
        return [_scrub(item, path + (i,), actions) for i, item in enumerate(node)]
    if isinstance(node, dict):
        return {key: _scrub(value, path + (key,), actions) for key, value in node.items()}
    return node


def _evidence(rows: List[Dict[str, Any]], assumptions: Assumptions, actions: List[Action]) -> List[Dict[str, Any]]:
    kept: List[Dict[str, Any]] = []
    for index, row in enumerate(rows):
        where = _pointer("evidence", index)
        klass = row.get("licence_class")
        if klass not in ("A", "B", "C", "D"):
            actions.append(Action(where, "class_unknown_handled_as_d"))
            row = dict(row, licence_class="D")
            klass = "D"
        if klass == "D":
            if assumptions.class_d == "drop_rows":
                actions.append(Action(where, "class_d_row_dropped"))
                continue
            row = dict(row, value=None, claim=CLASS_D_CLAIM)
            actions.append(Action(where, "class_d_kept_id_link_digest"))
            if not row.get("payload_sha256"):
                actions.append(Action(where, "class_d_digest_missing"))
        elif klass == "C":
            if assumptions.class_c == "gate_out":
                actions.append(Action(where, "class_c_row_dropped"))
                continue
            if not row.get("taint"):
                row = dict(row, taint=CLASS_C_TAINT)
                actions.append(Action(where, "class_c_taint_set"))
        kept.append(row)
    return kept


def _retrieval(rows: List[Dict[str, Any]], assumptions: Assumptions, actions: List[Action]) -> List[Dict[str, Any]]:
    kept: List[Dict[str, Any]] = []
    for index, row in enumerate(rows):
        where = _pointer("retrieval", index)
        klass = row.get("licence_class")
        if klass not in ("A", "B", "C"):  # D, unknown or missing: a retrieval row of class D is not allowed, so it never stays
            actions.append(Action(where, "class_d_retrieval_row_dropped"))
            continue
        if klass == "C":
            if assumptions.class_c == "gate_out":
                actions.append(Action(where, "class_c_row_dropped"))
                continue
            if not row.get("taint"):
                row = dict(row, taint=CLASS_C_TAINT)
                actions.append(Action(where, "class_c_taint_set"))
        kept.append(row)
    return kept


def redact_input(
    document: Mapping[str, Any],
    *,
    attestation: Any = None,
    on: Optional[date] = None,
    assumptions: Assumptions = DEFAULTS,
) -> RedactionResult:
    """Return a redacted copy of one dossier input document and the log of what was done.

    ``attestation`` is the S08 attestation (a model or a mapping) or ``None``; ``on`` is the assembly day (default: the day of ``assembled_at``).
    Under ``partner_share`` the attestation in the input is replaced by the one derived from ``attestation`` (``None`` when there is none).
    """
    profile = document.get("profile")
    if profile not in PROFILES:
        raise RedactionRefused("PROFILE", "/profile", "only the profiles internal and partner_share exist; there is no public profile")
    doc = copy.deepcopy(dict(document))
    actions: List[Action] = []
    if on is None:
        stamp_day = str(doc.get("assembled_at", ""))[:10]
        try:
            on = date.fromisoformat(stamp_day)
        except ValueError:
            raise RedactionRefused("INPUT", "/assembled_at", "no assembly day to judge the attestation on") from None

    share = doc.get("share_attestation")
    if profile == "partner_share":
        derived = share_attestation_from_s08(attestation, on)
        if derived is None and share:
            actions.append(Action("/share_attestation", "attestation_without_s08_record_removed"))
        elif derived is not None:
            actions.append(Action("/share_attestation", "attestation_taken_from_s08"))
        doc["share_attestation"] = derived
        share = derived
    live = level2_live(share)

    if "evidence" in doc:
        doc["evidence"] = _evidence(list(doc["evidence"]), assumptions, actions)
    if "retrieval" in doc:
        doc["retrieval"] = _retrieval(list(doc["retrieval"]), assumptions, actions)

    if profile == "partner_share" and not live:
        summary = doc.get("case_summary")
        if isinstance(summary, dict) and summary.get("variants"):
            actions.append(Action("/case_summary/variants", "variant_rows_removed"))
            summary["variants"] = []
        for key in list(doc):
            if key != "share_attestation":
                doc[key] = _scrub(doc[key], (key,), actions)
    return RedactionResult(document=doc, actions=tuple(actions), level2_live=live, profile=str(profile), stamp=assumptions.stamp("class_c", "class_d"))


def has_variant_text(document: Any) -> bool:
    """True when any string in the document looks like a variant (the same test the dossier core's consent check applies)."""
    if isinstance(document, str):
        return _variant_shaped(document)
    if isinstance(document, list):
        return any(has_variant_text(item) for item in document)
    if isinstance(document, dict):
        return any(has_variant_text(value) for value in document.values())
    return False


__all__ = [
    "Action",
    "CLASS_C_TAINT",
    "CLASS_D_CLAIM",
    "EXTRA_VARIANT_RE",
    "PROFILES",
    "RedactionRefused",
    "RedactionResult",
    "VARIANT_TOKEN",
    "has_variant_text",
    "level2_live",
    "redact_input",
    "scrub_variant_text",
    "share_attestation_from_s08",
]
