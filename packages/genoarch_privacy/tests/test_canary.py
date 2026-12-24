"""No-leak canary test (SF3 F3-13): strings planted in a request must not turn up where they must not be.

A canary is a distinctive string that is an identifier by form (an address, a number, a name after a title) or a value of a field that the policy drops.
After `assess`, none may appear in the report (JSON, `repr`, `str`), in `resources`, in what `log_view` returns, in anything written to the log, to the
standard streams or to a file, or in any module-level object of the package (so nothing is cached). An invalid request, whose error path is the easiest
place to echo a bad value, is tested too. All strings are SYNTHETIC; the address is built with `chr(64)`.
"""
import ast
import builtins
import collections
import hashlib
import json
import logging
import os
import sys
from pathlib import Path

import pytest
from genoarch_privacy import PrivacyRequest, assess, log_view
from genoarch_privacy.fields import apply_fields, plan_fields
from pydantic import ValidationError

from ._helpers import AT, gov, phenopacket_fields, request

PACKAGE = Path(__file__).resolve().parent.parent / "genoarch_privacy"
KEY = bytes(range(32))

# what is planted in the texts: (the whole surface as typed, the part that must not survive anywhere)
TEXT_CANARIES = {
    "email": ("canaryx191" + AT + "example.org", "canaryx191"),
    "phone": ("(555) 010-0191", "010-0191"),
    "mrn": ("MRN 7788191", "7788191"),
    "name": ("Dr Canaryfield", "Canaryfield"),
    "url": ("https://example.org/canary191", "canary191"),
    "date": ("2019-07-23", "2019-07-23"),
}
NOTE = (
    "the child was seen at clinic with the mother. {name} saw the child on {date}. record {mrn}. contact {phone} or {email} or see {url}. "
    "global developmental delay and seizures since infancy."
).format(**{key: surface for key, (surface, _part) in TEXT_CANARIES.items()})

# what is planted in fields the policy drops or replaces
FIELD_CANARIES = ("CANARYALT191", "2015-02-17", "canary creator 191", "canarykey191", "PP-CANARY191", "SUBJ-CANARY191", "canarybios191", "canary disease 191")


def planted_fields():
    fields = phenopacket_fields(sex=None)
    pp = fields["phenopacket"]
    pp["id"] = "PP-CANARY191"
    pp["subject"].update({"id": "SUBJ-CANARY191", "alternateIds": ["CANARYALT191"], "dateOfBirth": "2015-02-17", "canarykey191": "x"})
    pp["metaData"]["createdBy"] = "canary creator 191"
    pp["biosamples"] = [{"id": "canarybios191"}]
    pp["diseases"] = [{"term": {"label": "canary disease 191"}}]
    return fields


def planted_request(step="E3"):
    return request(NOTE, step=step, payload="export", fields=planted_fields())


def parts():
    return [part for _surface, part in TEXT_CANARIES.values()] + list(FIELD_CANARIES)


def assert_absent(text, *, where):
    for part in parts():
        assert part not in text, f"canary {part!r} found in {where}"


# --- the report ---------------------------------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("step", ["E0", "E1", "E3"])
def test_no_canary_is_in_the_report_in_any_form(syn_ctx, step):
    report = assess(planted_request(step), context=syn_ctx)
    assert report.spans, "the canaries must be detected for this test to mean anything"
    for where, text in (("json", report.model_dump_json()), ("repr", repr(report)), ("str", str(report)), ("resources", report.resources.model_dump_json())):
        assert_absent(text, where=where)
    assert_absent(json.dumps(log_view(report, KEY), sort_keys=True), where="log_view")


def test_the_canary_note_is_redacted_and_ordinary_words_around_it_stay(syn_ctx):
    report = assess(planted_request("E0"), context=syn_ctx)
    redacted = report.redacted[0].text
    assert "global developmental delay and seizures since infancy" in redacted and "the child was seen at clinic" in redacted
    for surface, _part in TEXT_CANARIES.values():
        assert surface not in redacted


def test_every_text_canary_lies_inside_a_span(syn_ctx):
    report = assess(planted_request("E0"), context=syn_ctx)
    for surface, part in TEXT_CANARIES.values():
        start = NOTE.index(part)
        assert any(s.start <= start < s.end for s in report.spans), part


def test_the_report_holds_no_request_ids_but_the_text_ids(syn_ctx):
    req = planted_request("E0")
    report = assess(req, context=syn_ctx)
    blob = report.model_dump_json()
    assert req["case_id"] not in blob and req["gov"]["governance_id"] not in blob
    assert "note_1" in blob and req["gov"]["governance_hash"] in blob


def test_a_span_is_offsets_and_labels_only(syn_ctx):
    report = assess(planted_request("E0"), context=syn_ctx)
    for span in report.spans:
        assert set(span.model_dump()) == {"text_id", "start", "end", "cls", "detector", "action"}


def test_log_view_holds_class_counts_the_verdict_and_a_keyed_token_and_nothing_else(syn_ctx):
    view = log_view(assess(planted_request("E3"), context=syn_ctx), KEY)
    assert set(view) == {"span_classes", "verdict", "label", "abstain_code", "effective_class", "report_token"}
    assert all(isinstance(n, int) for n in view["span_classes"].values())
    assert view["report_token"].startswith("hmac-sha256:")
    assert json.dumps(view) == json.dumps(log_view(assess(planted_request("E3"), context=syn_ctx), KEY))


def test_the_text_ids_are_the_only_caller_strings_in_the_notices(syn_ctx):
    req = request(None, texts=[{"id": "scan_1", "lang": "fr", "text": NOTE}], step="E0")
    report = assess(req, context=syn_ctx)
    assert report.resources.notices == ["text scan_1 was not scanned and is not in the output"]
    assert_absent(report.model_dump_json(), where="report of an unscanned text")


# --- the field policy ------------------------------------------------------------------------------------------------------------------------------


def test_the_field_plan_rows_and_notices_hold_no_canary():
    plan = plan_fields(planted_fields(), "hpo")
    assert_absent(json.dumps([[r.path, r.action, r.rule] for r in plan.rows]) + json.dumps(plan.notices), where="plan")
    assert any("<unlisted_field_" in r.path for r in plan.rows)


@pytest.mark.parametrize("payload", ["text", "hpo", "hpo+gene", "variants", "export"])
def test_the_cleaned_copy_holds_no_canary(payload):
    ids = iter(f"case_{chr(97 + i) * 12}" for i in range(40))
    assert_absent(json.dumps(apply_fields(planted_fields(), payload, lambda: next(ids))), where=f"cleaned copy for {payload}")


# --- an invalid request is the easiest place to echo a bad value ----------------------------------------------------------------------------------


def bad_requests():
    base = planted_request("E3")
    yield {**base, "dest": {**base["dest"], "step": "E9-canary191"}}
    yield {**base, "gov": {**base["gov"], "data_class": "CANARY191"}}
    yield {**base, "canary191_extra": NOTE}
    yield {**base, "texts": [{"id": "bad id canary191", "text": NOTE}]}
    yield {**base, "texts": [{"id": "note_1", "text": NOTE, "lang": "canary 191"}]}
    yield {**base, "as_of": "canary191"}
    yield {**base, "fields": {"phenopacket": {"x": object()}}}
    yield {**base, "case_id": "canary191 " + NOTE}


@pytest.mark.parametrize("bad", list(bad_requests()), ids=[f"bad{i}" for i in range(8)])
def test_an_invalid_request_gives_a_report_without_the_bad_value(syn_ctx, bad):
    report = assess(bad, context=syn_ctx)
    assert report.abstain is not None and report.abstain.code == "PRIV_BLOCKED"
    for where, text in (("json", report.model_dump_json()), ("repr", repr(report))):
        assert_absent(text, where=where)
        assert "canary191" not in text, where


# The error that pydantic raises names an unknown key in its location (`loc`); `assess` replaces such a key in its report (the test above).
# Every value is hidden.
VALUE_ERRORS = [b for i, b in enumerate(bad_requests()) if i != 2]


@pytest.mark.parametrize("bad", VALUE_ERRORS, ids=[f"bad{i}" for i in range(len(VALUE_ERRORS))])
def test_a_validation_error_does_not_print_the_input(bad):
    with pytest.raises(ValidationError) as caught:
        PrivacyRequest.model_validate(bad)
    for text in (str(caught.value), repr(caught.value), json.dumps(caught.value.errors(include_input=False, include_url=False), default=str)):
        assert "canary191" not in text and "Canaryfield" not in text and "7788191" not in text


def test_printing_a_request_does_not_print_its_texts_or_fields():
    model = PrivacyRequest.model_validate(planted_request("E3"))
    for text in (repr(model), str(model), repr(model.texts), repr(model.texts[0])):
        assert_absent(text, where="request repr")
    assert model.texts[0].text == NOTE  # the value is there; only the printed form hides it


# --- nothing is logged, printed, written or kept ----------------------------------------------------------------------------------------------------


def module_state():
    """A text form of every module-level container and cache of the package."""
    state = {}
    for name in sorted(sys.modules):
        if name == "genoarch_privacy" or name.startswith("genoarch_privacy."):
            for attr, value in sorted(vars(sys.modules[name]).items()):
                if attr.startswith("__"):
                    continue
                if isinstance(value, (dict, list, set, frozenset, tuple, collections.deque, bytearray)):
                    state[f"{name}.{attr}"] = repr(value)
                elif hasattr(value, "cache_info"):
                    state[f"{name}.{attr}"] = repr(value.cache_info())
    return state


def test_no_module_level_object_changes_or_holds_a_canary(syn_ctx):
    assess(planted_request("E3"), context=syn_ctx)  # warm up: lazily read data files are loaded once
    before = module_state()
    assert before
    assess(planted_request("E3"), context=syn_ctx)
    assess(planted_request("E0"), context=syn_ctx)
    assess({"canary191": NOTE}, context=syn_ctx)
    after = module_state()
    assert after == before
    for name, text in after.items():
        assert_absent(text, where=name)


def test_the_context_is_not_changed_by_a_request(syn_ctx):
    def digest():
        return hashlib.sha256(repr((syn_ctx.detect.table, syn_ctx.detect.dictionaries, syn_ctx.detect.vocab)).encode()).hexdigest()

    before = digest()
    assess(planted_request("E3"), context=syn_ctx)
    assert digest() == before
    assert_absent(repr(syn_ctx), where="the context")


def test_assess_writes_nothing_to_the_log_the_streams_or_the_disk(syn_ctx, monkeypatch, capsys, caplog, tmp_path):
    caplog.set_level(logging.DEBUG)
    real_open = builtins.open
    attempts = []

    def guarded_open(file, mode="r", *args, **kwargs):
        if any(flag in str(mode) for flag in "wax+"):
            attempts.append((str(file), mode))
        return real_open(file, mode, *args, **kwargs)

    environment = dict(os.environ)
    cwd = Path.cwd()
    listing = sorted(p.name for p in cwd.iterdir())
    monkeypatch.setattr(builtins, "open", guarded_open)
    assess(planted_request("E3"), context=syn_ctx)
    assess(planted_request("E0"), context=syn_ctx)
    monkeypatch.undo()
    captured = capsys.readouterr()
    assert captured.out == "" and captured.err == ""
    assert caplog.records == []
    assert attempts == []
    assert dict(os.environ) == environment and sorted(p.name for p in cwd.iterdir()) == listing


def python_files():
    return sorted(p for p in PACKAGE.rglob("*.py") if "__pycache__" not in p.parts)


def test_no_module_prints_logs_or_uses_the_standard_streams_except_the_schema_export_command():
    for path in python_files():
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                names = [a.name for a in node.names] if isinstance(node, ast.Import) else [node.module or ""]
                assert not any(n.split(".")[0] in ("logging", "traceback", "pdb", "pprint") for n in names), f"{path.name} imports {names}"
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "print":
                assert path.name == "export.py", f"{path.name} calls print"
            if isinstance(node, ast.Attribute) and node.attr in ("stdout", "stderr") and isinstance(node.value, ast.Name) and node.value.id == "sys":
                assert path.name == "export.py", f"{path.name} uses sys.{node.attr}"


def test_only_two_modules_write_files_and_only_to_a_path_the_caller_names():
    writers = set()
    for path in python_files():
        text = path.read_text(encoding="utf-8")
        if any(token in text for token in (".write_text(", ".write_bytes(", "open(", ".mkdir(", "os.remove", ".unlink(", "shutil", "tempfile")):
            writers.add(path.name)
    assert writers == {"corpus.py", "export.py"}, writers


def test_no_module_reads_the_clock_or_the_environment():
    for path in python_files():
        text = path.read_text(encoding="utf-8")
        for token in ("datetime.now", "datetime.utcnow", "date.today", "time.time(", "time.monotonic", "os.getenv", "os.environ", "environ.get"):
            assert token not in text or token.startswith("os.environ") and path.name == "export.py", f"{path.name} uses {token}"


def test_randomness_comes_only_from_the_case_id_source_and_from_the_seeded_note_generator():
    users = {p.name for p in python_files() if "import random" in p.read_text(encoding="utf-8") or "secrets" in p.read_text(encoding="utf-8")}
    assert users == {"keys.py", "synthetic.py"}


def test_gov_is_not_echoed_beyond_its_hash(syn_ctx):
    report = assess(request(NOTE, step="E3", payload="text"), context=syn_ctx)
    blob = report.model_dump_json()
    assert gov()["governance_id"] not in blob
