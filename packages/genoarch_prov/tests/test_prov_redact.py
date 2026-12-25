"""Nothing the provenance modules report may echo an email address or a credential back, even when the caller's own data contains one."""
import json

import pytest
from genoarch_prov import (
    WITHHELD,
    ChainProblem,
    CrateError,
    EventRejected,
    Issue,
    ProvenanceLog,
    ProvError,
    canonical_json,
    looks_sensitive,
    redact,
    sensitive_paths,
    verify_chain,
)
from prov_helpers import RUN_ID, fill, lines_of

EMAIL = "person" + "@" + "example.invalid"  # built at run time so that no address is written in this file
TOKENS = {
    "github classic": "gh" + "p_" + "A" * 30,
    "github fine grained": "github" + "_pat_" + "B" * 30,
    "hub": "hf" + "_" + "C" * 30,
    "api key": "sk" + "-" + "D" * 30,
    "cloud id": "AK" + "IA" + "E" * 16,
    "chat": "xo" + "xb-" + "F" * 12,
}
AT = "2026-12-23T10:00:00.000Z"


@pytest.mark.parametrize("text", [EMAIL, f"contact {EMAIL} please", "a.b+c" + "@" + "sub.example.invalid", *TOKENS.values(), f"x {TOKENS['hub']} y"],
                         ids=lambda text: f"case-of-length-{len(text)}")  # ids keep the strings themselves out of pytest's output
def test_looks_sensitive_finds_email_addresses_and_credential_shapes(text):
    assert looks_sensitive(text) is True


@pytest.mark.parametrize("text", [
    "", "plain words", "at sign @ alone", "user" + "@" + "localhost", "hf_short", "sk-tooshort", "a" * 200, "run_t0", "sha256:" + "a" * 64,
])
def test_looks_sensitive_leaves_ordinary_text_alone(text):
    assert looks_sensitive(text) is False


def test_redact_returns_the_text_or_the_fixed_placeholder():
    assert redact("fine") == "fine" and redact(f"mail {EMAIL}") == WITHHELD and EMAIL not in WITHHELD and not looks_sensitive(WITHHELD)


def test_provenance_errors_redact_string_arguments_and_keep_the_rest():
    assert str(ProvError(f"bad {EMAIL}")) == WITHHELD and str(CrateError(f"bad {TOKENS['api key']}")) == WITHHELD
    error = ProvError("fine", 5, None)
    assert error.args == ("fine", 5, None) and ProvError().args == ()


@pytest.mark.parametrize("fields", [
    {"kind": EMAIL}, {"run_id": EMAIL}, {"stage": EMAIL}, {"at": EMAIL}, {"detail": {EMAIL: {1, 2}}}, {"detail": {"k": {EMAIL: float("nan")}}},
])
def test_a_rejected_event_never_echoes_the_offending_value(tmp_path, fields):
    log = ProvenanceLog(tmp_path / "p.jsonl")
    args = {"kind": "run_started", "run_id": RUN_ID, "at": AT, **fields}
    kind = args.pop("kind")
    with pytest.raises(EventRejected) as caught:
        log.append(kind, **args)
    assert EMAIL not in str(caught.value) and not log.path.exists()


def test_a_chain_problem_message_is_redacted_when_it_is_created():
    problem = ChainProblem("UNKNOWN_FIELD", 3, 3, f"unexpected {EMAIL}")
    assert problem.message == WITHHELD and EMAIL not in json.dumps(problem.to_dict())
    assert ChainProblem("X", 1, None, "plain").message == "plain"


def test_a_field_or_kind_in_a_tampered_log_is_not_echoed_in_the_report(tmp_path):
    log = ProvenanceLog(tmp_path / "p.jsonl")
    fill(log, 4)
    lines = lines_of(log.path)
    event = json.loads(lines[1])
    event[EMAIL] = 1
    event["kind"] = TOKENS["hub"]
    report = verify_chain(lines[:1] + [canonical_json(event)] + lines[2:])
    text = json.dumps(report.to_dict())
    assert {"UNKNOWN_FIELD", "UNKNOWN_KIND"} <= set(report.codes()) and EMAIL not in text and TOKENS["hub"] not in text


def test_sensitive_paths_never_put_a_sensitive_key_into_a_path():
    paths = sensitive_paths({EMAIL: TOKENS["hub"], "ok": {"deep": [TOKENS["api key"]]}, "fine": 1})
    assert paths == ["$.<key>", "$.<key>", "$.ok.deep[0]"] and not any(looks_sensitive(p) for p in paths)


def test_issues_are_redacted_when_they_are_created():
    issue = Issue("DANGLING_REF", f"#{EMAIL}", f"{EMAIL} is not an entity of the crate")
    assert issue.path == WITHHELD and issue.message == WITHHELD and EMAIL not in json.dumps(issue.to_dict())
    assert Issue("X", "a.b", "text").to_dict() == {"code": "X", "path": "a.b", "message": "text"}
