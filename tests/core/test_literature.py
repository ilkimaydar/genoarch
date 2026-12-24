"""Literature library: validator, JSON builder, Markdown builder, page statement and the data file when it exists.

The fixture tests/fixtures/literature_sample.tsv holds synthetic records only (titles start with "Synthetic record", DOI prefix
10.0000/). No bibliographic record is built into any test.
"""
import copy
import json
import re
import shutil
import subprocess
import sys
from collections import Counter
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

import build_literature_json as BJ  # noqa: E402
import build_literature_md as BM  # noqa: E402
import validate_literature as V  # noqa: E402

FIXTURE = ROOT / "tests" / "fixtures" / "literature_sample.tsv"
DATA = ROOT / "web" / "data" / "literature.json"
DOC = ROOT / "docs" / "LITERATURE.md"
STAMP = "2026-11-29T00:00:00Z"

# Phrases are assembled so that this file does not spell them contiguously.
SUBJECT_PHRASE = "ra" + "re disease"
SUBJECT_PHRASE_LONG = "ra" + "re genetic diseases"
ORPHAN_WORD = "orph" + "an"
ULTRA_WORD = "ultra-" + "ra" + "re"
# Parentheses in web-address form (a percent sign and two digits) are assembled, so that no DOI-shaped string holding them is spelled here.
ENC_OPEN, ENC_CLOSE = "%" + "28", "%" + "29"


@pytest.fixture()
def rows() -> list[dict]:
    header, rows, errors = V.read_tsv(FIXTURE)
    assert header == V.HEADER and errors == []
    return rows


def errors_of(rows) -> list[str]:
    return V.validate_rows(rows)


def with_change(rows, i=0, **kw):
    rows = copy.deepcopy(rows)
    rows[i].update(kw)
    return rows


# ---------------------------------------------------------------- the fixture
def test_fixture_is_valid_and_synthetic(rows):
    assert len(rows) == 6
    assert V.validate_tsv(FIXTURE)[1] == []
    for r in rows:
        assert r["title"].startswith("Synthetic record")
        assert r["authors"] == "Synthetic A"
        assert r["doi"] == "" or r["doi"].startswith("10.0000/")
        assert r["pmid"] == "" or r["pmid"].startswith("0000")  # not a real PMID
    assert {r["topic"] for r in rows} == set(V.TOPICS)


def test_command_line_validator(tmp_path):
    ok = subprocess.run([sys.executable, str(ROOT / "scripts" / "validate_literature.py"), str(FIXTURE)], capture_output=True, text=True)
    assert ok.returncode == 0 and "6 records, 0 errors" in ok.stdout
    bad = tmp_path / "bad.tsv"
    lines = FIXTURE.read_text().split("\n")
    lines[1] = lines[1].replace("10.0000/synthetic.0001", "not-a-doi")
    bad.write_text("\n".join(lines))
    run = subprocess.run([sys.executable, str(ROOT / "scripts" / "validate_literature.py"), str(bad)], capture_output=True, text=True)
    assert run.returncode == 1 and "line 2" in run.stdout and "doi" in run.stdout


# ---------------------------------------------------------------- negative cases
@pytest.mark.parametrize("doi", ["not-a-doi", "10.123/short", "10.0000/has space", "11.0000/x", "10.0000/", "doi:10.0000/x"])
def test_bad_doi(rows, doi):
    assert any("doi" in e for e in errors_of(with_change(rows, doi=doi)))


@pytest.mark.parametrize("field, value", [("pmid", "12a"), ("pmid", "-1"), ("pmcid", "PMC"), ("pmcid", "pmc123"), ("year", "1949"), ("year", "2027"),
                                          ("year", "20x4"), ("topic", "OTHER"), ("role", "Blog post"), ("pub_type", "Magazine"),
                                          ("access", "FREE"), ("note_basis", "guess"), ("verified_utc", "2026-01-03"), ("verified_utc", "2026-13-40T10:00:00Z"),
                                          ("verified_utc", "2026-01-03T10:00:00+00:00"), ("flags", "RETRACTION_NOTICE_FOUND"), ("flags", "MADE_UP"),
                                          ("id", "has space")])
def test_bad_field_values(rows, field, value):
    errs = errors_of(with_change(rows, **{field: value}))
    assert errs, (field, value)
    assert any(field in e or "flag" in e for e in errs)


def test_long_note(rows):
    ok = " ".join(["word"] * V.MAX_NOTE_WORDS)
    assert errors_of(with_change(rows, note=ok)) == []
    errs = errors_of(with_change(rows, note=ok + " word"))
    assert any("26 words" in e for e in errs)


@pytest.mark.parametrize("note", ["The first method for this task.", "A novel approach.", "The best option.", "Reports state of the art results.",
                                  "Reports a state-of-the-art system.", "A system that outperforms others.", "It outperformed others.", "A superior method.",
                                  "A breakthrough method.", "A cure for it.", "This describes a Novel method."])
def test_banned_words(rows, note):
    assert any("banned word" in e for e in errors_of(with_change(rows, note=note))), note


@pytest.mark.parametrize("note", ["Covers 3 cohorts.", "Reports on 2024 data."])
def test_digits_in_note(rows, note):
    assert any("digit" in e for e in errors_of(with_change(rows, note=note)))


@pytest.mark.parametrize("phrase", [SUBJECT_PHRASE, SUBJECT_PHRASE_LONG, ORPHAN_WORD, ULTRA_WORD, SUBJECT_PHRASE.upper(),
                                    "ra" + "re and undiagnosed diseases"])
def test_subject_class_phrase_in_note(rows, phrase):
    assert any("subject-class" in e for e in errors_of(with_change(rows, note=f"Describes work on {phrase} in children.")))


def test_subject_class_phrase_in_title_needs_the_flag(rows):
    title = f"Synthetic record on {SUBJECT_PHRASE}s"
    assert any("TITLE_HAS_R-DISEASE" in e for e in errors_of(with_change(rows, title=title)))
    assert errors_of(with_change(rows, title=title, flags="TITLE_HAS_R-DISEASE")) == []
    assert errors_of(with_change(rows, title="Synthetic record on a rare name", flags="")) == []  # the word alone is not the phrase


def test_note_may_name_other_things(rows):
    assert errors_of(with_change(rows, note="Describes how Orphanet annotations are used.")) == []


def test_duplicates(rows):
    assert any("duplicate id" in e for e in errors_of(with_change(rows, 1, id=rows[0]["id"])))
    assert any("duplicate pmid" in e for e in errors_of(with_change(rows, 1, pmid=rows[0]["pmid"])))
    assert any("duplicate doi" in e for e in errors_of(with_change(rows, 1, doi=rows[0]["doi"].upper())))
    assert any("duplicate title" in e for e in errors_of(with_change(rows, 1, title="SYNTHETIC  record, one!")))


@pytest.mark.parametrize("field", ["id", "topic", "role", "year", "authors", "title", "venue", "pub_type", "access", "note", "note_basis", "verified_utc"])
def test_missing_required_field(rows, field):
    assert any(f"{field} is missing" in e for e in errors_of(with_change(rows, **{field: ""})))


def test_record_needs_a_link_target(rows):
    errs = errors_of(with_change(rows, doi="", pmid="", pmcid="", access="SUBSCRIPTION_OR_UNKNOWN", flags=""))
    assert any("cannot be linked" in e for e in errs)


def test_pmcid_and_access_agree(rows):
    assert any("PMC_FREE" in e for e in errors_of(with_change(rows, access="SUBSCRIPTION_OR_UNKNOWN")))  # row 0 has a pmcid
    assert any("requires a pmcid" in e for e in errors_of(with_change(rows, 1, access="PMC_FREE")))


def test_whitespace_and_control_characters(rows):
    assert any("control character" in e for e in errors_of(with_change(rows, venue="two\tparts")))
    assert any("control character" in e for e in errors_of(with_change(rows, note="two\nlines")))
    assert any("whitespace" in e for e in errors_of(with_change(rows, venue=" padded")))


def test_structural_errors(tmp_path):
    lines = FIXTURE.read_text().split("\n")
    short = tmp_path / "short.tsv"
    short.write_text("\n".join([lines[0], lines[1] + "\textra", lines[2], ""]))
    _, rows, errs = V.read_tsv(short)
    assert len(rows) == 1 and any("line 2" in e and "fields" in e for e in errs)
    blank = tmp_path / "blank.tsv"
    blank.write_text("\n".join([lines[0], "", lines[1], ""]))
    assert any("blank line" in e for e in V.read_tsv(blank)[2])
    wrong = tmp_path / "wrong.tsv"
    wrong.write_text("\t".join(reversed(V.HEADER)) + "\n")
    assert any("header differs" in e for e in V.validate_tsv(wrong)[1])
    crlf = tmp_path / "crlf.tsv"
    crlf.write_bytes(FIXTURE.read_bytes().replace(b"\n", b"\r\n"))
    assert V.validate_tsv(crlf)[1] == []


# ---------------------------------------------------------------- JSON builder
def build_doc(second_pass=False):
    _, rows, _ = V.read_tsv(FIXTURE)
    return BJ.build(rows, second_pass, STAMP)


def test_build_meta_order_and_counts():
    doc = build_doc(True)
    assert list(doc) == ["meta", "entries"]
    meta = doc["meta"]
    assert list(meta) == ["schema_version", "generated_utc", "record_count", "counts_by_topic", "counts_by_role", "last_checked_utc",
                          "second_pass", "statement_version"]
    assert meta["schema_version"] == 1 and meta["statement_version"] == 1 and meta["second_pass"] is True
    assert meta["record_count"] == 6 and len(doc["entries"]) == 6
    assert list(meta["counts_by_topic"]) == V.TOPICS and set(meta["counts_by_topic"].values()) == {1}
    assert list(meta["counts_by_role"]) == V.ROLES and sum(meta["counts_by_role"].values()) == 6
    assert meta["counts_by_role"]["Method"] == 2 and meta["counts_by_role"]["Benchmark"] == 0
    assert meta["last_checked_utc"] == "2026-01-05T07:00:00Z"
    assert build_doc(False)["meta"]["second_pass"] is False


def test_build_entries_sorted_and_fields():
    entries = build_doc()["entries"]
    assert [e["id"] for e in entries] == ["SYN-003", "SYN-004", "SYN-001", "SYN-002", "SYN-005", "SYN-006"]  # year desc, author, id
    for e in entries:
        assert list(e) == V.JSON_FIELDS and "seed_source" not in e and "verified_route" not in e
        assert isinstance(e["year"], int)
    assert entries[2]["flags"] == "" and entries[3]["flags"] == "ERRATUM"


def test_build_sort_uses_first_author_then_id(rows):
    rows = copy.deepcopy(rows)
    spec = [("Zed Q, Abe R", "2020"), ("abe R", "2020"), ("Abe R, Zed Q", "2020"), ("Smith J; Doe A", "2021"), ("Doe A", "2020"), ("Zed Q", "2019")]
    for r, (a, y) in zip(rows, spec):
        r["authors"], r["year"] = a, y
    ids = [e["id"] for e in BJ.build(rows, False, STAMP)["entries"]]
    # 2021 first; for 2020: abe R (SYN-002) and Abe R (SYN-003) tie on the case-folded first author and fall back to the id; then Doe, then Zed
    assert ids == ["SYN-004", "SYN-002", "SYN-003", "SYN-005", "SYN-001", "SYN-006"]


def test_build_is_deterministic_and_validates(tmp_path):
    out1, out2 = tmp_path / "a.json", tmp_path / "b.json"
    for out in (out1, out2):
        run = subprocess.run([sys.executable, str(ROOT / "scripts" / "build_literature_json.py"), str(FIXTURE), "--out", str(out), "--second-pass",
                              "--generated-utc", STAMP], capture_output=True, text=True)
        assert run.returncode == 0, run.stderr
    assert out1.read_bytes() == out2.read_bytes()
    text = out1.read_text(encoding="utf-8")
    assert text.endswith("}\n") and text.startswith('{\n "meta": {\n  "schema_version": 1,')
    assert V.validate_document(json.loads(text)) == []


def test_build_refuses_invalid_input_and_writes_nothing(tmp_path):
    bad = tmp_path / "bad.tsv"
    lines = FIXTURE.read_text().split("\n")
    lines[2] = lines[2].replace("Introduces", "Introduces a novel")
    bad.write_text("\n".join(lines))
    out = tmp_path / "out.json"
    run = subprocess.run([sys.executable, str(ROOT / "scripts" / "build_literature_json.py"), str(bad), "--out", str(out)], capture_output=True, text=True)
    assert run.returncode == 1 and not out.exists() and "banned word" in run.stderr


def test_validate_document_detects_damage():
    good = build_doc()
    assert V.validate_document(good) == []
    for mutate in (lambda d: d["meta"].update(record_count=7), lambda d: d["meta"]["counts_by_topic"].update(RESOURCES=2),
                   lambda d: d["meta"]["counts_by_role"].update(Method=0), lambda d: d["meta"].update(last_checked_utc="2026-01-01T00:00:00Z"),
                   lambda d: d["entries"].reverse(), lambda d: d["entries"][0].update(year="2025"), lambda d: d["entries"][0].pop("note"),
                   lambda d: d["meta"].update(second_pass="yes"), lambda d: d.update(extra=1)):
        doc = copy.deepcopy(good)
        mutate(doc)
        assert V.validate_document(doc) != []


def test_empty_input_builds_an_empty_document(tmp_path):
    empty = tmp_path / "empty.tsv"
    empty.write_text("\t".join(V.HEADER) + "\n")
    out = tmp_path / "out.json"
    run = subprocess.run([sys.executable, str(ROOT / "scripts" / "build_literature_json.py"), str(empty), "--out", str(out), "--generated-utc", STAMP],
                         capture_output=True, text=True)
    assert run.returncode == 0, run.stderr
    doc = json.loads(out.read_text())
    assert doc["entries"] == [] and doc["meta"]["record_count"] == 0 and doc["meta"]["last_checked_utc"] is None
    assert V.validate_document(doc) == []


# ---------------------------------------------------------------- DOIs with parentheses
@pytest.mark.parametrize("raw, plain", [
    ("10.1016/S2589-7500" + ENC_OPEN + "23" + ENC_CLOSE + "00225-X", "10.1016/S2589-7500(23)00225-X"),
    ("10.0000/x" + ENC_OPEN, "10.0000/x("),
    ("10.0000/x" + ENC_CLOSE, "10.0000/x)"),
    ("10.0000/a%3Cb%3E" + ENC_OPEN + "c" + ENC_CLOSE + "%25d", "10.0000/a%3Cb%3E(c)%25d"),  # every other character is kept as it is
    ("10.0000/already(plain)", "10.0000/already(plain)"),
    ("", ""),
])
def test_normalise_doi_decodes_only_the_two_parentheses(raw, plain):
    assert V.normalise_doi(raw) == plain
    assert V.normalise_doi(plain) == plain  # idempotent


@pytest.mark.parametrize("doi", ["10.0000/x" + ENC_OPEN, "10.0000/x" + ENC_CLOSE, "10.0000/x" + ENC_OPEN + "a" + ENC_CLOSE])
def test_a_stored_doi_with_an_encoded_parenthesis_is_an_error(rows, doi):
    errs = errors_of(with_change(rows, doi=doi))
    assert any("web-address form" in e for e in errs), errs
    doc = build_doc()
    next(e for e in doc["entries"] if e["id"] == "SYN-001")["doi"] = doi
    assert any("web-address form" in e for e in V.validate_document(doc))  # a hand-edited data file is caught too


def test_a_tsv_with_encoded_parentheses_becomes_a_data_file_with_plain_ones(tmp_path):
    lines = FIXTURE.read_text().split("\n")
    cells = lines[1].split("\t")
    col = V.HEADER.index("doi")
    cells[col] = "10.0000/synthetic.0001" + ENC_OPEN + "a" + ENC_CLOSE + "%3C"
    lines[1] = "\t".join(cells)
    src = tmp_path / "encoded.tsv"
    src.write_text("\n".join(lines))
    _, read, errors = V.read_tsv(src)
    assert errors == [] and read[0]["doi"] == "10.0000/synthetic.0001(a)%3C"  # %3C is not a parenthesis and stays
    assert V.validate_tsv(src)[1] == []
    out = tmp_path / "out.json"
    run = subprocess.run([sys.executable, str(ROOT / "scripts" / "build_literature_json.py"), str(src), "--out", str(out), "--generated-utc", STAMP],
                         capture_output=True, text=True)
    assert run.returncode == 0, run.stderr
    text = out.read_text(encoding="utf-8")
    assert ENC_OPEN not in text and ENC_CLOSE not in text
    doc = json.loads(text)
    assert next(e for e in doc["entries"] if e["id"] == "SYN-001")["doi"] == "10.0000/synthetic.0001(a)%3C"
    assert V.validate_document(doc) == []
    # rows that did not come through read_tsv are normalised by the builder itself
    raw = copy.deepcopy(read)
    raw[0]["doi"] = "10.0000/synthetic.0001" + ENC_OPEN + "a" + ENC_CLOSE
    assert next(e for e in BJ.build(raw, False, STAMP)["entries"] if e["id"] == "SYN-001")["doi"] == "10.0000/synthetic.0001(a)"


# ---------------------------------------------------------------- Markdown builder
def test_markdown_is_deterministic_and_complete():
    doc = build_doc(True)
    text = BM.render(doc)
    assert text == BM.render(copy.deepcopy(doc))
    assert text.startswith("# Literature\n\n" + " ".join(BM.STATEMENT + BM.STATEMENT_SECOND_PASS))
    assert "6 records. Last checked 2026-01-05." in text
    for t in V.TOPICS:
        label = BM.TOPIC_LABELS[t]
        assert f"- [{label}](#{BM.slug(label)}) (1)" in text and f"\n## {label}\n" in text
    assert "## How records are checked" in text and "## Maintenance" in text
    assert "scripts/build_literature_json.py" in text and "scripts/build_literature_md.py" in text
    line = next(ln for ln in text.split("\n") if "Synthetic record one" in ln)
    assert line == ("- Synthetic A. [Synthetic record one](https://doi.org/10.0000/synthetic.0001). Synthetic Journal of Tests. 2024;12(3):100-110. "
                    "doi:[10.0000/synthetic.0001](https://doi.org/10.0000/synthetic.0001). PMID [0000001](https://pubmed.ncbi.nlm.nih.gov/0000001/). "
                    "PMCID [PMC0000001](https://pmc.ncbi.nlm.nih.gov/articles/PMC0000001/). Free full text (PMC). "
                    "Describes a synthetic resource used only to test the page and the scripts. Checked 2026-01-03.")
    assert "Erratum notice linked." in next(ln for ln in text.split("\n") if "Synthetic record two" in ln)
    assert "arXiv [0000.00000](https://arxiv.org/abs/0000.00000)" in text
    assert "synthetic.0003(a)%3Cb%3E" in text  # parentheses stay as they are; angle brackets are encoded in the address
    assert ENC_OPEN not in text and ENC_CLOSE not in text


def test_markdown_second_pass_sentences_depend_on_the_data_flag():
    on, off = BM.render(build_doc(True)), BM.render(build_doc(False))
    for sentence in BM.STATEMENT_SECOND_PASS:
        assert sentence in on and sentence not in off
    assert "No independent second pass is recorded" in off and "No independent second pass is recorded" not in on
    assert off.startswith("# Literature\n\n" + " ".join(BM.STATEMENT))


def test_markdown_escapes_record_text():
    doc = build_doc()
    doc["entries"][0]["title"] = "Synthetic record [x] *y* _z_ <b>"
    assert "Synthetic record \\[x\\] \\*y\\* \\_z\\_ \\<b\\>" in BM.render(doc)


def test_markdown_script_writes_the_file(tmp_path):
    src, out = tmp_path / "lit.json", tmp_path / "LIT.md"
    src.write_text(json.dumps(build_doc(True)))
    run = subprocess.run([sys.executable, str(ROOT / "scripts" / "build_literature_md.py"), "--in", str(src), "--out", str(out)],
                         capture_output=True, text=True)
    assert run.returncode == 0, run.stderr
    assert out.read_text() == BM.render(build_doc(True))


def link_destinations(markdown: str) -> list[str]:
    """Destinations of the inline links of a text, read by the CommonMark rule: one in angle brackets ends at the closing bracket; any other
    ends at white space or at the parenthesis that closes the link, and may hold balanced pairs of parentheses."""
    found = []
    for m in re.finditer(r"\]\(", markdown):
        if m.start() and markdown[m.start() - 1] == "\\":
            continue  # an escaped bracket in the text, not a link
        i = m.end()
        if markdown[i:i + 1] == "<":
            j = markdown.index(">", i)
            found.append(markdown[i + 1:j])
            end = j + 1
        else:
            depth, j = 0, i
            while j < len(markdown) and not markdown[j].isspace():
                c = markdown[j]
                if c == "\\":
                    j += 2
                    continue
                if c == "(":
                    depth += 1
                elif c == ")":
                    if depth == 0:
                        break
                    depth -= 1
                j += 1
            found.append(markdown[i:j])
            end = j
        assert markdown[end:end + 1] == ")", markdown[max(0, i - 40):end + 5]  # the link closes where it should
    return found


def test_markdown_keeps_plain_parentheses_in_doi_links():
    doc = build_doc(True)
    entry = next(e for e in doc["entries"] if e["id"] == "SYN-003")  # DOI 10.0000/synthetic.0003(a)<b>
    url = V.link_url("doi", entry)
    assert url == "https://doi.org/10.0000/synthetic.0003(a)%3Cb%3E"
    line = next(ln for ln in BM.render(doc).split("\n") if "Synthetic record three" in ln)
    assert f"[Synthetic record three]({url})." in line
    assert f"doi:[10.0000/synthetic.0003(a)\\<b\\>]({url})." in line
    assert link_destinations(line) == [url, url]
    assert ENC_OPEN not in line and ENC_CLOSE not in line


@pytest.mark.parametrize("doi, wrapped", [
    ("10.0000/x(a)", False), ("10.0000/x(a(b)c)d", False), ("10.0000/x", False),
    ("10.0000/x)", True), ("10.0000/x(", True), ("10.0000/x)(", True), ("10.0000/x(a))(b", True), ("10.0000/x((a)", True),
])
def test_markdown_destination_with_unbalanced_parentheses_goes_between_angle_brackets(doi, wrapped):
    doc = build_doc(True)
    entry = next(e for e in doc["entries"] if e["id"] == "SYN-001")
    entry["doi"] = doi
    url = V.link_url("doi", entry)
    line = next(ln for ln in BM.render(doc).split("\n") if "Synthetic record one" in ln)
    assert (f"]({url})." in line) is not wrapped and (f"](<{url}>)." in line) is wrapped
    assert [d for d in link_destinations(line) if d.startswith("https://doi.org/")] == [url, url]  # both DOI links read back as the page's address
    assert ENC_OPEN not in line and ENC_CLOSE not in line


def test_markdown_does_not_encode_an_already_encoded_doi_a_second_time():
    doc = build_doc(True)
    next(e for e in doc["entries"] if e["id"] == "SYN-001")["doi"] = "10.0000/synthetic" + ENC_OPEN + "x" + ENC_CLOSE
    line = next(ln for ln in BM.render(doc).split("\n") if "Synthetic record one" in ln)
    assert "doi:[10.0000/synthetic(x)](https://doi.org/10.0000/synthetic(x))." in line
    assert "%25" not in line and ENC_OPEN not in line and ENC_CLOSE not in line


# ---------------------------------------------------------------- the page and its wording
def page_statement():
    html = (ROOT / "web" / "index.html").read_text()
    m = re.search(r'<p id="lit-statement">(.*?)<span id="lit-second-pass" hidden>(.*?)</span></p>', html, re.S)
    assert m, "statement paragraph not found"
    return re.sub(r"\s+", " ", m.group(1)).strip(), re.sub(r"\s+", " ", m.group(2)).strip()


def test_page_statement_matches_the_markdown_statement():
    base, second = page_statement()
    assert base == " ".join(BM.STATEMENT)
    assert second == " ".join(BM.STATEMENT_SECOND_PASS)


def test_page_controls_and_table_structure():
    html = (ROOT / "web" / "index.html").read_text()
    for label in ("Filter by title, authors, venue or note", "Topic", "Role", "Free full text only", "Reset"):
        assert label in html
    assert 'id="lit-count" aria-live="polite"' in html
    head = re.search(r"<table class=\"grid lit\".*?</thead>", html, re.S).group(0)
    labels = re.findall(r">([^<]+)(?:<span[^>]*>[^<]*</span>)?</(?:button|th)>", head)[:7]
    assert labels == ["Year", "Reference", "Venue", "Topic and role", "Access", "Links", "Checked"]
    assert len(re.findall(r'<th scope="col"', head)) == 7 and "<caption" in head
    assert len(re.findall(r'<button type="button" class="sort-btn"', head)) == 3
    nav = re.findall(r'data-route="(\w+)"', html)
    assert nav == ["analyze", "method", "literature", "about", "legal"]


def test_page_never_puts_filter_state_in_the_hash_or_a_resource_url():
    app = (ROOT / "web" / "js" / "app.js").read_text()
    assert "location.hash =" not in app and "history.pushState" not in app and "history.replaceState" not in app and "location.search" not in app


def test_own_wording_has_no_banned_subject_phrases():
    paths = [ROOT / "web" / "index.html", ROOT / "web" / "js" / "literature.js", ROOT / "scripts" / "build_literature_md.py",
             ROOT / "scripts" / "build_literature_json.py", ROOT / "scripts" / "validate_literature.py", FIXTURE]
    for path in paths:
        assert not V.SUBJECT_CLASS_RE.search(path.read_text()), path.name
    assert not V.SUBJECT_CLASS_RE.search(BM.render(build_doc(True)))


# ---------------------------------------------------------------- the single-file build
def test_single_file_build_embeds_the_records_only_when_the_file_exists(tmp_path):
    web = tmp_path / "web"
    shutil.copytree(ROOT / "web", web)
    (web / "data" / "literature.json").unlink(missing_ok=True)
    out = tmp_path / "out"

    def build():
        return subprocess.run([sys.executable, str(ROOT / "scripts" / "build_static.py"), "--web", str(web), "--out", str(out)], capture_output=True, text=True)

    run = build()
    assert run.returncode == 0, run.stderr
    assert 'id="ga-literature"' not in (out / "genoarch.html").read_text()
    assert not (out / "site" / "data" / "literature.json").exists()
    doc = build_doc(True)
    doc["entries"][0]["title"] = "Synthetic record <!-- </script> -->"
    (web / "data" / "literature.json").write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n")
    run = build()
    assert run.returncode == 0, run.stderr
    html = (out / "genoarch.html").read_text()
    m = re.search(r'<script type="application/json" id="ga-literature">(.*?)</script>', html, re.S)
    assert m and json.loads(m.group(1)) == doc
    assert "<!--" not in m.group(1) and "</" not in m.group(1)
    assert 'src="js/literature.js"' not in html and "GenoarchLiterature" in html
    assert json.loads((out / "site" / "data" / "literature.json").read_text()) == doc
    assert json.loads((out / "hf-space" / "data" / "literature.json").read_text()) == doc
    (web / "data" / "literature.json").write_text("")
    assert build().returncode == 0  # an empty file counts as missing
    assert 'id="ga-literature"' not in (out / "genoarch.html").read_text()


# ---------------------------------------------------------------- the real data file
def test_data_file_is_valid_and_consistent():
    doc = json.loads(DATA.read_text(encoding="utf-8"))
    assert V.validate_document(doc) == []
    assert doc["meta"]["record_count"] == len(doc["entries"]) > 0
    assert sum(doc["meta"]["counts_by_topic"].values()) == len(doc["entries"]) == sum(doc["meta"]["counts_by_role"].values())
    assert DATA.read_text(encoding="utf-8").endswith("}\n")
    for e in doc["entries"]:
        assert not e["title"].startswith("Synthetic record") and not (e["doi"] or "").startswith("10.0000/")  # no fixture record in the data


def test_markdown_document_is_current():
    assert DOC.read_text(encoding="utf-8") == BM.render(json.loads(DATA.read_text(encoding="utf-8")))


def test_no_doi_field_and_no_rendered_doi_link_holds_an_encoded_parenthesis():
    entries = json.loads(DATA.read_text(encoding="utf-8"))["entries"]
    for e in entries:
        assert ENC_OPEN not in e["doi"] and ENC_CLOSE not in e["doi"], e["id"]
        url = V.link_url("doi", e)
        assert url is None or (ENC_OPEN not in url and ENC_CLOSE not in url), e["id"]
    text = DOC.read_text(encoding="utf-8")
    doi_links = [d for d in link_destinations(text) if d.startswith("https://doi.org/")]
    assert doi_links and not [d for d in doi_links if ENC_OPEN in d or ENC_CLOSE in d]
    # the document links every DOI twice (title and doi: label), and each destination is exactly the address the page builds
    assert Counter(doi_links) == Counter(u for e in entries for u in [V.link_url("doi", e)] * 2 if u)
    for e in entries:
        if e["doi"]:
            assert f"doi:[{BM.esc(e['doi'])}](" in text, e["id"]
    assert [e["id"] for e in entries if "(" in e["doi"] or ")" in e["doi"]] == ["LIB-492", "LIB-199"]  # the two records the audit named
