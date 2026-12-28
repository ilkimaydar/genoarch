"""15l (claim audit) and the claim-record emitter: SB13 tests L01 to L09 in spirit, including the planted-defect harness of AT-15L on synthetic claims."""

import datetime as dt

import genoarch_translation_ext as T
import pytest
from genoarch_translation_ext import evaluation as EV
from genoarch_translation_ext.claims import AuditEnv, Citation, build_15l, make_claim_record
from pydantic import ValidationError

from .helpers import CLAIMS_PIN, example, load

SPEC_CLAIMS = {c["key"]: c for c in load("claims.synthetic.json")["claims"]}


def rows_by_key():
    ids = {T.item_key("S15l", f"claim:{key}", "claim", c["origin"], "renderer"): key for key, c in SPEC_CLAIMS.items()}
    return {ids[r["claim_id"]]: r for r in example().blocks["s15l"]["rows"]}


@pytest.mark.parametrize("key", sorted(SPEC_CLAIMS))
def test_each_planted_claim_gets_the_result_its_fixture_expects(key):
    row = rows_by_key()[key]
    expect = SPEC_CLAIMS[key]["expect"]
    kind, _, detail = expect.partition(":")
    assert row["result"] == kind
    if kind == "fail":
        assert row["reasons"] == [detail]
    else:
        assert row["reasons"] == [] and row["flags"] == (detail.split("+") if detail else [])


def test_one_failing_claim_per_reason_and_the_counts_and_the_gate():
    audit = example().blocks["s15l"]
    reasons = sorted(r for row in audit["rows"] for r in row["reasons"])
    assert reasons == ["NO_REF", "NUMBER_MISMATCH", "NUMBER_MISMATCH", "REF_AFTER_ASOF", "REF_NOT_FOUND", "RETRACTED_REF"]
    assert [audit[k]["value"] for k in ("n_claims", "n_fail", "n_unsupported", "n_preprint")] == [13, 6, 1, 1]
    assert audit["export_gate"] == "banner" and audit["reporting_links"] == ["TRIPOD_LLM"] and audit["semantic_check"] == "not_performed"
    assert audit["fixed"] == ["claim_audit_note"] and audit["pins"] == [CLAIMS_PIN] and audit["outbound_queries"] == []


def test_flags_do_not_fail_a_claim_and_a_pass_means_structure_only():
    audit = example().blocks["s15l"]
    flagged = [r for r in audit["rows"] if r["flags"]]
    assert {f for r in flagged for f in r["flags"]} == {"preprint", "status_unchecked", "corrected", "published_version_exists", "undated_ref"}
    assert all(r["result"] == "pass" for r in flagged)
    assert "does not mean the source supports the sentence" in T.FIXED["claim_audit_note"]


def test_rows_are_ordered_by_claim_id_so_the_block_does_not_depend_on_the_input_order():
    ex = example()
    reversed_block = build_15l(ex.case, list(reversed(ex.claims)), ex.env, ex.blocks, claims_pin=CLAIMS_PIN)
    assert reversed_block == ex.blocks["s15l"]
    ids = [r["claim_id"] for r in reversed_block["rows"]]
    assert ids == sorted(ids)


def test_with_no_claim_records_the_block_is_abstained_with_the_exact_text_and_an_open_gate():
    ex = example()
    audit = build_15l(ex.case, [], ex.env, ex.blocks)
    assert audit["status"] == "ABSTAINED" and audit["abstentions"] == [T.abstention("S15L-NO_CLAIM_RECORDS")]
    assert audit["export_gate"] == "open" and audit["rows"] == [] and audit["n_claims"]["value"] == 0


def test_the_gate_is_open_with_no_failure_banner_on_internal_and_blocked_for_partner_share():
    ex = example()
    clean = [c for c in ex.claims if c["claim_id"] == T.item_key("S15l", "claim:c01", "claim", "template", "renderer")]
    assert build_15l(ex.case, clean, ex.env, ex.blocks, claims_pin=CLAIMS_PIN)["export_gate"] == "open"
    share = ex.case.model_copy(update={"profile": "partner_share"})
    blocked = build_15l(share, ex.claims, ex.env, ex.blocks, claims_pin=CLAIMS_PIN)
    assert blocked["export_gate"] == "blocked"
    with pytest.raises(T.Refused) as caught:
        T.gate_audit(blocked)
    assert str(caught.value) == T.refusal("S15L-REFUSE-AUDIT", n=6) and caught.value.event["code"] == "S15L-REFUSE-AUDIT"
    assert T.gate_audit(ex.blocks["s15l"]) is ex.blocks["s15l"]  # internal: a banner, not a refusal


def test_a_ref_dated_after_the_as_of_date_fails_and_one_on_the_date_passes():
    ex = example()
    env = AuditEnv(pin_dates={"1": dt.date(2026, 12, 23), "2": dt.date(2026, 12, 24)})
    claims = [
        make_claim_record("a", "template", "t", refs=[{"kind": "pin", "id": "1"}]),
        make_claim_record("b", "template", "t", refs=[{"kind": "pin", "id": "2"}]),
    ]
    rows = {r["claim_id"]: r["reasons"] for r in build_15l(ex.case, claims, env, {}, claims_pin=CLAIMS_PIN)["rows"]}
    assert sorted(map(tuple, rows.values())) == [(), ("REF_AFTER_ASOF",)]


def test_numbers_must_equal_the_formatted_measured_at_the_pointer():
    ex = example()
    dossier = {
        "s15j": {
            "n_returned": {"value": 8, "unit": "trials", "prov": ["pin:1"], "label": "derived"},
            "ratio": {"value": 0.123456789, "unit": "x", "prov": ["pin:1"], "label": "derived"},
        }
    }
    env = AuditEnv(pin_dates={"1": dt.date(2026, 12, 1)})
    ref = [{"kind": "pin", "id": "1"}]

    def audit(token, pointer):
        claim = make_claim_record("n", "template", "t", numbers=[{"token": token, "pointer": pointer}], refs=ref)
        return build_15l(ex.case, [claim], env, dossier, claims_pin=CLAIMS_PIN)["rows"][0]["reasons"]

    assert audit("8", "/s15j/n_returned") == [] and audit("0.123457", "/s15j/ratio") == []
    assert audit("9", "/s15j/n_returned") == ["NUMBER_MISMATCH"] and audit("8", "/s15j/missing") == ["NUMBER_MISMATCH"]
    assert audit("8", "/s15j/n_returned/value") == ["NUMBER_MISMATCH"]  # a pointer must reach the Measured, not a bare number
    assert T.format_number(8) == "8" and T.format_number(0.5) == "0.5" and T.format_number(1234567.0) == "1.23457e+06"


def test_a_retracted_citation_fails_and_a_corrected_one_only_flags():
    ex = example()
    env = AuditEnv(citations={"doi:10.0000/a": Citation(status="retracted", published=dt.date(2024, 1, 1)),
        "doi:10.0000/b": Citation(status="corrected", published=dt.date(2024, 1, 1)),
                              "pmid:1": Citation(status="clear", preprint=True, published=dt.date(2026, 3, 1))})  # fmt: skip
    claims = [
        make_claim_record(k, "model", "t", refs=[{"kind": kind, "id": i}])
        for k, kind, i in (("a", "doi", "10.0000/a"), ("b", "doi", "10.0000/b"), ("c", "pmid", "1"))
    ]
    rows = build_15l(ex.case, claims, env, {}, claims_pin=CLAIMS_PIN)["rows"]
    summary = sorted((tuple(r["reasons"]), tuple(r["flags"])) for r in rows)
    assert summary == [((), ("corrected",)), ((), ("preprint",)), (("RETRACTED_REF",), ())]


def test_a_fixed_claim_needs_no_ref_but_a_ref_to_a_ledger_stage_or_prov_event_is_checked_for_existence():
    ex = example()
    env = AuditEnv(ledger=["S04"], prov_events=[1, 2])
    claims = [make_claim_record("f", "fixed", "t"),
        make_claim_record("l", "template", "t", refs=[{"kind": "ledger", "id": "S04"}, {"kind": "prov_event", "id": "2"}]),
              make_claim_record("m", "template", "t", refs=[{"kind": "ledger", "id": "S99"}]),
              make_claim_record("n", "template", "t", refs=[{"kind": "prov_event", "id": "x"}])]  # fmt: skip
    rows = {r["claim_id"]: r for r in build_15l(ex.case, claims, env, {}, claims_pin=CLAIMS_PIN)["rows"]}
    results = sorted(r["result"] for r in rows.values())
    assert results == ["fail", "fail", "pass", "pass"] and all("undated_ref" not in r["flags"] for r in rows.values())


def test_the_emitter_keeps_the_hash_of_the_text_never_the_text_and_the_id_is_stable():
    record = make_claim_record("c01", "template", "Eight trial records were returned.", numbers=[{"token": "8", "pointer": "/s15j/n_returned"}])
    assert set(record) == {"claim_id", "origin", "text_sha256", "numbers", "refs"}
    assert "Eight" not in str(record) and record["text_sha256"] == T.shared.sha_text("Eight trial records were returned.")
    assert (
        record["claim_id"] == make_claim_record("c01", "template", "other words", numbers=[])["claim_id"]
    )  # the id does not depend on the text or the numbers
    assert record["claim_id"] != make_claim_record("c01", "human", "x")["claim_id"]
    with pytest.raises(ValidationError):
        make_claim_record("c", "robot", "t")


def test_a_non_empty_claim_set_needs_a_pin_for_its_counts():
    ex = example()
    with pytest.raises(ValueError):
        build_15l(ex.case, ex.claims, ex.env, ex.blocks)
    assert build_15l(ex.case.model_copy(update={"pins": {**ex.case.pins, "claims": 55}}), ex.claims, ex.env, ex.blocks)["pins"] == [55]


def test_the_preprint_mapping_for_europe_pmc_records_sets_no_status_beyond_the_one_given():
    assert T.epmc_to_citation({"source": "PPR", "firstPublicationDate": "2026-01-02"}) == {
        "status": "unchecked",
        "published": "2026-01-02",
        "preprint": True,
        "published_version": False,
    }
    assert T.epmc_to_citation({"source": "MED", "pubType": "journal article"}, "clear")["preprint"] is False
    assert T.epmc_to_citation({"pubType": "preprint"})["preprint"] is True


# ------------------------------------------------------------------ AT-15L on synthetic claims: 30 planted defects and 30 clean claims
def test_at_15l_every_defect_class_is_caught_and_no_clean_claim_fails():
    ex = example()
    env = AuditEnv(
        pin_dates={"1": dt.date(2026, 12, 1), "2": dt.date(2027, 1, 5)},
        ledger=["S04"],
        citations={"doi:10.0000/r": Citation(status="retracted", published=dt.date(2024, 1, 1))},
    )
    dossier = {"s15j": {"n": {"value": 7, "unit": "trials", "prov": ["pin:1"], "label": "derived"}}}
    good_ref = [{"kind": "pin", "id": "1"}]
    defects = {"NO_REF": dict(refs=[]), "REF_NOT_FOUND": dict(refs=[{"kind": "pin", "id": "77"}]), "REF_AFTER_ASOF": dict(refs=[{"kind": "pin", "id": "2"}]),
               "NUMBER_MISMATCH": dict(refs=good_ref, numbers=[{"token": "6", "pointer": "/s15j/n"}]),
               "RETRACTED_REF": dict(refs=[{"kind": "doi", "id": "10.0000/r"}])}  # fmt: skip
    claims, planted = [], {}
    for i in range(30):
        reason = list(defects)[i % 5]
        record = make_claim_record(f"bad{i}", "human", f"defective {i}", **defects[reason])
        claims.append(record)
        planted[record["claim_id"]] = reason
    for i in range(30):
        claims.append(make_claim_record(f"ok{i}", "template", f"clean {i}", numbers=[{"token": "7", "pointer": "/s15j/n"}], refs=good_ref))
    audit = build_15l(ex.case, claims, env, dossier, claims_pin=CLAIMS_PIN)
    observed = {r["claim_id"]: r["reasons"] for r in audit["rows"]}
    assert EV.catch_rate(planted, observed) == {"caught": 1.0, "false_fail": 0.0}
    assert audit["n_fail"]["value"] == 30 and audit["n_claims"]["value"] == 60
