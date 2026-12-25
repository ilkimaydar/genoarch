"""SB7-06: metadata checklists for EGA, dbGaP and DECIPHER (SB7 section 3, section 4 8d, check D6; backlog row 06, flags OWNER D1 and LICENCE). Built
under DEFAULT_ASSUMED SB7-D1.

No archive's terms or form were read here (UNVERIFIED). A checklist therefore holds only what the specification itself states about each archive, each fact with
its section, and steps that all belong to a person. The first step is always to read the archive's terms. The metadata field list of each archive is
left empty and
marked UNVERIFIED: this module does not guess a form. No data file is produced or accepted: a genotype-like file name is refused for the
controlled-access archives.

Under the SB7-D1 default (ClinVar only at R1) an archive checklist is built only when a person has recorded that they read that archive's terms; the
other value of the
setting builds all three. Nothing is submitted, nothing is fetched.
"""

from __future__ import annotations

from typing import Any, Dict, List, Mapping, Sequence

from genoarch_routing.common import RoutingError
from genoarch_routing.deposit import CONTROLLED_TARGETS, refuses_genotype_files

from .common_ext import ext_output
from .settings import DEFAULT_TARGETS, TargetPolicy

ARCHIVES: Dict[str, Dict[str, Any]] = {
    "ega_metadata": {
        "archive": "EGA",
        "facts": [("Access to the data is controlled, through an access committee.", "SB7 section 3 (EGA row, read by G01-049 as cited there)")],
    },
    "dbgap_metadata": {
        "archive": "NIH genomic data sharing and dbGaP",
        "facts": [("Access to the data is controlled, through an access committee.", "SB7 section 3 (NIH page, read by G01-049 as cited there)")],
    },
    "decipher_checklist": {
        "archive": "DECIPHER",
        "facts": [
            ("The data-sharing page is a link-out; only its title was read.", "SB7 section 3 (DECIPHER row)"),
            ("The terms document is not machine-readable.", "SB7 section 3 (DECIPHER row, A4)"),
        ],
    },
}
FIELDS_STATUS = "UNVERIFIED: the archive's own form was not read, so no field list is given here."


def _steps(target: str) -> List[Dict[str, str]]:
    steps = ["Read the archive's terms and record the outcome. Until then the terms are UNVERIFIED."]
    if target in CONTROLLED_TARGETS:
        steps.append("Confirm with the archive how its access committee works and who may submit for your project.")
        steps.append("Prepare metadata only. Attach no genotype file.")
    steps.append("Compare your metadata with the archive's current form, field by field.")
    steps.append("Submit through the archive's own portal.")
    return [{"step": step, "owner": "person", "state": "needs_person"} for step in steps]


def check_files(target: str, names: Sequence[str]) -> Dict[str, Any]:
    """Check D6: genotype-like file names are refused for EGA and dbGaP. Returns `{"refused": bool}`; the names are never echoed."""
    if target not in ARCHIVES:
        raise RoutingError("target is not an archive checklist target")
    return {"refused": refuses_genotype_files(target, names)}


def build_checklists(terms_read_by_person: Mapping[str, bool], *, policy: TargetPolicy = DEFAULT_TARGETS) -> Dict[str, Any]:
    """The archive checklists as a sealed output. `terms_read_by_person` maps a target name to whether a person recorded reading that archive's terms.

    Under `clinvar_only` an archive without that record is held back with the reason `terms_not_read_by_person`; under `all_archives` all three are built.
    When none is built the output is SKIPPED, with the list of what was held.
    """
    unknown = sorted(set(terms_read_by_person) - set(ARCHIVES))
    if unknown:
        raise RoutingError("terms_read_by_person names a target that is not an archive checklist target")
    built: List[Dict[str, Any]] = []
    held: List[Dict[str, str]] = []
    for target in sorted(ARCHIVES):
        if policy.targets == "clinvar_only" and not terms_read_by_person.get(target, False):
            held.append({"target": target, "reason": "terms_not_read_by_person"})
            continue
        row = ARCHIVES[target]
        built.append(
            {
                "target": target,
                "archive": row["archive"],
                "facts": [{"text": text, "source": source} for text, source in row["facts"]],
                "metadata_fields": [],
                "fields_status": FIELDS_STATUS,
                "terms": "recorded_by_person" if terms_read_by_person.get(target, False) else "UNVERIFIED",
                "steps": _steps(target),
                "data_files": 0,
                "submitted": False,
            }
        )
    status = "ANSWERED" if built else "SKIPPED"
    return ext_output(status, [policy.note("SB7-06")], checklists=built, held=held)
