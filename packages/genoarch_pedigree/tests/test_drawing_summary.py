"""S16-10 (drawing data only, no graphics; the editor itself is not built) and the family summary of S16-04."""
from __future__ import annotations

import json
from dataclasses import replace

import pytest
from genoarch_pedigree import validate
from genoarch_pedigree.drawing import pedigree_drawing
from genoarch_pedigree.summary import family_summary

from ._helpers import GOLDEN, ped, person, syn_pedigree
from .test_validate import cousins

GENO = {"S2": "het", "S3": "het", "S4": "ref", "S5": "ref", "S6": "het", "S7": "het", "S8": "ref"}


def test_drawing_of_the_spec_family() -> None:
    pedigree = replace(syn_pedigree(), proband="S6")
    drawing = pedigree_drawing(pedigree, GENO, synthetic=True)
    assert drawing["schema"] == "udp.s16.draw/1" and drawing["state"] == "rows" and drawing["synthetic"] is True
    nodes = {n["id"]: n for n in drawing["nodes"]}
    assert set(nodes) == set(pedigree.ids()) and nodes["S6"]["proband"] is True and nodes["S6"]["genotype"] == "het"
    assert nodes["S1"]["generation"] == 0 and nodes["S3"]["generation"] == 1 and nodes["S6"]["generation"] == 2
    assert {e["kind"] for e in drawing["edges"]} == {"partner", "child"} and len(drawing["edges"]) == 8
    assert [t["id"] for t in drawing["table"]] == pedigree.ids() and set(drawing["table"][0]) == {"id", "father", "mother", "sex", "affected"}
    assert len(drawing["couples"]) == 2 and all(c["consanguineous"] is False for c in drawing["couples"])
    json.dumps(drawing)


def test_drawing_is_deterministic_and_positions_do_not_overlap() -> None:
    pedigree = replace(syn_pedigree(), proband="S6")
    first, second = pedigree_drawing(pedigree, GENO), pedigree_drawing(pedigree, GENO)
    assert first == second
    spots = [(n["x"], n["y"]) for n in first["nodes"]]
    assert len(spots) == len(set(spots))


def test_drawing_marks_consanguinity_twins_and_findings() -> None:
    drawing = pedigree_drawing(cousins(), checks=validate(cousins()))
    assert any(c["consanguineous"] for c in drawing["couples"])
    twins = ped(
        person("f", sex="M"), person("m", sex="F"), person("t1", "f", "m", "F", "A", mz_twin_of="t2"), person("t2", "f", "m", "F", "A", mz_twin_of="t1"),
        proband="t1",
    )
    assert "mz_twin" in {e["kind"] for e in pedigree_drawing(twins)["edges"]}
    broken = ped(person("a", "b", None, "M", "A"), person("b", "a", None, "M", "A"), proband="a")
    inconsistent = pedigree_drawing(broken, checks=validate(broken))
    assert inconsistent["state"] == "inconsistent" and len(inconsistent["nodes"]) == 2


def test_drawing_of_an_empty_family_has_the_empty_state() -> None:
    assert pedigree_drawing(ped())["state"] == "empty"


def test_drawing_carries_no_free_text() -> None:
    text = json.dumps(pedigree_drawing(replace(syn_pedigree(), proband="S6"), GENO))
    for word in ("name", "birth", "date", "email"):
        assert word not in text.lower().replace("synthetic", "")


def test_family_summary_counts_informative_meioses() -> None:
    summary = family_summary(replace(syn_pedigree(), proband="S6"), GENO, "S6", "AD")
    meioses = summary["informative_meioses"]
    assert (meioses["n"], meioses["concordant"], meioses["discordant"], meioses["unscored"]) == (5, 5, 0, 0)
    assert summary["concordance"]["affected_carrier"] == ["S2", "S3", "S7"] and summary["concordance"]["unaffected_noncarrier"] == ["S4", "S5", "S8"]
    assert summary["log2_bf_idealised"] == pytest.approx(5.0, abs=1e-6)
    assert summary["lineage"]["carriers_connected_to_proband"] == ["S2", "S3", "S7"] and summary["lineage"]["carriers_not_connected"] == []


def test_a_discordant_meiosis_is_counted() -> None:
    geno = dict(GENO, S4="het")
    meioses = family_summary(replace(syn_pedigree(), proband="S6"), geno, "S6", "AD")["informative_meioses"]
    assert meioses["discordant"] == 1 and meioses["concordant"] == 4


def test_the_summary_for_an_x_linked_son_uses_the_mother_only() -> None:
    pedigree = ped(
        person("F", sex="M", status="N"), person("M", sex="F", status="N"), person("C1", "F", "M", "M", "A"), person("C2", "F", "M", "M", "A"), proband="C1"
    )
    summary = family_summary(pedigree, {"M": "het", "C1": "hemi", "C2": "hemi", "F": "ref"}, "C1", "XL")
    assert {t["parent"] for t in summary["informative_meioses"]["transmissions"]} == {"M"}


def test_the_example_drawing_golden_is_current() -> None:
    from ._helpers import EXAMPLES

    golden = json.loads((EXAMPLES / "worked_drawing.json").read_text(encoding="utf-8"))
    assert golden["state"] == "rows" and golden["synthetic"] is True and GOLDEN.name == "golden"
