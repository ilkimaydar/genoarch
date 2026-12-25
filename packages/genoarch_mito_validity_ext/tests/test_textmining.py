"""SB3-12: name forms, normalised mentions and the switched-off adapters. SYNTHETIC data only."""

import json

import genoarch_mito_validity_ext as ext
import pytest
from genoarch_connectors.errors import InvalidArgumentError, ParseError
from genoarch_mito_validity import LiteratureRecord, variant_forms


def test_mt_forms_for_a_chrm_id():
    assert ext.mt_forms("MT-3243-A-G") == ["3243A>G", "A3243G", "NC_012920.1:m.3243A>G", "m.3243A>G"]
    assert ext.mt_forms("1-100-A-G") == [] and ext.mt_forms("MT-3243-A-X") == [] and ext.mt_forms("") == []


def test_all_forms_is_sorted_unique_and_adds_aliases():
    forms = ext.all_forms("MT-3243-A-G", aliases=["rs0000001"])
    assert forms == sorted(set(forms)) and "m.3243A>G" in forms
    assert set(variant_forms("MT-3243-A-G")) <= set(forms)
    assert "rs0000001" in forms or any("0000001" in f for f in forms)


def test_match_text_finds_whole_names_only():
    forms = ext.all_forms("MT-3243-A-G")
    assert ext.match_text("Carriers of m.3243A>G were studied.", forms).matched
    assert not ext.match_text("The m.3243A>GG notation is a typo.", forms).matched


def test_pubtator_refuses_until_terms_are_read_and_builds_no_variant_request():
    search = ext.PubTatorSearch()
    with pytest.raises(InvalidArgumentError):
        search.build_request(gene="SYN_G", terms_read=False)
    with pytest.raises(InvalidArgumentError):
        search.build_request(gene="SYN G;drop", terms_read=True)
    request = search.build_request(gene="SYN_G", terms_read=True)
    assert request.params == (("text", "SYN_G"),) and "@" not in request.url
    assert ext.PUBTATOR_POLICY.licence_class == "D" and "UNVERIFIED" in ext.PUBTATOR_POLICY.licence_note


def _body(**mention):
    base = {"pmid": "9000001", "kind": "variant", "text": "m.3243A>G", "identifier": "MT-3243-A-G", "section": "abstract"}
    base.update(mention)
    return json.dumps({"mentions": [base]}).encode()


def test_litvar_fixture_parses_into_the_normalised_shape_and_refuses_the_rest():
    parsed = ext.parse_litvar_fixture(_body())
    assert parsed[0].identifier == "MT-3243-A-G"
    for bad in (b"not json", b"[]", _body(pmid="abc"), _body(kind="drug"), _body(section="title"), _body(text="")):
        with pytest.raises(ParseError):
            ext.parse_litvar_fixture(bad)


def test_apply_mentions_raises_the_basis_and_never_lowers_it():
    gene_only = LiteratureRecord(id="PMID:9000001", first_index="2020-01-01", first_pub="2020-01-01", match_basis="gene_only")
    full = LiteratureRecord(id="PMID:9000002", first_index="2020-01-01", first_pub="2020-01-01", match_basis="fulltext_results")
    mentions = ext.parse_litvar_fixture(_body()) + ext.parse_litvar_fixture(_body(pmid="9000002"))
    on = ext.Settings(text_mining_terms_read=True)
    out = ext.apply_mentions([gene_only, full], mentions, variant_ids=["mt-3243-a-g"], settings=on)
    assert [r.match_basis for r in out] == ["abstract", "fulltext_results"]
    assert [r.match_basis for r in ext.apply_mentions([gene_only, full], mentions, variant_ids=["MT-3243-A-G"])] == ["gene_only", "fulltext_results"]
    other = ext.apply_mentions([gene_only], mentions, variant_ids=["MT-1-A-C"], settings=on)
    assert other[0].match_basis == "gene_only" and other[0].text == gene_only.text


def test_mt_target_lets_the_4d_engine_match_a_chrm_variant():
    from genoarch_mito_validity import FunctionSource, S4dInput, run_4d

    target = ext.mt_target("SYN_G", "MT-3243-A-G")
    assert target == {"gene": "SYN_G", "variant": {"hgvs": "m.3243A>G"}}
    rec = LiteratureRecord(id="PMID:1", first_index="2020-01-01", first_pub="2020-01-01", match_basis="abstract", text="Carriers of m.3243A>G were described.")
    inp = S4dInput(case_id="syn", targets=[target], params={"egress": "E2"}, egress_consent={"ledger_id": "led_syn_0001"}, cgr_ceiling="E2")
    out = run_4d(inp, FunctionSource("synthetic", lambda q: [rec]))
    assert "m.3243A>G" in out.records[0].match.forms
    for bad in ("MT-3243-A", "1-100-A-G", "", "MT-3243-A-G; extra"):
        with pytest.raises(ValueError) as caught:
            ext.mt_target("SYN_G", bad)
        assert bad not in str(caught.value) or bad == ""
