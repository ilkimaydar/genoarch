"""F19 (UX01): the reference list on the Method page. Every entry comes from a row of the verified project library (tests/fixtures/references_verification.json
holds those rows: Crossref DOI and title match, Europe PMC record found, retraction status clear). A reference that could not be verified is not listed; the
report names them."""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = json.loads((ROOT / "tests" / "fixtures" / "references_verification.json").read_text())["references"]
LIBRARY = Path("/home/claude/udp/lit/library/library_v2.tsv")


@pytest.fixture(scope="module")
def listed(node, tmp_path_factory):
    spec = tmp_path_factory.mktemp("refs") / "spec.json"
    spec.write_text("{}")
    proc = subprocess.run([node, str(ROOT / "tests" / "js" / "firstuse_check.mjs"), "references", str(spec)], capture_output=True, text=True, timeout=120)
    assert proc.returncode == 0, proc.stderr[-2000:]
    return json.loads(proc.stdout)


def test_every_listed_reference_is_a_verified_row_of_the_library_and_nothing_else_is_listed(listed):
    by_id = {r["id"]: r for r in FIXTURE}
    assert sorted(r["id"] for r in listed) == sorted(by_id)
    for r in listed:
        row = by_id[r["id"]]
        assert (r["doi"], r["pmid"], r["title"], r["year"], r["venue"]) == (row["doi"], row["pmid"], row["title"], row["year"], row["venue"])
        assert r["authors"] == row["authors"].replace("; ", ", ")
        assert row["retraction_status"].startswith("clear")  # the library found no retraction notice in Crossref or Europe PMC
        assert "crossref_doi_title_match" in row["verified_how"] and "europepmc_record_found" in row["verified_how"]
        assert re.fullmatch(r"10\.\d{4,9}/\S+", r["doi"]) and re.fullmatch(r"\d+", r["pmid"])


def test_the_fixture_still_equals_the_library_rows_when_the_library_is_present():
    if not LIBRARY.exists():
        pytest.skip("the project library is not available in this environment")
    import csv
    csv.field_size_limit(10**9)
    rows = list(csv.reader(LIBRARY.open(encoding="utf-8"), delimiter="\t"))
    hdr = rows[0]
    lib = {r[0]: dict(zip(hdr, r)) for r in rows[1:] if r[0] in {x["id"] for x in FIXTURE}}
    for row in FIXTURE:
        assert {k: lib[row["id"]][k] for k in row} == row


def test_the_method_page_lists_them_with_doi_links_before_the_limitations(dom):
    out = dom("knowledge_flow")
    refs = out["references"]
    assert refs["heading"] == "References" and refs["next_heading"] == "Limitations" and len(refs["items"]) == len(FIXTURE)
    assert refs["links"] == [f"https://doi.org/{r['doi']}" for r in FIXTURE]
    for item, row in zip(refs["items"], FIXTURE):
        assert row["title"] in item and f"doi:{row['doi']}" in item and f"(PubMed {row['pmid']})" in item and f"({row['year']})." in item
    assert refs["note"].startswith("Background for the information content and the best-match similarity named in the definitions above.")
    assert "does not say that this page reproduces the paper" in refs["note"] and "checked against Crossref and Europe PMC" in refs["note"]
