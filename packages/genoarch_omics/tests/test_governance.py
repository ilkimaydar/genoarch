"""Licence-class rules for reference cohorts (S07 AT8): class D content is never persisted, controlled uploads are denied, descriptors are kept."""

import pytest
from genoarch_omics import Reference, class_letter, effective_class, persistence_decision
from genoarch_resources import LicenceClass
from helpers import REFERENCE


def reference(**changes):
    return Reference.model_validate({**REFERENCE, **changes})


def test_byo_cohort_is_class_d_whatever_the_row_says():
    for claimed in ("A", "B", "C", "D"):
        assert effective_class(reference(licence_class=claimed)) == "D"


def test_at8_class_d_content_persistence_is_denied_with_licence_forbids():
    decision = persistence_decision(reference(), "content")
    assert decision.allowed is False and decision.denial is not None and decision.denial.code == "licence_forbids"
    assert decision.stored == ("id", "label", "url", "sha256", "pin")  # only these survive: S07 section 7
    assert "content" not in decision.stored


def test_descriptor_is_always_stored():
    for claimed in ("B", "D"):
        decision = persistence_decision(reference(kind="public", licence_class=claimed, published_at="2020-01-01"), "descriptor")
        assert decision.allowed and decision.denial is None and "sha256" in decision.stored


def test_controlled_uploads_are_always_denied():
    for kind in ("byo", "public"):
        decision = persistence_decision(reference(kind=kind, licence_class="B", published_at="2020-01-01"), "controlled_upload")
        assert decision.allowed is False and decision.denial.code == "licence_forbids" and decision.stored == ()


def test_open_public_matrix_may_be_kept_with_attribution_and_share_alike_carries_a_taint():
    open_b = persistence_decision(reference(kind="public", licence_class="B", published_at="2020-01-01"), "content")
    assert open_b.allowed and open_b.attribution_required and open_b.taint is None and "content" in open_b.stored
    share_alike = persistence_decision(reference(kind="public", licence_class="C", published_at="2020-01-01"), "content")
    assert share_alike.allowed and share_alike.taint == "C" and not share_alike.attribution_required
    open_a = persistence_decision(reference(kind="public", licence_class="A", published_at="2020-01-01"), "content")
    assert open_a.allowed and open_a.taint is None


def test_class_letters_come_from_the_resources_package():
    assert class_letter(LicenceClass.OPEN_CC_BY) == "B"
    for letter in ("A", "B", "C", "D", "U"):
        assert class_letter(letter) == letter
    with pytest.raises(ValueError):
        class_letter("not a class")
