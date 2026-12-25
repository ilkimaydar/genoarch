"""Defaults, the wording scanner, the table review life cycle and the licence wiring (S09 B2 and B7)."""

import copy
from datetime import datetime, timezone

import pytest
from genoarch_target_ext import defaults, licence_wiring, scopeguard, table_review
from genoarch_target_ext.defaults import DECISIONS, DEFAULT_SETTINGS, Settings

# ---- defaults ------------------------------------------------------------------------------------------------------------------------------------


def test_every_decision_has_an_id_a_default_and_a_source():
    assert len(DECISIONS) == 9
    for d in DECISIONS:
        assert d.decision_id and d.default and d.source and d.alternatives
        assert d.default not in d.alternatives


def test_default_settings_are_labelled_default_assumed_and_a_changed_one_is_caller_set():
    for d in DECISIONS:
        assert DEFAULT_SETTINGS.label(d.key) == "DEFAULT_ASSUMED"
        changed = DEFAULT_SETTINGS.changed(**{d.key: d.alternatives[0]})
        assert changed.label(d.key) == "CALLER_SET"
        assert changed.assumption(d.key)["decision"] == d.decision_id


def test_a_value_outside_the_listed_ones_is_refused_and_an_unknown_key_too():
    with pytest.raises(ValueError):
        Settings(table_state="signed")
    with pytest.raises(ValueError):
        DEFAULT_SETTINGS.changed(no_such_decision="x")


def test_unverified_readings_cover_the_licence_flagged_sources():
    assert {"LIC-G2P", "LIC-CLINGEN", "LIC-DEPMAP", "LIC-OT-RETENTION", "LIC-PHAROS"} <= set(defaults.UNVERIFIED_READINGS)


# ---- wording scanner -------------------------------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "text",
    [
        "take the best " + "do" + "se",
        "This is " + "sa" + "fe",
        "the " + "diagn" + "osis is X",
        "We " + "recomm" + "end this",
        "presc" + "ribe drug X",
        "des" + "ign a compound that binds",
        "it " + "cur" + "es",
        "patient-" + "ready output",
        "a " + "clin" + "ical result",
        "TREAT" + "MENT plan",
    ],
)
def test_scanner_flags_forbidden_wording(text):
    assert scopeguard.scan_text(text)


@pytest.mark.parametrize(
    "text",
    [
        "Research use only; not a " + "treat" + "ment recommendation.",
        "not " + "clin" + "ical advice",
        "no " + "diagn" + "osis, no " + "treat" + "ment advice",
        "it " + "recomm" + "ends no therapy, gives no " + "do" + "se and designs no compound",
        "plain words about a gene",
    ],
)
def test_scanner_lets_negated_refusals_through(text):
    assert scopeguard.scan_text(text) == []


def test_scanner_folds_look_alikes_and_zero_width_characters():
    assert scopeguard.scan_text("di\u200bagn" + "osis")
    assert scopeguard.scan_text("\uff44\uff49\uff41\uff47\uff4e" + "osis")


def test_scanner_masks_only_the_named_gene_copy_number_dataset():
    assert scopeguard.scan_text("ClinGen " + "do" + "sage snapshot (via 4c)") == []
    assert scopeguard.scan_text("a " + "do" + "sage of 5 mg")


def test_scan_tree_reads_keys_and_values_and_lists():
    tree = {"ok": ["fine", {"note": "a " + "cur" + "e claim"}], "do" + "se": 1}
    paths = {p for p, _, _ in scopeguard.scan_tree(tree)}
    assert "$.ok[1].note" in paths and "$.do" + "se" in paths


# ---- table review (B2) -----------------------------------------------------------------------------------------------------------------------------


def test_shipped_table_is_a_draft_and_the_oracle_agrees_with_the_engine_everywhere():
    data = table_review.shipped_table()
    report = table_review.review_report(data)
    assert report["state"] == "draft_unsigned" and report["reviewed"] is False
    assert report["assumptions"][0]["label"] == "DEFAULT_ASSUMED" and report["assumptions"][0]["decision"] == "OD-056"
    cases, mismatches = table_review.differential_check()
    assert cases > 100 and mismatches == []


def test_the_review_module_has_no_function_that_signs():
    assert not [n for n in dir(table_review) if callable(getattr(table_review, n)) and n.lower().startswith(("sign", "approve"))]


def test_a_signed_record_must_match_the_table_digest():
    data = table_review.shipped_table()
    role = table_review.REVIEWER_ROLES[0]
    good = table_review.ReviewRecord("signed_by_expert_reviewer", role, "2026-12-25", data.digest())
    signed = table_review.shipped_table(good)
    assert table_review.verify_review(signed) == []
    settings = DEFAULT_SETTINGS.changed(table_state="signed_by_expert_reviewer")
    assert table_review.review_report(signed, settings)["reviewed"] is True
    stale = table_review.shipped_table(table_review.ReviewRecord("signed_by_expert_reviewer", role, "2026-12-25", "0" * 64))
    assert any("stale" in p for p in table_review.verify_review(stale))


def test_the_signed_setting_without_a_signed_record_is_a_problem():
    settings = DEFAULT_SETTINGS.changed(table_state="signed_by_expert_reviewer")
    report = table_review.review_report(table_review.shipped_table(), settings)
    assert report["reviewed"] is False and report["problems"]


def test_a_draft_record_that_carries_review_fields_is_inconsistent():
    rec = table_review.ReviewRecord("draft_unsigned", "x", None, None)
    assert table_review.verify_review(table_review.shipped_table(rec))


def test_changing_one_cell_changes_the_digest():
    data = table_review.shipped_table()
    table = copy.deepcopy({r: dict(c) for r, c in data.table.items()})
    row = next(iter(table))
    cls = next(iter(table[row]))
    table[row][cls] = "x" if table[row][cls] != "x" else "+"
    changed = table_review.RuleTableData(data.version, table, data.conditions, data.direction)
    assert changed.digest() != data.digest()


# ---- licence wiring (B7) ---------------------------------------------------------------------------------------------------------------------------


def test_tags_cover_fourteen_sources_and_the_register_wins_by_default():
    tags = licence_wiring.tag_sources(licence_wiring.load_register())
    assert len(tags) == 14
    by_key = {t["source_id"]: t for t in tags}
    assert by_key["gnomad_constraint"]["spec_class"] == "A" and by_key["gnomad_constraint"]["effective_class"] == by_key["gnomad_constraint"]["register_class"]
    assert len(licence_wiring.conflicts(tags)) >= 4


def test_the_authority_setting_changes_the_effective_class():
    register = licence_wiring.load_register()
    default = {t["source_id"]: t["effective_class"] for t in licence_wiring.tag_sources(register)}
    spec = {t["source_id"]: t["effective_class"] for t in licence_wiring.tag_sources(register, DEFAULT_SETTINGS.changed(licence_authority="spec_wins"))}
    closed = {t["source_id"]: t["effective_class"] for t in licence_wiring.tag_sources(register, DEFAULT_SETTINGS.changed(licence_authority="fail_closed"))}
    assert default != spec and default != closed
    order = {"A": 0, "B": 1, "C": 2, "D": 3}
    assert all(order[closed[k]] >= order[spec[k]] for k in closed)


def test_a_register_row_whose_terms_are_unread_fails_closed_to_d():
    tags = {t["source_id"]: t for t in licence_wiring.tag_sources(licence_wiring.load_register())}
    assert tags["uniprot"]["register_status"] != "VERIFIED_OPEN" and tags["uniprot"]["register_class"] == "D"


def test_class_c_claims_are_not_assessed_while_the_panel_is_off(s09_outputs):
    out = s09_outputs[0]
    gated = licence_wiring.apply_panel_gate(out)
    assert gated["decision"] == out["decision"] and gated["direction"] == out["direction"]
    on = licence_wiring.apply_panel_gate(out, DEFAULT_SETTINGS.changed(share_alike_panel="on_accept_share_alike"))
    assert on["negative_evidence"] == out["negative_evidence"]


def test_pharos_off_sends_no_request():
    class Boom:
        def send(self, request):
            raise AssertionError("a request was sent")

    result = licence_wiring.pharos_context_label("GENE_A", DEFAULT_SETTINGS, Boom(), lambda: datetime(2026, 12, 25, tzinfo=timezone.utc))
    assert result["status"] == "NOT_ASSESSED_LICENCE" and result["requests_sent"] == 0 and result["assumptions"][0]["label"] == "DEFAULT_ASSUMED"


def test_pharos_on_keeps_the_label_url_and_hash_only():
    import json

    from genoarch_connectors.fixtures_io import SYNTHETIC, Fixture
    from genoarch_connectors.transports import ReplayTransport
    from genoarch_connectors.wire import Response, canonical_json_bytes

    adapter = licence_wiring.PharosAdapter()
    request = adapter.build_request(gene_symbol="GENE_A")
    body = canonical_json_bytes({"data": {"target": {"symbol": "GENE_A", "tdl": "Tdark"}}})
    fixture = Fixture(SYNTHETIC, "SYNTHETIC_pharos", adapter.name, request, Response(200, (("content-type", "application/json"),), body), {})
    settings = DEFAULT_SETTINGS.changed(pharos="on_context_label_only")
    result = licence_wiring.pharos_context_label("GENE_A", settings, ReplayTransport([fixture]), lambda: datetime(2026, 12, 25, tzinfo=timezone.utc))
    assert result["status"] == "ASSESSED" and result["tdl"] == "Tdark" and result["requests_sent"] == 1
    assert set(result["kept"]) == {"label", "url", "query", "response_hash"}
    assert "Tdark" not in json.dumps({k: v for k, v in result.items() if k not in ("tdl", "kept")})


def test_a_pharos_label_in_the_verdict_path_is_found(s09_outputs):
    assert licence_wiring.taint_scan(s09_outputs[0]) == []
    tainted = copy.deepcopy(s09_outputs[0])
    tainted["mechanism"]["pharos"] = "Tclin"
    assert licence_wiring.taint_scan(tainted)
