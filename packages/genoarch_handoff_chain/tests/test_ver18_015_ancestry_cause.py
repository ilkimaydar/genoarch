"""VER18-015: a lab-declared ancestry status is refused by its own branch; the refusal carries no cause, while any other unknown word names the cause `status`.

Deleting the branch leaves the same refusal code through the fallback, so only the cause tells the two apart. The refusal itself is the conservative reading
of the open owner question (INT10-D4); this test pins what the package does today and does not choose for the owner.
"""
from __future__ import annotations

import pytest
from genoarch_handoff_chain import HandoffRefused, ancestry_for_s03


def test_a_lab_declared_ancestry_is_refused_by_its_own_branch_with_no_cause():
    with pytest.raises(HandoffRefused) as lab:
        ancestry_for_s03("DECLARED_FROM_LAB")
    assert lab.value.code == "ANCESTRY_STATUS_OWNER_DECISION" and lab.value.cause is None
    with pytest.raises(HandoffRefused) as other:
        ancestry_for_s03("SOMETHING_ELSE")
    assert other.value.code == "ANCESTRY_STATUS_OWNER_DECISION" and other.value.cause == "status"
