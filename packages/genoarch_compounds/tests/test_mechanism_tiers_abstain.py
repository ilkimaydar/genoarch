"""Direction table, mechanism and Drugs@FDA handling, tiers and order, the template registry and abstention with reasons (S11 M2, M3, sections 4 and 5)."""

import hashlib
import re

import pytest
from genoarch_compounds import action_direction, direction_match, finite_sample_term, s11_abstention, tier_for, vocab
from genoarch_compounds.abstain import choose_code, resolves_with
from genoarch_compounds.mechanism import STATUS_NOT_ASOF, fda_by_compound, is_weak, mechanisms_by_compound, needs_existing_compound, us_status
from genoarch_compounds.models import DrugsFdaRecord, MechanismRow, S11Abstention
from genoarch_compounds.scope import lint
from genoarch_compounds.tiers import guarantee_for
from pydantic import ValidationError

from .helpers import run_one


def mech(compound="SYN-A", action="INHIBITOR", phase=4, refs=("PMID:1",), cls="C", **extra):
    return MechanismRow.model_validate(
        dict(compound=compound, action_type=action, max_phase=phase, mechanism_refs=list(refs), licence_class=cls, pin="SYN-1", **extra)
    )


@pytest.mark.parametrize(
    "action,moves",
    [
        ("INHIBITOR", "decrease"),
        ("ANTAGONIST", "decrease"),
        ("BLOCKER", "decrease"),
        ("NEGATIVE ALLOSTERIC MODULATOR", "decrease"),
        ("INVERSE AGONIST", "decrease"),
        ("AGONIST", "increase"),
        ("ACTIVATOR", "increase"),
        ("POSITIVE ALLOSTERIC MODULATOR", "increase"),
        ("OPENER", "increase"),
        ("PARTIAL AGONIST", "unknown"),
        ("MODULATOR", "unknown"),
        ("BINDING AGENT", "unknown"),
        (None, "unknown"),
        ("inhibitor", "decrease"),
    ],
)
def test_the_direction_table(action, moves):
    assert action_direction(action) == moves


def test_direction_match_against_the_s09_direction():
    assert direction_match("decrease", "INHIBITOR") == "compatible"
    assert direction_match("decrease", "AGONIST") == "opposed"
    assert direction_match("increase", "AGONIST") == "compatible"
    assert direction_match("increase", "BLOCKER") == "opposed"
    assert direction_match("decrease", "MODULATOR") == "unknown" and direction_match("decrease", None) == "unknown"
    with pytest.raises(ValueError):
        direction_match("undetermined", "INHIBITOR")


def test_a_row_with_no_pubmed_or_pmc_reference_is_weak():
    assert is_weak(mech(refs=())) and is_weak(mech(refs=("DAILYMED:SYN1",))) and not is_weak(mech(refs=("PMC123",))) and not is_weak(mech(refs=("PMID:5",)))


def test_the_row_with_the_highest_phase_wins_whatever_the_order():
    rows = [mech(phase=2, action="AGONIST"), mech(phase=4, action="INHIBITOR"), mech(phase=3, action="BLOCKER")]
    assert mechanisms_by_compound(rows, share_alike_on=True)["SYN-A"].max_phase == 4
    assert mechanisms_by_compound(rows[::-1], share_alike_on=True)["SYN-A"].max_phase == 4


def test_class_c_mechanism_rows_are_dropped_while_the_share_alike_lane_is_off():
    rows = [mech(cls="C"), mech(compound="SYN-B", cls="B")]
    assert set(mechanisms_by_compound(rows, share_alike_on=False)) == {"SYN-B"}
    assert set(mechanisms_by_compound(rows, share_alike_on=True)) == {"SYN-A", "SYN-B"}


def fda(**changes):
    base = dict(compound="SYN-A", application="NDA000001", first_approval="2005-03-01", marketing_status="Prescription", pin="SYN-1")
    base.update(changes)
    return DrugsFdaRecord.model_validate(base)


def test_us_status_comes_from_drugs_fda_and_is_status_not_asof_under_a_date():
    assert us_status(None, None) is None
    now = us_status(fda(), None)
    assert (now.application, now.first_approval, now.status) == ("NDA000001", "2005-03-01", "Prescription")
    dated = us_status(fda(), "2022-01-01")
    assert dated.status == STATUS_NOT_ASOF == "status_not_asof"
    assert us_status(fda(first_approval="2023-01-01"), "2022-01-01") is None  # approved after the as-of date: not shown


def test_the_earliest_approval_is_chosen_whatever_the_order():
    records = [fda(application="NDA000009", first_approval="2010-01-01"), fda(application="NDA000002", first_approval="2005-03-01")]
    assert fda_by_compound(records)["SYN-A"].application == "NDA000002" == fda_by_compound(records[::-1])["SYN-A"].application


def test_the_stage_needs_an_inhibitor_potentiation_or_offset_row():
    assert needs_existing_compound(["total_reduction"]) and needs_existing_compound(["other", "substrate_or_pathway_offset"])
    assert not needs_existing_compound([]) and not needs_existing_compound(["gene_replacement"])


@pytest.mark.parametrize(
    "direction,docs,tier", [("compatible", 5, "T1"), ("compatible", 2, "T1"), ("compatible", 1, "T2"), ("unknown", 1, "T3"), ("unknown", 4, "T3")]
)
def test_tiers(direction, docs, tier):
    assert tier_for(direction, docs) == tier


def test_an_opposed_compound_has_no_tier():
    with pytest.raises(ValueError):
        tier_for("opposed", 3)


def test_the_listed_order_is_tier_then_phase_then_baseline_then_id_and_never_the_input_order():
    out = run_one()
    keys = [(c.tier, -(c.maturity.max_phase or 0), -(c.activity.p_noise or 0.0), c.compound.parent_chembl) for c in out.compounds]
    assert keys == sorted(keys)


def test_the_finite_sample_term():
    assert finite_sample_term(100) == pytest.approx(0.0099, abs=1e-4)
    assert finite_sample_term(0) is None
    with pytest.raises(ValueError):
        finite_sample_term(-1)
    assert guarantee_for(99) == "none" and guarantee_for(100) == "stratum"


def test_the_risk_ledger_makes_no_guarantee_and_spends_nothing():
    ledger = run_one().risk_ledger
    assert ledger.guarantee == "none" and ledger.alpha_spent is None


def test_every_template_has_a_stable_digest_and_the_registry_is_pinned():
    from genoarch_compounds import templates

    digests = templates.template_digests()
    assert len(digests) == len(templates.TEMPLATES) and all(re.fullmatch(r"[0-9a-f]{64}", d) for d in digests.values())
    assert digests["notices.compound_retrieval"] == hashlib.sha256(templates.TEMPLATES["notices.compound_retrieval"].encode("utf-8")).hexdigest()
    assert re.fullmatch(r"[0-9a-f]{64}", templates.registry_digest())


def test_a_template_renders_only_with_exactly_its_placeholders():
    from genoarch_compounds import templates

    with pytest.raises(ValueError):
        templates.render("messages.NO_DIRECTION")  # missing symbol
    with pytest.raises(ValueError):
        templates.render("messages.NO_DIRECTION", symbol="GENE_X", extra=1)
    with pytest.raises(KeyError):
        templates.render("messages.NOT_A_TEMPLATE")
    assert "GENE_X" in templates.render("messages.NO_DIRECTION", symbol="GENE_X")


def test_every_template_is_clean_under_the_scope_sweep_when_rendered():
    from genoarch_compounds import templates

    fill = {name: "GENE_X" for key in templates.TEMPLATES for name in templates.placeholders(key)}
    fill.update(n=3, m=200, lb="0.80", min="0.90")
    for key, text in templates.TEMPLATES.items():
        rendered = text.format(**{name: fill[name] for name in templates.placeholders(key)})
        assert lint(rendered) == [], (key, lint(rendered))


def test_every_notice_and_message_carries_the_research_use_only_wording():
    from genoarch_compounds import templates

    for key, text in templates.TEMPLATES.items():
        if key.startswith(("notices.", "messages.")) and key != "messages.NOT_ASSESSED_LICENCE":
            assert "Research use only" in text, key


def test_the_no_measured_actives_message_is_the_spec_text():
    message = s11_abstention("NO_MEASURED_ACTIVES", symbol="GENE_X", uniprot="P00000", sources="ChEMBL, BindingDB", date="2022-01-01", n=3).message
    assert message.startswith("No measured activity of a small molecule against GENE_X (P00000) clears this platform's evidence rules in the sources searched")
    assert message.endswith("Research use only; not a treatment recommendation.")
    assert "listed unranked, without potency, and are not suggestions" in message


@pytest.mark.parametrize("code,reason", sorted(vocab.S11_CODES.items()))
def test_each_code_maps_to_one_reason_and_carries_fixed_resolution_strings(code, reason):
    values = dict(symbol="GENE_X", uniprot="P00000", sources="ChEMBL", date="2022-01-01", n=2)
    from genoarch_compounds import templates

    values = {name: values[name] for name in templates.placeholders(f"messages.{code}")}
    abstention = s11_abstention(code, **values)
    assert isinstance(abstention, S11Abstention) and abstention.reason == reason and abstention.detail_code == code
    assert abstention.resolves_with == resolves_with(code) and abstention.resolves_with
    assert lint(abstention.message) == []


def test_an_unknown_code_or_reason_is_refused():
    with pytest.raises(ValueError):
        s11_abstention("NOT_A_CODE")
    with pytest.raises(ValidationError):
        S11Abstention(reason="because", detail_code="NO_DIRECTION", message="x", resolves_with=[])


def test_the_choice_of_code_follows_the_section_5_table_in_order():
    assert choose_code(share_alike_off=False, any_kept_rows=False, any_below_floor=False, lane_problem=False) == "NO_MEASURED_ACTIVES"
    assert choose_code(share_alike_off=True, any_kept_rows=False, any_below_floor=False, lane_problem=True) == "NOT_ASSESSED_LICENCE"
    assert choose_code(share_alike_off=False, any_kept_rows=True, any_below_floor=True, lane_problem=False) == "EVIDENCE_FLOOR_NOT_MET"
    assert choose_code(share_alike_off=False, any_kept_rows=True, any_below_floor=False, lane_problem=False) == "DIRECTION_ALL_OPPOSED"


def test_the_licence_forbids_reason_is_not_in_the_schema_package_enum_and_is_reported_as_a_spec_conflict():
    from genoarch_schema import AbstentionReason

    assert "licence_forbids" in vocab.A10_REASONS
    assert "licence_forbids" not in {member.value for member in AbstentionReason}
