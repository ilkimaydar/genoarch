import json

from genoarch_core.phenopackets import read_phenopacket, read_store


def _doc(pid, disease="OMIM:100001"):
    return {
        "id": pid,
        "phenotypicFeatures": [
            {"type": {"id": "HP:0001166"}},
            {"type": {"id": "HP:0001083"}, "excluded": True},
            {"type": {"id": "HP:0001166"}},
            {"type": {"id": "MONDO:1"}},
        ],
        "interpretations": [{"diagnosis": {"disease": {"id": disease, "label": "x"}, "genomicInterpretations": [
            {"variantInterpretation": {"variationDescriptor": {"geneContext": {"symbol": "FBN1"}}}},
            {"gene": {"symbol": "FBN1"}}, {"gene": {"symbol": "TGFBR2"}}]}}],
    }


def test_read_phenopacket_fields(tmp_path):
    f = tmp_path / "cohortA" / "p1.json"
    f.parent.mkdir()
    f.write_text(json.dumps(_doc("p1")))
    c = read_phenopacket(f)
    assert c.id == "p1" and c.cohort == "cohortA" and c.disease_id == "OMIM:100001"
    assert c.present == ["HP:0001166"] and c.absent == ["HP:0001083"] and c.genes == ["FBN1", "TGFBR2"]


def test_disease_fallback_and_missing_disease(tmp_path):
    d = tmp_path / "c" / "phenopackets"
    d.mkdir(parents=True)
    (d / "a.json").write_text(json.dumps({"id": "a", "phenotypicFeatures": [], "diseases": [{"term": {"id": "OMIM:1", "label": "y"}}]}))
    (d / "b.json").write_text(json.dumps({"phenotypicFeatures": [{"type": {"id": "HP:0001166"}}]}))
    cases = read_store(tmp_path)
    assert [c.id for c in cases] == ["a", "b"]
    assert cases[0].disease_id == "OMIM:1" and cases[0].cohort == "c"
    assert cases[1].disease_id is None and cases[1].genes == []
