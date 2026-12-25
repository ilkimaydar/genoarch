"""Case views and demo-case identifiers (IFC02 adapters AD15 and AD24; themes TH02, TH24; rows IF02-010, IF02-079, IF02-080, IF02-081, IF02-092, IF02-127,
IF02-128, IF02-129).

The board shows a read-only view of `genoarch_schema.CaseSpec`. The demo cases of SL11 are written in the v1.0 shape with a hash over the whole v1.0 case
spec; the shipped
conversion `DemoCase.to_case_spec_v2` (built in an earlier round) is used as it is. This module adds only what the sketches ask on top: the board view with
the one
`spec_hash` that `CaseSpec` computes, the demo's own hash kept under another name (the two never agree, IF02-128), and the demo id split into a minted case
id and a label.
"""

from __future__ import annotations

import re
from typing import Any

from genoarch_schema import CaseSpec
from genoarch_training import DemoCase

from .codes import HandoffRefusal
from .picks import default_assumed

DEMO_ID = re.compile(r"^SYNTH-[0-9]{4}$")


def case_view(spec: CaseSpec) -> dict[str, Any]:
    """The board's read-only view of a CaseSpec: present and absent phenotypes, the assembly and the one spec hash the model computes."""
    return {
        "present_phenotypes": list(spec.present_phenotypes),
        "absent_phenotypes": list(spec.absent_phenotypes),
        "assembly": spec.assembly,
        "spec_hash": spec.spec_hash(),
    }


@default_assumed("TH02", "TH24")
def demo_case_view(demo: DemoCase, created_year: int = 2026) -> dict[str, Any]:
    """A demo case as a CaseSpec and its board view. DEFAULT_ASSUMED TH02, TH24.

    The result holds `case_spec` (the shared model), `view` (`case_view`), `demo_spec_hash` (the demo's own hash over the v1.0 spec, a different value that
    is never
    called `spec_hash`), `label` (the demo id, kept as a label) and `ids` (the minted case id). A demo that the shared model cannot hold raises `HR-DEMO-CASE`.
    """
    try:
        spec = demo.to_case_spec_v2(created_year)
    except ValueError:
        raise HandoffRefusal("HR-DEMO-CASE") from None
    view = case_view(spec)
    return {"case_spec": spec, "view": view, "demo_spec_hash": demo.spec_hash, "label": demo.case_id, "ids": {"case_id": spec.case_id}}


def demo_label_to_case_id(label: str) -> str:
    """The case id minted from a demo label (`SYNTH-0001` gives `case_synth0001`), by the same rule as `DemoCase.to_case_spec_v2`. Any other label is
    `HR-ID-FORM`."""
    if not isinstance(label, str) or not DEMO_ID.match(label):
        raise HandoffRefusal("HR-ID-FORM")
    return "case_" + "".join(c for c in label.lower() if c.isalnum()).ljust(8, "0")


__all__ = ["DEMO_ID", "case_view", "demo_case_view", "demo_label_to_case_id"]
