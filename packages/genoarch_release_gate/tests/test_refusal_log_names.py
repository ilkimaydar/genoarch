"""VER20-16: a refusal event names a model only by an identifier-shaped name; any other refused name is logged as a digest, never as text."""

from __future__ import annotations

import pytest
from genoarch_qa.models import GoldenDiff
from genoarch_release_gate import GoldenAcceptance, LicenceRow, Lineage, ModelRegistry, RegistryError
from genoarch_release_gate.hashing import digest, with_prefix

from ._helpers import toy_record

CANARY = "CANARYQZ7"
SHA = "%040x" % 1
GOOD = GoldenAcceptance(GoldenDiff(identical=3, changed_attributed=0, changed_unattributed=0))


def licence():
    return LicenceRow(resource_id="L02B-SYNTH-01", licence_class="OPEN_CC_BY", note="synthetic fixture row")


def lineage():
    return Lineage(evaluation_run_id="EVAL-RUN-001", leakage_record_id="TOY-001")


def refusal_names(reg):
    return [e["name"] for e in reg.events if e["kind"] == "refusal"]


@pytest.mark.parametrize("name", ["take 5 mg daily " + CANARY, CANARY + " with a space", "x" * 65 + CANARY, "a/b " + CANARY, "", None, 5])
def test_a_refused_name_that_is_not_identifier_shaped_is_logged_as_a_digest(name):
    reg = ModelRegistry()
    with pytest.raises(RegistryError) as info:
        reg.register(name, "main", licence(), lineage(), "2026-12-25")
    assert info.value.code == "REVISION_NOT_PINNED"
    assert refusal_names(reg) == [with_prefix(digest(str(name)))]
    assert CANARY not in str(reg.events) and CANARY not in str(info.value)


def test_an_unknown_name_of_free_text_is_logged_as_a_digest_for_every_action():
    reg = ModelRegistry()
    text = "take 5 mg daily " + CANARY
    for call in (lambda: reg.promote(text, 1, GOOD, toy_record(), "2026-12-25"), lambda: reg.rollback(text, "2026-12-25")):
        with pytest.raises(RegistryError) as info:
            call()
        assert info.value.code == "UNKNOWN_MODEL"
    assert refusal_names(reg) == [with_prefix(digest(text))] * 2 and CANARY not in str(reg.events)


def test_an_identifier_shaped_name_is_still_logged_by_name():
    reg = ModelRegistry()
    with pytest.raises(RegistryError):
        reg.register("idx", "main", licence(), lineage(), "2026-12-25")
    with pytest.raises(RegistryError):
        reg.rollback("other-model.v2", "2026-12-25")
    assert refusal_names(reg) == ["idx", "other-model.v2"]
    reg.register("idx", SHA, licence(), lineage(), "2026-12-25")
    assert [e["name"] for e in reg.events if e["kind"] == "register"] == ["idx"]
