"""The closed request schema (S18 section 2, schema-level part of section 5): what it accepts, and what raises RequestRejected without echoing the input."""

from __future__ import annotations

import copy

import pytest
from genoarch_feasibility import RequestRejected, parse_request

from . import builders as B
from .helpers import example_target, one_target_request


def test_the_example_request_is_accepted(bundle):
    request = parse_request(bundle["request"])
    assert [t.target_id for t in request.targets] == ["T1", "T2", "T3", "T4", "T5", "T6", "T7"]
    assert request.purpose == "drug_development_research" and request.egress_ceiling == "E2"


def rejected(bundle, mutate):
    raw = copy.deepcopy(bundle["request"])
    mutate(raw)
    with pytest.raises(RequestRejected) as info:
        parse_request(raw)
    return str(info.value)


def test_an_unknown_field_is_refused_at_every_level_and_its_value_is_not_echoed(bundle):
    canary = "CANARY-7731"
    for mutate in (
        lambda r: r.update(free_text=canary),
        lambda r: r["targets"][0].update(free_text=canary),
        lambda r: r["targets"][0]["gene"].update(note=canary),
        lambda r: r["targets"][0]["gene_facts"]["source"].update(note=canary),
        lambda r: r["run_record"].update(note=canary),
    ):
        message = rejected(bundle, mutate)
        assert canary not in message and "extra_forbidden" in message


def test_the_purpose_is_fixed(bundle):
    message = rejected(bundle, lambda r: r.update(purpose="research"))
    assert "purpose" in message and "research" not in message.replace("purpose", "")


def test_only_human_genes_are_accepted(bundle):
    rejected(bundle, lambda r: r["targets"][0]["gene"].update(species="mouse"))
    rejected(bundle, lambda r: r["targets"][0]["gene"].update(ensembl="ENSMUSG00000000001"))
    ok = copy.deepcopy(bundle["request"])
    ok["targets"][0]["gene"]["ensembl"] = "ENSG00000123456"
    assert parse_request(ok).targets[0].gene.ensembl == "ENSG00000123456"
    rejected(bundle, lambda r: r["targets"][0]["gene"].update(ensembl="ENSG123"))


def test_the_egress_ceiling_is_one_of_four_and_never_defaulted(bundle):
    for value in ("E9", "e1", "", None):
        rejected(bundle, lambda r, v=value: r.update(egress_ceiling=v))
    raw = copy.deepcopy(bundle["request"])
    del raw["egress_ceiling"]
    with pytest.raises(RequestRejected):
        parse_request(raw)
    for value in ("E0", "E1", "E2", "E3"):
        assert parse_request(dict(copy.deepcopy(bundle["request"]), egress_ceiling=value)).egress_ceiling == value


def test_variant_strings_and_sequence_like_values_are_refused_and_ordinary_identifiers_pass(bundle):
    bad = ["c.1234A>G", "NM_000001.1:c.5del", "g.12345A>T", "p.Arg12Ter", "ACGTACGTACGT", "ttagcatgcaaa"]
    good = ["GENE_A", "SYNTH:DIS_A", "UBERON:9999991", "ENSG00000123456", "epilepsy", "SYNTH-MESH-A", "MESH:D004827"]
    refused = []
    for value in bad:
        raw = copy.deepcopy(bundle["request"])
        raw["targets"][0]["disease"]["mesh"] = value
        try:
            parse_request(raw)
            refused.append(False)
        except RequestRejected as error:
            refused.append(value not in str(error))
    accepted = []
    for value in good:
        raw = copy.deepcopy(bundle["request"])
        raw["targets"][0]["disease"]["mesh"] = value
        accepted.append(parse_request(raw).targets[0].disease.mesh == value)
    assert all(refused) and all(accepted), (refused, accepted)
    assert len(bad) == 6 and len(good) == 7


def test_one_to_ten_targets_only(bundle):
    ten = copy.deepcopy(bundle["request"])
    base = example_target(bundle, "T1")
    ten["targets"] = []
    for index in range(10):
        item = copy.deepcopy(base)
        item["target_id"] = f"Q{index:02d}"
        ten["targets"].append(item)
    assert len(one_target_request(base, ten).targets) == 1
    ten["run_record"]["s09_sha256"] = {item["target_id"]: item["s09"]["sha256"] for item in ten["targets"]}
    assert len(parse_request(ten).targets) == 10
    ten["targets"].append(copy.deepcopy(ten["targets"][0]))
    with pytest.raises(RequestRejected):
        parse_request(ten)
    ten["targets"] = []
    with pytest.raises(RequestRejected):
        parse_request(ten)


def test_dates_must_be_real_calendar_dates(bundle):
    for value in ("2026-02-30", "2026-12-3", "20261223", "tomorrow"):
        rejected(bundle, lambda r, v=value: r.update(asof=v))


def test_digests_are_64_lower_case_hex_characters(bundle):
    rejected(bundle, lambda r: r["run_record"]["s09_sha256"].update(T1="ABC"))
    rejected(bundle, lambda r: r["run_record"]["s09_sha256"].update(T1="G" * 64))


def test_a_person_label_holds_a_role_token_and_closed_values(bundle):
    raw = copy.deepcopy(bundle["request"])
    raw["targets"][0]["person_labels"] = {
        "SYN-PM-0002": {"technology": "oligonucleotide", "rows": ["redirect_splicing"], "individual": True, "by": "reviewer_role"}
    }
    assert parse_request(raw).targets[0].person_labels["SYN-PM-0002"].by == "reviewer_role"
    raw["targets"][0]["person_labels"]["SYN-PM-0002"]["by"] = "A Person Name"
    with pytest.raises(RequestRejected):
        parse_request(raw)
    raw["targets"][0]["person_labels"]["SYN-PM-0002"] = {"technology": "crispr", "by": "reviewer_role"}
    with pytest.raises(RequestRejected):
        parse_request(raw)


def test_the_builders_header_says_synthetic():
    assert B.LABEL.startswith("SYNTHETIC, not a real person")
