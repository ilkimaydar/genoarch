"""Sub-step 4a: reference handling, the rule table, entry forms and the engine, with a negative test for each validation rule (backlog SB3-01 to SB3-05)."""

from __future__ import annotations

import pytest
from genoarch_mito_validity import (
    COMBINING_RULESET,
    DEVIATIONS,
    FORM_FIELDS,
    RCRS_LENGTH,
    SPEC_ID,
    UCSC_HG19_LENGTH,
    MtCall,
    S4aInput,
    UserEvidence,
    apply_field_map,
    contains,
    hgvs_m,
    interval_length,
    mt_id,
    normalise_chrom,
    parse_hgvs_m,
    reference_state,
    route,
    rule_table,
    ruleset_digest,
    run_4a,
    shrink,
    span,
    validate_form,
)
from genoarch_mito_validity.mt_spec import AUTOMATED, NOT_APPLICABLE, PERSON_ENTERED
from pydantic import ValidationError

from ._helpers import freq_table, sb3_4a_fields, sb3_4a_input


def variants(out):
    return {v.id: v for v in out.variants}


def codes(variant, status=None):
    return sorted(e.code for e in variant.evidence if status is None or e.status == status)


# ----------------------------------------------------------------------------- reference and identifiers (SB3-02)
def test_reference_constants_and_states():
    assert (RCRS_LENGTH, UCSC_HG19_LENGTH) == (16569, 16571)
    assert reference_state(16569) == "OK"
    assert reference_state(16571) == "MT_REFERENCE_UNSUPPORTED"
    assert reference_state(12345) == "MT_REFERENCE_UNKNOWN"


def test_identifiers_round_trip():
    assert mt_id(3500, "A", "G") == "MT-3500-A-G"
    assert parse_hgvs_m(hgvs_m(3500, "A", "G")) == (3500, "A", "G")
    assert parse_hgvs_m("not hgvs") is None
    assert normalise_chrom("chrM") == "MT" and normalise_chrom("1") == "1"


def test_circular_intervals():
    assert interval_length(16000, 300) == 870 and interval_length(10, 20) == 11
    assert contains((16000, 300), (16100, 200)) and not contains((100, 200), (150, 250))
    assert shrink(100, 200, 10, 10) == (110, 190) and shrink(100, 105, 10, 10) is None
    assert 16569 in span(16568, 2) and 1 in span(16568, 2) and 3 not in span(16568, 2)


# ----------------------------------------------------------------------------- rule table (SB3-01)
def test_rule_table_routes_every_code_once():
    table = rule_table()
    seen = [row["code"] for row in table]
    assert len(seen) == len(set(seen))
    for row in table:
        assert row["route"] == {"human_entered": "person_entered"}.get(route(row["code"]), route(row["code"]))
    assert NOT_APPLICABLE == {"PM1", "PM3", "PP2", "PP5", "BP1", "BP3", "BP6"}
    assert AUTOMATED == {"PVS1", "PM2", "BA1", "BS1"}
    assert not (NOT_APPLICABLE & AUTOMATED) and not (PERSON_ENTERED & (NOT_APPLICABLE | AUTOMATED))


def test_ruleset_digest_is_stable_and_names_the_spec():
    assert ruleset_digest() == ruleset_digest()
    assert SPEC_ID == "mtdna_mseqdr_2020" and COMBINING_RULESET == "acmg2015_combining"


def test_deviation_register_has_unique_ids_and_the_frequency_source():
    ids = [d["id"] for d in DEVIATIONS]
    assert len(ids) == len(set(ids)) and "FREQ_SOURCE_DEVIATION" in ids


# ----------------------------------------------------------------------------- entry forms (SB3-05)
def test_forms_accept_complete_entries():
    assert validate_form("PP3", {"predictor": "APOGEE"}, "protein") == []
    assert validate_form("PP3", {"predictor": "MitoTIP"}, "tRNA") == []
    assert validate_form("BP4", {"predictor": "APOGEE"}, "protein") == []


def test_forms_reject_missing_fields_and_wrong_predictor():
    assert validate_form("PS2", {}) == ["maternity_confirmed is required for PS2", "tissues is required for PS2"]
    assert validate_form("PP3", {"predictor": "MitoTIP"}, "protein") == ["the recommended predictor for a protein variant is APOGEE"]
    assert validate_form("PP1", {"affected": 5, "tested": 3})


def test_every_person_entered_code_has_a_form():
    assert set(FORM_FIELDS) <= PERSON_ENTERED | {"PP3", "BP4"}
    assert {"PS2", "PM6", "PS3", "PS4", "PP1", "PP4", "BS2", "BS3", "BS4", "PP3", "BP4"} <= set(FORM_FIELDS)


# ----------------------------------------------------------------------------- engine, positive
def test_example_verdict_and_ruleset():
    out = run_4a(sb3_4a_input())
    assert out.verdict == "partial" and out.modality.status == "SUCCEEDED"
    assert out.qc["reference"] == {"name": "rCRS", "length": 16569, "state": "OK"}
    assert [a.code for a in out.abstentions] == ["MT_HET_BELOW_FLOOR"]
    assert out.abstentions[0].subject == "MT-5300-C-T"
    assert all(v.to_S04.spec_id == SPEC_ID and v.to_S04.ruleset == COMBINING_RULESET for v in out.variants)


def test_example_evidence_by_variant():
    by_id = variants(run_4a(sb3_4a_input()))
    assert codes(by_id["MT-3500-A-G"], "automated") == ["PM2"]
    assert codes(by_id["MT-5300-C-T"], "withheld") == ["PM2"]
    assert codes(by_id["MT-4100-T-C"], "automated") == ["BA1"]
    assert codes(by_id["DEL-5100-6200"], "automated") == ["PVS1"]
    assert codes(by_id["DEL-15900-300"], "automated") == ["PVS1"]
    assert codes(by_id["DEL-3100-3300"]) == []


def test_no_evidence_carries_points():
    out = run_4a(
        sb3_4a_input(user_evidence=[{"variant": "MT-3500-A-G", "code": "PS3", "strength": "strong", "citation": "PMID:123", "form": {"assay": "cybrid"}}])
    )
    assert all(e.points is None for v in out.variants for e in v.evidence)


def test_person_entered_evidence_is_kept_with_its_citation():
    entry = {"variant": "MT-3500-A-G", "code": "PS3", "strength": "strong", "citation": "PMID:123", "form": {"assay": "cybrid"}}
    out = run_4a(sb3_4a_input(user_evidence=[entry]))
    kept = [e for e in variants(out)["MT-3500-A-G"].evidence if e.code == "PS3"]
    assert [(e.status, e.source) for e in kept] == [("person_entered", "PMID:123")]


def test_frequency_source_deviation_on_every_gnomad_use():
    by_id = variants(run_4a(sb3_4a_input()))
    for key in ("MT-3500-A-G", "MT-4100-T-C"):
        assert "FREQ_SOURCE_DEVIATION" in by_id[key].flags


def test_default_frequency_source_is_none_and_leaves_frequency_codes_to_the_person():
    fields = sb3_4a_fields(params={})
    fields.pop("frequency")
    out = run_4a(S4aInput(**fields))
    for v in (v for v in out.variants if v.id.startswith("MT-")):
        assert v.freq.state == "not_used"
        assert not [e for e in v.evidence if e.code in ("PM2", "BA1", "BS1")]
        assert {"PM2", "BA1", "BS1"} <= set(v.entry_forms)


def test_output_is_deterministic():
    assert run_4a(sb3_4a_input()).output_digest == run_4a(sb3_4a_input()).output_digest
    assert (
        run_4a(sb3_4a_input()).output_digest != run_4a(sb3_4a_input(qc_imports={"contamination": "suspected", "haplogroup": {"name": "SYN_H1"}})).output_digest
    )


def test_possible_numt_filter_is_ignored_and_listed():
    fields = sb3_4a_fields()
    fields["calls"][2]["filters"] = ["possible_numt"]
    out = run_4a(S4aInput(**fields))
    assert out.qc["ignored_filters"] == ["possible_numt"]


def test_field_map_renames_and_converts():
    row = {"position": "5", "reference": "A", "variant": "G", "heteroplasmy": "0.4", "filter_text": "npg;possible_numt"}
    mapped = apply_field_map(row, {"pos": "position", "ref": "reference", "alt": "variant", "hf": "heteroplasmy", "filters": "filter_text"})
    assert mapped == {"pos": 5, "ref": "A", "alt": "G", "hf": 0.4, "filters": ["npg", "possible_numt"]}


# ----------------------------------------------------------------------------- engine, negative (one test per validation rule)
@pytest.mark.parametrize("length,code", [(16571, "MT_REFERENCE_UNSUPPORTED"), (100, "MT_REFERENCE_UNKNOWN")])
def test_wrong_reference_length_abstains(length, code):
    out = run_4a(sb3_4a_input(reference_length=length))
    assert (out.verdict, out.modality.status) == ("abstained", "ABSTAINED")
    assert [a.code for a in out.abstentions] == [code] and out.variants == ()


def test_other_build_name_abstains():
    out = run_4a(sb3_4a_input(build="hg19"))
    assert out.verdict == "abstained" and out.abstentions[0].code == "MT_REFERENCE_UNSUPPORTED"


def test_no_calls_is_not_run():
    out = run_4a(sb3_4a_input(calls=[], events=[]))
    assert (out.verdict, out.modality.status) == ("abstained", "NOT_RUN")
    assert out.abstentions[0].code == "MT_NO_CALLS"


def test_below_floor_abstains_with_a_resolve_list_and_withholds_pm2():
    out = run_4a(sb3_4a_input())
    abstention = out.abstentions[0]
    assert {item.action for item in abstention.resolves_with} == {"deeper_sequencing", "other_tissue", "orthogonal_assay"}
    assert variants(out)["MT-5300-C-T"].freq.state == "withheld_below_floor"


def test_contamination_suspected_gates_every_non_homoplasmic_call():
    out = run_4a(sb3_4a_input(qc_imports={"contamination": "suspected", "haplogroup": {"name": "SYN_H1"}}))
    by_id = variants(out)
    for key in ("MT-5300-C-T", "DEL-5100-6200", "DEL-15900-300", "DEL-3100-3300"):
        assert "MT_CONTAMINATION_SUSPECTED" in by_id[key].flags
        assert by_id[key].evidence == () and by_id[key].entry_forms == ()
    for key in ("MT-3500-A-G", "MT-4100-T-C"):
        assert "CONTAMINATION_SUSPECTED_WARNING" in by_id[key].flags and by_id[key].evidence
    assert out.abstentions[0].code == "MT_CONTAMINATION_SUSPECTED"


def test_unknown_contamination_is_a_limit_not_a_pass():
    fields = sb3_4a_fields(qc_imports={"haplogroup": {"name": "SYN_H1"}})
    out = run_4a(S4aInput(**fields))
    assert out.verdict == "partial" and out.qc["limits"] == ["CONTAMINATION_UNKNOWN"]


def test_unknown_heteroplasmy_withholds_frequency_evidence():
    out = run_4a(sb3_4a_input(calls=[{"pos": 3500, "ref": "A", "alt": "G"}], events=[]))
    variant = variants(out)["MT-3500-A-G"]
    assert variant.hf.class_ == "hf_unknown" and "HF_UNKNOWN" in variant.flags
    assert codes(variant, "automated") == []


def test_deletion_gates():
    out = run_4a(
        sb3_4a_input(events=[{"id": "DEL-5100-6200", "start": 5100, "end": 6200, "hf": 0.99}, {"id": "DEL-5100-6201", "start": 5100, "end": 6201, "hf": 0.05}])
    )
    by_id = variants(out)
    assert codes(by_id["DEL-5100-6200"], "automated") == [] and "HOMOPLASMIC_DELETION_CHECK_CALL" in by_id["DEL-5100-6200"].flags
    assert "LOW_HF_UNCONFIRMED" in by_id["DEL-5100-6201"].flags


def test_missing_gene_table_withholds_pvs1():
    out = run_4a(sb3_4a_input(genes=[]))
    for key in ("DEL-5100-6200", "DEL-15900-300", "DEL-3100-3300"):
        assert codes(variants(out)[key], "automated") == [] and "GENE_TABLE_ABSENT" in variants(out)[key].flags


def test_missing_haplogroup_is_flagged_when_frequency_is_automated():
    out = run_4a(S4aInput(**sb3_4a_fields(qc_imports={"contamination": "none"})))
    assert all("HAPLOGROUP_UNRESOLVED" in v.flags for v in out.variants if v.id.startswith("MT-"))


def test_incomplete_frequency_table_is_not_a_zero():
    table = freq_table({"MT-3500-A-G": 1}, complete=False)
    out = run_4a(sb3_4a_input(frequency=table.model_dump()))
    assert variants(out)["MT-5300-C-T"].freq.state == "withheld_no_frequency"
    assert variants(out)["MT-4100-T-C"].freq.ac is None and codes(variants(out)["MT-4100-T-C"], "automated") == []


def test_as_of_without_a_spec_release_is_refused():
    out = run_4a(sb3_4a_input(as_of="2021-01-01"))
    assert out.verdict == "abstained" and out.abstentions[0].code == "ASOF_NO_SNAPSHOT"


def test_person_entered_rejections():
    cases = [
        ("PM1", "moderate", {}, "not applicable"),
        ("PVS1", "very_strong", {}, "computed by the package"),
        ("PS2", "strong", {}, "maternity_confirmed"),
    ]
    for code, strength, form, fragment in cases:
        entry = {"variant": "MT-3500-A-G", "code": code, "strength": strength, "citation": "PMID:123", "form": form}
        out = run_4a(sb3_4a_input(user_evidence=[entry]))
        rejected = [e for e in variants(out)["MT-3500-A-G"].evidence if e.code == code and e.status == "rejected"]
        assert rejected and any(fragment in reason for reason in rejected[0].reasons)


def test_unmatched_user_evidence_is_listed_not_dropped():
    entry = {"variant": "MT-9999-A-G", "code": "PS3", "strength": "strong", "citation": "PMID:123", "form": {}}
    assert run_4a(sb3_4a_input(user_evidence=[entry])).qc["unmatched_user_evidence"] == ["MT-9999-A-G"]


@pytest.mark.parametrize(
    "build",
    [
        lambda: MtCall(pos=0, ref="A", alt="G", hf=0.5),
        lambda: MtCall(pos=16570, ref="A", alt="G", hf=0.5),
        lambda: MtCall(pos=5, ref="A", alt="G", hf=1.5),
        lambda: MtCall(pos=5, ref="A", alt="A", hf=0.5),
        lambda: UserEvidence(variant="MT-3500-A-G", code="PS3", strength="strong", citation="not a citation", form={}),
        lambda: S4aInput(**sb3_4a_fields(unknown_field=1)),
    ],
)
def test_invalid_inputs_are_rejected_at_the_boundary(build):
    with pytest.raises(ValidationError):
        build()


def test_field_map_rejects_missing_required_fields():
    with pytest.raises(ValueError):
        apply_field_map({"pos": 5, "ref": "A"})
    with pytest.raises(ValueError):
        apply_field_map({"pos": "x", "ref": "A", "alt": "G"})
