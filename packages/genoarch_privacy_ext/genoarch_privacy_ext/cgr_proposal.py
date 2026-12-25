"""The proposal that F3 makes to F1's governance record (SF3 task F3-01; D-SF3-2; audit rows G03-001 and G03-002).

F3 reads the F1 governance record only through a projection, and asks for one addition, `reid_tau`, the case's limit on the re-identification score.
SF3 section 2:
`reid_tau` is "F3's proposed addition"; section 10, D-SF3-2 option (a): an enum of 0.02, 0.05 and 0.10 on the record, default 0.05, which "needs
`cgr` 1.1, as F1's
schema is closed"; tightening applies at once and loosening needs a live attestation (F1). The owner has not decided, so this is the recommended
default, labelled
DEFAULT_ASSUMED with the decision id. Nothing here edits F1's schema or any package: the proposal is data, and `docs/impl/IMP56/PATCH_NOTES.md` says what an
integration step would change.

`reader_row` is one row of F1's table of which stage reads which field (SF3 section 3, first row). `projection_conflicts` compares the projection that
`genoarch_privacy` validates with the one `genoarch_gov.project` returns, because IMP15 found that the F1 projections differ (SF1 reference, IMP14
`StageView`, SF3 example).
"""

from __future__ import annotations

from typing import Any

import genoarch_gov as gov
from genoarch_privacy import TAU_CHOICES, TAU_DEFAULT
from genoarch_privacy.models import GovProjection

from ._common import assumption_stamp

CGR_VERSION_CURRENT = "1.0"  # SF3 section 2: "CGR `cgr/1.0`, read 2026-12-23"
CGR_VERSION_PROPOSED = "1.1"  # SF3 D-SF3-2 (a)
F3_READS = ("data_class", "deid_method", "egress_ceiling", "processors_allowed", "generative_model_use", "contains", "deployment_kind")  # SF3 section 3, F1 row


def reader_row() -> dict[str, Any]:
    """The row F3 asks F1 to list: the fields F3 reads, and the one it proposes to add."""
    return {
        "stage": "F3",
        "reads": list(F3_READS),
        "proposed_addition": "reid_tau",
        "cgr_current": CGR_VERSION_CURRENT,
        "cgr_proposed": CGR_VERSION_PROPOSED,
        "status": "PROPOSED_NOT_IN_CGR_1_0",
        "assumed": assumption_stamp("D-SF3-2"),
    }


def cgr_delta() -> dict[str, Any]:
    """The proposed change to the record: one optional enum field. The default is the value in `genoarch_privacy.TAU_DEFAULT`; the enum is `TAU_CHOICES`."""
    return {
        "from": CGR_VERSION_CURRENT,
        "to": CGR_VERSION_PROPOSED,
        "add": {"reid_tau": {"type": "enum", "values": list(TAU_CHOICES), "default": TAU_DEFAULT}},
        "rules": ["tightening applies at once", "loosening needs a live attestation (F1)"],
        "status": "PROPOSED_NOT_IN_CGR_1_0",
        "assumed": assumption_stamp("D-SF3-2"),
    }


def projection_conflicts() -> dict[str, list[str]]:
    """Field names of the projection `genoarch_privacy` validates against those of `genoarch_gov.project` (the stage-facing view): common, only here,
    only there."""
    mine, theirs = set(GovProjection.model_fields), set(gov.PROJECTION_FIELDS)
    return {"common": sorted(mine & theirs), "only_in_privacy_projection": sorted(mine - theirs), "only_in_gov_stage_view": sorted(theirs - mine)}
