"""The append-only governance log: the hash chain over record versions, verify_chain, tamper, reorder and truncation tests, JSON lines helpers."""
from __future__ import annotations

import copy
import json
from datetime import datetime, timezone

import genoarch_gov as gov
import pytest
from genoarch_gov import chain

from ._helpers import NOW, finalize, load_example, next_version

CREATED = {2: "2026-12-05T09:00:00Z", 3: "2026-12-10T09:00:00Z", 4: "2026-12-16T09:00:00Z"}


def build_chain():
    """Four versions of the synthetic C1 case: two narrowings, then a widening back to E2 with a fresh attestation."""
    v1 = load_example("cgr_c1_deidentified")
    v2 = next_version(v1, lambda x: x.update(egress_ceiling="E1"), created_at=CREATED[2])
    v3 = next_version(v2, lambda x: x.update(processors_allowed=[]), created_at=CREATED[3])
    v4 = next_version(v3, lambda x: x.update(egress_ceiling="E2"), fresh_at="2026-12-15T09:00:00Z", created_at=CREATED[4])
    return [v1, v2, v3, v4]


def kinds(report):
    return [p.kind for p in report.problems]


def reseal(rec, fn):
    """Edit one record and recompute its own hash, as a forger who can write the file would."""
    edited = copy.deepcopy(rec)
    fn(edited)
    return finalize(edited)


# ---- verify_chain: what it accepts -------------------------------------------------------------------------------------------------------


def test_a_valid_chain_verifies_and_reports_its_head():
    versions = build_chain()
    report = gov.verify_chain(versions)
    assert report.ok and report.length == 4 and report.problems == ()
    assert report.head_hash == versions[-1]["audit"]["entry_hash"]


def test_a_single_record_and_an_empty_chain_verify():
    one = gov.verify_chain([load_example("cgr_c0_public_case")])
    assert one.ok and one.length == 1
    empty = gov.verify_chain([])
    assert empty.ok and empty.length == 0 and empty.head_hash is None


def test_a_chain_of_record_objects_verifies_like_a_chain_of_dicts():
    versions = build_chain()
    objects = [gov.load_record(v)[0] for v in versions]
    assert gov.verify_chain(objects) == gov.verify_chain(versions)


def test_a_generator_is_accepted():
    assert gov.verify_chain(v for v in build_chain()).ok


@pytest.mark.parametrize("not_a_chain", [None, 5, "text", b"bytes", {"a": 1}, load_example("cgr_c1_deidentified")])
def test_something_that_is_not_a_list_of_records_is_a_problem_not_an_exception(not_a_chain):
    report = gov.verify_chain(not_a_chain)
    assert not report.ok and kinds(report) == ["not_a_chain"]


def test_problem_kinds_are_a_closed_set():
    expected = {"record_rejected", "bad_start", "version_gap", "bad_link", "id_changed", "time_goes_back", "duplicate", "truncated", "anchor_mismatch"}
    assert set(chain.PROBLEM_KINDS) >= expected
    assert len(set(chain.PROBLEM_KINDS)) == len(chain.PROBLEM_KINDS)


# ---- tampering ------------------------------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("index", [0, 1, 2, 3])
def test_editing_a_record_without_resealing_it_is_found_at_that_record(index):
    versions = build_chain()
    versions[index] = dict(copy.deepcopy(versions[index]), data_class="C0")  # edited, hash left as it was
    report = gov.verify_chain(versions)
    assert not report.ok
    assert [(p.index, p.kind, p.code) for p in report.problems] == [(index, "record_rejected", "GOV_HASH_MISMATCH")]


@pytest.mark.parametrize("index", [0, 1, 2])
def test_editing_a_record_and_resealing_it_breaks_the_next_link(index):
    versions = build_chain()
    versions[index] = reseal(versions[index], lambda x: x["platform_uses"].update(drug_development_research=False))
    report = gov.verify_chain(versions)
    assert not report.ok and ("bad_link" in kinds(report))
    assert report.problems[0].index == index + 1


def test_editing_and_resealing_the_last_record_is_not_found_without_an_anchor_and_is_found_with_one():
    versions = build_chain()
    anchor = gov.anchor_of(versions)
    versions[-1] = reseal(versions[-1], lambda x: x.update(egress_ceiling="E0"))
    assert gov.verify_chain(versions).ok  # the limit of a hash chain: no later record points at the edited one
    report = gov.verify_chain(versions, anchor=anchor)
    assert not report.ok and kinds(report) == ["anchor_mismatch"]


def test_a_forger_who_recomputes_every_later_hash_defeats_the_chain_but_not_the_anchor():
    versions = build_chain()
    anchor = gov.anchor_of(versions)
    forged = [versions[0], reseal(versions[1], lambda x: x.update(egress_ceiling="E0"))]
    forged.append(reseal(versions[2], lambda x: x["audit"].update(prev_hash=forged[1]["audit"]["entry_hash"])))
    forged.append(reseal(versions[3], lambda x: x["audit"].update(prev_hash=forged[2]["audit"]["entry_hash"])))
    assert gov.verify_chain(forged).ok
    assert kinds(gov.verify_chain(forged, anchor=anchor)) == ["anchor_mismatch"]


def test_reordering_two_versions_is_found():
    versions = build_chain()
    versions[1], versions[2] = versions[2], versions[1]
    report = gov.verify_chain(versions)
    assert not report.ok and {"version_gap", "bad_link"} <= set(kinds(report))


def test_a_repeated_version_is_found():
    v = build_chain()
    report = gov.verify_chain([v[0], v[1], v[1], v[2]])
    assert not report.ok and "duplicate" in kinds(report)


def test_removing_the_first_version_is_found():
    report = gov.verify_chain(build_chain()[1:])
    assert not report.ok and report.problems[0].kind == "bad_start" and report.problems[0].index == 0


def test_removing_a_version_from_the_middle_is_found():
    v = build_chain()
    report = gov.verify_chain([v[0], v[2], v[3]])
    assert not report.ok and report.problems[0].index == 1 and {"version_gap", "bad_link"} <= set(kinds(report))


def test_removing_the_last_versions_is_found_only_with_an_anchor():
    versions = build_chain()
    anchor = gov.anchor_of(versions)
    for keep in (1, 2, 3):
        shorter = versions[:keep]
        assert gov.verify_chain(shorter).ok
        report = gov.verify_chain(shorter, anchor=anchor)
        assert not report.ok and kinds(report) == ["truncated"]


def test_a_chain_that_grew_after_the_anchor_still_verifies_against_it():
    versions = build_chain()
    old_anchor = gov.anchor_of(versions[:2])
    assert gov.verify_chain(versions, anchor=old_anchor).ok
    assert gov.verify_chain(versions, anchor=gov.anchor_of(versions)).ok


def test_an_anchor_for_another_chain_does_not_match():
    versions = build_chain()
    other = gov.anchor_of([load_example("cgr_c0_public_case")])
    assert kinds(gov.verify_chain(versions, anchor=other)) == ["anchor_mismatch"]


def test_a_change_of_case_or_governance_id_inside_a_chain_is_found():
    v = build_chain()
    v[2] = reseal(v[2], lambda x: x.update(case_id="case_synth99999"))
    v[3] = reseal(v[3], lambda x: x["audit"].update(prev_hash=v[2]["audit"]["entry_hash"]))
    assert "id_changed" in kinds(gov.verify_chain(v))


def test_a_version_dated_before_the_previous_one_is_found():
    v = build_chain()
    v[2] = reseal(v[2], lambda x: x.update(created_at="2026-12-02T09:00:00Z"))
    v[3] = reseal(v[3], lambda x: x["audit"].update(prev_hash=v[2]["audit"]["entry_hash"]))
    assert "time_goes_back" in kinds(gov.verify_chain(v))


def test_a_record_that_does_not_load_is_reported_with_its_code_and_the_chain_goes_on():
    v = build_chain()
    v[1] = {"not": "a record"}
    report = gov.verify_chain(v)
    assert not report.ok and report.problems[0].code == "GOV_NO_RECORD"
    assert report.length == 4 and report.head_hash == v[3]["audit"]["entry_hash"]


def test_a_report_is_plain_data():
    report = gov.verify_chain(build_chain()[1:])
    data = report.as_dict()
    assert json.loads(json.dumps(data)) == data and data["ok"] is False and data["problems"][0]["kind"] == "bad_start"


# ---- anchors and seal ----------------------------------------------------------------------------------------------------------------------------


def test_an_anchor_names_the_chain_its_length_and_its_head():
    versions = build_chain()
    anchor = gov.anchor_of(versions)
    assert anchor == gov.Anchor(versions[0]["governance_id"], 4, versions[-1]["audit"]["entry_hash"])
    assert anchor.as_dict() == {"governance_id": versions[0]["governance_id"], "head_hash": versions[-1]["audit"]["entry_hash"], "length": 4}


def test_only_a_chain_that_verifies_can_be_anchored():
    with pytest.raises(ValueError):
        gov.anchor_of([])
    with pytest.raises(ValueError):
        gov.anchor_of(build_chain()[1:])


@pytest.mark.parametrize("args", [("g", 0, "h"), ("g", -1, "h"), ("g", True, "h"), (1, 1, "h"), ("g", 1, None), ("g", "1", "h")])
def test_an_anchor_is_validated(args):
    with pytest.raises((TypeError, ValueError)):
        gov.Anchor(*args)


def test_seal_computes_the_entry_hash_of_a_valid_body_and_leaves_the_input_alone():
    body = load_example("cgr_c1_deidentified")
    body["audit"]["entry_hash"] = "0" * 64
    original = copy.deepcopy(body)
    sealed = gov.seal(body)
    assert body == original and sealed["audit"]["entry_hash"] == load_example("cgr_c1_deidentified")["audit"]["entry_hash"]
    assert gov.seal(sealed) == sealed


def test_seal_refuses_a_body_that_is_not_a_valid_record():
    body = load_example("cgr_c1_deidentified")
    body["egress_ceiling"] = "E3"  # breaks INV-07
    with pytest.raises(Exception):
        gov.seal(body)


# ---- the log ------------------------------------------------------------------------------------------------------------------------------------


def test_a_log_built_from_stored_records_has_every_chain_and_head():
    versions = build_chain()
    other = load_example("cgr_c0_public_case")
    log = gov.GovernanceLog.from_records([versions[0], other, versions[1], versions[2], versions[3]])
    assert len(log) == 5 and log.governance_ids() == (versions[0]["governance_id"], other["governance_id"])
    assert [r.record_version for r in log.chain(versions[0]["governance_id"])] == [1, 2, 3, 4]
    assert log.head(versions[0]["governance_id"]).audit.entry_hash == versions[-1]["audit"]["entry_hash"]
    assert log.head("gov_unknown00001") is None and log.chain("gov_unknown00001") == ()
    assert all(report.ok for report in log.verify().values())


def test_appending_builds_the_same_log_as_loading():
    versions = build_chain()
    log = gov.GovernanceLog()
    for v in versions:
        log.append(v, now=NOW)
    assert log.dumps() == gov.GovernanceLog.from_records(versions).dumps()


def test_a_log_has_no_way_to_remove_or_replace_a_record():
    log = gov.GovernanceLog.from_records(build_chain())
    public = {n for n in dir(log) if not n.startswith("_")}
    assert not public & {"pop", "remove", "clear", "delete", "replace", "insert", "update", "truncate", "__setitem__", "__delitem__"}
    log.records()  # a tuple copy: changing it cannot change the log
    assert isinstance(log.records(), tuple) and isinstance(log.chain(build_chain()[0]["governance_id"]), tuple)


def test_a_log_with_a_broken_chain_is_refused_with_the_reports():
    v = build_chain()
    with pytest.raises(gov.ChainBroken) as info:
        gov.GovernanceLog.from_records([v[0], v[2], v[3]])
    assert not info.value.reports[v[0]["governance_id"]].ok


def test_an_entry_that_does_not_load_makes_the_log_unreadable():
    v = build_chain()
    with pytest.raises(gov.ChainBroken) as info:
        gov.GovernanceLog.from_records([v[0], dict(v[1], data_class="C0")])
    assert "<unreadable>" in info.value.reports


def test_a_log_that_is_not_a_list_is_refused():
    with pytest.raises(gov.ChainBroken):
        gov.GovernanceLog.from_records({"a": 1})


def test_a_log_with_a_truncated_chain_is_refused_when_an_anchor_says_so():
    versions = build_chain()
    anchor = gov.anchor_of(versions)
    with pytest.raises(gov.ChainBroken):
        gov.GovernanceLog.from_records(versions[:2], anchors=[anchor])
    with pytest.raises(gov.ChainBroken):
        gov.GovernanceLog.from_records([], anchors=[anchor])
    assert gov.GovernanceLog.from_records(versions, anchors=[anchor])


def test_two_chains_for_one_case_are_refused():
    first = load_example("cgr_c1_deidentified")
    twin = reseal(first, lambda x: x.update(governance_id="gov_synth77777"))
    with pytest.raises(gov.ChainBroken):
        gov.GovernanceLog.from_records([first, twin])
    log = gov.GovernanceLog()
    log.append(first, now=NOW)
    with pytest.raises(gov.LogRefused) as info:
        log.append(twin, now=NOW)
    assert info.value.kind == "case_in_use"


def refused(log, record, kind):
    with pytest.raises(gov.LogRefused) as info:
        log.append(record, now=NOW)
    assert info.value.kind == kind, (info.value.kind, info.value.reason)
    return info.value


def test_append_refusals():
    v = build_chain()
    log = gov.GovernanceLog()
    refused(log, {"not": "a record"}, "record_rejected")
    refused(log, dict(v[0], data_class="C0"), "record_rejected")
    refused(log, v[1], "bad_start")  # no chain yet and this is version 2
    log.append(v[0], now=NOW)
    refused(log, v[2], "version_gap")
    wrong_link = reseal(v[1], lambda x: x["audit"].update(prev_hash="1" * 64))
    refused(log, wrong_link, "bad_link")
    other_case = reseal(v[1], lambda x: x.update(case_id="case_synth12345"))
    refused(log, other_case, "id_changed")
    earlier = next_version(v[0], lambda x: x.update(egress_ceiling="E1"), created_at="2026-11-01T09:00:00Z")
    refused(log, earlier, "time_goes_back")
    assert len(log) == 1  # nothing refused was added
    log.append(v[1], now=NOW)
    assert len(log) == 2
    refused(log, v[1], "version_gap")  # the same version again


def test_a_widening_without_a_fresh_attestation_is_refused_with_the_decision():
    v = build_chain()
    log = gov.GovernanceLog.from_records(v[:3])
    widen = next_version(v[2], lambda x: x.update(egress_ceiling="E2"), created_at=CREATED[4])
    error = refused(log, widen, "amendment_denied")
    assert error.decision is not None and error.decision.code.value == "GOV_ATTESTATION_REQUIRED"
    assert len(log) == 3


def test_a_revoked_chain_takes_no_further_version():
    v = build_chain()
    revoked = next_version(v[3], lambda x: x.update(status="revoked"), created_at="2026-12-20T09:00:00Z")
    log = gov.GovernanceLog.from_records(v)
    log.append(revoked, now=NOW)
    after = next_version(revoked, lambda x: x.update(status="active"), created_at="2026-12-21T09:00:00Z")
    error = refused(log, after, "amendment_denied")
    assert error.decision.code.value == "GOV_NOT_ACTIVE"


def test_the_version_in_force_at_a_time():
    v = build_chain()
    log = gov.GovernanceLog.from_records(v)
    gid = v[0]["governance_id"]

    def at(text):
        return log.in_force_at(gid, datetime.fromisoformat(text.replace("Z", "+00:00")))

    assert at("2026-11-30T00:00:00Z") is None
    assert at("2026-12-01T09:00:00Z").record_version == 1
    assert at("2026-12-05T08:59:59Z").record_version == 1
    assert at("2026-12-05T09:00:00Z").record_version == 2
    assert at("2026-12-12T00:00:00Z").record_version == 3
    assert at("2030-01-01T00:00:00Z").record_version == 4
    assert log.in_force_at("gov_unknown00001", NOW) is None
    with pytest.raises(ValueError):
        log.in_force_at(gid, datetime(2026, 12, 12))  # a naive time is ambiguous


def test_the_version_in_force_uses_the_utc_instant():
    from datetime import timedelta

    v = build_chain()
    log = gov.GovernanceLog.from_records(v)
    plus_two = timezone(timedelta(hours=2))
    assert log.in_force_at(v[0]["governance_id"], datetime(2026, 12, 5, 10, 0, tzinfo=plus_two)).record_version == 1
    assert log.in_force_at(v[0]["governance_id"], datetime(2026, 12, 5, 11, 0, tzinfo=plus_two)).record_version == 2


def test_the_gate_decides_on_the_version_in_force():
    v = build_chain()
    log = gov.GovernanceLog.from_records(v)
    gid = v[0]["governance_id"]
    before = log.in_force_at(gid, datetime(2026, 12, 3, tzinfo=timezone.utc))
    after = log.in_force_at(gid, datetime(2026, 12, 6, tzinfo=timezone.utc))
    request = ("egress", {"level": "E2", "processor": "gnomad"})
    assert gov.check(before, *request, now=NOW).allowed
    assert gov.check(after, *request, now=NOW).denied  # version 2 narrowed the ceiling to E1


def test_a_per_chain_anchor_from_the_log_matches_the_chain():
    v = build_chain()
    log = gov.GovernanceLog.from_records(v)
    assert log.anchor(v[0]["governance_id"]) == gov.anchor_of(v)
    with pytest.raises(KeyError):
        log.anchor("gov_unknown00001")
    assert all(r.ok for r in log.verify(anchors=[log.anchor(v[0]["governance_id"])]).values())


# ---- JSON lines ---------------------------------------------------------------------------------------------------------------------------------


def test_the_lines_are_canonical_json_and_the_text_is_deterministic():
    v = build_chain()
    text = gov.dumps_jsonl(v)
    assert text.endswith("\n") and text.count("\n") == 4 and text == gov.dumps_jsonl(v)
    assert all(line == json.dumps(json.loads(line), sort_keys=True, separators=(",", ":"), ensure_ascii=True) for line in text.splitlines())
    assert gov.dumps_jsonl([gov.load_record(x)[0] for x in v]) == text  # record objects give the same bytes as their dicts


def test_a_round_trip_gives_the_same_records():
    v = build_chain()
    back = gov.loads_jsonl(gov.dumps_jsonl(v))
    assert back == v and gov.verify_chain(back).ok


def test_an_empty_text_is_an_empty_log_and_an_empty_log_is_empty_text():
    assert gov.loads_jsonl("") == [] and gov.dumps_jsonl([]) == ""


@pytest.mark.parametrize(
    "text,line",
    [
        ("{}\n\n{}\n", 2), ("\n", 1), ("{}\n\n", 2), ("{}", 1), ('{"a": 1', 1), ('{"a": 1}\n[1, 2]\n', 2), ("5\n", 1), ('"x"\n', 1), ("null\n", 1),
        ('{"a": 1, "a": 2}\n', 1), ('{"a": NaN}\n', 1), ('{"a": Infinity}\n', 1), ("{}\n   \n", 2),
    ],
)
def test_a_log_text_that_is_not_one_json_object_per_line_is_refused(text, line):
    with pytest.raises(gov.JsonlError) as info:
        gov.loads_jsonl(text)
    assert info.value.line == line


def test_log_text_must_be_a_string():
    with pytest.raises(TypeError):
        gov.loads_jsonl(b"{}\n")  # type: ignore[arg-type]


def test_write_and_read_a_log_file(tmp_path):
    log = gov.GovernanceLog.from_records(build_chain())
    path = tmp_path / "gov_log.jsonl"
    gov.write_log(path, log)
    assert path.read_text(encoding="utf-8") == log.dumps()
    assert gov.read_log(path).dumps() == log.dumps()
    assert [p.name for p in tmp_path.iterdir()] == ["gov_log.jsonl"]  # no temporary file left behind


def test_write_log_does_not_replace_a_file_unless_asked(tmp_path):
    path = tmp_path / "gov_log.jsonl"
    path.write_text("existing\n", encoding="utf-8")
    log = gov.GovernanceLog.from_records(build_chain())
    with pytest.raises(FileExistsError):
        gov.write_log(path, log)
    assert path.read_text(encoding="utf-8") == "existing\n"
    gov.write_log(path, log, overwrite=True)
    assert path.read_text(encoding="utf-8") == log.dumps()


def test_write_log_refuses_a_log_that_does_not_verify(tmp_path):
    class Broken(gov.GovernanceLog):
        def verify(self, *, anchors=()):
            return {"gov_x": gov.ChainReport(False, 1, None, (gov.ChainProblem(0, "bad_link", "x"),))}

    with pytest.raises(gov.ChainBroken):
        gov.write_log(tmp_path / "x.jsonl", Broken())
    assert list(tmp_path.iterdir()) == []


def test_read_log_refuses_an_edited_file(tmp_path):
    versions = build_chain()
    path = tmp_path / "gov_log.jsonl"
    gov.write_log(path, gov.GovernanceLog.from_records(versions))
    lines = path.read_text(encoding="utf-8").splitlines()
    path.write_text("\n".join([lines[0], lines[2], lines[3]]) + "\n", encoding="utf-8")  # a line removed
    with pytest.raises(gov.ChainBroken):
        gov.read_log(path)
    path.write_text("\n".join(lines)[:-20] + "\n", encoding="utf-8")  # a line cut short
    with pytest.raises((gov.JsonlError, gov.ChainBroken)):
        gov.read_log(path)
    path.write_text("\n".join(lines), encoding="utf-8")  # no final newline: a partial write
    with pytest.raises(gov.JsonlError):
        gov.read_log(path)


def test_read_log_accepts_windows_line_endings(tmp_path):
    path = tmp_path / "gov_log.jsonl"
    path.write_bytes(gov.dumps_jsonl(build_chain()).replace("\n", "\r\n").encode("utf-8"))
    assert len(gov.read_log(path)) == 4


def test_append_record_creates_the_file_and_adds_one_line_per_version(tmp_path):
    v = build_chain()
    path = tmp_path / "gov_log.jsonl"
    for index, record in enumerate(v, start=1):
        gov.append_record(path, record, now=NOW)
        assert len(path.read_text(encoding="utf-8").splitlines()) == index
    assert gov.read_log(path).dumps() == gov.dumps_jsonl(v)


def test_append_record_leaves_the_file_alone_when_the_record_is_refused(tmp_path):
    v = build_chain()
    path = tmp_path / "gov_log.jsonl"
    gov.append_record(path, v[0], now=NOW)
    before = path.read_bytes()
    with pytest.raises(gov.LogRefused):
        gov.append_record(path, v[2], now=NOW)
    assert path.read_bytes() == before


def test_append_record_refuses_a_file_that_does_not_verify(tmp_path):
    v = build_chain()
    path = tmp_path / "gov_log.jsonl"
    path.write_text(gov.dumps_jsonl([v[0], v[2]]), encoding="utf-8")
    before = path.read_bytes()
    with pytest.raises(gov.ChainBroken):
        gov.append_record(path, v[3], now=NOW)
    assert path.read_bytes() == before


def test_the_helpers_use_no_database_and_no_network():
    import inspect

    source = inspect.getsource(chain)
    for forbidden in ("sqlite3", "psycopg", "socket", "urllib", "requests", "httpx", "subprocess"):
        assert forbidden not in source, forbidden
