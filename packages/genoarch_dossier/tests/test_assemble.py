import dataclasses

import pytest
from genoarch_dossier import constants as C
from genoarch_dossier import wording
from genoarch_dossier.assemble import assemble, assemble_raw, content_hash, verify_content_hash, worst
from genoarch_dossier.canonical import sha256_hex
from genoarch_dossier.model import Hashes, parse_input

from ._helpers import raw, section_of, step_of


@pytest.mark.parametrize(
    ("states", "expected"),
    [
        ([], "REPORTED"),
        (["REPORTED", "REPORTED"], "REPORTED"),
        (["REPORTED", "NOT_RUN"], "NOT_RUN"),
        (["NOT_RUN", "ABSTAINED"], "ABSTAINED"),
        (["ABSTAINED", "DENIED", "NOT_RUN"], "DENIED"),
        (["DENIED"], "DENIED"),
    ],
)
def test_a_section_shows_the_worst_state_of_its_steps(states, expected):
    assert worst(states) == expected


@pytest.mark.parametrize("name", ["full_reported", "abstained_ranking", "denied_stage"])
def test_sections_follow_the_registry_and_each_has_its_required_limits(name):
    dossier = assemble_raw(raw(name))
    assert [(s.id, s.title) for s in dossier.sections] == [(sid, title) for sid, title, _ in C.SECTIONS]
    for section in dossier.sections:
        for sentence in wording.required_limits(section.id):
            assert sentence in section.limits


def test_the_full_dossier_has_every_section_reported_and_a_review():
    dossier = assemble_raw(raw("full_reported"))
    assert {s.status for s in dossier.sections} == {"REPORTED"}
    assert len(section_of(dossier, "review").reviews) == 2 and section_of(dossier, "review").gaps == ()


def test_an_abstained_ranking_and_its_blocked_steps_are_never_filled_in():
    dossier = assemble_raw(raw("abstained_ranking"))
    states = {s.id: s.status for s in dossier.sections}
    assert states["genes_diseases"] == "ABSTAINED" and states["mechanism"] == states["targets"] == states["routing"] == "NOT_RUN"
    assert states["variants"] == "REPORTED" and states["review"] == "NOT_RUN"
    for stage in ("S01", "S05", "S06", "S07", "S08", "S09", "S10", "S11", "S12", "S13", "S14", "S15"):
        step = next(item for section in dossier.sections for item in section.steps if item.stage == stage and section.id not in ("run_status", "versions"))
        assert step.rows == () and step.summary is None and step.status != "REPORTED"


def test_a_denied_stage_makes_its_section_denied_and_blocks_the_package():
    dossier = assemble_raw(raw("denied_stage"))
    routing = section_of(dossier, "routing")
    assert routing.status == "DENIED" and {s.stage: s.status for s in routing.steps} == {"S08": "DENIED", "S15": "NOT_RUN"}
    denial = routing.steps[0].gaps[0]
    assert denial.kind == "denial" and denial.code == "consent_missing" and denial.resolves_with
    assert section_of(dossier, "run_status").status == "REPORTED"


def test_the_ledger_lists_every_gap_of_every_step_and_the_missing_review():
    for name in ("full_reported", "abstained_ranking", "denied_stage"):
        data = raw(name)
        dossier = assemble_raw(data)
        expected = sum(len(step.get("gaps", [])) for step in data["steps"]) + (0 if data.get("reviews") else 1)
        assert len(section_of(dossier, "abstentions_limits").gaps) == expected


def test_a_ledger_with_no_gaps_says_so():
    data = raw()
    for step in data["steps"]:
        step.pop("gaps", None)
    dossier = assemble_raw(data)
    ledger = section_of(dossier, "abstentions_limits")
    assert ledger.gaps == () and ledger.status_note == C.OWN["ledger_empty"]


def test_a_blocked_step_gets_a_resolution_from_the_step_it_waits_on():
    gap = section_of(assemble_raw(raw("abstained_ranking")), "mechanism").steps[0].gaps[0]
    assert gap.kind == "not_run" and gap.blocked_by == ("S05",)
    assert [r.action for r in gap.resolves_with] == [C.BLOCKED_RESOLUTION.format(stage="S05")]


def test_a_gap_with_no_stated_resolution_gets_the_fixed_sentence_but_a_limit_does_not():
    dossier = assemble_raw(raw("abstained_ranking"))
    skipped = next(s for s in section_of(dossier, "mechanism").steps if s.stage == "S07").gaps[0]
    assert [r.action for r in skipped.resolves_with] == [C.OWN["no_resolution"]]
    limit = next(g for g in section_of(assemble_raw(raw()), "mechanism").steps[1].gaps)
    assert limit.kind == "limit" and limit.resolves_with == ()


def test_stated_resolutions_are_kept_exactly():
    gap = section_of(assemble_raw(raw("abstained_ranking")), "genes_diseases").steps[0].gaps[0]
    assert [r.action for r in gap.resolves_with] == ["Examine Seizure, Microcephaly or Hypotonia, which would narrow the candidates most."]


def test_without_reviews_the_review_section_is_not_run_and_says_what_resolves_it():
    review = section_of(assemble_raw(raw("abstained_ranking")), "review")
    assert review.status == "NOT_RUN" and review.reviews == () and review.status_note == C.OWN["no_review"]
    assert review.gaps[0].stage == "REVIEW" and review.gaps[0].resolves_with[0].action == C.OWN["no_review_resolution"]


def test_the_investigator_decisions_are_carried_as_recorded():
    review = section_of(assemble_raw(raw("denied_stage")), "review")
    assert [(r.variant_id, r.state, r.decision) for r in review.reviews] == [("1-1000100-G-A", "live", "candidate")]


def test_without_coverage_rows_the_section_says_coverage_is_unknown():
    data = raw()
    data["coverage"] = []
    coverage = section_of(assemble_raw(data), "coverage")
    assert coverage.status_note == C.OWN["no_coverage"] and coverage.rows == ()


def test_coverage_rows_use_the_s17_templates_and_are_sorted_by_gene():
    rows = section_of(assemble_raw(raw()), "coverage").rows
    assert [r.label for r in rows] == ["GENE_C", "GENE_D", "GENE_E"]
    assert rows[1].value == C.COVERAGE_TEXT["assessed_adequately"].format(gene="GENE_D", ref="Coverage report SYNTH-COV-1", detail="")
    assert all(r.basis == "reported_by_source" and r.as_of == "2026-12-23" for r in rows)


def test_the_run_status_steps_hold_no_evidence_and_the_versions_section_lists_models():
    dossier = assemble_raw(raw())
    assert all(s.rows == () and s.gaps == () and s.summary is None for s in section_of(dossier, "run_status").steps)
    versions = section_of(dossier, "versions")
    assert versions.steps[0].model_version.startswith("engine") and all(s.model_version or s.guarantee for s in versions.steps)


def test_how_to_read_carries_the_s17_statements_and_the_four_state_meanings():
    notes = section_of(assemble_raw(raw()), "how_to_read").notes
    for key in ("research_report", "reading_negative", "reading_positive", "reading_abstain", "signoff_note", "secondary_not_sought"):
        assert C.FIXED[key] in notes
    for key in ("status_reported", "status_abstained", "status_not_run", "status_denied"):
        assert C.OWN[key] in notes


def test_the_input_hash_is_the_hash_of_the_canonical_parsed_input_and_ignores_key_order():
    data = raw()
    dossier = assemble_raw(data)
    assert dossier.hashes.input_sha256 == sha256_hex(data)
    reordered = {key: data[key] for key in reversed(list(data))}
    assert assemble_raw(reordered) == dossier


def test_the_order_of_steps_and_pins_in_the_input_does_not_change_the_dossier():
    data = raw()
    shuffled = raw()
    shuffled["steps"].reverse()
    shuffled["pins"].reverse()
    assert assemble(parse_input(shuffled), sha256_hex(data)) == assemble(parse_input(data), sha256_hex(data))


def test_the_content_hash_covers_the_dossier_and_detects_a_change():
    dossier = assemble_raw(raw())
    assert verify_content_hash(dossier) and dossier.hashes.content_sha256 == content_hash(dossier)
    sections = (dataclasses.replace(dossier.sections[0], status="DENIED"),) + dossier.sections[1:]
    assert not verify_content_hash(dataclasses.replace(dossier, sections=sections))
    assert not verify_content_hash(dataclasses.replace(dossier, hashes=Hashes(dossier.hashes.input_sha256, "0" * 64)))


def test_the_content_hash_does_not_depend_on_itself():
    dossier = assemble_raw(raw())
    assert content_hash(dataclasses.replace(dossier, hashes=Hashes(dossier.hashes.input_sha256, "anything"))) == dossier.hashes.content_sha256


def test_the_dossier_is_labelled_synthetic_only_when_the_input_is():
    data = raw()
    assert assemble_raw(data).synthetic
    data["synthetic"] = False
    data.pop("synthetic_label")
    dossier = assemble_raw(data)
    assert dossier.synthetic is False and dossier.synthetic_label is None


def test_a_failed_step_is_not_run_and_says_it_is_neither_a_decline_nor_a_finding():
    data = raw()
    step_of(data, "S13").update(
        status="FAILED", rows=[], summary=None, gaps=[{"kind": "not_run", "code": "runtime_error", "detail": "The step stopped with an error."}]
    )
    step = next(s for s in section_of(assemble_raw(data), "targets").steps if s.stage == "S13")
    assert step.status == "NOT_RUN" and step.upstream_status == "FAILED" and "not a negative finding" in step.note
