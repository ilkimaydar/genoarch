"""The owner's refresh script: manifest rules, dry run by default, no write without --write, acknowledgements, budget and diffs.

All requests go to a fake transport or a scripted opener; the real default transport is only constructed to prove that it refuses to start.
"""

from __future__ import annotations

import hashlib
import io
import json
import runpy
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest
from conn_helpers import ALLOW_NETWORK, FIXTURES_DIR, PACKAGE_DIR, FakeTime, ScriptedOpener, fixed_clock, fixture_by_id, ok
from genoarch_connectors.errors import FixtureFormatError, NetworkDisabledError, TransportError
from genoarch_connectors.fixtures_io import RECORDED, load_directory, load_fixture
from genoarch_connectors.refresh import (
    ACK_EGRESS,
    BUDGET_PER_ENTRY,
    ManifestEntry,
    build_entry_request,
    diff_bodies,
    diff_json,
    list_plan,
    load_manifest,
    main,
    run_refresh,
    select_entries,
)
from genoarch_connectors.registry import default_live_transport
from genoarch_connectors.transports import LiveTransport, ReplayTransport
from genoarch_connectors.wire import Response, request_key

MANIFEST = FIXTURES_DIR / "manifest.json"
ENTRIES = load_manifest(MANIFEST)
BY_ID = {e.fixture_id: e for e in ENTRIES}


class Canned:
    """A transport that answers every request with one function and remembers the requests."""

    def __init__(self, answer) -> None:
        self.answer = answer
        self.requests: list = []

    def send(self, request):
        self.requests.append(request)
        return self.answer(request)


def body_of(fixture_id: str) -> bytes:
    return fixture_by_id(fixture_id).response.body


def run(argv: list[str], transport, tmp_path: Path):
    """Run main() against a copy of the fixtures folder and return (exit code, printed text, copy)."""
    folder = tmp_path / "fixtures"
    if not folder.exists():
        shutil.copytree(FIXTURES_DIR, folder)
    out = io.StringIO()
    code = main(
        [*argv, "--manifest", str(folder / "manifest.json"), "--fixtures-dir", str(folder)],
        transport_factory=lambda budget: transport,
        clock=fixed_clock,
        out=out,
    )
    return code, out.getvalue(), folder


def snapshot(folder: Path) -> dict[str, str]:
    return {str(p.relative_to(folder)): hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(folder.rglob("*")) if p.is_file()}


# ----- the committed manifest ----------------------------------------------------------------------------------------------------


def test_every_manifest_entry_builds_its_request_without_any_network() -> None:
    assert len(ENTRIES) >= 21
    for entry in ENTRIES:
        assert build_entry_request(entry).url.startswith("https://")


def test_every_entry_names_its_recorded_file_after_its_id() -> None:
    for entry in ENTRIES:
        assert entry.file == f"recorded/RECORDED_{entry.fixture_id}.json"


def test_existing_recorded_entries_have_the_request_key_of_their_fixture_file() -> None:
    checked = 0
    for entry in ENTRIES:
        path = FIXTURES_DIR / entry.file
        if path.exists():
            assert load_fixture(path).key == request_key(build_entry_request(entry)), entry.fixture_id
            checked += 1
    assert checked >= 11


def test_entries_without_a_recorded_file_name_a_synthetic_stand_in_to_compare_with() -> None:
    for entry in ENTRIES:
        if not (FIXTURES_DIR / entry.file).exists():
            assert entry.compare_with and (FIXTURES_DIR / entry.compare_with).exists(), entry.fixture_id
            assert load_fixture(FIXTURES_DIR / entry.compare_with).adapter == entry.adapter


def test_the_share_alike_entries_need_an_acknowledgement_to_be_written() -> None:
    assert {e.fixture_id for e in ENTRIES if e.requires_ack} == {"chembl_target_by_uniprot_p00533", "chembl_mechanism_chembl203"}
    assert {e.requires_ack for e in ENTRIES if e.requires_ack} == {"SHARE_ALIKE"}


def test_the_cursor_page_is_a_manual_entry_because_cursors_go_stale() -> None:
    assert BY_ID["europepmc_search_lite_fbn1_page2"].refresh is False
    assert "europepmc_search_lite_fbn1_page2" not in {e.fixture_id for e in select_entries(ENTRIES, None)}


# ----- manifest validation ---------------------------------------------------------------------------------------------------------


def write_manifest(tmp_path: Path, entries: list[dict] | None = None, top: dict | None = None) -> Path:
    base = {"manifest_format": 1, "entries": entries if entries is not None else []}
    base.update(top or {})
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps(base), encoding="utf-8")
    return path


def entry_dict(**overrides) -> dict:
    values = {"fixture_id": "demo", "adapter": "europepmc.search", "params": {"query": "FBN1"}, "file": "recorded/RECORDED_demo.json"}
    values.update(overrides)
    return values


def test_a_minimal_manifest_entry_loads_with_defaults(tmp_path: Path) -> None:
    (entry,) = load_manifest(write_manifest(tmp_path, [entry_dict()]))
    assert (entry.refresh, entry.requires_ack, entry.compare_with, entry.redactions) == (True, None, None, ())


@pytest.mark.parametrize(
    ("label", "entries", "top"),
    [
        ("unknown adapter", [entry_dict(adapter="nope.nothing")], {}),
        ("duplicate id", [entry_dict(), entry_dict()], {}),
        ("path leaves the folder", [entry_dict(file="../outside/RECORDED_demo.json")], {}),
        ("absolute path", [entry_dict(file="/tmp/RECORDED_demo.json")], {}),
        ("compare path leaves the folder", [entry_dict(compare_with="../x.json")], {}),
        ("file name does not follow the id", [entry_dict(file="recorded/RECORDED_other.json")], {}),
        ("missing params", [{"fixture_id": "demo", "adapter": "europepmc.search", "file": "recorded/RECORDED_demo.json"}], {}),
        ("params not an object", [entry_dict(params=["a"])], {}),
        ("wrong format number", [entry_dict()], {"manifest_format": 2}),
        ("entries not a list", None, {"entries": {}}),
    ],
)
def test_a_manifest_that_breaks_a_rule_is_refused(tmp_path: Path, label: str, entries: list | None, top: dict) -> None:
    with pytest.raises(FixtureFormatError):
        load_manifest(write_manifest(tmp_path, entries, top))


def test_a_missing_or_unreadable_manifest_is_refused(tmp_path: Path) -> None:
    with pytest.raises(FixtureFormatError):
        load_manifest(tmp_path / "absent.json")
    bad = tmp_path / "bad.json"
    bad.write_text("{nope", encoding="utf-8")
    with pytest.raises(FixtureFormatError):
        load_manifest(bad)


def test_selecting_entries_by_id_keeps_the_given_order_and_refuses_unknown_ids() -> None:
    chosen = select_entries(ENTRIES, ["ncbi_esearch_pubmed_zero_hits", "europepmc_search_lite_fbn1_page2"])
    assert [e.fixture_id for e in chosen] == ["ncbi_esearch_pubmed_zero_hits", "europepmc_search_lite_fbn1_page2"]
    with pytest.raises(FixtureFormatError):
        select_entries(ENTRIES, ["not_an_entry"])


# ----- diffs -----------------------------------------------------------------------------------------------------------------------


def test_equal_documents_have_no_diff() -> None:
    assert diff_json({"a": [1, {"b": "x"}]}, {"a": [1, {"b": "x"}]}) == []


def test_added_removed_and_retyped_keys_are_reported() -> None:
    old = {"keep": 1, "gone": "x", "retyped": 1, "nested": {"a": 1}}
    new = {"keep": 1, "added": [], "retyped": "1", "nested": {"a": 1, "b": 2}}
    lines = diff_json(old, new)
    assert (
        "- $.gone: removed" in lines
        and "+ $.added: added (list)" in lines
        and "~ $.retyped: type number -> str" in lines
        and "+ $.nested.b: added (number)" in lines
    )


def test_a_value_change_is_reported_unless_only_the_shape_is_compared() -> None:
    assert diff_json({"a": "old"}, {"a": "new"}) == ['~ $.a: "old" -> "new"']
    assert diff_json({"a": "old"}, {"a": "new"}, shape_only=True) == []
    assert diff_json({"a": [1, 2]}, {"a": [1, 2, 3]}) == ["~ $.a: length 2 -> 3"]
    assert diff_json({"a": [1, 2]}, {"a": [1, 2, 3]}, shape_only=True) == []


def test_ints_and_floats_are_one_kind_but_booleans_are_not_numbers() -> None:
    assert diff_json({"a": 1}, {"a": 1.0}) == []
    assert diff_json({"a": 1}, {"a": True}) == ["~ $.a: type number -> bool"]


def test_a_long_diff_is_cut_with_a_count_of_the_rest() -> None:
    lines = diff_json({}, {f"k{n:02d}": 1 for n in range(60)}, limit=10)
    assert len(lines) == 11 and lines[-1] == "... 50 more differences"


def test_bodies_are_compared_as_json_when_possible_and_as_text_otherwise() -> None:
    assert diff_bodies(None, b"{}") == []
    assert diff_bodies(b'{"a":1}', b'{"a":2}') == ["~ $.a: 1 -> 2"]
    text = diff_bodies(b"<a>\n<b>1</b>\n</a>\n", b"<a>\n<b>2</b>\n</a>\n")
    assert any(line.startswith("-<b>1") for line in text) and any(line.startswith("+<b>2") for line in text)
    assert diff_bodies(b"<a>1</a>", b"<a>2</a>", shape_only=True) == []


# ----- listing ---------------------------------------------------------------------------------------------------------------------


def test_list_prints_each_planned_request_with_its_egress_level_and_never_needs_the_network(tmp_path: Path) -> None:
    def refuse(_budget: int):
        raise AssertionError("--list must not build a transport")

    out = io.StringIO()
    assert main(["--list"], transport_factory=refuse, out=out) == 0
    text = out.getvalue()
    assert "ensembl_vep_region_doc_examples: POST https://rest.ensembl.org/vep/human/region [egress E2" in text
    assert "monarch_semsim_compare_doc_example" in text and "[egress E3" in text
    assert "write needs --ack SHARE_ALIKE" in text and "SECRET" not in text.upper().replace("SHARE_ALIKE", "")


def test_list_plan_works_on_a_chosen_entry_alone() -> None:
    out = io.StringIO()
    list_plan([BY_ID["ncbi_esearch_pubmed_zero_hits"]], out)
    assert out.getvalue().startswith("ncbi_esearch_pubmed_zero_hits: GET https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi?db=pubmed")


def test_the_command_line_wrapper_lists_without_a_network_gate(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    monkeypatch.delenv(ALLOW_NETWORK, raising=False)
    monkeypatch.setattr(sys, "argv", ["refresh_fixtures.py", "--list"])
    with pytest.raises(SystemExit) as raised:
        runpy.run_path(str(PACKAGE_DIR / "scripts" / "refresh_fixtures.py"), run_name="__main__")
    assert raised.value.code == 0
    assert "europepmc_search_lite_fbn1_page1" in capsys.readouterr().out


# ----- the network gate and the budget -----------------------------------------------------------------------------------------------


def test_without_the_environment_variable_the_real_default_transport_refuses_and_the_exit_code_is_2(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.delenv(ALLOW_NETWORK, raising=False)
    folder = tmp_path / "fixtures"
    shutil.copytree(FIXTURES_DIR, folder)
    out = io.StringIO()
    code = main(["--manifest", str(folder / "manifest.json"), "--fixtures-dir", str(folder), "--only", "ncbi_esearch_pubmed_zero_hits"], out=out)
    assert code == 2 and ALLOW_NETWORK in out.getvalue()
    assert snapshot(folder) == snapshot(tmp_path / "fixtures")


def test_a_network_disabled_error_stops_the_whole_run() -> None:
    def refuse(_request):
        raise NetworkDisabledError("off")

    with pytest.raises(NetworkDisabledError):
        run_refresh([BY_ID["ncbi_esearch_pubmed_zero_hits"]], Canned(refuse), fixtures_dir=FIXTURES_DIR, clock=fixed_clock, out=io.StringIO())


def test_the_default_budget_is_two_requests_per_selected_entry_and_can_be_overridden(tmp_path: Path) -> None:
    seen: list[int] = []

    def factory(budget: int):
        seen.append(budget)
        return Canned(lambda request: Response(503, (), b""))

    for argv in (["--only", "ncbi_esearch_pubmed_zero_hits"], ["--only", "ncbi_esearch_pubmed_zero_hits", "--max-requests", "3"]):
        folder = tmp_path / "f"
        if not folder.exists():
            shutil.copytree(FIXTURES_DIR, folder)
        main(
            [*argv, "--manifest", str(folder / "manifest.json"), "--fixtures-dir", str(folder)], transport_factory=factory, clock=fixed_clock, out=io.StringIO()
        )
    assert seen == [BUDGET_PER_ENTRY * 1, 3]


def test_when_the_live_budget_is_spent_the_run_stops_and_says_so(tmp_path: Path) -> None:
    fake = FakeTime()
    opener = ScriptedOpener(ok(body_of("europepmc_search_lite_zero_hits")), ok(body_of("ncbi_esearch_pubmed_zero_hits")), ok(b"{}"))
    live = LiveTransport(environ={ALLOW_NETWORK: "1"}, opener=opener, clock=fake.clock, sleep=fake.sleep, max_requests=2)
    code, text, _ = run(
        ["--only", "europepmc_search_lite_zero_hits", "--only", "ncbi_esearch_pubmed_zero_hits", "--only", "ncbi_esearch_pubmed_fbn1_aortic"], live, tmp_path
    )
    assert code == 0 and "STOP  ncbi_esearch_pubmed_fbn1_aortic" in text and len(opener.calls) == 2
    assert "2 requested" not in text and "3 requested" in text


# ----- dry run and --write ------------------------------------------------------------------------------------------------------------


def test_a_dry_run_compares_and_writes_nothing(tmp_path: Path) -> None:
    transport = Canned(lambda request: Response(200, (), body_of("europepmc_search_lite_zero_hits")))
    folder = tmp_path / "fixtures"
    shutil.copytree(FIXTURES_DIR, folder)
    before = snapshot(folder)
    code, text, _ = run(["--only", "europepmc_search_lite_zero_hits"], transport, tmp_path)
    assert code == 0 and snapshot(folder) == before
    assert "UNCHANGED" in text and "dry run: nothing written" in text and "0 written" in text


def test_an_unchanged_response_is_reported_as_unchanged_and_a_changed_one_shows_the_difference(tmp_path: Path) -> None:
    changed = json.loads(body_of("europepmc_search_lite_zero_hits"))
    changed["hitCount"] = 7
    changed["newKey"] = "x"
    transport = Canned(lambda request: Response(200, (), json.dumps(changed).encode()))
    code, text, _ = run(["--only", "europepmc_search_lite_zero_hits"], transport, tmp_path)
    assert code == 0 and "CHANGED" in text and "~ $.hitCount: 0 -> 7" in text and "+ $.newKey: added (str)" in text and "1 changed" in text


def test_write_replaces_a_recorded_fixture_keeps_its_hand_written_note_and_stores_only_under_recorded(tmp_path: Path) -> None:
    changed = json.loads(body_of("europepmc_search_lite_zero_hits"))
    changed["hitCount"] = 7
    transport = Canned(lambda request: Response(200, (("Set-Cookie", "a=b"), ("Content-Type", "application/json")), json.dumps(changed).encode()))
    folder = tmp_path / "fixtures"
    shutil.copytree(FIXTURES_DIR, folder)
    before = snapshot(folder)
    code, text, _ = run(["--only", "europepmc_search_lite_zero_hits", "--write"], transport, tmp_path)
    after = snapshot(folder)
    assert code == 0 and "written: recorded/RECORDED_europepmc_search_lite_zero_hits.json" in text
    assert {name for name in after if after[name] != before.get(name)} == {"recorded/RECORDED_europepmc_search_lite_zero_hits.json"}
    stored = load_fixture(folder / "recorded" / "RECORDED_europepmc_search_lite_zero_hits.json")
    assert json.loads(stored.response.body)["hitCount"] == 7 and stored.header["note"] == fixture_by_id("europepmc_search_lite_zero_hits").header["note"]
    assert stored.header["recorded_on"] == "2026-12-23" and stored.response.headers == (("content-type", "application/json"),)


def test_a_fresh_recording_of_an_unchanged_response_rewrites_the_file_byte_for_byte(tmp_path: Path) -> None:
    transport = Canned(lambda request: Response(200, (("Content-Type", "application/json;charset=UTF-8"),), body_of("europepmc_search_lite_zero_hits")))
    folder = tmp_path / "fixtures"
    shutil.copytree(FIXTURES_DIR, folder)
    before = snapshot(folder)
    run(["--only", "europepmc_search_lite_zero_hits", "--write"], transport, tmp_path)
    assert snapshot(folder) == before


def test_a_non_200_answer_is_reported_and_nothing_is_stored_even_with_write(tmp_path: Path) -> None:
    transport = Canned(lambda request: Response(503, (), b"busy"))
    folder = tmp_path / "fixtures"
    shutil.copytree(FIXTURES_DIR, folder)
    before = snapshot(folder)
    code, text, _ = run(["--only", "europepmc_search_lite_zero_hits", "--write"], transport, tmp_path)
    assert code == 0 and "FAIL  europepmc_search_lite_zero_hits: HTTP 503; nothing stored" in text and "1 failed" in text and snapshot(folder) == before


def test_a_transport_error_is_reported_by_class_name_only_and_the_run_goes_on(tmp_path: Path) -> None:
    def answer(request):
        if request.host == "www.ebi.ac.uk":
            raise TransportError("secret detail https://x.example/?q=private")
        return Response(200, (), body_of("ncbi_esearch_pubmed_zero_hits"))

    code, text, _ = run(["--only", "europepmc_search_lite_zero_hits", "--only", "ncbi_esearch_pubmed_zero_hits"], Canned(answer), tmp_path)
    assert code == 0 and "FAIL  europepmc_search_lite_zero_hits: TransportError" in text and "UNCHANGED ncbi_esearch_pubmed_zero_hits" in text
    assert "secret detail" not in text and "private" not in text


def test_an_entry_with_no_recorded_file_is_compared_with_its_synthetic_stand_in_by_shape_and_written_as_a_new_recorded_file(tmp_path: Path) -> None:
    stand_in = json.loads(fixture_by_id("uniprot_entry_a0syn1").response.body)
    fresh = {**stand_in, "primaryAccession": "P35555", "extraKey": 1}
    transport = Canned(lambda request: Response(200, (), json.dumps(fresh).encode()))
    code, text, folder = run(["--only", "uniprot_entry_p35555", "--write"], transport, tmp_path)
    assert code == 0 and "+ $.extraKey: added (number)" in text and "primaryAccession" not in text
    assert "SYNTHETIC fixture uniprot_entry_a0syn1 is now superseded; delete synthetic/SYNTHETIC_uniprot_entry_a0syn1.json" in text
    stored = load_fixture(folder / "recorded" / "RECORDED_uniprot_entry_p35555.json")
    assert stored.kind == RECORDED and "replaces the SYNTHETIC stand-in uniprot_entry_a0syn1" in stored.header["note"]
    assert len(load_directory(folder)) == len(load_directory(FIXTURES_DIR)) + 1


def test_with_no_stand_in_and_no_recorded_file_the_entry_is_new(tmp_path: Path) -> None:
    folder = tmp_path / "fixtures"
    shutil.copytree(FIXTURES_DIR, folder)
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    manifest["entries"].append(
        {
            "fixture_id": "europepmc_new",
            "adapter": "europepmc.search",
            "params": {"query": "FBN1", "page_size": 1},
            "file": "recorded/RECORDED_europepmc_new.json",
        }
    )
    (folder / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    transport = Canned(lambda request: Response(200, (), body_of("europepmc_search_lite_zero_hits")))
    code, text, _ = run(["--only", "europepmc_new", "--write"], transport, tmp_path)
    assert code == 0 and "NEW       europepmc_new" in text and (folder / "recorded" / "RECORDED_europepmc_new.json").exists()


# ----- acknowledgements --------------------------------------------------------------------------------------------------------------


def test_variant_and_phenotype_entries_are_skipped_without_the_examples_only_acknowledgement(tmp_path: Path) -> None:
    transport = Canned(lambda request: Response(200, (), b"{}"))
    code, text, _ = run(["--only", "ensembl_vep_region_doc_examples", "--only", "monarch_semsim_compare_doc_example"], transport, tmp_path)
    assert code == 0 and text.count("SKIP") == 2 and "2 skipped" in text and transport.requests == []
    assert ACK_EGRESS in text


def test_with_the_examples_only_acknowledgement_those_entries_are_sent(tmp_path: Path) -> None:
    transport = Canned(lambda request: Response(200, (), b'{"a": 1}'))
    code, text, _ = run(["--only", "monarch_semsim_compare_doc_example", "--ack", ACK_EGRESS], transport, tmp_path)
    assert code == 0 and "SKIP" not in text and len(transport.requests) == 1


def test_share_alike_entries_are_compared_but_not_written_without_their_acknowledgement(tmp_path: Path) -> None:
    transport = Canned(lambda request: Response(200, (), b'{"targets": [], "page_meta": {"total_count": 0}}'))
    code, text, folder = run(["--only", "chembl_target_by_uniprot_p00533", "--write"], transport, tmp_path)
    assert code == 0 and "not written: needs --ack SHARE_ALIKE" in text and "0 written" in text
    assert not (folder / "recorded" / "RECORDED_chembl_target_by_uniprot_p00533.json").exists()


def test_share_alike_entries_are_written_with_their_acknowledgement(tmp_path: Path) -> None:
    transport = Canned(lambda request: Response(200, (), b'{"targets": [], "page_meta": {"total_count": 0}}'))
    code, text, folder = run(["--only", "chembl_target_by_uniprot_p00533", "--write", "--ack", "SHARE_ALIKE"], transport, tmp_path)
    assert code == 0 and "1 written" in text
    assert (folder / "recorded" / "RECORDED_chembl_target_by_uniprot_p00533.json").exists()


# ----- usage errors ---------------------------------------------------------------------------------------------------------------------


def test_an_unknown_entry_id_or_a_bad_manifest_gives_exit_code_2_and_no_request(tmp_path: Path) -> None:
    transport = Canned(lambda request: Response(200, (), b"{}"))
    code, text, _ = run(["--only", "no_such_entry"], transport, tmp_path)
    assert code == 2 and "error:" in text and transport.requests == []
    out = io.StringIO()
    assert main(["--manifest", str(tmp_path / "absent.json")], transport_factory=lambda b: transport, out=out) == 2
    assert transport.requests == []


def test_the_manifest_entry_type_is_a_frozen_dataclass() -> None:
    entry = ManifestEntry("x", "europepmc.search", {}, (), True, None, "recorded/RECORDED_x.json")
    with pytest.raises(Exception):
        entry.fixture_id = "y"  # type: ignore[misc]


def test_run_refresh_uses_the_injected_clock_for_the_recording_date(tmp_path: Path) -> None:
    transport = Canned(lambda request: Response(200, (), body_of("europepmc_search_lite_zero_hits")))
    folder = tmp_path / "fixtures"
    shutil.copytree(FIXTURES_DIR, folder)
    run_refresh(
        [BY_ID["europepmc_search_lite_zero_hits"]],
        transport,
        fixtures_dir=folder,
        clock=lambda: datetime(2027, 1, 2, 3, 4, 5, tzinfo=timezone.utc),
        out=io.StringIO(),
        write=True,
    )
    assert load_fixture(folder / "recorded" / "RECORDED_europepmc_search_lite_zero_hits.json").header["recorded_on"] == "2027-01-02"


def test_replaying_the_committed_fixtures_through_the_refresh_loop_reports_every_recorded_entry_unchanged(tmp_path: Path) -> None:
    replay = ReplayTransport(load_directory(FIXTURES_DIR))
    recorded_ids = [e.fixture_id for e in ENTRIES if (FIXTURES_DIR / e.file).exists()]
    code, text, _ = run([flag for name in recorded_ids for flag in ("--only", name)], replay, tmp_path)
    assert code == 0 and text.count("UNCHANGED") == len(recorded_ids) and "0 changed" in text and "0 failed" in text


def test_the_default_live_transport_is_the_one_the_script_would_use() -> None:
    assert isinstance(default_live_transport(), LiveTransport)
