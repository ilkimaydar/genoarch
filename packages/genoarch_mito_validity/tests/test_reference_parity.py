"""Parity with the SB3 reference script (backlog SB3-16): every rule that the reference implements is compared with the package, then the reference
itself is run in a fresh interpreter and must print `99 of 99 checks pass` (acceptance test A1). The reference files are byte copies of the SB3 examples."""

from __future__ import annotations

import subprocess
import sys
from datetime import date

import pytest
from genoarch_mito_validity import (
    UpdateNotice,
    asof_eligible,
    conflict_levels,
    contamination_gate,
    extract_counts,
    freq_benign,
    headline_of,
    hf_class,
    hgvs_m,
    mt_id,
    normalise_chrom,
    normalise_term,
    pair_state,
    parse_hgvs_m,
    pm2_state,
    pvs1_deletion,
    record_status,
    reference_state,
    route,
    run_4a,
    run_4c,
    span,
)
from genoarch_mito_validity.validity import S4cInput

from ._helpers import FIXTURES, gene_refs, load_json, load_reference, make_store, sb3_4a_input, sb3_genes, sb3_rows

REF = load_reference()
EX_4A = load_json("sb3_4a_mt_case.json")
EX_4C = load_json("sb3_4c_validity_case.json")
EX_4D = load_json("sb3_4d_literature_case.json")


def test_reference_script_prints_99_of_99():
    out = subprocess.run([sys.executable, "-I", str(FIXTURES / "sb3_checks.py")], capture_output=True, text=True, timeout=80, check=False)
    assert out.returncode == 0
    assert "99 of 99 checks pass" in out.stdout


@pytest.mark.parametrize("hf", [0.0, 0.05, 0.0999, 0.10, 0.5, 0.9499, 0.95, 0.9501, 1.0])
def test_hf_class_matches_reference(hf):
    assert hf_class(hf) == REF.hf_class(hf)


@pytest.mark.parametrize("cls", ["below_floor", "heteroplasmic", "homoplasmic"])
@pytest.mark.parametrize("ac,n", [(0, 56434), (1, 56434), (2, 56434), (1, 50000), (1, 49999), (700, 56434), (0, None)])
def test_pm2_matches_reference(cls, ac, n):
    expected = REF.pm2(ac, n, cls)
    assert pm2_state(ac if n else None, n, cls) == expected


@pytest.mark.parametrize("af", [0.0, 0.001, 0.00499, 0.005, 0.0099, 0.01, 0.0101, 0.5])
@pytest.mark.parametrize("marker", [False, True])
def test_freq_benign_matches_reference(af, marker):
    assert freq_benign(af, marker) == REF.freq_benign(af, marker)


@pytest.mark.parametrize("bounds", [(5100, 6200), (15900, 300), (3100, 3300), (3000, 3900), (2999, 3900), (16000, 200), (16000, 199), (1, 16569)])
@pytest.mark.parametrize("hf", [0.05, 0.1, 0.4, 0.95, 0.96])
def test_pvs1_matches_reference(bounds, hf):
    assert pvs1_deletion(bounds[0], bounds[1], hf, sb3_genes()) == REF.pvs1_del(bounds[0], bounds[1], hf, EX_4A["genes"])


@pytest.mark.parametrize("a,b", [(1, 5), (10, 10), (16560, 3), (16569, 1), (100, 90)])
def test_span_matches_reference(a, b):
    assert set(span(a, b)) == REF.span(a, b)


@pytest.mark.parametrize(
    "code", ["PM1", "PM3", "PP2", "PP5", "BP1", "BP3", "BP6", "PVS1", "PM2", "BA1", "BS1", "PS3", "PS4", "PP1", "PP3", "BP4", "PS2", "PM6"]
)
def test_route_matches_reference(code):
    assert route(code) == REF.route(code)


@pytest.mark.parametrize("cls", ["homoplasmic", "heteroplasmic", "below_floor"])
@pytest.mark.parametrize("contamination", [None, "none", "suspected"])
def test_contamination_gate_matches_reference(cls, contamination):
    assert contamination_gate(cls, contamination) == REF.mt_gate(cls, contamination)


def test_identifiers_match_reference():
    assert mt_id(3500, "A", "G") == REF.mt_key(3500, "A", "G")
    assert hgvs_m(3500, "A", "G") == REF.hgvs_m(3500, "A", "G")
    for text in ("NC_012920.1:m.3500A>G", "NC_012920.1:m.35A>T", "NC_012920.1:m.0X>G", "m.3500A>G", ""):
        assert parse_hgvs_m(text) == REF.parse_hgvs_m(text)
    for length in (16569, 16571, 16570, 1):
        assert reference_state(length) == REF.reference_state(length)
    for name in ("chrM", "M", "MT", "chrMT", "chr1", "1", "X"):
        assert normalise_chrom(name) == REF.norm_chrom(name)


def test_example_4a_outcomes_match_the_expected_block():
    out = run_4a(sb3_4a_input())
    by_id = {v.id: v for v in out.variants}
    for call_id, expected in EX_4A["expected"].items():
        variant = by_id[call_id]
        assert variant.hf.class_ == expected["hf_class"]
        codes = {(e.code, e.status) for e in variant.evidence}
        wanted = expected["codes"][0]
        if wanted == "PM2_Supporting":
            assert ("PM2", "automated") in codes
        elif wanted == "withheld_below_floor":
            assert ("PM2", "withheld") in codes
        elif wanted == "PVS1_VeryStrong":
            assert ("PVS1", "automated") in codes
        else:
            assert not {c for c in codes if c[0] in ("PM2", "PVS1") and c[1] == "automated"}
        assert set(expected["flags"]) <= set(variant.flags)
    assert any(e.code == "BA1" for e in by_id["MT-4100-T-C"].evidence)


def test_conflict_levels_match_reference_per_gene():
    rows = sb3_rows()
    for gene, expected in EX_4C["expected_now"].items():
        subset = [r for r in rows if r.gene == gene]
        ref_rows = [{"gene": r.gene, "disease": r.disease, "moi": r.moi, "term": normalise_term(r.term)} for r in subset]
        assert list(conflict_levels(subset)) == REF.conflict_levels(ref_rows)


@pytest.mark.parametrize(
    "word",
    [
        "Definitive",
        "strong",
        " Moderate ",
        "LIMITED",
        "Disputed Evidence",
        "Refuted  Evidence",
        "No Known Disease Relationship",
        "Supportive",
        "Confirmed",
        "Likely",
        "",
        "x",
    ],
)
def test_normalise_term_matches_reference(word):
    assert normalise_term(word) == REF.norm_term(word)


@pytest.mark.parametrize(
    "terms",
    [
        [],
        ["UNMAPPED"],
        ["Strong"],
        ["Limited"],
        ["Strong", "Limited"],
        ["Moderate", "Disputed Evidence"],
        ["No Known Disease Relationship"],
        ["Definitive", "UNMAPPED"],
        ["Supportive"],
    ],
)
def test_pair_state_and_headline_match_reference(terms):
    assert pair_state(terms) == REF.pair_state(terms)
    assert headline_of(terms) == REF.headline(terms)


def test_example_4c_expected_now():
    out = run_4c(S4cInput(genes=gene_refs()), make_store())
    by_gene = {g.hgnc: g for g in out.genes}
    for gene, expected in EX_4C["expected_now"].items():
        got = by_gene[gene]
        assert list(got.gene_levels) == expected["levels"]
        if "state" in expected:
            states = {p.state for p in got.pairs} or {"UNKNOWN"}
            assert states == {expected["state"]}
            assert got.gate_hint == expected["gate_hint"]
            assert (got.pairs[0].headline if got.pairs else None) == expected["headline"]


def test_example_4c_expected_asof_with_the_filter_admitted():
    out = run_4c(S4cInput(genes=gene_refs(("GENE_A",)), as_of="2023-12-31"), make_store(admitted=True))
    pair = out.genes[0].pairs[0]
    assert (pair.asof, pair.state, pair.headline) == ("approximate", "OK", "Strong")
    refused = run_4c(S4cInput(genes=gene_refs(("GENE_A",)), as_of="2020-06-01"), make_store(admitted=True))
    assert refused.verdict == "abstained"
    assert refused.abstentions[0].code == "ASOF_NO_SNAPSHOT"


@pytest.mark.parametrize(
    "first_index,first_pub,as_of",
    [
        ("2019-05-01", "2019-05-01", "2021-03-01"),
        ("2021-03-02", "2019-01-01", "2021-03-01"),
        ("2019-01-01", "2021-03-02", "2021-03-01"),
        ("2021-03-01", "2021-03-01", "2021-03-01"),
        ("2021-03-02", "2021-03-02", "2021-03-01"),
    ],
)
def test_asof_eligible_matches_reference(first_index, first_pub, as_of):
    assert asof_eligible(first_pub, first_index, date.fromisoformat(as_of)) == REF.asof_eligible(first_pub, first_index, date.fromisoformat(as_of))


@pytest.mark.parametrize("as_of", [None, "2021-03-01", "2022-02-28", "2022-03-01", "2030-01-01"])
@pytest.mark.parametrize("lookup_ok", [True, False])
def test_record_status_matches_reference(as_of, lookup_ok):
    when = date.fromisoformat(as_of) if as_of else None
    for updated, pubtypes in (
        ([], []),
        ([{"type": "retraction", "date": "2022-03-01"}], ["Retracted Publication"]),
        ([{"type": "correction", "date": "2020-01-01"}], []),
        ([], ["Retracted Publication"]),
    ):
        notices = [UpdateNotice(**u) for u in updated]
        assert record_status(notices, pubtypes, when, lookup_ok) == REF.status(updated, pubtypes, when, lookup_ok)


def test_extract_counts_matches_reference_on_the_example_sentences():
    sentences = [r["sentence"] for r in EX_4D["records"]] + ["Two families and three unrelated patients; ten cases; 12 probands."]
    for sentence in sentences:
        mine = [(c["n"], c["unit"], c["offset"]) for c in extract_counts(sentence)]
        ref = [(c["n"], c["unit"], c["offset"]) for c in REF.counts(sentence)]
        assert mine == ref
        assert all(c["status"] == "unconfirmed" for c in extract_counts(sentence))
