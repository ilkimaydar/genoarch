"""Fixture files: format rules, redaction, the RECORDED and SYNTHETIC labels, loading and writing."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from conn_helpers import FIXTURES_DIR, all_fixture_files, fixture_by_id
from genoarch_connectors.errors import FixtureFormatError
from genoarch_connectors.fixtures_io import (
    FIXTURE_FORMAT,
    RECORDED,
    SAFE_RESPONSE_HEADERS,
    SYNTHETIC,
    Fixture,
    apply_redactions,
    dumps_fixture,
    fixture_from_dict,
    fixture_to_dict,
    load_directory,
    load_fixture,
    redact_europepmc_json,
    redact_pubmed_xml,
    safe_headers,
    write_fixture,
)
from genoarch_connectors.wire import Request, Response, make_request

RECORDED_HEADER = {"recorded_on": "2026-12-23", "note": "a test exchange", "redactions": [], "plan_sections": ["A4 2.9"]}
SYNTHETIC_HEADER = {"note": "a synthetic exchange", "plan_sections": ["A4 2.2"], "unverified_fields": ["everything"]}


def make_fixture(
    kind: str = RECORDED, fixture_id: str = "demo", *, request: Request | None = None, response: Response | None = None, header: Any = None
) -> Fixture:
    request = request or make_request("GET", "https://www.ebi.ac.uk/europepmc/webservices/rest/search", params={"query": fixture_id})
    response = response or Response(200, (("content-type", "application/json"),), b'{"a":1}')
    header = header if header is not None else (RECORDED_HEADER if kind == RECORDED else SYNTHETIC_HEADER)
    return Fixture(kind, fixture_id, "europepmc.search", request, response, header)


def stored(tmp_path: Path, fixture: Fixture) -> Path:
    folder = "recorded" if fixture.kind == RECORDED else "synthetic"
    path = tmp_path / folder / f"{fixture.kind}_{fixture.fixture_id}.json"
    write_fixture(path, fixture)
    return path


def edited(fixture: Fixture, mutate) -> dict[str, Any]:
    data = fixture_to_dict(fixture)
    mutate(data)
    return data


# ----- the committed fixtures ------------------------------------------------------------------------------------------


def test_every_committed_fixture_loads_and_is_labelled_by_its_folder() -> None:
    fixtures = all_fixture_files()
    assert len(fixtures) >= 20
    for fixture in fixtures:
        assert fixture.kind in (RECORDED, SYNTHETIC)
        assert fixture.path is not None and fixture.path.parent.name == fixture.kind.lower()
        assert fixture.path.name == f"{fixture.kind}_{fixture.fixture_id}.json"


def test_europe_pmc_and_ncbi_fixtures_are_recorded_and_every_other_adapter_still_has_a_synthetic_or_recorded_one() -> None:
    by_adapter: dict[str, set[str]] = {}
    for fixture in all_fixture_files():
        by_adapter.setdefault(fixture.adapter, set()).add(fixture.kind)
    for name in ("europepmc.search", "ncbi.esearch", "ncbi.esummary", "ncbi.efetch"):
        assert by_adapter[name] == {RECORDED}, name
    for name in (
        "ensembl.lookup_symbol",
        "ensembl.vep_region",
        "uniprot.entry",
        "uniprot.search",
        "opentargets.associations",
        "chembl.target_by_uniprot",
        "chembl.mechanism",
        "monarch.association",
        "monarch.semsim_compare",
    ):
        assert by_adapter[name], name


def test_every_synthetic_fixture_says_so_and_names_its_plan_section_and_unverified_fields() -> None:
    for fixture in (f for f in all_fixture_files() if f.kind == SYNTHETIC):
        raw = json.loads(fixture.path.read_text(encoding="utf-8"))
        assert raw["synthetic"] is True
        assert raw["plan_sections"], fixture.fixture_id
        assert "SYNTHETIC" in fixture.path.name
        assert "unverified_fields" in raw


def test_every_recorded_fixture_has_a_recording_date_and_says_it_is_not_synthetic() -> None:
    for fixture in (f for f in all_fixture_files() if f.kind == RECORDED):
        raw = json.loads(fixture.path.read_text(encoding="utf-8"))
        assert raw["synthetic"] is False
        assert raw["recorded_on"] == "2026-12-23"
        assert raw["note"] and raw["plan_sections"]


def test_committed_fixtures_store_json_bodies_as_json_and_xml_as_text() -> None:
    assert json.loads(fixture_by_id("ncbi_efetch_pubmed_2_xml").path.read_text(encoding="utf-8"))["response"]["body"]["encoding"] == "text"
    assert json.loads(fixture_by_id("ncbi_esearch_pubmed_fbn1_aortic").path.read_text(encoding="utf-8"))["response"]["body"]["encoding"] == "json"


def test_committed_fixture_files_are_rewritten_byte_for_byte_by_the_writer(tmp_path: Path) -> None:
    for fixture in all_fixture_files():
        assert dumps_fixture(fixture) == fixture.path.read_text(encoding="utf-8"), fixture.fixture_id


# ----- round trip and format rules -----------------------------------------------------------------------------------


@pytest.mark.parametrize("kind", [RECORDED, SYNTHETIC])
def test_a_fixture_survives_a_write_and_a_read(tmp_path: Path, kind: str) -> None:
    fixture = make_fixture(kind)
    loaded = load_fixture(stored(tmp_path, fixture))
    assert (loaded.kind, loaded.fixture_id, loaded.adapter, loaded.key) == (kind, "demo", "europepmc.search", fixture.key)
    assert loaded.response.status == 200 and loaded.response.body == b'{"a":1}'
    assert loaded.header["note"]


def test_a_text_body_round_trips_unchanged(tmp_path: Path) -> None:
    xml = b'<?xml version="1.0"?>\n<Root>\n  <A>x</A>\n</Root>\n'
    fixture = make_fixture(response=Response(200, (("content-type", "text/xml"),), xml))
    assert load_fixture(stored(tmp_path, fixture)).response.body == xml


def test_a_post_body_round_trips_and_keeps_the_request_key(tmp_path: Path) -> None:
    request = make_request(
        "POST", "https://rest.ensembl.org/vep/human/region", headers={"content-type": "application/json"}, body=b'{"variants":["1 1 . A G . . ."]}'
    )
    loaded = load_fixture(stored(tmp_path, make_fixture(request=request)))
    assert loaded.request.body == request.body and loaded.key == make_fixture(request=request).key


def test_replay_response_marks_its_origin() -> None:
    assert make_fixture(RECORDED).replay_response().origin == "replay:RECORDED:2026-12-23"
    assert make_fixture(SYNTHETIC).replay_response().origin == "replay:SYNTHETIC"


@pytest.mark.parametrize(
    ("label", "mutate"),
    [
        ("format version", lambda d: d.update(fixture_format=2)),
        ("kind", lambda d: d.update(kind="LIVE")),
        ("synthetic flag", lambda d: d.update(synthetic=True)),
        ("missing id", lambda d: d.update(fixture_id="")),
        ("missing adapter", lambda d: d.pop("adapter")),
        ("recording date missing", lambda d: d.pop("recorded_on")),
        ("recording date shape", lambda d: d.update(recorded_on="23 December 2026")),
        ("request missing", lambda d: d.pop("request")),
        ("response missing", lambda d: d.pop("response")),
        ("key mismatch", lambda d: d.update(request_key="rk1:" + "0" * 64)),
        ("secret params in file", lambda d: d["request"].update(secret_params=[["api_key", "x"]])),
        ("response header off the allow-list", lambda d: d["response"]["headers"].append(["set-cookie", "a=b"])),
        ("request header off the allow-list", lambda d: d["request"]["headers"].append(["user-agent", "x"])),
        ("body encoding", lambda d: d["response"]["body"].update(encoding="base64")),
        ("status missing", lambda d: d["response"].pop("status")),
        ("method", lambda d: d["request"].update(method="DELETE")),
    ],
)
def test_a_recorded_fixture_that_breaks_a_rule_is_refused(label: str, mutate) -> None:
    data = edited(make_fixture(RECORDED), mutate)
    with pytest.raises(FixtureFormatError):
        fixture_from_dict(data)


@pytest.mark.parametrize(
    ("label", "mutate"),
    [
        ("plan sections missing", lambda d: d.pop("plan_sections")),
        ("plan sections empty", lambda d: d.update(plan_sections=[])),
        ("synthetic flag false", lambda d: d.update(synthetic=False)),
        ("unverified fields not a list", lambda d: d.update(unverified_fields="all")),
    ],
)
def test_a_synthetic_fixture_that_breaks_a_rule_is_refused(label: str, mutate) -> None:
    data = edited(make_fixture(SYNTHETIC), mutate)
    with pytest.raises(FixtureFormatError):
        fixture_from_dict(data)


def test_a_file_with_the_wrong_name_prefix_or_folder_is_refused(tmp_path: Path) -> None:
    text = dumps_fixture(make_fixture(RECORDED))
    for relative in ("recorded/demo.json", "recorded/SYNTHETIC_demo.json", "synthetic/RECORDED_demo.json", "RECORDED_demo.json"):
        path = tmp_path / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        with pytest.raises(FixtureFormatError):
            load_fixture(path)


def test_a_file_that_is_not_json_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "recorded" / "RECORDED_bad.json"
    path.parent.mkdir()
    path.write_text("{not json", encoding="utf-8")
    with pytest.raises(FixtureFormatError, match="not valid JSON"):
        load_fixture(path)


def test_a_fixture_with_secret_params_cannot_be_serialised() -> None:
    request = make_request(
        "GET", "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi", params={"db": "pubmed"}, secret_params={"api_key": "SECRETVALUE123"}
    )
    with pytest.raises(FixtureFormatError, match="secret"):
        fixture_to_dict(make_fixture(request=request))


def test_serialising_drops_response_headers_that_are_not_on_the_allow_list() -> None:
    response = Response(200, (("content-type", "application/json"), ("set-cookie", "a=b"), ("date", "today")), b"{}")
    assert fixture_to_dict(make_fixture(response=response))["response"]["headers"] == [["content-type", "application/json"]]


def test_the_header_allow_list_is_what_the_plan_needs_and_nothing_else() -> None:
    assert set(SAFE_RESPONSE_HEADERS) == {
        "content-type",
        "retry-after",
        "x-ratelimit-limit",
        "x-ratelimit-remaining",
        "x-ratelimit-reset",
        "x-ratelimit-period",
    }
    assert safe_headers((("content-type", "a"), ("server", "b"), ("retry-after", "3"))) == (("content-type", "a"), ("retry-after", "3"))


def test_fixture_format_constant_is_one() -> None:
    assert FIXTURE_FORMAT == 1


# ----- redaction -------------------------------------------------------------------------------------------------------

# The all-zero ORCID identifier, built from fragments so that no identifier-shaped literal sits in the file (INT01, hygiene finding F082).
ORCID_ALL_ZERO = "-".join(["0000"] * 4)


def test_europe_pmc_redaction_removes_abstracts_affiliations_and_author_ids_at_any_depth() -> None:
    body = json.dumps(
        {
            "resultList": {
                "result": [
                    {
                        "id": "1",
                        "title": "A title",
                        "abstractText": "a long abstract",
                        "authorIdList": {"authorId": [{"type": "ORCID", "value": ORCID_ALL_ZERO}]},
                        "authorAffiliationDetailsList": {"authorAffiliation": [{"affiliation": "Somewhere"}]},
                        "nested": {"affiliation": "Elsewhere"},
                    }
                ]
            }
        }
    ).encode()
    redacted = json.loads(redact_europepmc_json(body))
    item = redacted["resultList"]["result"][0]
    assert item == {"id": "1", "title": "A title", "nested": {}}


def test_pubmed_redaction_removes_abstracts_affiliations_identifiers_and_conflict_statements() -> None:
    xml = (
        b"<PubmedArticleSet><PubmedArticle><MedlineCitation><PMID>1</PMID><Article><ArticleTitle>T</ArticleTitle>"
        b"<Abstract><AbstractText>secret abstract</AbstractText></Abstract>"
        b'<AuthorList><Author><LastName>A</LastName><Identifier Source="ORCID">' + ORCID_ALL_ZERO.encode() + b"</Identifier>"
        b"<AffiliationInfo><Affiliation>Somewhere</Affiliation></AffiliationInfo></Author></AuthorList></Article>"
        b"<CoiStatement>none</CoiStatement></MedlineCitation></PubmedArticle></PubmedArticleSet>"
    )
    text = redact_pubmed_xml(xml).decode()
    for gone in ("secret abstract", "ORCID", "Somewhere", "CoiStatement", "AffiliationInfo"):
        assert gone not in text
    assert "<PMID>1</PMID>" in text and "<ArticleTitle>T</ArticleTitle>" in text and '<Abstract redacted="true"/>' in text


def test_applying_an_unknown_redaction_is_an_error_and_never_a_silent_skip() -> None:
    with pytest.raises(FixtureFormatError, match="unknown redaction"):
        apply_redactions(["no_such_redactor"], b"{}")


def test_redactions_apply_in_order_and_an_empty_list_changes_nothing() -> None:
    assert apply_redactions([], b"x") == b"x"
    assert apply_redactions(["europepmc_json"], b'{"abstractText":"a","id":"1"}') == b'{"id":"1"}'


# ----- loading and writing -----------------------------------------------------------------------------------------------


def test_load_directory_reads_every_fixture_and_skips_the_manifest() -> None:
    fixtures = load_directory(FIXTURES_DIR)
    assert len(fixtures) >= 20
    assert not any(f.path.name == "manifest.json" for f in fixtures)


def test_two_fixtures_with_one_request_key_of_the_same_kind_are_refused(tmp_path: Path) -> None:
    stored(tmp_path, make_fixture(RECORDED, "one"))
    twin = tmp_path / "recorded" / "RECORDED_two.json"
    twin.write_text(dumps_fixture(make_fixture(RECORDED, "one")).replace('"fixture_id": "one"', '"fixture_id": "two"'), encoding="utf-8")
    with pytest.raises(FixtureFormatError, match="same request key"):
        load_directory(tmp_path)


def test_a_recorded_fixture_supersedes_a_synthetic_one_with_the_same_request_key(tmp_path: Path) -> None:
    request = make_request("GET", "https://www.ebi.ac.uk/europepmc/webservices/rest/search", params={"query": "same"})
    stored(tmp_path, make_fixture(SYNTHETIC, "stand_in", request=request))
    stored(tmp_path, make_fixture(RECORDED, "real", request=request))
    loaded = load_directory(tmp_path)
    assert [(f.kind, f.fixture_id) for f in loaded] == [(RECORDED, "real")]


def test_a_synthetic_fixture_never_supersedes_a_recorded_one(tmp_path: Path) -> None:
    request = make_request("GET", "https://www.ebi.ac.uk/europepmc/webservices/rest/search", params={"query": "same"})
    stored(tmp_path, make_fixture(RECORDED, "a_real", request=request))
    stored(tmp_path, make_fixture(SYNTHETIC, "b_stand_in", request=request))
    assert [(f.kind, f.fixture_id) for f in load_directory(tmp_path)] == [(RECORDED, "a_real")]


def test_writing_over_an_existing_file_needs_the_overwrite_flag(tmp_path: Path) -> None:
    path = stored(tmp_path, make_fixture(RECORDED))
    before = path.read_text(encoding="utf-8")
    with pytest.raises(FixtureFormatError, match="exists"):
        write_fixture(path, make_fixture(RECORDED, response=Response(200, (), b'{"a":2}')))
    assert path.read_text(encoding="utf-8") == before
    write_fixture(path, make_fixture(RECORDED, response=Response(200, (), b'{"a":2}')), overwrite=True)
    assert load_fixture(path).response.body == b'{"a":2}'


def test_write_creates_missing_folders(tmp_path: Path) -> None:
    path = tmp_path / "deep" / "recorded" / "RECORDED_demo.json"
    write_fixture(path, make_fixture(RECORDED))
    assert path.exists()


def test_dumped_text_ends_with_a_newline_and_leads_with_the_header_fields() -> None:
    text = dumps_fixture(make_fixture(RECORDED))
    assert text.endswith("}\n")
    assert list(json.loads(text))[:6] == ["fixture_format", "kind", "synthetic", "fixture_id", "adapter", "recorded_on"]
