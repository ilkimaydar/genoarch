"""SF4 task 5: the pinned crosswalk, read from a synthetic fixture only; licence readings stay UNVERIFIED."""

import copy
import re

import pytest
from genoarch_interop_ext import Crosswalk, CrosswalkError, OptionNotBuilt, Settings
from genoarch_interop_ext.crosswalk import SHAPES, SOURCE_LICENCES, gene_keys, is_synthetic
from genoarch_resources import LicenceClass, Pin

from .helpers import load_example


@pytest.fixture(scope="module")
def doc():
    return load_example("crosswalk.synthetic.json", drop_notice=False)


@pytest.fixture(scope="module")
def xw(doc):
    return Crosswalk.from_document({k: v for k, v in doc.items() if k != "synthetic_notice"})


def test_the_fixture_is_synthetic_and_shaped(doc, xw):
    assert is_synthetic(doc) and xw.source_kind == "SYNTHETIC" and len(xw.genes) == 3 and len(xw.diseases) == 3


def test_a_gene_maps_to_each_target_or_abstains(xw):
    assert xw.map_gene("HGNC:9990001", "ensembl_gene_id")["value"] == "ENSG00000999001"
    assert xw.map_gene("HGNC:9990001", "uniprot_accession")["value"] == "Q9ZZ91"
    for hgnc, target in (("HGNC:9990003", "ncbi_gene_id"), ("HGNC:0000000", "ensembl_gene_id"), ("HGNC:9990001", "symbol"), (7, "ncbi_gene_id")):
        result = xw.map_gene(hgnc, target)
        assert result["value"] is None and result["abstention"]["code"] == "E_XW_NO_MAPPING"


def test_the_default_gene_key_is_hgnc_and_the_ensembl_policy_changes_it(xw):
    default = xw.gene_key("HGNC:9990001")
    other = xw.gene_key("HGNC:9990001", Settings(identifier_policy="ensembl_gene_key"))
    assert default["key"] == "HGNC:9990001" and other["key"] == "ENSG00000999001"
    assert default["default_assumed"][0]["basis"] == "DEFAULT_ASSUMED" and other["default_assumed"][0]["basis"] == "CALLER_SET"
    assert xw.gene_key("HGNC:9990003", Settings(identifier_policy="ensembl_gene_key"))["key"] is None
    assert xw.gene_key("HGNC:0000000")["key"] is None
    assert [k["key"] for k in gene_keys(xw, ["HGNC:9990002", "HGNC:9990001"])] == ["HGNC:9990002", "HGNC:9990001"]


def test_a_disease_curie_is_kept_as_given_with_its_mondo_cross_references(xw):
    assert xw.disease_key("MIM:999002")["key"] == "MIM:999002" and xw.disease_key("MIM:999002")["mondo"] == ["MONDO:9990002", "MONDO:9990003"]
    assert xw.disease_key("nope")["abstention"]["code"] == "E_XW_NO_MAPPING"


def test_mondo_as_key_works_only_for_a_single_mapping(xw):
    policy = Settings(identifier_policy="mondo_disease_key")
    assert xw.disease_key("MIM:999001", policy)["key"] == "MONDO:9990001"
    many, none = xw.disease_key("MIM:999002", policy), xw.disease_key("Orphanet:999003", policy)
    assert many["key"] is None and many["abstention"]["reason"] == "ambiguous_mapping" and none["key"] is None


def test_the_public_rest_option_is_not_built(xw):
    with pytest.raises(OptionNotBuilt):
        xw.gene_key("HGNC:9990001", Settings(identifier_policy="public_rest_hgvs"))


def test_the_pin_is_a_checksum_pin_that_detects_a_change(doc, xw):
    pin = xw.pin()
    assert isinstance(pin, Pin) and re.fullmatch(r"[0-9a-f]{64}", pin.sha256) and xw.verify_pin(pin)
    changed = copy.deepcopy(doc)
    changed.pop("synthetic_notice")
    changed["genes"][0]["symbol"] = "SYNGENE9"
    assert not Crosswalk.from_document(changed).verify_pin(pin)
    assert xw.pin("other.json").sha256 == pin.sha256


def test_the_loader_refuses_bad_documents_with_codes(doc):
    base = {k: v for k, v in doc.items() if k != "synthetic_notice"}

    def broken(**changes):
        data = copy.deepcopy(base)
        data.update(changes)
        return data

    cases = [
        ("E_XW_FORMAT", ["not a mapping"]),
        ("E_XW_FORMAT", broken(source_kind="OTHER")),
        ("E_XW_FORMAT", broken(genes=[{"symbol": "X"}])),
        ("E_XW_FORMAT", broken(genes=[{"hgnc_id": "HGNC:1", "extra": 1}])),
        ("E_XW_SHAPE", broken(genes=[{"hgnc_id": "hgnc-1"}])),
        ("E_XW_SHAPE", broken(genes=[{"hgnc_id": "HGNC:1", "uniprot_accession": "zzz"}])),
        ("E_XW_SHAPE", broken(diseases=[{"curie": "MIM:1", "mondo": []}])),
        ("E_XW_SHAPE", broken(diseases=[{"curie": "MIM:999001", "mondo": ["MONDO:1"]}])),
        ("E_XW_DUPLICATE", broken(genes=[{"hgnc_id": "HGNC:1"}, {"hgnc_id": "HGNC:1"}])),
        ("E_XW_DUPLICATE", broken(genes=[{"hgnc_id": "HGNC:1", "ncbi_gene_id": "5"}, {"hgnc_id": "HGNC:2", "ncbi_gene_id": "5"}])),
        ("E_XW_DUPLICATE", broken(diseases=[{"curie": "MIM:999001", "mondo": []}, {"curie": "MIM:999001", "mondo": []}])),
    ]
    for code, document in cases:
        with pytest.raises(CrosswalkError) as info:
            Crosswalk.from_document(document)
        assert info.value.code == code


def test_licences_are_unverified_except_the_one_the_spec_lists(xw):
    rows = {r["source"]: r for r in xw.licences()}
    assert rows["MONDO"]["licence_class"] == LicenceClass.OPEN_CC_BY.value and "not re-read" in rows["MONDO"]["reading"]
    assert all(r["licence_class"] == "UNKNOWN" and "UNVERIFIED" in r["reading"] for name, r in rows.items() if name != "MONDO")
    assert len(SOURCE_LICENCES) == len(rows) and {"ensembl_gene_id", "mondo_id"} <= set(SHAPES)
