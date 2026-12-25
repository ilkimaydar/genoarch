"""Step 8d: the data submission DRAFT package (SB7 section 4 8d, tasks SB7-02, SB7-03 (placeholder template only), SB7-04 (offline gates), SB7-05).

The platform never submits. This module builds a draft table from signed-off classifications, a checklist whose every step belongs to a person, a
held-back list and a loss manifest, and says `submitted: false`. Classification strings are copied byte for byte from an active human sign-off; no
function here computes a class. No function here opens a connection.

NOT BUILT (flags in SB7 section 10): the real archive templates (SB7-01, LICENCE and OWNER D1: the column names below are PLACEHOLDERS, not any
archive's template, and the template pin says UNVERIFIED), EGA, dbGaP and DECIPHER metadata checklists (SB7-06, R2), the SF3 `assess` call (needs a
reference corpus; see PATCH_NOTES).
"""

from __future__ import annotations

import hashlib
import re
from datetime import date, datetime
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from genoarch_interop import A10_HGVS_G_PATTERN, gate_hgvs
from genoarch_schema import sha256_hex

from .common import RoutingError, envelope, make_abstention, seal
from .consent import attestation_is_live, gate_allows

TARGETS = ("clinvar_table", "ega_metadata", "dbgap_metadata", "decipher_checklist")
CONTROLLED_TARGETS = ("ega_metadata", "dbgap_metadata")  # controlled access: metadata only (SB7 section 4 8d, G01-049 as cited there)
GENOTYPE_FILE = re.compile(r"\.(vcf|bam|cram|fastq|bed)(\.gz)?$")  # SB7 check D6
_A10_HGVS = re.compile(A10_HGVS_G_PATTERN)
CHECKLIST_STEPS = (
    "Confirm the archive account and submitter organization",
    "Read the archive terms for this use and record the outcome",
    "Compare the draft with the archive's current template",
    "Submit through the archive's own portal",
)  # wording from the SB7 synthetic example (8d_output.synthetic.json); every step is a person's
BASE_LOSS_MANIFEST = ("case id", "free text", "dates", "reviewer identity", "genotype files", "phenotype terms")  # SB7 check D7 and the example

PLACEHOLDER_TEMPLATE: Dict[str, Any] = {
    "name": "8d_clinvar_draft.synthetic.tsv",
    "header_comment": "# SYNTHETIC. Column names are placeholders, NOT any archive's template (template UNVERIFIED).",
    "pin": {"pin_id": 90, "resource": "archive_template_placeholder", "version_label": "UNVERIFIED", "published_at": "2026-12-23", "date_quality": "observed"},
    "columns": [
        {"name": "row", "source": "row_number"},
        {"name": "gene_symbol", "source": "item.gene_symbol"},
        {"name": "variant_hgvsg", "source": "item.variant"},
        {"name": "condition_mondo", "source": "item.condition.mondo"},
        {"name": "allele_origin", "source": "item.allele_origin"},
        {"name": "classification_as_signed", "source": "signoff.acmg_class"},
    ],
}
MAPPED_ITEM_FIELDS = ("gene_symbol", "variant", "condition", "allele_origin")


def refuses_genotype_files(target: str, names: Sequence[str]) -> bool:
    """True when a controlled-access target (EGA, dbGaP) is given a genotype-like file name: such targets take metadata only (check D6)."""
    return target in CONTROLLED_TARGETS and any(GENOTYPE_FILE.search(name) for name in names)


def check_hgvsg(text: Any) -> Dict[str, Any]:
    """The HGVS genomic check for a deposit item: the A10 `HgvsG` pattern (S08 section 2) or a keyed `NC_` accession (genoarch_interop gate).

    SPEC CONFLICT: the S08 and SB7 examples use short contig forms such as `7:g.1000200G>A`, which `genoarch_interop.gate_hgvs` refuses because no
    accession fixes the build. Both are accepted here and the rule that accepted the text is named, so a person sees which one it was.
    """
    if not isinstance(text, str) or not text:
        return {"ok": False, "rule": None}
    if _A10_HGVS.match(text):
        return {"ok": True, "rule": "a10_pattern"}
    if gate_hgvs(text).status == "keyed":
        return {"ok": True, "rule": "interop_gate"}
    return {"ok": False, "rule": None}


def _active_human(signoff: Mapping[str, Any]) -> bool:
    return signoff.get("status") == "active" and signoff.get("actor_type") == "human_session"


def _item_name(item: Mapping[str, Any]) -> str:
    return str(item.get("gene_symbol", "")) + " " + str(item.get("variant", ""))


def _cell(item: Mapping[str, Any], signoff: Mapping[str, Any], source: str, row_number: int) -> str:
    if source == "row_number":
        return str(row_number)
    if source == "item.condition.mondo":
        return str((item.get("condition") or {}).get("mondo", ""))
    if source == "item.allele_origin":
        return str(item.get("allele_origin") or "unknown")
    if source.startswith("item."):
        return str(item.get(source[5:], ""))
    if source == "signoff.acmg_class":
        return str(signoff["acmg_class"])
    raise RoutingError("the template names a source this writer does not know")


def render_table(template: Mapping[str, Any], rows: Sequence[Tuple[Mapping[str, Any], Mapping[str, Any]]]) -> bytes:
    """The draft table as UTF-8 bytes: the template's comment line, a header row, one tab-separated row per released item, LF line ends."""
    columns = template["columns"]
    lines = [template["header_comment"], "\t".join(c["name"] for c in columns)]
    for number, (item, signoff) in enumerate(rows, start=1):
        cells = [_cell(item, signoff, c["source"], number) for c in columns]
        if any(("\t" in cell or "\n" in cell) for cell in cells):
            raise RoutingError("a field holds a tab or a line break, which the table cannot carry")
        lines.append("\t".join(cells))
    return ("\n".join(lines) + "\n").encode("utf-8")


def scan_canaries(blobs: Mapping[str, bytes], canaries: Sequence[str]) -> List[str]:
    """Names of the files that contain any canary string (check D3). Returns file names only, never the matched text."""
    return sorted(name for name, data in blobs.items() if any(canary.encode("utf-8") in data for canary in canaries if canary))


def build_deposit_package(
    inp: Mapping[str, Any],
    *,
    on: date,
    template: Mapping[str, Any] = PLACEHOLDER_TEMPLATE,
    gov_decision: Optional[Mapping[str, Any]] = None,
    cascade_status: str = "ANSWERED",
) -> Dict[str, Any]:
    """Build the draft package, or refuse. Returns `{"output": <sealed envelope>, "files": {name: bytes}}`; `files` is empty on a refusal.

    Order of checks: the target (only `clinvar_table` is built at R1), a live `repository_deposit` attestation on day `on` (else DENIED), the optional
    governance decision from `consent.gov_export_decision` (a `needs_human` or `deny` verdict also stops the build), then per item: an active
    human sign-off whose subject matches the item, and a valid HGVS genomic string. Items that fail are held back with a reason and never written.
    """
    target = inp.get("target")
    if target not in TARGETS:
        raise RoutingError("target is not one of the four deposit targets")
    items = inp.get("items")
    if not isinstance(items, list):
        raise RoutingError("items must be a list")
    signoffs = {s.get("signoff_id"): s for s in inp.get("signoffs", []) if isinstance(s, Mapping)}
    if target != "clinvar_table":
        out = seal(envelope("SKIPPED", cascade_status=cascade_status, package=None, target_note="R2 target: not built here (SB7-06; LICENCE, OWNER D1)"))
        return {"output": out, "files": {}}
    if not attestation_is_live(inp.get("consent"), scope="repository_deposit", on=on):
        out = seal(envelope("DENIED", cascade_status=cascade_status, abstention=make_abstention("consent_missing", {"live_attestations": 0}), package=None))
        return {"output": out, "files": {}}
    if gov_decision is not None and not gate_allows(gov_decision):
        statistic = {"live_attestations": 0, "gate_stopped": 1}
        out = seal(envelope("DENIED", cascade_status=cascade_status, abstention=make_abstention("consent_missing", statistic), package=None))
        return {"output": out, "files": {}}
    released: List[Tuple[Mapping[str, Any], Mapping[str, Any]]] = []
    held: List[Dict[str, str]] = []
    unsigned = 0
    for item in items:
        signoff = signoffs.get(item.get("signoff_id")) if item.get("signoff_id") else None
        if signoff is None or not _active_human(signoff) or signoff.get("subject") != _item_name(item):
            held.append({"item": _item_name(item), "reason": "signoff_missing"})
            unsigned += 1
        elif not check_hgvsg(item.get("variant"))["ok"]:
            held.append({"item": _item_name(item), "reason": "hgvsg_invalid"})  # IMP29 reason: SB7 lists only signoff_missing
        else:
            released.append((item, signoff))
    if not released:
        out = seal(
            envelope(
                "ABSTAINED",
                cascade_status=cascade_status,
                abstention=make_abstention("signoff_missing", {"unsigned": unsigned}, n=unsigned),
                package=None,
                held_back=held,
            )
        )
        return {"output": out, "files": {}}
    table = render_table(template, released)
    leaked = [
        value for value in (inp.get("case_id"), inp.get("run_id"), inp.get("spec_hash"), inp.get("submitter_label")) if value and value.encode("utf-8") in table
    ]
    if leaked:
        raise RoutingError("the draft table would carry an identifier of the case or run; nothing was written")
    name = template["name"]
    files = [{"name": name, "rows": len(released), "sha256": "sha256:" + hashlib.sha256(table).hexdigest()}]
    unmapped = sorted({field for item in items for field in item if field not in MAPPED_ITEM_FIELDS and field != "signoff_id"})
    package = {
        "package_id": "pkg_" + sha256_hex({"target": target, "files": files})[:8],
        "target": target,
        "template_pin": template["pin"]["pin_id"],
        "files": files,
        "held_back": held,
        "checklist": [{"step": step, "owner": "person", "state": "needs_person"} for step in CHECKLIST_STEPS],
        "loss_manifest": list(BASE_LOSS_MANIFEST) + ["unmapped item field: " + field for field in unmapped],
        "classification_source": "signoff",
        "submitted": False,
    }
    out = seal(envelope("ANSWERED", cascade_status=cascade_status, package=package, pins=[template["pin"]]))
    return {"output": out, "files": {name: table}}


def package_state(
    package: Mapping[str, Any], *, attestation: Any, signoffs: Sequence[Mapping[str, Any]], released_signoff_ids: Sequence[str], on: date
) -> Dict[str, Any]:
    """Whether a built package is still valid on day `on` (SB7 section 7): an expired or revoked attestation, or a withdrawn sign-off, invalidates it.

    Returns `{"state": "valid"|"invalidated", "reason": None|"attestation"|"signoff_withdrawn", "download_blocked": bool}`.
    """
    if package.get("submitted") is not False:
        raise RoutingError("a package that says it was submitted is outside this module")
    if not attestation_is_live(attestation, scope="repository_deposit", on=on):
        return {"state": "invalidated", "reason": "attestation", "download_blocked": True}
    by_id = {s.get("signoff_id"): s for s in signoffs}
    for signoff_id in released_signoff_ids:
        if signoff_id not in by_id or not _active_human(by_id[signoff_id]):
            return {"state": "invalidated", "reason": "signoff_withdrawn", "download_blocked": True}
    return {"state": "valid", "reason": None, "download_blocked": False}


def parse_day(value: Any) -> date:
    """A `date` from a date or an ISO date or timestamp string (the caller's own value; this module never reads a clock)."""
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value)[:10])
