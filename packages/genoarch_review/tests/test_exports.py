"""Exports (backlog tasks 9, 10, 11, 12; SL08 4.4): Obsidian folder, BibTeX, RIS, notebook, ELN file and review crate, licence class on the way out."""

import hashlib
import io
import json
import re
import zipfile

import pytest
from genoarch_prov import CONTEXTS
from genoarch_review import (
    CLASS_C_LABEL,
    NoteBook,
    Reference,
    ScreenResult,
    VersionStore,
    build_review_crate,
    build_version,
    check_notebook,
    check_obsidian_links,
    evidence_tsv,
    export_bibtex,
    export_eln,
    export_notebook,
    export_obsidian,
    export_ris,
    safe_name,
    zip_bytes,
)

from ._helpers import ANALYST, CASE, HUMAN, OWNER, T0, dossier, endorsed, item

ATTR = "SYNTHETIC attribution: Resource Alpha, version 1"
ITEMS = [
    item("gate", {"score": 0.5}, licence_class="B", attribution=ATTR),
    item("expression", stage="S06", licence_class="C", value={"tpm": 12.5}),
    item("novelty", stage="S08", licence_class="D", link="https://example.invalid/synthetic/SYN-9"),
    item("gate", {"x": 1}, stage="S05", subject="SYNTHG2"),
]


def made():
    store = VersionStore()
    version = store.add(dossier(ITEMS))
    return store, version


def test_safe_names_keep_letters_digits_space_and_hyphen_only():
    assert safe_name("Candidate SYNTHG1") == "Candidate SYNTHG1"
    assert safe_name('a/b\\c:d*e?f"g<h>i|j') == "a-b-c-d-e-f-g-h-i-j"
    assert safe_name("../..") == "item" and safe_name("   ") == "item" and re.fullmatch(r"[A-Za-z0-9 -]+", safe_name("é__ü"))


def test_the_obsidian_folder_has_valid_links_front_matter_and_block_ids():
    _, version = made()
    files = export_obsidian(version, ITEMS, audit_seq=5, review_state="DRAFT")
    assert check_obsidian_links(files) == []
    assert len([p for p in files if p.endswith("Index.md")]) == 1 and len(files) == 3
    for path, text in files.items():
        assert re.fullmatch(r"[A-Za-z0-9 /-]+\.md", path), path
        head = text.split("\n---\n", 1)[0]
        assert head.startswith("---\ntitle: ") and "status: draft" in head and "created: 2026-12-06" in head and "tags: [dossier, research-use-only]" in head
        assert "Research use only" in text
    index = files[next(p for p in files if p.endswith("Index.md"))]
    assert ATTR in index and "audit sequence: 5" in index and version.content_sha256 in index and "review_state: DRAFT" in index
    assert re.findall(r"\^[a-z0-9-]{6,}", "\n".join(files.values()))


def test_the_front_matter_of_every_note_parses_as_yaml_when_a_parser_is_installed():
    yaml = pytest.importorskip("yaml")
    _, version = made()
    files = export_obsidian(version, ITEMS, audit_seq=5, review_state="DRAFT")
    for path, text in files.items():
        head = text.split("\n---\n", 1)[0].removeprefix("---\n")
        data = yaml.safe_load(head)
        assert data["status"] == "draft" and str(data["created"]) == "2026-12-06" and data["tags"] == ["dossier", "research-use-only"], path
        assert data["title"] and data["case"] == "case_synth00001" and data["review_state"] == "DRAFT", path


def test_a_broken_link_is_found_by_the_checker():
    assert check_obsidian_links({"r/A.md": "see [[Missing]] and [[B#^zzz999]]", "r/B.md": "text ^abc123"}) == [
        "r/A.md: no note named Missing",
        "r/A.md: B has no block ^zzz999",
    ]


def test_class_d_leaves_as_id_and_link_only_and_class_c_carries_its_label():
    _, version = made()
    files = export_obsidian(version, ITEMS, audit_seq=1, review_state="DRAFT")
    text = "\n".join(files.values())
    assert "id and link only" in text and CLASS_C_LABEL in text and '"tpm"' in text
    tsv = evidence_tsv(ITEMS)
    novelty_row = next(r for r in tsv.splitlines() if "\tnovelty\t" in r)
    assert "object" not in novelty_row and "https://example.invalid/synthetic/SYN-9" in novelty_row


def test_notes_enter_an_export_only_when_the_toggle_is_on_and_only_case_notes():
    store, version = made()
    book = NoteBook(screen=lambda t: ScreenResult(True, t, "OK"))
    key = version.manifest[0].item_key
    for n, scope in enumerate(("case", "private"), 1):
        assert book.add(
            note_id=f"n{n}",
            version=version,
            item_key=key,
            motivation="commenting",
            scope=scope,
            author=ANALYST,
            role="analyst",
            at=T0,
            body=f"synthetic remark {scope}",
        ).ok
    notes = book.visible_to(CASE, viewer=ANALYST, role="analyst")
    assert len(notes) == 2
    off = "\n".join(export_obsidian(version, ITEMS, audit_seq=1, review_state="DRAFT", notes=notes, include_notes=False).values())
    on = "\n".join(export_obsidian(version, ITEMS, audit_seq=1, review_state="DRAFT", notes=notes, include_notes=True).values())
    assert "synthetic remark" not in off and "synthetic remark case" in on and "synthetic remark private" not in on


def test_a_second_run_gives_the_same_bytes():
    _, version = made()
    a = export_obsidian(version, ITEMS, audit_seq=1, review_state="DRAFT")
    assert a == export_obsidian(version, list(reversed(ITEMS)), audit_seq=1, review_state="DRAFT")
    assert export_eln(version, ITEMS, audit_seq=1) == export_eln(version, list(reversed(ITEMS)), audit_seq=1)
    assert zip_bytes({"b": "2", "a": "1"}) == zip_bytes({"a": "1", "b": "2"})


REFS = [
    Reference(
        ref_id="paper1",
        kind="article",
        authors=("Synthetic, A.", "Invented, B."),
        title="A synthetic title & more",
        journal="Journal of Invented Results",
        year=2020,
        doi="10.1234/synthetic.1",
    ),
    Reference(ref_id="paper2", kind="article", doi="10.1234/synthetic.2"),
    Reference(ref_id="paper3", kind="article"),
    Reference(ref_id="pin1", kind="dataset", title="Resource Alpha", version="2026-11", retrieved="2026-11-05", url="https://example.invalid/alpha"),
]


def test_bibtex_has_balanced_entries_doi_only_fallback_and_lists_what_it_skipped():
    _, version = made()
    text, skipped = export_bibtex(REFS, version=version, audit_seq=2)
    assert skipped == ["paper3"]
    entries = re.findall(r"^@(\w+)\{([^,]+),", text, re.MULTILINE)
    assert entries == [("article", "paper1"), ("misc", "paper2"), ("misc", "pin1")]
    assert text.count("{") == text.count("}") and "title = {A synthetic title \\& more}" in text and "doi = {10.1234/synthetic.2}" in text
    assert f"Cited in dossier {version.content_sha256[:8]}" in text and text.startswith("% Research use only")


def test_bibtex_refuses_unbalanced_braces():
    _, version = made()
    bad = Reference(ref_id="p9", kind="article", authors=("A",), title="open { brace", journal="J", year=2020)
    with pytest.raises(ValueError, match="EX-02"):
        export_bibtex([bad], version=version, audit_seq=1)


def test_ris_uses_crlf_tags_and_a_record_end_for_every_entry():
    _, version = made()
    text, skipped = export_ris(REFS, version=version, audit_seq=2)
    assert skipped == ["paper3"] and "\n" not in text.replace("\r\n", "")
    lines = text.split("\r\n")[:-1]
    assert all(re.fullmatch(r"[A-Z][A-Z0-9]  - .*", line) for line in lines)
    assert lines.count("ER  - ") == 3 and [line for line in lines if line.startswith("TY")] == ["TY  - JOUR", "TY  - JOUR", "TY  - DATA"]
    assert "AU  - Synthetic, A." in lines and "DO  - 10.1234/synthetic.2" in lines


def test_a_reference_must_be_well_formed():
    for bad in ({"doi": "not a doi"}, {"url": "ftp://x"}, {"year": "2020"}, {"ref_id": "bad id"}, {"kind": "book"}):
        with pytest.raises(ValueError):
            Reference(**{"ref_id": "p1", "kind": "article", **bad})


def test_the_notebook_is_nbformat_4_5_with_unique_cell_ids_and_no_network_in_its_code():
    _, version = made()
    text, tsv = export_notebook(version, ITEMS, audit_seq=3)
    assert check_notebook(text) == [] and tsv == evidence_tsv(ITEMS)
    data = json.loads(text)
    assert (data["nbformat"], data["nbformat_minor"]) == (4, 5) and [c["cell_type"] for c in data["cells"]] == ["markdown", "code"]
    code = "".join(data["cells"][1]["source"])
    assert "import csv" in code and not re.search(r"urllib|http|socket|requests|smtplib", code) and data["cells"][1]["outputs"] == []
    assert any(ATTR in "".join(c["source"]) for c in data["cells"])


def test_the_notebook_checker_finds_each_structural_problem():
    good = json.loads(export_notebook(made()[1], ITEMS, audit_seq=1)[0])
    assert check_notebook("{") == ["not JSON"]
    old = {**good, "nbformat_minor": 4}
    assert any("4.5" in p for p in check_notebook(json.dumps(old)))
    dup = json.loads(json.dumps(good))
    dup["cells"][1]["id"] = dup["cells"][0]["id"]
    assert any("repeated id" in p for p in check_notebook(json.dumps(dup)))
    noid = json.loads(json.dumps(good))
    del noid["cells"][0]["id"]
    assert any("bad id" in p for p in check_notebook(json.dumps(noid)))
    nooutputs = json.loads(json.dumps(good))
    del nooutputs["cells"][1]["outputs"]
    assert any("outputs" in p for p in check_notebook(json.dumps(nooutputs)))


def open_eln(blob: bytes) -> dict[str, str]:
    with zipfile.ZipFile(io.BytesIO(blob)) as archive:
        assert archive.testzip() is None
        return {name: archive.read(name).decode("utf-8") for name in archive.namelist()}


def test_the_eln_file_is_one_folder_with_a_crate_a_tsv_and_the_rocrate_1_2_context_by_default():
    _, version = made()
    files = open_eln(export_eln(version, ITEMS, audit_seq=4))
    names = sorted(files)
    folders = {n.split("/", 1)[0] for n in names}
    assert len(folders) == 1 and [n.split("/", 1)[1] for n in names] == ["evidence.tsv", "ro-crate-metadata.json"]
    crate = json.loads(files[next(n for n in names if n.endswith("ro-crate-metadata.json"))])
    assert crate["@context"] == CONTEXTS["1.2"]
    root = next(n for n in crate["@graph"] if n["@id"] == "./")
    descriptor = next(n for n in crate["@graph"] if n["@id"] == "ro-crate-metadata.json")
    assert descriptor["conformsTo"]["@id"].endswith("/1.2") and root["identifier"] == "audit-seq-4" and root["citation"] == [ATTR]
    tsv_node = next(n for n in crate["@graph"] if n["@id"] == "evidence.tsv")
    assert tsv_node["sha256"] == hashlib.sha256(files[next(n for n in names if n.endswith("evidence.tsv"))].encode()).hexdigest()


def test_the_rocrate_version_is_a_parameter_and_an_unknown_one_is_refused():
    _, version = made()
    other = [v for v in CONTEXTS if v != "1.2"]
    assert other, "the provenance package carries more than one RO-Crate context"
    files = open_eln(export_eln(version, ITEMS, audit_seq=1, ro_crate_version=other[0]))
    crate = json.loads(next(text for name, text in files.items() if name.endswith("ro-crate-metadata.json")))
    assert crate["@context"] == CONTEXTS[other[0]]
    with pytest.raises(ValueError, match="EX-03"):
        export_eln(version, ITEMS, audit_seq=1, ro_crate_version="9.9")


def test_eln_notes_become_comment_nodes_only_when_toggled_on():
    store, version = made()
    book = NoteBook(screen=lambda t: ScreenResult(True, t, "OK"))
    assert book.add(
        note_id="n1",
        version=version,
        item_key=version.manifest[0].item_key,
        motivation="commenting",
        scope="case",
        author=ANALYST,
        role="analyst",
        at=T0,
        body="synthetic eln remark",
    ).ok
    notes = book.visible_to(CASE, viewer=ANALYST, role="analyst")
    off = open_eln(export_eln(version, ITEMS, audit_seq=1, notes=notes, include_notes=False))
    on = open_eln(export_eln(version, ITEMS, audit_seq=1, notes=notes, include_notes=True))
    assert "synthetic eln remark" not in "".join(off.values()) and "synthetic eln remark" in "".join(on.values())
    crate = json.loads(next(v for k, v in on.items() if k.endswith(".json")))
    assert any(n.get("@type") == "Comment" for n in crate["@graph"])


def test_the_review_crate_links_versions_and_signoffs_and_names_actors_by_id_only():
    store, v1, review = endorsed()
    assert review.lock(actor=OWNER, role="owner", session=HUMAN, at="2026-12-11T09:00:00Z", request_id="req_lock").ok
    child_version = build_version(dossier(run_id="run_child"), version_id="child_v", parent_id=v1.version_id, origin="reopen")
    reopened = review.reopen(
        actor=OWNER, role="owner", session=HUMAN, at="2026-12-12T09:00:00Z", request_id="req_reopen", reason="new_evidence", child_version=child_version
    )
    assert reopened.ok, reopened
    crate = build_review_crate([v1, child_version], list(review.events) + list(reopened.child.events))
    graph = {n["@id"]: n for n in crate["@graph"]}
    assert graph["#version-child_v"]["prov:wasRevisionOf"] == {"@id": f"#version-{v1.version_id}"}
    signoffs = [n for n in crate["@graph"] if n["@id"].startswith("#signoff-")]
    assert signoffs and all("prov:wasAttributedTo" in n for n in signoffs)
    assert any("prov:wasInvalidatedBy" in n for n in signoffs)
    assert all(re.fullmatch(r"#agent-acct_[a-z]+", n["@id"]) for n in crate["@graph"] if n["@id"].startswith("#agent-"))
    with pytest.raises(ValueError, match="EX-03"):
        build_review_crate([v1], list(review.events), ro_crate_version="0.0")
