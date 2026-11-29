"""web/js/literature.js (link builder, filter, sort, CSV and RIS text) under Node, compared with the Python side (requires Node)."""
import csv
import io
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

import build_literature_json  # noqa: E402
import build_literature_md  # noqa: E402
import validate_literature as V  # noqa: E402

FIXTURE = ROOT / "tests" / "fixtures" / "literature_sample.tsv"


def record(**kw) -> dict:
    base = {k: "" for k in V.JSON_FIELDS}
    base.update(topic="RESOURCES", role="Method", year=2020, venue="Synthetic V", pub_type="Journal Article", access="SUBSCRIPTION_OR_UNKNOWN",
              note_basis="title", verified_utc="2026-01-01T00:00:00Z")
    base.update(kw)
    return base


def extras() -> list[dict]:
    return [
        record(id="X-1", authors="Smith J; Jones K", title="Synthetic record alpha", doi="10.0000/a#b?c%d(e)", note="Note alpha."),
        record(id="X-2", authors="Zed Q, Abe R, et al.", title="=Synthetic record beta", pmid="123", pages="e45", note='Has a comma, and "quotes".', year=2021),
        record(id="X-3", authors="Synthetic A", title="Synthetic record gamma", pub_type="Preprint", flags="ARXIV:2401.01234v2", year=2025,
               topic="CALIBRATION"),
        record(id="X-4", authors="Synthetic A", title="Synthetic record delta", pmid="12x", pmcid="PMC", doi="doi:10.0000/x", flags="ARXIV:not-an-id"),
    ]


def run_node(node, tmp_path, records, filters=(), sorts=()):
    spec = tmp_path / "spec.json"
    spec.write_text(json.dumps({"records": records, "filters": list(filters), "sorts": [list(s) for s in sorts]}))
    proc = subprocess.run([node, str(ROOT / "tests" / "js" / "literature_check.mjs"), str(spec)], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr
    return json.loads(proc.stdout)


def fixture_entries() -> list[dict]:
    rows, errors = V.validate_tsv(FIXTURE)
    assert errors == []
    return build_literature_json.build(rows, False, "2026-11-29T00:00:00Z")["entries"]


def test_labels_and_enumerations_match_python(node, tmp_path):
    out = run_node(node, tmp_path, fixture_entries())
    assert out["labels"]["TOPICS"] == V.TOPICS
    assert out["labels"]["ROLES"] == V.ROLES
    assert out["labels"]["TOPIC_LABELS"] == build_literature_md.TOPIC_LABELS
    assert out["labels"]["ACCESS_LABELS"] == build_literature_md.ACCESS_LABELS
    assert out["labels"]["FREE_ACCESS"] == list(V.FREE_ACCESS)
    assert list(build_literature_md.ACCESS_LABELS) == V.ACCESS


def test_link_builder_matches_python_and_rejects_malformed_values(node, tmp_path):
    recs = fixture_entries() + extras()
    out = run_node(node, tmp_path, recs)
    for rec, js in zip(recs, out["links"]):
        for kind, key in (("doi", "doi"), ("pubmed", "pubmed"), ("pmc", "pmc"), ("arxiv", "arxiv")):
            assert js[key] == V.link_url(kind, rec), (rec["id"], kind)
    by_id = {x["id"]: x for x in out["links"]}
    assert by_id["SYN-001"]["doi"] == "https://doi.org/10.0000/synthetic.0001"
    assert by_id["SYN-001"]["pubmed"] == "https://pubmed.ncbi.nlm.nih.gov/0000001/"
    assert by_id["SYN-001"]["pmc"] == "https://pmc.ncbi.nlm.nih.gov/articles/PMC0000001/"
    assert by_id["SYN-001"]["shown"] == ["DOI", "PubMed", "PMC"]
    assert by_id["X-1"]["doi"] == "https://doi.org/10.0000/a%23b%3Fc%25d(e)"  # reserved characters are encoded, "/" is kept
    assert by_id["X-3"]["arxiv"] == "https://arxiv.org/abs/2401.01234v2"
    assert by_id["X-3"]["title"] == by_id["X-3"]["arxiv"]  # no DOI and no PMID: the arXiv link carries the title
    assert by_id["SYN-002"]["title"] == by_id["SYN-002"]["doi"]  # DOI first
    assert by_id["X-2"]["title"] == by_id["X-2"]["pubmed"]  # else PubMed
    assert by_id["X-4"] == {"id": "X-4", "doi": None, "pubmed": None, "pmc": None, "arxiv": None, "title": None, "shown": []}
    assert out["unknown_kind"] is None
    for js in out["links"]:
        for k in ("doi", "pubmed", "pmc", "arxiv", "title"):
            assert js[k] is None or js[k].startswith("https://")


def test_authors_split_like_python(node, tmp_path):
    recs = extras()
    out = run_node(node, tmp_path, recs)
    for rec, js in zip(recs, out["authors"]):
        assert js["all"] == V.split_authors(rec["authors"])
        assert js["first"] == V.first_author(rec["authors"])
    assert out["authors"][0]["first"] == "Smith J" and out["authors"][1]["first"] == "Zed Q"


def test_filters(node, tmp_path):
    recs = fixture_entries() + extras()
    filters = [{"q": "record three"}, {"topic": "RESOURCES"}, {"free": True}, {"q": "SYNTHETIC  journal tests"}, {"q": "smith"},
               {"q": "alpha", "role": "Review"}, {}, {"q": "zzz"}, {"q": "quotes comma"}, {"topic": "CALIBRATION", "free": True}]
    out = run_node(node, tmp_path, recs, filters=filters)["filters"]
    assert out[0] == ["SYN-003"]
    assert out[1] == ["SYN-001", "X-1", "X-2", "X-4"]  # the input order is kept
    assert sorted(out[2]) == ["SYN-001", "SYN-003", "SYN-004", "SYN-006"]
    assert sorted(out[3]) == ["SYN-001", "SYN-002"]
    assert out[4] == ["X-1"]
    assert out[5] == []
    assert out[6] == [r["id"] for r in recs]
    assert out[7] == []
    assert out[8] == ["X-2"]
    assert out[9] == ["SYN-004"]


def test_sorts_are_stable(node, tmp_path):
    recs = fixture_entries() + extras()
    combos = [("year", "desc"), ("year", "asc"), ("author", "asc"), ("author", "desc"), ("topic", "asc"), ("topic", "desc")]
    out = run_node(node, tmp_path, recs, sorts=combos)["sorts"]
    keys = {
        "year": lambda r: int(r["year"]),
        "author": lambda r: V.first_author(r["authors"]).lower(),
        "topic": lambda r: build_literature_md.TOPIC_LABELS[r["topic"]].lower() + "\0" + r["role"].lower(),
    }
    for (key, direction), got in zip(combos, out):
        expected = sorted(recs, key=keys[key], reverse=(direction == "desc"))  # Python keeps ties in input order for reverse=True too
        assert got == [r["id"] for r in expected], (key, direction)
    assert out[0][:3] == ["SYN-003", "SYN-004", "X-3"]  # 2025 first, ties in input order


def test_csv_and_ris_text(node, tmp_path):
    recs = fixture_entries() + extras()
    out = run_node(node, tmp_path, recs)
    rows = list(csv.reader(io.StringIO(out["csv"])))
    assert rows[0] == ["year", "authors", "title", "venue", "volume", "issue", "pages", "doi", "pmid", "pmcid", "topic", "role", "access", "checked", "note"]
    assert len(rows) == len(recs) + 1
    by_title = {r[2].lstrip("'"): r for r in rows[1:]}
    assert by_title["=Synthetic record beta"][2] == "'=Synthetic record beta"  # formula guard
    assert by_title["=Synthetic record beta"][14] == 'Has a comma, and "quotes".'
    assert by_title["Synthetic record one"][10] == "Ontologies and resources"
    assert by_title["Synthetic record one"][12] == "Free full text (PMC)"
    assert by_title["Synthetic record one"][13] == "2026-01-03"
    ris = out["ris"].strip().split("\n\n")
    assert len(ris) == len(recs)
    assert out["ris"].count("ER  - ") == len(recs)
    assert "TY  - CONF" in out["ris"] and "TY  - UNPB" in out["ris"] and "TY  - JOUR" in out["ris"]
    assert "AU  - Smith J\nAU  - Jones K" in out["ris"]
    assert "et al" not in out["ris"]
    assert "SP  - 100\nEP  - 110" in out["ris"]
    assert "SP  - e45" in out["ris"]
