"""SB12-10, SB12-11 and SB12-12 leftovers: what a registry list needs besides the builder of ``genoarch_translation`` (15c).

* ``directory_report`` applies SB12-D3 (DEFAULT_ASSUMED: no partner is named, so 15c moves to release R2) and reports registries that two origins
  list under one name (SB12 section 7: listed twice, ``n_candidates`` counts rows).
* ``check_linkout`` checks a curated link-out file before it is read: an access mode needs terms read, links stay plain https without query or
  credentials or proxy hosts, no contact, person or eligibility key exists at any depth, and ids are unique (SB12-11). A person still has to read
  each registry's terms and record the date; nothing here reads a page.
* ``partner_worksheet_tsv`` prepares the list a named registry partner reads for one disease (AT-15C, SB12-12). It is a draft; it is sent to no one.

The real Orphadata expert-centre file reader is not built: the file's name, location and format are UNVERIFIED (SB12 section 3) and its use is
LICENCE-flagged, so the input stays the JSON shape of the specification's synthetic example.
"""

from __future__ import annotations

import urllib.parse
from collections import defaultdict
from datetime import date
from typing import Any, Dict, Iterator, List, Sequence, Tuple

from genoarch_translation.builders import abstention, measured
from genoarch_translation.keys import normalise_measure
from genoarch_translation.lint import FORBIDDEN_KEYS
from genoarch_translation.models import S15cOutput
from pydantic import ValidationError

from .base import Ext, unverified
from .defaults import DEFAULT_SETTINGS, DefaultLabel, DefaultSettings, label, licence_label
from .terms import TermsLedger

ORIGINS_ALL = ("ctgov_observational", "orphadata_expert_centre", "curated_link_out")
# SB12 section 4.3 step 5: no contact, person or eligibility field exists; the sibling lint list is widened by the words of that sentence
CONTACT_WORDS = frozenset({"contact", "email", "phone", "telephone", "person", "investigator", "eligibility", "principal_investigator"})
PROXY_FRAGMENT = "oc" + "lc"  # a library-proxy host name carries this fragment (identifier hygiene rule 2); written in two pieces on purpose
PARTNER_COLUMNS = ("registry_key", "name", "kind", "origin", "disease_match", "state", "link", "partner_confirms", "partner_correction")


class DirectoryReport(Ext):
    release: str
    origins_kept: List[str]
    n_rows: int
    n_distinct_names: int
    double_listed: List[List[str]]
    default_assumed: List[DefaultLabel]
    unverified: List[str]


def _double_listed(block: S15cOutput) -> Tuple[List[List[str]], int]:
    groups: Dict[str, List[Any]] = defaultdict(list)
    for row in block.rows:
        groups[normalise_measure(row.name.text)].append(row)
    pairs = [sorted(r.registry_key for r in rows) for rows in groups.values() if len({r.origin for r in rows}) > 1]
    return sorted(pairs), len(groups)


def directory_report(block: S15cOutput, settings: DefaultSettings = DEFAULT_SETTINGS) -> Tuple[S15cOutput, DirectoryReport]:
    """Apply SB12-D3 to a 15c block. With ``ctgov_observational_only`` other origins are dropped (and the block abstains when none is left)."""
    option = settings.d3_registry_partner
    kept = ("ctgov_observational",) if option == "ctgov_observational_only" else ORIGINS_ALL
    out = block
    if option == "ctgov_observational_only":
        rows = [r for r in block.rows if r.origin in kept]
        count = measured(len(rows), block.n_candidates.unit, list(block.n_candidates.prov), "derived")
        update: Dict[str, Any] = {"rows": rows, "n_candidates": count}
        if not rows:
            update.update(
                status="ABSTAINED",
                abstentions=[
                    abstention(
                        "S15C-NO_REGISTRY_FOUND",
                        disease="the disease",
                        date=block.knowledge_asof.isoformat(),
                        sources="ClinicalTrials.gov observational records",
                    )
                ],
            )
        out = S15cOutput.model_validate(block.model_copy(update=update).model_dump())
    pairs, distinct = _double_listed(out)
    report = DirectoryReport(
        release="R2" if option == "none_named_move_15c_to_r2" else "R1",
        origins_kept=list(kept),
        n_rows=len(out.rows),
        n_distinct_names=distinct,
        double_listed=pairs,
        default_assumed=[label("SB12-D3", settings), licence_label("LICENCE:orphadata_expert_centres")],
        unverified=[unverified("15c", "expert_centre_file_name_location_rhythm"), unverified("15c", "no_registry_partner_named")],
    )
    return out, report


def _keys(node: Any, pointer: str = "") -> Iterator[Tuple[str, str]]:
    if isinstance(node, dict):
        for key, value in node.items():
            yield pointer, str(key)
            yield from _keys(value, f"{pointer}/{key}")
    elif isinstance(node, list):
        for index, value in enumerate(node):
            yield from _keys(value, f"{pointer}/{index}")


def check_linkout(doc: Dict[str, Any], run_date: date) -> List[str]:
    """Findings (``<where>: <rule>``, sorted, never a value) for a curated link-out file given as a dictionary."""
    from genoarch_translation.inputs import CuratedFile

    out: List[str] = []
    for pointer, key in _keys(doc):
        if key.casefold() in CONTACT_WORDS or key.casefold() in FORBIDDEN_KEYS:
            out.append(f"{pointer or '/'}: forbidden_key")
    try:
        CuratedFile.model_validate({k: v for k, v in doc.items() if k not in ("synthetic_notice", "_label")})
    except ValidationError as error:
        out += [f"/{'/'.join(str(p) for p in e['loc'])}: schema_{e['type']}" for e in error.errors()]
    seen: set = set()
    for index, row in enumerate(doc.get("rows", [])):
        where = f"/rows/{index}"
        rid = row.get("id")
        if rid in seen:
            out.append(f"{where}: duplicate_id")
        seen.add(rid)
        access = row.get("access") or {}
        if access.get("mode", "unknown") != "unknown" and not (access.get("terms_state") == "read" and access.get("terms_read_on")):
            out.append(f"{where}: access_mode_without_terms_read")
        read_on = access.get("terms_read_on")
        if read_on and date.fromisoformat(str(read_on)) > run_date:
            out.append(f"{where}: terms_read_after_run_date")
        link = row.get("link")
        if link:
            parts = urllib.parse.urlsplit(str(link))
            host = (parts.hostname or "").lower()
            if parts.scheme != "https":
                out.append(f"{where}: link_not_https")
            if parts.query or parts.fragment or parts.username or parts.password:
                out.append(f"{where}: link_has_query_or_credentials")
            if PROXY_FRAGMENT in host:
                out.append(f"{where}: link_proxy_host")
    return sorted(set(out))


def partner_worksheet_tsv(block: S15cOutput, header_lines: Sequence[str] = ()) -> str:
    """The list for one disease as a draft a named registry partner reads (AT-15C). The last two columns are for the partner."""
    lines = list(header_lines)
    lines.append("# DRAFT for a named registry partner to read for one disease. Nothing is sent. Research use only.")
    lines.append("\t".join(PARTNER_COLUMNS))
    for row in sorted(block.rows, key=lambda r: r.registry_key):
        cells = (row.registry_key, row.name.text, row.kind, row.origin, row.disease_match, row.state, row.link or "", "", "")
        lines.append("\t".join(("'" + c if c.startswith(("=", "+", "-", "@")) else c).replace("\t", " ").replace("\n", " ") for c in cells))
    return "\n".join(lines) + "\n"


def terms_ledger_from_linkout(doc: Dict[str, Any]) -> TermsLedger:
    """The terms records a link-out file states, one per registry (state ``read`` only with its date)."""
    records = []
    for row in doc.get("rows", []):
        access = row.get("access") or {}
        read = access.get("terms_state") == "read" and access.get("terms_read_on")
        records.append(
            {
                "resource_id": f"curated:{row.get('id')}",
                "terms_state": "read" if read else "not_read",
                "terms_read_on": access.get("terms_read_on") if read else None,
                "url": row.get("link"),
            }
        )
    return TermsLedger.model_validate({"records": records})
