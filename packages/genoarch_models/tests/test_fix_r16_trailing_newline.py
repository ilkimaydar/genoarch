"""NEW15-IMP106-01: a value that ends in a newline is refused at the eight places that matched a pattern ending in a dollar sign with re.match.

Python lets a dollar sign match just before a final newline, so `re.match(r"^[a-z]+$", "ok\\n")` matched. The same constants used as a pydantic
pattern refuse it, and the messages at these places say "plain label" or "gene symbol and nothing else". One test per place sends a value of the
right shape plus one trailing newline; each is paired with the same value without it, which stays accepted. None of the callers reads a file line:
they take JSON fields of a provider response, identifiers typed into a request, or parameters of the packaged registry.
"""
import copy

import pytest
from genoarch_models import AdapterInputError, ResponseParseError, can_call, get_adapter, parse_registry

from ._helpers import FIXTURE_REVISION, HAI_DEF_DECISION, TODAY, context, example, full_operator, operator, raw_registry, resolved_context


def request_for(name, raw):
    adapter = get_adapter(name)
    return adapter, adapter.prepare_request(adapter.validate_input(raw), retrieval_date=TODAY, model_revision=FIXTURE_REVISION, synthetic=True)


def cellgemma_input(**changes):
    raw = copy.deepcopy(example("cellgemma"))
    raw.update(changes)
    return raw


def registry_with(model_id, rule, param, value):
    raw = raw_registry()
    entry = next(item for item in raw["entries"] if item["id"] == model_id)
    spec = next(item for item in entry["rules"] if item["rule"] == rule)
    spec["params"][param] = value
    return parse_registry(raw)


# ---- the three response readers (a JSON field of a provider response, never a file line) -----------------------------------------------------


@pytest.mark.parametrize("label", ["rna_seq", "rna_seq\n"])
def test_alphagenome_reads_an_output_type_only_without_a_trailing_newline(label):
    adapter, request = request_for("alphagenome", example("alphagenome"))
    body = {"tracks": [{"output_type": label, "ref_value": 1, "alt_value": 2}]}
    if label.endswith("\n"):
        with pytest.raises(ResponseParseError):
            adapter.parse_response(body, request)
    else:
        assert adapter.parse_response(body, request).result["tracks"][0]["output_type"] == label


@pytest.mark.parametrize("label", ["likely_benign", "likely_benign\n"])
def test_alphamissense_reads_a_class_label_only_without_a_trailing_newline(label):
    adapter, request = request_for("alphamissense", example("alphamissense"))
    body = {"found": True, "score": 0.5, "class_label": label}
    if label.endswith("\n"):
        with pytest.raises(ResponseParseError):
            adapter.parse_response(body, request)
    else:
        assert adapter.parse_response(body, request).result["class_label"] == label


@pytest.mark.parametrize("token", ["+GENEA1", "+GENEA1\n"])
def test_cellgemma_reads_a_ranked_gene_token_only_without_a_trailing_newline(token):
    adapter, request = request_for("cellgemma", example("cellgemma"))
    if token.endswith("\n"):
        with pytest.raises(ResponseParseError):
            adapter.parse_response({"ranked_tokens": [token]}, request)
    else:
        assert adapter.parse_response({"ranked_tokens": [token]}, request).result["ranked"][0]["gene"] == "GENEA1"


@pytest.mark.parametrize("gene", ["GENEA1", "GENEA1\n"])
def test_cellgemma_reads_a_decoded_gene_key_only_without_a_trailing_newline(gene):
    adapter, request = request_for("cellgemma", example("cellgemma"))
    body = {"ranked_tokens": ["+GENEA1"], "decoded": {"tahoe": {gene: 1.0}}}
    if gene.endswith("\n"):
        with pytest.raises(ResponseParseError):
            adapter.parse_response(body, request)
    else:
        assert adapter.parse_response(body, request).result["decoded"]["tahoe"] == {gene: 1.0}


# ---- the perturbation name typed into a CellGemma request ------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("kind", "name", "fragment"),
    [("drug", "CHEMBL25", "ChEMBL identifier"), ("gene_knockdown", "GENEA1", "gene symbol"), ("cytokine", "IL6", "gene symbol")],
)
def test_cellgemma_names_a_perturbation_only_without_a_trailing_newline(kind, name, fragment):
    adapter = get_adapter("cellgemma")
    assert adapter.validate_input(cellgemma_input(perturbation={"kind": kind, "name": name})).perturbation.name == name
    with pytest.raises(AdapterInputError) as raised:
        adapter.validate_input(cellgemma_input(perturbation={"kind": kind, "name": name + "\n"}))
    assert fragment in str(raised.value)


# ---- the gate: an id in a message, and two parameters of the registry that become the target of a resolving action ----------------------------


def test_an_unknown_model_id_that_ends_in_a_newline_is_replaced_by_the_placeholder():
    decision = can_call("no_such_model\n", operator(), context())
    assert decision.model_id == "<invalid_id>" and decision.reason_tags == ("unknown_model:<invalid_id>",)
    assert can_call("no_such_model", operator(), context()).model_id == "no_such_model"


def test_a_passed_on_terms_name_with_a_trailing_newline_gives_a_resolving_action_without_a_target():
    registry = registry_with("medgemma2", "per_user_terms", "terms", "hai_def_flow_down\n")
    decision = can_call("medgemma2", full_operator(), resolved_context(accepted_terms=frozenset()), registry=registry)
    assert [(item.action.value, item.target) for item in decision.resolves_with] == [("accept_terms", None)]
    clean = can_call("medgemma2", full_operator(), resolved_context(accepted_terms=frozenset()))
    assert [(item.action.value, item.target) for item in clean.resolves_with] == [("accept_terms", "hai_def_flow_down")]


def test_an_owner_decision_name_with_a_trailing_newline_gives_a_resolving_action_without_a_target():
    registry = registry_with("medgemma2", "hai_def_flow_down", "decision", HAI_DEF_DECISION + "\n")
    decision = can_call("medgemma2", operator(gates_accepted=frozenset({"medgemma2"})), resolved_context(), registry=registry)
    assert [(item.action.value, item.target) for item in decision.resolves_with] == [("owner_decide", None)]
    clean = can_call("medgemma2", operator(gates_accepted=frozenset({"medgemma2"})), resolved_context())
    assert [(item.action.value, item.target) for item in clean.resolves_with] == [("owner_decide", HAI_DEF_DECISION)]
