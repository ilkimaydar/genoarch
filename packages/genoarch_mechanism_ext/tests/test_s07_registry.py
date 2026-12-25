"""S07 task 3: the reference-resource registry, its gate and the declaration decorator."""

from __future__ import annotations

from datetime import date

import pytest
from genoarch_mechanism_ext import ASSUMED, REGISTRY, ResourceRefused, check_reference, reference_resource, registry_class
from genoarch_mechanism_ext.s07_metabolite import non_rna_reference
from genoarch_mechanism_ext.s07_registry import TOOL_LICENCES, attribution_status, denial_for
from genoarch_omics import Reference

AS_OF = date(2026, 12, 23)


def ref(letter="D", kind="public", n=60):
    return non_rna_reference(kind, n, "SYNTHETIC", letter, "synthetic_tissue")


@pytest.mark.parametrize(
    "resource, letter, code",
    [
        ("hmdb", "D", "RESOURCE_EXCLUDED"),
        ("gtex_individual", "D", "CONTROLLED_NOT_INGESTED"),
        ("gtex_summaries", "A", "CLASS_CLAIM_TOO_OPEN"),
        ("gtex_summaries", "C", "CLASS_CLAIM_TOO_OPEN"),
        ("pride", "D", "NO_DATABLE_PIN"),
        ("zenodo_4646823", "A", "CLASS_CLAIM_TOO_OPEN"),
    ],
)
def test_each_gate_rule_refuses_with_its_code(resource, letter, code):
    with pytest.raises(ResourceRefused) as err:
        check_reference(resource, ref(letter), AS_OF)
    assert err.value.code == code


def test_a_published_after_as_of_reference_is_refused():
    with pytest.raises(ResourceRefused) as err:
        check_reference("zenodo_4646823", ref("B"), date(2020, 1, 1))
    assert err.value.code == "PUBLISHED_AFTER_ASOF"


def test_own_rows_are_not_a_public_reference():
    with pytest.raises(ResourceRefused) as err:
        check_reference("byo_rows", ref("D", kind="public"), AS_OF)
    assert err.value.code == "KIND_MISMATCH"


def test_a_byo_reference_may_hold_a_more_open_class_than_the_row():
    assert check_reference("byo_rows", ref("A", kind="byo"), AS_OF).effective_class in ("A", "D")


def test_an_open_reference_with_a_datable_pin_is_accepted_with_attribution():
    decision = check_reference("zenodo_4646823", ref("B"), AS_OF)
    assert decision.allowed and decision.effective_class == "B" and decision.attribution_required


def test_terms_unread_blocks_under_option_b_and_excludes_under_option_c():
    for letter in ("B", "C"):
        with pytest.raises(ResourceRefused) as err:
            check_reference("pride", ref("D"), None, ASSUMED.with_option("OD-031", letter))
        assert err.value.code == "TERMS_UNREAD"


def test_unread_source_is_class_d_under_the_default():
    cls = registry_class("pride")
    assert cls.licence_class == "D" and cls.blocked is None and cls.class_source == "DEFAULT_ASSUMED:OD-031"


def test_a_human_recorded_class_wins():
    cls = registry_class("pride", human_class="B")
    assert cls.licence_class == "B" and cls.class_source == "human_read"


def test_unknown_resource_ids_raise_key_error():
    with pytest.raises(KeyError):
        registry_class("not_a_resource")


def test_the_registry_covers_the_rows_of_section_3():
    assert {
        "byo_rows",
        "zenodo_4646823",
        "zenodo_4646827",
        "recount3_monorail",
        "gtex_individual",
        "gtex_summaries",
        "pride",
        "metabolights",
        "metabolomics_workbench",
        "chebi",
        "reactome",
        "rhea",
        "hmdb",
        "hpa",
    } <= set(REGISTRY)


def test_hpa_is_disputed_and_carries_the_od017_label():
    assert registry_class("hpa").labels and REGISTRY["hpa"].status == "DISPUTED"


def test_tool_licences_mark_protrider_unverified_and_the_others_mit():
    assert TOOL_LICENCES["PROTRIDER"][0] == "UNVERIFIED"
    assert all(TOOL_LICENCES[name][0] == "MIT" for name in ("OUTRIDER", "FRASER", "DROP"))


def test_denial_for_uses_licence_forbids_and_stays_within_the_detail_limit():
    try:
        check_reference("hmdb", ref("D"), AS_OF)
    except ResourceRefused as exc:
        denial = denial_for(exc)
    assert denial.code == "licence_forbids" and "RESOURCE_EXCLUDED" in denial.detail and len(denial.detail) <= 300


def test_the_decorator_declares_resources_and_enforces_the_gate():
    @reference_resource("zenodo_4646823")
    def use(*, reference: Reference, as_of=None, settings=ASSUMED):
        return "ok"

    assert use(reference=ref("B"), as_of=AS_OF) == "ok"
    with pytest.raises(ResourceRefused):
        use(reference=ref("A"), as_of=AS_OF)
    assert use.__genoarch_resources__ == ("zenodo_4646823",)


def test_the_decorator_refuses_an_unknown_id_when_applied():
    with pytest.raises(KeyError):
        reference_resource("nope")


def test_attribution_status_lists_missing_text_and_invents_none():
    status = attribution_status(["zenodo_4646823", "reactome"], {"reactome": "SYNTHETIC text"})
    assert status["rendered"] == {"reactome": "SYNTHETIC text"} and "complete" in status
