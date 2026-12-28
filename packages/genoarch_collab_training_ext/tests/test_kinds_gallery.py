"""Demo-case kinds B and C and the gallery gate (SL11 B2, B3, B5, B6; D-SL11-1, D-SL11-4)."""

import copy
import json

import pytest
from genoarch_collab_training_ext import (
    COMPOSITION_KINDS,
    TARGET_CASES,
    WORDING,
    ExtSettings,
    KindBCase,
    admit,
    build_kind_c,
    external_spiker_plan,
    gallery_gaps,
    lint_kind_c,
    load_kind_b_stand_in,
    run_external_validator,
    spike,
    toy_background_vcf,
)
from genoarch_training import demo_cases_dir

from ._helpers import fixture_json

BASE = json.loads((demo_cases_dir() / "demo_case_SYNTH-0002.synthetic.json").read_text(encoding="utf-8"))
BASE_1 = json.loads((demo_cases_dir() / "demo_case_SYNTH-0001.synthetic.json").read_text(encoding="utf-8"))
SIGNED = {"status": "signed", "reviewer_ref": "acct_reviewer", "at": "2026-12-25"}


def kind_c(**overrides):
    args = dict(case_number=101, seed=7, spike_pos=424242, spike_ref="A", spike_alt="G")
    out = build_kind_c(BASE, **{**args, **overrides})
    assert out.ok, out
    return out.record


def test_the_toy_background_is_deterministic_labelled_and_on_the_toy_contig():
    first, second = toy_background_vcf(7), toy_background_vcf(7)
    assert first == second and first != toy_background_vcf(8)
    lines = first.splitlines()
    assert lines[0] == "##fileformat=VCFv4.2" and "##synthetic_notice=SYNTHETIC, not a real person" in lines
    assert all(ln.split("\t")[0] == "toyA" for ln in lines if ln and not ln.startswith("#"))


def test_spiking_inserts_one_sorted_made_up_site_and_refuses_bad_input():
    text = spike(toy_background_vcf(7), pos=424242, ref="A", alt="G")
    sites = [ln for ln in text.splitlines() if ln and not ln.startswith("#")]
    assert sum("synth_causal" in ln for ln in sites) == 1 and [int(s.split("\t")[1]) for s in sites] == sorted(int(s.split("\t")[1]) for s in sites)
    used = int(sites[0].split("\t")[1])
    for bad in (
        dict(pos=used, ref="A", alt="G"),
        dict(pos=5, ref="A", alt="A"),
        dict(pos=5, ref="N", alt="G"),
        dict(pos=5, ref="A", alt="G", gene="bad gene!"),
    ):
        with pytest.raises(ValueError):
            spike(toy_background_vcf(7), **bad)


def test_a_kind_c_case_is_labelled_workflow_demo_only_and_lints_clean():
    envelope = kind_c()
    assert envelope["_label"].startswith("SYNTHETIC") and envelope["accuracy_claims_allowed"] is False and envelope["use"] == "workflow_demo_only"
    assert envelope["synthetic_notice"] == "SYNTHETIC, not a real person" and lint_kind_c(envelope) == []
    assert envelope["genotype"]["spiker"]["status"] == "NOT_RUN" and envelope["spec_hash"] == BASE["spec_hash"]


def test_mutated_copies_of_a_kind_c_case_are_rejected():
    good = kind_c()
    mutations = {
        "KC-01": lambda e: e.update(_label="a real case"),
        "KC-02": lambda e: e.pop("synthetic_notice"),
        "KC-03": lambda e: e.update(case_id="C-1"),
        "KC-04": lambda e: e.update(kind="A_profile_sample"),
        "KC-05": lambda e: e.update(accuracy_claims_allowed=True),
        "KC-06": lambda e: e["genotype"].update(background="giab"),
        "KC-07": lambda e: e["genotype"].update(vcf_text=e["genotype"]["vcf_text"] + "toyA\t1\t.\tA\tC\t.\tPASS\t.\tGT\t0/1\n"),
        "KC-08": lambda e: e["genotype"].update(vcf_text=e["genotype"]["vcf_text"].replace("toyA", "chr1")),
        "KC-09": lambda e: e.update(note="someone" + "@" + "example.invalid"),
        "KC-10": lambda e: e["case_spec"].update(sex="female"),
    }
    for rule, mutate in mutations.items():
        bad = copy.deepcopy(good)
        mutate(bad)
        if rule == "KC-08":  # the digest check fires too; the toy-contig rule must fire as well
            bad["genotype"]["vcf_digest"] = __import__("genoarch_schema").sha256_hex({"vcf_text": bad["genotype"]["vcf_text"]})
        assert any(p.startswith(rule) for p in lint_kind_c(bad)), rule


def test_kind_c_follows_the_background_setting_and_needs_a_kind_a_base():
    off = build_kind_c(BASE, case_number=101, seed=7, spike_pos=1000, spike_ref="A", spike_alt="G", settings=ExtSettings(kind_c_background="none"))
    assert off.code == "KIND_C_OFF"
    assert build_kind_c({"kind": "B"}, case_number=1, seed=1, spike_pos=1, spike_ref="A", spike_alt="G").code == "BASE_NOT_KIND_A"
    assert build_kind_c(BASE, case_number=1, seed=1, spike_pos=1, spike_ref="A", spike_alt="A").code == "BAD_SPIKE"
    assert lint_kind_c(kind_c(), ExtSettings(kind_c_background="none"))
    broken = {**BASE, "accuracy_claims_allowed": True}
    assert build_kind_c(broken, case_number=1, seed=1, spike_pos=1, spike_ref="A", spike_alt="G").code == "BASE_FAILS_LINT"


def test_the_published_spiker_is_described_and_never_run():
    plan = external_spiker_plan()
    assert plan["status"] == "NOT_RUN" and plan["licence_status"] == "UNVERIFIED" and plan["tool"] == "pheval-utils create-spiked-vcfs"


def test_kind_b_is_read_only_as_a_stand_in_with_the_reserved_pmid():
    out = load_kind_b_stand_in(fixture_json("kind_b_stand_in.synthetic.json"))
    assert (
        out.ok
        and isinstance(out.record, KindBCase)
        and "PMID 0000000" in out.record.display_line()
        and out.record.display_line().startswith("SYNTHETIC STAND-IN")
    )


@pytest.mark.parametrize(
    "change",
    [
        {"pmid": "35705716"},
        {"case_id": "PMID_35705716_p1"},
        {"stand_in": False},
        {"accuracy_claims_allowed": True},
        {"synthetic_notice": "a real person"},
        {"present_phenotypes": ["HP:1"]},
        {"extra": 1},
    ],
)
def test_a_record_that_could_be_a_real_publication_is_refused(change):
    out = load_kind_b_stand_in({**fixture_json("kind_b_stand_in.synthetic.json"), **change})
    assert out.code == "KIND_B_REFUSED" and "35705716" not in out.message


def test_kind_b_must_carry_the_pinned_release():
    doc = {**fixture_json("kind_b_stand_in.synthetic.json"), "release_tag": "0.1.28"}
    assert load_kind_b_stand_in(doc).code == "KIND_B_PIN_MISMATCH"
    assert load_kind_b_stand_in(doc, ExtSettings(store_pin="0.1.28")).ok


def test_the_external_validator_is_not_bundled_and_a_supplied_one_is_recorded():
    doc = fixture_json("kind_b_stand_in.synthetic.json")
    assert run_external_validator(doc)["status"] == "NOT_RUN"
    assert run_external_validator(doc, lambda d: [])["status"] == "PASS"
    failed = run_external_validator(doc, lambda d: ["a problem"])
    assert failed["status"] == "FAIL" and failed["problems"] == ["a problem"]


def test_under_the_default_only_kind_a_enters_and_it_is_held_until_a_person_signs():
    settings = ExtSettings()
    held = admit(BASE, settings)
    assert held.verdict == "held_unreviewed" and held.labels[0].decision_id == "D-SL11-1" and held.labels[0].value == "A_only"
    signed = copy.deepcopy(BASE)
    signed["generator"]["human_review"] = SIGNED
    assert admit(signed, settings).verdict == "admitted"
    assert admit(kind_c(), settings).verdict == "refused"
    refused_b = admit(fixture_json("kind_b_stand_in.synthetic.json"), settings)
    assert refused_b.verdict == "refused" and refused_b.problems == (WORDING["kind.B.excluded"].text,)


def test_another_composition_lets_kinds_b_and_c_in_and_a_signature_is_still_needed():
    both = ExtSettings(gallery_composition="A_plus_B_plus_C")
    c_case = kind_c()
    assert admit(c_case, both).verdict == "held_unreviewed"
    c_case["human_review"] = SIGNED
    assert admit(c_case, both).verdict == "admitted"
    b_doc = {**fixture_json("kind_b_stand_in.synthetic.json"), "human_review": SIGNED}
    assert admit(b_doc, ExtSettings(gallery_composition="A_plus_B")).verdict == "admitted"
    assert admit(b_doc, ExtSettings()).verdict == "refused"
    assert admit(kind_c(), ExtSettings(gallery_composition="A_plus_B")).verdict == "refused"
    assert set(COMPOSITION_KINDS) == {"A_only", "A_plus_B", "A_plus_B_plus_C"}


def test_a_kind_a_case_that_fails_the_lint_is_refused_and_a_half_signed_review_counts_as_none():
    broken = copy.deepcopy(BASE)
    broken["accuracy_claims_allowed"] = True
    assert admit(broken).verdict == "refused" and any(p.startswith("DC-08") for p in admit(broken).problems)
    half = copy.deepcopy(BASE)
    half["generator"]["human_review"] = {"status": "signed"}
    assert admit(half).verdict == "held_unreviewed"


def test_gallery_gaps_name_missing_roles_and_never_compute_a_role():
    signed = copy.deepcopy(BASE)
    signed["generator"]["human_review"] = SIGNED
    verdicts = [admit(signed), admit(BASE_1), admit(kind_c())]
    gaps = gallery_gaps(verdicts, {"SYNTH-0002": "clear"})
    assert gaps["target"] == TARGET_CASES == 5 and gaps["admitted"] == 1 and gaps["missing_roles"] == ["ambiguous", "abstaining"] and gaps["complete"] is False
    assert gaps["held_unreviewed"] == ["SYNTH-0001"]
    assert gallery_gaps(verdicts, {})["without_declared_role"] == ["SYNTH-0002"]
