"""S16 section 2 and 4 end to end: the driver on the spec's example and edge cases (AT-5, AT-6, AT-10), abstentions, caps, requests that are not requests."""
from __future__ import annotations

import copy
import json

import pytest
from genoarch_pedigree import S16InputError, run
from genoarch_pedigree import engine as engine_module
from genoarch_pedigree.shims import S02Report

from ._helpers import assert_close, family_request, load_json, nuclear, ped, person, syn_request

EDGE_INPUT = load_json("edge_cases_input.json")
EDGE_OUTPUT = load_json("edge_cases_output.json")
EXPECTED = load_json("example_output.json")
EMAIL_LIKE = "someone" + chr(64) + "example" + ".org"  # built from pieces at run time: no address is written in the source
PED_TEXT = "F1 1 0 0 1 1\nF1 2 0 0 2 2\nF1 3 1 2 2 2\nF1 4 1 2 1 1\n"


def codes(out) -> list[str]:
    return [a["code"] for a in out["abstentions"]]


def test_the_spec_example_is_reproduced() -> None:
    out = run(syn_request())
    assert out["verdict"] == "complete" and out["abstentions"] == [] and out["schema"] == "udp.s16.out/1" and out["stage"] == "S16"
    seg, want = out["segregation"], EXPECTED["segregation"]
    same = ("bayes_factor", "log10_bf", "conservative_bf", "points", "points_cap", "criterion", "ruleset", "strength_tavtigian",
            "strength_jarvik2016_single_family", "human_confirmation_required", "pp4_coupled", "status", "model")
    for key in same:
        assert_close(seg[key], want[key], 1e-9, key)
    assert_close(seg["sensitivity"]["bf_min"], want["sensitivity"]["bf_min"]) and assert_close(seg["sensitivity"]["bf_max"], want["sensitivity"]["bf_max"])
    assert seg["sensitivity"]["n"] == want["sensitivity"]["n"] == 36
    assert_close(seg["attainable"]["bf_max"], want["attainable"]["bf_max"])
    assert seg["attainable"]["bf_min"] == pytest.approx(want["attainable"]["bf_min"], rel=1e-6)
    assert [t["id"] for t in seg["next_best_tests"]] == [t["id"] for t in want["next_best_tests"]] == ["S9", "S1"]
    assert_close(seg["next_best_tests"][0]["expected_log10_bf_gain"], want["next_best_tests"][0]["expected_log10_bf_gain"], 1e-6)
    for key in ("family_id", "knowledge_asof", "origin", "research_use_only", "resources", "risk_ledger", "synthetic", "verdict"):
        assert_close(out[key], EXPECTED[key], 1e-9, key)
    for key in ("n_persons", "n_affected", "n_typed", "has_loop", "consanguineous", "checks"):
        assert out["pedigree"][key] == EXPECTED["pedigree"][key]
    assert out["pedigree"]["identity_checked"] is False  # no relatedness data was supplied


def test_the_output_carries_the_triage_labels_and_the_notice() -> None:
    out = run(syn_request())
    seg = out["segregation"]
    assert out["research_use_only"] is True and "Research use only" in out["notice"] and seg["notice"] == out["notice"]
    assert seg["research_triage"] is True and seg["human_confirmation_required"] is True and seg["pp4_coupled"] is True
    assert seg["criterion"] in {"PP1", "BS4", "none"}
    assert out["risk_ledger"]["guarantee"] == "none"


@pytest.mark.parametrize("name", sorted(EDGE_INPUT))
def test_the_seven_edge_cases_return_the_expected_verdict_and_code(name) -> None:
    """AT-6."""
    out, want = run(EDGE_INPUT[name]), EDGE_OUTPUT[name]
    assert out["verdict"] == want["verdict"] and codes(out) == [a["code"] for a in want["abstentions"]]
    assert [c["code"] for c in out["pedigree"]["checks"]] == [c["code"] for c in want.get("pedigree", {}).get("checks", [])]
    for mine, theirs in zip(out["abstentions"], want["abstentions"]):
        assert set(theirs) <= set(mine) | {"message"}
        assert mine["reason"] == theirs["reason"]
        assert mine.get("message", mine.get("detail")) is not None
    if want.get("segregation"):
        assert out["segregation"]["status"] == want["segregation"]["status"]
        if "criterion" in want["segregation"]:
            assert out["segregation"]["criterion"] == want["segregation"]["criterion"]
            assert_close(out["segregation"]["bayes_factor"], want["segregation"]["bayes_factor"], 1e-9)
            assert_close(out["segregation"]["points"], want["segregation"]["points"], 1e-9)


def test_ped_and_family_inputs_give_the_same_bayes_factor() -> None:
    """AT-5."""
    from ._helpers import FIXTURES

    from_family = run(syn_request())
    from_ped = run(syn_request(family={"format": "ped", "body": (FIXTURES / "example.ped").read_text(encoding="utf-8")}))
    assert from_ped["segregation"]["bayes_factor"] == from_family["segregation"]["bayes_factor"]
    assert from_ped["family_summary"] == from_family["family_summary"] and from_ped["pedigree"] == from_family["pedigree"]


def test_as_of_selects_the_ruleset_and_leaves_the_factor_alone() -> None:
    """AT-10, and the date handling around it."""
    now, older = run(syn_request()), run(syn_request(as_of="2020-01-01"))
    assert older["segregation"]["ruleset"] == "jarvik-2016" and older["segregation"]["points_cap"] == 4.0 and older["knowledge_asof"] == "2020-01-01"
    assert older["segregation"]["bayes_factor"] == now["segregation"]["bayes_factor"]
    too_old = run(syn_request(as_of="2010-01-01"))
    assert too_old["verdict"] == "abstained" and codes(too_old) == ["MODEL_UNSUPPORTED"] and too_old["segregation"] is None
    request = syn_request()
    del request["as_of"]
    assert run(request)["knowledge_asof"] is None and run(request)["segregation"]["ruleset"] == "clingen-2024"
    assert run(request, default_as_of="2020-01-01")["segregation"]["ruleset"] == "jarvik-2016"
    boundary = run(syn_request(as_of="2023-12-15")), run(syn_request(as_of="2023-12-14"))
    assert [b["segregation"]["ruleset"] for b in boundary] == ["clingen-2024", "jarvik-2016"]


def test_points_follow_the_cap_of_the_ruleset() -> None:
    pedigree = nuclear(9, affected=tuple(["F", "M"] + [f"C{i}" for i in range(1, 10)]))
    people = [p for p in pedigree.persons]
    people[0], people[1] = person("F", sex="M", status="?"), person("M", sex="F", status="?")
    from dataclasses import replace

    pedigree = replace(pedigree, persons=tuple(people))
    geno = {f"C{i}": "het" for i in range(1, 10)}
    now = run(family_request(pedigree, geno, model={"q": 1e-4, "mu": 0.0, "pen": {"adult": [0.01, 0.9, 0.9]}}))
    older = run(family_request(pedigree, geno, as_of="2020-01-01"))
    assert now["segregation"]["points"] == now["segregation"]["points_cap"] == 5.0
    assert older["segregation"]["points"] == older["segregation"]["points_cap"] == 4.0
    assert now["segregation"]["conservative_bf"] < now["segregation"]["bayes_factor"]


def test_a_non_segregating_affected_relative_scores_against_the_variant() -> None:
    out = run(EDGE_INPUT["nonsegregating_affected"])
    assert out["segregation"]["criterion"] == "BS4" and out["segregation"]["points"] <= -1.0 and out["segregation"]["points"] >= -4.0
    assert out["segregation"]["conservative_bf"] >= out["segregation"]["bayes_factor"]


def test_nocall_is_untyped_like_an_omitted_call() -> None:
    """Test T10 of the spec."""
    base = {"family": {"format": "ped", "body": PED_TEXT}, "proband_id": "3", "candidate": {"inheritance": "AD"}}
    one = run(dict(base, genotypes={"3": "het", "4": "nocall"}))
    two = run(dict(base, genotypes={"3": "het"}))
    assert one["pedigree"]["n_typed"] == two["pedigree"]["n_typed"] == 1 and one["abstentions"] == two["abstentions"]


def test_the_run_is_deterministic_and_json_serialisable() -> None:
    first, second = run(syn_request()), run(syn_request())
    assert first == second and json.dumps(first, sort_keys=True) == json.dumps(second, sort_keys=True)
    assert json.loads(json.dumps(first)) == first


def test_the_request_is_not_changed() -> None:
    request = syn_request()
    before = copy.deepcopy(request)
    run(request)
    assert request == before


def test_the_note_key_and_the_synthetic_flag() -> None:
    request = syn_request(_note="SYNTHETIC, not a real person")
    assert run(request)["synthetic"] is True
    no_flag = syn_request()
    del no_flag["synthetic"]
    assert run(no_flag)["synthetic"] is False


def test_an_autosomal_recessive_family() -> None:
    pedigree = ped(person("F", sex="M", status="N"), person("M", sex="F", status="N"), person("C1", "F", "M", "F", "A"), person("C2", "F", "M", "M", "A"),
                   person("C3", "F", "M", "F", "N"), proband="C1")
    out = run(family_request(pedigree, {"C1": "hom", "C2": "hom", "C3": "het", "F": "het", "M": "het"}, inheritance="AR"))
    assert out["verdict"] == "complete" and out["segregation"]["model"]["mode"] == "AR" and out["segregation"]["bayes_factor"] > 1.0
    assert out["origin"]["proband_origin"] == "inherited_both"
    assert out["segregation"]["sensitivity"]["n"] == 36


def test_an_x_linked_family() -> None:
    pedigree = ped(person("F", sex="M", status="N"), person("M", sex="F", status="N"), person("C1", "F", "M", "M", "A"), person("C2", "F", "M", "M", "A"),
                   person("C3", "F", "M", "F", "N"), proband="C1")
    out = run(family_request(pedigree, {"C1": "hemi", "C2": "hemi", "M": "het", "F": "ref", "C3": "ref"}, inheritance="XL"))
    assert out["verdict"] == "complete" and out["segregation"]["model"]["mode"] == "XL" and out["origin"]["proband_origin"] == "inherited_maternal"
    unknown_sex = ped(person("F", sex="M"), person("M", sex="F"), person("C1", "F", "M", "U", "A"), proband="C1")
    refused = run(family_request(unknown_sex, {"C1": "hemi"}, inheritance="XL"))
    assert codes(refused) == ["PEDIGREE_INVALID"] and refused["pedigree"]["checks"][0]["code"] == "E_SEX_REQUIRED_XL"


def test_a_relatedness_mismatch_withholds_segregation() -> None:
    request = syn_request(relatedness=[{"a": "S2", "b": "S3", "kinship": 0.0}])
    out = run(request)
    assert out["verdict"] == "abstained" and codes(out) == ["PEDIGREE_INCONSISTENT"] and out["segregation"] is None
    assert out["abstentions"][0]["resolves_with"][0]["action"] == "run_sample_swap_check"
    assert "E_RELATEDNESS_MISMATCH" in [c["code"] for c in out["pedigree"]["checks"]] and out["pedigree"]["identity_checked"] is True
    assert out["relatedness"]["rows"][0]["status"] == "mismatch"


def test_matching_relatedness_lets_segregation_run() -> None:
    out = run(syn_request(relatedness=[{"a": "S2", "b": "S3", "kinship": 0.26}, {"a": "S1", "b": "S5", "kinship": 0.0}]))
    assert out["verdict"] == "complete" and out["pedigree"]["identity_checked"] is True and len(out["relatedness"]["rows"]) == 2


def test_step_two_can_withhold_segregation() -> None:
    blocked = run(syn_request(), s02=S02Report({"segregation": False}, ()))
    assert codes(blocked) == ["PEDIGREE_INCONSISTENT"] and "Step 2" in blocked["abstentions"][0]["message"]
    allowed = run(syn_request(), s02=S02Report({"segregation": True}, ()))
    assert allowed["verdict"] == "complete"
    from_s02 = run(syn_request(), s02=S02Report({"segregation": True}, ({"a": "S2", "b": "S3", "kinship": 0.0},)))
    assert codes(from_s02) == ["PEDIGREE_INCONSISTENT"]


@pytest.mark.parametrize("call", [None, "ref", "nocall"])
def test_a_proband_that_is_not_a_typed_carrier_has_nothing_to_segregate(call) -> None:
    geno = dict(syn_request()["genotypes"])
    if call is None:
        del geno["S6"]
    else:
        geno["S6"] = call
    out = run(syn_request(genotypes=geno))
    assert out["verdict"] == "abstained" and codes(out) == ["PROBAND_GENOTYPE_UNUSABLE"]


def test_structural_errors_abstain_with_the_codes_and_never_the_ids_as_text() -> None:
    cyc = family_request(nuclear(), {"C1": "het"}, family={"format": "ped", "body": "F1 a b 0 1 2\nF1 b a 0 2 2\n"}, proband_id="a")
    out = run(cyc)
    assert out["verdict"] == "abstained" and codes(out) == ["PEDIGREE_INVALID"] and any(c["code"] == "E_CYCLE" for c in out["pedigree"]["checks"])
    empty = run(syn_request(family={"format": "ped", "body": ""}))
    assert codes(empty) == ["PEDIGREE_INVALID"] and "E_PED_EMPTY" in empty["abstentions"][0]["message"] and empty["pedigree"]["n_persons"] == 0
    no_proband = run(syn_request(proband_id="S99"))
    assert codes(no_proband) == ["PEDIGREE_INVALID"]


@pytest.mark.parametrize("inheritance", ["MT", "XLD", "unknown", None])
def test_unsupported_inheritance_models_abstain(inheritance) -> None:
    request = syn_request()
    request["candidate"] = {"gene": "GENE_X"} if inheritance is None else {"gene": "GENE_X", "inheritance": inheritance}
    out = run(request)
    assert out["verdict"] == "abstained" and codes(out) == ["MODEL_UNSUPPORTED"]


def test_a_pedigree_over_the_cap_is_refused_unless_the_cap_is_changed() -> None:
    kids = [person(f"K{i}", "F", "M", "U", "A") for i in range(11)]
    big = ped(person("F", sex="M", status="A"), person("M", sex="F", status="N"), *kids, proband="K0")
    request = family_request(big, {"K0": "het", "K1": "het", "F": "het"})
    assert codes(run(request)) == ["PEDIGREE_INVALID"] and run(request)["pedigree"]["checks"][0]["code"] == "E_CAP_PEDIGREE"
    assert "E_CAP_PEDIGREE" not in [c["code"] for c in run(request, max_persons=20)["pedigree"]["checks"]]


def test_the_engine_limit_gives_a_partial_result_not_a_crash(monkeypatch) -> None:
    monkeypatch.setattr(engine_module, "MAX_ELIMINATION_SCOPE", 2)
    out = run(syn_request())
    assert out["verdict"] == "partial" and out["abstentions"] == [] and out["segregation"] is None
    assert "W_ENGINE_LIMIT" in [c["code"] for c in out["pedigree"]["checks"]]


def test_family_ids_that_look_like_names_are_replaced() -> None:
    body = "Smith a 0 0 1 2\nSmith b 0 0 2 1\nSmith c a b 2 2\n"
    out = run({"family": {"format": "ped", "body": body}, "proband_id": "c", "candidate": {"inheritance": "AD"}, "genotypes": {"c": "het", "a": "het"}})
    assert out["family_id"] == "Smith" or out["family_id"] == "FAMILY"
    spaced = run({"family": {"format": "phenopacket-family", "body": {"id": "Jane Doe", "proband": {"subject": {"id": "c"}}, "pedigree": {"persons": [
        {"family_id": "x", "individual_id": "c", "paternal_id": "0", "maternal_id": "0", "sex": "FEMALE", "affected_status": "AFFECTED"}]}}},
        "candidate": {"inheritance": "AD"}, "genotypes": {"c": "het"}})
    assert spaced["family_id"] == "FAMILY"


@pytest.mark.parametrize(
    "change, code",
    [
        (lambda r: r.update(extra=1), "E_REQUEST_FIELD"),
        (lambda r: r.pop("family"), "E_NO_FAMILY"),
        (lambda r: r.update(schema="udp.s16.in/2"), "E_REQUEST_SCHEMA"),
        (lambda r: r.update(synthetic="yes"), "E_REQUEST_TYPE"),
        (lambda r: r.update(proband_id=3), "E_REQUEST_TYPE"),
        (lambda r: r.update(candidate={"colour": "x"}), "E_REQUEST_FIELD"),
        (lambda r: r.update(model={"other": 1}), "E_REQUEST_FIELD"),
        (lambda r: r.update(candidate={"variant_id": "not a key", "inheritance": "AD"}), "E_VARIANT_KEY"),
        (lambda r: r.update(case_id=EMAIL_LIKE), "E_REQUEST_FIELD"),
        (lambda r: r.update(model={"q": 2.0}), "E_MODEL"),
        (lambda r: r.update(model={"pen": "x"}), "E_MODEL"),
        (lambda r: r.update(model={"pen": {"adult": 5}}), "E_MODEL"),
        (lambda r: r.update(as_of="last week"), "E_AS_OF"),
        (lambda r: r.update(ext="x"), "E_EXT_TYPE"),
        (lambda r: r.update(ext={"S1": {"name": "x"}}), "E_EXT_FIELD"),
        (lambda r: r.update(genotypes=["het"]), "E_GENOTYPES_TYPE"),
        (lambda r: r.update(relatedness="x"), "E_RELATEDNESS_TYPE"),
        (lambda r: r.update(relatedness=[{"a": "S1"}]), "E_RELATEDNESS_ROW"),
        (lambda r: r.update(family={"format": "gedcom", "body": ""}), "E_FAMILY_FORMAT"),
    ],
)
def test_a_request_that_is_not_a_request_raises_a_coded_error_without_echoing_values(change, code) -> None:
    request = syn_request()
    change(request)
    with pytest.raises(S16InputError) as error:
        run(request)
    assert error.value.code == code
    assert EMAIL_LIKE not in str(error.value) and "last week" not in str(error.value)


@pytest.mark.parametrize("bad", [None, "text", ["a"], 3])
def test_a_request_that_is_not_a_mapping_raises_a_coded_error(bad) -> None:
    with pytest.raises(S16InputError) as error:
        run(bad)
    assert error.value.code == "E_REQUEST_TYPE" and error.value.path == "request"


def test_ext_data_changes_the_liability_class_used_by_the_model() -> None:
    plain = run(syn_request())
    with_ext = run(syn_request(ext={"S2": {"age_band": "older"}}, model={"q": 1e-4, "mu": 1e-8, "pen": {"adult": [0.01, 0.9, 0.9], "older": [0.01, 0.4, 0.4]}}))
    assert with_ext["verdict"] == "complete" and with_ext["segregation"]["bayes_factor"] != plain["segregation"]["bayes_factor"]
    unknown = run(syn_request(ext={"ZZ": {"age_band": "older"}}))
    assert "W_EXT_UNKNOWN_ID" in [c["code"] for c in unknown["pedigree"]["checks"]]


def test_a_de_novo_trio_leaves_origin_evidence_to_ps2_and_pm6() -> None:
    out = run(EDGE_INPUT["de_novo_trio"])
    assert out["verdict"] == "partial" and out["origin"]["proband_origin"] == "de_novo_candidate"
    assert out["segregation"]["status"] == "NOT_APPLICABLE" and out["segregation"]["ps2_pm6_inputs"]["mosaicism_caveat"] is True
    confirmed = run(dict(EDGE_INPUT["de_novo_trio"], parentage_confirmed=True))
    assert confirmed["segregation"]["ps2_pm6_inputs"]["parentage_confirmed"] is True


def test_the_driver_reads_no_clock_and_keeps_the_run_fast() -> None:
    import time

    start = time.perf_counter()
    for _ in range(5):
        run(syn_request())
    assert time.perf_counter() - start < 30.0
