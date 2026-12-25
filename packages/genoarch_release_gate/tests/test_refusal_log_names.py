"""VER20-16 and VER27-003: a refusal event names a model by its own text only when the name is already registered (or is the package's own first-entry
name); every other refused name, identifier-shaped or not, and every date that is not YYYY-MM-DD is logged as a digest, never as text."""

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


def test_a_registered_identifier_shaped_name_is_logged_by_name_and_an_unregistered_one_is_not():
    reg = ModelRegistry()
    with pytest.raises(RegistryError):
        reg.register("idx", "main", licence(), lineage(), "2026-12-25")
    with pytest.raises(RegistryError):
        reg.rollback("other-model.v2", "2026-12-25")
    assert refusal_names(reg) == [with_prefix(digest("idx")), with_prefix(digest("other-model.v2"))]
    reg.register("idx", SHA, licence(), lineage(), "2026-12-25")
    assert [e["name"] for e in reg.events if e["kind"] == "register"] == ["idx"]


# ---- VER27-003: the name-shaped text and the date fragment (the part of VER20-16 that the first fix left open) -----------------------------------------
NAME_SHAPED_TEXT = ["JaneRoe", "Jane.Roe-1980", "CANARYQZ7", "Smith-John-1975"]


@pytest.mark.parametrize("name", NAME_SHAPED_TEXT)
def test_a_name_shaped_refused_name_that_is_not_registered_is_logged_as_a_digest(name):
    reg = ModelRegistry()
    with pytest.raises(RegistryError):
        reg.register(name, "main", licence(), lineage(), "2026-12-25")
    with pytest.raises(RegistryError):
        reg.promote(name, 1, GOOD, toy_record(), "2026-12-25")
    with pytest.raises(RegistryError):
        reg.rollback(name, "2026-12-25")
    assert refusal_names(reg) == [with_prefix(digest(name))] * 3
    assert name not in str(reg.events)


def test_a_registered_name_is_still_logged_by_name_in_a_refusal():
    reg = ModelRegistry()
    reg.register("idx", SHA, licence(), lineage(), "2026-12-25")
    with pytest.raises(RegistryError) as info:
        reg.register("idx", SHA, licence(), lineage(), "2026-12-26")
    assert info.value.code == "DUPLICATE_REVISION"
    with pytest.raises(RegistryError) as info:
        reg.promote("idx", 9, GOOD, toy_record(), "2026-12-26")
    assert info.value.code == "UNKNOWN_VERSION"
    assert refusal_names(reg) == ["idx", "idx"]


def test_the_package_own_first_entry_name_is_logged_by_name_when_the_registry_is_not_empty():
    from genoarch_release_gate import FIRST_ENTRY_NAME, seed_first_entry

    reg = ModelRegistry()
    reg.register("idx", SHA, licence(), lineage(), "2026-12-25")
    with pytest.raises(RegistryError) as info:
        seed_first_entry(reg, "%040x" % 2, licence(), "EVAL-RUN-002", "2026-12-26")
    assert info.value.code == "NOT_FIRST_ENTRY"
    assert refusal_names(reg) == [FIRST_ENTRY_NAME]


@pytest.mark.parametrize("when", ["take 5 mg daily " + CANARY, CANARY, "Jane Roe 1980-01-01", "2026-12-25 " + CANARY, "", None, 20261225])
def test_a_registered_on_that_is_not_a_date_is_not_kept_in_the_refusal_event(when):
    reg = ModelRegistry()
    with pytest.raises(RegistryError) as info:
        reg.register("idx", "main", licence(), lineage(), when)
    assert info.value.code == "REVISION_NOT_PINNED"
    assert [e["on"] for e in reg.events] == [with_prefix(digest(str(when)))]
    assert CANARY not in str(reg.events) and "Jane" not in str(reg.events)


@pytest.mark.parametrize("when", ["take 5 mg daily " + CANARY, "Jane Roe 1980-01-01"])
def test_a_promoted_on_and_a_rolled_back_on_that_are_not_dates_are_not_kept_in_a_refusal_event(when):
    reg = ModelRegistry()
    with pytest.raises(RegistryError):
        reg.promote("idx", 1, GOOD, toy_record(), when)
    with pytest.raises(RegistryError):
        reg.rollback("idx", when)
    assert [e["on"] for e in reg.events] == [with_prefix(digest(when))] * 2
    assert CANARY not in str(reg.events) and "Jane" not in str(reg.events)


def test_a_date_shaped_registered_on_is_still_logged_as_the_date():
    reg = ModelRegistry()
    with pytest.raises(RegistryError):
        reg.register("idx", "main", licence(), lineage(), "2026-12-25")
    with pytest.raises(RegistryError):
        reg.rollback("idx", "2026-12-26")
    assert [e["on"] for e in reg.events] == ["2026-12-25", "2026-12-26"]
