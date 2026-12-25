"""The outbound guard (SB12 4.1 item 2): a closed key list, value shapes, no variant or sequence, a digest for each query sent, no network by default."""

from pathlib import Path

import pytest
from genoarch_translation import Egress, OutboundRefused, egress, texts, vocab

PACKAGE = Path(__file__).resolve().parents[1]


def test_a_clean_payload_is_recorded_with_a_digest():
    out = Egress().send({"gene_symbol": ["GENE_A"], "disease_term": "SYNTH syndrome 1", "page_size": 50}, "registry.example")
    assert out.dest == "registry.example"
    assert out.keys == ["disease_term", "gene_symbol", "page_size"]
    assert out.query_sha256.startswith("sha256:") and len(out.query_sha256) == 71


def test_the_digest_does_not_depend_on_key_order_and_changes_with_content():
    a = egress.query_digest({"gene_symbol": ["G"], "nct_id": "X1"})
    assert a == egress.query_digest({"nct_id": "X1", "gene_symbol": ["G"]})
    assert a != egress.query_digest({"gene_symbol": ["H"], "nct_id": "X1"})


@pytest.mark.parametrize(
    "payload,reason",
    [
        ({"case_id": "SYNTH-1"}, "key_not_allowed"),
        ({"phenotype": "seizure"}, "key_not_allowed"),
        ({"gene_symbol": "7-100000100-C-T"}, "variant_string_in_value"),
        ({"keyword": "NM_000123.4:c.123A>G"}, "variant_string_in_value"),
        ({"keyword": "ACGTACGTACGTACGTAC"}, "sequence_in_value"),
        ({"gene_symbol": 5}, "value_shape"),
        ({"gene_symbol": "has space"}, "value_shape"),
        ({"page_size": 0}, "value_shape"),
        ({"page_size": 10**6}, "value_shape"),
        ({"page_size": True}, "value_shape"),
        ({"keyword": ["fine", "bad;"[0] + "\n"]}, "value_shape"),
    ],
)
def test_refusals_name_the_key_and_reason_and_send_nothing(payload, reason):
    sent = []
    guard = Egress(lambda dest, body: sent.append((dest, body)))
    with pytest.raises(OutboundRefused) as err:
        guard.send(payload, "registry.example")
    assert err.value.reason == reason
    assert sent == [] and guard.sent == []
    assert str(err.value) == texts.SB12_REFUSALS["SB12-REFUSE-OUTBOUND"].format(key=err.value.key)


def test_the_refusal_message_never_carries_the_value():
    with pytest.raises(OutboundRefused) as err:
        Egress().send({"gene_symbol": "7-100000100-C-T"}, "d")
    assert "100000100" not in str(err.value)


def test_an_injected_transport_receives_a_copy_only_after_the_guard_passes():
    seen = []
    guard = Egress(lambda dest, body: seen.append((dest, body)))
    payload = {"nct_id": "SYNTH-NCT00000001"}
    guard.send(payload, "registry.example")
    payload["nct_id"] = "changed"
    assert seen == [("registry.example", {"nct_id": "SYNTH-NCT00000001"})]


def test_the_default_transport_refuses(monkeypatch):
    monkeypatch.delenv("GENOARCH_ALLOW_NETWORK", raising=False)
    with pytest.raises(egress.NetworkRefusedError, match="network access is off"):
        egress.default_transport("registry.example", {})
    monkeypatch.setenv("GENOARCH_ALLOW_NETWORK", "1")
    with pytest.raises(egress.NetworkRefusedError, match="no live client"):
        egress.default_transport("registry.example", {})


def test_the_test_session_refuses_sockets():
    import socket

    with pytest.raises(OSError, match="refuse network"):
        socket.create_connection(("127.0.0.1", 9))


def test_importing_the_package_loads_no_network_module_that_was_not_already_loaded(fresh_interpreter):
    """A fresh interpreter compared ``sys.modules`` before and after the import and named only the network modules the import added."""
    assert fresh_interpreter["network_modules_added"] == []


def test_outbound_keys_are_the_ten_closed_keys():
    assert set(vocab.OUTBOUND_KEYS) == {
        "gene_symbol",
        "disease_id",
        "disease_term",
        "drug_id",
        "nct_id",
        "opportunity_number",
        "keyword",
        "status_filter",
        "page_size",
        "page_token",
    }


def test_the_page_size_cap_is_1000_at_both_edges():
    # VER14-F20: the cap changed to 100000 left every test green; only 0 and 10**6 were tried.
    assert egress.MAX_PAGE_SIZE == 1000
    for size in (1, 999, 1000):
        assert egress.outbound_findings({"page_size": size}) == []
    for size in (0, -1, 1001, 1024):
        assert egress.outbound_findings({"page_size": size}) == [("page_size", "value_shape")]
